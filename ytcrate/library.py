"""What is already on disk: maps YouTube video ids to files in the music folder."""

import os
import re
import shutil
import struct
from pathlib import Path

ID_IN_URL = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")
STREAMINFO, PADDING, VORBIS_COMMENT = 0, 1, 4
NEW_PADDING = 8192  # left in a file that had to be rewritten, for the next tag change
# yt-dlp writes the video's YouTube category into GENRE: that is no genre of the music
YOUTUBE_CATEGORIES = {
    "autos & vehicles", "comedy", "education", "entertainment", "film & animation", "gaming",
    "howto & style", "movies", "music", "news & politics", "nonprofits & activism",
    "people & blogs", "pets & animals", "science & technology", "shows", "sports", "trailers",
    "travel & events",
}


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


def real_genre(genre: str | None) -> str:
    """The genre, or "" if it is empty or only the YouTube category yt-dlp put there."""
    genre = (genre or "").strip()
    return "" if genre.lower() in YOUTUBE_CATEGORIES else genre


def set_genre(path, genre: str):
    """Write GENRE (replacing every GENRE there is) into a FLAC file. Raises OSError / ValueError.

    Like metaflac: the tags are rewritten in place if they fit into the space of the old
    ones plus the padding, else the file is written anew next to it and moved over it.
    """
    set_tags(path, {"GENRE": genre})


def set_tags(path, tags: dict[str, str]):
    path = Path(path)
    with open(path, "rb") as f:
        if f.read(4) != b"fLaC":
            raise ValueError("not a FLAC file")
        blocks, last = [], False
        while not last:
            head = f.read(4)
            if len(head) < 4:
                raise ValueError("broken FLAC header")
            last = bool(head[0] & 0x80)
            size = int.from_bytes(head[1:], "big")
            data = f.read(size)
            if len(data) < size:
                raise ValueError("broken FLAC header")
            blocks.append((head[0] & 0x7F, data))
        audio = f.tell()
    if not blocks or blocks[0][0] != STREAMINFO:
        raise ValueError("broken FLAC header")
    old = next((data for kind, data in blocks if kind == VORBIS_COMMENT), None)
    comment = _build_comments(old, tags)
    if len(comment) >= 1 << 24:
        raise ValueError("tags too long")
    kept = [(kind, data) for kind, data in blocks if kind not in (PADDING, VORBIS_COMMENT)]
    kept.insert(1, (VORBIS_COMMENT, comment))
    used = sum(4 + len(data) for _, data in kept)
    room = audio - 4 - used
    if room == 0 or 4 <= room < (1 << 24) + 4:
        if room:
            kept.append((PADDING, bytes(room - 4)))
        with open(path, "r+b") as f:
            f.seek(4)
            f.write(_blocks(kept))
        return
    kept.append((PADDING, bytes(NEW_PADDING)))
    temp = path.with_name(f".{path.name}.ytcrate-tmp")
    try:
        with open(path, "rb") as source, open(temp, "wb") as target:
            target.write(b"fLaC" + _blocks(kept))
            source.seek(audio)
            shutil.copyfileobj(source, target, 1 << 20)
            target.flush()
            os.fsync(target.fileno())
        shutil.copymode(path, temp)
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _blocks(blocks) -> bytes:
    out = bytearray()
    for number, (kind, data) in enumerate(blocks):
        last = 0x80 if number == len(blocks) - 1 else 0
        out += bytes([kind | last]) + len(data).to_bytes(3, "big") + data
    return bytes(out)


def _build_comments(old: bytes | None, tags: dict[str, str]) -> bytes:
    """A VORBIS_COMMENT block: the old one with the given keys replaced (keys: any case)."""
    vendor, entries = b"ytcrate", []
    if old is not None:
        try:
            size = struct.unpack_from("<I", old, 0)[0]
            vendor = old[4 : 4 + size]
            pos = 4 + size
            count = struct.unpack_from("<I", old, pos)[0]
            pos += 4
            for _ in range(count):
                size = struct.unpack_from("<I", old, pos)[0]
                entry = old[pos + 4 : pos + 4 + size]
                if len(entry) < size:
                    raise ValueError("broken tags")
                entries.append(entry)
                pos += 4 + size
        except struct.error as e:
            raise ValueError("broken tags") from e
    replaced = {key.upper() for key in tags}
    entries = [e for e in entries if e.partition(b"=")[0].decode("ascii", "replace").upper() not in replaced]
    entries += [f"{key}={value}".encode() for key, value in tags.items() if value]
    return b"".join(
        [struct.pack("<I", len(vendor)), vendor, struct.pack("<I", len(entries))]
        + [struct.pack("<I", len(e)) + e for e in entries]
    )


def video_id(path, tags: dict[str, str] | None = None) -> str | None:
    """The YouTube id yt-dlp stored in the file (--embed-metadata writes it to "purl")."""
    match = ID_IN_URL.search((flac_tags(path) if tags is None else tags).get("purl", ""))
    return match[1] if match else None


class Library:
    def __init__(self, music: Path):
        self.music = Path(music)
        self.archive_file = self.music / "archive.txt"
        self.files: dict[str, str] = {}
        self.genres: dict[str, str] = {}  # file path -> its genre tag ("" or a YouTube category: none)
        self.archived: set[str] = set()

    def scan(self):
        files, genres = {}, {}
        for folder, _, names in os.walk(self.music):
            for name in sorted(names):
                if name.lower().endswith(".flac"):
                    path = os.path.join(folder, name)
                    tags = flac_tags(path)
                    if vid := video_id(path, tags):
                        files.setdefault(vid, path)
                        genres[path] = tags.get("genre", "")
        self.files, self.genres = files, genres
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

    def genre(self, path: str) -> str:
        """The file's real genre ("" for none or a YouTube category); read on first ask."""
        if path not in self.genres:
            self.genres[path] = flac_tags(path).get("genre", "")
        return real_genre(self.genres[path])

    def set_genre(self, path: str, genre: str):
        """Write the genre into the file. Raises OSError / ValueError."""
        set_genre(path, genre)
        self.genres[path] = genre
