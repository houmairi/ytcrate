"""Playlist thumbnails from YouTube's image servers into ytcrate's data folder (covers.py shows them).

The app is built without QtNetwork, so the window runs this as a helper process, like
ytdlp_fetch: `python3 -m ytcrate.thumbs FOLDER URL…` (the downloadable app: `ytcrate
--fetch-thumbs FOLDER URL…`). It loads a few at a time, only over https from YouTube's image
servers (also after a redirect), at most MAX_BYTES each, and saves each into FOLDER/file_name(URL).
Output lines: "ytcrate-thumb URL" when saved, "ytcrate-thumb-failed URL REASON" when not. Then the
folder is trimmed to MAX_FOLDER, oldest first. No Qt in here, nothing but the standard library
(and certifi in the app).
"""

import hashlib
import os
import re
import sys
import threading
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

from .system import ssl_context, utf8_output

# YouTube's image servers: i.ytimg.com (videos, playlists), yt3.ggpht.com and
# yt3.googleusercontent.com (channel pictures)
HOSTS = re.compile(r"(?:[a-z0-9-]+\.)*ytimg\.com|yt3\.ggpht\.com|yt3\.googleusercontent\.com")
MAX_BYTES = 2 * 1024 * 1024  # per picture
MAX_FOLDER = 50 * 1024 * 1024  # all of them; the oldest go first
PARALLEL = 3  # pictures loaded at a time
TIMEOUT = 20  # seconds without an answer
SUFFIX = ".img"
DONE = "ytcrate-thumb "
FAILED = "ytcrate-thumb-failed "
# What a picture starts with: JPEG, PNG, WebP (RIFF…WEBP), GIF
_MAGIC = (b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n", b"GIF87a", b"GIF89a")


class Error(Exception):
    pass


def allowed(url: str) -> bool:
    """https on one of YouTube's image servers, standard port, no user name in it."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme == "https" and port in (None, 443) and not parts.username and not parts.password
        and bool(parts.hostname) and bool(HOSTS.fullmatch(parts.hostname))
    )


def file_name(url: str) -> str:
    """The file a picture is kept in: the same for the same address, nothing else in common."""
    return hashlib.sha256(url.encode()).hexdigest()[:32] + SUFFIX


def is_picture(data: bytes) -> bool:
    return data.startswith(_MAGIC) or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")


class _Redirects(urllib.request.HTTPRedirectHandler):
    """A redirect may only lead to another of YouTube's image servers."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise Error(f"sent on to {urlsplit(newurl).hostname or newurl}, not a YouTube image server")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str):
    handlers = [_Redirects()]
    context = ssl_context()
    if context is not None:
        handlers.append(urllib.request.HTTPSHandler(context=context))
    request = urllib.request.Request(url, headers={"User-Agent": "ytcrate"})
    return urllib.request.build_opener(*handlers).open(request, timeout=TIMEOUT)


def fetch(url: str, folder: Path, opener=_open, limit: int | None = None) -> Path:
    """Load one picture into folder; returns its file. Raises Error, leaves nothing behind then.

    opener(url) gives the answer (tests: a stand-in, no network)."""
    if not allowed(url):
        raise Error("not https on a YouTube image server")
    folder, limit = Path(folder), MAX_BYTES if limit is None else limit
    target = folder / file_name(url)
    try:
        with opener(url) as answer:
            length = (getattr(answer, "headers", None) or {}).get("Content-Length")
            if length and length.isdigit() and int(length) > limit:
                raise Error(f"too big ({int(length) // 1024} KB)")
            data = answer.read(limit + 1)
    except OSError as e:  # also urllib's URLError and HTTPError
        raise Error(f"{getattr(e, 'reason', None) or e}") from e
    if len(data) > limit:
        raise Error(f"too big (over {limit // 1024} KB)")
    if not is_picture(data):
        raise Error("not a picture")
    folder.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f".{target.name}.{threading.get_ident()}.part")
    try:
        part.write_bytes(data)
        os.replace(part, target)
    except OSError as e:
        raise Error(str(e)) from e
    finally:
        part.unlink(missing_ok=True)
    return target


def trim(folder: Path, limit: int | None = None) -> list[Path]:
    """Delete the oldest pictures until the folder holds at most limit bytes; returns what went.
    Left-over parts of failed loads go too."""
    folder, limit = Path(folder), MAX_FOLDER if limit is None else limit
    if not folder.is_dir():
        return []
    gone, kept = [], []
    for file in folder.iterdir():
        try:
            if file.name.endswith(".part"):
                file.unlink()
            elif file.suffix == SUFFIX and file.is_file():
                stat = file.stat()
                kept.append((stat.st_mtime, file.name, stat.st_size, file))
        except OSError:
            pass
    total = sum(size for _, _, size, _ in kept)
    for _, _, size, file in sorted(kept):
        if total <= limit:
            break
        try:
            file.unlink()
            total -= size
            gone.append(file)
        except OSError:
            pass
    return gone


def fetch_all(urls: list[str], folder: Path, opener=_open, report=print) -> int:
    """Load the pictures PARALLEL at a time, report(line) for each as it is done, then trim.
    Returns how many failed."""
    lock = threading.Lock()
    failed = 0

    def one(url):
        nonlocal failed
        try:
            fetch(url, folder, opener)
            line = f"{DONE}{url}"
        except Error as e:
            line = f"{FAILED}{url} {e}".replace("\n", " ")
            with lock:
                failed += 1
        with lock:
            report(line)

    urls = list(dict.fromkeys(urls))
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        list(pool.map(one, urls))
    trim(folder)
    return failed


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    utf8_output()
    if not argv:
        print("usage: python3 -m ytcrate.thumbs FOLDER URL…", file=sys.stderr)
        return 2
    fetch_all(argv[1:], Path(argv[0]), report=lambda line: print(line, flush=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
