"""The title block above the tracks (issues/22-window.md, design/crate.png): the list's name,
a line with what is known about it, the buttons that fit it and five bars. Its colour says
where you are (issues/18-redesign.md): fog for crates and playlists, honey for genres, cream for
searches and track radios. Below 900 px window height it is one line, without bars."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QLabel, QSizePolicy, QWidget

from . import theme

FOG, HONEY, CREAM = "fog", "honey", "cream"  # the block's colours (the style sheet knows them)
BARS = {  # the five bars on each colour
    FOG: [theme.RUST, theme.DARK, theme.CREAM, theme.HONEY, theme.DARK],
    HONEY: [theme.RUST, theme.DARK, theme.CREAM, theme.FOG, theme.DARK],
    CREAM: [theme.RUST, theme.DARK, theme.FOG, theme.HONEY, theme.DARK],
}
BAR_HEIGHTS = [62, 110, 84, 128, 48]  # of HEIGHT
BAR_WIDTH, BAR_GAP = 16, 8
HEIGHT, COMPACT_HEIGHT = 128, 58


def summary(count: int, seconds: int | None, bpms: list[int], found="") -> str:
    """ "12 tracks, 1 h 17 min, 120 to 126 BPM": what is known. found: words after the count."""
    parts = [(f"{count} track" if count == 1 else f"{count} tracks") + (f" {found}" if found else "")]
    if seconds:
        minutes = max(1, round(seconds / 60))
        parts.append(f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min")
    if bpms:
        low, high = min(bpms), max(bpms)
        parts.append(f"{low} BPM" if low == high else f"{low} to {high} BPM")
    return ", ".join(parts)


class ElidedLabel(QLabel):
    """One line that ends in "…" when it does not fit; the whole text is in its tooltip then."""

    def __init__(self):
        super().__init__()
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def full_text(self) -> str:
        return self._full

    def set_full_text(self, text: str):
        self._full = text
        self.setAccessibleName(text)
        self._elide()
        self.updateGeometry()  # its size hint is the whole text

    def _elide(self):
        metrics, room = QFontMetrics(self.font()), max(0, self.width())
        fits = metrics.horizontalAdvance(self._full) <= room  # elidedText() can cut a text that just fits
        shown = self._full if fits else metrics.elidedText(self._full, Qt.TextElideMode.ElideRight, room)
        self.setText(shown)
        self.setToolTip(self._full if shown != self._full else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.FontChange:
            self._elide()

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self):
        return QSize(QFontMetrics(self.font()).horizontalAdvance(self._full) + 2, super().sizeHint().height())


class Bars(QWidget):
    def __init__(self):
        super().__init__()
        self.colours = BARS[FOG]
        self.setFixedSize(5 * BAR_WIDTH + 4 * BAR_GAP, HEIGHT)

    def paintEvent(self, event):
        painter = QPainter(self)
        for i, (colour, height) in enumerate(zip(self.colours, BAR_HEIGHTS)):
            h = round(height * self.height() / HEIGHT)
            painter.fillRect(i * (BAR_WIDTH + BAR_GAP), self.height() - h, BAR_WIDTH, h, QColor(colour))


class TitleBlock(QFrame):
    """name and line are set by the window, buttons are added to it with add_button()."""

    def __init__(self):
        super().__init__()
        self.setObjectName("titleBlock")
        self.colour = None
        self.compact = None
        self.name = ElidedLabel()
        self.name.setObjectName("titleName")
        self.line = QLabel()
        self.line.setObjectName("titleLine")
        self.line.setTextFormat(Qt.TextFormat.PlainText)
        self.line.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.text = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        self.text.addWidget(self.name)
        self.text.addWidget(self.line)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(10)
        self.bars = Bars()
        row = QHBoxLayout(self)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(24)
        row.addLayout(self.text, 1)
        row.addLayout(self.buttons)
        row.addWidget(self.bars, 0, Qt.AlignmentFlag.AlignBottom)
        self.set_colour(FOG)
        self.set_compact(False)

    def add_button(self, button):
        self.buttons.addWidget(button)

    def set_name(self, name: str):
        self.name.set_full_text(name)

    def name_text(self) -> str:
        return self.name.full_text()

    def set_line(self, text: str):
        if text != self.line.text():
            self.line.setText(text)
            self.line.setToolTip(text)
            self.setAccessibleDescription(text)

    def set_colour(self, colour: str):
        if colour == self.colour:
            return
        self.colour = colour
        self.setProperty("place", colour)
        self.bars.colours = BARS[colour]
        for widget in (self, *self.findChildren(QWidget)):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.update()

    def set_compact(self, compact: bool):
        """One line without bars, for windows below 900 px height."""
        if compact == self.compact:
            return
        self.compact = compact
        self.setProperty("compact", compact)  # the style sheet sizes the name (setFont loses to it)
        for widget in (self, self.name, self.line):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.text.setDirection(QBoxLayout.Direction.LeftToRight if compact else QBoxLayout.Direction.TopToBottom)
        self.text.setSpacing(16 if compact else 6)
        self.text.setContentsMargins(0, 0, 0, 0) if compact else self.text.setContentsMargins(0, 14, 0, 14)
        self.text.setStretch(1, 1 if compact else 0)
        self.text.setAlignment(self.line, Qt.AlignmentFlag.AlignVCenter if compact else Qt.AlignmentFlag.AlignTop)
        self.bars.setVisible(not compact)
        self.setFixedHeight(COMPACT_HEIGHT if compact else HEIGHT)
