"""The content area of an empty crate, or of the Crates tab without any (issues/26-search-empty.md,
design/empty-crate.png): a dashed frame, a record with a white label (as on unreleased
pressings), what to do and two buttons. The whole area takes tracks dragged onto it."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import theme
from .trackpanel import Record

EMPTY, FIRST, PICK = "empty", "first", "pick"  # an empty crate, no crates at all, none open
RECORD_SIDE, COMPACT_RECORD_SIDE = 276, 160
MARGIN = 24  # around the dashed frame
TEXT_WIDTH = 420
WORDS = {  # heading, text
    EMPTY: ("Drop tracks here", "Drag them from a playlist, a genre or a search. Tracks you have not"
            " downloaded yet can go in too."),
    FIRST: ("Your first crate", "A crate holds the tracks of a set, in the order you play them, and shows"
            " up in your DJ software. Make one, or drop tracks here for a new one."),
    PICK: ("Pick a crate", "Open a crate on the shelf above, or drop tracks here for a new one."),
}


class EmptyCrate(QWidget):
    """dropped(tracks) when tracks are dropped; main and second are the two buttons (set_mode
    names them, the window connects them)."""

    dropped = Signal(list)

    def __init__(self, tracks_of):
        super().__init__()
        self.tracks_of = tracks_of  # QMimeData -> the tracks in it ([] if none)
        self.mode = EMPTY
        self.hovered = False  # tracks are dragged over it
        self.setAccessibleName("Empty crate")
        self.setAcceptDrops(True)
        self.record = Record()
        self.record.label_colour = theme.WHITE
        self.record.setAccessibleDescription("A record with a white label: no tracks yet")
        self.record.set_side(RECORD_SIDE)
        self.heading = QLabel()
        self.heading.setObjectName("emptyHeading")
        self.text = QLabel()
        self.text.setObjectName("emptyText")
        self.text.setWordWrap(True)
        self.text.setFixedWidth(TEXT_WIDTH)  # a wrapped label would ask for too little
        self.main = theme.kind(QPushButton(), theme.MAIN)
        self.second = QPushButton()
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.main)
        buttons.addWidget(self.second)
        buttons.addStretch(1)
        words = QVBoxLayout()
        words.setSpacing(12)
        words.addStretch(1)
        words.addWidget(self.heading)
        words.addWidget(self.text)
        words.addSpacing(8)
        words.addLayout(buttons)
        words.addStretch(1)
        row = QHBoxLayout(self)
        row.setContentsMargins(MARGIN + 24, MARGIN + 24, MARGIN + 24, MARGIN + 24)
        row.setSpacing(58)
        row.addStretch(1)
        row.addWidget(self.record, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(words)
        row.addStretch(1)
        self.set_mode(EMPTY, "Browse genres", "Open my playlists")

    def set_mode(self, mode: str, main: str, second: str):
        self.mode = mode
        heading, text = WORDS[mode]
        self.heading.setText(heading)
        self.text.setText(text)
        self.main.setText(main)
        self.second.setText(second)

    def set_compact(self, compact: bool):
        self.record.set_side(COMPACT_RECORD_SIDE if compact else RECORD_SIDE)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(MARGIN + 0.5, MARGIN + 0.5, -MARGIN - 0.5, -MARGIN - 0.5)
        pen = QPen(QColor(theme.HONEY if self.hovered else theme.STRONG_LINE), 1.5)
        pen.setStyle(Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([4, 3])  # in pen widths: 6 px dashes, 4.5 px gaps
        painter.setPen(pen)
        painter.setBrush(QColor(theme.ALTERNATE) if self.hovered else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(frame, theme.BUTTON_RADIUS, theme.BUTTON_RADIUS)

    # ---- tracks dropped onto it -------------------------------------------------

    def _set_hovered(self, on: bool):
        if on != self.hovered:
            self.hovered = on
            self.update()

    def dragEnterEvent(self, event):
        if self.tracks_of(event.mimeData()):
            event.acceptProposedAction()
            self._set_hovered(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self._set_hovered(False)

    def dropEvent(self, event):
        self._set_hovered(False)
        tracks = self.tracks_of(event.mimeData())
        if not tracks:
            event.ignore()
            return
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        self.dropped.emit(tracks)
