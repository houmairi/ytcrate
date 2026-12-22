from test_library import flac
from ytcrate import crates, yt


def sample():
    return [
        yt.Track("aaaaaaaaaaa", "Own", "Me", 200, playlist="Set: 1", index=4),
        yt.Track("bbbbbbbbbbb", "Followed", "Them", playlist="Deep", index=2, followed=True,
                 source="https://www.youtube.com/playlist?list=PLx", genre="Deep House"),
        yt.Track("ccccccccccc", "Searched, \"quoted\"", "Ä", source="ytsearch30:x"),
    ]


def test_track_dict_round_trip():
    for track in sample():
        assert yt.Track.from_dict(track.to_dict()) == track
    assert yt.Track.from_dict({"id": "ddddddddddd"}) == yt.Track("ddddddddddd", "ddddddddddd")


def test_m3u_has_relative_paths_and_keeps_missing_tracks(tmp_path):
    music = tmp_path / "music"
    file = music / "Set 1" / "004 - Own.flac"
    file.parent.mkdir(parents=True)
    file.write_bytes(b"fLaC")
    crate = crates.Crate(crates.file_for(music, "Friday / late"))
    assert crate.file == music / "Playlists" / "Friday ⧸ late.m3u" and crate.name == "Friday ⧸ late"
    assert crate.add(sample()) == 3 and crate.add(sample()[:1]) == 0
    crate.save({"aaaaaaaaaaa": str(file)}.get)
    lines = crate.file.read_text().splitlines()
    assert lines[0] == "#EXTM3U"
    assert lines[2:4] == ["#EXTINF:200,Me - Own", "../Set 1/004 - Own.flac"]
    # missing tracks: only the comment, other players skip them
    assert all(line.startswith("#") for line in lines[4:])

    again = crates.load(crate.file)
    assert again.tracks == sample()
    assert again.paths == {"aaaaaaaaaaa": str(file)}
    assert [c.name for c in crates.load_all(music)] == ["Friday ⧸ late"]


def test_reorder_and_remove(tmp_path):
    crate = crates.Crate(tmp_path / "c.m3u")
    crate.add([yt.Track(f"{i:011d}", str(i)) for i in range(5)])
    names = lambda: "".join(t.title for t in crate.tracks)
    assert crate.move([3, 4], 1) == [1, 2] and names() == "03412"
    assert crate.move([0], 5) == [4] and names() == "34120"
    assert crate.move([2], 2) == [2] and names() == "34120"
    crate.remove([0, 4, 9])
    assert names() == "412"


def test_entries_of_other_tools_are_kept(tmp_path):
    folder = tmp_path / "Playlists"
    folder.mkdir()
    (tmp_path / "yt.flac").write_bytes(flac(["TITLE=Love", "ARTIST=Laurent",
                                             "purl=https://www.youtube.com/watch?v=VXGynIEVjfo"]))
    file = folder / "mixed.m3u"
    file.write_text("#EXTM3U\n#EXTINF:100,Some - CD rip\n/cd/rip.flac\n../yt.flac\nbroken\n")
    crate = crates.load(file)
    assert [(t.id, t.title, t.channel) for t in crate.tracks] == [("VXGynIEVjfo", "Love", "Laurent")]
    assert crate.foreign == ["#EXTINF:100,Some - CD rip", "/cd/rip.flac", "broken"]
    crate.save()
    assert crates.load(file).foreign == crate.foreign
    assert "../yt.flac" in file.read_text()


def test_youtube_files_of_any_format_in_other_tools_m3u(tmp_path):
    from audio import make

    folder = tmp_path / "Playlists"
    folder.mkdir()
    make(tmp_path / "a.m4a", {"title": "Love", "artist": "Laurent",  # M4A: the link in the comment
                              "comment": "https://www.youtube.com/watch?v=VXGynIEVjfo"})
    make(tmp_path / "b.mp3", {"title": "Two", "purl": "https://www.youtube.com/watch?v=00000000002"})
    make(tmp_path / "own.m4a", {"title": "Own"})
    file = folder / "set.m3u"
    file.write_text("#EXTM3U\n../a.m4a\n../own.m4a\n../b.mp3\n")
    crate = crates.load(file)
    assert [(t.id, t.title, t.channel) for t in crate.tracks] == [
        ("VXGynIEVjfo", "Love", "Laurent"), ("00000000002", "Two", "")]
    assert crate.paths["VXGynIEVjfo"] == str(tmp_path / "a.m4a") and crate.foreign == ["../own.m4a"]
