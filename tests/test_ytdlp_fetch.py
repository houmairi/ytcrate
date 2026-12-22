"""Setting up yt-dlp from its releases, against a local folder: no network."""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

from ytcrate import ytdlp_fetch
from ytcrate.ytdlp_fetch import Error

NAME = "yt-dlp_linux"
ROOT = Path(ytdlp_fetch.__file__).resolve().parents[1]


def release(folder, content=b"#!/bin/sh\necho 2026.12.12\n", listed=None, name=NAME):
    """A folder like a GitHub release: the binary and its SHA2-256SUMS. Returns its file:// URL."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(content)
    digest = hashlib.sha256(listed if listed is not None else content).hexdigest()
    (folder / "SHA2-256SUMS").write_text(
        f"{'0' * 64}  yt-dlp.exe\n{digest}  {name}\n{'1' * 64}  yt-dlp_macos\n"
    )
    return folder.as_uri() + "/"


def test_asset_for_each_system():
    assert ytdlp_fetch.asset("Linux", "x86_64") == "yt-dlp_linux"
    assert ytdlp_fetch.asset("Linux", "aarch64") == "yt-dlp_linux_aarch64"
    assert ytdlp_fetch.asset("Linux", "armv7l") is None  # only a zip: install it yourself
    assert ytdlp_fetch.asset("Darwin", "arm64") == "yt-dlp_macos"
    assert ytdlp_fetch.asset("Darwin", "x86_64") == "yt-dlp_macos"
    assert ytdlp_fetch.asset("Windows", "AMD64") == "yt-dlp.exe"
    assert ytdlp_fetch.asset("Windows", "ARM64") == "yt-dlp_arm64.exe"
    assert ytdlp_fetch.asset("Windows", "x86") == "yt-dlp_x86.exe"
    assert ytdlp_fetch.asset("FreeBSD", "amd64") is None
    assert ytdlp_fetch.binary_name("Windows") == "yt-dlp.exe"
    assert ytdlp_fetch.binary_name("Darwin") == "yt-dlp"


def test_parse_sums():
    text = f"{'A' * 64}  yt-dlp\n{'b' * 64} *yt-dlp_linux\n\nnot a line\n{'c' * 10}  short\n"
    assert ytdlp_fetch.parse_sums(text) == {"yt-dlp": "a" * 64, "yt-dlp_linux": "b" * 64}


def test_verify_checksum(tmp_path):
    file = tmp_path / "f"
    file.write_bytes(b"data")
    good = hashlib.sha256(b"data").hexdigest()
    ytdlp_fetch.verify(file, {"f": good}, "f")
    with pytest.raises(Error, match="does not match"):
        ytdlp_fetch.verify(file, {"f": "0" * 64}, "f")
    with pytest.raises(Error, match="not listed"):
        ytdlp_fetch.verify(file, {"g": good}, "f")


def test_release_tag():
    url = "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/yt-dlp_linux"
    assert ytdlp_fetch.release_tag(url) == "2026.12.12"
    assert ytdlp_fetch.release_tag("file:///tmp/r/yt-dlp_linux") == ""


def test_binary_comes_from_the_release_latest_led_to():
    latest = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/"
    chain = [
        "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/SHA2-256SUMS",
        "https://release-assets.githubusercontent.com/github-production-release-asset/1/2?sig=x",
    ]
    assert ytdlp_fetch.release_base(latest, chain) == "https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12/"
    assert ytdlp_fetch.release_base(latest, chain[1:]) == latest
    assert ytdlp_fetch.release_base("file:///r/", []) == "file:///r/"


def test_fetch_installs_the_checked_binary(tmp_path):
    releases = release(tmp_path / "releases")
    seen = []
    path = ytdlp_fetch.fetch(tmp_path / "bin", releases, NAME, progress=seen.append)
    assert path == tmp_path / "bin" / ytdlp_fetch.binary_name()
    assert path.read_bytes() == (tmp_path / "releases" / NAME).read_bytes()
    assert path.stat().st_mode & 0o111
    assert seen[-1] == 100
    assert list((tmp_path / "bin").iterdir()) == [path]  # no .part, no version (no tag in the URL)


def test_wrong_checksum_leaves_nothing_and_keeps_the_old_one(tmp_path):
    releases = release(tmp_path / "releases", listed=b"something else")
    folder = tmp_path / "bin"
    with pytest.raises(Error, match="does not match"):
        ytdlp_fetch.fetch(folder, releases, NAME)
    assert not folder.exists() or list(folder.iterdir()) == []
    old = folder / ytdlp_fetch.binary_name()
    old.write_bytes(b"old")
    with pytest.raises(Error):
        ytdlp_fetch.fetch(folder, releases, NAME)
    assert list(folder.iterdir()) == [old] and old.read_bytes() == b"old"


def test_unreachable_release(tmp_path):
    with pytest.raises(Error, match="failed"):
        ytdlp_fetch.fetch(tmp_path / "bin", (tmp_path / "nowhere").as_uri() + "/", NAME)
    releases = release(tmp_path / "releases")
    (tmp_path / "releases" / NAME).unlink()  # listed but missing
    with pytest.raises(Error, match="failed"):
        ytdlp_fetch.fetch(tmp_path / "bin", releases, NAME)
    assert list((tmp_path / "bin").iterdir()) == []


def test_command_line(tmp_path, monkeypatch):
    releases = release(tmp_path / "releases", name=ytdlp_fetch.asset())
    run = subprocess.run(
        [sys.executable, "-m", "ytcrate.ytdlp_fetch", str(tmp_path / "bin"), releases],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert run.returncode == 0, run.stderr
    lines = run.stdout.splitlines()
    assert lines[-2] == f"{ytdlp_fetch.PROGRESS}100%"
    assert lines[-1] == f"{ytdlp_fetch.DONE}{tmp_path / 'bin' / ytdlp_fetch.binary_name()}"
    failed = subprocess.run(
        [sys.executable, "-m", "ytcrate.ytdlp_fetch", str(tmp_path / "bin"), (tmp_path / "x").as_uri() + "/"],
        capture_output=True, text=True, cwd=ROOT,
    )
    assert failed.returncode == 1 and "failed" in failed.stderr and not failed.stdout


def test_only_a_newer_release_is_downloaded(tmp_path):
    # GitHub's download URLs name the release: .../releases/download/<tag>/<file>
    old = release(tmp_path / "releases" / "download" / "2026.12.12")
    folder = tmp_path / "bin"
    binary = ytdlp_fetch.fetch(folder, old, NAME)
    stamp = ytdlp_fetch.version_file(binary)
    assert stamp.read_text().strip() == "2026.12.12"
    binary.write_bytes(b"the same release")
    os.utime(stamp, (1, 1))
    assert ytdlp_fetch.fetch(folder, old, NAME, if_newer=True) == binary
    assert binary.read_bytes() == b"the same release"  # nothing downloaded
    assert stamp.stat().st_mtime > 1  # but looked at now
    new = release(tmp_path / "releases" / "download" / "2026.12.20", content=b"#!/bin/sh\necho 2026.12.20\n")
    ytdlp_fetch.fetch(folder, new, NAME, if_newer=True)
    assert binary.read_bytes() == b"#!/bin/sh\necho 2026.12.20\n"
    assert stamp.read_text().strip() == "2026.12.20"
