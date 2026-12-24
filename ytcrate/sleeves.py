"""Playlists as sleeves (issues/23-playlist-sleeves.md, design/genres.png): My playlists, Followed
and a genre's playlists in one grid, as many columns as fit (each at least MIN_WIDTH wide),
every sleeve with its cover, title, "channel, N tracks" and, for other channels' playlists, a
"Follow" / "Following" button.

A click or Return on a sleeve chooses it, the arrow keys move between sleeves. While the grid is
empty it says why (loading, nothing found, an error). One delegate paints every sleeve; the item's
text is the playlist's title (screen readers, tests), its data the yt.Playlist.

FlowLayout lays widgets out in rows that wrap, like the genre buttons above the grid."""

from PySide6.QtCore import QItemSelectionModel, QPoint, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QLayout, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate,
)

from . import theme

MIN_WIDTH = 220  # a sleeve is at least this wide; the columns share what is left over
GAP = 24  # between sleeves (twice the view's spacing)
TEXT_GAP = 10  # between cover, text and button
TITLE_SIZE = 17  # the playlist's title, in pixels
BUTTON_HEIGHT = 34  # "Follow" / "Following"
BUTTON_PADDING = 14
COVER_STEP = 32  # covers are drawn in steps of this size and scaled to fit: a resize draws few new ones
SCROLL_STEP = 40  # pixels per wheel step / arrow on the scroll bar
PLAYLIST = Qt.ItemDataRole.UserRole
FOLLOW, FOLLOWING = "Follow", "Following"
SLEEVE, BUTTON = "sleeve", "button"  # what a point hits (Sleeves.hit)


class SleeveDelegate(QStyledItemDelegate):
    def __init__(self, view):
        super().__init__(view)
        self.view = view

    def sizeHint(self, option, index):
        return QSize(self.view.sleeve_width, self.view.sleeve_height())

    def paint(self, painter: QPainter, option, index):
        view = self.view
        playlist = index.data(PLAYLIST)
        if playlist is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = option.rect
        side = rect.width()
        cover = QRect(rect.left(), rect.top(), side, side)
        pixmap = view.cover_of(playlist, -(-side // COVER_STEP) * COVER_STEP)
        painter.drawPixmap(QRectF(cover), pixmap, QRectF(pixmap.rect()))
        title_font, line_font, button_font = view.fonts()
        text = QRect(rect.left(), cover.bottom() + 1 + TEXT_GAP, side, QFontMetrics(title_font).height())
        painter.setFont(title_font)
        painter.setPen(QColor(theme.INK))
        painter.drawText(text, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(title_font).elidedText(index.data(Qt.ItemDataRole.DisplayRole) or "",
                                                             Qt.TextElideMode.ElideRight, side))
        text.translate(0, text.height())
        text.setHeight(QFontMetrics(line_font).height())
        painter.setFont(line_font)
        painter.setPen(QColor(theme.MUTED))
        painter.drawText(text, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         QFontMetrics(line_font).elidedText(view.line_of(playlist), Qt.TextElideMode.ElideRight, side))
        hover = view.hover if view.hover and view.hover[0] == index.row() else None
        if view.follow:
            following = bool(view.followed_of(playlist))
            button = QRectF(view.button_rect(rect, following)).adjusted(0.5, 0.5, -0.5, -0.5)
            on = hover is not None and hover[1] == BUTTON
            if following:
                fill, edge = (theme.RAISED_HOVER,) * 2 if on else (theme.RAISED,) * 2
            else:
                fill, edge = (theme.RAISED if on else None), theme.STRONG_LINE
            painter.setPen(QPen(QColor(edge), 1))
            painter.setBrush(QColor(fill) if fill else Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(button, theme.BUTTON_RADIUS, theme.BUTTON_RADIUS)
            painter.setFont(button_font)
            painter.setPen(QColor(theme.INK))
            painter.drawText(button, Qt.AlignmentFlag.AlignCenter, FOLLOWING if following else FOLLOW)
        ring = None
        if option.state & QStyle.StateFlag.State_HasFocus and view.hasFocus():
            ring = theme.INK
        elif hover is not None and hover[1] == SLEEVE:
            ring = theme.STRONG_LINE
        if ring:
            half = theme.FOCUS / 2
            painter.setPen(QPen(QColor(ring), theme.FOCUS))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(cover).adjusted(half, half, -half, -half),
                                    theme.COVER_RADIUS, theme.COVER_RADIUS)
        painter.restore()


class Sleeves(QListWidget):
    """cover_of(playlist, size) -> QPixmap; line_of(playlist) -> the text under the title;
    followed_of(playlist) -> bool, for the button (follow=True only); menu_wanted(playlist or None,
    global point): right-click or the menu key.
    chosen(item): a sleeve clicked, or Return on it. follow_clicked(item): its button clicked."""

    chosen = Signal(object)
    follow_clicked = Signal(object)

    def __init__(self, name, cover_of, line_of, menu_wanted, follow=False, followed_of=lambda p: False):
        super().__init__()
        self.cover_of, self.line_of, self.menu_wanted = cover_of, line_of, menu_wanted
        self.follow, self.followed_of = follow, followed_of
        self.sleeve_width = MIN_WIDTH
        self.note, self.note_error = "", False  # said in the grid while it is empty
        self.hover: tuple[int, str] | None = None  # (row, SLEEVE or BUTTON) under the mouse
        self._pressed: tuple[int, str] | None = None
        self.setObjectName("sleeves")
        self.setAccessibleName(name)
        self.setViewMode(QListView.ViewMode.ListMode)
        self.setFlow(QListView.Flow.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setSpacing(GAP // 2)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(SCROLL_STEP)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setMouseTracking(True)
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.setItemDelegate(SleeveDelegate(self))

    # ---- sizes ----------------------------------------------------------------

    def fonts(self) -> tuple[QFont, QFont, QFont]:
        """Title (17 px, 600), the line under it, the button (13 px, 600)."""
        title, line, button = QFont(self.font()), QFont(self.font()), QFont(self.font())
        title.setPixelSize(TITLE_SIZE)
        title.setWeight(QFont.Weight.DemiBold)
        button.setPixelSize(theme.SMALL_FONT_SIZE)
        button.setWeight(QFont.Weight.DemiBold)
        return title, line, button

    def sleeve_height(self) -> int:
        title, line, _ = self.fonts()
        height = self.sleeve_width + TEXT_GAP + QFontMetrics(title).height() + QFontMetrics(line).height()
        return height + (TEXT_GAP + BUTTON_HEIGHT if self.follow else 0)

    def columns(self) -> int:
        return max(1, self.room() // (MIN_WIDTH + GAP))

    def room(self) -> int:
        """The width the sleeves share, each with its gap. Room for the scroll bar is always kept
        (QListView keeps it too, so that it coming and going does not change the columns), and
        QListView starts a row one spacing in."""
        return self.contentsRect().width() - self.verticalScrollBar().sizeHint().width() - self.spacing()

    def _fit(self):
        width = max(MIN_WIDTH, self.room() // self.columns() - GAP)
        if width != self.sleeve_width:
            self.sleeve_width = width
            self.doItemsLayout()

    def resizeEvent(self, event):
        self._fit()
        super().resizeEvent(event)

    def button_rect(self, rect: QRect, following: bool) -> QRect:
        _, _, font = self.fonts()
        width = QFontMetrics(font).horizontalAdvance(FOLLOWING if following else FOLLOW) + 2 * BUTTON_PADDING
        return QRect(rect.left(), rect.bottom() + 1 - BUTTON_HEIGHT, width, BUTTON_HEIGHT)

    # ---- the playlists ----------------------------------------------------------

    def playlists(self) -> list:
        return [self.item(row).data(PLAYLIST) for row in range(self.count())]

    def set_playlists(self, playlists):
        """Shows these playlists. The same ones again (a title, a count, a picture changed) keep the
        scroll position, the sleeve with the focus and the order."""
        if [p.id for p in playlists] != [p.id for p in self.playlists()]:
            bar = self.verticalScrollBar()
            scrolled, current = bar.value(), self.currentItem()
            current = current.data(PLAYLIST).id if current is not None else None
            self.clear()
            for playlist in playlists:
                self.addItem(QListWidgetItem(playlist.title))
            self.doItemsLayout()
            for row, playlist in enumerate(playlists):
                if playlist.id == current:
                    self.setCurrentRow(row, QItemSelectionModel.SelectionFlag.NoUpdate)
            bar.setValue(scrolled)
        for row, playlist in enumerate(playlists):
            item = self.item(row)
            item.setText(playlist.title)
            item.setData(PLAYLIST, playlist)
            item.setToolTip(" · ".join(filter(None, [playlist.channel, playlist.genre])) or playlist.url)
        self.hover = None
        self.refresh()

    def refresh(self):
        """Counts, covers or what is followed changed: paint again."""
        for row in range(self.count()):
            item, line = self.item(row), self.line(row)
            if item.data(Qt.ItemDataRole.AccessibleDescriptionRole) != line:
                item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, line)
        self.viewport().update()

    def line(self, row: int) -> str:
        """The text under a sleeve's title."""
        return self.line_of(self.item(row).data(PLAYLIST))

    def set_note(self, text: str, error=False):
        """What the grid says while it is empty: loading, nothing found, an error."""
        self.note, self.note_error = text, error
        self.viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count() == 0 and self.note:
            painter = QPainter(self.viewport())
            painter.setPen(QColor(theme.ERROR if self.note_error else theme.MUTED))
            painter.drawText(self.viewport().rect().adjusted(GAP, GAP, -GAP, -GAP),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.note)
            painter.end()

    # ---- mouse and keys -----------------------------------------------------------

    def hit(self, point: QPoint) -> tuple[int, str] | None:
        """(row, SLEEVE or BUTTON) at a point in the viewport, None beside the sleeves."""
        item = self.itemAt(point)
        if item is None:
            return None
        rect, row = self.visualItemRect(item), self.row(item)
        if self.follow:
            if self.button_rect(rect, bool(self.followed_of(item.data(PLAYLIST)))).contains(point):
                return row, BUTTON
            title, line, _ = self.fonts()
            text_bottom = rect.top() + self.sleeve_width + TEXT_GAP + QFontMetrics(title).height() \
                + QFontMetrics(line).height()
            return (row, SLEEVE) if point.y() < text_bottom else None
        return row, SLEEVE

    def _set_hover(self, hover):
        if hover != self.hover:
            self.hover = hover
            self.viewport().update()

    def mousePressEvent(self, event):
        self._pressed = self.hit(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._set_hover(self.hit(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._set_hover(None)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        hit = self.hit(event.position().toPoint())
        pressed, self._pressed = self._pressed, None
        if event.button() != Qt.MouseButton.LeftButton or hit is None or hit != pressed:
            return
        item = self.item(hit[0])
        (self.follow_clicked if hit[1] == BUTTON else self.chosen).emit(item)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.currentItem() is not None:
            self.chosen.emit(self.currentItem())
            event.accept()
            return
        super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if self.currentItem() is None and self.count():
            self.setCurrentRow(0)

    def contextMenuEvent(self, event):
        if event.reason() == event.Reason.Keyboard:  # the menu key: the sleeve with the focus
            item = self.currentItem()
            point = self.visualItemRect(item).center() if item is not None else QPoint(4, 4)
        else:
            point = event.pos()
            item = self.itemAt(point)
        self.menu_wanted(item.data(PLAYLIST) if item is not None else None, self.viewport().mapToGlobal(point))
        event.accept()


class FlowLayout(QLayout):
    """Widgets in rows, left to right, a new row when one is full."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self._items = []
        self._gap = spacing

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _place(self, rect: QRect, move: bool) -> int:
        """Puts the items into rows within rect; the height they need."""
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line = area.x(), area.y(), 0
        for item in self._items:
            if item.isEmpty():
                continue
            size = item.sizeHint()
            if x > area.x() and x + size.width() > area.right() + 1:
                x, y, line = area.x(), y + line + self._gap, 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self._gap
            line = max(line, size.height())
        return y + line - rect.y() + margins.bottom()
