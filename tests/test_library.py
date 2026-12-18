import os
import struct
from pathlib import Path

import pytest

from ytcrate import library
from ytcrate.library import Library, flac_info, flac_tags, real_genre, set_genre, video_id


def flac(tags, picture=b"", padding=None):
    def block(kind, data, last=False):
        return bytes([kind | (0x80 if last else 0)]) + len(data).to_bytes(3, "big") + data

    def text(s):
        raw = s.encode()
        return struct.pack("<I", len(raw)) + raw

    comments = text("vendor") + struct.pack("<I", len(tags)) + b"".join(text(t) for t in tags)
    if padding is None:
        return b"fLaC" + block(0, bytes(34)) + block(6, picture) + block(4, comments, last=True)
    return b"fLaC" + block(0, bytes(34)) + block(4, comments) + block(6, picture) + block(1, bytes(padding), last=True)


def blocks(path):
    """[(type, size)] of a FLAC file's metadata, and the bytes after it."""
    data, pos, found = Path(path).read_bytes(), 4, []
    while True:
        kind, size = data[pos] & 0x7F, int.from_bytes(data[pos + 1 : pos + 4], "big")
        found.append((kind, size))
        pos += 4 + size
        if data[pos - 4 - size] & 0x80:
            return found, data[pos:]


def test_reads_id_behind_a_cover_picture(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["TITLE=Ä=b", "purl=https://www.youtube.com/watch?v=VXGynIEVjfo"], b"x" * 70000))
    assert flac_tags(file)["title"] == "Ä=b"
    assert video_id(file) == "VXGynIEVjfo"


def test_broken_files_are_ignored(tmp_path):
    for number, data in enumerate([b"", b"ID3", b"fLaC", b"fLaC\x84\x00\x00\x08\xff\xff\xff\xff\x00\x00\x00\x00"]):
        file = tmp_path / f"{number}.flac"
        file.write_bytes(data)
        assert video_id(file) is None


def test_scan_archive_and_deleted_file(tmp_path):
    (tmp_path / "dec 2026").mkdir()
    file = tmp_path / "dec 2026" / "001 - x.flac"
    file.write_bytes(flac(["PURL=https://www.youtube.com/watch?v=VXGynIEVjfo"]))
    (tmp_path / "archive.txt").write_text("youtube VXGynIEVjfo\nyoutube aaaaaaaaaaa\n\n")
    library = Library(tmp_path)
    library.scan()
    assert library.path("VXGynIEVjfo") == str(file)
    assert library.archived == {"VXGynIEVjfo", "aaaaaaaaaaa"}
    file.unlink()
    assert library.path("VXGynIEVjfo") is None


AUDIO = bytes(range(256)) * 40


def test_real_genre():
    assert real_genre("Music") == real_genre(" people & blogs ") == real_genre(None) == ""
    assert real_genre(" Deep House ") == "Deep House"


def test_set_genre_in_the_padding(tmp_path):
    """Like yt-dlp's files: STREAMINFO, tags, cover, padding. Only the header changes."""
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["TITLE=x", "GENRE=Music", "genre=Other", "PURL=u"], b"p" * 3000, 500) + AUDIO)
    size, inode = file.stat().st_size, file.stat().st_ino
    set_genre(file, "Drum & Bass")
    assert flac_tags(file) == {"title": "x", "purl": "u", "genre": "Drum & Bass"}
    assert file.stat().st_size == size and file.stat().st_ino == inode
    found, audio = blocks(file)
    assert [k for k, _ in found] == [0, 4, 6, 1] and audio == AUDIO
    assert found[2][1] == 3000


def test_set_genre_rewrites_the_file_without_room(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["TITLE=x"], b"p" * 100) + AUDIO)
    os.chmod(file, 0o640)
    set_genre(file, "Hip-Hop " * 20)
    assert flac_tags(file)["genre"] == "Hip-Hop " * 20
    found, audio = blocks(file)
    assert [k for k, _ in found] == [0, 4, 6, 1] and found[3][1] == library.NEW_PADDING
    assert audio == AUDIO and os.stat(file).st_mode & 0o777 == 0o640
    assert list(tmp_path.iterdir()) == [file]
    set_genre(file, "Ä")  # now it fits
    assert flac_tags(file)["genre"] == "Ä" and blocks(file)[1] == AUDIO


def test_set_genre_adds_missing_tags(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(b"fLaC" + bytes([0x80]) + (34).to_bytes(3, "big") + bytes(34) + AUDIO)
    set_genre(file, "House")
    assert flac_tags(file) == {"genre": "House"} and blocks(file)[1] == AUDIO
    assert flac_info(file) is None  # the STREAMINFO is kept as it was (zeros)


@pytest.mark.parametrize("data", [b"", b"ID3", b"fLaC", b"fLaC\x84\x00\x00\x08\xff\xff\xff\xff\x00\x00\x00\x00"])
def test_set_genre_refuses_broken_files(tmp_path, data):
    file = tmp_path / "a.flac"
    file.write_bytes(data)
    with pytest.raises(ValueError):
        set_genre(file, "House")
    assert file.read_bytes() == data


def test_library_genres(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["PURL=https://www.youtube.com/watch?v=VXGynIEVjfo", "GENRE=Music"], padding=100))
    lib = Library(tmp_path)
    lib.scan()
    assert lib.genres == {str(file): "Music"} and lib.genre(str(file)) == ""
    lib.set_genre(str(file), "Techno")
    assert lib.genre(str(file)) == "Techno" and flac_tags(file)["genre"] == "Techno"
    other = tmp_path / "b.flac"
    other.write_bytes(flac(["GENRE=Soul"]))
    assert lib.genre(str(other)) == "Soul"  # read when first asked
