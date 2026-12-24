"""Search results and empty crates (issues/26-search-empty.md, design/search.png and empty-crate.png)."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QMenu

from test_app import heading, press, tracks, window  # noqa: F401 (fixture)
from ytcrate import app as app_module
from ytcrate import emptycrate, shelf, titleblock, tracklist, yt
from ytcrate.tracklist import ADD, BPM, GENRE, KEY, NUMBER


def settle(times=10):
    for _ in range(times):
        QApplication.instance().processEvents()


def search(window, words):
    window.search.setText(words)
    window.run_search()


def shown_columns(table):
    return [c for c in range(table.columnCount()) if not table.isColumnHidden(c)]


def test_search_results_look_like_the_picture(window):
    window.new_crate("Set", tracks=tracks(2))
    window.show_tab("crates")
    search(window, "slow ferry")
    assert heading(window) == "slow ferry | Loading …"
    assert window.table.note.text() == "Searching YouTube for “slow ferry” …"
    window.wait(lambda: window.tracks)
    assert heading(window) == "slow ferry | 5 tracks found on YouTube"
    assert window.title.colour == titleblock.CREAM and window.place is None
    assert not any(button.isChecked() for button in window.tab_buttons.values())
    assert window.search.text() == "slow ferry" and window.search.property("shown") is True  # honey border
    table = window.table
    assert table.rowHeight(0) == tracklist.FOUND_ROW_HEIGHT == 48
    assert shown_columns(table) == [tracklist.TITLE, tracklist.CHANNEL, tracklist.LENGTH, tracklist.STATUS, ADD]
    assert table.item(0, ADD).data(tracklist.KIND) == tracklist.ADD_KIND and not window.table.note.text()
    assert not window.find_button.isVisibleTo(window)  # the panel has it, not the title block

    # another place: the field keeps the words, without the border; the crate has every column again
    window.show_tab("crates")
    window.open_crate("Set")
    assert window.search.text() == "slow ferry" and window.search.property("shown") is False
    assert table.rowHeight(0) == tracklist.ROW_HEIGHT
    assert NUMBER in shown_columns(table) and BPM in shown_columns(table) and ADD not in shown_columns(table)


def test_a_track_radio_looks_the_same(window):
    seed = yt.Track("VXGynIEVjfo", "Love", "Laurent")
    window.open_radio(seed)
    assert window.table.note.text() == "Finding tracks like “Love” …"
    window.wait(lambda: window.tracks)
    assert heading(window) == "Similar to Love | 25 tracks found on YouTube"
    assert window.title.colour == titleblock.CREAM and window.table.rowHeight(0) == 48
    assert not {NUMBER, BPM, KEY, GENRE} & set(shown_columns(window.table))


def test_a_search_result_goes_into_a_new_crate_without_a_right_click(window):
    window.resize(1440, 900)
    window.show()
    window.new_crate("Friday")
    search(window, "slow ferry")
    window.wait(lambda: window.tracks)
    settle()
    # the button opens the menu of the crates, without selecting the row or starting a drag
    assert press(window, 2, ADD) == 0
    menu = QApplication.activePopupWidget()
    assert isinstance(menu, QMenu) and [a.text() for a in menu.actions() if a.text()] == ["Friday", "New crate…"]
    menu.close()
    assert window.table.rows() == []

    window._ask_name = lambda *_: "Sunday set"
    new = next(a for a in window.add_menu_for(2).actions() if a.text() == "New crate…")
    new.trigger()
    assert [t.title for t in window.crates["Sunday set"].tracks] == ["Found 2"]
    assert window.place is None and len(window.tracks) == 5  # the search stays
    # into a crate there already; with several rows selected, the clicked one among them takes them all
    window.table.selectRow(0)
    window.table.selectionModel().select(window.table.model().index(4, 0), window.table.selectionModel().SelectionFlag.Select
                                         | window.table.selectionModel().SelectionFlag.Rows)
    next(a for a in window.add_menu_for(4).actions() if a.text() == "Friday").trigger()
    assert [t.title for t in window.crates["Friday"].tracks] == ["Found 0", "Found 4"]
    next(a for a in window.add_menu_for(3).actions() if a.text() == "Friday").trigger()  # not selected: itself
    assert [t.title for t in window.crates["Friday"].tracks] == ["Found 0", "Found 4", "Found 3"]


def test_searching_nothing_found_and_errors_are_said_in_the_list(window, tmp_path):
    search(window, "Nothing at all")
    window.wait(lambda: window.listing is None)
    assert window.tracks == [] and heading(window) == "Nothing at all | No tracks found"
    assert window.table.note.text() == "Nothing found on YouTube for “Nothing at all”. Other words may find something."
    assert not window.table.note.error and not window.table.note.again.isVisibleTo(window.table.note)

    search(window, "Broken again")
    window.wait(lambda: window.listing is None)
    assert heading(window) == "Broken again | Could not load the tracks"
    assert "429" in window.table.note.text() and window.table.note.error
    assert window.table.note.again.isVisibleTo(window.table.note)
    window.table.note.again.click()  # the same search once more
    assert heading(window) == "Broken again | Loading …" and window.search.property("shown") is True
    window.wait(lambda: window.listing is None)
    searches = [c for c in __import__("test_app").calls(tmp_path) if c[-1].startswith("ytsearch")]
    assert [c[-1] for c in searches][-2:] == [f"ytsearch{yt.SEARCH_RESULTS}:Broken again"] * 2

    # tracks found: the note goes
    search(window, "deep house")
    window.wait(lambda: window.tracks)
    assert window.table.note.text() == ""


def drop(widget, data):
    point = QPointF(widget.rect().center())
    enter = QDragEnterEvent(point.toPoint(), Qt.DropAction.CopyAction, data,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    widget.dragEnterEvent(enter)
    accepted = enter.isAccepted()
    event = QDropEvent(point, Qt.DropAction.CopyAction, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    widget.dropEvent(event)
    settle()
    return accepted and event.isAccepted()


def test_an_empty_crate_takes_dropped_tracks_in_order(window):
    from PySide6.QtCore import QMimeData
    window.show_tracks(tracks(4))
    rows = window.table.mimeData([window.table.item(r, 1) for r in (3, 0, 2)])  # rows go in list order
    window.new_crate("Sunday set", open_it=True)
    empty = window.empty_crate
    assert window.stack.currentWidget() is empty and empty.mode == emptycrate.EMPTY
    assert heading(window) == "Sunday set | No tracks yet"
    assert empty.heading.text() == "Drop tracks here" and empty.record.label_colour == "#ffffff"
    assert [empty.main.text(), empty.second.text()] == ["Browse genres", app_module.SET_CHANNEL]  # no channel
    assert not window.track_panel.isVisibleTo(window) and not window.missing.isVisibleTo(window)
    item = window.shelf.item_of("Sunday set")
    assert item.data(shelf.COUNT) == 0 and shelf.count_text(0) == "Empty"
    assert window.covers.icon(window.crates["Sunday set"], 32) is not None  # a plain cream sleeve (test_covers)

    assert not drop(empty, QMimeData())  # nothing that is a track
    assert drop(empty, rows)
    assert [t.title for t in window.crates["Sunday set"].tracks] == ["Track 1", "Track 3", "Track 4"]
    assert window.stack.currentWidget() is window.table and heading(window).startswith("Sunday set | 3 tracks")

    # emptied again: the area is back; with a channel the second button opens My playlists
    window.table.selectAll()
    window.remove_from_crate()
    assert window.stack.currentWidget() is empty
    window.set_channel("@someone")
    assert empty.second.text() == "Open my playlists"
    empty.second.click()
    assert window.place == "playlists"
    window.open_crate("Sunday set")
    empty.main.click()
    assert window.place == "genres" and window.stack.currentWidget() is window.genre_page


def test_set_your_channel_from_an_empty_crate(window, monkeypatch):
    window.new_crate("Sunday set", open_it=True)
    asked = []
    monkeypatch.setattr(window, "ask_channel", lambda *a: asked.append(a))
    window.empty_crate.second.click()
    assert asked == [()]


def test_no_crates_at_all(window, monkeypatch):
    window.show_tracks(tracks(2))
    rows = window.table.mimeData([window.table.item(r, 1) for r in (0, 1)])
    window.show_tab("crates")
    empty = window.empty_crate
    assert window.stack.currentWidget() is empty and empty.mode == emptycrate.FIRST
    assert heading(window) == "Crates | No crates yet" and empty.heading.text() == "Your first crate"
    assert [empty.main.text(), empty.second.text()] == ["New crate", "Browse genres"]
    window._ask_name = lambda *_: "First"
    assert drop(empty, rows)  # a new crate with them, opened
    assert window.crate is window.crates["First"] and [t.title for t in window.crate.tracks] == ["Track 1", "Track 2"]

    window.open_name = ""  # crates, none open
    window.show_tab("crates")
    assert empty.mode == emptycrate.PICK and heading(window) == "Crates | Pick a crate on the shelf"
    window._ask_name = lambda *_: "Second"
    empty.main.click()  # New crate
    assert window.crate is window.crates["Second"] and window.stack.currentWidget() is empty
    assert empty.mode == emptycrate.EMPTY


def test_the_empty_area_in_a_small_window(window):
    window.new_crate("Sunday set", open_it=True)
    window.resize(*app_module.MIN_SIZE)
    window.show()
    settle()
    assert window.empty_crate.record.width() == emptycrate.COMPACT_RECORD_SIDE
    for widget in (window.empty_crate.main, window.empty_crate.second, window.empty_crate.text):
        corner = widget.mapTo(window.empty_crate, QPoint(widget.width(), widget.height()))
        assert window.empty_crate.rect().contains(corner)  # nothing cut off
    window.resize(1440, 1000)
    settle()
    assert window.empty_crate.record.width() == emptycrate.RECORD_SIDE
