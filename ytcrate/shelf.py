"""The crate shelf (issues/22-window.md, design/crate.png): the crates as sleeves in one row,
cover, name and number of tracks, the open one with a record looking out on the right, "New
crate" at the end.

More crates than fit scroll sideways (wheel, arrow keys). Track rows dropped on a sleeve are
added to its crate, dropped on "New crate" or beside the sleeves make a new one; the sleeve
under the mouse is marked while they are dragged. One delegate paints every sleeve, the
item's text is the crate's name (screen readers, tests) and its icon the cover."""

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from . import theme

COVER, SMALL_COVER = 112, 64  # cover sizes: normal, and in a window below 900 px height
RECORD_SHIFT = 50 / 112  # the open sleeve is this much of a cover wider: its record looks out
GAP = 18  # between sleeves
MIN_WIDTH = 104  # a sleeve with a small cover is wider than it, for its name
NAME_GAP = 8  # between cover and name
SCROLL_BAR = 12  # theme: the height of a horizontal scroll bar
CRATE = Qt.ItemDataRole.UserRole  # the item's crate name, None for "New crate"
COUNT = Qt.ItemDataRole.UserRole + 1  # number of tracks
NEW_CRATE = "New crate"


def count_text(count: int) -> str:
    """ "12 tracks"; an empty crate is "Empty" (design/empty-crate.png)."""
    if not count:
        return "Empty"
    return f"{count} track" if count == 1 else f"{count} tracks"


class ShelfDelegate(QStyledItemDelegate):
    def __init__(self, shelf):
        super().__init__(shelf)
        self.shelf = shelf

    def fonts(self, base: QFont) -> tuple[QFont, QFont, QFont]:
        """Name (500), the open one's name and "New crate" (700), the count (13 px)."""
        name, bold, small = QFont(base), QFont(base), QFont(base)
        name.setWeight(QFont.Weight.Medium)
        bold.setWeight(QFont.Weight.Bold)
        small.setPixelSize(theme.SMALL_FONT_SIZE)
        return name, bold, small

    def sizeHint(self, option, index):
        side = self.shelf.cover
        is_open = index.data(CRATE) is not None and index.data(CRATE) == self.shelf.open_name
        return QSize(max(MIN_WIDTH, side + (round(side * RECORD_SHIFT) if is_open else 0)), self.shelf.item_height())

    def paint(self, painter: QPainter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect, side = option.rect, self.shelf.cover
        cover = QRect(rect.left(), rect.top(), side, side)
        name, bold, small = self.fonts(option.font)
        crate = index.data(CRATE)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if crate is None:  # "New crate": a plain panel with its name
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(theme.RAISED if hover else theme.PANEL))
            painter.drawRoundedRect(QRectF(cover), theme.COVER_RADIUS, theme.COVER_RADIUS)
            painter.setFont(bold)
            painter.setPen(QColor(theme.INK))
            painter.drawText(cover.adjusted(6, 6, -6, -6), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                             NEW_CRATE)
        else:
            is_open = crate == self.shelf.open_name
            if is_open:  # an empty crate's record has a white label, as on unreleased pressings
                self.paint_record(painter, cover, theme.HONEY if index.data(COUNT) else theme.WHITE)
            icon = index.data(Qt.ItemDataRole.DecorationRole)
            if icon is not None:
                icon.paint(painter, cover)
            text = QRect(rect.left(), cover.bottom() + 1 + NAME_GAP, rect.width(), QFontMetrics(bold).height())
            painter.setFont(bold if is_open else name)
            painter.setPen(QColor(theme.INK))
            painter.drawText(text, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             QFontMetrics(painter.font()).elidedText(crate, Qt.TextElideMode.ElideRight, rect.width()))
            text.translate(0, text.height())
            text.setHeight(QFontMetrics(small).height())
            painter.setFont(small)
            painter.setPen(QColor(theme.MUTED))
            painter.drawText(text, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             count_text(index.data(COUNT) or 0))
        ring = None
        if index.row() == self.shelf.drop_row:  # tracks dragged over it
            ring = theme.HONEY
        elif option.state & QStyle.StateFlag.State_HasFocus and self.shelf.hasFocus():
            ring = theme.INK
        elif hover and crate is not None:
            ring = theme.STRONG_LINE
        if ring:
            width = theme.FOCUS + (1 if ring == theme.HONEY else 0)
            painter.setPen(QPen(QColor(ring), width))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            half = width / 2
            painter.drawRoundedRect(QRectF(cover).adjusted(half, half, -half, -half),
                                    theme.COVER_RADIUS, theme.COVER_RADIUS)
        painter.restore()

    @staticmethod
    def paint_record(painter: QPainter, cover: QRect, label=theme.HONEY):
        """A black record with grooves, right of the cover and mostly behind it."""
        side = cover.width()
        diameter = side * 102 / 112
        centre = QRectF(cover.left() + side * 58 / 112, cover.top() + side * 5 / 112, diameter, diameter).center()
        radius = diameter / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.WAX))
        painter.drawEllipse(centre, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(theme.GROOVE), 1))
        groove = radius - 4
        while groove > radius * 0.42:
            painter.drawEllipse(centre, groove, groove)
            groove -= max(2.5, radius / 14)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(label))
        painter.drawEllipse(centre, radius * 0.32, radius * 0.32)
        painter.setBrush(QColor(theme.WAX))
        painter.drawEllipse(centre, 2, 2)


class Shelf(QListWidget):
    """dropped(name or None, tracks): tracks dropped on a crate, or for a new one.
    menu_wanted(name or None, global point): right-click or the menu key on a sleeve.
    read_tracks(mime data) -> tracks: the rows dragged from a track list, [] for anything else.
    chosen(item): a sleeve clicked, or Enter on it (never both for one click, as itemClicked and
    itemActivated can be)."""

    chosen = Signal(object)

    def __init__(self, read_tracks, dropped, menu_wanted):
        super().__init__()
        self.read_tracks = read_tracks
        self.dropped = dropped
        self.menu_wanted = menu_wanted
        self.cover = COVER
        self.open_name: str | None = None  # the open crate, with its record out
        self.drop_row = -1  # the sleeve marked while tracks are dragged over the shelf
        self._crates: list[tuple[str, int]] = []
        self._icon_of = None
        self.setObjectName("shelf")
        self.setAccessibleName("Crates")
        self.setViewMode(QListView.ViewMode.ListMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Static)
        self.setSpacing(GAP // 2)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setDropIndicatorShown(False)
        self.setMouseTracking(True)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.setItemDelegate(ShelfDelegate(self))
        self._fix_height()
        self.itemClicked.connect(self.chosen.emit)

    # ---- sizes ----------------------------------------------------------------

    def item_height(self) -> int:
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.Bold)
        small = QFont(self.font())
        small.setPixelSize(theme.SMALL_FONT_SIZE)
        return self.cover + NAME_GAP + QFontMetrics(bold).height() + QFontMetrics(small).height()

    def _fix_height(self):
        self.setFixedHeight(self.item_height() + 2 * self.spacing() + SCROLL_BAR + 2)

    def set_compact(self, compact: bool):
        """Small covers in a low window."""
        cover = SMALL_COVER if compact else COVER
        if cover != self.cover:
            self.cover = cover
            self.setIconSize(QSize(cover, cover))
            self._fix_height()
            if self._icon_of is not None:  # the covers at the new size
                self.set_crates(self._crates, self.open_name, self._icon_of)
            self.doItemsLayout()
            self.keep_open_in_view()

    # ---- the crates -------------------------------------------------------------

    def set_crates(self, crates, open_name, icon_of):
        """crates: (name, track count) in shelf order. icon_of(name, size) -> QIcon."""
        self._crates, self._icon_of = list(crates), icon_of
        names = [name for name, _ in crates]
        shown = [self.item(row).data(CRATE) for row in range(self.count() - 1)]
        changed_open = open_name != self.open_name
        self.open_name = open_name
        if names != shown or self.count() != len(names) + 1:
            self.clear()
            for name, _ in crates:
                self.addItem(QListWidgetItem(name))
            new = QListWidgetItem(NEW_CRATE)
            new.setData(CRATE, None)
            new.setToolTip("A new crate; drop tracks here to put them in one")
            self.addItem(new)
        for row, (name, count) in enumerate(crates):
            item = self.item(row)
            item.setData(CRATE, name)
            item.setData(COUNT, count)
            item.setIcon(icon_of(name, self.cover))
            item.setToolTip(f"{name}: {count_text(count)}. Drop tracks here to add them")
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole,
                         count_text(count) + (", open" if name == open_name else ""))
        if changed_open:
            self.doItemsLayout()  # the open one is wider
        current = self.item_of(open_name)
        if current is not None and self.currentItem() is not current:
            self.setCurrentItem(current)
        self.viewport().update()
        if changed_open:
            self.keep_open_in_view()

    def item_of(self, name) -> QListWidgetItem | None:
        for row in range(self.count() - 1):
            if self.item(row).data(CRATE) == name:
                return self.item(row)
        return None

    def names(self) -> list[str]:
        return [self.item(row).data(CRATE) for row in range(self.count() - 1)]

    def keep_open_in_view(self):
        """After the layout: the open sleeve scrolled into view."""
        def scroll():  # scrollToItem() can stop a pixel short of it
            item = self.item_of(self.open_name)
            if item is None:
                return
            rect, bar = self.visualItemRect(item), self.horizontalScrollBar()
            room = self.viewport().width()
            if rect.left() < 0:
                bar.setValue(bar.value() + rect.left() - self.spacing())
            elif rect.right() >= room:
                bar.setValue(bar.value() + rect.right() - room + 1 + self.spacing())
        QTimer.singleShot(0, scroll)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.keep_open_in_view()

    # ---- mouse and keys ---------------------------------------------------------------

    def wheelEvent(self, event):
        """The wheel scrolls sideways (the shelf has no other direction)."""
        delta = event.angleDelta()
        step = delta.x() if abs(delta.x()) > abs(delta.y()) else delta.y()
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - step)
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.currentItem() is not None:
            self.chosen.emit(self.currentItem())
            event.accept()
            return
        super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        if event.reason() == event.Reason.Keyboard:  # the menu key: the sleeve with the focus
            item = self.currentItem()
            point = self.visualItemRect(item).center() if item is not None else QPoint(4, 4)
        else:
            point = event.pos()
            item = self.itemAt(point)
        self.menu_wanted(item.data(CRATE) if item is not None else None, self.viewport().mapToGlobal(point))
        event.accept()

    # ---- drops ------------------------------------------------------------------------

    def _mark(self, row: int):
        if row != self.drop_row:
            self.drop_row = row
            self.viewport().update()

    def target_row(self, point) -> int:
        """The sleeve a drop at point goes to: the one under it, else "New crate"."""
        item = self.itemAt(point)
        return self.row(item) if item is not None else self.count() - 1

    def dragEnterEvent(self, event):
        if self.read_tracks(event.mimeData()):
            event.acceptProposedAction()
            self._mark(self.target_row(event.position().toPoint()))
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dragLeaveEvent(self, event):
        self._mark(-1)
        super().dragLeaveEvent(event)

    def dropEvent(self, event):
        self._mark(-1)
        tracks = self.read_tracks(event.mimeData())
        if not tracks:
            event.ignore()
            return
        event.acceptProposedAction()
        item = self.itemAt(event.position().toPoint())
        name = item.data(CRATE) if item is not None else None
        # after the drag has ended: for a new crate a name dialog opens
        QTimer.singleShot(0, lambda: self.dropped(name, tracks))
