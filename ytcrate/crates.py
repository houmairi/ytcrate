"""Own crates: M3U files in <music>/Playlists that other players can read too. No Qt in here.

Each track gets a "#YTCRATE:{json}" comment with its video id and where it came from, so a
track not downloaded yet can be fetched later into the folder its source uses. A downloaded
track also gets "#EXTINF" and its path relative to the M3U file; a missing one has only the
comment, so other players skip it. Entries other tools wrote (no ytcrate comment, no YouTube
id in the file) are kept at the end.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import yt
from .library import read_tags, video_id

FOLDER = "Playlists"  # in the music folder
SUFFIX = ".m3u"
TAG = "#YTCRATE:"
EXTINF = "#EXTINF:"


@dataclass
class Crate:
    file: Path
    tracks: list[yt.Track] = field(default_factory=list)
    paths: dict[str, str] = field(default_factory=dict)  # video id -> file as last written
    foreign: list[str] = field(default_factory=list)  # lines of entries without a video id

    @property
    def name(self) -> str:
        return self.file.stem

    def ids(self) -> set[str]:
        return {t.id for t in self.tracks}

    def add(self, tracks: list[yt.Track]) -> int:
        """Append copies of tracks not in the crate yet. Returns how many were added."""
        known, added = self.ids(), 0
        for track in tracks:
            if track.id not in known:
                known.add(track.id)
                self.tracks.append(yt.Track.from_dict(track.to_dict()))
                added += 1
        return added

    def remove(self, rows: list[int]):
        for row in sorted(set(rows), reverse=True):
            if 0 <= row < len(self.tracks):
                del self.tracks[row]

    def move(self, rows: list[int], target: int) -> list[int]:
        """Move rows (kept in their order) before row target; returns their new rows."""
        rows = sorted({r for r in rows if 0 <= r < len(self.tracks)})
        moving = [self.tracks[r] for r in rows]
        target -= sum(1 for r in rows if r < target)
        rest = [t for r, t in enumerate(self.tracks) if r not in rows]
        target = max(0, min(target, len(rest)))
        self.tracks = rest[:target] + moving + rest[target:]
        return list(range(target, target + len(moving)))

    def save(self, file_of=lambda vid: None):
        """Write the M3U; file_of(video id) gives the downloaded file, if any."""
        folder = self.file.parent
        lines = ["#EXTM3U"]
        paths = {}
        for track in self.tracks:
            lines.append(TAG + json.dumps(track.to_dict(), ensure_ascii=False, separators=(",", ":")))
            path = file_of(track.id) or self.paths.get(track.id)
            if path and os.path.exists(path):
                paths[track.id] = path
                name = f"{track.channel} - {track.title}" if track.channel else track.title
                lines.append(f"{EXTINF}{track.duration or -1},{name}")
                try:
                    lines.append(Path(os.path.relpath(path, folder)).as_posix())
                except ValueError:  # Windows: on another drive than the crate
                    lines.append(Path(path).as_posix())
        lines += self.foreign
        folder.mkdir(parents=True, exist_ok=True)
        temp = self.file.with_name(f".{self.file.name}.tmp")
        temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(temp, self.file)
        self.paths = paths


def load(file: Path) -> Crate:
    crate = Crate(Path(file))
    folder = crate.file.parent
    pending: yt.Track | None = None  # a "#YTCRATE" line waiting for its path
    extinf = ""

    def flush():
        nonlocal pending
        if pending is not None and pending.id not in crate.ids():
            crate.tracks.append(pending)
        pending = None

    for line in crate.file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith(TAG):
            flush()
            try:
                pending = yt.Track.from_dict(json.loads(line[len(TAG):]))
            except (ValueError, KeyError, TypeError, AttributeError):
                pending = None
            extinf = ""
        elif line.startswith(EXTINF):
            extinf = line
        elif line and not line.startswith("#"):
            path = os.path.normpath(folder / Path(line).expanduser())
            if pending is None:  # written by another tool: a YouTube file we know?
                tags = read_tags(path)
                vid = video_id(path, tags)
                if vid is None:
                    crate.foreign += [extinf, line] if extinf else [line]
                else:
                    title = tags.get("title") or extinf.partition(",")[2] or Path(path).stem
                    pending = yt.Track(vid, title, tags.get("artist", ""))
            if pending is not None:
                crate.paths[pending.id] = path
            flush()
            extinf = ""
    flush()
    return crate


@dataclass
class Entry:
    """A downloaded track of a crate: its file and what ytcrate knows about it."""
    path: str
    title: str = ""
    artist: str = ""
    duration: float | None = None
    id: str = ""  # the video id


def entries(crate: Crate, file_of=None) -> list[Entry]:
    """The downloaded tracks of a crate in its order. file_of(video id) gives the file."""
    found = []
    for track in crate.tracks:
        path = (file_of and file_of(track.id)) or crate.paths.get(track.id)
        if path and os.path.isfile(path):
            found.append(Entry(os.path.abspath(path), track.title, track.channel, track.duration, track.id))
    return found


def file_for(music: Path, name: str) -> Path:
    """The M3U for a crate name; characters a file name can't have are swapped like yt-dlp does."""
    name = yt.folder_name(name).lstrip(".") or "_"
    return Path(music) / FOLDER / f"{name}{SUFFIX}"


def load_all(music: Path) -> list[Crate]:
    folder = Path(music) / FOLDER
    files = sorted(folder.glob(f"*{SUFFIX}"), key=lambda f: f.stem.lower()) if folder.is_dir() else []
    crates = []
    for file in files:
        try:
            crates.append(load(file))
        except OSError:
            pass
    return crates
