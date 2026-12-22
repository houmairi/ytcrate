"""Sets up yt-dlp for the user: its standalone binary from yt-dlp's own GitHub releases.

ytcrate contains no yt-dlp. When none is found, the window asks the user and then runs
`python3 -m ytcrate.ytdlp_fetch FOLDER`, which downloads the file for this system from
https://github.com/yt-dlp/yt-dlp/releases/latest, checks it against the release's
SHA2-256SUMS and puts it into FOLDER (ytcrate's data folder). Output lines:
"ytcrate-progress N%" while downloading, then "ytcrate-ytdlp PATH" when done; on failure a
message on stderr and exit code 1. With --if-newer only a release other than the one in
FOLDER is downloaded (YouTube breaks old versions): the window runs that every few days. No Qt in here, and nothing but the standard library (and certifi in the app).
"""

import hashlib
import os
import platform
import re
import sys
import urllib.request
from pathlib import Path

from .system import ssl_context, utf8_output

PROJECT = "https://github.com/yt-dlp/yt-dlp"
RELEASES = f"{PROJECT}/releases/latest/download/"
INSTALL_HELP = f"{PROJECT}/wiki/Installation"
SUMS = "SHA2-256SUMS"
VERSION_SUFFIX = ".version"  # next to the binary: the release it came from
PROGRESS = "ytcrate-progress "
DONE = "ytcrate-ytdlp "
TIMEOUT = 30  # seconds without an answer
CHUNK = 256 * 1024
_TAG = re.compile(r"/releases/download/([^/]+)/[^/]+$")


class Error(Exception):
    pass


def asset(system: str | None = None, machine: str | None = None) -> str | None:
    """The name of yt-dlp's standalone binary for a system, None if there is none."""
    system = platform.system() if system is None else system
    machine = (platform.machine() if machine is None else machine).lower()
    arm = machine in ("arm64", "aarch64", "armv8", "armv8l")
    if system == "Windows":
        if arm:
            return "yt-dlp_arm64.exe"
        return "yt-dlp.exe" if machine in ("amd64", "x86_64", "x64") else "yt-dlp_x86.exe"
    if system == "Darwin":
        return "yt-dlp_macos"  # one binary for Intel and Apple silicon
    if system == "Linux":
        if machine in ("x86_64", "amd64"):
            return "yt-dlp_linux"
        if arm:
            return "yt-dlp_linux_aarch64"
    return None


def binary_name(system: str | None = None) -> str:
    """What the binary is called in ytcrate's data folder."""
    return "yt-dlp.exe" if (platform.system() if system is None else system) == "Windows" else "yt-dlp"


def parse_sums(text: str) -> dict[str, str]:
    """File name -> SHA-256 (lower case) from a SHA2-256SUMS file ("<hash>  <name>" lines)."""
    sums = {}
    for line in text.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2 and re.fullmatch(r"[0-9a-fA-F]{64}", parts[0]):
            sums[parts[1].lstrip("*").strip()] = parts[0].lower()
    return sums


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for block in iter(lambda: file.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(path: Path, sums: dict[str, str], name: str):
    """Raises Error unless the file has the checksum the release lists for name."""
    expected = sums.get(name)
    if not expected:
        raise Error(f"{name} is not listed in the release's {SUMS}")
    actual = sha256(path)
    if actual != expected:
        raise Error(f"Checksum of {name} does not match the release's {SUMS} (got {actual[:12]}…)")


def release_tag(url: str) -> str:
    """The release a download URL points to after GitHub's redirect, "" if not known."""
    match = _TAG.search(url)
    return match[1] if match else ""


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Notes where a request was sent on to."""

    def __init__(self):
        self.urls: list[str] = []

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.urls.append(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str, redirects: _Redirects | None = None):
    request = urllib.request.Request(url, headers={"User-Agent": "ytcrate"})
    handlers = [redirects] if redirects else []
    context = ssl_context()
    if context is not None:
        handlers.append(urllib.request.HTTPSHandler(context=context))
    opener = urllib.request.build_opener(*handlers)
    return opener.open(request, timeout=TIMEOUT)


def release_base(releases: str, redirects: list[str]) -> str:
    """The folder of the release that latest/ led to, so that the binary comes from the same one
    as the checksums (a new release could come out in between). The given folder if none."""
    for url in redirects:
        if release_tag(url):
            return url.rsplit("/", 1)[0] + "/"
    return releases


def version_file(binary: Path) -> Path:
    """Next to the binary: the release it came from. Its time: when that was last looked at."""
    return binary.with_name(binary.name + VERSION_SUFFIX)


def fetch(folder: Path, releases: str = RELEASES, name: str | None = None, progress=None,
          if_newer: bool = False) -> Path:
    """Download, check and install yt-dlp into folder; returns the installed binary.

    progress(percent) is called while the binary downloads. Raises Error; nothing is left behind
    on failure, and a yt-dlp already in folder stays until the new one has passed the check.
    if_newer: nothing is downloaded if folder has the latest release already."""
    name = name or asset()
    if not name:
        raise Error(f"yt-dlp has no standalone binary for {platform.system()} {platform.machine()}")
    folder = Path(folder)
    try:
        redirects = _Redirects()
        with _open(releases + SUMS, redirects) as answer:
            sums = parse_sums(answer.read().decode("utf-8", "replace"))
        base = release_base(releases, redirects.urls)
        target = folder / binary_name()
        stamp = version_file(target)
        if if_newer and release_tag(base + name) and target.is_file() and stamp.is_file() \
                and stamp.read_text().strip() == release_tag(base + name):
            os.utime(stamp)  # looked at now
            return target
        folder.mkdir(parents=True, exist_ok=True)
        part = folder / (binary_name() + ".part")
        try:
            with _open(base + name) as answer, open(part, "wb") as file:
                total = int(answer.headers.get("Content-Length") or 0)
                done = 0
                for block in iter(lambda: answer.read(CHUNK), b""):
                    file.write(block)
                    done += len(block)
                    if progress and total:
                        progress(min(100, done * 100 // total))
            verify(part, sums, name)
            part.chmod(0o755)
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    except OSError as e:  # also urllib's URLError and HTTPError
        raise Error(f"Download from {base_of(releases)} failed: {getattr(e, 'reason', None) or e}") from e
    tag = release_tag(base + name)
    version = version_file(target)
    if tag:
        version.write_text(tag + "\n")
    else:
        version.unlink(missing_ok=True)
    return target


def base_of(url: str) -> str:
    return re.sub(r"^(https?://[^/]+).*", r"\1", url)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    utf8_output()
    if_newer = "--if-newer" in argv
    argv = [a for a in argv if a != "--if-newer"]
    if not argv:
        print("usage: python3 -m ytcrate.ytdlp_fetch FOLDER [RELEASES-URL] [--if-newer]", file=sys.stderr)
        return 2
    releases = argv[1] if len(argv) > 1 else RELEASES
    last = [-1]

    def progress(percent):
        if percent != last[0]:
            last[0] = percent
            print(f"{PROGRESS}{percent}%", flush=True)

    try:
        path = fetch(Path(argv[0]), releases, progress=progress, if_newer=if_newer)
    except Error as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{DONE}{path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
