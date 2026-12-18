import json
from pathlib import Path

from ytcrate import yt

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
    assert {"home:/m", "temp:/t"} < set(args)
    assert args[args.index("-o") + 1] == "50%% ⧸ a： b？/007 - %(title)s.%(ext)s"
    assert args[args.index("--download-archive") + 1] == "/m/archive.txt"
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
