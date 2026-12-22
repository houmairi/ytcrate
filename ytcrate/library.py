"""What is already on disk: maps YouTube video ids to files in the music folder.

Tags are read and written with mutagen for every format ytcrate downloads (M4A, Opus,
MP3, AIFF, FLAC) and the ones a music folder has besides (Ogg)."""

import json
import os
import re
import shutil
from pathlib import Path

import mutagen
from mutagen.id3 import COMM, ID3, TXXX
from mutagen.mp4 import MP4FreeForm, MP4Tags
from mutagen.oggopus import OggOpus

ID_IN_URL = re.compile(r"(?:v=|youtu\.be/|shorts/)([\w-]{11})")
# A comment that is only a video's link (yt-dlp writes it there in M4A and AIFF). In FLAC
# and Opus the comment is the description first, which can link other videos: not those.
LINK_ONLY = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([\w-]{11})(?:[&#][^\s;]*)?")
SUFFIXES = (".m4a", ".opus", ".ogg", ".mp3", ".aiff", ".aif", ".flac")
# yt-dlp writes the video's YouTube category into GENRE: that is no genre of the music
YOUTUBE_CATEGORIES = {
    "autos & vehicles", "comedy", "education", "entertainment", "film & animation", "gaming",
    "howto & style", "movies", "music", "news & politics", "nonprofits & activism",
    "people & blogs", "pets & animals", "science & technology", "shows", "sports", "trailers",
    "travel & events",
}
# Tag names (as in Vorbis comments, lower-case) and where M4A and ID3 (MP3, AIFF) keep them;
# any other name goes into a free-form atom / a TXXX frame of that name, like yt-dlp's "purl"
MP4_KEYS = {
    "title": "\xa9nam", "artist": "\xa9ART", "album": "\xa9alb", "albumartist": "aART",
    "date": "\xa9day", "genre": "\xa9gen", "composer": "\xa9wrt", "comment": "\xa9cmt",
    "description": "desc", "bpm": "tmpo",  # whole numbers; the key is free-form "initialkey"
}
ID3_KEYS = {
    "title": "TIT2", "artist": "TPE1", "album": "TALB", "albumartist": "TPE2", "date": "TDRC",
    "genre": "TCON", "composer": "TCOM", "tracknumber": "TRCK", "bpm": "TBPM", "initialkey": "TKEY",
}
FREEFORM = "----:com.apple.iTunes:"
# What ytcrate wrote into a file, as JSON {field: value}: such a field may be updated as long
# as it still holds that value; anything else in it came from the user or another program
MARK = "ytcrate"
OWN_FIELDS = ("artist", "title", "bpm", "initialkey")


def is_audio(path) -> bool:
    return str(path).lower().endswith(SUFFIXES)


def _open(path):
    """The mutagen file, or None if it is no audio file mutagen knows or is broken."""
    try:
        return mutagen.File(path)
    except Exception:  # mutagen raises its own errors, and struct / index errors on junk
        return None


def read_tags(path) -> dict[str, str]:
    """The tags of an audio file, keys lower-case as in Vorbis comments (the first value of
    each). Returns {} if unreadable."""
    audio = _open(path)
    try:
        return _tags_of(audio.tags) if audio is not None and audio.tags is not None else {}
    except Exception:
        return {}


def _tags_of(tags) -> dict[str, str]:
    found = {}
    if isinstance(tags, ID3):
        names = {frame: key for key, frame in ID3_KEYS.items()}
        later = {}  # comment frames: after a TXXX "comment" (which yt-dlp writes)
        for frame in tags.values():
            if frame.FrameID == "TXXX" and frame.text:
                found.setdefault(frame.desc.lower(), str(frame.text[0]))
            elif frame.FrameID == "COMM" and frame.text and frame.desc != "ID3v1 Comment":
                later.setdefault("comment", str(frame.text[0]))
            elif frame.FrameID in names and frame.text:
                value = frame.genres[0] if frame.FrameID == "TCON" and frame.genres else frame.text[0]
                found.setdefault(names[frame.FrameID], str(value))
        for key, value in later.items():
            found.setdefault(key, value)
    elif isinstance(tags, MP4Tags):
        names = {atom: key for key, atom in MP4_KEYS.items()}
        for atom, values in tags.items():
            key = names.get(atom) or (atom[len(FREEFORM):].lower() if atom.startswith(FREEFORM) else None)
            if key is None and atom == "trkn":
                key = "tracknumber"
            if key is None or not values:
                continue
            value = values[0]
            if isinstance(value, bytes):
                value = value.decode("utf-8", "replace")
            elif isinstance(value, tuple):
                value = str(value[0])
            found.setdefault(key, str(value))
    else:  # Vorbis comments (FLAC, Ogg): a list of (key, value)
        for key, value in tags:
            found.setdefault(key.lower(), value)
    return found


def audio_info(path) -> tuple[int, int, float] | None:
    """(sample rate, channels, seconds) of an audio file, or None if unreadable."""
    audio = _open(path)
    if audio is None:
        return None
    info = audio.info
    rate = getattr(info, "sample_rate", 0) or (48000 if isinstance(audio, OggOpus) else 0)
    if not rate:
        return None
    return rate, getattr(info, "channels", 0) or 0, float(getattr(info, "length", 0) or 0)


def real_genre(genre: str | None) -> str:
    """The genre, or "" if it is empty or only the YouTube category yt-dlp put there."""
    genre = (genre or "").strip()
    return "" if genre.lower() in YOUTUBE_CATEGORIES else genre


def set_genre(path, genre: str):
    """Write GENRE (replacing every GENRE there is) into an audio file. Raises OSError / ValueError."""
    set_tags(path, {"GENRE": genre})


def set_tags(path, tags: dict[str, str]):
    """Write tags (names in any case, as in Vorbis comments; "" removes one) into an audio
    file. Raises OSError / ValueError.

    Never a half-written file: the tags go into a copy next to it, which is then moved
    over it."""
    path = Path(path)
    audio = _open(path)
    if audio is None:
        raise ValueError("not an audio file with tags")
    temp = path.with_name(f".{path.name}.ytcrate-tmp")
    try:
        shutil.copyfile(path, temp)
        copy = type(audio)(temp)
        if copy.tags is None:
            copy.add_tags()
        for key, value in tags.items():
            _put(copy.tags, key.lower(), value)
        if isinstance(copy.tags, ID3):  # keep ID3v2.3 where it was, older players need it
            copy.save(v2_version=3 if copy.tags.version[:2] == (2, 3) else 4)
        else:
            copy.save()
        with open(temp, "r+b") as f:  # Windows: no fsync on a file opened only for reading
            os.fsync(f.fileno())
        shutil.copymode(path, temp)
        os.replace(temp, path)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    except Exception as e:
        temp.unlink(missing_ok=True)
        raise ValueError(str(e) or type(e).__name__) from e
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _put(tags, key: str, value: str):
    if isinstance(tags, ID3):
        if key == "comment":  # a COMM frame, what DJ software reads; ffmpeg wrote a TXXX
            for name, frame in list(tags.items()):
                if (frame.FrameID == "TXXX" and frame.desc.lower() == key) or (
                    frame.FrameID == "COMM" and frame.desc == ""
                ):
                    del tags[name]
            if value:
                tags.add(COMM(encoding=3, lang="eng", desc="", text=[value]))
            return
        if key in ID3_KEYS:
            tags.delall(ID3_KEYS[key])
            if value:
                tags.add(getattr(mutagen.id3, ID3_KEYS[key])(encoding=3, text=[value]))
            return
        for name, frame in list(tags.items()):
            if frame.FrameID == "TXXX" and frame.desc.lower() == key:
                del tags[name]
        if value:
            tags.add(TXXX(encoding=3, desc=key, text=[value]))
    elif isinstance(tags, MP4Tags):
        atom = MP4_KEYS.get(key)
        for name in list(tags.keys()):
            if name == atom or (name.startswith(FREEFORM) and name[len(FREEFORM):].lower() == key):
                del tags[name]
        if value:
            if atom == "tmpo":
                tags[atom] = [round(float(value))]
            elif atom:
                tags[atom] = [value]
            else:
                tags[FREEFORM + key] = [MP4FreeForm(value.encode())]
    elif value:
        tags[key.upper()] = [value]  # Vorbis comments: replaces the key in any case
    elif key in tags:
        del tags[key]


def bpm_text(bpm: float, whole: bool = False) -> str:
    """BPM as written into a file: "124", "123.97"; whole numbers only for M4A's tmpo."""
    if whole:
        return str(round(bpm))
    return f"{bpm:.2f}".rstrip("0").rstrip(".")


def whole_bpm(path) -> bool:
    """M4A keeps the BPM as a whole number (tmpo)."""
    return str(path).lower().endswith((".m4a", ".mp4"))


def own_mark(tags: dict[str, str]) -> dict[str, str]:
    """What ytcrate wrote into a file before ({} if nothing or unreadable)."""
    try:
        mark = json.loads(tags.get(MARK) or "{}")
    except ValueError:
        return {}
    return {str(k): str(v) for k, v in mark.items()} if isinstance(mark, dict) else {}


def own_tags(tags: dict[str, str], values: dict[str, str], ours=()) -> dict[str, str]:
    """The tag changes that put values (artist, title, bpm, initialkey) into a file with
    these tags, never over a value from someone else: a field is written only when it is
    empty or still holds what ytcrate wrote there (see MARK). ours: fields that are ytcrate's
    whatever they hold (yt-dlp's artist and title in a file just downloaded).

    Returns {} if nothing changes, else the fields to write and the updated mark."""
    mark = own_mark(tags)
    changes = {}
    for field, value in values.items():
        current = tags.get(field, "").strip()
        if not value or not (field in ours or not current or mark.get(field) == current):
            continue
        if current != value:
            changes[field] = value
        if mark.get(field) != value:
            mark[field] = value
            changes[MARK] = ""
    if MARK in changes:
        changes[MARK] = json.dumps(mark, ensure_ascii=False, sort_keys=True)
    return changes


def write_own(path, values: dict[str, str]) -> list[str]:
    """Write values into a file as own_tags allows. Returns the fields written (a field that
    holds the value already counts). Raises OSError / ValueError."""
    tags = read_tags(path)
    if not tags and _open(path) is None:
        raise ValueError("not an audio file with tags")
    changes = own_tags(tags, values)
    if changes:
        set_tags(path, changes)
    mark = own_mark({**tags, **changes})
    return [f for f, v in values.items() if v and mark.get(f) == v]


def video_id(path, tags: dict[str, str] | None = None) -> str | None:
    """The YouTube id yt-dlp stored in the file: --embed-metadata writes the link into
    "purl" (FLAC, Opus, MP3, AIFF) and into the comment (M4A has no "purl")."""
    tags = read_tags(path) if tags is None else tags
    if match := ID_IN_URL.search(tags.get("purl", "")):
        return match[1]
    match = LINK_ONLY.fullmatch(tags.get("comment", "").strip())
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
                if is_audio(name) and not name.startswith("."):
                    path = os.path.join(folder, name)
                    tags = read_tags(path)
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
            self.genres[path] = read_tags(path).get("genre", "")
        return real_genre(self.genres[path])

    def set_genre(self, path: str, genre: str):
        """Write the genre into the file. Raises OSError / ValueError."""
        set_genre(path, genre)
        self.genres[path] = genre
