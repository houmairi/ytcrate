import sqlite3
from types import SimpleNamespace

from ytcrate.index import Mixxx, TrackIndex, format_bpm, read_mixxx


def make_mixxx(path, tracks):
    """A minimal Mixxx library: (file path, bpm, key) per track."""
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE IF NOT EXISTS track_locations (id INTEGER PRIMARY KEY, location TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS library (id INTEGER PRIMARY KEY, location INTEGER, bpm REAL, key TEXT)")
    for number, (file, bpm, key) in enumerate(tracks, 1):
        db.execute("INSERT INTO track_locations VALUES (?, ?)", (number, file))
        db.execute("INSERT INTO library VALUES (?, ?, ?, ?)", (number, number, bpm, key))
    db.commit()
    db.close()


def test_read_mixxx_is_read_only_and_skips_unanalysed(tmp_path):
    db = tmp_path / "mixxx db.sqlite"
    assert read_mixxx(db) == {}
    assert not db.exists()  # read-only: a missing database is not created
    make_mixxx(db, [("/m/a.flac", 120.0, "F"), ("/m/b.flac", 0.0, ""), ("/m/c.flac", None, "Em")])
    before = db.read_bytes()
    assert read_mixxx(db) == {"/m/a.flac": (120.0, "F"), "/m/c.flac": (None, "Em")}
    assert db.read_bytes() == before
    (tmp_path / "broken.sqlite").write_text("not a database")
    assert read_mixxx(tmp_path / "broken.sqlite") == {}


def test_mixxx_reads_again_only_after_a_change(tmp_path):
    db = tmp_path / "mixxxdb.sqlite"
    mixxx = Mixxx(db)
    assert not mixxx.load() and mixxx.get("/m/a.flac") is None
    make_mixxx(db, [("/m/a.flac", 120.0, "F")])
    assert mixxx.load() and mixxx.get("/m/a.flac") == (120.0, "F")
    assert not mixxx.load()


def test_index_keeps_first_source_and_syncs_bpm(tmp_path):
    index = TrackIndex(tmp_path / "ytcrate.sqlite")
    track = SimpleNamespace(id="VXGynIEVjfo", title="Love", channel="Laurent", playlist="Mix",
                            source="https://www.youtube.com/playlist?list=PLa", genre="House")
    index.add(track, "/m/Followed/Mix/001 - Love.flac")
    again = SimpleNamespace(**{**vars(track), "playlist": None, "source": "ytsearch30:love", "genre": ""})
    index.add(again, "/m/YouTube/Love.flac")
    row = index.get("VXGynIEVjfo")
    assert (row["playlist"], row["source"], row["genre"]) == ("Mix", track.source, "House")
    assert row["path"] == "/m/YouTube/Love.flac" and index.bpm_key("VXGynIEVjfo") is None

    make_mixxx(tmp_path / "mixxx.sqlite", [("/m/YouTube/Love.flac", 118.0, "Gm")])
    mixxx = Mixxx(tmp_path / "mixxx.sqlite")
    mixxx.load()
    assert index.sync(mixxx) == 1 and index.sync(mixxx) == 0
    assert index.bpm_key("VXGynIEVjfo") == (118.0, "Gm")
    index.close()


def test_format_bpm():
    assert [format_bpm(b) for b in (None, 0, 124.0, 123.97, 87.5)] == ["", "", "124", "124", "87.5"]
