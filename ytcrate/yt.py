"""yt-dlp command lines and parsing of their output. No Qt in here."""

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

CHANNEL = "https://www.youtube.com/@Roktoru/playlists"
SEARCH_FOLDER = "YouTube"
SEARCH_RESULTS = 30

PROGRESS = "ytcrate-progress "
DONE = "ytcrate-file "


@dataclass
class Playlist:
    title: str
    url: str


@dataclass
class Track:
    id: str
    title: str
    channel: str = ""
    duration: int | None = None
    playlist: str | None = None  # None = found by search
    index: int = 0

    @property
    def url(self):
        return f"https://www.youtube.com/watch?v={self.id}"

    @property
    def available(self):
        return self.title not in ("[Private video]", "[Deleted video]")


def ytdlp() -> str:
    return shutil.which("yt-dlp") or os.path.expanduser("~/.local/bin/yt-dlp")


def _base() -> list[str]:
    # IPv4: measured 1.6 s per track, over IPv6 11.8 s (2026-12-17)
    args = ["--ignore-config", "--no-update", "--force-ipv4"]
    if shutil.which("node"):
        args += ["--js-runtimes", "node"]
    return args


def list_args(url: str) -> list[str]:
    return [*_base(), "--flat-playlist", "-J", "--", url]


def search_url(text: str) -> str:
    """A search, or the video itself if the text is a YouTube link."""
    if re.match(r"https?://", text.strip()):
        return text.strip()
    return f"ytsearch{SEARCH_RESULTS}:{text.strip()}"


def parse_playlists(output: str) -> list[Playlist]:
    entries = json.loads(output).get("entries") or []
    return [Playlist(e.get("title") or e["id"], e["url"]) for e in entries]


def parse_tracks(output: str, playlist: str | None = None) -> list[Track]:
    data = json.loads(output)
    entries = data["entries"] if "entries" in data else [data]
    tracks = []
    for number, e in enumerate(entries, 1):
        # Searches also return channels and playlists: their ids are longer
        if not e or len(e.get("id") or "") != 11:
            continue
        channel = re.sub(r" - Topic$", "", e.get("channel") or e.get("uploader") or "")
        duration = int(e["duration"]) if e.get("duration") else None
        tracks.append(Track(e["id"], e.get("title") or e["id"], channel, duration, playlist, number))
    return tracks


# yt-dlp swaps characters that some file systems reject for look-alikes
_UNSAFE = {ord(c): chr(ord(c) + 0xFEE0) for c in '"*:<>?|'} | {ord("/"): "⧸", ord("\\"): "⧹"}


def folder_name(title: str) -> str:
    """A playlist title as a folder name, written the way yt-dlp does it."""
    return title.translate(_UNSAFE).strip() or "_"


def output_template(track: Track) -> str:
    """Path below the music folder."""
    if track.playlist is None:
        return f"{SEARCH_FOLDER}/%(title).150B [%(id)s].%(ext)s"
    # Same layout as the playlist command in the wiki (musik-fetch)
    folder = folder_name(track.playlist).replace("%", "%%")
    return f"{folder}/{track.index:03d} - %(title)s.%(ext)s"


def download_args(
    track: Track, music: Path, temp: Path, archived: bool, cookies: bool = False
) -> list[str]:
    args = [
        *_base(),
        *("-f", "ba", "-x", "--audio-format", "flac"),
        *("--embed-thumbnail", "--embed-metadata", "--no-playlist"),
        # Built in temp and moved when complete: no half files in the library
        *("-P", f"home:{music}", "-P", f"temp:{temp}"),
        *("-o", output_template(track)),
        *("--newline", "--progress"),
        *("--progress-template", f"download:{PROGRESS}%(progress._percent_str)s"),
        *("--print", f"after_move:{DONE}%(filepath)s"),
    ]
    # Only playlist tracks go into the shared archive. A track found by search
    # must not be skipped later when its playlist is fetched. If the id is in
    # the archive but the file is gone, yt-dlp would skip it: leave it out.
    if track.playlist is not None and not archived:
        args += ["--download-archive", str(Path(music) / "archive.txt")]
    if cookies:
        args += ["--cookies-from-browser", "firefox"]
    return [*args, "--", track.url]


def parse_line(line: str) -> tuple[str, object] | None:
    """("progress", 0-100) or ("file", path) for our own lines, else None."""
    line = line.strip()
    if line.startswith(PROGRESS.strip()):
        match = re.search(r"([\d.]+)%", line)
        return ("progress", int(float(match[1]))) if match else None
    if line.startswith(DONE):
        return "file", line[len(DONE) :]
    return None


def worth_retrying(stderr: str) -> bool:
    """YouTube answers about 1 in 10 downloads with a random 403; a new try works."""
    return "HTTP Error 403" in stderr or "timed out" in stderr


def error_text(stderr: str) -> str:
    errors = [l for l in stderr.splitlines() if l.startswith("ERROR:")]
    return (errors or stderr.strip().splitlines() or ["yt-dlp failed"])[-1].removeprefix("ERROR: ")
