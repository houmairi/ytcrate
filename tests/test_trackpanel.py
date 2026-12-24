"""The track panel of issues/24-track-panel.md: the selected track as a record, its buttons and
what mixes with it."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from test_analyse import save, song
from test_app import mix_list, press, shown, tracks, window  # noqa: F401 (fixture)
from ytcrate import app as app_module
from ytcrate import trackpanel, yt


def panel(window):
    return window.track_panel


def mix_rows(window):
    return panel(window).mixes.rows()


def test_nothing_selected_shows_a_blank_record(window):
    mix_list(window)
    assert panel(window).view is None and panel(window).record.texts is None
    assert panel(window).hint.text() == "Select a track" and panel(window).hint.isVisibleTo(window)
    assert not any(b.isVisibleTo(window) for b in panel(window).buttons.values())
    assert "blank" in panel(window).record.accessibleDescription()


def test_panel_follows_the_selection_by_mouse_and_keyboard(window):
    window.resize(1300, 900)
    window.show()
    mix_list(window)  # 124 Am, 126 C, 124 F#, 62 Em, -, 140 Am
    press(window, 0, app_module.TITLE)
    view = panel(window).view
    assert (view.title, view.code, view.bpm) == ("Track 1", "8A", "124 BPM")
    assert panel(window).record.texts == ("8A", "124 BPM", "")
    assert not panel(window).hint.isVisibleTo(window)
    QTest.keyClick(window.table, Qt.Key.Key_Down)
    assert panel(window).view.title == "Track 2" and panel(window).view.code == "8B"
    # Several selected: the last one clicked
    QTest.keyClick(window.table, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    QTest.keyRelease(window.table, Qt.Key.Key_Shift)  # else Qt keeps Shift held for the next tests
    assert QApplication.keyboardModifiers() == Qt.KeyboardModifier.NoModifier
    assert window.table.rows() == [1, 2] and panel(window).view.title == "Track 3"
    window.table.clearSelection()
    assert panel(window).view is None


def test_mixes_are_the_tracks_the_filter_shows(window):
    rows = mix_list(window)
    window.table.selectRow(0)
    assert mix_rows(window) == [1, 3]  # in list order, without itself
    assert [panel(window).mixes.item(i).text() for i in range(2)] == ["Track 2, 126 BPM, 8B", "Track 4, 62 BPM, 9A"]
    assert panel(window).left_out.text() == "1 track without BPM or key left out"
    for row in (0, 1, 2, 3, 5):
        window.table.selectRow(row)
        expected = mix_rows(window)
        window.show_mixes(rows[row])
        assert shown(window) == sorted([row, *expected])
        window.show_all()
    window.table.selectRow(5)  # 140 BPM: nothing fits
    assert mix_rows(window) == [] and panel(window).no_mixes.isVisibleTo(window)
    assert panel(window).mixes_heading.isVisibleTo(window)


def test_a_mix_picked_in_the_panel_is_selected_in_the_list(window):
    window.resize(1300, 900)
    window.show()
    rows = mix_list(window)
    window.table.selectRow(0)
    mixes = panel(window).mixes
    QTest.mouseClick(mixes.viewport(), Qt.MouseButton.LeftButton, pos=mixes.visualItemRect(mixes.item(1)).center())
    assert window.table.rows() == [3] and panel(window).view.title == "Track 4"
    # By keyboard, and past a filter that hides the row: the filter ends
    window.table.selectRow(0)
    window.show_mixes(rows[5])  # only row 5 shows
    mixes.setFocus()
    mixes.setCurrentRow(0)
    QTest.keyClick(mixes, Qt.Key.Key_Return)
    assert window.mix_seed is None and window.table.rows() == [1] and not window.table.isRowHidden(1)


def test_without_bpm_and_key_it_says_why_and_finds_them(window, tmp_path, monkeypatch):
    window.resize(1300, 900)
    window.show()
    mix_list(window)
    window.table.selectRow(4)
    view = panel(window).view
    assert (view.code, view.bpm, view.mixes) == ("?", "BPM ?", None)
    assert view.actions == (trackpanel.DOWNLOAD, trackpanel.FIND, trackpanel.SIMILAR, trackpanel.ADD, trackpanel.YOUTUBE)
    assert "Once BPM and key are known" in panel(window).why.text() and panel(window).why.isVisibleTo(window)
    assert not panel(window).mixes_heading.isVisibleTo(window)
    assert panel(window).record.accessibleDescription() == "Key not known, BPM not known, length not known"
    assert panel(window).buttons[trackpanel.DOWNLOAD].property("kind") == "main"

    audio = save(tmp_path / "audio.wav", song(124, [57, 60, 64, 69], seconds=20))
    monkeypatch.setenv("FAKE_AUDIO", str(audio))
    panel(window).buttons[trackpanel.FIND].click()
    assert "being found" in panel(window).why.text() and trackpanel.FIND not in panel(window).view.actions
    window.wait(lambda: not window.to_analyse)
    view = panel(window).view
    assert (view.code, view.bpm) == ("8A", "124 BPM") and not panel(window).why.isVisibleTo(window)
    assert panel(window).record.accessibleDescription() == "Key 8A (Am), 124 BPM, length not known"
    assert mix_rows(window) == [0, 1, 3]  # 124 Am: what fits row 0, and row 0

    # A download that ends: the file's buttons show, Download goes
    panel(window).buttons[trackpanel.DOWNLOAD].click()
    assert trackpanel.DOWNLOAD not in panel(window).view.actions  # it runs
    window.wait()
    actions = panel(window).view.actions
    assert trackpanel.GENRE in actions and trackpanel.TAGS in actions and trackpanel.DOWNLOAD not in actions
    assert panel(window).buttons[trackpanel.TAGS].toolTip() == "Write BPM and key into file"


def test_why_for_tracks_whose_bpm_cannot_be_found(window):
    rows = [yt.Track("a" * 11, "[Private video]", playlist="p", index=1),
            yt.Track("b" * 11, "A DJ set", playlist="p", index=2, duration=3 * 60 * 60)]
    window.show_tracks(rows)
    window.table.selectRow(0)
    assert "YouTube does not show this video" in panel(window).why.text()
    assert trackpanel.DOWNLOAD not in panel(window).view.actions and trackpanel.FIND not in panel(window).view.actions
    window.table.selectRow(1)
    assert "DJ set" in panel(window).why.text()
    assert panel(window).record.accessibleDescription().endswith("180:00 long")


def test_add_to_crate_from_the_panel(window):
    rows = tracks(2)
    window.new_crate("Warm-up")
    window.new_crate("Peak")
    window.open_crate("Peak")
    window.add_to_crate("Peak", rows)
    window.open_crate("Peak")
    window.table.selectRow(1)
    menu = window.panel_crates
    menu.aboutToShow.emit()
    assert [a.text() for a in menu.actions() if not a.isSeparator()] == ["Warm-up", "New crate…"]  # not the open one
    menu.actions()[0].trigger()
    assert [t.id for t in window.crates["Warm-up"].tracks] == [rows[1].id]


def test_panel_shows_beside_tracks_and_folds_in_a_narrow_window(window):
    window.resize(1300, 900)
    window.show()
    mix_list(window)
    assert window.track_panel.isVisibleTo(window) and not window.panel_fold.isVisibleTo(window)
    window.show_tab("genres")
    assert not window.track_panel.isVisibleTo(window) and not window.panel_fold.isVisibleTo(window)
    mix_list(window)
    window.resize(1100, 900)
    assert not window.track_panel.isVisibleTo(window) and window.panel_fold.isVisibleTo(window)
    window.panel_fold.click()
    assert window.track_panel.isVisibleTo(window)
    window.panel_fold.click()
    assert not window.track_panel.isVisibleTo(window)
    window.resize(1300, 900)
    assert window.track_panel.isVisibleTo(window) and not window.panel_fold.isVisibleTo(window)

