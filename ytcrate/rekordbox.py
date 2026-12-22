"""ytcrate's crates as a rekordbox XML file. No Qt in here.

Rekordbox's own database (master.db, encrypted since v6) is never touched. Instead ytcrate
keeps one XML file in the format Rekordbox imports ("rekordbox xml" in its sidebar):

- COLLECTION: one TRACK per downloaded crate track (a file in two crates once), with its
  name, artist, genre, length, BPM, key and location as a file://localhost/ URI.
- PLAYLISTS: a folder "ytcrate" with one playlist per crate, tracks in the crate's order.
  Tracks not downloaded yet are left out.

The file is written to a temp file and moved over the old one, and only when its content
changes: Rekordbox reads it when its "rekordbox xml" tree is refreshed, so it never sees
half a file and a running Rekordbox is no problem.
"""

import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import quote

from . import mix
from .crates import Entry, entries
from .library import audio_info, read_tags, real_genre

FILE_NAME = "ytcrate-rekordbox.xml"  # in the music folder
FOLDER = "ytcrate"  # the playlist folder in Rekordbox
PRODUCT = {"Name": "ytcrate", "Version": "1", "Company": "ytcrate"}
KINDS = {  # file suffix -> Rekordbox's "Kind"
    ".mp3": "MP3 File", ".m4a": "M4A File", ".mp4": "M4A File", ".aac": "M4A File",
    ".aiff": "AIFF File", ".aif": "AIFF File", ".wav": "WAV File", ".flac": "FLAC File",
    ".ogg": "OGG File", ".opus": "OPUS File",
}
# Keys as Rekordbox spells them (its key list: Dbm and Abm, not C#m and G#m), by Camelot code
KEYS = {
    (1, "A"): "Abm", (2, "A"): "Ebm", (3, "A"): "Bbm", (4, "A"): "Fm", (5, "A"): "Cm", (6, "A"): "Gm",
    (7, "A"): "Dm", (8, "A"): "Am", (9, "A"): "Em", (10, "A"): "Bm", (11, "A"): "F#m", (12, "A"): "Dbm",
    (1, "B"): "B", (2, "B"): "F#", (3, "B"): "Db", (4, "B"): "Ab", (5, "B"): "Eb", (6, "B"): "Bb",
    (7, "B"): "F", (8, "B"): "C", (9, "B"): "G", (10, "B"): "D", (11, "B"): "A", (12, "B"): "E",
}
NOT_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")  # characters XML 1.0 can't hold


@dataclass
class Track:
    """A TRACK of the collection."""
    path: str
    name: str
    artist: str = ""
    genre: str = ""
    seconds: int = 0
    bpm: float | None = None
    key: str = ""  # as Rekordbox spells it, "" if unknown
    size: int = 0
    sample_rate: int = 0
    added: str = ""  # yyyy-mm-dd


def tonality(key: str) -> str:
    """A key (Am, C#m, 8A, A minor …) as Rekordbox spells it, "" if it is no key."""
    code = mix.camelot(key)
    return KEYS[code] if code else ""


def location(path: str, windows: bool | None = None) -> str:
    """The file://localhost/ URI Rekordbox wants: C:/… on Windows, percent-encoded UTF-8."""
    windows = os.name == "nt" if windows is None else windows
    if windows:
        text = PureWindowsPath(path).as_posix()  # C:/Users/…
    else:
        text = PurePosixPath(path).as_posix().lstrip("/")
    return "file://localhost/" + quote(text, safe="/:")


def track(entry: Entry, bpm_key=None) -> Track:
    """What the XML says about a downloaded file: its tags first, then what ytcrate knows.

    bpm_key(entry) gives (BPM, key) known from Mixxx or ytcrate's index, or None; the
    file's own BPM and key tags fill what it leaves open."""
    tags = read_tags(entry.path)
    info = audio_info(entry.path)
    bpm, key = (bpm_key(entry) if bpm_key else None) or (None, "")
    if not bpm:
        try:
            bpm = float(tags.get("bpm", "").replace(",", ".")) or None
        except ValueError:
            bpm = None
    key = tonality(key) or tonality(tags.get("initialkey", "")) or tonality(tags.get("key", ""))
    try:
        stat = os.stat(entry.path)
        size, added = stat.st_size, time.strftime("%Y-%m-%d", time.localtime(stat.st_mtime))
    except OSError:
        size, added = 0, ""
    seconds = round(info[2]) if info else 0
    seconds = seconds or round(entry.duration or 0)
    return Track(
        path=entry.path,
        name=tags.get("title") or entry.title or Path(entry.path).stem,
        artist=tags.get("artist") or entry.artist,
        genre=real_genre(tags.get("genre")),
        seconds=seconds,
        bpm=bpm if bpm and bpm > 0 else None,
        key=key,
        size=size,
        sample_rate=info[0] if info else 0,
        added=added,
    )


def _clean(text) -> str:
    return NOT_XML.sub("", str(text))


def build(crates: dict[str, list[Track]], windows: bool | None = None) -> bytes:
    """The XML for crates (name -> tracks in order), in the order given."""
    ids: dict[str, int] = {}  # path -> TrackID
    tracks: list[Track] = []
    for crate in crates.values():
        for item in crate:
            if item.path not in ids:
                ids[item.path] = len(ids) + 1
                tracks.append(item)
    root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
    ET.SubElement(root, "PRODUCT", PRODUCT)
    collection = ET.SubElement(root, "COLLECTION", Entries=str(len(tracks)))
    for item in tracks:
        attributes = {
            "TrackID": str(ids[item.path]),
            "Name": item.name,
            "Artist": item.artist,
            "Genre": item.genre,
            "Kind": KINDS.get(Path(item.path).suffix.lower(), Path(item.path).suffix.lstrip(".").upper() + " File"),
            "Size": str(item.size),
            "TotalTime": str(item.seconds),
            "DateAdded": item.added,
            "SampleRate": str(item.sample_rate),
            "AverageBpm": f"{item.bpm:.2f}" if item.bpm else "",
            "Tonality": item.key,
            "Location": location(item.path, windows),
        }
        ET.SubElement(collection, "TRACK", {k: _clean(v) for k, v in attributes.items() if v and v != "0"})
    playlists = ET.SubElement(root, "PLAYLISTS")
    top = ET.SubElement(playlists, "NODE", Type="0", Name="ROOT", Count="1")
    folder = ET.SubElement(top, "NODE", Type="0", Name=FOLDER, Count=str(len(crates)))
    for name, crate in crates.items():
        keys = list(dict.fromkeys(ids[item.path] for item in crate))
        node = ET.SubElement(folder, "NODE", Name=_clean(name), Type="1", KeyType="0", Entries=str(len(keys)))
        for key in keys:
            ET.SubElement(node, "TRACK", Key=str(key))
    ET.indent(root)
    # the declaration as Rekordbox writes it (ElementTree's has single quotes)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="utf-8") + b"\n"


def write(file: Path, crates: dict[str, list[Track]], windows: bool | None = None) -> bool:
    """Write the XML if it differs from the file. True if the file changed. Raises OSError."""
    file = Path(file)
    data = build(crates, windows)
    try:
        if file.read_bytes() == data:
            return False
    except OSError:
        pass
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_name(f".{file.name}.tmp")
    try:
        temp.write_bytes(data)
        os.replace(temp, file)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
    return True


def write_crates(file: Path, crate_list, file_of=None, bpm_key=None, windows: bool | None = None) -> bool:
    """write() for a list of crates.Crate; bpm_key(Entry) as in track()."""
    known: dict[str, Track] = {}  # a file in two crates is read once

    def get(entry):
        if entry.path not in known:
            known[entry.path] = track(entry, bpm_key)
        return known[entry.path]

    return write(file, {c.name: [get(e) for e in entries(c, file_of)] for c in crate_list}, windows)
