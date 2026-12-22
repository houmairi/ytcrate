import sqlite3
from pathlib import Path

import pytest

from audio import CODECS, make
from test_library import flac
from ytcrate import crates, mixxx_sync, yt
from ytcrate.library import audio_info
from ytcrate.mixxx_sync import Entry, Running, sync
from ytcrate.system import mixxx_path

# The tables ytcrate writes, as Mixxx 2.5 (schema 39) has them
SCHEMA = """
CREATE TABLE crates (id INTEGER PRIMARY KEY AUTOINCREMENT, name varchar(48) UNIQUE NOT NULL,
    count INTEGER DEFAULT 0, show INTEGER DEFAULT 1, locked INTEGER DEFAULT 0,
    autodj_source INTEGER DEFAULT 0);
CREATE TABLE crate_tracks (crate_id INTEGER NOT NULL REFERENCES crates(id),
    track_id INTEGER NOT NULL REFERENCES "library_old"(id), UNIQUE (crate_id, track_id));
CREATE TABLE Playlists (id INTEGER PRIMARY KEY, name varchar(48), position INTEGER,
    hidden INTEGER DEFAULT 0 NOT NULL, date_created datetime, date_modified datetime,
    locked INTEGER DEFAULT 0);
CREATE TABLE PlaylistTracks (id INTEGER PRIMARY KEY, playlist_id INTEGER REFERENCES Playlists(id),
    track_id INTEGER REFERENCES "library_old"(id), position INTEGER, pl_datetime_added);
CREATE TABLE track_locations (id INTEGER PRIMARY KEY AUTOINCREMENT, location varchar(512) UNIQUE,
    filename varchar(512), directory varchar(512), filesize INTEGER, fs_deleted INTEGER,
    needs_verification INTEGER);
CREATE TABLE library (id INTEGER PRIMARY KEY AUTOINCREMENT, artist varchar(64), title varchar(64),
    album varchar(64), year varchar(16), genre varchar(64), tracknumber varchar(3),
    location INTEGER REFERENCES track_locations(location), comment varchar(256), url varchar(256),
    duration FLOAT, bitrate INTEGER, samplerate INTEGER, cuepoint INTEGER, bpm FLOAT,
    channels INTEGER, datetime_added DEFAULT CURRENT_TIMESTAMP, mixxx_deleted INTEGER,
    played INTEGER, header_parsed INTEGER DEFAULT 0, filetype varchar(8) DEFAULT '?',
    timesplayed INTEGER DEFAULT 0, rating INTEGER DEFAULT 0, key varchar(8) DEFAULT '',
    composer varchar(64) DEFAULT '', album_artist TEXT DEFAULT '');
"""


def flac_file(path, title, artist="Band"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(flac([f"TITLE={title}", f"ARTIST={artist}", "GENRE=House"]))
    return str(path)


@pytest.fixture
def mixxx(tmp_path):
    """A Mixxx library with one scanned file, a crate and a playlist of the user's own."""
    db = tmp_path / "mixxx" / "mixxxdb.sqlite"
    db.parent.mkdir()
    known = flac_file(tmp_path / "music" / "known.flac", "Known")
    connection = sqlite3.connect(db)
    connection.executescript(SCHEMA)
    connection.execute("INSERT INTO track_locations VALUES (1, ?, 'known.flac', ?, 1, 0, 0)",
                       (known, str(tmp_path / "music")))
    connection.execute("INSERT INTO library (id, title, location, bpm, mixxx_deleted, header_parsed)"
                       " VALUES (7, 'Known', 1, 124, 0, 1)")
    connection.execute("INSERT INTO crates (id, name) VALUES (1, 'Mine')")
    connection.execute("INSERT INTO crate_tracks VALUES (1, 7)")
    connection.execute("INSERT INTO Playlists VALUES (1, 'Auto DJ', 1, 1, 0, 0, 0)")
    connection.execute("INSERT INTO Playlists VALUES (2, 'ytcrate set', 2, 0, 0, 0, 0)")  # not ours
    connection.execute("INSERT INTO PlaylistTracks VALUES (1, 2, 7, 1, 0)")
    connection.commit()
    connection.close()
    return db, known


def query(db, sql, *args):
    connection = sqlite3.connect(db)
    try:
        return connection.execute(sql, args).fetchall()
    finally:
        connection.close()


def playlist(db, name):
    return [r[0] for r in query(
        db, "SELECT l.title FROM PlaylistTracks t JOIN Playlists p ON p.id = t.playlist_id"
        " JOIN library l ON l.id = t.track_id WHERE p.name = ? ORDER BY t.position", name)]


def crate(db, name):
    return sorted(r[0] for r in query(
        db, "SELECT l.title FROM crate_tracks t JOIN crates c ON c.id = t.crate_id"
        " JOIN library l ON l.id = t.track_id WHERE c.name = ?", name))


def theirs(db):
    return (query(db, "SELECT * FROM crates WHERE name NOT LIKE 'ytcrate: %'"),
            query(db, "SELECT * FROM crate_tracks WHERE crate_id = 1"),
            query(db, "SELECT * FROM Playlists WHERE name NOT LIKE 'ytcrate: %'"),
            query(db, "SELECT * FROM PlaylistTracks WHERE playlist_id IN (1, 2)"))


def test_crate_becomes_mixxx_crate_and_playlist_in_order(mixxx, tmp_path):
    db, known = mixxx
    new = flac_file(tmp_path / "music" / "YouTube" / "new.flac", "New")
    before = theirs(db)
    result = sync(db, {"Friday": [Entry(new, "ignored: tags win"), Entry(known)]}, lambda: False)
    assert result.changed and result.added == 1 and result.crates == 1
    assert playlist(db, "ytcrate: Friday") == ["New", "Known"]
    assert crate(db, "ytcrate: Friday") == ["Known", "New"]
    assert theirs(db) == before  # Mixxx's own crates and playlists untouched
    # the file Mixxx had not scanned: its rows, Mixxx reads the tags again (header_parsed 0)
    assert query(db, "SELECT filename, directory, fs_deleted FROM track_locations WHERE location = ?",
                 mixxx_path(new)) == [("new.flac", mixxx_path(str(tmp_path / "music" / "YouTube")), 0)]
    assert query(db, "SELECT artist, genre, duration, samplerate, channels, filetype, header_parsed,"
                 " mixxx_deleted FROM library WHERE title = 'New'") == [("Band", "House", 3.0, 48000, 2, "flac", 0, 0)]
    assert query(db, "SELECT position FROM Playlists WHERE name = 'ytcrate: Friday'") == [(3,)]
    assert result.backup.is_file() and query(result.backup, "SELECT COUNT(*) FROM crates") == [(1,)]
    assert (db.parent / "ytcrate-backups" / "mixxxdb-before-ytcrate.sqlite").is_file()

    # Nothing changed: the database file is not written, no backup
    stamp = db.stat().st_mtime_ns, db.read_bytes()
    again = sync(db, {"Friday": [Entry(new), Entry(known)]}, lambda: False)
    assert not again.changed and again.backup is None
    assert (db.stat().st_mtime_ns, db.read_bytes()) == stamp
    assert query(db, "SELECT COUNT(*) FROM library") == [(2,)]  # no doubles


def test_reorder_rename_and_delete_touch_only_ytcrate_entries(mixxx, tmp_path):
    db, known = mixxx
    a, b = (flac_file(tmp_path / "music" / f"{n}.flac", n) for n in "ab")
    sync(db, {"One": [Entry(a), Entry(b)], "Two": [Entry(known)]}, lambda: False)
    before = theirs(db)
    result = sync(db, {"One": [Entry(b), Entry(known), Entry(a)], "Three": [Entry(b)]}, lambda: False)
    assert result.changed and result.added == 0 and result.removed == 2  # crate + playlist "Two"
    assert playlist(db, "ytcrate: One") == ["b", "Known", "a"]
    assert crate(db, "ytcrate: One") == ["Known", "a", "b"]
    assert playlist(db, "ytcrate: Three") == ["b"] and crate(db, "ytcrate: Two") == []
    assert query(db, "SELECT COUNT(*) FROM Playlists WHERE name = 'ytcrate: Two'") == [(0,)]
    assert query(db, "SELECT COUNT(*) FROM PlaylistTracks WHERE playlist_id NOT IN (SELECT id FROM Playlists)") == [(0,)]
    assert theirs(db) == before
    sync(db, {}, lambda: False)
    assert query(db, "SELECT name FROM crates") == [("Mine",)]
    assert theirs(db) == before


def test_hidden_track_comes_back_and_doubles_go(mixxx):
    db, known = mixxx
    connection = sqlite3.connect(db)
    connection.execute("UPDATE library SET mixxx_deleted = 1")
    connection.execute("UPDATE track_locations SET fs_deleted = 1")
    for pid in (5, 6):  # a playlist of ours twice, e.g. from an old run
        connection.execute("INSERT INTO Playlists VALUES (?, 'ytcrate: X', ?, 0, 0, 0, 0)", (pid, pid))
    connection.commit()
    connection.close()
    assert sync(db, {"X": [Entry(known)]}, lambda: False).changed
    assert query(db, "SELECT mixxx_deleted FROM library") == [(0,)]
    assert query(db, "SELECT fs_deleted FROM track_locations") == [(0,)]
    assert query(db, "SELECT id FROM Playlists WHERE name = 'ytcrate: X'") == [(5,)]
    assert playlist(db, "ytcrate: X") == ["Known"]


def test_never_while_mixxx_runs_and_no_database_is_made(mixxx, tmp_path):
    db, known = mixxx
    data = db.read_bytes()
    with pytest.raises(Running):
        sync(db, {"X": [Entry(known)]}, lambda: True)
    assert db.read_bytes() == data and not (db.parent / "ytcrate-backups").exists()
    missing = tmp_path / "none" / "mixxxdb.sqlite"
    assert not sync(missing, {"X": [Entry(known)]}, lambda: True).changed
    assert not missing.parent.exists()
    (tmp_path / "other.sqlite").write_bytes(b"")
    with pytest.raises(mixxx_sync.Error, match="not a Mixxx library"):
        sync(tmp_path / "other.sqlite", {}, lambda: False)


def test_backups_keep_the_first_and_the_last_few(mixxx, tmp_path, monkeypatch):
    db, known = mixxx
    monkeypatch.setattr(mixxx_sync, "BACKUPS", 2)
    for n in range(4):
        sync(db, {f"C{n}": [Entry(known)]}, lambda: False)
    names = sorted(f.name for f in (db.parent / "ytcrate-backups").iterdir())
    assert len(names) == 3 and "mixxxdb-before-ytcrate.sqlite" in names
    assert query(db.parent / "ytcrate-backups" / "mixxxdb-before-ytcrate.sqlite",
                 "SELECT name FROM crates") == [("Mine",)]


def test_entries_are_the_downloaded_tracks_in_crate_order(tmp_path):
    file = flac_file(tmp_path / "Playlists" / ".." / "x" / "b.flac", "b")
    box = crates.Crate(tmp_path / "Playlists" / "c.m3u", tracks=[
        yt.Track("a" * 11, "not downloaded"), yt.Track("b" * 11, "B", "Chan", duration=61),
    ])
    found = mixxx_sync.entries(box, {"b" * 11: file}.get)
    assert [(e.path, e.title, e.artist, e.duration) for e in found] == [
        (str(tmp_path / "x" / "b.flac"), "B", "Chan", 61)]


def test_audio_info(tmp_path):
    assert audio_info(flac_file(tmp_path / "a.flac", "a")) == (48000, 2, 3.0)
    (tmp_path / "b.flac").write_bytes(b"fLaC")
    assert audio_info(tmp_path / "b.flac") is None and audio_info(tmp_path / "none.flac") is None


@pytest.mark.parametrize("kind", [k for k in CODECS if k != "flac"])
def test_files_of_every_format_go_into_mixxx(mixxx, tmp_path, kind):
    db, known = mixxx
    new = str(make(tmp_path / "music" / "YouTube" / f"new.{kind}",
                   {"title": "New", "artist": "Band", "genre": "House"}, seconds=1))
    assert sync(db, {"Friday": [Entry(new), Entry(known)]}, lambda: False).added == 1
    assert playlist(db, "ytcrate: Friday") == ["New", "Known"]
    ((artist, genre, duration, rate, channels, filetype, bitrate),) = query(
        db, "SELECT artist, genre, duration, samplerate, channels, filetype, bitrate FROM library WHERE title = 'New'")
    assert (artist, genre, rate, channels, filetype) == ("Band", "House", 48000, 2, kind)
    assert 0.95 < duration < 1.1 and bitrate > 0


def test_genres_go_into_mixxx_over_none_and_youtube_categories(mixxx, tmp_path):
    db, known = mixxx
    others = [flac_file(tmp_path / "music" / f"{n}.flac", n) for n in "abc"]
    connection = sqlite3.connect(db)
    for number, (path, genre) in enumerate(zip(others, ["Music", "Soul", "House"]), 2):
        connection.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (number, path))
        connection.execute("INSERT INTO library (title, location, genre) VALUES (?, ?, ?)",
                           (Path(path).stem, number, genre))
    connection.commit()
    connection.close()
    genres = {known: "Techno", others[0]: "Techno", others[1]: "Techno", others[2]: "Techno",
              str(tmp_path / "music" / "unknown.flac"): "Techno"}
    # known: no genre in Mixxx; a: yt-dlp's category; b: the user's own; c: ytcrate replaced it
    result = sync(db, {}, lambda: False, genres, {others[2]: "House"})
    assert result.changed and result.genres == 3 and result.backup.is_file()
    assert query(db, "SELECT title, genre FROM library ORDER BY id") == [
        ("Known", "Techno"), ("a", "Techno"), ("b", "Soul"), ("c", "Techno")]
    again = sync(db, {}, lambda: False, genres, {others[2]: "House"})
    assert not again.changed and again.genres == 0
    # a YouTube category in the file is no genre: Mixxx keeps what it has
    assert not sync(db, {}, lambda: False, {others[1]: "Music"}).changed
