"""The numbers behind "How the set moves" (issues/25-set-dial.md, design/crate.png): where each
track of a crate stands on the dial, the BPM lines, what lies between two tracks in a row and
what to look at. No Qt in here; ytcrate/setdial.py draws it.

A track is (BPM or None, key text) as the track list has it. Heights are in BPM: a track at half
or double the set's tempo stands where it is played (63 among 126s at 126), a track without BPM
between its neighbours."""

import math
from dataclasses import dataclass
from statistics import median

from . import mix

FITS, CLASH, UNKNOWN = "fits", "clash", "unknown"  # solid, dashed rust, dotted brown
STEPS = (1, 2, 5, 10, 20, 50)  # BPM between two lines; 20 and 50 only for very wide sets
MAX_GAPS = 4  # at most this many steps between the lowest and the highest line
MIN_GAP, MAX_GAP = 44, 80  # px between two dots
EDGE = 26  # px between the outer dots and the ends of the BPM lines
LABELS = 34  # px for the numbers left of the lines
MIN_TRACKS = 2  # tracks with BPM before the dial shows


@dataclass(frozen=True)
class Scale:
    low: int
    high: int
    step: int

    def lines(self) -> list[int]:
        return list(range(self.low, self.high + 1, self.step))

    def y(self, bpm: float, top: float, bottom: float) -> float:
        """Height of a BPM between top (high) and bottom (low), in px from the top."""
        return bottom - (bpm - self.low) / (self.high - self.low) * (bottom - top)


@dataclass(frozen=True)
class Point:
    row: int
    code: str  # Camelot code, "?" when BPM or key is missing
    bpm: float  # its height on the dial, in BPM
    known: bool  # BPM and key both known
    played: float | None = None  # its own BPM when it stands at half or double that, else None


@dataclass(frozen=True)
class Line:
    kind: str  # FITS, CLASH or UNKNOWN
    reason: str = ""  # why it does not fit, or what is missing


def has_bpm(value) -> bool:
    return bool(value and value[0])


def complete(value) -> bool:
    return has_bpm(value) and mix.camelot(value[1]) is not None


def shows(values) -> bool:
    """From MIN_TRACKS tracks with BPM on."""
    return sum(has_bpm(v) for v in values) >= MIN_TRACKS


def apart(a: float, b: float) -> float:
    """How far apart two tempos are, in %, also counting half and double."""
    return min(abs(b * f / a - 1) for f in (1, 2, 0.5)) * 100


def heights(values) -> list[tuple[float, float | None]]:
    """(height in BPM, own BPM if moved to half or double it) for each track.

    A BPM that is not within mix.TEMPO of the set's middle tempo but whose half or double is
    stands at that; a missing one between the nearest known neighbours (one side: as that one)."""
    known = [v[0] for v in values if has_bpm(v)]
    middle = median(known) if known else 120
    near = mix.TEMPO + 1e-9
    placed: list[float | None] = []
    moved: list[float | None] = []
    for value in values:
        if not has_bpm(value):
            placed.append(None)
            moved.append(None)
            continue
        bpm = float(value[0])
        height = bpm
        if abs(bpm / middle - 1) > near:
            for factor in (2, 0.5):
                if abs(bpm * factor / middle - 1) <= near:
                    height = bpm * factor
        placed.append(height)
        moved.append(bpm if height != bpm else None)
    result = []
    for i, height in enumerate(placed):
        if height is None:
            before = next(((j, placed[j]) for j in range(i - 1, -1, -1) if placed[j] is not None), None)
            after = next(((j, placed[j]) for j in range(i + 1, len(placed)) if placed[j] is not None), None)
            if before and after:
                height = before[1] + (after[1] - before[1]) * (i - before[0]) / (after[0] - before[0])
            else:
                height = (before or after or (0, middle))[1]
        result.append((height, moved[i]))
    return result


def points(values) -> list[Point]:
    points = []
    for row, (value, (height, played)) in enumerate(zip(values, heights(values))):
        code = mix.key_text(value[1], "camelot") if value else ""
        known = complete(value)
        points.append(Point(row, code if known else "?", height, known, played))
    return points


def scale(bpms) -> Scale:
    """BPM lines around these heights: the smallest step of STEPS that needs at most MAX_GAPS steps
    (the largest one if none does), at least one step."""
    low, high = min(bpms), max(bpms)
    for step in STEPS:
        bottom, top = math.floor(low / step + 1e-9) * step, math.ceil(high / step - 1e-9) * step
        if (top - bottom) / step <= MAX_GAPS:
            break
    if top == bottom:
        top = bottom + step
    return Scale(int(bottom), int(top), step)


def line(a, b) -> Line:
    """What lies between two tracks in a row, (BPM, key) each."""
    if not complete(a) or not complete(b):
        return Line(UNKNOWN, "BPM and key of both are needed to tell")
    if mix.fits(a, b):
        return Line(FITS)
    reasons = []
    if not mix.key_fits(a[1], b[1]):
        reasons.append(f"{mix.key_text(a[1], 'camelot')} to {mix.key_text(b[1], 'camelot')}: keys do not fit")
    if not mix.bpm_fits(a[0], b[0]):
        reasons.append(f"tempo {round(apart(a[0], b[0]))} % apart")
    return Line(CLASH, ", ".join(reasons))


def lines(values) -> list[Line]:
    """Between each track and the next."""
    return [line(a, b) for a, b in zip(values, values[1:])]


def summary(values) -> str:
    """ "4 changes to check, 1 track without BPM and key"; "Everything mixes" if so."""
    clashes = sum(x.kind == CLASH for x in lines(values))
    missing = [v for v in values if not complete(v)]
    parts = []
    if clashes:
        parts.append(f"{clashes} change{'' if clashes == 1 else 's'} to check")
    if missing:
        both = all(not has_bpm(v) and mix.camelot(v[1] if v else "") is None for v in missing)
        parts.append(f"{len(missing)} track{'' if len(missing) == 1 else 's'} without BPM {'and' if both else 'or'} key")
    return ", ".join(parts) or "Everything mixes"


def positions(count: int, room: float) -> tuple[list[float], float]:
    """x of each dot and the width the dial needs, for `room` px: the dots MIN_GAP to MAX_GAP
    apart, as many as fit; together with the numbers and lines in the middle of the room,
    or from the left edge (and wider than room: it scrolls) when they do not fit."""
    if count <= 0:
        return [], room
    inner = room - LABELS - 2 * EDGE
    gap = min(MAX_GAP, max(MIN_GAP, inner / (count - 1))) if count > 1 else 0
    width = LABELS + 2 * EDGE + gap * (count - 1)
    start = max(0.0, (room - width) / 2)
    left = start + LABELS + EDGE
    return [left + gap * i for i in range(count)], max(room, width)


def mixes_with(values, row: int | None) -> set[int]:
    """Rows whose track mixes with the one in `row` (dark dots)."""
    if row is None or not 0 <= row < len(values) or not complete(values[row]):
        return set()
    return {r for r, v in enumerate(values) if r != row and mix.fits(values[row], v)}
