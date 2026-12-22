"""Puts a static ffmpeg and ffprobe for this system into build/ffmpeg, for packaging/ytcrate.spec.

Windows and Linux: yt-dlp's own builds (github.com/yt-dlp/FFmpeg-Builds, GPL), checked against
the release's checksums.sha256. macOS (Apple silicon): the static release build of
ffmpeg.martin-riedl.de, checked against its .sha256 files. Licence notes go to build/ffmpeg-licence.
Standard library only; run it with the Python that builds the app.
"""

import hashlib
import io
import platform
import shutil
import stat
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "build" / "ffmpeg"
LICENCE = ROOT / "build" / "ffmpeg-licence"
YTDLP_BUILDS = "https://github.com/yt-dlp/FFmpeg-Builds/releases/download/latest/"
YTDLP_ASSETS = {"Windows": "ffmpeg-master-latest-win64-gpl.zip", "Linux": "ffmpeg-master-latest-linux64-gpl.tar.xz"}
RIEDL = "https://ffmpeg.martin-riedl.de/redirect/latest/macos/{arch}/release/{name}.zip"
PROGRAMS = ("ffmpeg", "ffprobe")


def get(url: str) -> tuple[bytes, str]:
    """The content and the URL it came from after redirects."""
    request = urllib.request.Request(url, headers={"User-Agent": "ytcrate-build"})
    with urllib.request.urlopen(request, timeout=120) as answer:
        return answer.read(), answer.geturl()


def check(data: bytes, expected: str, name: str):
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected.lower():
        sys.exit(f"Checksum of {name} does not match: {actual} != {expected}")


def put(name: str, data: bytes):
    path = TARGET / name
    path.write_bytes(data)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"{path} ({len(data) // 1_000_000} MB)")


def from_ytdlp_builds(system: str):
    asset = YTDLP_ASSETS[system]
    sums_text, _ = get(YTDLP_BUILDS + "checksums.sha256")
    sums = {name.lstrip("*").strip(): digest for digest, name in
            (line.split(maxsplit=1) for line in sums_text.decode().splitlines() if line.strip())}
    data, _ = get(YTDLP_BUILDS + asset)
    check(data, sums[asset], asset)
    suffix = ".exe" if system == "Windows" else ""
    wanted = {f"bin/{p}{suffix}": f"{p}{suffix}" for p in PROGRAMS}
    if asset.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            files = {n.split("/", 1)[1]: archive.read(n) for n in archive.namelist() if "/" in n}
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            files = {m.name.split("/", 1)[1]: archive.extractfile(m).read()
                     for m in archive.getmembers() if m.isfile() and "/" in m.name}
    for inside, name in wanted.items():
        put(name, files[inside])
    if "LICENSE.txt" in files:
        (LICENCE / "LICENSE.txt").write_bytes(files["LICENSE.txt"])
    note = f"ffmpeg and ffprobe: {asset} from {YTDLP_BUILDS} (https://github.com/yt-dlp/FFmpeg-Builds)."
    return note


def from_riedl():
    arch = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "amd64"
    sources = []
    for program in PROGRAMS:
        data, url = get(RIEDL.format(arch=arch, name=program))
        digest, _ = get(url + ".sha256")
        check(data, digest.decode().split()[0], url)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            put(program, archive.read(program))
        sources.append(url)
    return f"ffmpeg and ffprobe: static builds from https://ffmpeg.martin-riedl.de ({', '.join(sources)})."


def main():
    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.rmtree(LICENCE, ignore_errors=True)
    TARGET.mkdir(parents=True)
    LICENCE.mkdir(parents=True)
    system = platform.system()
    note = from_riedl() if system == "Darwin" else from_ytdlp_builds(system)
    (LICENCE / "README.txt").write_text(
        f"{note}\nThey are GPL builds of FFmpeg (https://ffmpeg.org), licensed under the GNU GPL"
        " version 3 or later (see LICENSE.txt or ytcrate's LICENSE). Source code: https://ffmpeg.org/download.html\n"
    )


if __name__ == "__main__":
    main()
