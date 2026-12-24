import json
import os
import sys
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QEvent, QItemSelectionModel, QPointF, QSettings, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from test_analyse import save, song
from test_index import make_mixxx
from audio import make
from test_library import flac
from ytcrate import app as app_module
from ytcrate import firststart, tracklist, yt

DENIED = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


@pytest.fixture
def window(tmp_path, monkeypatch):
    qt = QApplication.instance() or QApplication([])
    fake = str(Path(__file__).with_name("fake_ytdlp.py"))
    monkeypatch.setattr(yt, "ytdlp_command", lambda: [sys.executable, fake])
    monkeypatch.setattr(app_module, "BULK_PAUSE_MS", 10)
    monkeypatch.setattr(app_module, "RETRY_PAUSE_MS", 10)
    monkeypatch.setenv("FAKE_LOG", str(tmp_path / "calls.jsonl"))
    monkeypatch.setattr(app_module, "data_folder", tmp_path / "data")  # thumbnails go there
    monkeypatch.setattr(app_module, "thumbs_command", lambda folder, urls: [
        sys.executable, str(Path(__file__).with_name("fake_thumbs.py")), str(folder), *urls])
    monkeypatch.setenv("FAKE_THUMB", str(thumb_picture(qt, tmp_path / "thumb.png")))
    music = tmp_path / "music"
    music.mkdir()
    window = make_window(qt, tmp_path)
    yield window
    window.close()
    assert not window.temp.exists()


def thumb_picture(qt, file, size=(160, 90)):
    """A YouTube-like thumbnail: honey in the middle, fog left and right (cropped away)."""
    from PySide6.QtGui import QColor, QImage, QPainter
    image = QImage(*size, QImage.Format.Format_RGB32)
    image.fill(QColor("#a9cdd3"))
    painter = QPainter(image)
    side = min(size)
    painter.fillRect((size[0] - side) // 2, (size[1] - side) // 2, side, side, QColor("#e0a557"))
    painter.end()
    image.save(str(file))
    return file


def make_window(qt, tmp_path):
    """A window on tmp_path/music; settings and the Mixxx database live in tmp_path too."""
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    window = app_module.Window(tmp_path / "music", settings, tmp_path / "mixxxdb.sqlite")
    window.wait = lambda until=None: _wait(qt, window, until)
    window.ask_restart = lambda message: False  # "Later": no dialog in a test
    return window


def _wait(qt, window, until=None):
    end = time.time() + 20
    while window.running or window.queue or (until and not until()):
        assert time.time() < end, "downloads did not finish"
        qt.processEvents()
        time.sleep(0.005)


def audio_files(folder) -> list[Path]:
    from ytcrate.library import is_audio
    return [f for f in Path(folder).iterdir() if is_audio(f) and not f.name.startswith(".")]


def calls(tmp_path) -> list[list[str]]:
    """The arguments of every fake yt-dlp run so far."""
    log = tmp_path / "calls.jsonl"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def own_texts(window):
    """My playlists; without a channel the hint that says so (it has a button to set one)."""
    if window.no_channel.isVisibleTo(window.own_page):
        assert not window.own_list.isVisibleTo(window.own_page) and window.own_list.count() == 0
        return [app_module.NO_CHANNEL]
    return [window.own_list.item(row).text() for row in range(window.own_list.count())]


def heading(window):
    """The title block: its name, then its line."""
    return f"{window.title.name_text()} | {window.title.line.text()}"


def tracks(n, playlist="p"):
    return [yt.Track(f"{i:011d}", f"Track {i}", playlist=playlist, index=i) for i in range(1, n + 1)]


def test_download_missing_and_drag(window):
    window.show_tracks([*tracks(8), yt.Track("a" * 11, "[Private video]", playlist="p", index=9)])
    assert window.missing.text() == "Download missing (8)"
    window.download_missing()
    window.download_missing()  # a second click must not queue anything twice
    assert len(window.queue) + len(window.running) == 8
    window.wait()
    assert len(list(window.music.glob("p/*.m4a"))) == 8
    assert window.table.item(0, app_module.STATUS).text() == "Ready"
    assert window.table.item(8, app_module.STATUS).text() == "Unavailable"
    assert not window.missing.isEnabled()
    items = [window.table.item(row, 1) for row in (0, 8)]
    urls = window.table.mimeData(items).urls()
    assert [Path(u.toLocalFile()) for u in urls] == [window.music / "p" / "00000000001.m4a"]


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
    assert window.table.item(0, app_module.STATUS).text() == "Retry"


def test_other_errors_are_shown_and_can_be_retried_by_hand(window):
    window.show_tracks(tracks(1))
    (window.music / "errors.txt").write_text("ERROR: Video unavailable")
    window.activate(0)
    window.wait()
    assert window.table.item(0, app_module.STATUS).text() == "Retry"
    assert window.table.item(0, app_module.STATUS).toolTip() == "Video unavailable"
    window.activate(0)
    window.wait()
    assert window.table.item(0, app_module.STATUS).text() == "Ready"


def test_search_tracks_have_no_bulk_button_and_stay_out_of_the_archive(window):
    window.show_tracks(tracks(2, playlist=None))
    assert not window.missing.isEnabled()
    window.activate(0)
    window.wait()
    assert window.library.archived == set()


def test_missing_yt_dlp_is_reported(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp_command", lambda: ["/nonexistent/yt-dlp"])
    window.show_tracks(tracks(1))
    window.activate(0)
    window.wait()
    assert window.table.item(0, app_module.STATUS).text() == "Retry"


def test_genre_playlists_download_to_followed_without_archive(window):
    window.extra_field.setText(" 2026 ")
    window.open_genre("Deep House")
    assert heading(window) == "Deep House 2026 | Looking for playlists …"
    assert window.place == "genres" and window.title.colour == "honey"
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert window.stack.currentWidget() is window.genre_page
    assert heading(window) == "Deep House 2026 | 25 playlists from other channels"
    assert window.results.count() == 25 and window.results.item(0).text() == "Mix 0"
    assert [window.results.line(row) for row in (0, 24)] == ["Curator, 5 tracks", "Curator, ? tracks"]

    window.open_genre_playlist(0)
    assert heading(window) == "Mix 0 | Loading …"
    window.wait(lambda: window.tracks)
    assert window.stack.currentWidget() is window.table and window.back.isVisibleTo(window)
    assert heading(window).startswith("Mix 0 | 3 tracks") and heading(window).endswith(", from Curator")
    assert window.missing.text() == "Download missing (3)" and window.missing.isVisibleTo(window)
    window.download_missing()
    window.wait()
    assert len(list(window.music.glob("Followed/Mix 0/*.m4a"))) == 3
    assert window.library.archived == set()
    assert window.table.item(0, app_module.STATUS).text() == "Ready"

    window.back.click()  # "← Playlists"
    assert window.stack.currentWidget() is window.genre_page and not window.back.isVisibleTo(window)
    assert window.results.count() == 25 and window.place == "genres"
    assert not window.missing.isVisibleTo(window)


def test_new_genre_replaces_the_running_one(window):
    window.open_genre("Techno")
    window.open_genre("House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert heading(window) == "House | 25 playlists from other channels"
    window.open_genre("   ")  # empty custom genre: nothing happens
    assert heading(window) == "House | 25 playlists from other channels"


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
    window.show_tab("followed")
    assert heading(window) == "Followed | 2 playlists from other channels"
    window.close()
    qt = QApplication.instance()
    again = make_window(qt, tmp_path)
    try:
        saved = again.followed_playlists()
        assert [(p.title, p.channel, p.genre, p.followed) for p in saved] == [
            ("Mix 1", "Curator", "Deep House", True), ("Mix 0", "Curator", "Deep House", True)]
        assert again.place == "followed" and again.stack.currentWidget() is again.followed_page  # kept
        again.open_followed(again.followed.item(1))
        again.wait(lambda: again.tracks)
        assert heading(again).startswith("Mix 0 | 3 tracks") and again.back.isVisibleTo(again)
        assert again.follow_button.text() == "✓ Following"
        assert again.table.item(1, app_module.STATUS).text() == "Ready"
        # 1: the fake writes no link, the app did after the download
        assert again.missing.text() == "Download missing (1)"
        again.download_missing()
        again.wait()
        assert len(audio_files(folder)) == 3  # an old FLAC next to new M4As
        assert again.library.archived == set()

        again.follow_button.click()  # unfollow
        assert again.followed.count() == 1 and again.follow_button.text() == "Follow"
        assert len(audio_files(folder)) == 3  # an old FLAC next to new M4As
    finally:
        again.close()


def test_pasted_playlist_link_can_be_followed(window):
    window.search.setText("https://www.youtube.com/watch?v=VXGynIEVjfo&list=PLpasted&index=2")
    window.run_search()
    window.wait(lambda: window.tracks)
    assert heading(window).startswith("List PLpasted | 3 tracks") and heading(window).endswith(", from Curator")
    assert window.place is None and not window.back.isVisibleTo(window)
    assert window.current.url == "https://www.youtube.com/playlist?list=PLpasted"
    assert window.missing.text() == "Download missing (3)"
    window.follow_button.click()
    (saved,) = window.followed_playlists()
    assert (saved.title, saved.channel, saved.genre) == ("List PLpasted", "Curator", "")
    window.download_missing()
    window.wait()
    assert len(list(window.music.glob("Followed/List PLpasted/*.m4a"))) == 3

    window.search.setText("https://www.youtube.com/playlist?list=PLpasted")
    window.run_search()  # known now: opens under the saved title
    window.wait(lambda: window.tracks)
    assert heading(window).startswith("List PLpasted | 3 tracks")
    assert window.follow_button.text() == "✓ Following"


def test_own_playlists_cannot_be_followed(window):
    window.show_tracks(tracks(2))
    assert not window.follow_button.isVisibleTo(window)
    window.follow(yt.Playlist("mine", "https://www.youtube.com/playlist?list=PLmine"))
    assert window.followed_playlists() == []


def test_fresh_start_asks_no_channel_until_one_is_set(window, tmp_path):
    assert not window.channel_asked() and window.channel == ""
    assert window.playlists_process is None
    assert own_texts(window) == [app_module.NO_CHANNEL]
    assert not any("/playlists" in " ".join(args) or "@" in " ".join(args) for args in calls(tmp_path))
    window.show_tab("playlists")
    assert heading(window) == "My playlists | No YouTube channel set"
    asked = []
    window.ask_channel = lambda first=False: asked.append(first)
    window.set_channel_button.click()  # My playlists says there is none, its button asks for it
    assert asked == [False] and window.current is None
    del window.ask_channel

    assert not window.set_channel("not a channel at all")
    assert not window.channel_asked()
    assert window.set_channel("https://www.youtube.com/@Someone/videos")
    assert window.channel == "https://www.youtube.com/@Someone/playlists"
    window.wait(lambda: window.playlists_process is None)
    assert own_texts(window) == ["@Someone 1", "@Someone 2"]
    assert heading(window) == "My playlists | 2 playlists on @Someone"
    assert ["--", "https://www.youtube.com/@Someone/playlists"] in [args[-2:] for args in calls(tmp_path)]

    window.set_channel("@Other")  # changing it reloads My playlists
    window.wait(lambda: window.playlists_process is None)
    assert own_texts(window) == ["@Other 1", "@Other 2"]

    window.set_channel("")  # none again: no more requests
    before = len(calls(tmp_path))
    window.reload()
    assert own_texts(window) == [app_module.NO_CHANNEL]
    assert len(calls(tmp_path)) == before
    assert window.channel_asked()


def test_channel_is_kept_across_restarts(window, tmp_path):
    window.set_channel("@Someone")
    window.close()
    again = make_window(QApplication.instance(), tmp_path)
    try:
        assert again.channel_asked() and again.channel == "https://www.youtube.com/@Someone/playlists"
        again.wait(lambda: again.playlists_process is None)
        assert own_texts(again) == ["@Someone 1", "@Someone 2"]
    finally:
        again.close()


def channel_cases(form, saved):
    """The channel part, in the dialog or on the first start screen: checked, then saved."""
    form.field.setText("typo with spaces")
    form.save()
    assert saved == [] and form.error.isVisibleTo(form)
    form.field.setText("youtube.com/@Mine")
    form.save()
    assert saved[-1] == "https://www.youtube.com/@Mine/playlists" and not form.error.isVisibleTo(form)


@pytest.mark.parametrize("on", ["dialog", "screen"])
def test_channel_dialog(window, monkeypatch, on):
    if on == "dialog":
        def exec_(dialog):
            assert dialog.field.text() == ""
            saved = []
            dialog.form.saved.connect(saved.append)
            channel_cases(dialog.form, saved)
            return dialog.result()

        monkeypatch.setattr(app_module.ChannelDialog, "exec", exec_)
        window.ask_channel()
        dialog = app_module.ChannelDialog(window, window.channel)
        assert dialog.field.text() == "@Mine"  # Options: the one set, changed or emptied there
        assert not dialog.form.skip_button.isVisibleTo(dialog)
    else:
        monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: yt.Ytdlp("/usr/bin/yt-dlp", "2026.12.08"))
        window.first_start()
        page = window.first_page
        assert window.first_start_shown() and not page.start.isVisibleTo(page)
        saved = []
        page.channel_saved.connect(saved.append)
        channel_cases(page.channel, saved)
        assert page.start.isVisibleTo(page)
    assert window.channel == "https://www.youtube.com/@Mine/playlists"


def test_first_start_skip_and_start(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: None)
    window.first_start()
    page = window.first_page
    assert window.centralWidget() is window.first_box
    assert not any(s.isEnabled() for s in window.shortcuts)  # Ctrl+1 … wait for Start
    assert page.channel.skip_button.isVisibleTo(page) and not page.start.isVisibleTo(page)
    page.channel.skip_button.click()
    assert window.channel_asked() and window.channel == ""
    assert page.start.isVisibleTo(page) and page.channel.note.text() == firststart.NO_CHANNEL_SAVED
    page.start.click()  # yt-dlp can wait
    assert not window.first_start_shown() and all(s.isEnabled() for s in window.shortcuts)
    assert window.statusBar().currentMessage() == app_module.NO_YTDLP


def test_cookie_browser_goes_to_every_yt_dlp_run(window, tmp_path):
    assert window.cookie_browser == ""
    browsers = {a.data(): a for a in window.cookie_actions.actions()}
    assert list(browsers) == ["", *yt.COOKIE_BROWSERS] and browsers[""].isChecked()
    assert "Windows" in browsers["chrome"].toolTip()
    browsers["chrome"].trigger()
    assert window.cookie_browser == "chrome" and browsers["chrome"].isChecked()
    assert not browsers[""].isChecked()

    window.set_channel("@Someone")  # lists
    window.wait(lambda: window.playlists_process is None)
    window.download(tracks(1))  # downloads
    window.wait()
    window.open_genre("House")  # genre search and its track counts
    window.wait(lambda: window.genre_process is None and not window.count_processes)
    window.open_radio(yt.Track("VXGynIEVjfo", "Love", "Laurent"))  # track radio
    window.wait(lambda: window.listing is None and not window.radio_processes)
    runs = calls(tmp_path)
    assert len(runs) >= 5
    assert all(args[args.index("--cookies-from-browser") + 1] == "chrome" for args in runs)
    assert QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat).value("cookie_browser") == "chrome"


def test_old_firefox_cookie_switch_carries_over(tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("cookies", True)
    settings.sync()
    (tmp_path / "music").mkdir()
    window = make_window(QApplication.instance() or QApplication([]), tmp_path)
    try:
        assert window.cookie_browser == "firefox"
        assert [a.data() for a in window.cookie_actions.actions() if a.isChecked()] == ["firefox"]
    finally:
        window.close()


def test_track_index_and_bpm_key_from_mixxx(window, tmp_path):
    window.open_genre("Afro House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    window.open_genre_playlist(2)
    window.wait(lambda: window.tracks)
    window.activate(0)
    window.wait()
    row = window.index.get("00000000001")
    path = str(window.music / "Followed" / "Mix 2" / "00000000001.m4a")
    assert row["path"] == path and row["bpm"] is None
    assert (row["title"], row["playlist"], row["genre"]) == ("Track 1", "Mix 2", "Afro House")
    assert row["source"] == "https://www.youtube.com/playlist?list=PL002"
    assert window.table.item(0, app_module.BPM).text() == "…"  # every download is analysed
    window.wait(lambda: not window.to_analyse)
    assert window.table.item(0, app_module.BPM).text() == ""  # 0.2 s: no tempo

    mixxx = tmp_path / "mixxxdb.sqlite"
    make_mixxx(mixxx, [(path, 123.97, "Am"), ("/elsewhere.flac", 90.0, "C")])
    window.reload()
    assert window.table.item(0, app_module.BPM).text() == "124"
    assert window.table.item(0, app_module.KEY).text() == "8A" and window.table.item(0, app_module.KEY).toolTip() == "Am"
    assert window.index.get("00000000001")["key"] == "Am"
    # Mixxx forgot the track: the index still knows
    mixxx.unlink()
    window.reload()
    assert window.table.item(0, app_module.KEY).text() == "8A" and window.table.item(0, app_module.KEY).toolTip() == "Am"


def test_find_bpm_and_key_before_download(window, tmp_path, monkeypatch):
    audio = save(tmp_path / "audio.wav", song(124, [57, 60, 64, 69], seconds=20))
    monkeypatch.setenv("FAKE_AUDIO", str(audio))
    errors = Path(f"{audio}.errors")
    errors.write_text("\n".join([DENIED] * 2))  # tried again
    rows = tracks(3)
    rows[2].duration = 3 * 60 * 60  # a DJ set
    window.show_tracks(rows)
    entries = [a.text() for a in window.track_menu([0, 1, 2]).actions()]
    assert "Find BPM and key of 2 tracks" in entries
    window.analyse(rows)
    window.analyse(rows)  # a second click queues nothing twice
    assert len(window.to_analyse) == 2
    assert window.table.item(1, app_module.BPM).text() == "…"
    window.wait(lambda: not window.to_analyse)
    assert [window.table.item(r, app_module.BPM).text() for r in range(3)] == ["124", "124", ""]
    assert window.table.item(0, app_module.KEY).text() == "8A" and window.table.item(0, app_module.KEY).toolTip() == "Am"
    assert not window.library.files and not list(window.music.rglob("*.wav"))  # nothing is kept
    assert not any("BPM" in a.text() for a in window.track_menu([0, 1, 2]).actions())

    # downloaded and analysed by Mixxx: its values win
    window.download(rows[:1])
    window.wait()
    assert window.table.item(0, app_module.BPM).text() == "124"
    make_mixxx(tmp_path / "mixxxdb.sqlite", [(window.library.path(rows[0].id), 125.0, "C")])
    window.reload()
    assert window.table.item(0, app_module.BPM).text() == "125"


def test_bpm_and_key_not_found(window, tmp_path, monkeypatch):
    audio = tmp_path / "audio.wav"
    monkeypatch.setenv("FAKE_AUDIO", str(audio))
    Path(f"{audio}.errors").write_text("ERROR: [youtube] 1: Video unavailable")
    window.show_tracks(tracks(1))
    window.analyse(window.tracks)
    window.wait(lambda: not window.to_analyse)
    assert "Video unavailable" in window.statusBar().currentMessage()
    assert window.table.item(0, app_module.BPM).text() == "Find"  # can be tried again
    assert window.without_bpm(window.tracks)  # can be tried again


def radio_ids(window):
    return [t.id for t in window.tracks]


def test_similar_tracks_from_a_track(window):
    seed = yt.Track("VXGynIEVjfo", "Love", "Laurent", playlist="p", index=1)
    window.show_tracks([seed])
    window.open_radio(seed)
    assert heading(window) == "Similar to Love | Loading …"
    assert window.place is None and window.title.colour == "cream"
    assert not any(button.isChecked() for button in window.tab_buttons.values())
    window.wait(lambda: window.tracks)
    ids = radio_ids(window)
    assert len(ids) == 25 and len(set(ids)) == 25 and seed.id not in ids
    assert heading(window).startswith("Similar to Love | 25 tracks")
    assert not window.radio_processes and window.listing is None
    channels = [t.channel for t in window.tracks]
    assert channels.count("Artist VXGynIEVjfo") <= yt.RADIO_PER_CHANNEL
    # merged from the seed's mix and two more
    assert len({t.title.split()[1] for t in window.tracks}) == 3

    # download and drag as for a search: YouTube/ folder, not in the archive
    window.activate(0)
    window.wait()
    path = window.music / "YouTube" / f"{ids[0]}.m4a"
    assert window.table.item(0, app_module.STATUS).text() == "Ready"
    assert Path(window.table.mimeData([window.table.item(0, 1)]).urls()[0].toLocalFile()) == path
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
    assert heading(window) == "Similar to Love in the Sky | Loading …"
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
    window.wait(lambda: "unviewable" in window.table.note.label.text())
    assert window.tracks == [] and heading(window) == "Similar to Gone | Could not load the tracks"
    assert window.table.note.error and window.table.note.again.isVisibleTo(window.table.note)
    window.table.note.again.click()  # Try again: the same radio once more
    assert heading(window) == "Similar to Gone | Loading …" and not window.table.note.error
    window.wait(lambda: window.table.note.error)
    # a new list while the radio is still loading: only the new one fills the table
    window.open_radio(yt.Track("VXGynIEVjfo", "Love"))
    window.show_tracks(tracks(2))
    window._load_tracks("https://www.youtube.com/playlist?list=PLx", "List", None)
    assert not window.radio_processes
    window.wait(lambda: window.tracks)
    assert radio_ids(window) == ["00000000001", "00000000002", "00000000003"]


def shelf_point(window, row):
    """The middle of the sleeve in shelf row; None: beside the sleeves, right of "New crate"."""
    from PySide6.QtCore import QPointF
    shelf = window.shelf
    if row is None:
        last = shelf.visualItemRect(shelf.item(shelf.count() - 1))
        assert last.right() + 20 < shelf.viewport().width()  # room beside them
        return QPointF(shelf.viewport().width() - 5, last.center().y())
    return QPointF(shelf.visualItemRect(shelf.item(row)).center())


def drop_on_crates(qt, window, row, rows):
    """Drag table rows onto the crate in shelf row (None: beside the crates, for a new one)."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QDragMoveEvent, QDropEvent

    data = window.table.mimeData([window.table.item(r, 1) for r in rows])
    point = shelf_point(window, row)
    move = QDragMoveEvent(point.toPoint(), Qt.DropAction.CopyAction, data,
                          Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.shelf.dragMoveEvent(move)
    assert move.isAccepted()
    marked = window.shelf.count() - 1 if row is None else row  # beside: "New crate" is marked
    assert window.shelf.drop_row == marked
    drop = QDropEvent(point, Qt.DropAction.CopyAction, data,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.shelf.dropEvent(drop)
    assert drop.isAccepted() and window.shelf.drop_row == -1
    for _ in range(5):
        qt.processEvents()


def shelf_names(window):
    return [window.shelf.item(row).text() for row in range(window.shelf.count())]


def crate_titles(window):
    return [t.title for t in window.tracks]


def test_crate_from_three_sources_survives_restart_and_downloads(window, tmp_path):
    qt = QApplication.instance()
    window.resize(1000, 650)
    own = "https://www.youtube.com/playlist?list=PLown"
    window._load_tracks(own, "Own", yt.Playlist("Own", own))
    window.wait(lambda: window.tracks)
    window.activate(0)
    window.wait()
    friday = window.new_crate("Friday: late", tracks=window.tracks[:2])
    assert friday.name == "Friday： late" and shelf_names(window) == [friday.name, "New crate"]
    assert window.stack.currentWidget() is window.table and window.crate is None  # stays

    window.search.setText("deep house")
    window.run_search()
    window.wait(lambda: window.tracks)
    drop_on_crates(qt, window, 0, [3, 1])
    assert len(friday.tracks) == 4

    seed = yt.Track("VXGynIEVjfo", "Love", "Laurent")
    window.open_radio(seed)
    window.wait(lambda: window.tracks)
    window.add_to_crate(friday.name, window.tracks[:2])
    window.add_to_crate(friday.name, window.tracks[:1])  # once only
    assert len(friday.tracks) == 6
    radio = window.tracks[:2]

    # dropped below the crates: a new one, its name asked for
    window.show_tracks(tracks(2))
    window._ask_name = lambda *_: "Spare"
    drop_on_crates(qt, window, None, [0])
    assert sorted(window.crates) == ["Friday： late", "Spare"]

    window.open_crate(friday.name)
    assert heading(window).startswith("Friday： late | 6 tracks")
    assert window.place == "crates" and window.shelf.open_name == friday.name
    assert window.shelf.currentItem().text() == friday.name
    assert crate_titles(window) == ["Track 1", "Track 2", "Found 1", "Found 3", radio[0].title, radio[1].title]
    assert window.table.item(0, app_module.STATUS).text() == "Ready"
    assert window.missing.text() == "Download missing (5)"
    window.table.selectRow(4)
    window.move_selected(-1)
    window.move_selected(-1)
    assert crate_titles(window)[2] == radio[0].title and window.table.rows() == [2]
    window.move_in_crate([0], 6)  # dragged to the end
    window.table.selectRow(0)
    window.remove_from_crate()
    assert crate_titles(window) == [radio[0].title, "Found 1", "Found 3", radio[1].title, "Track 1"]

    lines = (tmp_path / "music" / "Playlists" / "Friday： late.m3u").read_text().splitlines()
    assert lines[0] == "#EXTM3U" and "../Own/00000000001.m4a" == lines[-1]
    assert [line for line in lines if not line.startswith("#")] == ["../Own/00000000001.m4a"]

    window.close()
    again = make_window(qt, tmp_path)
    try:
        assert shelf_names(again) == ["Friday： late", "Spare", "New crate"]
        assert again.place == "crates" and again.crate is again.crates["Friday： late"]  # kept open
        again.show_tab("genres")
        again.shelf.itemClicked.emit(again.shelf.item(0))  # a click on its sleeve
        assert [t.title for t in again.tracks] == [radio[0].title, "Found 1", "Found 3", radio[1].title, "Track 1"]
        assert again.table.item(4, app_module.STATUS).text() == "Ready"  # the file the M3U names
        assert again.missing.text() == "Download missing (4)"
        again.download_missing()
        again.wait()
        assert [again.table.item(r, app_module.STATUS).text() for r in range(5)] == ["Ready"] * 5
        assert not again.missing.isEnabled()
        # each into the folder of its source: the own track keeps its playlist (and archive)
        assert yt.uses_archive(again.tracks[4]) and not yt.uses_archive(again.tracks[1])
        paths = [l for l in again.crates["Friday： late"].file.read_text().splitlines() if not l.startswith("#")]
        assert paths == [f"../YouTube/{radio[0].id}.m4a", "../YouTube/search00001.m4a",
                         "../YouTube/search00003.m4a", f"../YouTube/{radio[1].id}.m4a",
                         "../Own/00000000001.m4a"]

        again.rename_crate("Friday： late", "Saturday")
        assert heading(again).startswith("Saturday | 5 tracks") and again.settings.value("crate") == "Saturday"
        assert not (again.music / "Playlists" / "Friday： late.m3u").exists()
        again.rename_crate("Saturday", "Spare")  # taken
        assert "Saturday" in again.crates
        again.delete_crate("Saturday", ask=False)
        assert sorted(again.crates) == ["Spare"] and again.crate is None and again.tracks == []
        assert heading(again) == "Crates | Pick a crate on the shelf" and not again.settings.value("crate")
        assert not (again.music / "Playlists" / "Saturday.m3u").exists()
        assert len(list(again.music.glob("YouTube/*.m4a"))) == 4  # files stay
    finally:
        again.close()


def test_crate_rows_dragged_within_the_table_reorder(window):
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QDropEvent

    crate = window.new_crate("Set", tracks=tracks(3), open_it=True)
    assert window.table.reorder is not None
    window.table.selectRow(0)
    window.table._own_drag = lambda event: True  # a synthetic event has no drag source
    bottom = window.table.visualRect(window.table.model().index(2, 0)).bottom() - 1
    drop = QDropEvent(QPointF(5, bottom), Qt.DropAction.CopyAction, window.table.mimeData([]),
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    window.table.dropEvent(drop)
    assert [t.title for t in crate.tracks] == ["Track 2", "Track 3", "Track 1"]
    window._load_tracks("https://www.youtube.com/playlist?list=PLx", "List", None)
    assert window.table.reorder is None and window.crate is None


def test_crates_go_into_mixxx_once_it_is_closed(window, tmp_path):
    import sqlite3

    from test_mixxx_sync import SCHEMA, crate, playlist

    db = tmp_path / "mixxxdb.sqlite"
    connection = sqlite3.connect(db)
    connection.executescript(SCHEMA)
    connection.close()
    window.mixxx_timer.setInterval(10)
    window.mixxx_running = lambda: True
    window.show_tracks(tracks(3))
    window.download_missing()
    window.wait()
    window.new_crate("Set: one", tracks=[*window.tracks[::-1], yt.Track("b" * 11, "Not downloaded")])
    assert window.mixxx_pending and window.mixxx_timer.isActive()
    assert not window.sync_mixxx() and window.mixxx_timer.isActive()  # keeps trying
    assert "once it is closed" in window.mixxx_label.text()
    assert crate(db, "ytcrate: Set： one") == []  # Mixxx runs: not a byte written

    window.mixxx_running = lambda: False  # Mixxx closed: the timer writes them in
    window.wait(lambda: not window.mixxx_pending)
    assert playlist(db, "ytcrate: Set： one") == ["Track 3", "Track 2", "Track 1"]
    assert crate(db, "ytcrate: Set： one") == ["Track 1", "Track 2", "Track 3"]
    assert window.mixxx_label.text() == "Mixxx: 1 crates" and not window.mixxx_timer.isActive()

    window.rename_crate("Set： one", "Two")
    window.wait(lambda: not window.mixxx_pending)
    assert sqlite3.connect(db).execute("SELECT name FROM crates").fetchall() == [("ytcrate: Two",)]
    window.mixxx_running = lambda: True
    window.delete_crate("Two", ask=False)
    window.mixxx_running = lambda: False
    window.close()  # the last change goes in on close
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM crates").fetchall() == [(0,)]


def rekordbox_lists(file) -> dict[str, list[str]]:
    from test_rekordbox import parse
    return parse(Path(file).read_bytes())[2]


def test_crates_go_into_the_rekordbox_xml_once_turned_on(window, tmp_path):
    xml = window.music / "ytcrate-rekordbox.xml"
    window.mixxx_timer.setInterval(10)
    window.show_tracks(tracks(3))
    window.download_missing()
    window.wait(lambda: not window.to_analyse)
    window.new_crate("Set: one", tracks=[*window.tracks[::-1], yt.Track("b" * 11, "Not downloaded")])
    window.wait(lambda: not window.mixxx_pending and not window.rekordbox_pending)
    assert not window.dj_actions["rekordbox"].isChecked() and not xml.exists()  # off by default
    assert window.rekordbox_label.text() == ""

    window.dj_actions["rekordbox"].trigger()  # Options → DJ software → Rekordbox
    assert window.settings.value("dj_rekordbox", type=bool) and window.rekordbox_pending
    window.wait(lambda: not window.rekordbox_pending)
    assert rekordbox_lists(xml) == {"Set： one": ["Track 3", "Track 2", "Track 1"]}
    assert window.rekordbox_label.text() == "Rekordbox: 1 crates" and not window.mixxx_timer.isActive()

    window.crate = window.crates["Set： one"]
    window.move_in_crate([0], 3)  # Track 3 after Track 1
    window.new_crate("Another", tracks=tracks(3)[2:])
    window.wait(lambda: not window.rekordbox_pending)
    assert rekordbox_lists(xml) == {"Another": ["Track 3"], "Set： one": ["Track 2", "Track 1", "Track 3"]}

    window.dj_actions["rekordbox"].trigger()  # off again: the file is no longer written
    window.delete_crate("Another", ask=False)
    window.wait(lambda: not window.rekordbox_pending)
    assert "Another" in rekordbox_lists(xml) and window.rekordbox_label.text() == ""


def test_mixxx_turned_off_leaves_its_database_alone(window, tmp_path):
    import sqlite3

    from test_mixxx_sync import SCHEMA

    db = tmp_path / "mixxxdb.sqlite"
    sqlite3.connect(db).executescript(SCHEMA)
    window.mixxx_running = lambda: False
    window.dj_actions["mixxx"].trigger()
    assert window.settings.value("dj_mixxx", type=bool) is False
    window.show_tracks(tracks(1))
    window.download_missing()
    window.wait(lambda: not window.to_analyse)
    before = db.read_bytes()
    window.new_crate("Off", tracks=window.tracks)
    assert window.sync_dj() and not window.mixxx_pending and window.mixxx_label.text() == ""
    assert db.read_bytes() == before
    assert not (window.music / "ytcrate-rekordbox.xml").exists()

    window.dj_actions["mixxx"].trigger()  # on again: the crates go in
    assert window.sync_dj() and window.mixxx_label.text() == "Mixxx: 1 crates"
    assert sqlite3.connect(db).execute("SELECT name FROM crates").fetchall() == [("ytcrate: Off",)]


def test_dj_software_menu_and_rekordbox_howto(window, monkeypatch):
    shown = []
    monkeypatch.setattr(app_module.QMessageBox, "information", lambda parent, title, text: shown.append(text))
    texts = [a.text() for a in window.dj_menu.actions() if a.text()]
    assert texts == ["Mixxx", "Rekordbox (XML file)", "How to see the crates in Rekordbox…"]
    assert window.dj_actions["mixxx"].isChecked()
    window.dj_menu.actions()[-1].trigger()
    assert "ytcrate-rekordbox.xml" in shown[0] and "Imported Library" in shown[0]


def test_sync_mixxx_command(tmp_path, capsys):
    import sqlite3

    from test_mixxx_sync import SCHEMA, flac_file, playlist
    from ytcrate import crates

    music = tmp_path / "music"
    file = flac_file(music / "YouTube" / "a.flac", "A")
    box = crates.Crate(crates.file_for(music, "Set"), tracks=[yt.Track("a" * 11, "A")])
    box.save({"a" * 11: file}.get)
    db = tmp_path / "mixxxdb.sqlite"
    assert app_module.sync_mixxx(music, db) == 1  # no Mixxx library yet
    sqlite3.connect(db).executescript(SCHEMA)
    app_module.mixxx_sync.running, running = (lambda: False), app_module.mixxx_sync.running
    try:
        assert app_module.sync_mixxx(music, db) == 0
    finally:
        app_module.mixxx_sync.running = running
    assert playlist(db, "ytcrate: Set") == ["A"]
    assert "1 crates in Mixxx, 1 new tracks" in capsys.readouterr().out


def test_genre_playlist_downloads_get_the_genre_tag(window):
    from ytcrate.library import read_tags, video_id

    window.open_genre("Afro House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    window.open_genre_playlist(0)
    window.wait(lambda: window.tracks)
    window.activate(0)
    window.wait()
    path = window.music / "Followed" / "Mix 0" / "00000000001.m4a"
    assert read_tags(path)["genre"] == "Afro House"  # over yt-dlp's "Music"
    assert video_id(path) == "00000000001"  # the fake wrote no link: the app did
    assert window.table.item(0, app_module.GENRE).text() == "Afro House"
    assert window.table.item(1, app_module.GENRE).text() == "Afro House"  # what it will get
    assert window.statusBar().currentMessage() == "Ready: 00000000001.m4a"
    # a search result has no genre: YouTube's category stays in the file, shown as none
    window.show_tracks([yt.Track("search00001", "Found 1")])
    window.activate(0)
    window.wait()
    assert read_tags(window.music / "YouTube" / "search00001.m4a")["genre"] == "Music"
    assert window.table.item(0, app_module.GENRE).text() == ""


def saved_replaced(tmp_path):
    """What the next run would know about genres "Set genre…" replaced (make_window's settings)."""
    import json

    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    return json.loads(settings.value("replaced_genres", "{}", type=str))


def test_set_genre_of_several_files_asks_before_overwriting(window, tmp_path):
    import sqlite3

    from test_mixxx_sync import SCHEMA
    from ytcrate.library import read_tags, set_genre

    window.show_tracks(tracks(4))
    window.download(window.tracks[:3])
    window.wait()
    paths = [window.library.path(t.id) for t in window.tracks]
    set_genre(paths[0], "Soul")  # a genre of its own, from elsewhere
    window.library.genres.pop(paths[0])
    asked = []
    window.ask_overwrite = lambda clash, genre, total: asked.append((clash, genre, total))  # None: cancel
    assert window.set_genre(window.tracks, "Techno") == 0
    assert asked == [(["Soul"], "Techno", 3)] and read_tags(paths[1])["genre"] == "Music"

    window.ask_overwrite = lambda *_: False  # keep theirs
    assert window.set_genre(window.tracks, "  Techno ") == 2  # the 4th has no file
    assert [read_tags(p)["genre"] for p in paths[:3]] == ["Soul", "Techno", "Techno"]
    assert [window.table.item(r, app_module.GENRE).text() for r in range(3)] == ["Soul", "Techno", "Techno"]
    assert window.index.get(window.tracks[1].id) is not None and window.index.get(window.tracks[1].id)["genre"] == "Techno"

    # Mixxx knows the files with YouTube's category and the old genre: they follow once it is closed
    db = tmp_path / "mixxxdb.sqlite"
    connection = sqlite3.connect(db)
    connection.executescript(SCHEMA)
    for number, (path, genre) in enumerate(zip(paths[:3], ["Soul", "Music", "Music"]), 1):
        connection.execute("INSERT INTO track_locations (id, location) VALUES (?, ?)", (number, path))
        connection.execute("INSERT INTO library (id, location, genre) VALUES (?, ?, ?)", (number, number, genre))
    connection.commit()
    connection.close()
    window.mixxx_running = lambda: True
    window.ask_overwrite = lambda *_: True
    assert window.set_genre(window.tracks[:1], "Deep House") == 1
    assert not window.sync_mixxx()
    assert saved_replaced(tmp_path) == {paths[0]: "Soul"}  # ytcrate may quit before Mixxx
    window.mixxx_running = lambda: False
    assert window.mixxx_pending and window.sync_mixxx()
    assert window.replaced_genres == {} and saved_replaced(tmp_path) == {}
    assert sqlite3.connect(db).execute("SELECT genre FROM library ORDER BY id").fetchall() == [
        ("Deep House",), ("Techno",), ("Techno",)]
    assert window.set_genre(window.tracks[:1], "Deep House") == 0  # already: nothing asked or written


def test_set_genre_dialog(window, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    window.show_tracks(tracks(2))
    window.download(window.tracks)
    window.wait()
    window.tracks[0].genre = "Amapiano"
    seen = {}

    def get_item(parent, title, label, items, current, editable):
        seen.update(label=label, preset=items[current], editable=editable)
        return "Lo-Fi", True

    monkeypatch.setattr(QInputDialog, "getItem", get_item)
    window.ask_genre(window.tracks)
    assert seen == {"label": "Genre for 2 files:", "preset": "Amapiano", "editable": True}
    assert [window.table.item(r, app_module.GENRE).text() for r in range(2)] == ["Lo-Fi", "Lo-Fi"]


def test_set_genre_in_the_context_menu_only_for_files(window):
    window.show_tracks(tracks(3))
    window.download(window.tracks[:2])
    window.wait()
    texts = [[a.text() for a in window.track_menu(rows).actions()] for rows in ([0, 1, 2], [0], [2])]
    assert "Set genre of 2 files…" in texts[0] and "Set genre…" in texts[1]
    assert not any("genre" in a for a in texts[2])


def press(window, row, column, move=0, double=False) -> int:
    """A left click on a cell's button (Download, Retry, Find), or its middle; the mouse moves
    `move` px down while held. How many drags it started."""
    table = window.table
    index = table.model().index(row, column)
    rect = table.delegate.button_rect(table.visualRect(index), index) or table.visualRect(index)
    point = QPointF(rect.center())
    drags = []
    table.startDrag = lambda actions: drags.append(actions)
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    viewport = table.viewport()

    def send(kind, at, button, buttons):
        event = QMouseEvent(kind, at, viewport.mapToGlobal(at), button, buttons, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(viewport, event)

    send(QEvent.Type.MouseButtonPress, point, left, left)
    for step in range(1, move + 1, 5):
        send(QEvent.Type.MouseMove, point + QPointF(0, step), none, left)
    end = point + QPointF(0, move)
    send(QEvent.Type.MouseButtonRelease, end, left, none)
    if double:
        send(QEvent.Type.MouseButtonDblClick, end, left, left)
        send(QEvent.Type.MouseButtonRelease, end, left, none)
    del table.startDrag
    return len(drags)


def test_status_words_and_signs_tell_every_state_apart(window):
    rows = [*tracks(6), yt.Track("a" * 11, "[Private video]", playlist="p", index=7)]
    window.state.update({
        rows[1].id: ("62 %", ""), rows[2].id: ("waiting", ""), rows[3].id: ("failed", "Video unavailable"),
        rows[4].id: ("converting", ""), rows[5].id: ("retry 2", "YouTube refused the download (403)"),
    })
    window.show_tracks(rows)
    table = window.table
    headers = [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]
    assert headers == ["", "Title", "Channel", "Length", "BPM", "Key", "Genre", "Status", ""]
    assert [c for c in range(table.columnCount()) if table.isColumnHidden(c)] == [tracklist.ADD]  # a search's
    assert table.rowHeight(0) == 37 and not table.alternatingRowColors()
    status = [window.table.item(r, app_module.STATUS) for r in range(7)]
    assert [i.text() for i in status] == ["Download", "62 %", "Waiting", "Retry", "Converting", "Waiting", "Unavailable"]
    assert [i.data(tracklist.KIND) for i in status] == [
        tracklist.DOWNLOAD, tracklist.PROGRESS_KIND, tracklist.WAITING, tracklist.FAILED, tracklist.PROGRESS_KIND,
        tracklist.WAITING, tracklist.UNAVAILABLE,
    ]
    assert status[1].data(tracklist.PROGRESS) == 62 and status[4].data(tracklist.PROGRESS) == 100
    assert status[3].toolTip() == "Video unavailable"  # the reason
    assert "403" in status[5].toolTip()
    assert [window.table.item(r, app_module.NUMBER).text() for r in range(7)] == [str(n) for n in range(1, 8)]
    # Without colour: no two kinds share a word
    words = {tracklist.READY: "Ready", tracklist.WAITING: "Waiting", tracklist.DOWNLOAD: "Download",
             tracklist.FAILED: "Retry", tracklist.UNAVAILABLE: "Unavailable"}
    assert len(set(words.values())) == len(words)


def test_clicks_on_download_retry_and_find(window, tmp_path, monkeypatch):
    window.resize(1200, 700)
    rows = tracks(3)
    window.show_tracks(rows)
    window.show()
    window.table.selectRow(2)
    # A click on "Download" downloads, and neither selects nor drags
    assert press(window, 0, app_module.STATUS) == 0
    assert window.is_busy(rows[0]) and window.table.rows() == [2]
    window.wait()
    assert window.table.item(0, app_module.STATUS).text() == "Ready"
    # Held and moved away: no drag, and nothing done
    assert press(window, 1, app_module.STATUS, move=40) == 0
    assert not window.is_busy(rows[1]) and window.table.rows() == [2]
    # A double click downloads once, as a single one does
    assert press(window, 1, app_module.STATUS, double=True) == 0
    assert window.is_busy(rows[1])
    window.wait()
    assert len(calls(tmp_path)) == 2
    # "Retry" after a failure downloads again
    (window.music / "errors.txt").write_text("ERROR: Video unavailable")
    window.download(rows[2:])
    window.wait()
    assert window.table.item(2, app_module.STATUS).text() == "Retry"
    assert press(window, 2, app_module.STATUS) == 0
    window.wait()
    assert window.table.item(2, app_module.STATUS).text() == "Ready"
    # "Find" analyses; "…" while it runs
    audio = save(tmp_path / "audio.wav", song(124, [57, 60, 64, 69], seconds=20))
    monkeypatch.setenv("FAKE_AUDIO", str(audio))
    window.wait(lambda: not window.to_analyse)  # every download is analysed
    window.show_tracks([yt.Track(c * 11, f"New {c}", playlist="q") for c in "bc"])
    assert window.table.item(0, app_module.BPM).text() == "Find"
    assert press(window, 0, app_module.BPM, move=40) == 0
    assert not window.to_analyse
    assert press(window, 0, app_module.BPM) == 0
    assert window.table.item(0, app_module.BPM).text() == "…"
    assert window.table.item(0, app_module.BPM).data(tracklist.KIND) == ""  # no button while it runs
    window.wait(lambda: not window.to_analyse)
    assert window.table.item(0, app_module.BPM).text() == "124"
    # Elsewhere a press still selects and drags rows
    assert press(window, 1, app_module.TITLE, move=40) == 1


def test_key_chips_fill_for_the_selected_track_and_what_fits(window):
    mix_list(window)  # 124 Am (seed), 126 C, 124 F#, 62 Em, -, 140 Am
    assert window.table.filled == set()  # nothing selected
    window.table.selectRow(0)
    assert window.table.filled == {0, 1, 3}  # its own, and the ones that fit
    window.table.selectRow(5)
    assert window.table.filled == {5}  # 140 BPM: nothing else fits, its own still
    window.table.selectRow(4)
    assert window.table.filled == set()  # no key
    # Several selected: the last one clicked counts
    window.table.selectRow(2)
    window.table.setCurrentCell(0, 0, QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows)
    assert window.table.rows() == [0, 2] and window.table.filled == {0, 1, 3}


def shown(window):
    return [row for row in range(window.table.rowCount()) if not window.table.isRowHidden(row)]


def mix_list(window):
    """Six tracks: a seed at 124 BPM in Am, two that fit, two that do not, one not analysed."""
    rows = tracks(6)
    for track, values in zip(rows, [(124, "Am"), (126, "C"), (124, "F#"), (62, "Em"), None, (140, "Am")]):
        if values:
            window.index.set_analysed(track.id, *values)
    window.show_tracks(rows)
    return rows


def test_mixes_with_this_track(window, tmp_path, monkeypatch):
    rows = mix_list(window)
    assert window.table.item(0, app_module.KEY).text() == "8A" and window.table.item(0, app_module.KEY).toolTip() == "Am"
    entry = next(a for a in window.track_menu([0]).actions() if a.text() == "Mixes with this track")
    assert entry.isEnabled()
    needs = next(a for a in window.track_menu([4]).actions() if a.text().startswith("Mixes with"))
    assert not needs.isEnabled()

    entry.trigger()
    assert shown(window) == [0, 1, 3]
    assert window.mix_bar.isVisibleTo(window)
    assert "3 of 6 tracks, 1 without BPM or key left out" in window.mix_label.text()
    assert window.mix_find.text() == "Find BPM and key (1)" and window.mix_find.isVisibleTo(window)
    window.table.selectAll()
    assert window.table.rows() == [0, 1, 3]  # Ctrl+A takes only what shows
    assert window.missing.text() == "Download missing (3)"

    # The one left out is analysed: it fits, so it shows up
    audio = save(tmp_path / "audio.wav", song(124, [57, 60, 64, 69], seconds=20))
    monkeypatch.setenv("FAKE_AUDIO", str(audio))
    window.mix_find.click()
    window.wait(lambda: not window.to_analyse)
    assert shown(window) == [0, 1, 3, 4]
    assert "4 of 6 tracks" in window.mix_label.text() and "left out" not in window.mix_label.text()
    assert not window.mix_find.isVisibleTo(window)

    window.mix_all.click()
    assert shown(window) == list(range(6)) and not window.mix_bar.isVisibleTo(window)
    window.show_mixes(rows[0])
    window.open_genre("Techno")  # another list: the filter ends
    assert window.mix_seed is None and not window.mix_bar.isVisibleTo(window)


def test_mixes_in_a_crate_move_past_hidden_rows(window):
    rows = mix_list(window)
    window.new_crate("Set", tracks=rows, open_it=True)
    window.show_mixes(rows[0])
    assert shown(window) == [0, 1, 3]
    window.table.selectRow(3)
    window.move_selected(-1)  # over the hidden row 2
    assert [t.id for t in window.crate.tracks][:4] == [rows[0].id, rows[3].id, rows[1].id, rows[2].id]
    assert window.mix_seed is rows[0] and shown(window) == [0, 1, 2]
    window.table.selectRow(0)
    window.remove_from_crate()  # the seed itself: the filter stays on its values
    assert window.mix_seed is rows[0] and shown(window) == [0, 1]


@pytest.mark.parametrize("on", ["dialog", "screen"])
def test_ytdlp_setup_dialog(window, tmp_path, monkeypatch, on):
    from test_ytdlp_fetch import release

    from ytcrate import ytdlp_fetch

    monkeypatch.setattr(yt, "_found", False)
    monkeypatch.setattr(yt, "system_ytdlp", lambda: None)
    folder = tmp_path / "data" / "bin"
    monkeypatch.setattr(yt, "own_folder", folder)
    name = ytdlp_fetch.asset()
    qt = QApplication.instance()
    if on == "dialog":
        dialog = app_module.YtdlpDialog(window, folder)
        setup = dialog.setup
    else:
        window.first_start()
        setup = window.first_page.ytdlp
    installed = []
    setup.installed.connect(installed.append)

    def run():
        setup.start()
        window.wait(lambda: setup.process is None)

    # what, from where, which checksum and where to: behind Details; nothing downloaded before the click
    assert "GitHub" in setup.text.text() and "checksum" in setup.text.text()
    assert not setup.details.isVisibleTo(setup)
    setup.details_button.click()
    assert setup.details.isVisibleTo(setup)
    for words in ("github.com/yt-dlp/yt-dlp", name, ytdlp_fetch.SUMS, str(folder), ytdlp_fetch.INSTALL_HELP):
        assert words in setup.details.text()
    assert not folder.exists()
    # a broken release: a clear error, the manual way, and "Try again"
    monkeypatch.setattr(app_module.YtdlpSetup, "releases", release(tmp_path / "bad", listed=b"x", name=name))
    run()
    assert installed == [] and setup.error.isVisibleTo(setup)
    assert "Checksum" in setup.error.text() and ytdlp_fetch.INSTALL_HELP in setup.error.text()
    assert setup.download.text() == "Try again" and setup.download.isEnabled()
    assert yt.ytdlp_info() is None
    # a good one: installed, checked, and used from now on
    monkeypatch.setattr(app_module.YtdlpSetup, "releases", release(tmp_path / "good", name=name))
    run()
    assert installed == [str(folder / ytdlp_fetch.binary_name())]
    assert setup.bar.value() == 100
    assert yt.ytdlp_info().path == str(folder / ytdlp_fetch.binary_name())
    if on == "dialog":
        assert dialog.result() == app_module.QDialog.DialogCode.Accepted
    else:  # in place: ready, the buttons gone
        found = yt.ytdlp_info()  # Windows: the fake binary does not run, its version stays unknown
        assert setup.ready.isVisibleTo(setup) and setup.ready.text() == firststart.ready_text(found)
        assert setup.ready.text() == ("yt-dlp 2026.12.12 is ready" if found.version else "yt-dlp is ready")
        assert not setup.download.isVisibleTo(setup) and not setup.error.isVisibleTo(setup)
        assert window.statusBar().currentMessage().startswith(f"yt-dlp {found.version} is set up")
    qt.processEvents()


def test_first_start_shows_only_what_is_open(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: yt.Ytdlp("/usr/bin/yt-dlp", "2026.12.08"))
    monkeypatch.setattr(yt, "js_runtime", lambda: None)
    window.set_channel("@Someone")
    window.first_start()  # both there: no screen
    assert window.first_page is None and not window.first_start_shown()
    assert window.statusBar().currentMessage() == app_module.NO_JS_RUNTIME

    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: None)
    window.first_start()  # only yt-dlp missing: no channel part, Start at once
    page = window.first_page
    assert window.first_start_shown() and page.start.isVisibleTo(page)
    assert not page.channel.isVisibleTo(page)
    assert page.ytdlp.download.isVisibleTo(page) and page.ytdlp.runtime.isVisibleTo(page)
    assert app_module.NO_JS_RUNTIME in page.ytdlp.runtime.text()
    page.ytdlp.later.click()  # Not now: said where it is later, Download stays
    assert page.later_note.isVisibleTo(page) and page.ytdlp.download.isVisibleTo(page)
    page.start.click()
    assert window.statusBar().currentMessage() == app_module.NO_YTDLP


def test_first_start_with_ytdlp_there(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: yt.Ytdlp("/usr/bin/yt-dlp", "2026.12.08"))
    monkeypatch.setattr(yt, "js_runtime", lambda: "deno")
    window.first_start()
    setup = window.first_page.ytdlp
    assert setup.ready.text() == "yt-dlp 2026.12.08 is ready" and setup.ready.isVisibleTo(setup)
    assert not setup.download.isVisibleTo(setup) and not setup.later.isVisibleTo(setup)
    assert not setup.runtime.isVisibleTo(setup)


def test_closing_the_first_start_half_way(tmp_path, monkeypatch, window):
    from test_ytdlp_fetch import release

    from ytcrate import ytdlp_fetch

    monkeypatch.setattr(yt, "_found", False)
    monkeypatch.setattr(yt, "system_ytdlp", lambda: None)
    folder = tmp_path / "data" / "bin"
    monkeypatch.setattr(yt, "own_folder", folder)
    monkeypatch.setattr(app_module.YtdlpSetup, "releases", release(tmp_path / "good", name=ytdlp_fetch.asset()))
    window.first_start()
    page = window.first_page
    page.channel.field.setText("@Typed")  # typed, not saved
    page.ytdlp.start()
    assert page.ytdlp.process is not None
    window.close()
    assert page.ytdlp.process is None
    assert not (folder / ytdlp_fetch.binary_name()).exists()
    assert not (folder / (ytdlp_fetch.binary_name() + ".part")).exists()
    assert not window.channel_asked()
    again = make_window(QApplication.instance(), tmp_path)
    try:
        again.first_start()  # asked again, all of it
        assert again.first_start_shown() and again.first_page.channel.isVisibleTo(again.first_page)
        assert again.first_page.ytdlp.download.isVisibleTo(again.first_page)
    finally:
        again.close()


def test_legal_notice_once(tmp_path, monkeypatch):
    QApplication.instance() or QApplication([])
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    clicked = []

    class Box(app_module.QMessageBox):
        def exec(self):
            assert self.text() == app_module.LEGAL
            button = next(b for b in self.buttons() if b.text() == clicked[-1])
            button.click()

    monkeypatch.setattr(app_module, "QMessageBox", Box)
    clicked.append("Quit")
    assert not app_module.legal_notice(settings)
    clicked.append("I understand")
    assert app_module.legal_notice(settings)
    clicked.append("never asked again")
    assert app_module.legal_notice(settings)


def test_about_box(window, monkeypatch):
    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: yt.Ytdlp("/x/bin/yt-dlp", "2026.12.12", own=True))
    monkeypatch.setattr(yt, "js_runtime", lambda: "node")
    text = window.about_text()
    for part in ("crate and library manager", "yt-dlp 2026.12.12, set up by ytcrate", "GEMA",
                 "no telemetry", "version 3 or later", "node"):
        assert part in text
    monkeypatch.setattr(yt, "ytdlp_info", lambda refresh=False: None)
    monkeypatch.setattr(yt, "js_runtime", lambda: None)
    text = window.about_text()
    assert "Set up yt-dlp" in text and "Deno" in text


def test_file_format_setting_applies_to_new_downloads(window, tmp_path):
    from ytcrate.library import read_tags, video_id

    names = [a.text() for a in window.format_menu.actions()]
    assert names == ["M4A (AAC) (default)", "Opus (original)", "MP3 320", "AIFF", "FLAC"]
    assert window.audio_format == "m4a" and window.format_actions.checkedAction().data() == "m4a"
    window.open_genre("Afro House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    window.open_genre_playlist(0)
    window.wait(lambda: window.tracks)
    folder = window.music / "Followed" / "Mix 0"
    for row, kind in enumerate(["aiff", "opus", "mp3"]):
        window.set_audio_format(kind)
        window.activate(row)
        window.wait()
        path = folder / f"{window.tracks[row].id}.{kind}"
        assert window.library.path(window.tracks[row].id) == str(path)
        assert window.table.item(row, app_module.STATUS).text() == "Ready"
        assert read_tags(path)["genre"] == "Afro House" and video_id(path) == window.tracks[row].id
    args = calls(tmp_path)[-3:]
    assert args[0][args[0].index("--recode-video") + 1] == "aiff" and "--embed-thumbnail" not in args[0]
    assert args[2][args[2].index("--audio-format") + 1] == "mp3"
    assert window.format_actions.checkedAction().data() == "mp3"
    assert window.statusBar().currentMessage() == f"Ready: {window.tracks[2].id}.mp3"

    window.set_audio_format("nonsense")
    assert window.audio_format == "m4a"
    window.set_audio_format("flac")
    window.close()
    again = make_window(QApplication.instance(), tmp_path)
    try:
        assert again.audio_format == "flac" and again.format_actions.checkedAction().data() == "flac"
        assert len(audio_files(folder)) == 3  # found again after a restart, every format
        again.library.scan()
        assert {Path(p).suffix for p in again.library.files.values()} == {".aiff", ".opus", ".mp3"}
    finally:
        again.close()


@pytest.mark.parametrize("kind", ["m4a", "mp3", "aiff", "opus"])
def test_similar_tracks_from_a_file_of_any_format(window, kind):
    # where yt-dlp puts the link: M4A only has the comment
    file = make(window.music / "Set" / f"Love.{kind}", {
        "title": "Love in the Sky", "comment": "https://www.youtube.com/watch?v=VXGynIEVjfo",
        "purl": "https://www.youtube.com/watch?v=VXGynIEVjfo"})
    window.search.setText(file.as_uri())
    window.run_search()
    assert heading(window) == "Similar to Love in the Sky | Loading …"
    window.wait(lambda: window.tracks)
    assert len(window.tracks) == 25
    assert window.file_seed(str(make(window.music / f"own.{kind}", {"title": "own"}))) is None


@pytest.mark.parametrize("kind", ["m4a", "opus", "mp3", "aiff", "flac"])
def test_a_fresh_download_carries_artist_title_genre_bpm_and_key(window, tmp_path, monkeypatch, kind):
    from ytcrate.library import MARK, own_mark, read_tags, video_id

    meta = {
        "00000000001": {"title": "Love in the Sky", "track": "Love in the Sky",
                        "artist": "Laurent Perez Del Mar", "channel": "Laurent Perez del Mar - Topic"},
        "00000000002": {"title": "Kerri Chandler - Rain (Extended Mix) [Official Video]", "channel": "Defected"},
        "00000000003": {"title": "Midnight City (Official Music Video)", "channel": "M83VEVO"},
    }
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    monkeypatch.setenv("FAKE_META", str(tmp_path / "meta.json"))
    window.set_audio_format(kind)
    rows = [yt.Track(vid, m["title"], playlist="p", index=n, genre="House")
            for n, (vid, m) in enumerate(meta.items(), 1)]
    window.index.set_analysed(rows[0].id, 123.97, "Am")  # "Find BPM and key" before the download
    window.show_tracks(rows)
    window.download(rows)
    window.wait()
    first = read_tags(window.music / "p" / f"00000000001.{kind}")  # tagged right away, no analysis
    assert (first["artist"], first["title"], first["genre"]) == ("Laurent Perez Del Mar", "Love in the Sky", "House")
    assert (first["bpm"], first["initialkey"]) == ("124" if kind == "m4a" else "123.97", "Am")
    assert first["comment"] == "Love in the Sky https://www.youtube.com/watch?v=00000000001"
    assert window.without_bpm(rows) == [] and {t.id for t in window.to_analyse} <= {rows[1].id, rows[2].id}
    window.wait(lambda: not window.to_analyse)  # the others are analysed from their files
    for vid, artist, title in [("00000000002", "Kerri Chandler", "Rain (Extended Mix)"),
                               ("00000000003", "M83", "Midnight City")]:
        path = window.music / "p" / f"{vid}.{kind}"
        tags = read_tags(path)
        assert (tags["artist"], tags["title"], tags["genre"]) == (artist, title, "House")
        assert tags["initialkey"] == window.index.bpm_key(vid)[1] != ""  # 0.2 s: a key, no tempo
        assert "bpm" not in tags and video_id(path) == vid
        assert tags["comment"] == f"{meta[vid]['title']} https://www.youtube.com/watch?v={vid}"
        assert own_mark(tags).keys() == {"artist", "title", "initialkey"} and MARK in tags


def test_write_bpm_and_key_into_files_keeps_other_programs_values(window, tmp_path):
    from ytcrate.library import own_mark, read_tags, set_tags

    rows = tracks(3)
    window.show_tracks(rows)
    window.download(rows)
    window.wait()
    window.wait(lambda: not window.to_analyse)
    paths = [window.library.path(t.id) for t in rows]
    # Mixxx's values for the first, a key from Mixed In Key in the second, nothing known of the third
    make_mixxx(tmp_path / "mixxxdb.sqlite", [(paths[0], 128.0, "F#m"), (paths[1], 120.0, "C")])
    window.reload()
    set_tags(paths[1], {"initialkey": "8B - Energy 7"})
    window.index.db.execute("DELETE FROM analysed WHERE id = ?", (rows[2].id,))
    set_tags(paths[2], {"initialkey": "", "ytcrate": ""})
    window.set_key_notation("camelot")
    entries = [a.text() for a in window.track_menu([0, 1, 2]).actions()]
    assert "Write BPM and key into 3 files" in entries
    assert window.write_bpm_key(rows) == 2
    assert [read_tags(p).get("initialkey") for p in paths[:2]] == ["11A", "8B - Energy 7"]
    assert [read_tags(p)["bpm"] for p in paths[:2]] == ["128", "120"]
    assert "after their analysis" in window.statusBar().currentMessage()
    window.wait(lambda: not window.to_analyse)
    assert read_tags(paths[2])["initialkey"][-1] in "AB"  # analysed again, written as Camelot
    assert window.key_notation == "camelot"
    window.set_key_notation("nonsense")
    assert window.key_notation == "name"
    # the mark still names ytcrate's old key: what is there now is not ytcrate's, so it stays
    assert own_mark(read_tags(paths[1]))["initialkey"] != read_tags(paths[1])["initialkey"]
    window.write_bpm_key(rows[1:2])
    assert read_tags(paths[1])["initialkey"] == "8B - Energy 7"


def test_downloadable_app_updates_from_releases(tmp_path, monkeypatch):
    from ytcrate import release, system
    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_module, "data_folder", tmp_path / "data")
    (tmp_path / "music").mkdir()
    window = make_window(qt, tmp_path)
    window.settings.setValue("skipped_version", "2026.12.22.2")
    assert window.update_command(quiet=True) == system.helper(
        "release", str(tmp_path / "data"), "--skip", "2026.12.22.2")
    assert window.update_command(quiet=False) == system.helper("release", str(tmp_path / "data"))
    assert window.update_command(True)[1] == "--update"  # the app runs itself for it
    assert window.auto_update.isVisible() and window.auto_update.isChecked()
    assert window.back_action.isVisible() is False

    window.update_command = lambda quiet: [sys.executable, "-c", "print('updated'); print('ytcrate 2026.12.22.3')"]
    window.check_updates(quiet=True)
    window.wait(lambda: window.update_process is None)
    assert not window.restart_button.isHidden()
    assert "ytcrate 2026.12.22.3" in window.restart_button.toolTip()

    previous = release.folder(tmp_path / "data") / release.PREVIOUS
    previous.mkdir(parents=True)
    (previous / "ytcrate-linux.AppImage").write_bytes(b"old")
    (previous.parent / "previous.json").write_text('{"name": "ytcrate-linux.AppImage", "version": "2026.12.22.1"}')
    window._show_back_action()
    assert window.back_action.isVisible() and "2026.12.22.1" in window.back_action.text()
    window.close()


def test_failed_update_check_is_shown_when_asked_for(window):
    window.update_command = lambda quiet: [sys.executable, "-c", "print('failed'); print('Could not check for updates: x')"]
    window.check_updates(quiet=True)
    window.wait(lambda: window.update_process is None)
    assert window.restart_button.isHidden()
    window.check_updates()
    window.wait(lambda: window.update_process is None)
    assert window.statusBar().currentMessage() == "Could not check for updates: x"


OUTDATED = "ERROR: [youtube] 00000000001: Unable to extract nsig function code; Confirm you are on the latest version using  yt-dlp -U"


@pytest.mark.skipif(sys.platform == "win32", reason="the new yt-dlp is a shell script")
def test_old_ytdlp_is_updated_after_such_a_failure(window, tmp_path, monkeypatch):
    from test_ytdlp_fetch import release
    from ytcrate import ytdlp_fetch
    own = tmp_path / "bin"
    own.mkdir()
    (own / "yt-dlp").write_text("#!/bin/sh\necho 2026.01.01\n")
    (own / "yt-dlp").chmod(0o755)
    ytdlp_fetch.version_file(own / "yt-dlp").write_text("2026.01.01\n")
    monkeypatch.setattr(yt, "own_folder", own)
    monkeypatch.setattr(yt, "system_ytdlp", lambda: None)
    monkeypatch.setattr(yt, "_found", False)
    monkeypatch.setattr(app_module, "YTDLP_RELEASES", release(tmp_path / "releases", name=ytdlp_fetch.asset()))
    window.show_tracks(tracks(1))
    (window.music / "errors.txt").write_text(OUTDATED)
    window.activate(0)
    window.wait()
    assert window.table.item(0, app_module.STATUS).text() == "Retry"
    window.wait(lambda: window.ytdlp_update is None)
    assert yt.ytdlp_info().version == "2026.12.12"
    assert window.statusBar().currentMessage() == "yt-dlp updated to 2026.12.12: try the failed downloads again"
    # A second failure soon after does not download again
    window.check_ytdlp(failed="x")
    assert window.ytdlp_update is None


def test_users_own_ytdlp_gets_a_hint(window, monkeypatch):
    monkeypatch.setattr(yt, "_found", yt.Ytdlp("/usr/bin/yt-dlp", "2025.01.01"))
    window.check_ytdlp(failed="Track 1: Unable to extract")
    assert window.ytdlp_update is None
    assert "yt-dlp 2025.01.01 may be too old" in window.statusBar().currentMessage()
    assert "yt-dlp -U" in window.statusBar().currentMessage()


COVER = 24  # pixels


def icon_colour(item) -> str:
    """The colour in the middle of a shelf item's cover."""
    image = item.icon().pixmap(COVER).toImage()
    return image.pixelColor(image.width() // 2, image.height() // 2).name()


def sleeve_colour(sleeves, row) -> str:
    """The colour in the middle of the cover a sleeve shows."""
    image = sleeves.cover_of(sleeves.item(row).data(app_module.PLAYLIST), COVER).toImage()
    return image.pixelColor(image.width() // 2, image.height() // 2).name()


def drawing_colour(playlist) -> str:
    from ytcrate import covers
    image = covers.drawing_image(covers.drawing_for(playlist.id), COVER)
    return image.pixelColor(image.width() // 2, image.height() // 2).name()


def test_playlists_show_thumbnails_loaded_in_the_background(window, tmp_path):
    from ytcrate import theme, thumbs
    window.set_channel("@Someone")
    window.wait(lambda: window.playlists_process is None)
    own = window.own_list
    playlists = own.playlists()
    assert all(p.thumbnail.startswith("https://i.ytimg.com/") for p in playlists)
    # the list is there at once, with drawings; the thumbnails come later
    assert window.thumb_process is not None
    assert [sleeve_colour(own, row) for row in range(2)] == [drawing_colour(p) for p in playlists]
    window.wait(lambda: window.thumb_process is None)
    assert sleeve_colour(own, 0) == theme.HONEY  # the middle of the thumbnail
    assert sleeve_colour(own, 1) == drawing_colour(playlists[1])  # no internet for it: its drawing
    assert playlists[1].thumbnail in window.covers.failed
    folder = tmp_path / "data" / "covers"
    assert [f.name for f in folder.iterdir()] == [thumbs.file_name(playlists[0].thumbnail)]

    window.load_playlists()  # nothing loads twice, nor what failed
    window.wait(lambda: window.playlists_process is None)
    assert window.thumb_process is None
    window.close()
    again = make_window(QApplication.instance(), tmp_path)  # kept after a restart
    try:
        again.wait(lambda: again.playlists_process is None)
        assert sleeve_colour(again.own_list, 0) == theme.HONEY
    finally:
        again.close()


def test_genre_results_and_followed_playlists_show_thumbnails(window, tmp_path, monkeypatch):
    from ytcrate import theme
    monkeypatch.setattr(app_module, "THUMB_BATCH", 10)  # 25 results: three runs one after another
    window.open_genre("House")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    window.wait(lambda: window.thumb_process is None)
    assert {sleeve_colour(window.results, row) for row in range(25)} == {theme.HONEY}
    assert len(list((tmp_path / "data" / "covers").iterdir())) == 25

    window.follow(window.genre_playlists[3])
    assert window.followed_playlists()[0].thumbnail == window.genre_playlists[3].thumbnail
    assert sleeve_colour(window.followed, 0) == theme.HONEY

    # followed before ytcrate had covers: the picture comes when it is opened
    window.settings.setValue("followed", json.dumps(
        [{"url": "https://www.youtube.com/playlist?list=PLold", "title": "Old"}]))
    window.show_followed()
    old = window.followed.item(0)
    assert sleeve_colour(window.followed, 0) == drawing_colour(old.data(app_module.PLAYLIST))
    window.open_followed(old)
    window.wait(lambda: window.tracks and window.thumb_process is None)
    assert window.followed_playlists()[0].thumbnail == "https://i.ytimg.com/pl_c/goodPLold/b.jpg"
    assert sleeve_colour(window.followed, 0) == theme.HONEY


def test_a_helper_that_does_not_start_leaves_the_drawings(window, monkeypatch):
    monkeypatch.setattr(app_module, "thumbs_command", lambda folder, urls: ["/nonexistent/helper"])
    window.set_channel("@Someone")
    window.wait(lambda: window.playlists_process is None and window.thumb_process is None)
    for row in range(2):
        assert sleeve_colour(window.own_list, row) == drawing_colour(window.own_list.playlists()[row])
    assert len(window.covers.failed) == 2  # not tried again and again


def test_crate_covers_stay_after_rename_and_restart(window, tmp_path):
    from ytcrate import covers, theme
    first = window.new_crate("First", tracks=tracks(1))
    empty = window.new_crate("Empty")
    drawings = window.covers.crate_drawings()
    assert drawings == {"First": covers.DRAWINGS[0], "Empty": covers.DRAWINGS[1]}
    items = {window.shelf.item(r).text(): window.shelf.item(r) for r in range(2)}
    assert icon_colour(items["Empty"]) == theme.CREAM  # plain cream while empty
    image = covers.drawing_image(covers.DRAWINGS[0], COVER)
    assert icon_colour(items["First"]) == image.pixelColor(image.width() // 2, image.height() // 2).name()

    window.rename_crate("First", "Friday")
    assert window.covers.crate_drawings() == {"Friday": covers.DRAWINGS[0], "Empty": covers.DRAWINGS[1]}
    window.add_to_crate("Empty", tracks(2))
    assert icon_colour(window.shelf.item(0)) != theme.CREAM  # "Empty" comes first, not empty now
    window.close()
    again = make_window(QApplication.instance(), tmp_path)
    try:
        assert again.covers.crate_drawings() == {"Friday": covers.DRAWINGS[0], "Empty": covers.DRAWINGS[1]}
        again.delete_crate("Friday", ask=False)
        assert again.covers.crate_drawings() == {"Empty": covers.DRAWINGS[1]}
        assert again.new_crate("Next").name == "Next"
        assert again.covers.crate_drawing("Next") == covers.DRAWINGS[0]  # the freed one
        (again.music / "Playlists" / "Next.m3u").unlink()  # deleted outside ytcrate
        again.reload()
        assert again.covers.crate_drawings() == {"Empty": covers.DRAWINGS[1]}
    finally:
        again.close()
