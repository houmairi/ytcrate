"""How the set moves (issues/25-set-dial.md): the dial above a crate's tracks."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from test_app import make_window, tracks, window  # noqa: F401 (fixture)
from test_setline import FRIDAY
from ytcrate import setline


def strip(window):
    return window.set_strip


def dial(window):
    return window.set_strip.dial


def friday(window, values=FRIDAY, name="Friday warm-up"):
    rows = tracks(len(values))
    for track, value in zip(rows, values):
        if value:
            window.index.set_analysed(track.id, *value)
    window.resize(1440, 1000)
    window.show()
    return window.new_crate(name, tracks=rows, open_it=True)


def click(widget, point: QPointF):
    left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
    for kind, buttons in ((QEvent.Type.MouseButtonPress, left), (QEvent.Type.MouseButtonRelease, none)):
        event = QMouseEvent(kind, point, widget.mapToGlobal(point), left, buttons, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(widget, event)


def test_the_design_crate(window):
    friday(window)
    window.table.selectRow(4)
    assert strip(window).isVisibleTo(window)
    assert strip(window).summary.text() == "4 changes to check, 1 track without BPM and key"
    assert [p.code for p in dial(window).points][4] == "9A" and dial(window).points[10].code == "?"
    assert dial(window).scale == setline.Scale(120, 126, 2)
    assert dial(window).selected == 4
    assert dial(window).colours(4)[0] == "#b5532a"  # rust
    assert {r for r in range(12) if dial(window).colours(r)[0] == "#1f1510"} == {0, 3, 5, 6, 7, 11}
    xs = dial(window).xs
    assert all(b - a == setline.MAX_GAP for a, b in zip(xs, xs[1:]))
    left, right = dial(window).span()  # in the middle of the strip
    assert abs((left - setline.LABELS) - (dial(window).width() - right)) <= 1


def test_only_in_crates_from_two_tracks_with_bpm(window):
    crate = friday(window, [(124, "Am"), None, (None, "Em")], name="Few")
    assert not strip(window).isVisibleTo(window)
    window.index.set_analysed(crate.tracks[1].id, 125, "Em")  # new BPM and key: on at once
    window.refresh()
    assert strip(window).isVisibleTo(window)
    assert [p.code for p in dial(window).points] == ["8A", "9A", "?"]
    window._load_tracks("https://www.youtube.com/playlist?list=PLx", "List", None)
    window.show_tracks(crate.tracks)  # the same tracks from a playlist: no set order
    assert window.crate is None and not strip(window).isVisibleTo(window)
    window.show_tab("followed")
    assert not strip(window).isVisibleTo(window)


def test_a_click_on_a_dot_selects_its_track(window):
    friday(window)
    window.table.selectRow(0)
    click(dial(window), dial(window).centre(7))
    assert window.table.rows() == [7] and dial(window).selected == 7
    assert window.track_panel.view.code == "9A"
    click(dial(window), QPointF(dial(window).centre(7).x(), 4))  # beside the dots: nothing
    assert window.table.rows() == [7]


def test_lines_say_why(window):
    friday(window)
    d = dial(window)

    def between(row):
        return (d.centre(row) + d.centre(row + 1)) / 2

    assert d.tooltip_at(between(5)) == "9B to 10A: keys do not fit"
    assert d.tooltip_at(between(0)) == "8A to 8B: they mix"
    assert d.tooltip_at(between(9)) == "BPM and key of both are needed to tell"
    assert d.tooltip_at(d.centre(4)) == "Track 5: 122 BPM, 9A"
    assert d.tooltip_at(d.centre(10)) == "Track 11: BPM not known, key not known"
    assert d.tooltip_at(QPointF(d.centre(0).x(), 2)) == ""


def test_follows_reordering_adding_and_removing(window):
    crate = friday(window)
    window.table.selectRow(0)
    window.move_in_crate([0], 12)  # as a drag in the list does
    assert [p.code for p in dial(window).points][-1] == "8A" and dial(window).selected == 11
    window.add_to_crate(crate.name, tracks(14)[12:])
    assert len(dial(window).points) == 14
    window.table.selectRow(13)
    window.remove_from_crate()
    assert len(dial(window).points) == 13
    assert len(dial(window).lines) == 12


def test_a_long_set_scrolls_and_keeps_the_needle_in_view(window):
    values = [(120 + i % 7, "Am") for i in range(100)]
    friday(window, values, name="Long")
    d = dial(window)
    assert d.xs[1] - d.xs[0] == setline.MIN_GAP
    assert d.scroll.isVisibleTo(window) and d.scroll.maximum() > 0
    window.table.selectRow(90)
    assert 0 < d.x_of(90) < d.width()
    window.table.selectRow(2)
    assert d.scroll.value() == 0 and 0 < d.x_of(2) < d.width()


def test_two_tracks(window):
    friday(window, [(124, "Am"), (126, "Am")], name="Two")
    d = dial(window)
    assert strip(window).summary.text() == "Everything mixes"
    assert d.xs[1] - d.xs[0] == setline.MAX_GAP and not d.scroll.isVisibleTo(window)
    assert 0 < d.x_of(0) < d.x_of(1) < d.width()


def test_the_heading_folds_it_and_that_is_kept(window, tmp_path):
    friday(window)
    assert dial(window).isVisibleTo(window)
    strip(window).heading.click()
    assert not dial(window).isVisibleTo(window) and strip(window).summary.isVisibleTo(window)
    assert "folded" in strip(window).heading.accessibleName()
    window.close()
    again = make_window(QApplication.instance(), tmp_path)
    again.resize(1440, 1000)
    again.show()
    try:
        assert again.crate is not None and strip(again).isVisibleTo(again)
        assert not dial(again).isVisibleTo(again)
        strip(again).heading.click()
        assert dial(again).isVisibleTo(again)
    finally:
        again.close()


def test_folded_in_a_low_window(window):
    friday(window)
    window.resize(1000, 650)
    assert not dial(window).isVisibleTo(window)
    strip(window).heading.click()  # opened there by hand
    assert dial(window).isVisibleTo(window)
    window.resize(1440, 1000)
    assert dial(window).isVisibleTo(window)
    assert not window.settings.value("dial_folded", False, type=bool)


def test_keys_left_and_right_pick_neighbours(window):
    from PySide6.QtTest import QTest
    friday(window)
    window.table.selectRow(4)
    QTest.keyClick(dial(window), Qt.Key.Key_Right)
    assert window.table.rows() == [5]
    QTest.keyClick(dial(window), Qt.Key.Key_Left)
    QTest.keyClick(dial(window), Qt.Key.Key_Left)
    assert window.table.rows() == [3]


def test_half_tempo_track_stands_with_the_set(window):
    friday(window, [(126, "Am"), (63, "Am"), (125, "Em")], name="Half")
    d = dial(window)
    assert [p.bpm for p in d.points] == [126, 126, 125]
    assert d.tooltip_at(d.centre(1)) == "Track 2: 63 BPM, 8A (on the dial at 126, double its tempo)"
    assert strip(window).summary.text() == "Everything mixes"


def test_drawn(window):
    friday(window)
    window.table.selectRow(4)
    picture = dial(window).grab().toImage()
    needle = picture.pixelColor(QPoint(round(dial(window).x_of(4)), 2))
    assert needle.name() == "#b5532a"
    corner = picture.pixelColor(QPoint(dial(window).width() // 2, dial(window).height() // 2 + 30))
    assert corner.name() != "#000000"
