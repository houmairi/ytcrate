import struct

from ytcrate.library import Library, flac_tags, video_id


def flac(tags, picture=b""):
    def block(kind, data, last=False):
        return bytes([kind | (0x80 if last else 0)]) + len(data).to_bytes(3, "big") + data

    def text(s):
        raw = s.encode()
        return struct.pack("<I", len(raw)) + raw

    comments = text("vendor") + struct.pack("<I", len(tags)) + b"".join(text(t) for t in tags)
    return b"fLaC" + block(0, bytes(34)) + block(6, picture) + block(4, comments, last=True)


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
