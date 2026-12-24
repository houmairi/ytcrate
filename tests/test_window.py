"""The window of issues/22-window.md: tabs on top, the crate shelf, the title block, sizes."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTableWidget

from test_app import drop_on_crates, heading, make_window, shelf_names, tracks, window  # noqa: F401 (fixture)
from test_theme import qt  # noqa: F401 (fixture)
from ytcrate import app as app_module
from ytcrate import shelf, titleblock, tracklist, yt


def settle(times=10):
    for _ in range(times):
        QApplication.instance().processEvents()


def timed(n, playlist="p"):
    return [yt.Track(f"{i:011d}", f"Track {i}", "Channel", duration=385, playlist=playlist, index=i)
            for i in range(1, n + 1)]


def test_summary_says_what_is_known():
    assert titleblock.summary(12, 77 * 60, [120, 126, 122]) == "12 tracks, 1 h 17 min, 120 to 126 BPM"
    assert titleblock.summary(1, 59, [122]) == "1 track, 1 min, 122 BPM"
    assert titleblock.summary(3, None, []) == "3 tracks"
    assert titleblock.summary(10, None, [], "found on YouTube") == "10 tracks found on YouTube"


def test_tabs_by_mouse_and_keyboard(window):
    window.show()
    window.activateWindow()
    settle()
    assert window.place == "crates" and window.tab_buttons["crates"].isChecked()
    assert heading(window) == "Crates | No crates yet"
    assert window.stack.currentWidget() is window.empty_crate and window.empty_crate.mode == "first"
    assert window.shelf_box.isVisibleTo(window) and shelf_names(window) == ["New crate"]

    window.tab_buttons["genres"].click()
    assert window.place == "genres" and window.stack.currentWidget() is window.genre_page
    assert not window.shelf_box.isVisibleTo(window) and window.title.colour == titleblock.HONEY
    assert heading(window) == "Genres | Pick a genre"
    assert [b.isChecked() for b in window.tab_buttons.values()] == [False, False, False, True]

    QTest.keyClick(window.search, Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier)  # Ctrl+3: Followed
    assert window.place == "followed" and window.stack.currentWidget() is window.followed_page
    assert window.focusWidget() is window.followed
    QTest.keyClick(window.followed, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
    assert window.place == "crates" and window.focusWidget() is window.shelf
    QTest.keyClick(window.shelf, Qt.Key.Key_L, Qt.KeyboardModifier.ControlModifier)
    assert window.focusWidget() is window.search

    # the tabs and the search field are in the keyboard's order
    window.tab_buttons["crates"].setFocus()
    QTest.keyClick(window.tab_buttons["crates"], Qt.Key.Key_Tab)
    assert window.focusWidget() is window.tab_buttons["playlists"]
    QTest.keyClick(window.focusWidget(), Qt.Key.Key_Space)
    assert window.place == "playlists"


def test_window_remembers_size_tab_and_open_crate(window, tmp_path):
    window.new_crate("Peak", tracks=tracks(2))
    window.new_crate("Warm", tracks=tracks(3), open_it=True)
    window.resize(1100, 700)
    window.show()
    settle()
    window.show_tab("genres")
    window.close()
    again = make_window(QApplication.instance(), tmp_path)
    try:
        assert (again.width(), again.height()) == (1100, 700)
        assert again.place == "genres" and again.stack.currentWidget() is again.genre_page
        assert again.shelf.open_name == "Warm"
        again.show_tab("crates")
        assert again.crate is again.crates["Warm"] and heading(again).startswith("Warm | 3 tracks")
    finally:
        again.close()
    (tmp_path / "other" / "music").mkdir(parents=True)
    fresh = make_window(QApplication.instance(), tmp_path / "other")
    try:
        assert (fresh.width(), fresh.height()) == app_module.START_SIZE and fresh.place == "crates"
        assert (fresh.minimumWidth(), fresh.minimumHeight()) == app_module.MIN_SIZE
    finally:
        fresh.close()


def test_shelf_keeps_the_open_crate_in_view_and_scrolls_sideways(window):
    window.resize(*app_module.MIN_SIZE)
    window.show()
    for i in range(14):
        window.new_crate(f"Crate {i:02d}", tracks=tracks(i + 1))
    window.open_crate("Crate 13")
    settle()
    view, bar = window.shelf, window.shelf.horizontalScrollBar()
    assert shelf_names(window)[-1] == "New crate" and bar.maximum() > 0  # more than fit
    item = view.item_of("Crate 13")
    assert view.viewport().rect().contains(view.visualItemRect(item))
    assert view.visualItemRect(item).width() >= view.visualItemRect(view.item(0)).width()
    assert item.data(shelf.COUNT) == 14 and "14 tracks" in item.toolTip()

    # the wheel scrolls sideways
    bar.setValue(bar.maximum())
    wheel = QWheelEvent(QPointF(20, 20), QPointF(20, 20), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    view.wheelEvent(wheel)
    assert bar.value() == bar.maximum() - 120

    # arrow keys and Enter
    view.setFocus()
    view.setCurrentItem(view.item(0))
    QTest.keyClick(view, Qt.Key.Key_Right)
    assert view.currentRow() == 1
    QTest.keyClick(view, Qt.Key.Key_Return)
    assert window.crate is window.crates["Crate 01"] and view.open_name == "Crate 01"
    QTest.keyClick(view, Qt.Key.Key_End)
    asked = []
    window._ask_name = lambda *_: asked.append(1) or "Fresh"
    QTest.keyClick(view, Qt.Key.Key_Return)  # on "New crate"
    assert asked == [1] and window.crate is window.crates["Fresh"]


def test_shelf_keys_and_menu(window, monkeypatch):
    window.new_crate("Set", tracks=tracks(1), open_it=True)
    window.show()
    window.activateWindow()
    window.shelf.setFocus()
    settle()
    menu = window.crate_menu_for("Set")
    assert [a.text() for a in menu.actions()] == ["New crate…", "Rename…", "Delete (files stay)", "Open folder"]
    assert [a.text() for a in window.crate_menu_for(None).actions()] == ["New crate…", "Open folder"]

    window._ask_name = lambda *_: "Renamed"
    QTest.keyClick(window.shelf, Qt.Key.Key_F2)
    assert sorted(window.crates) == ["Renamed"] and heading(window).startswith("Renamed | 1 track")
    monkeypatch.setattr(app_module.QMessageBox, "question", lambda *_: app_module.QMessageBox.StandardButton.Yes)
    QTest.keyClick(window.shelf, Qt.Key.Key_Delete)
    assert window.crates == {} and heading(window).startswith("Crates | No crates yet")
    assert "Deleted crate Renamed" in window.statusBar().currentMessage()


def test_tracks_dragged_in_another_tab_go_onto_the_shelf(window, monkeypatch):
    qt = QApplication.instance()
    window.new_crate("Set")
    window.show()
    window.search.setText("deep house")
    window.run_search()
    window.wait(lambda: window.tracks)
    assert window.place is None and not window.shelf_box.isVisibleTo(window)
    seen = []

    def drag(table, actions):  # what happens while the mouse holds the rows
        settle()
        seen.append(window.shelf_box.isVisibleTo(window))
        drop_on_crates(qt, window, 0, [0, 1])  # onto "Set"
        drop_on_crates(qt, window, 1, [2])  # onto "New crate"

    monkeypatch.setattr(QTableWidget, "startDrag", drag)
    window._ask_name = lambda *_: "From search"
    window.table.selectRow(0)
    window.table.startDrag(Qt.DropAction.CopyAction)
    assert seen == [True] and not window.shelf_box.isVisibleTo(window)  # in again, out again
    assert [len(window.crates[n].tracks) for n in ("Set", "From search")] == [2, 1]
    assert window.place is None and window.crate is None and len(window.tracks) == 5  # the search stays


def test_title_block_buttons_and_long_names(window):
    window.resize(1440, 1100)
    window.show()
    window.new_crate("Short", tracks=timed(12), open_it=True)
    settle()
    assert heading(window) == "Short | 12 tracks, 1 h 17 min"
    assert window.title.colour == titleblock.FOG and not window.title.compact
    assert window.title.bars.isVisibleTo(window)
    open_width = window.shelf.visualItemRect(window.shelf.item(0)).width()
    assert open_width == shelf.COVER + round(shelf.COVER * shelf.RECORD_SHIFT)  # its record looks out
    buttons = [b for b in (window.back, window.follow_button, window.find_button, window.missing)
               if b.isVisibleTo(window)]
    assert [b.text() for b in buttons] == ["Find BPM and key", "Download missing (12)"]

    long = "A crate with a name much too long for the title block " * 30
    window.title.set_name(long)
    settle()
    assert window.title.name.text().endswith("…") and window.title.name.toolTip() == long
    window.title.set_name("Short")
    assert window.title.name.text() == "Short" and window.title.name.toolTip() == ""


def test_small_window_shows_at_least_six_tracks(window):
    window.new_crate("Twelve", tracks=timed(12), open_it=True)
    window.resize(*app_module.MIN_SIZE)
    window.show()
    settle()
    assert window.title.compact and not window.title.bars.isVisibleTo(window)
    assert window.shelf.cover == shelf.SMALL_COVER
    assert window.table.viewport().height() >= 6 * tracklist.ROW_HEIGHT
    assert window.table.rowAt(6 * tracklist.ROW_HEIGHT - 1) == 5
    window.resize(1440, 1100)
    settle()
    assert not window.title.compact and window.shelf.cover == shelf.COVER
    assert window.shelf_box.maximumHeight() >= window.shelf.height()


def test_in_the_theme(qt, window):  # noqa: F811 (qt: test_theme's fixture, applied before the window)
    from ytcrate import theme
    window.show()
    settle()
    assert not [w for w in qt.warnings if "style" in w.lower() or "parse" in w.lower()]
    assert window.title.compact and window.title.name.font().pixelSize() == theme.COMPACT_TITLE_SIZE
    window.resize(1440, 1100)
    settle()
    assert window.title.name.font().pixelSize() == theme.TITLE_SIZE
    point = window.foot.mapTo(window, window.foot.rect().center())
    image = window.grab().toImage()
    assert image.pixelColor(point.x(), window.foot.mapTo(window, window.foot.rect().topLeft()).y() + 2).name() \
        == theme.PANEL  # in the panel, not on the ground
    block = window.title.grab().toImage()
    assert block.pixelColor(block.width() // 2, 4).name() == theme.FOG
    window.show_tab("genres")
    block = window.title.grab().toImage()
    assert block.pixelColor(block.width() // 2, 4).name() == theme.HONEY


def test_a_genre_search_that_ends_late_leaves_the_other_tab_alone(window):
    window.new_crate("Open", tracks=tracks(2))
    window.open_genre("House")
    window.show_tab("crates")  # before yt-dlp has answered
    window.open_crate("Open")
    window.wait(lambda: window.genre_playlists and not window.count_processes)
    assert window.place == "crates" and window.crate is window.crates["Open"]
    assert window.stack.currentWidget() is window.table and heading(window).startswith("Open | 2 tracks")
    assert window.shelf_box.isVisibleTo(window)
    window.show_tab("genres")  # the results are there when you come back
    assert window.results.count() == 25 and heading(window) == "House | 25 playlists from other channels"

    # a playlist opened while the genre is still being searched keeps loading and shows
    window.follow(window.genre_playlists[0])
    window.open_genre("Techno")
    window.show_tab("followed")
    window.open_followed(window.followed.item(0))
    window.wait(lambda: window.genre_playlists and not window.count_processes and window.tracks)
    assert window.place == "followed" and window.stack.currentWidget() is window.table
    assert heading(window).startswith("Mix 0 | 3 tracks")
