"""What is already on disk: maps YouTube video ids to files in the music folder."""

import os
import re
import struct
from pathlib import Path

ID_IN_URL = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")
VORBIS_COMMENT = 4


def flac_tags(path) -> dict[str, str]:
    """Read the tags of a FLAC file (keys lower-case). Returns {} if unreadable."""
    try:
        with open(path, "rb") as f:
            if f.read(4) != b"fLaC":
                return {}
            last = False
            while not last:
                head = f.read(4)
                if len(head) < 4:
                    return {}
                last = bool(head[0] & 0x80)
                size = int.from_bytes(head[1:], "big")
                if head[0] & 0x7F == VORBIS_COMMENT:
                    return _parse_comments(f.read(size))
                f.seek(size, os.SEEK_CUR)
    except (OSError, struct.error, IndexError):
        pass
    return {}


def flac_info(path) -> tuple[int, int, float] | None:
    """(sample rate, channels, seconds) from a FLAC file's STREAMINFO, or None if unreadable."""
    try:
        with open(path, "rb") as f:
            head = f.read(8)
            data = f.read(34)
    except OSError:
        return None
    if len(head) < 8 or head[:4] != b"fLaC" or head[4] & 0x7F != 0 or len(data) < 34:
        return None
    bits = int.from_bytes(data[10:18], "big")  # 20 rate, 3 channels-1, 5 bits-1, 36 samples
    rate, channels, samples = bits >> 44, ((bits >> 41) & 0x7) + 1, bits & 0xFFFFFFFFF
    if not rate:
        return None
    return rate, channels, samples / rate


def _parse_comments(data: bytes) -> dict[str, str]:
    def u32(pos):
        return struct.unpack_from("<I", data, pos)[0]

    pos = 4 + u32(0)  # skip the vendor string
    count = u32(pos)
    pos += 4
    tags = {}
    for _ in range(count):
        size = u32(pos)
        key, _, value = data[pos + 4 : pos + 4 + size].decode("utf-8", "replace").partition("=")
        tags.setdefault(key.lower(), value)
        pos += 4 + size
    return tags


def video_id(path) -> str | None:
    """The YouTube id yt-dlp stored in the file (--embed-metadata writes it to "purl")."""
    match = ID_IN_URL.search(flac_tags(path).get("purl", ""))
    return match[1] if match else None


class Library:
    def __init__(self, music: Path):
        self.music = Path(music)
        self.archive_file = self.music / "archive.txt"
        self.files: dict[str, str] = {}
        self.archived: set[str] = set()

    def scan(self):
        files = {}
        for folder, _, names in os.walk(self.music):
            for name in sorted(names):
                if name.lower().endswith(".flac"):
                    path = os.path.join(folder, name)
                    if vid := video_id(path):
                        files.setdefault(vid, path)
        self.files = files
        self.read_archive()

    def read_archive(self):
        try:
            lines = self.archive_file.read_text().splitlines()
        except FileNotFoundError:
            lines = []
        self.archived = {p[1] for p in map(str.split, lines) if len(p) == 2 and p[0] == "youtube"}

    def path(self, vid: str) -> str | None:
        """The file for a video, or None. Forgets files that were deleted meanwhile."""
        path = self.files.get(vid)
        if path and not os.path.exists(path):
            del self.files[vid]
            return None
        return path
