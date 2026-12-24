"""Loading playlist thumbnails (thumbs.py) with stand-in answers: no network."""
import io
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from ytcrate import thumbs
from ytcrate.thumbs import Error

ROOT = Path(thumbs.__file__).resolve().parents[1]
JPEG = b"\xff\xd8\xff\xe0" + b"x" * 1000
URL = "https://i.ytimg.com/vi/abc/hqdefault.jpg?sqp=x&rs=y"


class Answer(io.BytesIO):
    def __init__(self, data, length=None):
        super().__init__(data)
        self.headers = {} if length is None else {"Content-Length": str(length)}


def serve(data=JPEG, length=None, seen=None):
    def opener(url):
        if seen is not None:
            seen.append(url)
        return Answer(data, length)
    return opener


def test_only_https_from_youtube_image_servers():
    for url in (URL, "https://i9.ytimg.com/vi/a/b.jpg", "https://yt3.ggpht.com/a=s88",
                "https://yt3.googleusercontent.com/a=s900", "https://i.ytimg.com:443/pl_c/x/y.jpg"):
        assert thumbs.allowed(url), url
    for url in ("http://i.ytimg.com/vi/a/b.jpg", "https://evil.example/i.ytimg.com/a.jpg",
                "https://i.ytimg.com.evil.example/a.jpg", "https://notytimg.com/a.jpg",
                "https://user@i.ytimg.com/a.jpg", "https://i.ytimg.com:8443/a.jpg",
                "file:///etc/passwd", "https://lh3.googleusercontent.com/a", "", "https://[::1/"):
        assert not thumbs.allowed(url), url


def test_a_picture_is_saved_under_a_name_of_its_address(tmp_path):
    file = thumbs.fetch(URL, tmp_path / "covers", serve(length=len(JPEG)))
    assert file == tmp_path / "covers" / thumbs.file_name(URL) and file.read_bytes() == JPEG
    assert thumbs.file_name(URL) != thumbs.file_name(URL + "2")
    assert [f.name for f in file.parent.iterdir()] == [file.name]  # no parts left


@pytest.mark.parametrize("length", [thumbs.MAX_BYTES + 1, None])
def test_an_oversized_picture_is_not_kept(tmp_path, length):
    """Too big by its Content-Length (not even read) or by what comes (no length given)."""
    data = b"\xff\xd8\xff" + b"0" * thumbs.MAX_BYTES
    with pytest.raises(Error, match="too big"):
        thumbs.fetch(URL, tmp_path, serve(data, length))
    assert list(tmp_path.iterdir()) == []
    assert thumbs.fetch(URL, tmp_path, serve(data[:thumbs.MAX_BYTES])).stat().st_size == thumbs.MAX_BYTES


def test_a_failed_download_leaves_nothing(tmp_path):
    def lost(url):
        raise urllib.error.URLError("no internet")

    with pytest.raises(Error, match="no internet"):
        thumbs.fetch(URL, tmp_path, lost)
    with pytest.raises(Error, match="not a picture"):
        thumbs.fetch(URL, tmp_path, serve(b"<html>sign in</html>"))
    seen = []
    with pytest.raises(Error, match="not https"):
        thumbs.fetch("https://evil.example/a.jpg", tmp_path, serve(seen=seen))
    assert seen == [] and list(tmp_path.iterdir()) == []


def test_a_redirect_must_stay_on_youtubes_image_servers():
    handler = thumbs._Redirects()
    request = urllib.request.Request(URL)
    with pytest.raises(Error, match="evil.example"):
        handler.redirect_request(request, None, 302, "Found", {}, "https://evil.example/a.jpg")
    with pytest.raises(Error):
        handler.redirect_request(request, None, 302, "Found", {}, "http://i.ytimg.com/a.jpg")
    moved = handler.redirect_request(request, None, 302, "Found", {}, "https://i9.ytimg.com/a.jpg")
    assert moved.full_url == "https://i9.ytimg.com/a.jpg"


def test_pictures_are_recognised():
    assert thumbs.is_picture(JPEG)
    assert thumbs.is_picture(b"\x89PNG\r\n\x1a\n....")
    assert thumbs.is_picture(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
    assert not thumbs.is_picture(b"RIFF\x00\x00\x00\x00WAVEfmt ")
    assert not thumbs.is_picture(b"")


def test_the_folder_keeps_at_most_its_limit_oldest_out_first(tmp_path):
    for n in range(5):  # 0 is the oldest
        file = tmp_path / f"{n}{thumbs.SUFFIX}"
        file.write_bytes(b"x" * 100)
        os.utime(file, (1000 + n, 1000 + n))
    (tmp_path / f".a{thumbs.SUFFIX}.1.part").write_bytes(b"x")  # a load that broke off
    (tmp_path / "other.txt").write_bytes(b"x" * 1000)  # not ours
    gone = thumbs.trim(tmp_path, limit=300)
    assert sorted(f.name for f in gone) == [f"0{thumbs.SUFFIX}", f"1{thumbs.SUFFIX}"]
    assert sorted(f.name for f in tmp_path.iterdir()) == [
        f"2{thumbs.SUFFIX}", f"3{thumbs.SUFFIX}", f"4{thumbs.SUFFIX}", "other.txt"]
    assert thumbs.trim(tmp_path, limit=300) == []
    assert thumbs.trim(tmp_path / "none") == []
    assert thumbs.MAX_FOLDER == 50 * 1024 * 1024 and thumbs.MAX_BYTES == 2 * 1024 * 1024


def test_fetch_all_reports_each_and_trims(tmp_path, monkeypatch):
    monkeypatch.setattr(thumbs, "MAX_FOLDER", len(JPEG) * 2)
    old = tmp_path / f"old{thumbs.SUFFIX}"
    old.write_bytes(JPEG)
    os.utime(old, (1000, 1000))
    lines = []

    def opener(url):
        if "lost" in url:
            raise urllib.error.URLError("timed out")
        return Answer(JPEG)

    urls = [f"https://i.ytimg.com/vi/{n}/a.jpg" for n in range(2)] + ["https://i.ytimg.com/vi/lost/a.jpg"]
    assert thumbs.fetch_all([*urls, urls[0]], tmp_path, opener, lines.append) == 1
    assert sorted(lines) == sorted([f"{thumbs.DONE}{urls[0]}", f"{thumbs.DONE}{urls[1]}",
                                    f"{thumbs.FAILED}{urls[2]} timed out"])
    assert not old.exists()  # the oldest went for the new ones
    assert len(list(tmp_path.iterdir())) == 2


def test_helper_refuses_other_addresses_without_going_online(tmp_path):
    out = subprocess.run(
        [sys.executable, "-m", "ytcrate.thumbs", str(tmp_path), "http://i.ytimg.com/a.jpg"],
        capture_output=True, text=True, cwd=ROOT, timeout=60,
    )
    assert out.returncode == 0
    assert out.stdout == f"{thumbs.FAILED}http://i.ytimg.com/a.jpg not https on a YouTube image server\n"
