"""The numbers behind "How the set moves" (issues/25-set-dial.md): scale, lines, reasons."""

import pytest

from ytcrate import setline
from ytcrate.setline import CLASH, FITS, UNKNOWN

# The crate of design/crate.png: 12 tracks, the 11th without BPM and key
FRIDAY = [
    (120, "Am"), (121, "C"), (121, "Dm"), (122, "Am"), (122, "Em"), (123, "G"),
    (123, "Bm"), (124, "Em"), (124, "D"), (125, "F#m"), None, (126, "Bm"),
]


def test_the_design_crate():
    assert setline.scale([h for h, _ in setline.heights(FRIDAY)]) == setline.Scale(120, 126, 2)
    assert [p.code for p in setline.points(FRIDAY)] == [
        "8A", "8B", "7A", "8A", "9A", "9B", "10A", "9A", "10B", "11A", "?", "10A"]
    assert [x.kind for x in setline.lines(FRIDAY)] == [
        FITS, CLASH, FITS, FITS, FITS, CLASH, FITS, CLASH, CLASH, UNKNOWN, UNKNOWN]
    assert setline.summary(FRIDAY) == "4 changes to check, 1 track without BPM and key"
    assert setline.points(FRIDAY)[10].bpm == 125.5  # between its neighbours
    assert setline.mixes_with(FRIDAY, 4) == {0, 3, 5, 6, 7, 11}  # the dark dots around 9A


@pytest.mark.parametrize("bpms, expected", [
    ([120, 126], (120, 126, 2)),
    ([120, 121], (120, 121, 1)),
    ([124, 124], (124, 125, 1)),  # at least one step
    ([118.5, 121.2], (118, 122, 1)),
    ([118, 131], (115, 135, 5)),
    ([100, 128], (100, 130, 10)),
    ([90, 174], (50, 200, 50)),  # very wide: past 10
])
def test_scale_steps(bpms, expected):
    scale = setline.scale(bpms)
    assert (scale.low, scale.high, scale.step) == expected
    assert scale.step in setline.STEPS
    assert len(scale.lines()) - 1 <= setline.MAX_GAPS
    assert scale.low <= min(bpms) and scale.high >= max(bpms)


def test_scale_heights():
    scale = setline.Scale(120, 126, 2)
    assert scale.lines() == [120, 122, 124, 126]
    assert scale.y(120, 23, 74) == 74 and scale.y(126, 23, 74) == 23 and scale.y(123, 23, 74) == 48.5


def test_three_kinds_of_lines_and_their_reasons():
    assert setline.line((124, "Am"), (126, "Em")) == setline.Line(FITS)
    assert setline.line((122, "G"), (122, "Bm")) == setline.Line(CLASH, "9B to 10A: keys do not fit")
    assert setline.line((112, "Am"), (124, "Am")) == setline.Line(CLASH, "tempo 11 % apart")
    assert setline.line((112, "G"), (124, "Bm")).reason == "9B to 10A: keys do not fit, tempo 11 % apart"
    for a, b in [((124, "Am"), None), ((124, "Am"), (None, "Am")), ((124, ""), (124, "Am"))]:
        assert setline.line(a, b).kind == UNKNOWN
        assert setline.line(b, a).kind == UNKNOWN


def test_tracks_without_data():
    values = [(None, "Am"), (124, "Am"), (124, ""), None, (128, "Am"), None]
    points = setline.points(values)
    assert [p.code for p in points] == ["?", "8A", "?", "?", "8A", "?"]
    assert [p.known for p in points] == [False, True, False, False, True, False]
    assert [p.bpm for p in points] == [124, 124, 124, 126, 128, 128]  # one side: as that one
    assert setline.summary(values) == "4 tracks without BPM or key"
    assert setline.summary([None, (124, "Am"), (124, "Am"), None]) == "2 tracks without BPM and key"
    assert setline.mixes_with(values, 0) == set() and setline.mixes_with(values, None) == set()
    assert setline.summary([(124, "Am"), (125, "Em")]) == "Everything mixes"
    assert setline.summary([(124, "Am"), (125, "G")]) == "1 change to check"


def test_shows_from_two_tracks_with_bpm():
    assert not setline.shows([])
    assert not setline.shows([(124, "Am"), None, (None, "Am")])
    assert setline.shows([(124, "Am"), (124, "")])


def test_half_and_double_tempo():
    values = [(126, "Am"), (63, "Am"), (125, "Em"), (250, "Am"), (128, "Am")]
    points = setline.points(values)
    assert [p.bpm for p in points] == [126, 126, 125, 125, 128]  # where they are played
    assert [p.played for p in points] == [None, 63, None, 250, None]
    assert [x.kind for x in setline.lines(values)] == [FITS, FITS, FITS, FITS]
    assert setline.scale([p.bpm for p in points]) == setline.Scale(125, 128, 1)
    # A set that really goes from 90 to 170 keeps its tempos
    wide = [(90, "Am"), (120, "Am"), (170, "Am")]
    assert [p.bpm for p in setline.points(wide)] == [90, 120, 170]
    assert setline.line((120, "Am"), (170, "Am")).reason == "tempo 29 % apart"  # 170 is double 85


def test_positions():
    xs, width = setline.positions(12, 1000)  # the design: 80 apart, its 966 px in the middle
    assert xs[0] == 17 + 60 and xs[1] - xs[0] == 80 and width == 1000
    xs, width = setline.positions(2, 900)  # centred, at most MAX_GAP apart
    assert xs[1] - xs[0] == setline.MAX_GAP
    left, right = xs[0] - setline.EDGE - setline.LABELS, 900 - (xs[1] + setline.EDGE)
    assert left == right and width == 900
    xs, width = setline.positions(100, 900)  # too many: MIN_GAP apart, wider than the room
    assert xs[0] == setline.LABELS + setline.EDGE and xs[1] - xs[0] == setline.MIN_GAP
    assert width == xs[-1] + setline.EDGE > 900
    assert setline.positions(1, 300) == ([150 + setline.LABELS / 2], 300)
