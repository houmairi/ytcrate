"""ytcrate's own track index, and BPM / key from Mixxx's library (read-only). No Qt in here."""

import os
import sqlite3
import time
from pathlib import Path
from urllib.parse import quote

from .system import mixxx_db, mixxx_path

INDEX_NAME = "ytcrate.sqlite"  # in the music folder
MIXXX_DB = mixxx_db()

COLUMNS = ("id", "title", "channel", "playlist", "source", "genre", "path", "bpm", "key", "added")


def read_mixxx(db: Path) -> dict[str, tuple[float | None, str]]:
    """File path -> (BPM, key) for every analysed track Mixxx knows. {} if there is no database.

    Opened read-only (mode=ro), so it is safe while Mixxx runs; values are never recomputed here.
    """
    if not Path(db).is_file():
        return {}
    try:
        connection = sqlite3.connect(f"file:{quote(str(db))}?mode=ro", uri=True, timeout=2)
        try:
            rows = connection.execute(
                "SELECT t.location, l.bpm, l.key FROM library l"
                " JOIN track_locations t ON l.location = t.id"
            ).fetchall()
        finally:
            connection.close()
    except sqlite3.Error:
        return {}
    return {
        path: (bpm if bpm and bpm > 0 else None, key or "")
        for path, bpm, key in rows
        if path and ((bpm and bpm > 0) or key)
    }


class Mixxx:
    """Mixxx's BPM and key, read again only when its database file changed."""

    def __init__(self, db: Path):
        self.db = Path(db)
        self.stamp: tuple | None = None
        self.tracks: dict[str, tuple[float | None, str]] = {}

    def load(self) -> bool:
        """Read the database if it changed. True if something new was read."""
        try:
            info = os.stat(self.db)
            stamp = (info.st_mtime_ns, info.st_size)
        except OSError:
            stamp = None
        if stamp == self.stamp:
            return False
        self.stamp = stamp
        self.tracks = read_mixxx(self.db) if stamp else {}
        return True

    def get(self, path: str | None) -> tuple[float | None, str] | None:
        if not path:
            return None
        return self.tracks.get(mixxx_path(path)) or self.tracks.get(mixxx_path(os.path.realpath(path)))


class TrackIndex:
    """Every track ytcrate downloaded: where it came from, where it is, its BPM and key."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.db = sqlite3.connect(self.path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS tracks ("
            " id TEXT PRIMARY KEY, title TEXT, channel TEXT, playlist TEXT, source TEXT,"
            " genre TEXT, path TEXT, bpm REAL, key TEXT, added INTEGER)"
        )
        # Found by ytcrate itself (analyse.py), mostly for tracks not downloaded
        self.db.execute("CREATE TABLE IF NOT EXISTS analysed (id TEXT PRIMARY KEY, bpm REAL, key TEXT)")
        self.db.commit()

    def add(self, track, path: str, bpm_key: tuple[float | None, str] | None = None):
        """Record a download; a track downloaded again keeps its first source."""
        bpm, key = bpm_key or (None, "")
        self.db.execute(
            "INSERT INTO tracks (id, title, channel, playlist, source, genre, path, bpm, key, added)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(id) DO UPDATE SET path = excluded.path, title = excluded.title,"
            " genre = CASE WHEN tracks.genre = '' THEN excluded.genre ELSE tracks.genre END",
            (track.id, track.title, track.channel, track.playlist or "", track.source,
             track.genre, path, bpm, key, int(time.time())),
        )
        self.db.commit()

    def set_genre(self, vid: str, genre: str):
        self.db.execute("UPDATE tracks SET genre = ? WHERE id = ?", (genre, vid))
        self.db.commit()

    def get(self, vid: str) -> dict | None:
        row = self.db.execute(f"SELECT {', '.join(COLUMNS)} FROM tracks WHERE id = ?", (vid,)).fetchone()
        return dict(zip(COLUMNS, row)) if row else None

    def set_analysed(self, vid: str, bpm: float | None, key: str):
        self.db.execute("INSERT OR REPLACE INTO analysed VALUES (?, ?, ?)", (vid, bpm, key))
        self.db.commit()

    def bpm_key(self, vid: str) -> tuple[float | None, str] | None:
        """What Mixxx said last, else what ytcrate found."""
        for table in ("tracks", "analysed"):
            row = self.db.execute(f"SELECT bpm, key FROM {table} WHERE id = ?", (vid,)).fetchone()
            if row and (row[0] or row[1]):
                return row[0], row[1] or ""
        return None

    def sync(self, mixxx: Mixxx) -> int:
        """Copy BPM and key from Mixxx for indexed files. Returns how many rows changed."""
        changed = 0
        for vid, path, bpm, key in self.db.execute("SELECT id, path, bpm, key FROM tracks").fetchall():
            found = mixxx.get(path)
            if found and found != (bpm, key or ""):
                self.db.execute("UPDATE tracks SET bpm = ?, key = ? WHERE id = ?", (*found, vid))
                changed += 1
        if changed:
            self.db.commit()
        return changed

    def close(self):
        self.db.close()


def format_bpm(bpm: float | None) -> str:
    if not bpm:
        return ""
    return f"{bpm:.0f}" if abs(bpm - round(bpm)) < 0.05 else f"{bpm:.1f}"
