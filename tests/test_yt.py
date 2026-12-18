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
