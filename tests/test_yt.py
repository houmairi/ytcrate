import pytest
import json
import os
from pathlib import Path

from ytcrate import yt, ytdlp_fetch

M, T = Path("/m"), Path("/t")


def test_search_text_or_link():
    assert yt.search_url(" daft punk ") == "ytsearch30:daft punk"
    assert yt.search_url("https://youtu.be/K0HSD_i2DvA") == "https://youtu.be/K0HSD_i2DvA"


def test_parse_tracks():
    entries = [
        {"id": "VXGynIEVjfo", "title": "Love", "channel": "Laurent - Topic", "duration": 152.0},
        None,
        {"id": "UCxxxxxxxxxxxxxxxxxxxxxx", "title": "a channel"},
        {"id": "aaaaaaaaaaa", "title": "[Private video]"},
    ]
    love, private = yt.parse_tracks(json.dumps({"entries": entries}), "dec 2026")
    assert (love.channel, love.duration, love.index) == ("Laurent", 152, 1)
    assert private.index == 4 and not private.available  # keeps its playlist position
    (single,) = yt.parse_tracks(json.dumps({"id": "VXGynIEVjfo", "title": "Love"}))
    assert single.playlist is None


def test_playlist_download_uses_wiki_layout_and_archive():
    track = yt.Track("VXGynIEVjfo", "Love", playlist="50% / a: b?", index=7)
    args = yt.download_args(track, M, T, archived=False)
    assert {f"home:{M}", f"temp:{T}"} < set(args)
    assert args[args.index("-o") + 1] == "50%% ⧸ a： b？/007 - %(title)s.%(ext)s"
    assert args[args.index("--download-archive") + 1] == str(M / "archive.txt")
    assert args[-2:] == ["--", track.url]
    assert "--cookies-from-browser" not in args


def test_archive_is_skipped_when_it_would_block():
    in_playlist = yt.Track("VXGynIEVjfo", "Love", playlist="p", index=1)
    from_search = yt.Track("VXGynIEVjfo", "Love")
    assert "--download-archive" not in yt.download_args(in_playlist, M, T, archived=True)
    assert "--download-archive" not in yt.download_args(from_search, M, T, archived=False)


def test_parse_lines_and_errors():
    assert yt.parse_line("ytcrate-progress   12.3%\n") == ("progress", 12)
    assert yt.parse_line("ytcrate-file /m/a b.flac\n") == ("file", "/m/a b.flac")
    assert yt.parse_line("[info] something") is None
    assert yt.error_text("WARNING: x\nERROR: [youtube] gone\n") == "[youtube] gone"
    assert yt.error_text("") == "yt-dlp failed"


def test_genre_search_only_returns_playlists():
    query = yt.genre_query("Drum & Bass", "  old school  2026 ")
    assert query == "Drum & Bass old school 2026"
    url = yt.genre_url(query)
    assert url == (
        "https://www.youtube.com/results?search_query=Drum+%26+Bass+old+school+2026&sp=EgIQAw%3D%3D"
    )
    args = yt.genre_args(query)
    assert "--flat-playlist" in args and "-J" in args
    assert args[args.index("-I") + 1] == f":{yt.GENRE_RESULTS}" and yt.GENRE_RESULTS >= 20
    assert args[-2:] == ["--", url]


def test_parse_genre_playlists():
    def entry(pid, **more):
        return {"_type": "url", "ie_key": "YoutubeTab", "id": pid,
                "url": f"https://www.youtube.com/playlist?list={pid}", **more}

    entries = [
        entry("PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV", title="Deep House 2027", channel="Selected."),
        None,
        entry("PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV", title="the same again"),
        entry("RDCLAK5uy_kmPRjHDECIcuVwnKsx2Ng7fyNgFKWNJFs", title="a mix"),
        {"_type": "url", "id": "VXGynIEVjfo", "url": "https://www.youtube.com/watch?v=VXGynIEVjfo"},
        entry("PLWWCszdKnzA4Pwmo26Z0f7xaSeqHawOOM", uploader="Sibulele Mancayi"),
    ]
    first, second = yt.parse_genre_playlists(json.dumps({"entries": entries}))
    assert (first.title, first.channel, first.count, first.followed) == ("Deep House 2027", "Selected.", None, True)
    assert first.id == "PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV"
    assert (second.title, second.channel) == ("PLWWCszdKnzA4Pwmo26Z0f7xaSeqHawOOM", "Sibulele Mancayi")
    assert yt.parse_genre_playlists('{"entries": null}') == []


def test_playlist_counts():
    playlists = [yt.Playlist("a", "https://www.youtube.com/playlist?list=PLa"),
                 yt.Playlist("b", "https://www.youtube.com/playlist?list=PLb")]
    args = yt.count_args(playlists)
    assert args[args.index("-I") + 1] == "0" and "--ignore-errors" in args
    assert args[args.index("-O") + 1] == "playlist:ytcrate-count %(id)s %(playlist_count)s"
    assert args[-3:] == ["--", playlists[0].url, playlists[1].url]
    assert yt.parse_count("ytcrate-count PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV 168\n") == (
        "PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV", 168)
    assert yt.parse_count("ytcrate-count PLa NA") is None
    assert yt.parse_count("WARNING: something") is None


def test_followed_playlist_goes_to_followed_folder_without_archive():
    track = yt.Track("VXGynIEVjfo", "Love", playlist="Deep House: 2027", index=3, followed=True)
    args = yt.download_args(track, M, T, archived=False)
    assert args[args.index("-o") + 1] == "Followed/Deep House： 2027/003 - %(title)s.%(ext)s"
    assert "--download-archive" not in args
    (parsed,) = yt.parse_tracks(json.dumps({"entries": [{"id": "VXGynIEVjfo"}]}), "p", followed=True)
    assert parsed.followed and not yt.uses_archive(parsed)


def test_playlist_links():
    url = "https://www.youtube.com/playlist?list=PLSr_oFUba1jvgGaKhqcnEajazLQy-qydV"
    assert yt.playlist_link(f" {url} ") == url
    assert yt.playlist_link("https://music.youtube.com/watch?v=VXGynIEVjfo&list=PLx-1&index=3") == (
        "https://www.youtube.com/playlist?list=PLx-1")
    assert yt.playlist_link("https://www.youtube.com/watch?v=VXGynIEVjfo&list=RDVXGynIEVjfo") is None
    assert yt.playlist_link("https://youtu.be/K0HSD_i2DvA") is None
    assert yt.playlist_link("deep house list=PLx") is None
    assert yt.playlist_link("https://example.com/?list=PLx") is None

    info = yt.parse_playlist_info(json.dumps({"id": "PLx", "title": "Deep", "uploader": "Sel"}), url)
    assert (info.title, info.channel, info.url, info.followed) == ("Deep", "Sel", url, True)


def test_followed_playlist_round_trip():
    playlist = yt.Playlist("Deep", "https://www.youtube.com/playlist?list=PLx", "Sel", 12, True, "House")
    again = yt.Playlist.from_dict(json.loads(json.dumps(playlist.to_dict())))
    assert again == yt.Playlist("Deep", playlist.url, "Sel", None, True, "House")


def _mix(prefix, channel_of, n, seed=None):
    tracks = [yt.Track(f"{prefix}{i:06d}", f"{prefix} {i}", channel_of(i)) for i in range(n)]
    return ([seed] if seed else []) + tracks


def test_radio_command_is_the_limited_mix():
    assert yt.radio_url("VXGynIEVjfo") == "https://www.youtube.com/watch?v=VXGynIEVjfo&list=RDVXGynIEVjfo"
    args = yt.radio_args("VXGynIEVjfo")
    assert "--flat-playlist" in args and "-J" in args
    # without a limit yt-dlp pages through about 600 entries
    assert args[args.index("-I") + 1] == f":{yt.RADIO_FETCH}" and yt.RADIO_FETCH > yt.RADIO_SIZE
    assert args[-2:] == ["--", yt.radio_url("VXGynIEVjfo")]
    assert yt.playlist_link(yt.radio_url("VXGynIEVjfo")) is None  # not something to follow


def test_radio_seeds_are_other_artists():
    seed = yt.Track("VXGynIEVjfo", "Love", "")  # from a file: channel unknown
    mix = [
        yt.Track("VXGynIEVjfo", "Love", "Laurent"),
        yt.Track("aaaaaaaaaaa", "L'au revoir", "Laurent"),
        yt.Track("bbbbbbbbbbb", "[Private video]", "Gone"),
        yt.Track("ccccccccccc", "The Sky", "Sid"),
        yt.Track("ddddddddddd", "The Rain", "sid"),
        yt.Track("eeeeeeeeeee", "Arc", "Jakob"),
        yt.Track("fffffffffff", "More", "Max"),
    ]
    assert [t.id for t in yt.radio_seeds(seed, mix)] == ["ccccccccccc", "eeeeeeeeeee"]
    assert yt.radio_seeds(seed, mix[:2]) == []


def test_mix_radio_merges_without_seed_or_repeats():
    seed = yt.Track("seed0000000", "Delilah", "Fred")
    copy = yt.Track("copy0000000", "delilah ", "Fred - Topic")  # another upload of the seed
    first = _mix("aaaaa", lambda i: "Fred" if i < 10 else f"A{i}", 30, seed) + [copy]
    second = _mix("bbbbb", lambda i: f"B{i}", 30) + first[5:8]
    third = _mix("ccccc", lambda i: "Fred", 30)
    radio = yt.mix_radio(seed, [first, second, third])
    ids = [t.id for t in radio]
    assert len(radio) == yt.RADIO_SIZE and len(set(ids)) == len(ids)
    assert seed.id not in ids and copy.id not in ids
    # turn by turn (the seed fills the first mix's first place)
    assert ids[:4] == ["bbbbb000000", "ccccc000000", "aaaaa000000", "bbbbb000001"]
    assert sum(t.channel == "Fred" for t in radio) == yt.RADIO_PER_CHANNEL
    assert [t.index for t in radio] == list(range(1, yt.RADIO_SIZE + 1))


def test_mix_radio_fills_up_when_one_artist_is_all_there_is():
    seed = yt.Track("seed0000000", "Delilah", "Fred")
    radio = yt.mix_radio(seed, [_mix("aaaaa", lambda i: "Fred" if i % 10 else "Other", 40, seed)])
    ids = [t.id for t in radio]
    assert len(ids) == 25 and ids == sorted(ids)  # mix order kept
    assert "aaaaa000030" in ids  # the other artist is not pushed out by the filling
    assert yt.mix_radio(seed, [_mix("aaaaa", lambda i: "Fred", 3)]) != []
    assert yt.mix_radio(seed, []) == []


def test_channel_links_are_normalised():
    playlists = "https://www.youtube.com/@Someone/playlists"
    for text in [
        "@Someone", " Someone ", "https://www.youtube.com/@Someone", "youtube.com/@Someone/",
        "https://www.youtube.com/@Someone/playlists", "http://m.youtube.com/@Someone/videos?view=0",
        "https://music.youtube.com/@Someone#top", "https://www.youtube.com/%40Someone/playlists",
    ]:
        assert yt.channel_url(text) == playlists, text
    assert yt.channel_url("@café.dj-1") == "https://www.youtube.com/@café.dj-1/playlists"
    assert yt.channel_url("https://www.youtube.com/channel/UCabc_-9") == (
        "https://www.youtube.com/channel/UCabc_-9/playlists"
    )
    assert yt.channel_url("") == yt.channel_url("  ") == ""  # none
    for text in [
        "two words", "https://www.youtube.com/watch?v=VXGynIEVjfo",
        "https://www.youtube.com/playlist?list=PLx", "https://example.com/@Someone", "@",
    ]:
        assert yt.channel_url(text) is None, text
    assert yt.channel_name(playlists) == "@Someone"
    assert yt.channel_name("") == ""


def test_cookie_browser_goes_into_every_command():
    track = yt.Track("VXGynIEVjfo", "Love", playlist="p", index=1)
    playlist = yt.Playlist("p", "https://www.youtube.com/playlist?list=PLx")
    commands = [
        yt.download_args(track, M, T, archived=False, cookies="brave"),
        yt.audio_args(track, "brave"),
        yt.list_args(playlist.url, "brave"),
        yt.genre_args("House", "brave"),
        yt.radio_args(track.id, "brave"),
        yt.count_args([playlist], "brave"),
    ]
    for args in commands:
        assert args[args.index("--cookies-from-browser") + 1] == "brave"
        assert args.index("--cookies-from-browser") < args.index("--")
    assert "--cookies-from-browser" not in yt.audio_args(track) + yt.list_args(playlist.url)


def _versions(table):
    """version_of for find_ytdlp: path -> version, None (does not run) for unknown paths."""
    return lambda path: table.get(path)


def _own(folder, version=None, stamp=True):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ytdlp_fetch.binary_name()
    path.write_text("own")
    if version and stamp:
        path.with_name(path.name + ytdlp_fetch.VERSION_SUFFIX).write_text(version + "\n")
    return str(path)


def test_version_key():
    assert yt.version_key("2026.12.12") > yt.version_key("2026.08.19")
    assert yt.version_key("2026.08.19.232435") > yt.version_key("2026.08.19")
    assert yt.version_key("2026.10.1") < yt.version_key("2026.10.10")


def test_ytdlp_lookup_order(tmp_path):
    folder = tmp_path / "bin"
    # nothing anywhere
    assert yt.find_ytdlp(folder, None, _versions({})) is None
    assert yt.find_ytdlp(None, None, _versions({})) is None
    # only the system's: used if it runs
    found = yt.find_ytdlp(folder, "/usr/bin/yt-dlp", _versions({"/usr/bin/yt-dlp": "2026.08.19"}))
    assert found == yt.Ytdlp("/usr/bin/yt-dlp", "2026.08.19", own=False)
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", _versions({})) is None  # broken
    # own copy first; its version comes from the release it was fetched from, without running it
    own = _own(folder, "2026.12.12")
    found = yt.find_ytdlp(folder, None, _versions({}))
    assert found == yt.Ytdlp(own, "2026.12.12", own=True)
    older = _versions({"/usr/bin/yt-dlp": "2026.08.19"})
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", older).path == own
    same = _versions({"/usr/bin/yt-dlp": "2026.12.12"})
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", same).path == own
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", _versions({})).path == own  # system one broken
    # a newer system yt-dlp wins
    newer = _versions({"/usr/bin/yt-dlp": "2026.12.12.010101"})
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", newer) == yt.Ytdlp("/usr/bin/yt-dlp", "2026.12.12.010101")


def test_own_ytdlp_without_version_stamp(tmp_path):
    folder = tmp_path / "bin"
    own = _own(folder, "2026.01.01", stamp=False)
    versions = {own: "2026.01.01", "/usr/bin/yt-dlp": "2026.08.19"}
    assert yt.find_ytdlp(folder, None, _versions(versions)).version == "2026.01.01"  # asked it
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", _versions(versions)).path == "/usr/bin/yt-dlp"
    # neither version known: keep the own one
    assert yt.find_ytdlp(folder, "/usr/bin/yt-dlp", _versions({"/usr/bin/yt-dlp": ""})).path == own


def test_ytdlp_is_looked_up_once(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "own_folder", tmp_path / "bin")
    monkeypatch.setattr(yt, "_found", False)
    monkeypatch.setattr(yt, "system_ytdlp", lambda: None)
    assert yt.ytdlp_info() is None
    assert yt.ytdlp() == "yt-dlp"  # fails to start: "yt-dlp not found"
    own = _own(tmp_path / "bin", "2026.12.12")
    assert yt.ytdlp() == "yt-dlp"  # cached until set up
    assert yt.ytdlp_info(refresh=True).path == own
    assert yt.ytdlp() == own


def test_ytdlp_version_runs_it(tmp_path):
    windows = os.name == "nt"  # a batch file there, a shell script elsewhere
    script = tmp_path / ("yt-dlp.cmd" if windows else "yt-dlp")
    script.write_text("@echo 2026.12.12\n" if windows else "#!/bin/sh\necho 2026.12.12\n")
    script.chmod(0o755)
    assert yt.ytdlp_version(str(script)) == "2026.12.12"
    assert yt.ytdlp_version(str(tmp_path / "missing")) is None
    script.write_text("@exit /b 3\n" if windows else "#!/bin/sh\nexit 3\n")
    assert yt.ytdlp_version(str(script)) is None


def test_download_formats():
    track = yt.Track("VXGynIEVjfo", "Love")
    m4a = yt.download_args(track, M, T, archived=False)
    assert m4a == yt.download_args(track, M, T, archived=False, audio_format="m4a")
    assert m4a == yt.download_args(track, M, T, archived=False, audio_format="wav")  # unknown: default
    # YouTube's AAC stream as it is (copied), or the best one converted to AAC 256 kbps
    assert m4a[m4a.index("-f") + 1] == "ba[ext=m4a]/ba"
    assert m4a[m4a.index("--audio-format") + 1] == "m4a" and m4a[m4a.index("--audio-quality") + 1] == "256K"
    for kind in yt.FORMATS:
        args = yt.download_args(track, M, T, archived=False, audio_format=kind)
        assert {"--embed-metadata", "-x" if kind != "aiff" else "--recode-video", kind} <= set(args)
        assert ("--embed-thumbnail" in args) == (kind != "aiff")  # yt-dlp fails on AIFF covers
        assert args[args.index("-o") + 1].endswith(".%(ext)s")
    mp3 = yt.download_args(track, M, T, archived=False, audio_format="mp3")
    assert mp3[mp3.index("--audio-quality") + 1] == "320K"
    aiff = yt.download_args(track, M, T, archived=False, audio_format="aiff")
    assert aiff[aiff.index("--postprocessor-args") + 1] == "Metadata+ffmpeg_o:-write_id3v2 1"


def test_meta_line():
    """What yt-dlp prints of a download (download_args): artist and track when YouTube has them."""
    args = yt.download_args(yt.Track("VXGynIEVjfo", "Love"), Path("/m"), Path("/t"), False)
    assert "after_move:ytcrate-meta %(.{artist,track,title,channel,uploader})j" in args
    line = 'ytcrate-meta {"artist": "Laurent Perez Del Mar", "track": "Love in the Sky", "title": "Love", "channel": ""}\n'
    assert yt.parse_line(line) == ("meta", {"artist": "Laurent Perez Del Mar", "track": "Love in the Sky", "title": "Love"})
    assert yt.parse_line("ytcrate-meta {broken") is None and yt.parse_line("ytcrate-meta []") is None


# Real titles from YouTube (and two made up for odd cases): (video title, channel) -> (artist, title)
TITLES = [
    ("Laurent Garnier - The Man With The Red Face (Official Video)", "Laurent Garnier",
     "Laurent Garnier", "The Man With The Red Face"),
    ("Fred again.. – Delilah (pull me out of this) [HD]", "Fred again..", "Fred again..", "Delilah (pull me out of this)"),
    ("Bicep — Glue (Official Audio) | Ninja Tune", "Ninja Tune", "Bicep", "Glue"),
    ("Disclosure - Latch ft. Sam Smith (Official Video)", "DisclosureVEVO", "Disclosure", "Latch ft. Sam Smith"),
    ("Kerri Chandler - Rain (Extended Mix)", "Defected Records", "Kerri Chandler", "Rain (Extended Mix)"),
    ("Peggy Gou - (It Goes Like) Nanana [Official Video]", "Peggy Gou", "Peggy Gou", "(It Goes Like) Nanana"),
    ("Jay-Z - 99 Problems", "JayZVEVO", "Jay-Z", "99 Problems"),
    ("Daft Punk - One More Time (Official Video)", "Daft Punk", "Daft Punk", "One More Time"),
    ("Rüfüs Du Sol - Innerbloom (What So Not Remix) [Lyric Video]", "RÜFÜS DU SOL", "Rüfüs Du Sol",
     "Innerbloom (What So Not Remix)"),
    ("Solomun - Boiler Room x Dekmantel", "Boiler Room", "Solomun", "Boiler Room x Dekmantel"),
    ('Artist - "Quoted Title" (Lyrics)', "Someone", "Artist", "Quoted Title"),
    ("Mall Grab - Can't (Free Download)", "Mall Grab", "Mall Grab", "Can't"),
    ("Kettama - It's Not Real (Out Now) // Steel City Dance Discs", "Kettama", "Kettama", "It's Not Real"),
    # no "Artist - Title": the channel is the artist
    ("Midnight City (Official Music Video)", "M83VEVO", "M83", "Midnight City"),
    ("Love Song | Official Music Video", "Some Band", "Some Band", "Love Song"),
    ("Strobe - Radio Edit", "deadmau5 - Topic", "deadmau5", "Strobe - Radio Edit"),  # Topic: title as is
    ("Cola", "CamelPhat - Topic", "CamelPhat", "Cola"),
    ("Charlotte de Witte | Tomorrowland 2023", "Tomorrowland", "Tomorrowland", "Charlotte de Witte | Tomorrowland 2023"),
    ("Live (Official Video)", "Band", "Band", "Live"),
]


@pytest.mark.parametrize("title, channel, artist, song", TITLES)
def test_artist_and_title_from_a_video_title(title, channel, artist, song):
    assert yt.artist_title(title, channel) == (artist, song)


def test_artist_and_track_from_youtube_win():
    assert yt.artist_title("Love in the Sky", "Laurent Perez del Mar - Topic", "Laurent Perez Del Mar",
                           "Love in the Sky") == ("Laurent Perez Del Mar", "Love in the Sky")
    assert yt.artist_title("A - B (Official Video)", "Chan", "", "Real Name") == ("Chan", "Real Name")
    assert yt.artist_title("", "") == ("", "")


def test_failures_of_an_old_ytdlp():
    assert yt.looks_outdated("ERROR: [youtube] abc: Unable to extract initial player response; please"
                             " report this issue ... Confirm you are on the latest version using  yt-dlp -U")
    assert yt.looks_outdated("WARNING: [youtube] nsig extraction failed: Some formats may be missing")
    assert yt.looks_outdated("ERROR: [youtube] abc: Requested format is not available")
    assert not yt.looks_outdated("ERROR: unable to download video data: HTTP Error 403: Forbidden")
    assert not yt.looks_outdated("ERROR: [youtube] abc: Private video")


def test_own_ytdlp_is_checked_every_few_days(tmp_path):
    binary = tmp_path / "yt-dlp"
    binary.write_text("")
    own = yt.Ytdlp(str(binary), "2026.12.12", own=True)
    assert yt.check_due(own)  # no stamp: not known which release it is
    stamp = ytdlp_fetch.version_file(binary)
    stamp.write_text("2026.12.12\n")
    now = stamp.stat().st_mtime
    assert not yt.check_due(own, now + 2 * 86400)
    assert yt.check_due(own, now + 4 * 86400)
    assert not yt.check_due(yt.Ytdlp("/usr/bin/yt-dlp", "2020.01.01"), now + 400 * 86400)  # the user's own
    assert not yt.check_due(None)


# Thumbnails as yt-dlp lists them (2026-12-24): own playlists and a playlist's own header have
# square pl_c pictures, genre results the first video's
OWN = [{"url": f"https://i.ytimg.com/pl_c/PLx/studio_square_thumbnail.jpg?sqp={s}", "height": s, "width": s}
       for s in (240, 480, 720)]
GENRE = [{"url": "https://i.ytimg.com/vi/v/hq720.jpg?sqp=a", "height": 202, "width": 360},
         {"url": "https://i.ytimg.com/vi/v/hq720.jpg?sqp=b", "height": 404, "width": 720}]


def test_thumbnail_is_the_smallest_big_enough_one():
    assert yt.thumbnail_url({"thumbnails": OWN}) == OWN[1]["url"]
    assert yt.thumbnail_url({"thumbnails": GENRE}) == GENRE[1]["url"]
    assert yt.thumbnail_url({"thumbnails": GENRE[:1]}) == GENRE[0]["url"]  # none big enough: the biggest
    assert yt.thumbnail_url({"thumbnails": [{"url": "https://i.ytimg.com/a.jpg"},
                                            {"url": "https://i.ytimg.com/b.jpg"}]}) == "https://i.ytimg.com/b.jpg"
    evil = [{"url": "https://evil.example/a.jpg", "width": 480, "height": 480},
            {"url": "http://i.ytimg.com/a.jpg", "width": 480, "height": 480}]
    assert yt.thumbnail_url({"thumbnails": evil}) == ""
    assert yt.thumbnail_url({}) == yt.thumbnail_url({"thumbnails": None}) == yt.thumbnail_url(None) == ""
    assert yt.thumbnail_url({"thumbnails": ["x", {"url": 3}]}) == ""


def test_all_three_lists_carry_thumbnails():
    own = json.dumps({"entries": [{"id": "PLx", "url": "https://www.youtube.com/playlist?list=PLx",
                                   "title": "Mine", "thumbnails": OWN}]})
    assert yt.parse_playlists(own)[0].thumbnail == OWN[1]["url"]
    genre = json.dumps({"entries": [{"url": "https://www.youtube.com/playlist?list=PLg", "title": "G",
                                     "thumbnails": GENRE}]})
    assert yt.parse_genre_playlists(genre)[0].thumbnail == GENRE[1]["url"]
    header = json.dumps({"id": "PLx", "title": "Mine", "thumbnails": OWN, "entries": []})
    assert yt.parse_playlist_info(header, "u").thumbnail == OWN[1]["url"]
    assert yt.parse_playlists(json.dumps({"entries": [{"id": "PLy", "url": "u", "title": "t"}]}))[0].thumbnail == ""


def test_followed_playlist_keeps_its_thumbnail():
    playlist = yt.Playlist("Deep", "https://www.youtube.com/playlist?list=PLx", thumbnail=OWN[0]["url"])
    assert yt.Playlist.from_dict(playlist.to_dict()).thumbnail == OWN[0]["url"]
    assert "thumbnail" not in yt.Playlist("a", "u").to_dict()
    assert yt.Playlist.from_dict({"url": "u", "thumbnail": "https://evil.example/a.jpg"}).thumbnail == ""
