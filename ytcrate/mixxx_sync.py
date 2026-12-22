"""ytcrate's crates as crates and playlists in Mixxx's own database. No Qt in here.

Mixxx has no plugin API for library sources, so each ytcrate crate is written into
~/.mixxx/mixxxdb.sqlite twice: as a Mixxx crate "ytcrate: <name>" (Mixxx crates have no
order) and as a Mixxx playlist of the same name (keeps the crate's order). Rules:

- Only while Mixxx is closed: Mixxx keeps its library in memory and would overwrite it.
- Nothing changes: the file is not touched. Something changes: a backup first
  (ytcrate-backups/ next to the database: the last BACKUPS, and the state before ytcrate
  wrote for the first time, which is never replaced), then one transaction.
- Only crates and playlists named "ytcrate: …" are created, changed or deleted.
- A file Mixxx has not scanned yet gets its track_locations / library rows here, with the
  tags ytcrate can read; header_parsed = 0 makes Mixxx read the file's tags again when it
  loads the track, and its analysis adds BPM and key.
- Genres: Mixxx does not read the tags of a track it knows again on a rescan, so the genre
  ytcrate wrote into a file goes into Mixxx's library.genre too, but only over an empty
  genre, a YouTube category (yt-dlp's "Music") or the genre ytcrate replaced in the file.
"""

import os
import sqlite3
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

from .library import audio_info, read_tags, real_genre

PREFIX = "ytcrate: "
BACKUP_FOLDER = "ytcrate-backups"  # next to mixxxdb.sqlite
BACKUPS = 5
TABLES = ("crates", "crate_tracks", "Playlists", "PlaylistTracks", "library", "track_locations")
PROCESS = "mixxx"


class Error(Exception):
    pass


class Running(Error):
    def __init__(self):
        super().__init__("Mixxx is running")


@dataclass
class Entry:
    """A downloaded track of a crate: its file and what ytcrate knows about it."""
    path: str
    title: str = ""
    artist: str = ""
    duration: float | None = None


@dataclass
class Result:
    changed: bool = False
    crates: int = 0  # ytcrate crates in Mixxx after the sync
    added: int = 0  # tracks put into Mixxx's library
    removed: int = 0  # Mixxx crates/playlists of deleted ytcrate crates
    genres: int = 0  # tracks whose genre was set in Mixxx
    backup: Path | None = None


def running() -> bool:
    """Is Mixxx running? Looks at /proc; elsewhere asks pgrep. In doubt: yes."""
    proc = Path("/proc")
    if proc.is_dir():
        for pid in proc.iterdir():
            if pid.name.isdigit():
                try:
                    if (pid / "comm").read_text().strip() == PROCESS:
                        return True
                except OSError:
                    pass
        return False
    try:
        return subprocess.run(["pgrep", "-x", PROCESS], capture_output=True).returncode != 1
    except OSError:
        return True


def entries(crate, file_of=None) -> list[Entry]:
    """The downloaded tracks of a crates.Crate in its order. file_of(video id) gives the file."""
    found = []
    for track in crate.tracks:
        path = (file_of and file_of(track.id)) or crate.paths.get(track.id)
        if path and os.path.isfile(path):
            found.append(Entry(os.path.abspath(path), track.title, track.channel, track.duration))
    return found


def sync(
    db: Path, wanted: dict[str, list[Entry]], is_running=None,
    genres: dict[str, str] | None = None, replaced: dict[str, str] | None = None,
) -> Result:
    """Make Mixxx's "ytcrate: …" crates and playlists match wanted (crate name -> tracks).

    genres: file path -> the genre in its tags, for Mixxx's genre column; replaced: file
    path -> the genre ytcrate overwrote in that file (Mixxx may still show it).

    Raises Running if Mixxx runs, Error if the database can't be written; a missing
    database (Mixxx never started) is left alone.
    """
    db = Path(db)
    if not db.is_file():
        return Result()
    is_running = is_running or running
    if is_running():
        raise Running()
    try:
        connection = sqlite3.connect(db, timeout=2, isolation_level=None)
    except sqlite3.Error as e:
        raise Error(str(e)) from e
    try:
        _check_schema(connection)
        plan = _Plan(connection, wanted, genres or {}, replaced or {})
        result = Result(crates=len(wanted))
        if not plan.changes():
            return result
        result.backup = backup(connection, db)
        if is_running():  # started while we made the backup
            raise Running()
        connection.execute("BEGIN IMMEDIATE")
        try:
            result.added, result.removed = plan.apply()
            result.genres = len(plan.genres_to_set)
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise
        result.changed = True
        return result
    except sqlite3.Error as e:
        raise Error(str(e)) from e
    finally:
        connection.close()


def _check_schema(connection):
    names = {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    missing = [t for t in TABLES if t not in names]
    if missing:
        raise Error(f"not a Mixxx library (no {', '.join(missing)})")


def backup(connection, db: Path) -> Path:
    """Copy the database (sqlite's backup API: consistent) and keep the last BACKUPS copies.

    The very first copy is kept for good as <db>-before-ytcrate."""
    folder = db.parent / BACKUP_FOLDER
    folder.mkdir(exist_ok=True)
    first = folder / f"{db.stem}-before-ytcrate{db.suffix}"
    if not first.exists():
        _copy(connection, first)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = folder / f"{db.stem}-{stamp}{db.suffix}"
    number = 1
    while target.exists():
        number += 1
        target = folder / f"{db.stem}-{stamp}-{number}{db.suffix}"
    _copy(connection, target)
    old = sorted(
        (f for f in folder.glob(f"{db.stem}-2*{db.suffix}")), key=lambda f: (f.stat().st_mtime_ns, f.name)
    )
    for file in old[:-BACKUPS]:
        try:
            file.unlink()
        except OSError:
            pass
    return target


def _copy(connection, target: Path):
    temp = target.with_name(f".{target.name}.tmp")
    copy = sqlite3.connect(temp)
    try:
        connection.backup(copy)
    finally:
        copy.close()
    os.replace(temp, target)


@dataclass
class _Plan:
    """What Mixxx has now and what has to change."""
    db: sqlite3.Connection
    wanted: dict[str, list[Entry]]
    genres: dict[str, str] = field(default_factory=dict)  # path -> genre in the file
    replaced: dict[str, str] = field(default_factory=dict)  # path -> genre ytcrate overwrote
    genres_to_set: dict[int, str] = field(default_factory=dict)  # library id -> genre
    tracks: dict[str, int | None] = field(default_factory=dict)  # path -> library id (None: new)
    locations: dict[str, int] = field(default_factory=dict)  # path -> track_locations id
    revive: set[int] = field(default_factory=set)  # library ids Mixxx hid or found missing
    crates: dict[str, int] = field(default_factory=dict)  # Mixxx crate name -> id
    playlists: dict[str, list[int]] = field(default_factory=dict)  # name -> ids (doubles too)

    def __post_init__(self):
        for entries in self.wanted.values():
            for entry in entries:
                if entry.path not in self.tracks:
                    self._find(entry.path)
        for cid, name in self.db.execute("SELECT id, name FROM crates"):
            if isinstance(name, str) and name.startswith(PREFIX):
                self.crates[name] = cid
        for pid, name in self.db.execute(
            "SELECT id, name FROM Playlists WHERE hidden = 0 ORDER BY position, id"
        ):
            if isinstance(name, str) and name.startswith(PREFIX):
                self.playlists.setdefault(name, []).append(pid)
        if any(map(real_genre, self.genres.values())):
            self._plan_genres()

    def _plan_genres(self):
        known = {}  # location -> (library id, genre)
        for location, track, genre in self.db.execute(
            "SELECT t.location, l.id, l.genre FROM library l JOIN track_locations t ON l.location = t.id"
            " ORDER BY l.id DESC"
        ):
            known[location] = (track, genre or "")
        for path, genre in self.genres.items():
            genre = real_genre(genre)
            found = known.get(path) or known.get(os.path.realpath(path))
            if not genre or found is None:
                continue
            track, current = found
            old = self.replaced.get(path)
            if current != genre and (not real_genre(current) or current == old):
                self.genres_to_set[track] = genre

    def _find(self, path):
        self.tracks[path] = None
        candidates = dict.fromkeys([path, os.path.realpath(path)])
        for candidate in candidates:
            row = self.db.execute(
                "SELECT id, fs_deleted FROM track_locations WHERE location = ?", (candidate,)
            ).fetchone()
            if row is None:
                continue
            self.locations[path] = row[0]
            track = self.db.execute(
                "SELECT id, mixxx_deleted FROM library WHERE location = ? ORDER BY id", (row[0],)
            ).fetchone()
            if track is not None:
                self.tracks[path] = track[0]
                if track[1] or row[1]:
                    self.revive.add(track[0])
            return

    def _ids(self, entries) -> list[int | None]:
        return list(dict.fromkeys(self.tracks[e.path] for e in entries))

    def changes(self) -> bool:
        if self.revive or self.genres_to_set or any(v is None for v in self.tracks.values()):
            return True
        names = {PREFIX + name for name in self.wanted}
        if set(self.crates) - names or set(self.playlists) - names:
            return True
        for name, entries in self.wanted.items():
            ids = self._ids(entries)
            cid, pids = self.crates.get(PREFIX + name), self.playlists.get(PREFIX + name, [])
            if cid is None or len(pids) != 1:
                return True
            if self._crate_ids(cid) != set(ids) or self._playlist_ids(pids[0]) != ids:
                return True
        return False

    def _crate_ids(self, cid) -> set[int]:
        return {r[0] for r in self.db.execute("SELECT track_id FROM crate_tracks WHERE crate_id = ?", (cid,))}

    def _playlist_ids(self, pid) -> list[int]:
        return [r[0] for r in self.db.execute(
            "SELECT track_id FROM PlaylistTracks WHERE playlist_id = ? ORDER BY position, id", (pid,)
        )]

    def apply(self) -> tuple[int, int]:
        """Write the changes (inside the caller's transaction). Returns (tracks added, removed)."""
        added = 0
        details = {e.path: e for entries in self.wanted.values() for e in entries}
        for path, track in self.tracks.items():
            if track is None:
                self.tracks[path] = self._add_track(details[path])
                added += 1
        self.db.executemany(
            "UPDATE library SET genre = ? WHERE id = ?", [(g, t) for t, g in self.genres_to_set.items()]
        )
        for track in self.revive:
            self.db.execute("UPDATE library SET mixxx_deleted = 0 WHERE id = ?", (track,))
            self.db.execute(
                "UPDATE track_locations SET fs_deleted = 0"
                " WHERE id = (SELECT location FROM library WHERE id = ?)", (track,)
            )
        names = {PREFIX + name for name in self.wanted}
        removed = 0
        for name, cid in self.crates.items():
            if name not in names:
                self.db.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (cid,))
                self.db.execute("DELETE FROM crates WHERE id = ?", (cid,))
                removed += 1
        for name, pids in self.playlists.items():
            for number, pid in enumerate(pids):
                if name not in names or number > 0:  # deleted in ytcrate, or a double
                    self.db.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (pid,))
                    self.db.execute("DELETE FROM Playlists WHERE id = ?", (pid,))
                    removed += name not in names
        for name, entries in self.wanted.items():
            ids = self._ids(entries)
            self._write_crate(PREFIX + name, ids)
            self._write_playlist(PREFIX + name, ids)
        return added, removed

    def _write_crate(self, name, ids):
        cid = self.crates.get(name)
        if cid is None:
            cid = self.db.execute("INSERT INTO crates (name) VALUES (?)", (name,)).lastrowid
        elif self._crate_ids(cid) == set(ids):
            return
        self.db.execute("DELETE FROM crate_tracks WHERE crate_id = ?", (cid,))
        self.db.executemany(
            "INSERT INTO crate_tracks (crate_id, track_id) VALUES (?, ?)", [(cid, t) for t in ids]
        )
        self.db.execute("UPDATE crates SET count = ? WHERE id = ?", (len(ids), cid))

    def _write_playlist(self, name, ids):
        pids = self.playlists.get(name)
        if not pids:
            position = self.db.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM Playlists").fetchone()[0]
            pid = self.db.execute(
                "INSERT INTO Playlists (name, position, hidden, date_created, date_modified, locked)"
                " VALUES (?, ?, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0)", (name, position),
            ).lastrowid
        else:
            pid = pids[0]
            if self._playlist_ids(pid) == ids:
                return
            self.db.execute("UPDATE Playlists SET date_modified = CURRENT_TIMESTAMP WHERE id = ?", (pid,))
        self.db.execute("DELETE FROM PlaylistTracks WHERE playlist_id = ?", (pid,))
        self.db.executemany(
            "INSERT INTO PlaylistTracks (playlist_id, track_id, position, pl_datetime_added)"
            " VALUES (?, ?, ?, CURRENT_TIMESTAMP)",
            [(pid, track, position) for position, track in enumerate(ids, 1)],
        )

    def _add_track(self, entry: Entry) -> int:
        """Rows for a file Mixxx has not scanned yet, like Mixxx's own scanner writes them."""
        path = entry.path
        location = self.locations.get(path)
        if location is None:
            try:
                size = os.path.getsize(path)
            except OSError:
                size = 0
            location = self.db.execute(
                "INSERT INTO track_locations (location, filename, directory, filesize, fs_deleted,"
                " needs_verification) VALUES (?, ?, ?, ?, 0, 0)",
                (path, os.path.basename(path), os.path.dirname(path), size),
            ).lastrowid
        tags = read_tags(path)
        info = audio_info(path)
        duration = info[2] if info else (entry.duration or 0)
        size = os.path.getsize(path) if os.path.exists(path) else 0
        row = {
            "artist": tags.get("artist") or entry.artist,
            "title": tags.get("title") or entry.title or Path(path).stem,
            "album": tags.get("album", ""),
            "album_artist": tags.get("albumartist") or tags.get("album_artist", ""),
            "year": tags.get("date") or tags.get("year", ""),
            "genre": tags.get("genre", ""),
            "composer": tags.get("composer", ""),
            "tracknumber": tags.get("tracknumber", ""),
            "comment": tags.get("comment") or tags.get("description", ""),
            "location": location,
            "duration": duration,
            "bitrate": round(size * 8 / duration / 1000) if duration else 0,
            "samplerate": info[0] if info else 0,
            "channels": info[1] if info else 0,
            "filetype": Path(path).suffix.lstrip(".").lower() or "?",
            "datetime_added": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            "bpm": 0,
            "mixxx_deleted": 0,
            "played": 0,
            "timesplayed": 0,
            "rating": 0,
            "header_parsed": 0,  # Mixxx reads the tags again when it loads the track
        }
        columns = {r[1] for r in self.db.execute("PRAGMA table_info(library)")}
        row = {k: v for k, v in row.items() if k in columns}
        return self.db.execute(
            f"INSERT INTO library ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})",
            list(row.values()),
        ).lastrowid


def sync_crates(db: Path, crate_list, file_of=None, is_running=None, genres=None, replaced=None) -> Result:
    """sync() for a list of crates.Crate."""
    return sync(db, {c.name: entries(c, file_of) for c in crate_list}, is_running, genres, replaced)

