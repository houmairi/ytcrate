import os
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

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
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window = app_module.Window(music, settings)
    window.wait = lambda until=None: _wait(qt, window, until)
    yield window
    window.close()
    assert not window.temp.exists()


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
