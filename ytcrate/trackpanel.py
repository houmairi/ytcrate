"""The panel right of the track list (issues/24-track-panel.md, design/crate.png): the selected
track as a record with its key, BPM and length on the label, what can be done with it, and the
tracks of the open list that mix with it.

The panel only shows what it is told (`TrackPanel.show_track(View)`); the window decides what
that is and connects the buttons (`TrackPanel.buttons`) and `mix_chosen(row)`."""

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QLabel, QListWidget, QListWidgetItem, QPushButton, QSizePolicy,
    QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from . import theme
from .sleeves import FlowLayout

WIDTH = 296  # the panel's inside, as drawn
MARGIN = 22
RECORD, COMPACT_RECORD = 292, 180  # px; the small one below 900 px window height
# The record on 200 × 200, as in design/crate.html
GROOVES = [95.0 - 3.4 * i for i in range(14)]  # every fourth one wider
SHEEN = [(42, 20), (35, 34), (28, 48)]  # light wedges (start, span in degrees), and opposite
LABEL = 45
HOLE = 4

# The buttons, in the order they show
DOWNLOAD, FIND, SIMILAR, ADD, GENRE, TAGS, YOUTUBE = "download", "find", "similar", "add", "genre", "tags", "youtube"
BUTTONS = {
    DOWNLOAD: ("Download", "Download this track"),
    FIND: ("Find BPM and key", "Find BPM and key of this track"),
    SIMILAR: ("Similar tracks", "A track radio from this track"),
    ADD: ("Add to crate", "Put this track into a crate"),
    GENRE: ("Set genre", "Set the genre in its file"),
    TAGS: ("Write tags", "Write BPM and key into file"),
    YOUTUBE: ("Open on YouTube", "Open this video in the browser"),
}
WIDE = (DOWNLOAD, FIND)  # across the panel, above the others

SELECT = "Select a track"
ROW, BPM_TEXT, CODE = (Qt.ItemDataRole.UserRole + n for n in (1, 2, 3))  # roles of a mix
MIX_HEIGHT = 35
BPM_WIDTH, CODE_WIDTH, MIX_GAP = 40, 36, 10


@dataclass(frozen=True)
class Mix:
    row: int
    title: str
    bpm: str
    code: str


@dataclass(frozen=True)
class View:
    """What the panel shows for one track."""
    title: str
    line: str = ""  # channel and genre
    code: str = "?"  # Camelot code on the label
    bpm: str = "BPM ?"
    length: str = ""
    description: str = ""  # the record, for screen readers
    actions: tuple[str, ...] = ()  # which BUTTONS show
    why: str = ""  # without BPM or key: why, and what to do
    mixes: tuple[Mix, ...] | None = None  # None: no BPM and key to go by
    left_out: int = 0  # tracks without BPM or key, not in mixes


def left_out_text(count: int) -> str:
    return f"{count} track{'' if count == 1 else 's'} without BPM or key left out" if count else ""


class Record(QWidget):
    """A black record with grooves; on its label, half honey, half cream: the code, BPM and length.
    Blank (no texts, a cream label) when no track is selected. It does not turn."""

    def __init__(self):
        super().__init__()
        self.texts: tuple[str, str, str] | None = None  # code, BPM, length
        self.label_colour = theme.CREAM  # of a blank label (white: an empty crate's record)
        self.setAccessibleName("Record")
        self.set_side(RECORD)
        self.show_blank()

    def set_side(self, side: int):
        self.setFixedSize(side, side)

    def show_blank(self):
        self.texts = None
        self.setAccessibleDescription("A blank record: no track selected")
        self.update()

    def show_label(self, code: str, bpm: str, length: str, description: str):
        self.texts = (code, bpm, length)
        self.setAccessibleDescription(description)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side = min(self.width(), self.height())
        painter.translate((self.width() - side) / 2, (self.height() - side) / 2)
        painter.scale(side / 200, side / 200)
        centre = QPointF(100, 100)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.WAX))
        painter.drawEllipse(centre, 99, 99)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for i, radius in enumerate(GROOVES):
            painter.setPen(QPen(QColor(theme.GROOVE), 1.5 if i % 4 == 3 else 0.7))
            painter.drawEllipse(centre, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        sheen = QColor(255, 255, 255, 9)  # 3.5 %
        painter.setBrush(sheen)
        disc = QRectF(2, 2, 196, 196)
        for start, span in SHEEN:
            for turn in (0, 180):
                painter.drawPie(disc, (start + turn) * 16, span * 16)
        label = QRectF(100 - LABEL, 100 - LABEL, 2 * LABEL, 2 * LABEL)
        painter.setBrush(QColor(self.label_colour))
        painter.drawEllipse(label)
        if self.texts is not None:
            painter.setBrush(QColor(theme.HONEY))
            painter.drawPie(label, 0, 180 * 16)
            code, bpm, length = self.texts
            for text, size, weight, baseline in (
                (code, 25, QFont.Weight.Bold, 89), (bpm, 13, QFont.Weight.Bold, 120),
                (length, 9.5, QFont.Weight.DemiBold, 132),
            ):
                self._text(painter, text, size, weight, baseline, side)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.PANEL))
        painter.drawEllipse(centre, HOLE, HOLE)

    def _text(self, painter, text, size, weight, baseline, side):
        """Centred on x = 100, its baseline at y; the font sized in pixels on the screen."""
        if not text:
            return
        font = QFont(self.font())
        font.setWeight(weight)
        font.setPixelSize(max(1, round(size * side / 200)))
        painter.save()
        painter.scale(200 / side, 200 / side)  # back to pixels, so the text is hinted as usual
        painter.setFont(font)
        painter.setPen(QColor(theme.DARK))
        x = 100 * side / 200 - QFontMetricsF(font).horizontalAdvance(text) / 2
        painter.drawText(QPointF(x, baseline * side / 200), text)
        painter.restore()


class MixDelegate(QStyledItemDelegate):
    """A mix: its title, BPM (muted) and code (bold), a line under it."""

    def sizeHint(self, option, index):
        return QSize(0, MIX_HEIGHT)

    def paint(self, painter: QPainter, option, index):
        painter.save()
        rect = option.rect
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(theme.RAISED))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.fillRect(rect, QColor(theme.ALTERNATE))
        painter.fillRect(QRect(rect.left(), rect.bottom(), rect.width(), 1), QColor(theme.LINE))
        inner = QRectF(rect.adjusted(0, 0, -2, -1))
        code_rect = QRectF(inner.right() - CODE_WIDTH, inner.top(), CODE_WIDTH, inner.height())
        bpm_rect = QRectF(code_rect.left() - MIX_GAP - BPM_WIDTH, inner.top(), BPM_WIDTH, inner.height())
        title_rect = QRectF(inner.left(), inner.top(), bpm_rect.left() - MIX_GAP - inner.left(), inner.height())
        middle = Qt.AlignmentFlag.AlignVCenter
        font = QFont(option.font)
        painter.setFont(font)
        painter.setPen(QColor(theme.INK))
        title = index.data(Qt.ItemDataRole.UserRole) or ""
        elided = QFontMetricsF(font).elidedText(title, Qt.TextElideMode.ElideRight, title_rect.width())
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | middle, elided)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(bpm_rect, Qt.AlignmentFlag.AlignRight | middle, index.data(BPM_TEXT) or "")
        bold = QFont(font)
        bold.setWeight(QFont.Weight.Bold)
        painter.setFont(bold)
        painter.setPen(QColor(theme.INK))
        painter.drawText(code_rect, Qt.AlignmentFlag.AlignRight | middle, index.data(CODE) or "")
        painter.restore()


class MixList(QListWidget):
    """The tracks that mix with the selected one. A click, Enter or Space picks one: chosen(row)."""

    chosen = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("mixes")
        self.setAccessibleName("Mixes with this track")
        self.setItemDelegate(MixDelegate(self))
        self.setMouseTracking(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setUniformItemSizes(True)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

    def set_mixes(self, mixes):
        self.clear()
        for mix in mixes:
            item = QListWidgetItem(", ".join(filter(None, [mix.title, f"{mix.bpm} BPM", mix.code])))
            item.setData(Qt.ItemDataRole.UserRole, mix.title)
            item.setData(ROW, mix.row)
            item.setData(BPM_TEXT, mix.bpm)
            item.setData(CODE, mix.code)
            item.setToolTip(mix.title)
            self.addItem(item)
        self.setMaximumHeight(self.sizeHint().height())  # no room below the last one
        self.updateGeometry()

    def sizeHint(self):
        return QSize(WIDTH, self.count() * MIX_HEIGHT + 2 * theme.FOCUS)

    def minimumSizeHint(self):
        return QSize(0, min(self.count(), 3) * MIX_HEIGHT + 2 * theme.FOCUS)

    def rows(self) -> list[int]:
        return [self.item(i).data(ROW) for i in range(self.count())]

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        item = self.itemAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and item is not None:
            self.chosen.emit(item.data(ROW))

    def keyPressEvent(self, event):
        item = self.currentItem()
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and item is not None:
            self.chosen.emit(item.data(ROW))
            return
        super().keyPressEvent(event)


def wrapped(name: str, text="") -> QLabel:
    label = QLabel(text)
    label.setObjectName(name)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    return label


class TrackPanel(QFrame):
    mix_chosen = Signal(int)  # a row of the track list

    def __init__(self):
        super().__init__()
        self.setObjectName("trackPanel")
        self.setAccessibleName("Selected track")
        self.setFixedWidth(WIDTH + 2 * MARGIN)
        self.view: View | None | bool = False  # False: nothing shown yet
        self.record = Record()
        self.name = wrapped("trackName")
        self.line = wrapped("trackLine")
        self.buttons: dict[str, QPushButton] = {}
        for key, (text, tip) in BUTTONS.items():
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setAccessibleDescription(tip)
            if key == DOWNLOAD:
                theme.kind(button, theme.MAIN)
            if key not in WIDE:
                button.setProperty("small", True)
            self.buttons[key] = button
        self.small_buttons = QWidget()
        flow = FlowLayout(self.small_buttons, spacing=8)
        flow.setContentsMargins(0, 0, 0, 0)
        for key in BUTTONS:
            if key not in WIDE:
                flow.addWidget(self.buttons[key])
        self.why = wrapped("trackWhy")
        self.mixes_heading = wrapped("mixesHeading", "Mixes with this track")
        self.mixes = MixList()
        self.mixes.chosen.connect(self.mix_chosen)
        self.no_mixes = wrapped("trackWhy", "None of the other tracks here fits it")
        self.left_out = wrapped("trackWhy")
        self.hint = wrapped("trackName", SELECT)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(14)
        layout.addWidget(self.record, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.hint)
        names = QVBoxLayout()
        names.setSpacing(4)
        names.addWidget(self.name)
        names.addWidget(self.line)
        layout.addLayout(names)
        for key in WIDE:
            layout.addWidget(self.buttons[key])
        layout.addWidget(self.small_buttons)
        layout.addWidget(self.why)
        mixes = QVBoxLayout()
        mixes.setSpacing(4)
        mixes.addWidget(self.mixes_heading)
        mixes.addWidget(self.no_mixes)
        mixes.addWidget(self.mixes)
        mixes.addWidget(self.left_out)
        layout.addLayout(mixes)
        layout.addStretch(1)
        self.show_track(None)

    def set_compact(self, compact: bool):
        """A smaller record below 900 px window height."""
        self.record.set_side(COMPACT_RECORD if compact else RECORD)

    def show_track(self, view: View | None):
        """None: nothing selected, a blank record and "Select a track"."""
        if view == self.view and self.view is not False:
            return
        self.view = view
        known = view is not None
        self.hint.setVisible(not known)
        for widget in (self.name, self.line, self.small_buttons):
            widget.setVisible(known)
        if not known:
            self.record.show_blank()
            for button in self.buttons.values():
                button.hide()
            for widget in (self.why, self.mixes_heading, self.mixes, self.no_mixes, self.left_out):
                widget.hide()
            self.setAccessibleDescription(SELECT)
            return
        self.record.show_label(view.code, view.bpm, view.length, view.description)
        self.name.setText(view.title)
        self.line.setText(view.line)
        self.line.setVisible(bool(view.line))
        for key, button in self.buttons.items():
            button.setVisible(key in view.actions)
        self.why.setText(view.why)
        self.why.setVisible(bool(view.why))
        has_mixes = view.mixes is not None
        self.mixes_heading.setVisible(has_mixes)
        self.mixes.set_mixes(view.mixes or ())
        self.mixes.setVisible(bool(view.mixes))
        self.no_mixes.setVisible(has_mixes and not view.mixes)
        self.left_out.setText(left_out_text(view.left_out))
        self.left_out.setVisible(has_mixes and bool(view.left_out))
        self.setAccessibleDescription(", ".join(filter(None, [view.title, view.line, view.description])))
