import xml.etree.ElementTree as ET

from audio import make
from ytcrate import crates, rekordbox, yt
from ytcrate.crates import Entry
from ytcrate.library import set_tags
from ytcrate.rekordbox import Track, build, location, tonality, write, write_crates


def parse(data: bytes):
    root = ET.fromstring(data)
    tracks = {t.get("TrackID"): t.attrib for t in root.find("COLLECTION")}
    folder = root.find("PLAYLISTS/NODE/NODE")
    lists = {
        node.get("Name"): [tracks[t.get("Key")]["Name"] for t in node.findall("TRACK")]
        for node in folder.findall("NODE")
    }
    return root, tracks, lists


def test_location_is_a_file_uri_as_rekordbox_writes_it():
    assert location("/home/dj/Music/Über Bass/a b&c.m4a", windows=False) == (
        "file://localhost/home/dj/Music/%C3%9Cber%20Bass/a%20b%26c.m4a")
    assert location(r"C:\Users\Jürgen\Music\My Set\track #1.mp3", windows=True) == (
        "file://localhost/C:/Users/J%C3%BCrgen/Music/My%20Set/track%20%231.mp3")


def test_tonality_in_rekordbox_spelling():
    assert [tonality(k) for k in ("Am", "8A", "C#m", "G#m", "F#", "Bbm", "A minor", "", "nope")] == [
        "Am", "Am", "Dbm", "Abm", "F#", "Bbm", "Am", "", ""]


def test_build_keeps_crate_order_shares_tracks_and_leaves_out_unknown_values():
    a = Track("/m/a.m4a", "A & B <live>", "Ärzte", "House", 245, 124.0, "Am", 1000, 48000, "2026-12-22")
    b = Track("/m/b b.mp3", "B\x01", seconds=0)  # no BPM, key, genre or length
    c = Track("/m/c.flac", "C", bpm=99.5)
    data = build({"Friday": [c, a, b], "Ünïcode: set": [a, c]}, windows=False)
    assert data.startswith(b'<?xml version="1.0" encoding="UTF-8"?>\n<DJ_PLAYLISTS')
    root, tracks, lists = parse(data)
    assert root.tag == "DJ_PLAYLISTS" and root.get("Version") == "1.0.0"
    assert root.find("COLLECTION").get("Entries") == "3"
    assert lists == {"Friday": ["C", "A & B <live>", "B"], "Ünïcode: set": ["A & B <live>", "C"]}
    first = tracks["2"]
    assert first == {
        "TrackID": "2", "Name": "A & B <live>", "Artist": "Ärzte", "Genre": "House", "Kind": "M4A File",
        "Size": "1000", "TotalTime": "245", "DateAdded": "2026-12-22", "SampleRate": "48000",
        "AverageBpm": "124.00", "Tonality": "Am", "Location": "file://localhost/m/a.m4a",
    }
    assert tracks["3"] == {"TrackID": "3", "Name": "B", "Kind": "MP3 File",
                           "Location": "file://localhost/m/b%20b.mp3"}
    assert tracks["1"]["AverageBpm"] == "99.50" and "Tonality" not in tracks["1"]
    folder = root.find("PLAYLISTS/NODE")
    assert (folder.get("Name"), folder.get("Count")) == ("ROOT", "1")
    node = folder.find("NODE")
    assert (node.get("Name"), node.get("Type"), node.get("Count")) == ("ytcrate", "0", "2")
    friday = node.find("NODE")
    assert (friday.get("Type"), friday.get("KeyType"), friday.get("Entries")) == ("1", "0", "3")


def test_windows_locations_and_empty_crates():
    data = build({"Set": [Track(r"C:\Musik\Größe 1.aiff", "G")], "Empty": []}, windows=True)
    _, tracks, lists = parse(data)
    assert tracks["1"]["Location"] == "file://localhost/C:/Musik/Gr%C3%B6%C3%9Fe%201.aiff"
    assert tracks["1"]["Kind"] == "AIFF File"
    assert lists == {"Set": ["G"], "Empty": []}


def test_write_replaces_the_file_only_when_it_changes(tmp_path):
    file = tmp_path / "sub" / rekordbox.FILE_NAME
    assert write(file, {"A": [Track("/m/a.mp3", "A")]}, windows=False)
    stamp = file.stat().st_mtime_ns
    assert not write(file, {"A": [Track("/m/a.mp3", "A")]}, windows=False)
    assert file.stat().st_mtime_ns == stamp
    assert write(file, {"A": [Track("/m/a.mp3", "A")], "B": []}, windows=False)
    assert parse(file.read_bytes())[2] == {"A": ["A"], "B": []}
    assert [f.name for f in file.parent.iterdir()] == [rekordbox.FILE_NAME]  # no temp file left


def test_write_crates_reads_tags_then_what_ytcrate_knows(tmp_path):
    music = tmp_path / "Müsic folder"
    tagged = make(music / "YouTube" / "tagged one.mp3", {"title": "Tagged", "artist": "Band", "genre": "Techno"})
    set_tags(tagged, {"bpm": "126", "initialkey": "8A"})
    plain = make(music / "YouTube" / "plain.m4a", {"genre": "Music"})  # YouTube's category: no genre
    box = crates.Crate(crates.file_for(music, "Night"), tracks=[
        yt.Track("p" * 11, "Plain title", "Plain channel", duration=200),
        yt.Track("x" * 11, "Not downloaded"),
        yt.Track("t" * 11, "Ignored: the tag wins"),
    ])
    files = {"t" * 11: str(tagged), "p" * 11: str(plain)}
    known = {"p" * 11: (100.0, "C#m"), "t" * 11: (None, "")}  # Mixxx / the index
    seen = []

    def bpm_key(entry: Entry):
        seen.append(entry.id)
        return known.get(entry.id)

    file = music / rekordbox.FILE_NAME
    assert write_crates(file, [box], files.get, bpm_key)
    _, tracks, lists = parse(file.read_bytes())
    assert lists == {"Night": ["Plain title", "Tagged"]}
    assert seen == ["p" * 11, "t" * 11]
    plain_track, tagged_track = tracks["1"], tracks["2"]
    assert plain_track["Artist"] == "Plain channel" and "Genre" not in plain_track
    assert (plain_track["AverageBpm"], plain_track["Tonality"]) == ("100.00", "Dbm")
    assert plain_track["Kind"] == "M4A File" and plain_track["SampleRate"] == "48000"
    assert plain_track["TotalTime"] == "200"  # the file's 0.2 s round to 0: the crate's length
    assert (tagged_track["Artist"], tagged_track["Genre"]) == ("Band", "Techno")
    assert (tagged_track["AverageBpm"], tagged_track["Tonality"]) == ("126.00", "Am")
    assert tagged_track["Location"] == location(str(tagged))  # this system's paths
    assert "M%C3%BCsic%20folder/YouTube/tagged%20one.mp3" in tagged_track["Location"]
    assert not write_crates(file, [box], files.get, bpm_key)  # nothing changed

    box.move([1], 0)  # only the track that is not downloaded moved: the XML stays
    assert not write_crates(file, [box], files.get, bpm_key)
    box.move([2], 0)
    assert write_crates(file, [box], files.get, bpm_key)
    assert parse(file.read_bytes())[2] == {"Night": ["Tagged", "Plain title"]}
