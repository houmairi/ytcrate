import os
import struct
from pathlib import Path

import pytest

from audio import CODECS, make
from ytcrate.library import (
    MARK, Library, audio_info, bpm_text, is_audio, own_mark, own_tags, read_tags, real_genre, set_genre,
    set_tags, video_id, whole_bpm, write_own,
)

URL = "https://www.youtube.com/watch?v=VXGynIEVjfo"
FORMATS = list(CODECS)  # m4a opus mp3 aiff flac


def streaminfo(rate=48000, channels=2, samples=48000 * 3):
    bits = (rate << 44) | ((channels - 1) << 41) | (15 << 36) | samples
    return bytes(10) + bits.to_bytes(8, "big") + bytes(16)


def flac(tags, picture=b"", padding=None):
    """A FLAC header as yt-dlp writes it (3 s of 48 kHz stereo), without audio frames."""
    def block(kind, data, last=False):
        return bytes([kind | (0x80 if last else 0)]) + len(data).to_bytes(3, "big") + data

    def text(s):
        raw = s.encode()
        return struct.pack("<I", len(raw)) + raw

    comments = text("vendor") + struct.pack("<I", len(tags)) + b"".join(text(t) for t in tags)
    # a cover as yt-dlp embeds it: type 3 (front), MIME type, description, size, data
    cover = struct.pack(">I", 3) + text_be("image/png") + text_be("") + bytes(16) + text_be(picture)
    pictures = block(6, cover) if picture else b""
    if padding is None:
        return b"fLaC" + block(0, streaminfo()) + pictures + block(4, comments, last=True)
    return b"fLaC" + block(0, streaminfo()) + block(4, comments) + pictures + block(1, bytes(padding), last=True)


def text_be(s) -> bytes:
    raw = s.encode() if isinstance(s, str) else s
    return struct.pack(">I", len(raw)) + raw


def test_reads_id_behind_a_cover_picture(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["TITLE=Ä=b", f"purl={URL}"], b"x" * 70000))
    assert read_tags(file)["title"] == "Ä=b"
    assert video_id(file) == "VXGynIEVjfo"


@pytest.mark.parametrize("kind", FORMATS)
def test_reads_the_link_where_yt_dlp_puts_it(tmp_path, kind):
    """--embed-metadata (ffmpeg) writes the link into purl and comment; M4A keeps only the
    comment, FLAC and Opus get the description in the comment first."""
    description = "Remix of https://youtu.be/AAAAAAAAAAA"
    comment = URL if kind in ("m4a", "aiff", "mp3") else f"{description};{URL}"
    file = make(tmp_path / f"a.{kind}", {"title": "Love", "artist": "Laurent", "genre": "Music",
                                         "purl": URL, "comment": comment, "description": description})
    tags = read_tags(file)
    assert (tags["title"], tags["artist"], tags["genre"]) == ("Love", "Laurent", "Music")
    assert video_id(file) == "VXGynIEVjfo"
    rate, channels, seconds = audio_info(file)
    assert (rate, channels) == (48000, 2) and 0.15 < seconds < 0.3


def test_a_description_with_links_is_no_video_link(tmp_path):
    assert video_id("x", {"comment": "Remix of https://youtu.be/AAAAAAAAAAA;" + URL}) is None
    assert video_id("x", {"comment": "https://youtu.be/AAAAAAAAAAA;" + URL}) is None
    assert video_id("x", {"comment": f" {URL} "}) == "VXGynIEVjfo"
    assert video_id("x", {"comment": URL, "purl": "https://youtu.be/BBBBBBBBBBB"}) == "BBBBBBBBBBB"


def test_broken_files_are_ignored(tmp_path):
    for number, data in enumerate([b"", b"ID3", b"fLaC", b"fLaC\x84\x00\x00\x08\xff\xff\xff\xff\x00\x00\x00\x00"]):
        for kind in FORMATS:
            file = tmp_path / f"{number}.{kind}"
            file.write_bytes(data)
            assert video_id(file) is None and read_tags(file) == {} and audio_info(file) is None


def test_scan_finds_every_format(tmp_path):
    (tmp_path / "dec 2026").mkdir()
    file = tmp_path / "dec 2026" / "001 - x.flac"
    file.write_bytes(flac([f"PURL={URL}"]))
    for number, kind in enumerate(FORMATS):
        link = f"https://youtu.be/{number:011d}"  # M4A: only in the comment
        make(tmp_path / "YouTube" / f"t.{kind}", {"purl": link, "comment": link, "genre": "Soul"})
    make(tmp_path / "YouTube" / "t.wav", {"comment": "https://youtu.be/wav00000000"})
    make(tmp_path / "YouTube" / "own.m4a", {"genre": "Soul"})  # no link: not from YouTube
    (tmp_path / "archive.txt").write_text("youtube VXGynIEVjfo\nyoutube aaaaaaaaaaa\n\n")
    library = Library(tmp_path)
    library.scan()
    assert library.path("VXGynIEVjfo") == str(file)
    m4a = str(tmp_path / "YouTube" / "t.m4a")
    assert library.files == {"VXGynIEVjfo": str(file)} | {
        f"{n:011d}": str(tmp_path / "YouTube" / f"t.{k}") for n, k in enumerate(FORMATS)}
    assert library.genre(m4a) == "Soul"
    assert library.archived == {"VXGynIEVjfo", "aaaaaaaaaaa"}
    file.unlink()
    assert library.path("VXGynIEVjfo") is None


def test_is_audio():
    assert all(is_audio(f"/m/a b.{k.upper()}") for k in [*FORMATS, "aif", "ogg"])
    assert not is_audio("/m/a.m3u") and not is_audio("/m/.a.flac.ytcrate-tmp")


def test_real_genre():
    assert real_genre("Music") == real_genre(" people & blogs ") == real_genre(None) == ""
    assert real_genre(" Deep House ") == "Deep House"


def decoded(path) -> bytes:
    """The audio as samples (ffmpeg): a tag change must not touch it."""
    import subprocess
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-f", "s16le", "-"],
                          capture_output=True, check=True).stdout


@pytest.mark.parametrize("kind", FORMATS)
def test_set_genre_in_every_format(tmp_path, kind):
    file = make(tmp_path / f"a.{kind}", {"title": "x", "genre": "Music", "purl": URL, "comment": URL})
    os.chmod(file, 0o640)
    audio = decoded(file)
    set_genre(file, "Drum & Bass")
    tags = read_tags(file)
    assert (tags["genre"], tags["title"]) == ("Drum & Bass", "x") and video_id(file) == "VXGynIEVjfo"
    set_genre(file, "Hip-Hop " * 200)  # bigger than any padding
    set_genre(file, "Ä")
    assert read_tags(file)["genre"] == "Ä" and decoded(file) == audio
    assert list(tmp_path.iterdir()) == [file]
    if os.name != "nt":  # Windows has no such modes
        assert os.stat(file).st_mode & 0o777 == 0o640
    assert audio_info(file)[:2] == (48000, 2)


@pytest.mark.parametrize("kind", FORMATS)
def test_set_tags_on_a_file_without_tags_and_removing_one(tmp_path, kind):
    file = make(tmp_path / f"a.{kind}")
    set_tags(file, {"purl": URL, "GENRE": "House"})
    assert video_id(file) == "VXGynIEVjfo" and read_tags(file)["genre"] == "House"
    set_tags(file, {"genre": ""})
    assert "genre" not in read_tags(file) and video_id(file) == "VXGynIEVjfo"


def test_set_genre_replaces_every_genre_in_any_case(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac(["TITLE=x", "GENRE=Music", "genre=Other", "PURL=u"], b"p" * 3000, 500))
    set_genre(file, "Drum & Bass")
    assert read_tags(file) == {"title": "x", "purl": "u", "genre": "Drum & Bass"}


def test_id3_version_is_kept(tmp_path):
    from mutagen.id3 import ID3
    file = make(tmp_path / "a.mp3", {"genre": "Music"})
    tags = ID3(file)
    tags.save(v2_version=3)
    set_genre(file, "House")
    assert ID3(file).version[:2] == (2, 3) and read_tags(file)["genre"] == "House"


@pytest.mark.parametrize("data", [b"", b"ID3", b"fLaC", b"fLaC\x84\x00\x00\x08\xff\xff\xff\xff\x00\x00\x00\x00"])
@pytest.mark.parametrize("kind", ["flac", "m4a", "mp3"])
def test_set_genre_refuses_broken_files(tmp_path, data, kind):
    file = tmp_path / f"a.{kind}"
    file.write_bytes(data)
    with pytest.raises(ValueError):
        set_genre(file, "House")
    assert file.read_bytes() == data and list(tmp_path.iterdir()) == [file]


def test_a_failed_write_leaves_the_file_as_it_was(tmp_path, monkeypatch):
    file = make(tmp_path / "a.m4a", {"genre": "Music"})
    before = file.read_bytes()
    from mutagen.mp4 import MP4

    def broken(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(MP4, "save", broken)
    with pytest.raises(OSError):
        set_genre(file, "House")
    assert file.read_bytes() == before and list(tmp_path.iterdir()) == [file]


def test_library_genres(tmp_path):
    file = tmp_path / "a.flac"
    file.write_bytes(flac([f"PURL={URL}", "GENRE=Music"], padding=100))
    lib = Library(tmp_path)
    lib.scan()
    assert lib.genres == {str(file): "Music"} and lib.genre(str(file)) == ""
    lib.set_genre(str(file), "Techno")
    assert lib.genre(str(file)) == "Techno" and read_tags(file)["genre"] == "Techno"
    other = tmp_path / "b.m4a"
    make(other, {"genre": "Soul"})
    assert lib.genre(str(other)) == "Soul"  # read when first asked


@pytest.mark.parametrize("kind", FORMATS)
def test_bpm_and_key_where_each_format_keeps_them(tmp_path, kind):
    """TBPM / TKEY in ID3, tmpo (whole numbers) and free-form initialkey in M4A, BPM and
    INITIALKEY in Vorbis comments; the comment as a COMM frame in ID3."""
    import mutagen
    file = make(tmp_path / f"a.{kind}", {"genre": "Music", "comment": URL, "purl": URL})
    # M4A has no purl from yt-dlp: ytcrate writes it before the comment loses the bare link
    set_tags(file, {"bpm": bpm_text(123.97, whole_bpm(file)), "initialkey": "Am", "comment": f"Love {URL}",
                    "purl": URL})
    tags = read_tags(file)
    assert (tags["bpm"], tags["initialkey"]) == ("124" if kind == "m4a" else "123.97", "Am")
    assert tags["comment"] == f"Love {URL}" and video_id(file) == "VXGynIEVjfo"
    raw = mutagen.File(file).tags
    if kind in ("mp3", "aiff"):
        assert (str(raw["TBPM"]), str(raw["TKEY"])) == ("123.97", "Am")
        assert [str(f) for f in raw.getall("COMM")] == [f"Love {URL}"] and not raw.getall("TXXX:comment")
    elif kind == "m4a":
        assert raw["tmpo"] == [124] and raw["----:com.apple.iTunes:initialkey"] == [b"Am"]
    else:
        assert ("BPM", "123.97") in list(raw) and ("INITIALKEY", "Am") in list(raw)


def test_bpm_text():
    assert [bpm_text(b) for b in (124.0, 123.97, 123.966, 87.5)] == ["124", "123.97", "123.97", "87.5"]
    assert bpm_text(123.5, whole=True) == "124" and whole_bpm("/m/a.M4A") and not whole_bpm("a.mp3")


def test_own_tags_never_overwrite_others():
    values = {"artist": "Laurent", "title": "Love", "bpm": "124", "initialkey": "Am"}
    # empty fields are written and marked as ytcrate's
    changes = own_tags({"title": "x"}, values)
    assert changes.keys() == {"artist", "bpm", "initialkey", MARK}
    assert own_mark(changes) == {"artist": "Laurent", "bpm": "124", "initialkey": "Am"}
    # a title from someone else stays, unless it counts as ytcrate's (yt-dlp, just downloaded)
    assert own_tags({"title": "x"}, {"title": "Love"}) == {}
    assert own_tags({"title": "x"}, {"title": "Love"}, ours=("title",))["title"] == "Love"
    # ytcrate's own value may change (a new analysis, Camelot instead of Am) ...
    tags = {"initialkey": "Am", MARK: '{"initialkey": "Am"}'}
    assert own_tags(tags, {"initialkey": "8A"}) == {"initialkey": "8A", MARK: '{"initialkey": "8A"}'}
    assert own_tags(tags, {"initialkey": "Am"}) == {}
    # ... not once Mixxx, Mixed In Key or the user changed it
    assert own_tags({"initialkey": "8A - Energy 6", MARK: '{"initialkey": "Am"}'}, {"initialkey": "Am"}) == {}
    # the same value from someone else is left theirs; a broken mark counts for nothing
    assert own_tags({"bpm": "124"}, {"bpm": "124"}) == {}
    assert own_tags({"bpm": "120", MARK: "{broken"}, {"bpm": "124"}) == {}
    assert own_tags({}, {"bpm": "", "initialkey": ""}) == {}


@pytest.mark.parametrize("kind", FORMATS)
def test_write_own_in_every_format(tmp_path, kind):
    file = make(tmp_path / f"a.{kind}", {"genre": "Music", "purl": URL, "comment": URL, "artist": "Mixed In Key fan"})
    bpm = bpm_text(123.97, whole_bpm(file))
    assert write_own(file, {"bpm": bpm, "initialkey": "Am", "artist": "Laurent"}) == ["bpm", "initialkey"]
    assert write_own(file, {"bpm": bpm, "initialkey": "8A"}) == ["bpm", "initialkey"]  # its own: updated
    set_tags(file, {"initialkey": "9A"})  # another program
    assert write_own(file, {"initialkey": "Am"}) == []
    tags = read_tags(file)
    assert (tags["bpm"], tags["initialkey"], tags["artist"]) == (bpm, "9A", "Mixed In Key fan")
    assert own_mark(tags) == {"bpm": bpm, "initialkey": "8A"} and video_id(file) == "VXGynIEVjfo"


def test_write_own_refuses_broken_files(tmp_path):
    file = tmp_path / "a.m4a"
    file.write_bytes(b"junk")
    with pytest.raises(ValueError):
        write_own(file, {"bpm": "124"})
