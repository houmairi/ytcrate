"""How the set moves (issues/25-set-dial.md, design/crate.png, the cream strip): a crate's tracks
in order on a radio dial, higher = faster, each with its Camelot code; between two in a row a
solid line if they mix, a dashed rust one if not, a dotted brown one if BPM or key is missing.
The red needle stands at the selected track.

The numbers come from ytcrate/setline.py; the window tells the strip what to show
(`SetStrip.show_set`, `SetDial.set_selected`) and selects the track a dot was clicked for
(`SetDial.chosen`)."""

import math

from PySide6.QtCore import QEvent, QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollBar, QSizePolicy, QToolTip, QVBoxLayout, QWidget

from . import index, mix, setline, theme

HEADING = "How the set moves"
HEIGHT = 100  # the strip, as drawn
PADDING = 16  # left and right inside the strip
TOP, BOTTOM = 23, 74  # the highest and the lowest BPM line
DOT, RING = 17, 4  # radius of a dot and the cream ring around it
TICK, LONG_TICK, TICK_GAP = 5, 9, 9  # every 8th tick is long
NEAR_LINE = 6  # px from a line that its tooltip shows


def dot_text(title: str, value, point: setline.Point) -> str:
    """A dot's tooltip: "Glasshouse: 122 BPM, 9A"."""
    bpm, key = value or (None, "")
    code = mix.key_text(key, "camelot")
    text = f"{title}: {f'{index.format_bpm(bpm)} BPM' if bpm else 'BPM not known'}, {code or 'key not known'}"
    if point.played:
        way = "double" if point.bpm > point.played else "half"
        text += f" (on the dial at {index.format_bpm(point.bpm)}, {way} its tempo)"
    return text


class SetDial(QWidget):
    """The cream strip. It scrolls sideways (`scroll`, a QScrollBar the strip shows below it) when
    the dots do not fit MIN_GAP apart; the BPM numbers stay at the left edge then."""

    chosen = Signal(int)  # a dot was clicked: its row

    def __init__(self):
        super().__init__()
        self.values: list = []
        self.titles: list[str] = []
        self.points: list[setline.Point] = []
        self.lines: list[setline.Line] = []
        self.scale = setline.Scale(120, 121, 1)
        self.selected: int | None = None
        self.dark: set[int] = set()  # rows that mix with the selected one
        self.xs: list[float] = []
        self.width_needed = 0.0
        self.scroll = QScrollBar(Qt.Orientation.Horizontal)
        self.scroll.valueChanged.connect(self.update)
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(HEADING)

    # ---- what it shows

    def set_set(self, values, titles):
        """(BPM, key) or None for each track in crate order, and their titles."""
        values, titles = list(values), list(titles)
        if (values, titles) == (self.values, self.titles):
            return
        self.values, self.titles = values, titles
        self.points = setline.points(values)
        self.lines = setline.lines(values)
        self.scale = setline.scale([p.bpm for p in self.points]) if self.points else setline.Scale(120, 121, 1)
        self.setAccessibleDescription(
            f"{len(values)} tracks from {self.scale.low} to {self.scale.high} BPM: {setline.summary(values)}"
        )
        self.set_selected(self.selected if self.selected is not None and self.selected < len(values) else None, True)
        self._lay_out()

    def set_selected(self, row: int | None, force=False):
        if row == self.selected and not force:
            return
        self.selected = row
        self.dark = setline.mixes_with(self.values, row)
        self.keep_in_view(row)
        self.update()

    def room(self) -> float:
        return max(0.0, self.width() - 2 * PADDING)

    def _lay_out(self):
        self.xs, self.width_needed = setline.positions(len(self.points), self.room())
        over = max(0, math.ceil(self.width_needed - self.room()))
        self.scroll.setRange(0, over)
        self.scroll.setPageStep(max(1, round(self.room())))
        self.scroll.setSingleStep(setline.MIN_GAP)
        self.scroll.setVisible(over > 0 and not self.isHidden())
        self.keep_in_view(self.selected)
        self.update()

    def keep_in_view(self, row: int | None):
        """Scroll so that the needle shows with its dot, in the middle if it was out of view."""
        if row is None or not 0 <= row < len(self.xs) or self.scroll.maximum() == 0:
            return
        x, offset = self.xs[row], self.scroll.value()
        left, right = offset + setline.LABELS + setline.EDGE, offset + self.room() - setline.EDGE
        if not left <= x <= right:  # out of view: into the middle
            self.scroll.setValue(round(x - (setline.LABELS + self.room()) / 2))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._lay_out()

    # ---- where things are, in widget coordinates

    def x_of(self, row: int) -> float:
        return PADDING + self.xs[row] - self.scroll.value()

    def y_of(self, bpm: float) -> float:
        return self.scale.y(bpm, TOP, BOTTOM)

    def centre(self, row: int) -> QPointF:
        return QPointF(self.x_of(row), self.y_of(self.points[row].bpm))

    def span(self) -> tuple[float, float]:
        """Left and right end of the BPM lines."""
        left = PADDING + (self.xs[0] - setline.EDGE if self.xs else setline.LABELS) - self.scroll.value()
        right = left + (self.xs[-1] - self.xs[0] if self.xs else 0) + 2 * setline.EDGE
        return left, right

    def labels_left(self) -> float:
        """The BPM numbers: before the lines, at the left edge while scrolled."""
        return max(PADDING, self.span()[0] - setline.LABELS)

    def dot_at(self, position: QPointF) -> int | None:
        for row in range(len(self.points)):
            if QLineF(self.centre(row), position).length() <= DOT + RING / 2:
                return row
        return None

    def line_at(self, position: QPointF) -> int | None:
        """The line (between row and row + 1) next to position."""
        best, nearest = None, NEAR_LINE
        for row in range(len(self.lines)):
            a, b = self.centre(row), self.centre(row + 1)
            d = b - a
            length = d.x() ** 2 + d.y() ** 2
            t = max(0.0, min(1.0, QPointF.dotProduct(position - a, d) / length)) if length else 0.0
            distance = QLineF(a + d * t, position).length()
            if distance <= nearest:
                best, nearest = row, distance
        return best

    def tooltip_at(self, position: QPointF) -> str:
        if (row := self.dot_at(position)) is not None:
            title = self.titles[row] if row < len(self.titles) else ""
            return dot_text(title, self.values[row], self.points[row])
        if (row := self.line_at(position)) is not None:
            line = self.lines[row]
            if line.kind == setline.FITS:
                return f"{self.points[row].code} to {self.points[row + 1].code}: they mix"
            return line.reason
        return ""

    # ---- mouse and keys

    def event(self, event):
        if event.type() == QEvent.Type.ToolTip:
            text = self.tooltip_at(QPointF(event.pos()))
            if text:
                QToolTip.showText(event.globalPos(), text, self)
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().event(event)

    def mouseMoveEvent(self, event):
        over = self.dot_at(event.position()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (row := self.dot_at(event.position())) is not None:
            self.chosen.emit(row)
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        if self.scroll.maximum() == 0:
            return super().wheelEvent(event)
        delta = event.angleDelta()
        step = delta.x() or delta.y()
        self.scroll.setValue(self.scroll.value() - round(step / 120 * setline.MIN_GAP))
        event.accept()

    def keyPressEvent(self, event):
        """Left and Right pick the track before or after the selected one."""
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(event.key())
        if step is None or not self.points:
            return super().keyPressEvent(event)
        row = 0 if self.selected is None else max(0, min(len(self.points) - 1, self.selected + step))
        self.chosen.emit(row)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    # ---- drawing

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        strip = QRectF(self.rect())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.CREAM))
        painter.drawRoundedRect(strip, 10, 10)
        if self.hasFocus():
            painter.setPen(QPen(QColor(theme.HONEY), theme.FOCUS))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(strip.adjusted(1, 1, -1, -1), 9, 9)
        if not self.points:
            return
        inside = strip.adjusted(PADDING, 0, -PADDING, 0)
        painter.setClipRect(inside)
        left, right = self.span()
        ink = QColor(theme.DARK)
        faint, marks = QColor(ink), QColor(ink)
        faint.setAlphaF(0.22)
        marks.setAlphaF(0.55)
        # Ticks at the top and bottom edge, as on a radio
        count = max(1, round((right - left) / TICK_GAP))
        gap = (right - left) / count
        painter.setPen(QPen(marks, 1))
        for i in range(count + 1):
            x = left + i * gap
            if x < inside.left() - 1 or x > inside.right() + 1:
                continue
            length = LONG_TICK if i % 8 == 0 else TICK
            painter.drawLine(QLineF(x, 0, x, length))
            painter.drawLine(QLineF(x, HEIGHT, x, HEIGHT - length))
        # BPM lines
        painter.setPen(QPen(faint, 1))
        for bpm in self.scale.lines():
            y = self.y_of(bpm)
            painter.drawLine(QLineF(max(left, self.labels_left() + setline.LABELS), y, right, y))
        # The needle, behind the dots
        if self.selected is not None and self.selected < len(self.points):
            x = self.x_of(self.selected)
            painter.setPen(QPen(QColor(theme.RUST), 3))
            painter.drawLine(QLineF(x, 0, x, HEIGHT))
        # Between neighbours
        for row, line in enumerate(self.lines):
            painter.setPen(self.pen(line.kind))
            painter.drawLine(QLineF(self.centre(row), self.centre(row + 1)))
        # The dots
        code_font = QFont(self.font())
        code_font.setPixelSize(13)
        code_font.setWeight(QFont.Weight.Bold)
        painter.setFont(code_font)
        metrics = QFontMetricsF(code_font)
        for row, point in enumerate(self.points):
            fill, text = self.colours(row)
            centre = self.centre(row)
            if centre.x() < inside.left() - DOT - RING or centre.x() > inside.right() + DOT + RING:
                continue
            painter.setPen(QPen(QColor(theme.CREAM), RING))
            painter.setBrush(QColor(fill))
            painter.drawEllipse(centre, DOT, DOT)
            painter.setPen(QColor(text))
            box = QRectF(centre.x() - DOT, centre.y() - DOT, 2 * DOT, 2 * DOT)
            shown = point.code if metrics.horizontalAdvance(point.code) <= 2 * DOT - 2 else point.code[:3]
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, shown)
        # The numbers, on cream so the dots pass under them while scrolled
        painter.setClipping(False)
        number_font = QFont(self.font())
        number_font.setPixelSize(13)
        number_font.setWeight(QFont.Weight.Normal)
        painter.setFont(number_font)
        x = self.labels_left()
        if x <= PADDING and self.scroll.value() > 0:
            painter.fillRect(QRectF(PADDING, LONG_TICK + 1, setline.LABELS, HEIGHT - 2 * LONG_TICK - 2),
                             QColor(theme.CREAM))
        painter.setPen(ink)
        for bpm in self.scale.lines():
            y = self.y_of(bpm)
            painter.drawText(QRectF(x, y - 9, setline.LABELS - 4, 18),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, str(bpm))

    def pen(self, kind: str) -> QPen:
        if kind == setline.FITS:
            return QPen(QColor(theme.DARK), 3)
        if kind == setline.CLASH:  # dashes
            pen = QPen(QColor(theme.DEEP_RUST), 2, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.FlatCap)
            pen.setDashPattern([2.5, 2.5])
            return pen
        pen = QPen(QColor(theme.BROWN), 2.5, Qt.PenStyle.CustomDashLine, Qt.PenCapStyle.RoundCap)  # dots
        pen.setDashPattern([0.01, 2.4])
        return pen

    def colours(self, row: int) -> tuple[str, str]:
        """(fill, text) of a dot: rust for the selected track, dark for those that mix with it,
        sand for the others; with nothing selected, dark for those with BPM and key."""
        if row == self.selected:
            return theme.RUST, theme.WHITE
        if row in self.dark or (self.selected is None and self.points[row].known):
            return theme.DARK, theme.INK
        return theme.SAND, theme.DARK


class SetStrip(QWidget):
    """The heading (a click folds the dial), what to look at on its right, the dial and its
    scroll bar."""

    folded_changed = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("setStrip")
        self.folded = False
        self.heading = QPushButton()
        self.heading.setObjectName("dialHeading")
        self.heading.setCursor(Qt.CursorShape.PointingHandCursor)
        self.heading.clicked.connect(lambda: self.set_folded(not self.folded, by_hand=True))
        self.summary = QLabel()
        self.summary.setObjectName("dialSummary")
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.summary.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.dial = SetDial()
        head = QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.setSpacing(20)
        head.addWidget(self.heading)
        head.addWidget(self.summary, 1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 14)
        layout.setSpacing(8)
        layout.addLayout(head)
        layout.addWidget(self.dial)
        layout.addWidget(self.dial.scroll)
        self.set_folded(False)

    def show_set(self, values, titles):
        self.dial.set_set(values, titles)
        text = setline.summary(self.dial.values)
        self.summary.setText(text)
        self.summary.setToolTip(text)

    def set_folded(self, folded: bool, by_hand=False):
        changed = folded != self.folded
        self.folded = folded
        self.heading.setText(("▸ " if folded else "▾ ") + HEADING)
        self.heading.setToolTip("Show the dial" if folded else "Fold the dial")
        self.heading.setAccessibleName(f"{HEADING}, {'folded' if folded else 'open'}")
        self.dial.setVisible(not folded)
        self.dial.scroll.setVisible(not folded and self.dial.scroll.maximum() > 0)
        if by_hand and changed:
            self.folded_changed.emit(folded)
