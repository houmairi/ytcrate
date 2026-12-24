"""How the track list is painted (issues/20-track-list.md, design/crate.html): rows with a line
between them, the status as a sign and a word, the key as a chip, "Find" where BPM is missing.

One item delegate paints every cell, so a list of thousands of tracks scrolls smoothly (no
widget per cell). What a cell shows comes from its item: the text (DisplayRole), KIND for the
status and the BPM cell, PROGRESS for a download that runs; which key chips are filled the
table knows (`TrackTable.filled`, rows)."""

from PySide6.QtCore import QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QPushButton, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from . import theme

NUMBER, TITLE, CHANNEL, LENGTH, BPM, KEY, GENRE, STATUS, ADD = range(9)
HEADERS = ["", "Title", "Channel", "Length", "BPM", "Key", "Genre", "Status", ""]
WIDTHS = {NUMBER: 46, CHANNEL: 196, LENGTH: 80, BPM: 80, KEY: 92, GENRE: 140, STATUS: 128, ADD: 136}  # Title stretches
RIGHT = (NUMBER, LENGTH, BPM, ADD)  # numbers are right-aligned, and the Add to crate button
MUTED_COLUMNS = (NUMBER, CHANNEL, GENRE)
ROW_HEIGHT = 37
# Search results and track radios (issues/26-search-empty.md, design/search.png): taller rows,
# no number, BPM, key or genre (the track panel shows those), an "Add to crate" button instead
FOUND_ROW_HEIGHT = 48
FOUND_HIDDEN = (NUMBER, BPM, KEY, GENRE)
ADD_TEXT = "Add to crate"
PAD = 10  # left and right in every cell

KIND = Qt.ItemDataRole.UserRole + 1  # status: one of the kinds below; BPM: FIND or ""
PROGRESS = Qt.ItemDataRole.UserRole + 2  # 0-100 while it downloads
# Status kinds: each has its own sign, its own word and (READY to FAILED) its own colour
READY, PROGRESS_KIND, WAITING, DOWNLOAD, FAILED, UNAVAILABLE = (
    "ready", "progress", "waiting", "download", "failed", "unavailable",
)
FIND = "find"  # BPM: missing and can be found
ADD_KIND = "add"  # the Add to crate cell
CLICKABLE = {STATUS: (DOWNLOAD, FAILED), BPM: (FIND,), ADD: (ADD_KIND,)}  # cells that do something on a click

SIGN = 18  # status sign, px
GAP = 8  # between sign and word
CHIP_WIDTH, CHIP_HEIGHT = 42, 24  # at least
FIND_HEIGHT = 24
ADD_HEIGHT = 28


def word_colour(kind: str) -> str:
    return {READY: theme.MUTED, WAITING: theme.MUTED, UNAVAILABLE: theme.MUTED, FAILED: theme.ERROR}.get(
        kind, theme.INK
    )


class TrackDelegate(QStyledItemDelegate):
    def __init__(self, table):
        super().__init__(table)
        self.table = table

    # ---- geometry, also for clicks ----------------------------------------------

    def fonts(self, base: QFont) -> tuple[QFont, QFont, QFont]:
        """Cell text (500), title and chips (600), small (13 px, the Find button)."""
        cell, bold, small = QFont(base), QFont(base), QFont(base)
        cell.setWeight(QFont.Weight.Medium)
        bold.setWeight(QFont.Weight.DemiBold)
        small.setPixelSize(theme.SMALL_FONT_SIZE)
        small.setWeight(QFont.Weight.Medium)
        return cell, bold, small

    def button_rect(self, rect: QRect, index) -> QRect | None:
        """Where a click does something in this cell (Download, Retry, Find, Add to crate), else None."""
        kind = index.data(KIND)
        if kind not in CLICKABLE.get(index.column(), ()):
            return None
        cell, _, small = self.fonts(self.table.font())
        inner = rect.adjusted(PAD, 0, -PAD, -1)
        if index.column() == BPM:
            width = round(QFontMetricsF(small).horizontalAdvance(index.data() or "")) + 18
            return QRect(inner.right() + 1 - width, inner.center().y() - FIND_HEIGHT // 2 + 1, width, FIND_HEIGHT)
        if index.column() == ADD:
            width = min(round(QFontMetricsF(small).horizontalAdvance(ADD_TEXT)) + 26, inner.width())
            return QRect(inner.right() + 1 - width, inner.center().y() - ADD_HEIGHT // 2 + 1, width, ADD_HEIGHT)
        width = SIGN + GAP + round(QFontMetricsF(cell).horizontalAdvance(index.data() or ""))
        return QRect(inner.left() - 4, inner.center().y() - 13, min(width, inner.width()) + 8, 27)

    # ---- painting ------------------------------------------------------------------

    def paint(self, painter: QPainter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect
        state = option.state
        if state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(theme.RAISED))
        elif index.row() == self.table.hover_row:
            painter.fillRect(rect, QColor(theme.ALTERNATE))
        painter.fillRect(QRect(rect.left(), rect.bottom(), rect.width(), 1), QColor(theme.LINE))
        inner = QRectF(rect.adjusted(PAD, 0, -PAD, -1))
        cell, bold, small = self.fonts(option.font)
        column, text = index.column(), index.data() or ""
        if column == STATUS:
            self.paint_status(painter, inner, cell, index.data(KIND) or "", text, index.data(PROGRESS) or 0)
        elif column == KEY:
            if text:
                self.paint_chip(painter, inner, bold, text, index.row() in self.table.filled)
        elif column == BPM and index.data(KIND) == FIND:
            self.paint_find(painter, QRectF(self.button_rect(rect, index)), small, text)
        elif column == ADD:
            if index.data(KIND) == ADD_KIND:
                small.setWeight(QFont.Weight.DemiBold)
                self.paint_find(painter, QRectF(self.button_rect(rect, index)), small, ADD_TEXT)
        else:
            painter.setFont(bold if column == TITLE else cell)
            painter.setPen(QColor(theme.MUTED if column in MUTED_COLUMNS else theme.INK))
            align = Qt.AlignmentFlag.AlignRight if column in RIGHT else Qt.AlignmentFlag.AlignLeft
            elided = QFontMetricsF(painter.font()).elidedText(text, Qt.TextElideMode.ElideRight, inner.width())
            painter.drawText(inner, align | Qt.AlignmentFlag.AlignVCenter, elided)
        painter.restore()

    @staticmethod
    def middle(rect: QRectF, font: QFont) -> float:
        """The height of the middle of capitals and digits when text is centred in rect: signs sit
        on it, so sign and word share one middle line."""
        metrics = QFontMetricsF(font)
        baseline = rect.center().y() + (metrics.ascent() - metrics.descent()) / 2
        return baseline - metrics.capHeight() / 2

    def paint_status(self, painter, rect: QRectF, font: QFont, kind: str, text: str, progress: int):
        colour = QColor(word_colour(kind))
        centre = QPointF(rect.left() + SIGN / 2, self.middle(rect, font))
        scale = SIGN / 20  # the signs are drawn on 20 × 20, as in design/crate.html
        painter.save()
        painter.translate(centre)
        painter.scale(scale, scale)
        painter.translate(-10, -10)
        honey, strong = QColor(theme.HONEY), QColor(theme.STRONG_LINE)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if kind == READY:  # a honey record with its hole
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(honey)
            painter.drawEllipse(QPointF(10, 10), 8.5, 8.5)
            painter.setBrush(QColor(theme.PANEL))
            painter.drawEllipse(QPointF(10, 10), 2.6, 2.6)
        elif kind in (PROGRESS_KIND, WAITING):  # an empty ring, filled as the download goes
            painter.setPen(QPen(strong, 2))
            painter.drawEllipse(QPointF(10, 10), 7.5, 7.5)
            if kind == PROGRESS_KIND and progress > 0:
                painter.setPen(QPen(honey, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
                painter.drawArc(QRectF(2.5, 2.5, 15, 15), 90 * 16, -round(min(progress, 100) * 3.6 * 16))
        elif kind == DOWNLOAD:  # an arrow onto a line
            painter.setPen(QPen(colour, 1.8))
            path = QPainterPath(QPointF(10, 3))
            path.lineTo(10, 12)
            path.moveTo(6, 8.5)
            path.lineTo(10, 12.5)
            path.lineTo(14, 8.5)
            path.moveTo(4, 16.5)
            path.lineTo(16, 16.5)
            painter.drawPath(path)
        elif kind == FAILED:  # a crossed ring
            painter.setPen(QPen(colour, 2))
            painter.drawEllipse(QPointF(10, 10), 7.5, 7.5)
            painter.drawLine(QPointF(6.8, 6.8), QPointF(13.2, 13.2))
            painter.drawLine(QPointF(13.2, 6.8), QPointF(6.8, 13.2))
        painter.restore()  # UNAVAILABLE: no sign, the muted word says it
        painter.setFont(font)
        painter.setPen(colour)
        words = rect.adjusted(SIGN + GAP, 0, 0, 0)
        elided = QFontMetricsF(font).elidedText(text, Qt.TextElideMode.ElideRight, words.width())
        painter.drawText(words, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, elided)

    @staticmethod
    def paint_chip(painter, rect: QRectF, font: QFont, text: str, filled: bool):
        """The Camelot code in a chip: filled honey if it fits the selected track, else outlined."""
        metrics = QFontMetricsF(font)
        width = max(CHIP_WIDTH, metrics.horizontalAdvance(text) + 16)
        chip = QRectF(rect.center().x() - width / 2, rect.center().y() - CHIP_HEIGHT / 2 + 0.5, width, CHIP_HEIGHT)
        chip = chip.adjusted(0.5, 0.5, -0.5, -0.5)  # a 1 px border on whole pixels
        painter.setPen(QPen(QColor(theme.HONEY if filled else theme.STRONG_LINE), 1))
        painter.setBrush(QColor(theme.HONEY) if filled else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(chip, theme.CHIP_RADIUS, theme.CHIP_RADIUS)
        painter.setFont(font)
        painter.setPen(QColor(theme.DARK if filled else theme.INK))
        painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, text)

    @staticmethod
    def paint_find(painter, rect: QRectF, font: QFont, text: str):
        painter.setPen(QPen(QColor(theme.STRONG_LINE), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), theme.BUTTON_RADIUS, theme.BUTTON_RADIUS)
        painter.setFont(font)
        painter.setPen(QColor(theme.INK))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)


class ListNote(QWidget):
    """Said in the list area while it has no rows: searching, nothing found, or an error with
    "Try again" (issues/26-search-empty.md). Lies over the table's viewport."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.retry = None  # what "Try again" does
        self.error = False
        self.label = QLabel()
        self.label.setObjectName("listNote")
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.again = QPushButton("Try again")
        theme.kind(self.again, theme.MAIN)
        self.again.clicked.connect(lambda: self.retry and self.retry())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(16)
        layout.addStretch(1)
        layout.addWidget(self.label)
        layout.addWidget(self.again, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(2)
        self.hide()

    def text(self) -> str:
        return self.label.text() if self.isVisibleTo(self.parentWidget()) else ""

    def set_note(self, text: str, retry=None):
        """text "" hides it; with retry (a function) it is an error and offers "Try again"."""
        self.retry = retry
        self.error = retry is not None
        self.label.setText(text)
        self.label.setProperty("error", self.error)
        self.label.style().unpolish(self.label)
        self.label.style().polish(self.label)
        self.again.setVisible(self.error)
        self.setVisible(bool(text))
        if text:
            self.setGeometry(self.parentWidget().rect())
            self.raise_()
