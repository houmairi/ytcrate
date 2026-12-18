import os
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from test_index import make_mixxx
from test_library import flac
from ytcrate import app as app_module
from ytcrate import yt

DENIED = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


@pytest.fixture
def window(tmp_path, monkeypatch):
    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(yt, "ytdlp", lambda: str(Path(__file__).with_name("fake_ytdlp.py")))
    monkeypatch.setattr(app_module, "BULK_PAUSE_MS", 10)
    monkeypatch.setattr(app_module, "RETRY_PAUSE_MS", 10)
    music = tmp_path / "music"
    music.mkdir()
    window = make_window(qt, tmp_path)
    yield window
    window.close()
    assert not window.temp.exists()


def make_window(qt, tmp_path):
    """A window on tmp_path/music; settings and the Mixxx database live in tmp_path too."""
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window = app_module.Window(tmp_path / "music", settings, tmp_path / "mixxxdb.sqlite")
    window.wait = lambda until=None: _wait(qt, window, until)
    return window


def _wait(qt, window, until=None):
    end = time.time() + 20
    while window.running or window.queue or (until and not until()):
        assert time.time() < end, "downloads did not finish"
        qt.processEvents()
        time.sleep(0.005)


def tracks(n, playlist="p"):
    return [yt.Track(f"{i:011d}", f"Track {i}", playlist=playlist, index=i) for i in range(1, n + 1)]


def test_download_missing_and_drag(window):
    window.show_tracks([*tracks(8), yt.Track("a" * 11, "[Private video]", playlist="p", index=9)])
    assert window.missing.text() == "Download missing (8)"
    window.download_missing()
    window.download_missing()  # a second click must not queue anything twice
    assert len(window.queue) + len(window.running) == 8
    window.wait()
    assert len(list(window.music.glob("p/*.flac"))) == 8
    assert window.table.item(0, 0).text() == "✓ ready"
    assert window.table.item(8, 0).text() == "unavailable"
    assert not window.missing.isEnabled()
    items = [window.table.item(row, 1) for row in (0, 8)]
    urls = window.table.mimeData(items).urls()
    assert [u.toLocalFile() for u in urls] == [str(window.music / "p" / "00000000001.flac")]


def test_random_403_is_retried(window):
    (window.music / "errors.txt").write_text("\n".join([DENIED] * 7))
    window.download(tracks(1))
    window.wait()
    assert window.library.path("00000000001")


def test_gives_up_after_too_many_403(window):
    (window.music / "errors.txt").write_text("\n".join([DENIED] * 20))
    window.show_tracks(tracks(1))
    window.activate(0)
    window.wait()
    assert window.table.item(0, 0).text() == "✗ failed"


def test_other_errors_are_shown_and_can_be_retried_by_hand(window):
    window.show_tracks(tracks(1))
    (window.music / "errors.txt").write_text("ERROR: Video unavailable")
    window.activate(0)
    window.wait()
    assert window.table.item(0, 0).text() == "✗ failed"
    assert window.table.item(0, 0).toolTip() == "Video unavailable"
    window.activate(0)
    window.wait()
    assert window.table.item(0, 0).text() == "✓ ready"


def test_search_tracks_have_no_bulk_button_and_stay_out_of_the_archive(window):
    window.show_tracks(tracks(2, playlist=None))
    assert not window.missing.isEnabled()
    window.activate(0)
    window.wait()
    assert window.library.archived == set()


def test_missing_yt_dlp_is_reported(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp", lambda: "/nonexistent/yt-dlp")
    window.show_tracks(tracks(1))
    window.activate(0)
    window.wait()
    assert window.table.item(0, 0).text() == "✗ failed"


def test_genre_playlists_download_to_followed_without_archive(window):
    window.extra_field.setText(" 2026 ")
    window.open_genre("Deep House")
    assert window.heading.text() == "Genre: Deep House 2026 …"
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert window.stack.currentWidget() is window.results
    assert window.results.rowCount() == 25
    assert window.results.item(0, 1).text() == "Curator"
    assert [window.results.item(row, 2).text() for row in (0, 24)] == ["5", "?"]

    window.open_genre_playlist(0)
    window.wait(lambda: window.tracks)
    assert window.stack.currentWidget() is window.table and window.back.isVisibleTo(window)
    assert window.heading.text() == "Mix 0"
    assert window.missing.text() == "Download missing (3)"
    window.download_missing()
    window.wait()
    assert len(list(window.music.glob("Followed/Mix 0/*.flac"))) == 3
    assert window.library.archived == set()
    assert window.table.item(0, 0).text() == "✓ ready"

    window.back_to_genre()
    assert window.stack.currentWidget() is window.results and not window.back.isVisibleTo(window)


def test_new_genre_replaces_the_running_one(window):
    window.open_genre("Techno")
    window.open_genre("House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert window.heading.text() == "Genre: House (25 playlists)"
    window.open_genre("   ")  # empty custom genre: nothing happens
    assert window.heading.text() == "Genre: House (25 playlists)"


def test_follow_survives_restart_and_unfollow_keeps_files(window, tmp_path):
    window.open_genre("Deep House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert not window.follow_button.isVisibleTo(window)  # only on a playlist's tracks
    window.follow(window.genre_playlists[1])
    window.open_genre_playlist(0)
    window.wait(lambda: window.tracks)
    assert window.follow_button.isVisibleTo(window) and window.follow_button.text() == "Follow"
    window.follow_button.click()
    assert window.follow_button.text() == "✓ Following"
    assert [window.followed.item(row).text() for row in range(2)] == ["Mix 1", "Mix 0"]
    window.follow(window.genre_playlists[0])  # twice: still once
    assert window.followed.count() == 2
    window.download([window.tracks[0]])
    window.wait()

    # A track already in the folder (recognised by its purl tag) after a restart
    folder = window.music / "Followed" / "Mix 0"
    (folder / "002 - Track 2.flac").write_bytes(
        flac(["purl=https://www.youtube.com/watch?v=00000000002"]))
    window.close()
    qt = QApplication.instance()
    again = make_window(qt, tmp_path)
    try:
        saved = again.followed_playlists()
        assert [(p.title, p.channel, p.genre, p.followed) for p in saved] == [
            ("Mix 1", "Curator", "Deep House", True), ("Mix 0", "Curator", "Deep House", True)]
        again.open_followed(again.followed.item(1))
        again.wait(lambda: again.tracks)
        assert again.heading.text() == "Mix 0" and not again.back.isVisibleTo(again)
        assert again.follow_button.text() == "✓ Following"
        assert again.table.item(1, 0).text() == "✓ ready"
        assert again.missing.text() == "Download missing (2)"  # 1 has no purl in the fake
        again.download_missing()
        again.wait()
        assert len(list(folder.glob("*.flac"))) == 3
        assert again.library.archived == set()

        again.follow_button.click()  # unfollow
        assert again.followed.count() == 1 and again.follow_button.text() == "Follow"
        assert len(list(folder.glob("*.flac"))) == 3
    finally:
        again.close()


def test_pasted_playlist_link_can_be_followed(window):
    window.search.setText("https://www.youtube.com/watch?v=VXGynIEVjfo&list=PLpasted&index=2")
    window.run_search()
    window.wait(lambda: window.tracks)
    assert window.heading.text() == "List PLpasted (Curator)"
    assert window.current.url == "https://www.youtube.com/playlist?list=PLpasted"
    assert window.missing.text() == "Download missing (3)"
    window.follow_button.click()
    (saved,) = window.followed_playlists()
    assert (saved.title, saved.channel, saved.genre) == ("List PLpasted", "Curator", "")
    window.download_missing()
    window.wait()
    assert len(list(window.music.glob("Followed/List PLpasted/*.flac"))) == 3

    window.search.setText("https://www.youtube.com/playlist?list=PLpasted")
    window.run_search()  # known now: opens under the saved title
    window.wait(lambda: window.tracks)
    assert window.heading.text() == "List PLpasted"
    assert window.follow_button.text() == "✓ Following"


def test_own_playlists_cannot_be_followed(window):
    window.show_tracks(tracks(2))
    assert not window.follow_button.isVisibleTo(window)
    window.follow(yt.Playlist("mine", "https://www.youtube.com/playlist?list=PLmine"))
    assert window.followed_playlists() == []


def test_track_index_and_bpm_key_from_mixxx(window, tmp_path):
    window.open_genre("Afro House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    window.open_genre_playlist(2)
    window.wait(lambda: window.tracks)
    window.activate(0)
    window.wait()
    row = window.index.get("00000000001")
    path = str(window.music / "Followed" / "Mix 2" / "00000000001.flac")
    assert row["path"] == path and row["bpm"] is None
    assert (row["title"], row["playlist"], row["genre"]) == ("Track 1", "Mix 2", "Afro House")
    assert row["source"] == "https://www.youtube.com/playlist?list=PL002"
    assert window.table.item(0, app_module.BPM).text() == ""

    mixxx = tmp_path / "mixxxdb.sqlite"
    make_mixxx(mixxx, [(path, 123.97, "Am"), ("/elsewhere.flac", 90.0, "C")])
    window.reload()
    assert window.table.item(0, app_module.BPM).text() == "124"
    assert window.table.item(0, app_module.KEY).text() == "Am"
    assert window.index.get("00000000001")["key"] == "Am"
    # Mixxx forgot the track: the index still knows
    mixxx.unlink()
    window.reload()
    assert window.table.item(0, app_module.KEY).text() == "Am"


def radio_ids(window):
    return [t.id for t in window.tracks]


def test_similar_tracks_from_a_track(window):
    seed = yt.Track("VXGynIEVjfo", "Love", "Laurent", playlist="p", index=1)
    window.show_tracks([seed])
    window.open_radio(seed)
    assert window.heading.text() == "Similar to: Love …"
    window.wait(lambda: window.tracks)
    ids = radio_ids(window)
    assert len(ids) == 25 and len(set(ids)) == 25 and seed.id not in ids
    assert window.heading.text() == "Similar to: Love (25 tracks)"
    assert not window.radio_processes and window.listing is None
    channels = [t.channel for t in window.tracks]
    assert channels.count("Artist VXGynIEVjfo") <= yt.RADIO_PER_CHANNEL
    # merged from the seed's mix and two more
    assert len({t.title.split()[1] for t in window.tracks}) == 3

    # download and drag as for a search: YouTube/ folder, not in the archive
    window.activate(0)
    window.wait()
    path = window.music / "YouTube" / f"{ids[0]}.flac"
    assert window.table.item(0, 0).text() == "✓ ready"
    assert window.table.mimeData([window.table.item(0, 1)]).urls()[0].toLocalFile() == str(path)
    assert window.library.archived == set()
    assert window.index.get(ids[0])["source"] == yt.radio_url(seed.id)


def test_similar_tracks_from_a_file_in_the_music_folder(window):
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent

    file = window.music / "Mixxx set" / "Love.flac"
    file.parent.mkdir()
    file.write_bytes(flac(["TITLE=Love in the Sky", "purl=https://www.youtube.com/watch?v=VXGynIEVjfo"]))
    window.search.setText(f" {file} ")
    window.run_search()
    assert window.heading.text() == "Similar to: Love in the Sky …"
    window.wait(lambda: window.tracks)
    assert len(window.tracks) == 25 and "VXGynIEVjfo" not in radio_ids(window)

    # dropped from Mixxx or a file manager
    window.show_tracks([])
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(file))])
    drop = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, data,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.dropEvent(drop)
    window.wait(lambda: window.tracks)
    assert len(window.tracks) == 25

    # no YouTube link in it: an ordinary search
    (window.music / "own.flac").write_bytes(flac(["TITLE=own"]))
    assert window.file_seed(str(window.music / "own.flac")) is None
    assert window.file_seed("daft punk") is None


def test_similar_tracks_failure_and_replacement(window):
    window.open_radio(yt.Track("brokenRadio", "Gone"))
    window.wait(lambda: "unviewable" in window.heading.text())
    assert window.tracks == []
    # a new list while the radio is still loading: only the new one fills the table
    window.open_radio(yt.Track("VXGynIEVjfo", "Love"))
    window.show_tracks(tracks(2))
    window._load_tracks("https://www.youtube.com/playlist?list=PLx", "List", None)
    assert not window.radio_processes
    window.wait(lambda: window.tracks)
    assert radio_ids(window) == ["00000000001", "00000000002", "00000000003"]
