"""Playlists and genres as sleeves (issues/23-playlist-sleeves.md): the grid, Follow on a sleeve,
the genre buttons, what an empty grid says, keys, the scroll position kept."""

import json
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QContextMenuEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from test_app import calls, heading, window  # noqa: F401 (fixture)
from ytcrate import app as app_module
from ytcrate import sleeves, yt


def settle(times=10):
    for _ in range(times):
        QApplication.instance().processEvents()


def click(grid, row, part=sleeves.SLEEVE):
    """A left click on a sleeve's cover, or on its button."""
    rect = grid.visualItemRect(grid.item(row))
    if part == sleeves.BUTTON:
        point = grid.button_rect(rect, grid.followed_of(grid.item(row).data(sleeves.PLAYLIST))).center()
    else:
        point = rect.topLeft() + QPoint(rect.width() // 2, rect.width() // 2)
    viewport, at = grid.viewport(), QPointF(point)
    for kind, buttons in ((QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton),
                          (QEvent.Type.MouseButtonRelease, Qt.MouseButton.NoButton)):
        QApplication.sendEvent(viewport, QMouseEvent(kind, at, viewport.mapToGlobal(at), Qt.MouseButton.LeftButton,
                                                     buttons, Qt.KeyboardModifier.NoModifier))


def genre(window, name="House"):
    window.show()
    window.open_genre(name)
    window.wait(lambda: window.genre_process is None and not window.count_processes)
    settle()


def rows_of(grid) -> list[int]:
    """How many sleeves each row of the grid has."""
    tops = [grid.visualItemRect(grid.item(row)).top() for row in range(grid.count())]
    return [tops.count(top) for top in dict.fromkeys(tops)]


def test_as_many_columns_as_fit_each_at_least_220_px(window):
    genre(window)
    grid = window.results
    for width in (1440, 1200, 900, 800):
        window.resize(width, 900)
        settle()
        columns = grid.columns()
        assert grid.sleeve_width >= sleeves.MIN_WIDTH
        assert (grid.sleeve_width + sleeves.GAP) * (columns + 1) > grid.room()  # one more would not fit
        assert rows_of(grid)[0] == columns
        last = grid.visualItemRect(grid.item(columns - 1))
        assert last.right() < grid.viewport().width() and last.width() == grid.sleeve_width
        assert grid.visualItemRect(grid.item(0)).height() > grid.sleeve_width  # cover, text, button
    assert columns == 3  # 800 px


def test_a_sleeve_says_title_channel_and_count(window):
    genre(window)
    grid = window.results
    assert grid.item(0).text() == "Mix 0" and grid.line(0) == "Curator, 5 tracks"
    assert grid.line(24) == "Curator, ? tracks"  # PLbroken: not found
    assert grid.item(0).data(Qt.ItemDataRole.AccessibleDescriptionRole) == "Curator, 5 tracks"
    assert window.sleeve_line(yt.Playlist("New", "https://www.youtube.com/playlist?list=PLnew")) == "… tracks"
    window.counts["PLone"] = 1
    assert window.sleeve_line(yt.Playlist("One", "https://www.youtube.com/playlist?list=PLone", "Me")) == "Me, 1 track"


def test_following_from_a_sleeve_shows_in_followed_at_once(window):
    genre(window)
    grid = window.results
    click(grid, 2, sleeves.BUTTON)
    assert window.stack.currentWidget() is window.genre_page  # the button does not open it
    assert [p.title for p in window.followed.playlists()] == ["Mix 2"]
    assert grid.followed_of(window.genre_playlists[2]) and not grid.followed_of(window.genre_playlists[1])
    assert window.statusBar().currentMessage() == "Following Mix 2"
    window.show_tab("followed")
    settle()
    assert heading(window) == "Followed | 1 playlist from other channels"
    window.wait(lambda: not window.count_processes)
    assert window.followed.line(0) == "Curator, 5 tracks"
    click(window.followed, 0, sleeves.BUTTON)  # "Following": unfollows, the files stay
    assert window.followed.count() == 0 and window.followed_playlists() == []
    assert not grid.followed_of(window.genre_playlists[2])
    assert heading(window) == "Followed | No playlists yet"
    assert window.followed.note == app_module.NO_FOLLOWED


def test_a_click_or_return_opens_and_back_keeps_the_scroll_position(window):
    window.resize(1100, 800)
    genre(window)
    grid = window.results
    grid.verticalScrollBar().setValue(700)
    row = next(r for r in range(grid.count()) if grid.visualItemRect(grid.item(r)).top() > 0)
    click(grid, row)
    assert window.stack.currentWidget() is window.table and heading(window) == f"Mix {row} | Loading …"
    window.wait(lambda: window.tracks)
    window.back.click()
    assert window.stack.currentWidget() is window.genre_page and grid.verticalScrollBar().value() == 700

    grid.setFocus()
    grid.setCurrentRow(0)
    QTest.keyClick(grid, Qt.Key.Key_Right)
    assert grid.currentRow() == 1
    QTest.keyClick(grid, Qt.Key.Key_Down)
    assert grid.currentRow() == 1 + grid.columns()
    QTest.keyClick(grid, Qt.Key.Key_Return)
    assert heading(window) == f"Mix {1 + grid.columns()} | Loading …"
    window.wait(lambda: window.tracks)
    window.table.setFocus()
    QTest.keyClick(window.table, Qt.Key.Key_Left, Qt.KeyboardModifier.AltModifier)  # back by keyboard
    assert window.stack.currentWidget() is window.genre_page
    assert window.focusWidget() is grid and grid.currentRow() == 1 + grid.columns()


def test_the_genre_buttons_mark_the_chosen_one(window):
    window.show_tab("genres")
    assert window.genres.isVisibleTo(window) and heading(window) == "Genres | Pick a genre"
    assert window.results.note == app_module.PICK_GENRE
    buttons = window.genre_buttons
    assert list(buttons) == yt.GENRES and buttons["Drum & Bass"].text() == "Drum && Bass"
    buttons["Deep House"].click()
    assert [name for name, b in buttons.items() if b.isChecked()] == ["Deep House"]
    assert heading(window) == "Deep House | Looking for playlists …" and window.title.colour == "honey"
    window.wait(lambda: window.genre_process is None)
    window.extra_field.setText("2026")
    QTest.keyClick(window.extra_field, Qt.Key.Key_Return)  # the same genre with the extra words
    assert heading(window) == "Deep House 2026 | Looking for playlists …"
    window.genre_field.setText("Balearic")
    QTest.keyClick(window.genre_field, Qt.Key.Key_Return)
    assert not any(b.isChecked() for b in buttons.values()) and window.genre_heading == "Balearic 2026"
    window.genre_field.setText("techno")  # a known one, typed: its button
    QTest.keyClick(window.genre_field, Qt.Key.Key_Return)
    assert [name for name, b in buttons.items() if b.isChecked()] == ["Techno"]
    window.show_tab("followed")
    assert not window.genres.isVisibleTo(window)
    window.show_tab("genres", focus=True)
    assert window.focusWidget() is buttons["Techno"]


def test_loading_nothing_found_and_an_error_say_so_in_the_grid(window):
    window.open_genre("Nothing")
    assert window.results.count() == 0 and window.results.note == "Looking for playlists …"
    window.wait(lambda: window.genre_process is None)
    assert window.results.note == "No playlists found" and not window.results.note_error
    assert heading(window) == "Nothing | No playlists found"
    window.open_genre("Broken")
    window.wait(lambda: window.genre_process is None)
    assert window.results.note_error and "429" in window.results.note
    window.show()
    settle()
    image = window.results.viewport().grab().toImage()  # the note is painted
    middle = image.height() // 2
    assert any(image.pixelColor(x, y) != image.pixelColor(0, 0)
               for x in range(0, image.width(), 2) for y in range(middle - 12, middle + 12, 2))

    window.set_channel("@Someone")
    assert window.own_list.note == "Loading your playlists …"
    window.wait(lambda: window.playlists_process is None)
    assert window.own_list.note == ""


def test_my_playlists_and_followed_get_their_counts_when_they_show(window, tmp_path):
    window.set_channel("@Someone")
    window.wait(lambda: window.playlists_process is None)
    counted = lambda: [args[args.index("--") + 1:] for args in calls(tmp_path) if "-O" in args]  # noqa: E731
    assert counted() == [] and window.own_list.line(0) == "… tracks"  # not shown yet
    window.show_tab("playlists")
    window.wait(lambda: not window.count_processes)
    assert sorted(sum(counted(), [])) == [p.url for p in window.own_list.playlists()]
    assert [window.own_list.line(row) for row in range(2)] == ["10 tracks", "10 tracks"]  # PLSomeone1
    window.show_tab("crates")
    window.show_tab("playlists")  # known: not asked again
    assert len(counted()) == 2 and not window.count_processes

    window.settings.setValue("followed", json.dumps(
        [{"url": "https://www.youtube.com/playlist?list=PLsaved", "title": "Saved", "channel": "Curator"}]))
    window.show_followed()
    assert window.followed.line(0) == "Curator, … tracks"
    window.show_tab("followed")
    window.wait(lambda: not window.count_processes)
    assert window.followed.line(0) == "Curator, 7 tracks"


def test_right_click_on_a_sleeve_gives_its_menu(window):
    genre(window)
    grid = window.results
    wanted = []
    grid.menu_wanted = lambda playlist, point: wanted.append(playlist)
    point = grid.visualItemRect(grid.item(1)).center()
    QApplication.sendEvent(grid.viewport(), QContextMenuEvent(
        QContextMenuEvent.Reason.Mouse, point, grid.viewport().mapToGlobal(point)))
    grid.setCurrentRow(3)
    QApplication.sendEvent(grid.viewport(), QContextMenuEvent(
        QContextMenuEvent.Reason.Keyboard, QPoint(), grid.viewport().mapToGlobal(QPoint())))  # the menu key
    assert wanted == [window.genre_playlists[1], window.genre_playlists[3]]

    texts = lambda menu: [action.text() for action in menu.actions()]  # noqa: E731
    assert texts(window.playlist_menu_for(window.genre_playlists[1])) == ["Follow", "Open on YouTube"]
    window.follow(window.genre_playlists[1])
    assert texts(window.playlist_menu_for(window.genre_playlists[1])) == ["Unfollow", "Open on YouTube"]
    assert texts(window.own_menu_for(None)) == ["My YouTube channel…"]


def test_the_same_playlists_again_keep_the_scroll_position(window):
    window.resize(1100, 800)
    genre(window)
    for n in range(12):
        window.follow(window.genre_playlists[n])
    window.show_tab("followed")
    settle()
    bar = window.followed.verticalScrollBar()
    bar.setValue(300)
    window.show_followed()  # a title or picture saved again
    assert bar.value() == 300 and window.followed.count() == 12
