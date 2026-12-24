"""yt-dlp command lines and parsing of their output. No Qt in here."""

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote_plus, unquote

from . import thumbs, ytdlp_fetch
from .system import WINDOWS, no_window

# Browsers yt-dlp can take cookies from (--cookies-from-browser), as shown in the menu
COOKIE_BROWSERS = {
    "firefox": "Firefox", "chrome": "Chrome", "chromium": "Chromium", "edge": "Edge",
    "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi", "safari": "Safari",
}
SEARCH_FOLDER = "YouTube"
SEARCH_RESULTS = 30
# Playlists of other channels (genre browser): own folder, no archive.txt
FOLLOWED_FOLDER = "Followed"
GENRE_RESULTS = 40
PLAYLIST_FILTER = "EgIQAw%3D%3D"  # YouTube search filter "Type: Playlist"
GENRES = [
    "House", "Deep House", "Afro House", "Tech House", "Progressive House",
    "Melodic Techno", "Techno", "Minimal", "Drum & Bass", "UK Garage",
    "Amapiano", "Hip-Hop", "R&B", "Soul", "Funk", "Disco", "Nu Disco",
    "Lo-Fi", "Ambient",
]

# Track radio ("Similar tracks"): YouTube's mix of the seed plus the mixes of a
# few tracks by other artists from it, merged
RADIO_SIZE = 25
RADIO_FETCH = 40  # entries read per mix
RADIO_EXTRA_SEEDS = 2
RADIO_PER_CHANNEL = 4

# File formats of new downloads (Options → "File format"): label, menu tip, yt-dlp args.
# --embed-metadata puts the video's link into "purl" (and the comment in M4A), which
# is how a file is recognised later
FORMATS = {
    "m4a": (
        "M4A (AAC)",
        "YouTube's AAC stream as it is, no re-encoding (without one: AAC 256 kbps). "
        "Plays in Rekordbox, Serato, Traktor, Mixxx, Engine DJ and on CDJs",
        ["-f", "ba[ext=m4a]/ba", "-x", "--audio-format", "m4a", "--audio-quality", "256K",
         "--embed-thumbnail"],
    ),
    "opus": (
        "Opus (original)",
        "YouTube's best stream as it is, no re-encoding. Plays in Mixxx, not in Rekordbox or on CDJs",
        ["-f", "ba[acodec=opus]/ba", "-x", "--audio-format", "opus", "--embed-thumbnail"],
    ),
    "mp3": (
        "MP3 320",
        "Re-encoded to MP3 320 kbps: a second lossy step. Plays everywhere",
        ["-f", "ba", "-x", "--audio-format", "mp3", "--audio-quality", "320K", "--embed-thumbnail"],
    ),
    "aiff": (
        "AIFF",
        "Decoded, uncompressed (~10 MB/min): no further loss, no quality gained. Plays "
        "everywhere, also on old CDJs",
        # Not an --audio-format; ffmpeg writes AIFF tags (ID3) only when asked; yt-dlp
        # can't embed a thumbnail in AIFF and fails if asked to
        ["-f", "ba", "--recode-video", "aiff",
         "--postprocessor-args", "Metadata+ffmpeg_o:-write_id3v2 1"],
    ),
    "flac": (
        "FLAC",
        "Decoded, lossless (~5-6 MB/min): keeps YouTube's lossy audio exactly, no quality "
        "gained. Most DJ software, CDJ-2000NXS2 and newer",
        ["-f", "ba", "-x", "--audio-format", "flac", "--embed-thumbnail"],
    ),
}
DEFAULT_FORMAT = "m4a"

PROGRESS = "ytcrate-progress "
DONE = "ytcrate-file "
META = "ytcrate-meta "  # what YouTube knows of the music: artist and track, if anything
COUNT = "ytcrate-count "
LIST_ID = re.compile(r"[?&]list=([\w-]+)")


@dataclass
class Playlist:
    title: str
    url: str
    channel: str = ""
    count: int | None = None  # tracks; None = not known (yet)
    followed: bool = False  # another channel's playlist: goes to Followed/
    genre: str = ""  # the genre it was found under, if any
    thumbnail: str = ""  # its picture on YouTube's image servers, "" = none known (covers.py)

    @property
    def id(self) -> str:
        match = LIST_ID.search(self.url)
        return match[1] if match else self.url

    def to_dict(self) -> dict:
        data = {"url": self.url, "title": self.title, "channel": self.channel, "genre": self.genre}
        return data | ({"thumbnail": self.thumbnail} if self.thumbnail else {})

    @classmethod
    def from_dict(cls, data: dict) -> "Playlist":
        return cls(
            str(data.get("title") or data["url"]), str(data["url"]),
            str(data.get("channel") or ""), followed=True, genre=str(data.get("genre") or ""),
            thumbnail=thumbnail_url(data),
        )


@dataclass
class Track:
    id: str
    title: str
    channel: str = ""
    duration: int | None = None
    playlist: str | None = None  # None = found by search
    index: int = 0
    followed: bool = False  # from another channel's playlist
    source: str = ""  # the playlist or search it was listed in
    genre: str = ""

    @property
    def url(self):
        return f"https://www.youtube.com/watch?v={self.id}"

    @property
    def available(self):
        return self.title not in ("[Private video]", "[Deleted video]")

    def to_dict(self) -> dict:
        """Everything needed to download it later into the same folder (crates keep this)."""
        data = {"id": self.id, "title": self.title, "channel": self.channel}
        if self.duration:
            data["duration"] = self.duration
        if self.playlist is not None:
            data |= {"playlist": self.playlist, "index": self.index}
        if self.followed:
            data["followed"] = True
        data |= {k: v for k, v in (("source", self.source), ("genre", self.genre)) if v}
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        duration = data.get("duration")
        playlist = data.get("playlist")
        return cls(
            str(data["id"]), str(data.get("title") or data["id"]), str(data.get("channel") or ""),
            int(duration) if isinstance(duration, (int, float)) and duration else None,
            None if playlist is None else str(playlist), int(data.get("index") or 0),
            bool(data.get("followed")), str(data.get("source") or ""), str(data.get("genre") or ""),
        )


# ytcrate's own yt-dlp (see ytdlp_fetch) lives in this folder; the window sets it at start
own_folder: Path | None = None
_found: "Ytdlp | None | bool" = False  # False = not looked for yet


@dataclass
class Ytdlp:
    path: str
    version: str = ""  # "" = not known
    own: bool = False  # the one ytcrate set up (in own_folder)


def version_key(version: str) -> tuple[int, ...]:
    """yt-dlp versions are dates: 2026.08.19, nightlies add a time (2026.08.19.232435)."""
    return tuple(int(part) for part in re.findall(r"\d+", version))


def ytdlp_version(path: str) -> str | None:
    """`yt-dlp --version`, None if it does not run."""
    try:
        result = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=60, **no_window())
    except (OSError, subprocess.SubprocessError):
        return None
    out = result.stdout.strip()
    return out.splitlines()[-1] if result.returncode == 0 and out else None


def own_ytdlp(folder: Path) -> Path:
    return Path(folder) / ytdlp_fetch.binary_name()


def system_ytdlp() -> str | None:
    """A yt-dlp the user installed: on PATH (yt-dlp.exe on Windows), or pip's ~/.local/bin."""
    path = shutil.which("yt-dlp") or ("" if WINDOWS else os.path.expanduser("~/.local/bin/yt-dlp"))
    return path if path and os.path.isfile(path) and os.access(path, os.X_OK) else None


def find_ytdlp(folder: Path | None, system: str | None = None, version_of=ytdlp_version) -> Ytdlp | None:
    """The yt-dlp to run: ytcrate's own copy in folder first, the system's one if it is newer.

    system: the user's yt-dlp (system_ytdlp()); None if nothing usable is there."""
    own = None
    if folder is not None and own_ytdlp(folder).is_file():
        path = own_ytdlp(folder)
        stamp = path.with_name(path.name + ytdlp_fetch.VERSION_SUFFIX)
        version = stamp.read_text().strip() if stamp.is_file() else version_of(str(path)) or ""
        own = Ytdlp(str(path), version, own=True)
    other = None
    if system:
        version = version_of(system)
        if version is not None:  # one that does not even tell its version is broken
            other = Ytdlp(system, version)
    if own and other:
        newer = other.version and own.version and version_key(other.version) > version_key(own.version)
        return other if newer else own
    return own or other


def ytdlp_info(refresh: bool = False) -> Ytdlp | None:
    """The yt-dlp in use (looked for once; refresh=True after it was set up)."""
    global _found
    if refresh or _found is False:
        _found = find_ytdlp(own_folder, system_ytdlp())
    return _found or None


def ytdlp() -> str:
    found = ytdlp_info()
    return found.path if found else "yt-dlp"  # not there: the process fails to start


def ytdlp_command() -> list[str]:
    """The program and first arguments yt-dlp runs with (tests: Python and a stand-in script)."""
    return [ytdlp()]


def js_runtime() -> str | None:
    """The JavaScript runtime yt-dlp uses for YouTube ("deno" or "node"), None if there is none."""
    return next((name for name in ("deno", "node") if shutil.which(name)), None)


def _base(cookies: str = "") -> list[str]:
    """cookies: the browser to take YouTube's cookies from ("" = none)."""
    # IPv4: measured 1.6 s per track, over IPv6 11.8 s (2026-12-17)
    args = ["--ignore-config", "--no-update", "--force-ipv4"]
    # yt-dlp needs a JavaScript runtime for YouTube; it only enables deno by default
    if shutil.which("node"):
        args += ["--js-runtimes", "node"]
    if cookies:
        args += ["--cookies-from-browser", cookies]
    if WINDOWS:  # it would write file names in the ANSI code page; ytcrate reads UTF-8
        args += ["--encoding", "utf-8"]
    return args


_HANDLE = re.compile(r"@?([\w.\-·]+)")
_CHANNEL_LINK = re.compile(
    r"(?:https?://)?(?:(?:www|m|music)\.)?youtube\.com/"
    r"(@[^/?#]+|(?:channel|c|user)/[^/?#]+)(?:[/?#]\S*)?",
    re.IGNORECASE,
)


def channel_url(text: str) -> str | None:
    """The playlists page of a channel given as @handle, channel link or its playlists link.

    "" for an empty text (no channel), None if it is not a channel."""
    text = unquote(text.strip())
    if not text:
        return ""
    if match := _HANDLE.fullmatch(text):
        return f"https://www.youtube.com/@{match[1]}/playlists"
    if match := _CHANNEL_LINK.fullmatch(text):
        return f"https://www.youtube.com/{match[1]}/playlists"
    return None


def channel_name(url: str) -> str:
    """"@handle" (or the channel path) of a stored channel_url."""
    return url.removeprefix("https://www.youtube.com/").removesuffix("/playlists")


def list_args(url: str, cookies: str = "") -> list[str]:
    return [*_base(cookies), "--flat-playlist", "-J", "--", url]


def search_url(text: str) -> str:
    """A search, or the video itself if the text is a YouTube link."""
    if re.match(r"https?://", text.strip()):
        return text.strip()
    return f"ytsearch{SEARCH_RESULTS}:{text.strip()}"


def playlist_link(text: str) -> str | None:
    """The playlist URL if the text is a YouTube link to a playlist (not a mix), else None."""
    text = text.strip()
    match = LIST_ID.search(text)
    if not re.match(r"https?://([\w-]+\.)?(youtube\.com|youtu\.be)/", text) or not match:
        return None
    if match[1].startswith("RD"):  # mixes are endless radio lists
        return None
    return f"https://www.youtube.com/playlist?list={match[1]}"


THUMBNAIL_SIDE = 320  # pixels: the smallest picture whose short side has this many is taken


def thumbnail_url(data: dict) -> str:
    """The picture of a playlist from yt-dlp's "thumbnails" (or a saved "thumbnail"): the smallest
    one big enough for a sleeve on a high-DPI screen, else the biggest. Only https addresses on
    YouTube's image servers (thumbs.allowed); "" if there is none."""
    if not isinstance(data, dict):
        return ""
    saved = data.get("thumbnail")
    if isinstance(saved, str) and thumbs.allowed(saved):
        return saved
    found = []
    for n, thumb in enumerate(data.get("thumbnails") or []):
        url = thumb.get("url") if isinstance(thumb, dict) else None
        if isinstance(url, str) and thumbs.allowed(url):
            width, height = thumb.get("width"), thumb.get("height")
            known = isinstance(width, int) and isinstance(height, int)
            found.append((min(width, height) if known else 0, width * height if known else 0, n, url))
    if not found:
        return ""
    big = [t for t in found if t[0] >= THUMBNAIL_SIDE]
    # yt-dlp lists them from worst to best: without sizes the last one
    return min(big)[3] if big else max(found, key=lambda t: (t[1], t[2]))[3]


def parse_playlist_info(output: str, url: str) -> Playlist:
    """Title, channel and picture of a listed playlist (list_args output)."""
    data = json.loads(output)
    channel = data.get("channel") or data.get("uploader") or ""
    title = data.get("title") or data.get("id") or url
    return Playlist(title, url, channel, followed=True, thumbnail=thumbnail_url(data))


def parse_playlists(output: str) -> list[Playlist]:
    entries = json.loads(output).get("entries") or []
    return [Playlist(e.get("title") or e["id"], e["url"], thumbnail=thumbnail_url(e)) for e in entries]


def genre_query(genre: str, extra: str = "") -> str:
    """The search words: a genre plus optional words like "2026" or "melodic"."""
    return " ".join(f"{genre} {extra}".split())


def genre_url(query: str) -> str:
    """YouTube search that only returns playlists."""
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}&sp={PLAYLIST_FILTER}"


def genre_args(query: str, cookies: str = "") -> list[str]:
    # Without a limit yt-dlp keeps paging through the results
    return [*_base(cookies), "--flat-playlist", "-J", "-I", f":{GENRE_RESULTS}", "--", genre_url(query)]


def parse_genre_playlists(output: str) -> list[Playlist]:
    playlists, seen = [], set()
    for e in json.loads(output).get("entries") or []:
        e = e or {}
        url = e.get("url") or ""
        title = e.get("title") or e.get("id") or url
        channel = e.get("channel") or e.get("uploader") or ""
        playlist = Playlist(title, url, channel, followed=True, thumbnail=thumbnail_url(e))
        # Mixes (RD…) are endless radio lists, not curated playlists
        if "list=" not in url or playlist.id.startswith("RD") or playlist.id in seen:
            continue
        seen.add(playlist.id)
        playlists.append(playlist)
    return playlists


def radio_url(vid: str) -> str:
    """YouTube's automatic "Mix" for a video: list id RD<video id>."""
    return f"https://www.youtube.com/watch?v={vid}&list=RD{vid}"


def radio_args(vid: str, cookies: str = "") -> list[str]:
    # A mix is endless: unlimited, yt-dlp pages through ~600 entries (22 s); 40 take 2 s
    return [*_base(cookies), "--flat-playlist", "-J", "-I", f":{RADIO_FETCH}", "--", radio_url(vid)]


def _same_title(a: str, b: str) -> bool:
    return " ".join(a.lower().split()) == " ".join(b.lower().split())


def radio_seeds(seed: Track, mix: list[Track], count: int = RADIO_EXTRA_SEEDS) -> list[Track]:
    """More seeds from the seed's mix, each by another artist: mixes lean to the seed's artist."""
    channels = {seed.channel.lower()} | {t.channel.lower() for t in mix if t.id == seed.id}
    seeds = []
    for track in mix:
        if len(seeds) == count:
            break
        if track.id != seed.id and track.available and track.channel.lower() not in channels:
            channels.add(track.channel.lower())
            seeds.append(track)
    return seeds


def mix_radio(seed: Track, mixes: list[list[Track]], size: int = RADIO_SIZE) -> list[Track]:
    """Merge mixes turn by turn into one list: no seed, no repeats, few tracks per channel."""
    candidates, seen = [], {seed.id}
    for row in range(max(map(len, mixes), default=0)):
        for mix in mixes:
            if row < len(mix):
                track = mix[row]
                if track.id in seen or not track.available or _same_title(track.title, seed.title):
                    continue
                seen.add(track.id)
                candidates.append(track)
    picked, per_channel = [], {}
    for track in candidates:
        key = track.channel.lower()
        if per_channel.get(key, 0) < RADIO_PER_CHANNEL:
            per_channel[key] = per_channel.get(key, 0) + 1
            picked.append(track)
    picked = picked[:size]
    if len(picked) < size:  # not enough variety: fill up, keeping the mix order
        chosen = {t.id for t in picked}
        picked += [t for t in candidates if t.id not in chosen][: size - len(picked)]
        order = {t.id: n for n, t in enumerate(candidates)}
        picked.sort(key=lambda t: order[t.id])
    for number, track in enumerate(picked, 1):
        track.index = number
    return picked


def count_args(playlists: list[Playlist], cookies: str = "") -> list[str]:
    """Track counts: the playlist search does not report them, -I 0 loads only the header."""
    return [
        *_base(cookies), "--flat-playlist", "-I", "0", "--ignore-errors",
        *("-O", f"playlist:{COUNT}%(id)s %(playlist_count)s"),
        "--", *(p.url for p in playlists),
    ]


def parse_count(line: str) -> tuple[str, int] | None:
    """(playlist id, track count) for our own lines, else None."""
    parts = line.split()
    if len(parts) == 3 and parts[0] == COUNT.strip() and parts[2].isdigit():
        return parts[1], int(parts[2])
    return None


def parse_tracks(output: str, playlist: str | None = None, followed: bool = False) -> list[Track]:
    data = json.loads(output)
    entries = data["entries"] if "entries" in data else [data]
    tracks = []
    for number, e in enumerate(entries, 1):
        # Searches also return channels and playlists: their ids are longer
        if not e or len(e.get("id") or "") != 11:
            continue
        channel = re.sub(r" - Topic$", "", e.get("channel") or e.get("uploader") or "")
        duration = int(e["duration"]) if e.get("duration") else None
        title = e.get("title") or e["id"]
        tracks.append(Track(e["id"], title, channel, duration, playlist, number, followed))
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
    if track.followed:
        folder = f"{FOLLOWED_FOLDER}/{folder}"
    return f"{folder}/{track.index:03d} - %(title)s.%(ext)s"


def uses_archive(track: Track) -> bool:
    return track.playlist is not None and not track.followed


def download_args(
    track: Track, music: Path, temp: Path, archived: bool, cookies: str = "",
    audio_format: str = DEFAULT_FORMAT,
) -> list[str]:
    args = [
        *_base(cookies),
        *FORMATS.get(audio_format, FORMATS[DEFAULT_FORMAT])[2],
        *("--embed-metadata", "--no-playlist"),
        # Built in temp and moved when complete: no half files in the library
        *("-P", f"home:{music}", "-P", f"temp:{temp}"),
        *("-o", output_template(track)),
        *("--newline", "--progress"),
        *("--progress-template", f"download:{PROGRESS}%(progress._percent_str)s"),
        *("--print", f"after_move:{META}%(.{{artist,track,title,channel,uploader}})j"),
        *("--print", f"after_move:{DONE}%(filepath)s"),
    ]
    # Only own playlist tracks go into the shared archive. A track found by
    # search or in another channel's playlist must not be skipped later when
    # its own playlist is fetched. If the id is in the archive but the file is
    # gone, yt-dlp would skip it: leave it out.
    if uses_archive(track) and not archived:
        args += ["--download-archive", str(Path(music) / "archive.txt")]
    return [*args, "--", track.url]


def audio_args(track: Track, cookies: str = "") -> list[str]:
    """The audio a download would get, as it is, to stdout."""
    return [*_base(cookies), "-q", "-f", "ba", "--no-playlist", "-o", "-", "--", track.url]


def parse_line(line: str) -> tuple[str, object] | None:
    """("progress", 0-100), ("file", path) or ("meta", {field: text}) for our own lines, else None."""
    line = line.strip()
    if line.startswith(META.strip()):
        try:
            meta = json.loads(line[len(META) :])
        except ValueError:
            return None
        if not isinstance(meta, dict):
            return None
        return "meta", {k: str(v) for k, v in meta.items() if isinstance(v, (str, int, float)) and v != ""}
    if line.startswith(PROGRESS.strip()):
        match = re.search(r"([\d.]+)%", line)
        return ("progress", int(float(match[1]))) if match else None
    if line.startswith(DONE):
        return "file", line[len(DONE) :]
    return None


def worth_retrying(stderr: str) -> bool:
    """YouTube answers about 1 in 10 downloads with a random 403; a new try works."""
    return "HTTP Error 403" in stderr or "timed out" in stderr


# What yt-dlp says when YouTube has changed and it needs an update
OUTDATED = (
    "yt-dlp -U", "Unable to extract", "nsig extraction failed", "Signature extraction failed",
    "Some formats may be missing", "Requested format is not available",
)
UPDATE_HINT = (
    "update it the way it was installed (yt-dlp -U, pip install -U yt-dlp, winget upgrade yt-dlp,"
    " brew upgrade yt-dlp) or let ytcrate set up its own (Options → Set up yt-dlp…)"
)
CHECK_DAYS = 3  # ytcrate's own yt-dlp: look for a new one at start when the last look is older


def looks_outdated(stderr: str) -> bool:
    """A failure that a newer yt-dlp may not have."""
    return any(text in stderr for text in OUTDATED)


def check_due(found: "Ytdlp | None", now: float | None = None, days: float = CHECK_DAYS) -> bool:
    """Time to look for a newer release of ytcrate's own yt-dlp (never for the user's own)."""
    if found is None or not found.own:
        return False
    stamp = ytdlp_fetch.version_file(Path(found.path))
    try:
        age = (time.time() if now is None else now) - stamp.stat().st_mtime
    except OSError:
        return True
    return age > days * 24 * 60 * 60


def error_text(stderr: str) -> str:
    errors = [l for l in stderr.splitlines() if l.startswith("ERROR:")]
    return (errors or stderr.strip().splitlines() or ["yt-dlp failed"])[-1].removeprefix("ERROR: ")


# --- Artist and title of a video -------------------------------------------------------------

# "Artist - Title", also with en and em dashes; those need no spaces around them
_SEPARATOR = re.compile(r"\s+-\s+|\s*[–—]\s*")
# A bracket of these words only is no part of the title: (Official Video), [HD], (Lyrics) …
_JUNK = {
    "official", "officiel", "officiell", "oficial", "ufficiale", "offizielles", "video", "videoclip",
    "vídeo", "musikvideo", "music", "musik", "audio", "lyric", "lyrics", "letra", "visualizer",
    "visualiser", "clip", "hd", "hq", "4k", "8k", "uhd", "1080p", "720p", "mv", "m/v", "premiere",
    "download", "now",  # (Free Download), (Out Now)
}
_FILLER = {"full", "new", "out", "free", "animated", "with", "the", "and", "&", "-", "/", "+"}
_BRACKETS = re.compile(r"\s*(?:\(([^()]*)\)|\[([^\[\]]*)\]|【([^【】]*)】)")
_TRAILER = re.compile(r"\s+(?:\||//?)\s+([^|/]*)$")  # "… | Official Video", "… // Label"
_QUOTES = "\"'“”‘’«»„"


def _is_junk(text: str) -> bool:
    words = set(re.findall(r"[^\s,:]+", text.lower().replace(" - ", " ")))
    return bool(words & _JUNK) and words <= _JUNK | _FILLER


def clean_title(title: str) -> str:
    """A title without (Official Video), [HD], (Lyrics) and the like, nor a trailing
    "| Official Music Video"; (Extended Mix), (feat. …) and remixes stay."""
    title = _BRACKETS.sub(lambda m: "" if _is_junk(next(filter(None, m.groups()), "")) else m[0], title)
    while (match := _TRAILER.search(title)) and _is_junk(match[1]):
        title = title[: match.start()]
    title = " ".join(title.split())
    if len(title) > 1 and title[0] in _QUOTES and title[-1] in _QUOTES:
        title = title[1:-1].strip()
    return title


def channel_artist(channel: str) -> str:
    """The artist of a channel: "Artist - Topic" (YouTube's own music channels), "ArtistVEVO"."""
    channel = re.sub(r"\s+-\s+Topic$", "", channel.strip())
    return re.sub(r"(?<=\S)VEVO$", "", channel).strip()


def artist_title(title: str, channel: str = "", artist: str = "", track: str = "") -> tuple[str, str]:
    """(artist, title) of a video: YouTube's own artist and track (YouTube Music) if there
    are, else "Artist - Title" from the video title, else the channel and the title.

    The title loses (Official Video) and the like; after "Artist - Title" also what follows
    a " | " (a label, a channel name)."""
    title, track, artist = (" ".join((t or "").split()) for t in (title, track, artist))
    if track:  # YouTube Music knows the track; without an artist the channel is the artist
        return artist or channel_artist(channel), track
    cleaned = clean_title(title) or title
    if not channel.strip().endswith(" - Topic"):  # a Topic video's title is the track's
        parts = _SEPARATOR.split(cleaned, maxsplit=1)
        if len(parts) == 2 and all(p.strip(_QUOTES + " ") for p in parts):
            song = clean_title(re.split(r"\s+(?:\||//)\s+", parts[1])[0])
            return parts[0].strip(), song or parts[1].strip()
    return artist or channel_artist(channel), cleaned
