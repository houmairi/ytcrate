"""The window (issues/22-window.md): tabs on top (Crates, My playlists, Followed, Genres), the
crates as a shelf of sleeves, a title block above the tracks, a foot line with the messages.
Drag tracks onto a crate, or out to Mixxx."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import deque
from html import escape
from pathlib import Path

from PySide6.QtCore import (
    QByteArray, QEasingCurve, QItemSelectionModel, QMimeData, QProcess, QProcessEnvironment, QPropertyAnimation,
    QSettings, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal,
)
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
    QStackedWidget, QStatusBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import (
    covers, crates, shelf, index, mix, mixxx_sync, rekordbox, release, setline, system, theme, thumbs, tracklist, trackpanel, update, yt,
    ytdlp_fetch,
)
from .library import (
    MARK, Library, bpm_text, is_audio, own_tags, read_tags, real_genre, set_tags, video_id, whole_bpm, write_own,
)
from .emptycrate import EMPTY, FIRST, PICK, EmptyCrate
from .shelf import Shelf
from .sleeves import PLAYLIST, FlowLayout, Sleeves
from .titleblock import CREAM, FOG, HONEY, TitleBlock, summary
from .tracklist import ADD, BPM, CHANNEL, GENRE, HEADERS, KEY, LENGTH, NUMBER, STATUS, TITLE
from .setdial import SetStrip
from .trackpanel import TrackPanel

PARALLEL = 2
ATTEMPTS = 8
RETRY_PAUSE_MS = 1000
BULK = 5  # from this many waiting tracks on, pause between downloads ...
BULK_PAUSE_MS = 3000  # ... so that YouTube does not block us
ANALYSE_MAX = 20 * 60  # seconds; longer ones are DJ sets, without one BPM and key
COUNT_PROCESSES = 4  # parallel yt-dlp runs that fetch playlist track counts
TABS = [("crates", "Crates"), ("playlists", "My playlists"), ("followed", "Followed"), ("genres", "Genres")]
START_SIZE, MIN_SIZE = (1280, 860), (1000, 650)  # the window (issues/18-redesign.md)
COMPACT_BELOW = 900  # window height: below it the title block is one line, the shelf's covers small
FOLD_BELOW = 1200  # window width: below it the track panel is folded, a button at the right edge opens it
DIAL_FOLD_BELOW = 760  # window height: below it "How the set moves" is folded to its heading
SHELF_SLIDE_MS = 160  # the shelf sliding in while tracks are dragged in another tab
GENRE_FIELD = 240  # pixels: "Other genre" and "Extra words" beside the genre buttons
GENRE_GAP = 8  # between the genre buttons
THUMB_BATCH = 12  # thumbnails per helper run (thumbs.py loads a few of them at a time)
RED = QColor(theme.ERROR)  # errors
MIME_TRACKS = "application/x-ytcrate-tracks"  # rows dragged onto a crate: JSON of the tracks
MIXXX_SYNC_MS = 3000  # crates changed or Mixxx open: try to write them into Mixxx this often
UPDATE_MS = 6 * 60 * 60 * 1000  # look for updates this often (and at start)
YTDLP_RECHECK_S = 60 * 60  # after a download failed like an old yt-dlp: look for a new one at most this often
YTDLP_RELEASES = ytdlp_fetch.RELEASES
YTDLP_WAIT_MS = 30 * 1000  # Windows: downloads are running, look for a new yt-dlp again after this
# The downloadable app's data folder (main() sets it): updates keep their copies in <it>/update
data_folder: Path | None = None
NO_CHANNEL = "Set your channel to see your playlists here"
PICK_GENRE = "Pick a genre above, or type one under Other genre"
NO_FOLLOWED = "None yet: open a playlist from Genres or paste a link, then Follow"
FOUND = "found on YouTube"  # after the count of a search's or track radio's tracks
SET_CHANNEL = "Set your YouTube channel…"
# First start and About box: the user's part (README, "Legal")
LEGAL = (
    "Only download what you have the right to (your own uploads, Creative Commons, free"
    " downloads the artist offers, or with permission); YouTube's terms apply, and playing"
    " tracks in public needs the usual licences (GEMA, AKM …)."
)
NO_YTDLP = "yt-dlp not found: Options → Set up yt-dlp…"
NO_JS_RUNTIME = (
    "yt-dlp needs Deno (deno.com) or Node.js (nodejs.org) for YouTube: install one of them"
)
NOTATION_TIP = (
    "How BPM-and-key writing spells the key: Am (as Mixxx and Rekordbox show it) or the"
    " Camelot code 8A. Files already written keep theirs until written again"
)
DJ_SOFTWARE = {  # setting key -> (menu text, tooltip, on by default)
    "mixxx": ("Mixxx", "Crates and playlists \"ytcrate: …\" in Mixxx's library, written while Mixxx is closed", True),
    "rekordbox": ("Rekordbox (XML file)", f"Keeps <music folder>/{rekordbox.FILE_NAME} up to date for Rekordbox's"
                  " \"rekordbox xml\" sidebar; Rekordbox's own database is never touched", False),
}
REKORDBOX_HOWTO = (
    "<p>ytcrate keeps your crates in <b>{file}</b>, a rekordbox XML file. Rekordbox's own"
    " database is never touched.</p><p>Once in Rekordbox (6 or 7):</p><ol>"
    "<li>Preferences → View → Layout: tick <b>rekordbox xml</b>.</li>"
    "<li>Preferences → Advanced → Database → rekordbox xml → Imported Library: choose the"
    " file above.</li></ol><p>The crates are in the sidebar under rekordbox xml → ytcrate."
    " After a change in ytcrate, right-click rekordbox xml and refresh it. Drag a playlist"
    " into your collection or right-click it → Import Playlist to keep it.</p>"
    "<p>Rekordbox can't play Opus files: choose M4A, MP3, FLAC or AIFF under Options → File"
    " format.</p>"
)
COOKIES_TIP = (
    "yt-dlp reads YouTube's sign-in from this browser: needed for private playlists or when"
    " YouTube asks to sign in. Chrome (and Edge, Brave …) on Windows may refuse it"
    " (app-bound encryption); Firefox works there."
)


def dragged_tracks(data: QMimeData) -> list[yt.Track]:
    if not data.hasFormat(MIME_TRACKS):
        return []
    try:
        return [yt.Track.from_dict(d) for d in json.loads(bytes(data.data(MIME_TRACKS)).decode())]
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


class TrackTable(QTableWidget):
    """Rows whose file exists can be dragged out as files, any row onto a crate.
    In a crate, rows are dragged to another place to reorder them.
    Painted by tracklist.TrackDelegate; a click on Download, Retry or Find sends
    action(row, column) and neither selects nor starts a drag."""

    action = Signal(int, int)

    def __init__(self, file_of, track_of, dragging=lambda on: None):
        super().__init__(0, len(HEADERS))
        self.file_of = file_of  # row -> path or None
        self.track_of = track_of  # row -> yt.Track
        self.dragging = dragging  # dragging(True) when a drag of rows starts, dragging(False) after it
        self.reorder = None  # set while a crate is shown: reorder(rows, before_row)
        self.filled: set[int] = set()  # rows whose key chip is filled (fits the selected track)
        self.pressed = None  # (row, column) of a button cell pressed, until the mouse is let go
        self.hover_row = -1  # the row under the mouse, lit up whole
        self.delegate = tracklist.TrackDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setHorizontalHeaderLabels(HEADERS)
        for column in range(len(HEADERS)):
            align = Qt.AlignmentFlag.AlignRight if column in tracklist.RIGHT else (
                Qt.AlignmentFlag.AlignHCenter if column == KEY else Qt.AlignmentFlag.AlignLeft
            )
            self.horizontalHeaderItem(column).setTextAlignment(align | Qt.AlignmentFlag.AlignVCenter)
        rows = self.verticalHeader()
        rows.hide()
        rows.setMinimumSectionSize(tracklist.ROW_HEIGHT)
        rows.setDefaultSectionSize(tracklist.ROW_HEIGHT)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.setShowGrid(False)
        self.setAlternatingRowColors(False)
        self.setWordWrap(False)
        self.setMouseTracking(True)  # hover, and the hand over buttons
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setSectionResizeMode(TITLE, QHeaderView.ResizeMode.Stretch)
        for column, width in tracklist.WIDTHS.items():
            self.setColumnWidth(column, width)
        self.found = None  # set_found(): a search or track radio
        self.set_found(False)
        self.note = tracklist.ListNote(self.viewport())  # searching, nothing found, an error

    def set_found(self, found: bool):
        """A search or track radio: 48 px rows of title, channel, length, status and "Add to crate"
        (issues/26-search-empty.md); other lists: every column but that button."""
        if found == self.found:
            return
        self.found = found
        self.setRowCount(0)  # the rows take the new height
        self.verticalHeader().setDefaultSectionSize(tracklist.FOUND_ROW_HEIGHT if found else tracklist.ROW_HEIGHT)
        for column in range(len(HEADERS)):
            hidden = column in tracklist.FOUND_HIDDEN if found else column == ADD
            self.setColumnHidden(column, hidden)

    def set_note(self, text: str, retry=None):
        self.note.set_note(text, retry)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.note.setGeometry(self.viewport().rect())

    def button_at(self, position) -> tuple[int, int] | None:
        """(row, column) if position is on Download, Retry or Find."""
        index = self.indexAt(position)
        if not index.isValid() or self.isRowHidden(index.row()):
            return None
        rect = self.delegate.button_rect(self.visualRect(index), index)
        return (index.row(), index.column()) if rect is not None and rect.contains(position) else None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and (cell := self.button_at(event.position().toPoint())):
            self.pressed = cell
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.pressed is not None:
            event.accept()  # no drag and no rubber band from a button
            return
        position = event.position().toPoint()
        self.set_hover(self.rowAt(position.y()))
        on_button = self.button_at(position) is not None
        self.viewport().setCursor(Qt.CursorShape.PointingHandCursor if on_button else Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.set_hover(-1)
        super().leaveEvent(event)

    def set_hover(self, row: int):
        if row != self.hover_row:
            self.hover_row = row
            self.viewport().update()

    def mouseReleaseEvent(self, event):
        if self.pressed is not None:
            cell, self.pressed = self.pressed, None
            event.accept()
            if event.button() == Qt.MouseButton.LeftButton and self.button_at(event.position().toPoint()) == cell:
                self.action.emit(*cell)
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.button_at(event.position().toPoint()) is not None:
            event.accept()  # the first click did it already
            return
        super().mouseDoubleClickEvent(event)

    def rows(self) -> list[int]:
        """Selected rows that are shown (Ctrl+A also selects the ones a filter hides)."""
        return sorted({i.row() for i in self.selectedIndexes() if not self.isRowHidden(i.row())})

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction

    def mimeData(self, items):
        rows = sorted({i.row() for i in items if not self.isRowHidden(i.row())})
        paths = [self.file_of(row) for row in rows]
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths if p])
        tracks = [self.track_of(row).to_dict() for row in rows]
        data.setData(MIME_TRACKS, QByteArray(json.dumps(tracks).encode()))
        return data

    def startDrag(self, actions):
        if self.rows():  # copy only: a move would make Qt delete the dragged rows
            self.dragging(True)
            try:
                super().startDrag(Qt.DropAction.CopyAction)  # returns when the drag has ended
            finally:
                self.dragging(False)

    def _own_drag(self, event) -> bool:
        return self.reorder is not None and event.source() is self

    def dragEnterEvent(self, event):
        event.acceptProposedAction() if self._own_drag(event) else event.ignore()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        if not self._own_drag(event):
            event.ignore()
            return
        y = event.position().toPoint().y()
        row = self.rowAt(y)
        if row < 0:
            row = self.rowCount()
        elif y > self.visualRect(self.model().index(row, 0)).center().y():
            row += 1
        event.acceptProposedAction()
        self.reorder(self.rows(), row)


class ChannelDialog(QDialog):
    """Asks for the own YouTube channel; first=True offers "Skip" (= no channel)."""

    def __init__(self, parent, current: str = "", first: bool = False):
        super().__init__(parent)
        self.setWindowTitle("My YouTube channel")
        self.url: str | None = None  # the normalised answer once accepted ("" = none)
        intro = (
            "Your YouTube channel: its playlists show under \"My playlists\".\n"
            "Type its @handle (e.g. @Roktoru) or paste a link to it."
        )
        if first:
            intro += "\nSkip it to use ytcrate without one; Options changes it later."
        else:
            intro += "\nLeave it empty for none."
        self.field = QLineEdit(yt.channel_name(current), placeholderText="@handle or channel link")
        self.field.setClearButtonEnabled(True)
        self.field.setMinimumWidth(360)
        self.error = QLabel()
        self.error.setStyleSheet(f"color: {RED.name()}")
        self.error.hide()
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        self.buttons.accepted.connect(self.accept)
        if first:
            skip = self.buttons.addButton("Skip", QDialogButtonBox.ButtonRole.RejectRole)
            skip.clicked.connect(self.skip)
        else:
            self.buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
            self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(intro))
        layout.addWidget(self.field)
        layout.addWidget(self.error)
        layout.addWidget(self.buttons)

    def accept(self):
        url = yt.channel_url(self.field.text())
        if url is None:
            self.error.setText("Not a channel: type @handle or paste a youtube.com/@… link")
            self.error.show()
            return
        self.url = url
        super().accept()

    def skip(self):
        self.url = ""
        super().accept()


class YtdlpDialog(QDialog):
    """Sets up yt-dlp: says what is downloaded from where, then fetches and checks it."""

    releases = ytdlp_fetch.RELEASES  # tests point it at a local folder

    def __init__(self, parent, folder: Path, missing: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Set up yt-dlp")
        self.folder = Path(folder)
        self.process: QProcess | None = None
        self.path: str | None = None  # the installed yt-dlp once done
        name = ytdlp_fetch.asset()
        if missing:
            intro = "ytcrate uses yt-dlp to download, and none was found on this computer."
        else:
            intro = "ytcrate uses yt-dlp to download."
        if name:
            intro += (
                f"<p>Download <b>{escape(name)}</b>, the standalone yt-dlp for this system, from its"
                f" official releases at <a href='{ytdlp_fetch.PROJECT}/releases'>github.com/yt-dlp/yt-dlp</a>"
                f" (about 25-40 MB)? Its SHA-256 checksum is checked against the release's"
                f" {ytdlp_fetch.SUMS}, then it goes to<br><code>{escape(str(self.folder))}</code>.</p>"
                "<p>yt-dlp is a separate free program with its own licences, not part of ytcrate."
                " A newer yt-dlp you install yourself is used instead.</p>"
            )
        else:
            intro += "<p>yt-dlp has no standalone binary for this system.</p>"
        intro += f"<p>{self.manual_hint()}</p>"
        if yt.js_runtime() is None:
            intro += f"<p>{escape(NO_JS_RUNTIME)}.</p>"
        self.text = QLabel(intro)
        self.text.setWordWrap(True)
        self.text.setOpenExternalLinks(True)
        self.text.setMinimumWidth(460)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.error = QLabel()
        self.error.setWordWrap(True)
        self.error.setOpenExternalLinks(True)
        self.error.setStyleSheet(f"color: {RED.name()}")
        self.error.hide()
        self.buttons = QDialogButtonBox()
        self.download = self.buttons.addButton("Download", QDialogButtonBox.ButtonRole.AcceptRole)
        self.download.setEnabled(bool(name))
        self.download.clicked.connect(self.start)
        self.close_button = self.buttons.addButton("Not now", QDialogButtonBox.ButtonRole.RejectRole)
        self.close_button.clicked.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.text)
        layout.addWidget(self.bar)
        layout.addWidget(self.error)
        layout.addWidget(self.buttons)

    @staticmethod
    def manual_hint() -> str:
        return (
            f"You can also install it yourself (<a href='{ytdlp_fetch.INSTALL_HELP}'>how</a>,"
            " e.g. with pip or your package manager) and start ytcrate again."
        )

    def start(self):
        self.error.hide()
        self.download.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        process = self.process = QProcess(self)
        process.setWorkingDirectory(str(update.ROOT))

        def read():
            while process.canReadLine():
                line = bytes(process.readLine()).decode("utf-8", "replace").strip()
                if line.startswith(ytdlp_fetch.PROGRESS):
                    self.bar.setValue(int(line[len(ytdlp_fetch.PROGRESS):].rstrip("%") or 0))
                elif line.startswith(ytdlp_fetch.DONE):
                    self.path = line[len(ytdlp_fetch.DONE):]

        def finished(*_):
            read()
            err = bytes(process.readAllStandardError()).decode("utf-8", "replace").strip()
            self.process = None
            process.deleteLater()
            if self.path and process.exitCode() == 0:
                yt.ytdlp_info(refresh=True)
                self.accept()
            else:
                self.failed(err.splitlines()[-1] if err else "the download stopped")

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        program, *args = system.helper("ytdlp_fetch", str(self.folder), self.releases)
        process.start(program, args)

    def failed(self, message: str):
        self.bar.hide()
        self.error.setText(
            f"yt-dlp could not be set up: {escape(message)}<br>Try again later, or install it"
            f" yourself (<a href='{ytdlp_fetch.INSTALL_HELP}'>how</a>)."
        )
        self.error.show()
        self.download.setText("Try again")
        self.download.setEnabled(True)

    def reject(self):
        if self.process is not None:
            _kill(self.process)
            self.process = None
        super().reject()


class Window(QMainWindow):
    def __init__(self, music: Path, settings: QSettings, mixxx_db: Path | None = None):
        super().__init__()
        self.music = Path(music)
        self.settings = settings
        self.library = Library(self.music)
        self.library.scan()
        self.index = index.TrackIndex(self.music / index.INDEX_NAME)
        self.mixxx = index.Mixxx(mixxx_db or index.MIXXX_DB)
        self.mixxx_running = mixxx_sync.running
        self.mixxx_pending = True  # crates not written into Mixxx's library yet
        self.rekordbox_pending = True  # crates not written into the rekordbox XML yet
        # file -> the genre "Set genre…" overwrote, until Mixxx has the new one (kept across runs)
        self.replaced_genres: dict[str, str] = self._load_replaced()
        self.read_mixxx()
        self.tracks: list[yt.Track] = []
        self.row_values: list[tuple[float | None, str] | None] = []  # BPM and key by row, as refresh() saw them
        self.current: yt.Playlist | None = None  # the playlist in the track table
        self.crates: dict[str, crates.Crate] = {}  # by name
        self.crate: crates.Crate | None = None  # the crate in the track table
        self.mix_seed: yt.Track | None = None  # "Mixes with this track": only rows that fit it show
        self.mix_left_out: list[yt.Track] = []  # rows hidden for lack of BPM or key
        self.state: dict[str, tuple[str, str]] = {}  # video id -> (status, tooltip)
        self.queue: deque[yt.Track] = deque()
        self.running: dict[str, QProcess] = {}
        self.listing: QProcess | None = None
        self.radio_processes: list[QProcess] = []  # the extra mixes of a track radio
        self.playlists_process: QProcess | None = None
        self.genre_playlists: list[yt.Playlist] = []
        self.genre_heading = ""  # the genre and extra words searched
        self.genre_chosen = ""  # the genre of them
        self.genre_error = False  # genre_note is an error
        self.genre_note = ""  # instead of the number of playlists: looking, or an error
        self.genre_process: QProcess | None = None
        self.count_processes: list[QProcess] = []
        self.update_process: QProcess | None = None
        self.ytdlp_update: QProcess | None = None
        self.ytdlp_update_at = -YTDLP_RECHECK_S  # time.monotonic() of the last look after a failure
        self.restart = False  # main() starts ytcrate again after the window has closed
        self.go_back = False  # main() puts the previous version in place (Windows, macOS)
        self.paused = False  # between two bulk downloads
        self.to_analyse: deque[yt.Track] = deque()  # BPM and key wanted; the first one is running
        self.analysis: QProcess | None = None
        self.covers = covers.Covers(settings, covers_folder())
        self.thumb_process: QProcess | None = None  # thumbs.py loading playlist thumbnails
        self.temp = Path(tempfile.mkdtemp(prefix="ytcrate-"))
        self.place: str | None = None  # the tab shown (TABS), None for a search or a track radio
        self.open_name = self.settings.value("crate", "", type=str) or ""  # the open crate, kept
        self.drag_shelf = False  # the shelf is out because tracks are dragged in another tab
        self._build()
        self.setAcceptDrops(True)  # a file from Mixxx or ~/Music: its similar tracks
        self.load_crates()
        self.sync_dj()
        self.load_playlists()
        tab = self.settings.value("tab", "crates", type=str)
        self.show_tab(tab if tab in dict(TABS) else "crates")

    # ---- window ---------------------------------------------------------

    def _build(self):
        self.setWindowTitle("ytcrate")
        self.setMinimumSize(*MIN_SIZE)
        size = self.settings.value("window_size")
        self.resize(size if isinstance(size, QSize) and size.isValid() else QSize(*START_SIZE))

        self.search = QLineEdit(placeholderText="Search YouTube, paste a link or drop a file")
        self.search.setAccessibleName("Search")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.run_search)

        menu_button = QPushButton("Options")
        menu = QMenu(menu_button)
        menu.setToolTipsVisible(True)
        self.channel_action = menu.addAction("My YouTube channel…", lambda: self.ask_channel())
        self.cookie_menu = menu.addMenu("Use cookies from")
        self.cookie_menu.setToolTipsVisible(True)
        self.cookie_menu.menuAction().setToolTip(COOKIES_TIP)
        self.cookie_actions = QActionGroup(self.cookie_menu)
        chosen = self.cookie_browser
        for browser, name in [("", "None"), *yt.COOKIE_BROWSERS.items()]:
            action = self.cookie_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(browser == chosen)
            action.setData(browser)
            action.setToolTip(COOKIES_TIP)
            self.cookie_actions.addAction(action)
        self.cookie_actions.triggered.connect(lambda action: self.set_cookie_browser(action.data()))
        self.format_menu = menu.addMenu("File format")
        self.format_menu.setToolTipsVisible(True)
        self.format_menu.menuAction().setToolTip("For new downloads; files already there stay as they are")
        self.format_actions = QActionGroup(self.format_menu)
        chosen = self.audio_format
        for key, (name, tip, _) in yt.FORMATS.items():
            action = self.format_menu.addAction(name + (" (default)" if key == yt.DEFAULT_FORMAT else ""))
            action.setCheckable(True)
            action.setChecked(key == chosen)
            action.setData(key)
            action.setToolTip(tip)
            self.format_actions.addAction(action)
        self.format_actions.triggered.connect(lambda action: self.set_audio_format(action.data()))
        self.notation_menu = menu.addMenu("Key notation in files")
        self.notation_menu.setToolTipsVisible(True)
        self.notation_menu.menuAction().setToolTip(NOTATION_TIP)
        self.notation_actions = QActionGroup(self.notation_menu)
        chosen = self.key_notation
        for key, name in mix.NOTATIONS.items():
            action = self.notation_menu.addAction(name + (" (default)" if key == mix.DEFAULT_NOTATION else ""))
            action.setCheckable(True)
            action.setChecked(key == chosen)
            action.setData(key)
            action.setToolTip(NOTATION_TIP)
            self.notation_actions.addAction(action)
        self.notation_actions.triggered.connect(lambda action: self.set_key_notation(action.data()))
        self.dj_menu = menu.addMenu("DJ software")
        self.dj_menu.setToolTipsVisible(True)
        self.dj_menu.menuAction().setToolTip("Where your crates show up")
        self.dj_actions = {}
        for key, (name, tip, _) in DJ_SOFTWARE.items():
            action = self.dj_menu.addAction(name)
            action.setCheckable(True)
            action.setChecked(self.dj_on(key))
            action.setToolTip(tip)
            action.toggled.connect(lambda on, key=key: self.set_dj(key, on))
            self.dj_actions[key] = action
        self.dj_menu.addSeparator()
        self.dj_menu.addAction("How to see the crates in Rekordbox…", self.show_rekordbox_howto)
        menu.addAction("Reload playlists and music folder", self.reload)
        menu.addAction("Cancel waiting downloads and analyses", self.cancel_waiting)
        menu.addSeparator()
        self.auto_update = QAction("Update automatically", menu, checkable=True)
        self.auto_update.setChecked(self.settings.value("auto_update", True, type=bool))
        self.auto_update.toggled.connect(lambda on: self.settings.setValue("auto_update", on))
        menu.addAction(self.auto_update)
        menu.addAction("Check for updates now", self.check_updates)
        self.back_action = menu.addAction("Go back to the previous version", self.go_back_version)
        menu.aboutToShow.connect(self._show_back_action)
        self._show_back_action()
        menu.addAction("Set up yt-dlp…", lambda: self.setup_ytdlp(missing=False))
        menu.addSeparator()
        menu.addAction("About ytcrate…", self.show_about)
        menu_button.setMenu(menu)
        logo = QLabel("ytcrate")
        logo.setObjectName("logo")
        top = QHBoxLayout()
        top.setSpacing(4)
        top.addWidget(logo)
        self.tab_buttons: dict[str, QPushButton] = {}
        for number, (place, text) in enumerate(TABS, 1):
            button = theme.kind(QPushButton(text), theme.TAB)
            button.setCheckable(True)
            button.setToolTip(f"{text} (Ctrl+{number})")
            button.clicked.connect(lambda _=False, p=place: self.show_tab(p))
            QShortcut(QKeySequence(f"Ctrl+{number}"), self, lambda p=place: self.show_tab(p, focus=True))
            self.tab_buttons[place] = button
            top.addWidget(button)
        top.addSpacing(10)
        top.addWidget(self.search, 1)
        top.addSpacing(10)
        top.addWidget(menu_button)
        QShortcut(QKeySequence("Ctrl+L"), self, self._focus_search)
        QShortcut(QKeySequence.StandardKey.Find, self, self._focus_search)
        QShortcut(QKeySequence.StandardKey.New, self, lambda: self.new_crate(open_it=True))

        # ---- the crate shelf
        self.shelf = Shelf(dragged_tracks, self._dropped_on_crates, self.crate_menu)
        self.shelf.chosen.connect(self._shelf_clicked)
        for key, slot in (
            (QKeySequence(Qt.Key.Key_F2), lambda: self._on_shelf(self.rename_crate)),
            (QKeySequence.StandardKey.Delete, lambda: self._on_shelf(self.delete_crate)),
        ):
            action = QAction(self.shelf, shortcut=key)
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            action.triggered.connect(slot)
            self.shelf.addAction(action)
        self.shelf_box = QWidget()  # slides open while tracks are dragged in another tab
        box = QVBoxLayout(self.shelf_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.shelf)
        self.shelf_slide = QPropertyAnimation(self.shelf_box, b"maximumHeight", self)
        self.shelf_slide.setDuration(SHELF_SLIDE_MS)
        self.shelf_slide.setEasingCurve(QEasingCurve.Type.OutCubic)

        # ---- My playlists, Followed, Genres: sleeves
        self.followed_ids: set[str] = set()  # ids of the followed playlists, as last saved
        self.counts: dict[str, int | None] = {}  # playlist id -> track count, None: not found
        self.counting: set[str] = set()  # ids whose count is being fetched
        self.own_list = Sleeves("My playlists", self.covers.cover, self.sleeve_line, self._own_menu)
        self.own_list.chosen.connect(self.open_playlist)
        self.no_channel = QWidget()  # instead of the sleeves while there is no channel
        hint = QVBoxLayout(self.no_channel)
        hint.addStretch(1)
        hint.addWidget(QLabel(NO_CHANNEL), 0, Qt.AlignmentFlag.AlignHCenter)
        self.set_channel_button = theme.kind(QPushButton("Set your YouTube channel…"), theme.MAIN)
        self.set_channel_button.clicked.connect(lambda: self.ask_channel())
        hint.addWidget(self.set_channel_button, 0, Qt.AlignmentFlag.AlignHCenter)
        hint.addStretch(2)
        self.no_channel.hide()
        self.own_page = QWidget()
        own = QVBoxLayout(self.own_page)
        own.setContentsMargins(0, 0, 0, 0)
        own.addWidget(self.own_list)
        own.addWidget(self.no_channel)

        self.followed = Sleeves("Followed playlists", self.covers.cover, self.sleeve_line, self._playlist_menu,
                                follow=True, followed_of=self.is_followed)
        self.followed.chosen.connect(self.open_followed)
        self.followed.follow_clicked.connect(lambda item: self.toggle_follow(item.data(PLAYLIST)))
        self.followed_page = self.followed
        self.show_followed()

        # the genres above the panel, the chosen one in honey; their playlists in the panel
        self.genres = QWidget()
        self.genres.setAccessibleName("Genres")
        flow = FlowLayout(self.genres, spacing=GENRE_GAP)
        flow.setContentsMargins(10, 0, 10, 0)
        self.genre_buttons: dict[str, QPushButton] = {}
        for genre in yt.GENRES:
            button = theme.kind(QPushButton(genre.replace("&", "&&")), theme.GENRE)  # "&" is no shortcut
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, g=genre: self.open_genre(g))
            self.genre_buttons[genre] = button
            flow.addWidget(button)
        self.genre_field = QLineEdit(placeholderText="Other genre, then Enter")
        self.genre_field.setAccessibleName("Other genre")
        self.genre_field.setClearButtonEnabled(True)
        self.genre_field.returnPressed.connect(lambda: self.open_genre(self.genre_field.text()))
        self.extra_field = QLineEdit(placeholderText="Extra words: 2026, melodic …")
        self.extra_field.setAccessibleName("Extra words")
        self.extra_field.setClearButtonEnabled(True)
        self.extra_field.setText(self.settings.value("genre_extra", "", type=str))
        self.extra_field.textChanged.connect(lambda text: self.settings.setValue("genre_extra", text))
        self.extra_field.returnPressed.connect(self._reopen_genre)
        for field in (self.genre_field, self.extra_field):
            field.setFixedWidth(GENRE_FIELD)
            flow.addWidget(field)
        self.genres.hide()

        self.results = Sleeves("Playlists of the genre", self.covers.cover, self.sleeve_line, self._playlist_menu,
                               follow=True, followed_of=self.is_followed)
        self.results.chosen.connect(lambda item: self.open_genre_playlist(self.results.row(item)))
        self.results.follow_clicked.connect(lambda item: self.toggle_follow(item.data(PLAYLIST)))
        self.results.set_note(PICK_GENRE)
        self.genre_page = self.results

        # ---- the tracks
        self.table = TrackTable(self.file_of_row, lambda row: self.tracks[row], self._dragging)
        self.table.setAccessibleName("Tracks")
        self.table.doubleClicked.connect(lambda index: self.activate(index.row()))
        self.table.customContextMenuRequested.connect(self.context_menu)
        self.table.action.connect(self.cell_clicked)
        self.table.itemSelectionChanged.connect(self.update_chips)
        self.table.currentCellChanged.connect(lambda *_: self.update_chips())
        download = QAction("Download", self.table, shortcut=QKeySequence(Qt.Key.Key_Return))
        download.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        download.triggered.connect(self.download_selected)
        self.table.addAction(download)
        for key, slot in (
            (QKeySequence.StandardKey.Delete, self.remove_from_crate),
            (QKeySequence("Ctrl+Up"), lambda: self.move_selected(-1)),
            (QKeySequence("Ctrl+Down"), lambda: self.move_selected(1)),
        ):
            action = QAction(self.table, shortcut=key)
            action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            action.triggered.connect(slot)
            self.table.addAction(action)

        # ---- the title block: name, what is known, the buttons that fit the list
        self.title = TitleBlock()
        self.title_note = ""  # instead of the summary: loading, an error, a hint
        self.findable_rows = 0
        self.found_words = ""  # after the count in the summary: "found on YouTube" for a search
        self.back_page: QWidget | None = None  # where "← Playlists" goes
        self.back = QPushButton("← Playlists")
        self.back.setToolTip("Back to the playlists (Alt+Left)")
        self.back.clicked.connect(self.back_to_list)
        QShortcut(QKeySequence(Qt.Modifier.ALT | Qt.Key.Key_Left), self, self.back_to_list)
        self.follow_button = QPushButton("Follow")
        self.follow_button.setToolTip("Keep this playlist under Followed")
        self.follow_button.clicked.connect(lambda: self.toggle_follow(self.current))
        self.find_button = QPushButton("Find BPM and key")
        self.find_button.clicked.connect(lambda: self.analyse(self.without_bpm(self.shown_tracks())))
        self.missing = theme.kind(QPushButton("Download missing"), theme.MAIN)
        self.missing.clicked.connect(self.download_missing)
        for button in (self.back, self.follow_button, self.find_button, self.missing):
            button.hide()
            self.title.add_button(button)

        self.mix_label = QLabel()
        self.mix_find = theme.kind(QPushButton(), theme.OUTLINE)
        self.mix_find.setToolTip("Find BPM and key of the tracks left out; they show up if they fit")
        self.mix_find.clicked.connect(lambda: self.analyse(self.mix_left_out))
        self.mix_all = theme.kind(QPushButton("Show all"), theme.OUTLINE)
        self.mix_all.clicked.connect(self.show_all)
        self.mix_bar = QWidget()
        mix_row = QHBoxLayout(self.mix_bar)
        mix_row.setContentsMargins(24, 10, 24, 0)
        mix_row.addWidget(self.mix_label, 1)
        mix_row.addWidget(self.mix_find)
        mix_row.addWidget(self.mix_all)
        self.mix_bar.hide()

        # ---- how the set moves: a crate's tempo and keys on a dial
        self.set_strip = SetStrip()
        self.set_strip.dial.chosen.connect(self.select_track_row)
        self.set_strip.folded_changed.connect(self._dial_folded)
        self.dial_folded = self.settings.value("dial_folded", False, type=bool)  # by hand, kept
        self.dial_small_open = False  # unfolded by hand below DIAL_FOLD_BELOW px height
        self.set_strip.hide()

        # ---- an empty crate, or no crates: where tracks can be dropped
        self.empty_crate = EmptyCrate(dragged_tracks)
        self.empty_crate.dropped.connect(self._dropped_on_empty)
        for button in (self.empty_crate.main, self.empty_crate.second):
            button.clicked.connect(lambda _=False, b=button: self._empty_action(b.text()))
        self.stack = QStackedWidget()
        for page in (self.table, self.own_page, self.followed_page, self.genre_page, self.empty_crate):
            self.stack.addWidget(page)

        # ---- the foot line: messages, Mixxx and Rekordbox, "Updated: restart"
        self.foot = QStatusBar()
        self.foot.setObjectName("foot")
        self.foot.style().unpolish(self.foot)  # QStatusBar polishes itself before it has its name
        self.foot.style().polish(self.foot)
        self.foot.setSizeGripEnabled(False)
        self.foot.showMessage(f"{len(self.library.files)} tracks from YouTube in {self.music}")
        self.mixxx_label = QLabel()
        self.foot.addPermanentWidget(self.mixxx_label)
        self.mixxx_timer = QTimer(self, interval=MIXXX_SYNC_MS)
        self.mixxx_timer.timeout.connect(self.sync_dj)
        self.rekordbox_label = QLabel()
        self.foot.addPermanentWidget(self.rekordbox_label)
        self.restart_button = theme.kind(QPushButton("Updated: restart"), theme.MAIN)
        self.restart_button.clicked.connect(self.restart_updated)
        self.restart_button.hide()
        self.foot.addPermanentWidget(self.restart_button)
        self.update_timer = QTimer(self, interval=UPDATE_MS)
        self.update_timer.timeout.connect(self.auto_check)

        # ---- the track panel: the selected track as a record, and what mixes with it
        self.track_panel = TrackPanel()
        self.panel_track: yt.Track | None = None  # the track it shows
        self.panel_open = False  # unfolded by hand in a narrow window
        self.track_panel.mix_chosen.connect(self.select_track_row)
        buttons = self.track_panel.buttons
        on_track = {
            trackpanel.DOWNLOAD: lambda t: self.download([t]),
            trackpanel.FIND: lambda t: self.analyse([t]),
            trackpanel.SIMILAR: self.open_radio,
            trackpanel.GENRE: lambda t: self.ask_genre([t]),
            trackpanel.TAGS: lambda t: self.write_bpm_key([t]),
            trackpanel.YOUTUBE: lambda t: QDesktopServices.openUrl(QUrl(t.url)),
        }
        for key, slot in on_track.items():
            buttons[key].clicked.connect(lambda _=False, slot=slot: self.panel_track and slot(self.panel_track))
        self.panel_crates = QMenu(buttons[trackpanel.ADD])
        self.panel_crates.aboutToShow.connect(
            lambda: self.fill_crate_menu(self.panel_crates, [self.panel_track] if self.panel_track else [])
        )
        buttons[trackpanel.ADD].setMenu(self.panel_crates)
        self.panel_fold = QPushButton("‹")
        self.panel_fold.setObjectName("panelFold")
        self.panel_fold.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.panel_fold.clicked.connect(self.toggle_panel)

        panel = QFrame()
        panel.setObjectName("panel")
        inside = QVBoxLayout(panel)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(0)
        inside.addWidget(self.title)
        inside.addWidget(self.mix_bar)
        lists = QVBoxLayout()
        lists.setContentsMargins(12, 12, 12, 0)
        lists.setSpacing(0)
        lists.addWidget(self.set_strip)
        lists.addWidget(self.stack)
        inside.addLayout(lists, 1)
        inside.addWidget(self.foot)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        layout.addLayout(top)
        below = QHBoxLayout()
        below.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(12)
        left.addWidget(self.shelf_box)
        left.addWidget(self.genres)
        left.addWidget(panel, 1)
        below.addLayout(left, 1)
        below.addWidget(self.panel_fold)
        below.addWidget(self.track_panel)
        layout.addLayout(below, 1)
        self.setCentralWidget(central)
        self._fit_size()
        self.search.setFocus()

    def statusBar(self) -> QStatusBar:
        """The foot line in the panel, where the status bar was."""
        return self.foot

    def _focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def _fit_size(self):
        """Below COMPACT_BELOW px height: a one-line title block and small covers on the shelf."""
        compact = self.height() < COMPACT_BELOW
        self.title.set_compact(compact)
        self.shelf.set_compact(compact)
        self.track_panel.set_compact(compact)
        self.empty_crate.set_compact(compact)
        self._fold_dial()
        self._place_panel()
        if self.shelf_slide.state() != QPropertyAnimation.State.Running:
            self.shelf_box.setMaximumHeight(self.shelf.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_size()

    # ---- tabs -------------------------------------------------------------

    def _set_tab(self, place: str | None, searched=False):
        """Mark the tab (None: a search or track radio, no tab) and show the shelf on Crates.
        searched: the search field's results show, it has a honey border meanwhile."""
        self.place = place
        if bool(self.search.property("shown")) != searched:
            self.search.setProperty("shown", searched)
            self.search.style().unpolish(self.search)
            self.search.style().polish(self.search)
        for key, button in self.tab_buttons.items():
            button.setChecked(key == place)
        if place is not None:
            self.settings.setValue("tab", place)
        self._show_shelf(place == "crates" or self.drag_shelf)
        self.genres.setVisible(place == "genres")

    def show_tab(self, place: str, focus=False):
        """A tab with what it shows first: the open crate, the playlists, the genres."""
        self._set_tab(place)
        if place == "crates":
            if self.open_name in self.crates:
                self.open_crate(self.open_name)
            else:
                self._show_no_crate()
        else:
            self._show_page({"playlists": self.own_page, "followed": self.followed_page,
                             "genres": self.genre_page}[place])
        if focus:  # by keyboard: into the tab's list
            chosen = self.genre_buttons.get(self.genre_chosen, self.genre_buttons[yt.GENRES[0]])
            {"crates": self.shelf, "playlists": self.own_list, "followed": self.followed,
             "genres": chosen}[place].setFocus()

    def _show_shelf(self, show: bool, slide=False):
        self.shelf_slide.stop()
        if not show:
            self.shelf_box.hide()
            return
        full = self.shelf.height()
        if slide and not self.shelf_box.isVisible():
            self.shelf_box.setMaximumHeight(0)
            self.shelf_box.show()
            self.shelf_slide.setStartValue(0)
            self.shelf_slide.setEndValue(full)
            self.shelf_slide.start()
        else:
            self.shelf_box.setMaximumHeight(full)
            self.shelf_box.show()

    def _dragging(self, on: bool):
        """Tracks are dragged from the list: the shelf slides in, so they can go onto a crate."""
        self.drag_shelf = on
        if self.place != "crates":
            self._show_shelf(on, slide=True)

    def _show_page(self, page: QWidget):
        """My playlists, Followed or the genres in the content area, instead of tracks."""
        self._stop_listing()
        self.current = None
        self.crate = None
        self.title_note = ""
        self.found_words = ""
        self.end_mix()
        self.show_tracks([])
        self.stack.setCurrentWidget(page)
        self.title.set_colour(HONEY if page is self.genre_page else FOG)
        self.refresh()
        if page is self.own_page and self.own_list.isVisibleTo(page):
            self.load_counts(self.own_list.playlists())
        elif page is self.followed_page:
            self.load_counts(self.followed.playlists())

    def back_to_list(self):
        """ "← Playlists": back to the sleeves the playlist was opened from, scrolled as they were,
        the focus on the one that was opened."""
        if self.back_page is not None and self.stack.currentWidget() is self.table:
            page = self.back_page
            had_focus = self.table.hasFocus() or self.back.hasFocus()
            self._show_page(page)
            sleeves = self.own_list if page is self.own_page else page
            if had_focus and sleeves.isVisibleTo(page):
                sleeves.setFocus()

    def _page_title(self, page) -> tuple[str, str]:
        if page is self.empty_crate:
            return (self.crate.name if self.crate is not None else "Crates"), self.title_note
        if page is self.own_page:
            if not self.channel:
                return "My playlists", "No YouTube channel set"
            if self.playlists_process is not None:
                return "My playlists", "Loading …"
            count = self.own_list.count()
            return "My playlists", f"{count} playlist{'' if count == 1 else 's'} on {yt.channel_name(self.channel)}"
        if page is self.followed_page:
            count = self.followed.count()
            if not count:
                return "Followed", "No playlists yet"
            return "Followed", f"{count} playlist{'' if count == 1 else 's'} from other channels"
        if not self.genre_heading:
            return "Genres", "Pick a genre"
        count = len(self.genre_playlists)
        return self.genre_heading, self.genre_note or f"{count} playlist{'' if count == 1 else 's'} from other channels"

    def shown_tracks(self) -> list[yt.Track]:
        """The tracks in the list that a filter does not hide."""
        return [t for row, t in enumerate(self.tracks) if not self.table.isRowHidden(row)]

    def _update_title(self):
        """The title block's line and buttons for what the content area shows."""
        page = self.stack.currentWidget()
        if page is not self.table:
            name, line = self._page_title(page)
            self.title.set_name(name)
            self.title.set_line(line)
            for button in (self.back, self.follow_button, self.find_button, self.missing):
                button.hide()
            return
        if self.title_note or not self.tracks:
            self.title.set_line(self.title_note)
        else:
            known = [values for values in self.row_values if values and values[0]]
            seconds = [t.duration for t in self.tracks]
            line = summary(len(self.tracks), None, [], self.found_words) if self.found_words else summary(
                len(self.tracks), sum(seconds) if all(seconds) else None, [round(v[0]) for v in known],
            )
            channel = self.current.channel if self.current is not None and self.current.followed else ""
            self.title.set_line(f"{line}, from {channel}" if channel else line)
        self.back.setVisible(self.back_page is not None)
        findable = self.findable_rows
        self.find_button.setVisible(bool(findable) and not self.found_words)  # a search: in the track panel
        self.find_button.setToolTip(f"Find BPM and key of {findable} track{'' if findable == 1 else 's'}")
        self._show_follow_button()

    # ---- updates ----------------------------------------------------------

    def start_updates(self):
        """Called by main() only, so that a window in a test never updates the checkout."""
        if system.frozen() and data_folder is not None and release.staged_version(data_folder):
            self._updated(f"ytcrate {release.staged_version(data_folder)}")  # waits for a restart
        self.update_timer.start()
        self.auto_check()
        self.check_ytdlp()

    def auto_check(self):
        if self.auto_update.isChecked():
            self.check_updates(quiet=True)

    def update_command(self, quiet: bool) -> list[str]:
        """The update check: git from a checkout, GitHub's releases in the downloadable app."""
        if not system.frozen():
            return update.command()
        skipped = self.settings.value("skipped_version", "", type=str) or ""
        data = data_folder or ytdlp_folder().parent
        return system.helper("release", str(data), *(["--skip", skipped] if quiet and skipped else []))

    def _updated(self, message: str):
        self.restart_button.setText("Updated: restart")
        self.restart_button.setToolTip(f"New after a restart:\n{message}")
        self.restart_button.show()
        self.statusBar().showMessage("Update installed, it runs after a restart")

    def check_updates(self, quiet=False):
        """Install what is new on main; it runs after a restart. quiet: only report updates."""
        if not quiet:
            self.statusBar().showMessage("Checking for updates …")
        if self.update_process is not None:
            if not quiet:  # asked for by hand while a background check runs: show its result
                self.update_process.setProperty("quiet", False)
            return
        process = self.update_process = QProcess(self)
        process.setProperty("quiet", quiet)

        def finished(*_):
            if self.update_process is not process:
                return
            self.update_process = None
            status, message = update.parse(
                bytes(process.readAllStandardOutput()).decode("utf-8", "replace"))
            if status == update.UPDATED:
                self._updated(message)
                self._show_back_action()
            elif status == update.HELD or not process.property("quiet"):
                self.statusBar().showMessage(message)
            process.deleteLater()

        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        environment = QProcessEnvironment.systemEnvironment()
        environment.insert("TMPDIR", str(self.temp))  # removed on close, even if cut short
        process.setProcessEnvironment(environment)
        process.setWorkingDirectory(str(update.ROOT))
        program, *args = self.update_command(quiet)
        process.start(program, args)

    def restart_updated(self):
        if self.running or self.queue:
            self.statusBar().showMessage("Downloads are still running, restart when they are done")
            return
        self.restart = True
        self.close()

    def _show_back_action(self):
        """Only the downloadable app keeps its previous version."""
        known = system.frozen() and data_folder is not None and release.previous_version(data_folder)
        self.back_action.setVisible(bool(known))
        if known:
            self.back_action.setText(f"Go back to the previous version ({known})")

    def go_back_version(self):
        version = release.previous_version(data_folder) if data_folder is not None else ""
        if not version:
            return
        if self.running or self.queue:
            self.statusBar().showMessage("Downloads are still running, go back when they are done")
            return
        box = QMessageBox(
            QMessageBox.Icon.Question, "ytcrate",
            f"Go back to ytcrate {version}? ytcrate restarts. Automatic updates leave out"
            f" {system.app_version() or 'this version'}; \"Check for updates now\" installs it again.",
            parent=self,
        )
        back = box.addButton("Go back and restart", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.exec()
        if box.clickedButton() is not back:
            return
        install = release.installed()
        if install is None:
            self.statusBar().showMessage("This copy of ytcrate cannot go back")
            return
        if install.kind == release.APPIMAGE:
            try:
                release.go_back(data_folder, install)
            except (OSError, release.Error) as e:
                self.statusBar().showMessage(f"Could not go back: {e}")
                return
        else:
            self.go_back = True  # main() puts it in place once the window has closed
        self.settings.setValue("skipped_version", system.app_version())
        self.restart = True
        self.close()

    # ---- yt-dlp updates --------------------------------------------------

    def check_ytdlp(self, failed: str = ""):
        """ytcrate's own yt-dlp: download a newer release, at start every few days (CHECK_DAYS)
        and after a download failed the way an old yt-dlp fails (failed: what it said).
        The user's own yt-dlp: after such a failure, say how to update it."""
        found = yt.ytdlp_info()
        if found is None or self.ytdlp_update is not None:
            return
        if found.own and system.WINDOWS and self.running:  # a yt-dlp.exe in use cannot be replaced
            QTimer.singleShot(YTDLP_WAIT_MS, lambda: self.check_ytdlp(failed))
            return
        if not found.own:
            if failed:
                self.statusBar().showMessage(f"{failed}. yt-dlp {found.version} may be too old: {yt.UPDATE_HINT}")
            return
        if failed:
            if time.monotonic() - self.ytdlp_update_at < YTDLP_RECHECK_S:
                return
            self.ytdlp_update_at = time.monotonic()
            self.statusBar().showMessage(f"{failed}. Looking for a newer yt-dlp …")
        elif not yt.check_due(found):
            return
        process = self.ytdlp_update = QProcess(self)

        def finished(*_):
            if self.ytdlp_update is not process:
                return
            self.ytdlp_update = None
            error = bytes(process.readAllStandardError()).decode("utf-8", "replace").strip()
            ok = process.exitStatus() == QProcess.ExitStatus.NormalExit and process.exitCode() == 0
            process.deleteLater()
            now = yt.ytdlp_info(refresh=True)
            if not ok:
                if failed:
                    self.statusBar().showMessage(f"yt-dlp not updated: {(error.splitlines() or ['?'])[-1]}")
            elif now is not None and now.version != found.version:
                self.statusBar().showMessage(
                    f"yt-dlp updated to {now.version}" + (": try the failed downloads again" if failed else ""))
            elif failed:
                self.statusBar().showMessage(f"{failed}. yt-dlp {found.version} is the newest there is")

        process.finished.connect(finished)
        process.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and finished())
        process.setWorkingDirectory(str(update.ROOT))
        args = [str(Path(found.path).parent), *([YTDLP_RELEASES] if YTDLP_RELEASES != ytdlp_fetch.RELEASES else []),
                "--if-newer"]
        program, *args = system.helper("ytdlp_fetch", *args)
        process.start(program, args)

    # ---- lists from YouTube ----------------------------------------------

    def _run(self, args, done, failed) -> QProcess:
        """Run yt-dlp and call done(stdout) or failed(message)."""
        process = QProcess(self)

        def finished(code, status):
            out = bytes(process.readAllStandardOutput()).decode("utf-8", "replace")
            err = bytes(process.readAllStandardError()).decode("utf-8", "replace")
            process.deleteLater()
            if code == 0 and status == QProcess.ExitStatus.NormalExit:
                done(out)
            else:
                failed(yt.error_text(err))

        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and failed(NO_YTDLP)
        )
        program, *first = yt.ytdlp_command()
        process.start(program, [*first, *args])
        return process

    # ---- settings --------------------------------------------------------

    @property
    def channel(self) -> str:
        """The playlists page of the own channel; "" = none (no request for own playlists)."""
        return self.settings.value("channel", "", type=str) or ""

    def channel_asked(self) -> bool:
        """False until the channel was set or skipped once (main() asks at the first start)."""
        return self.settings.contains("channel")

    def set_channel(self, text: str) -> bool:
        """@handle, channel link or playlists link; "" = none. False if it is not a channel."""
        url = yt.channel_url(text)
        if url is None:
            return False
        changed = url != self.channel or not self.channel_asked()
        self.settings.setValue("channel", url)
        self.settings.sync()
        if changed:  # files of the old channel's playlists stay where they are
            self.load_playlists()
            self._update_empty()
            self.statusBar().showMessage(
                f"My playlists: {yt.channel_name(url)}" if url else "No own channel: My playlists stays empty"
            )
        return True

    def ask_channel(self, first: bool = False):
        dialog = ChannelDialog(self, self.channel, first)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        if accepted and dialog.url is not None:
            self.set_channel(dialog.url)
        elif first:  # closed: asked once all the same, like Skip
            self.set_channel("")

    def first_start(self):
        """Once the window shows: set up yt-dlp if there is none, ask for the channel once."""
        if yt.ytdlp_info() is None:
            self.setup_ytdlp()
        elif yt.js_runtime() is None:
            self.statusBar().showMessage(NO_JS_RUNTIME)
        if not self.channel_asked():  # once: an own channel, or skip it
            self.ask_channel(first=True)

    def setup_ytdlp(self, missing: bool = True) -> bool:
        """The yt-dlp setup dialog; True if yt-dlp was installed."""
        dialog = YtdlpDialog(self, yt.own_folder or ytdlp_folder(), missing)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            if yt.ytdlp_info() is None:
                self.statusBar().showMessage(NO_YTDLP)
            return False
        found = yt.ytdlp_info()
        self.statusBar().showMessage(
            f"yt-dlp {found.version if found else ''} is set up"
            + ("" if yt.js_runtime() else f"; {NO_JS_RUNTIME}")
        )
        self.load_playlists()
        return True

    def about_text(self) -> str:
        found = yt.ytdlp_info()
        if found:
            where = "set up by ytcrate" if found.own else "installed on this computer"
            ytdlp = f"yt-dlp {escape(found.version or '(version unknown)')}, {where}: {escape(found.path)}"
        else:
            ytdlp = escape(NO_YTDLP)
        runtime = yt.js_runtime()
        version = system.app_version()
        return (
            f"<h3>ytcrate {escape(version)}</h3>"
            "<p>A crate and library manager for DJs: playlists, crates and BPM/key for your"
            " tracks, synced into Mixxx and Rekordbox. It uses yt-dlp to download.</p>"
            f"<p>{escape(LEGAL)}</p>"
            "<p>Everything runs on this computer: no server, no account, no telemetry.</p>"
            f"<p>{ytdlp}<br>JavaScript runtime for yt-dlp: {escape(runtime or 'none, ' + NO_JS_RUNTIME)}</p>"
            "<p>Free software under the GNU General Public License, version 3 or later, with"
            " no warranty. Source: <a href='https://github.com/houmairi/ytcrate'>"
            "github.com/houmairi/ytcrate</a></p>"
        )

    def show_about(self):
        box = QMessageBox(QMessageBox.Icon.NoIcon, "About ytcrate", self.about_text(), parent=self)
        box.setTextFormat(Qt.TextFormat.RichText)
        box.exec()

    @property
    def cookie_browser(self) -> str:
        """The browser yt-dlp takes YouTube's cookies from, "" = none."""
        if not self.settings.contains("cookie_browser"):  # before: a "Use Firefox cookies" switch
            return "firefox" if self.settings.value("cookies", False, type=bool) else ""
        browser = self.settings.value("cookie_browser", "", type=str) or ""
        return browser if browser in yt.COOKIE_BROWSERS else ""

    def set_cookie_browser(self, browser: str):
        browser = browser if browser in yt.COOKIE_BROWSERS else ""
        self.settings.setValue("cookie_browser", browser)
        self.settings.remove("cookies")
        for action in self.cookie_actions.actions():
            action.setChecked(action.data() == browser)
        name = yt.COOKIE_BROWSERS.get(browser)
        self.statusBar().showMessage(f"Cookies from {name}" if name else "No cookies")

    @property
    def audio_format(self) -> str:
        """The file format of new downloads, a key of yt.FORMATS."""
        chosen = self.settings.value("audio_format", yt.DEFAULT_FORMAT, type=str)
        return chosen if chosen in yt.FORMATS else yt.DEFAULT_FORMAT

    def set_audio_format(self, key: str):
        key = key if key in yt.FORMATS else yt.DEFAULT_FORMAT
        self.settings.setValue("audio_format", key)
        for action in self.format_actions.actions():
            action.setChecked(action.data() == key)
        self.statusBar().showMessage(f"New downloads: {yt.FORMATS[key][0]}")

    @property
    def key_notation(self) -> str:
        """How keys are written into files, a key of mix.NOTATIONS."""
        chosen = self.settings.value("key_notation", mix.DEFAULT_NOTATION, type=str)
        return chosen if chosen in mix.NOTATIONS else mix.DEFAULT_NOTATION

    def set_key_notation(self, key: str):
        key = key if key in mix.NOTATIONS else mix.DEFAULT_NOTATION
        self.settings.setValue("key_notation", key)
        for action in self.notation_actions.actions():
            action.setChecked(action.data() == key)
        self.statusBar().showMessage(f"Keys in files from now on: {mix.NOTATIONS[key]}")

    def dj_on(self, key: str) -> bool:
        """Whether ytcrate writes its crates for this DJ program (a key of DJ_SOFTWARE)."""
        return self.settings.value(f"dj_{key}", DJ_SOFTWARE[key][2], type=bool)

    def set_dj(self, key: str, on: bool):
        self.settings.setValue(f"dj_{key}", on)
        self.dj_actions[key].setChecked(on)
        name = DJ_SOFTWARE[key][0]
        if on:
            self.crates_changed()
            where = f": {self.rekordbox_file}, see Options → DJ software" if key == "rekordbox" else ""
            self.statusBar().showMessage(f"Crates go into {name}{where}")
        else:
            label = self.rekordbox_label if key == "rekordbox" else self.mixxx_label
            label.setText("")
            label.setToolTip("")
            self.statusBar().showMessage(f"Crates no longer go into {name}")

    @property
    def rekordbox_file(self) -> Path:
        return self.music / rekordbox.FILE_NAME

    def show_rekordbox_howto(self):
        QMessageBox.information(
            self, "Crates in Rekordbox", REKORDBOX_HOWTO.format(file=escape(str(self.rekordbox_file)))
        )

    def load_playlists(self):
        _kill(self.playlists_process)  # a reload while the last list is still coming
        self.playlists_process = None
        own = bool(self.channel)
        self.own_list.setVisible(own)
        self.no_channel.setVisible(not own)  # says so, with a button to set it
        if not own:
            self.own_list.set_playlists([])
            self._update_title()
            return

        def done(out):
            self.playlists_process = None
            playlists = yt.parse_playlists(out)
            self.own_list.set_note("" if playlists else f"No playlists on {yt.channel_name(self.channel)}")
            self._fill(self.own_list, playlists)
            self._update_title()

        def failed(message):
            self.playlists_process = None
            self.statusBar().showMessage(f"Could not load playlists: {message}")
            self.own_list.set_note(f"Could not load your playlists: {message}", error=True)
            self._update_title()

        self.own_list.set_note("Loading your playlists …")
        self.playlists_process = self._run(yt.list_args(self.channel, self.cookie_browser), done, failed)
        self._update_title()

    def reload(self):
        self.library.scan()
        self.read_mixxx()
        self.load_crates()
        self.crates_changed()
        self.load_playlists()
        if self.stack.currentWidget() is self.table:
            self.show_tracks(self.crate.tracks if self.crate else self.tracks)

    def read_mixxx(self):
        """BPM and key from Mixxx, if its database changed; copied into the track index."""
        if self.mixxx.load():
            self.index.sync(self.mixxx)

    def open_playlist(self, item):
        playlist = item.data(PLAYLIST)
        if playlist is None:
            return
        self._set_tab("playlists")
        self._load_tracks(playlist.url, playlist.title, playlist, back=self.own_page)

    def run_search(self):
        text = self.search.text().strip()
        if not text:
            return
        seed = self.file_seed(text)
        if seed is not None:
            self.open_radio(seed)
            return
        self._set_tab(None, searched=True)
        url = yt.playlist_link(text)
        if url is None:
            self._load_tracks(yt.search_url(text), text, None, colour=CREAM, found=FOUND)
            return
        # A pasted playlist link: one of ours, a followed one, or a new one to follow
        own = self._own_playlist(url)
        known = own or self.followed_playlist(url)
        if known is not None:
            self._load_tracks(known.url, known.title, known)
        else:
            self._load_tracks(url, "Playlist", yt.Playlist("", url, followed=True))

    def _own_playlist(self, url) -> yt.Playlist | None:
        wanted = yt.Playlist("", url).id
        return next((p for p in self.own_list.playlists() if p.id == wanted), None)

    # ---- followed playlists -------------------------------------------------

    def followed_playlists(self) -> list[yt.Playlist]:
        try:
            data = json.loads(self.settings.value("followed", "[]", type=str) or "[]")
            return [yt.Playlist.from_dict(d) for d in data if isinstance(d, dict) and d.get("url")]
        except (ValueError, TypeError):
            return []

    def _save_followed(self, playlists):
        self.settings.setValue("followed", json.dumps([p.to_dict() for p in playlists]))
        self.settings.sync()
        self.show_followed()
        self.results.refresh()  # "Follow" / "Following" on the genre's sleeves
        self._show_follow_button()

    def is_followed(self, playlist: yt.Playlist) -> bool:
        return playlist is not None and playlist.id in self.followed_ids

    def followed_playlist(self, url) -> yt.Playlist | None:
        wanted = yt.Playlist("", url).id
        return next((p for p in self.followed_playlists() if p.id == wanted), None)

    def follow(self, playlist: yt.Playlist):
        if playlist is None or not playlist.followed or self.followed_playlist(playlist.url):
            return
        self._save_followed([*self.followed_playlists(), playlist])
        self.statusBar().showMessage(f"Following {playlist.title}")

    def unfollow(self, playlist: yt.Playlist):
        """Only takes it off the list: its files stay where they are."""
        if playlist is None:
            return
        self._save_followed([p for p in self.followed_playlists() if p.id != playlist.id])
        self.statusBar().showMessage(f"Unfollowed {playlist.title} (its files stay)")

    def toggle_follow(self, playlist):
        if playlist is not None and self.followed_playlist(playlist.url):
            self.unfollow(playlist)
        else:
            self.follow(playlist)

    def show_followed(self):
        playlists = self.followed_playlists()
        self.followed_ids = {p.id for p in playlists}
        self.followed.set_note(NO_FOLLOWED)
        self._fill(self.followed, playlists)
        if hasattr(self, "title"):  # not while the window is built
            self._update_title()

    def _fill(self, sleeves: Sleeves, playlists):
        """Playlists into a grid of sleeves; their thumbnails, and their counts if it shows."""
        sleeves.set_playlists(playlists)
        self.fetch_thumbnails()
        if hasattr(self, "stack") and self.stack.currentWidget() in (sleeves, sleeves.parentWidget()):
            self.load_counts(playlists)

    def sleeve_line(self, playlist: yt.Playlist) -> str:
        """Under a sleeve's title: its channel and how many tracks ("…" while not known, "?" if
        that could not be found)."""
        if playlist.id in self.counts:
            count = self.counts[playlist.id]
            tracks = "? tracks" if count is None else f"{count} track{'' if count == 1 else 's'}"
        else:
            tracks = "… tracks"
        return f"{playlist.channel}, {tracks}" if playlist.channel else tracks

    def _followed_thumbnail(self, playlist: yt.Playlist):
        """A followed playlist saved without its picture (before ytcrate had covers) gets it now."""
        saved = self.followed_playlists()
        known = next((p for p in saved if p.id == playlist.id), None)
        if known is not None and not known.thumbnail:
            known.thumbnail = playlist.thumbnail
            self._save_followed(saved)

    # ---- covers ---------------------------------------------------------------

    def showing_playlists(self) -> list[yt.Playlist]:
        """The playlists in the lists: own, followed, the last genre results."""
        return [*self.own_list.playlists(), *self.followed.playlists(), *self.genre_playlists]

    def fetch_thumbnails(self):
        """Load the thumbnails of the playlists that show, in the background, a few at a time:
        thumbs.py in a process of its own (the app has no QtNetwork). Never waited for."""
        if self.thumb_process is not None:
            return  # when it is done, the next ones
        urls = self.covers.wanted(self.showing_playlists())[:THUMB_BATCH]
        if not urls:
            return
        process = self.thumb_process = QProcess(self)
        reported = set()

        def read():
            while process.canReadLine():
                line = bytes(process.readLine()).decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith(thumbs.FAILED):
                    url = line[len(thumbs.FAILED):].split(" ", 1)[0]
                    self.covers.failed.add(url)
                    reported.add(url)
                elif line.startswith(thumbs.DONE):
                    reported.add(line[len(thumbs.DONE):])
                    self.show_covers()

        def finished(*_):
            if self.thumb_process is not process:
                return
            read()
            self.thumb_process = None
            self.covers.failed.update(set(urls) - reported)  # crashed, or never started
            process.deleteLater()
            self.fetch_thumbnails()

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(lambda e: e == QProcess.ProcessError.FailedToStart and finished())
        program, *first = thumbs_command(self.covers.folder, urls)
        process.start(program, first)

    def show_covers(self):
        """Thumbnails or track counts came in: the sleeves again."""
        for sleeves in (self.own_list, self.followed, self.results):
            sleeves.refresh()

    def open_followed(self, item):
        playlist = item.data(PLAYLIST)
        self._set_tab("followed")
        self._load_tracks(playlist.url, playlist.title, playlist, back=self.followed_page)

    def _show_follow_button(self):
        playlist = self.current
        on_table = self.stack.currentWidget() is self.table
        self.follow_button.setVisible(bool(on_table and playlist and playlist.followed and playlist.title))
        if playlist is not None:
            followed = self.followed_playlist(playlist.url) is not None
            self.follow_button.setText("✓ Following" if followed else "Follow")
            self.follow_button.setToolTip(
                "Click to unfollow (files stay)" if followed else "Keep this playlist under Followed"
            )

    def _own_menu(self, playlist, point):
        self.own_menu_for(playlist).exec(point)

    def own_menu_for(self, playlist) -> QMenu:
        """Right-click in My playlists."""
        menu = QMenu(self)
        menu.addAction("My YouTube channel…", lambda: self.ask_channel())
        if playlist is not None:
            menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(playlist.url)))
        return menu

    def _playlist_menu(self, playlist, point):
        if playlist is not None:
            self.playlist_menu_for(playlist).exec(point)

    def playlist_menu_for(self, playlist) -> QMenu:
        """Right-click on a sleeve of another channel's playlist."""
        menu = QMenu(self)
        if self.followed_playlist(playlist.url):
            menu.addAction("Unfollow", lambda: self.unfollow(playlist))
        else:
            menu.addAction("Follow", lambda: self.follow(playlist))
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(playlist.url)))
        folder = self.music / yt.FOLLOWED_FOLDER / yt.folder_name(playlist.title)
        if folder.is_dir():
            menu.addAction("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
        return menu

    # ---- crates ---------------------------------------------------------------

    def load_crates(self):
        """Read the M3U files in Playlists/. A file a crate names counts as downloaded."""
        name = self.crate.name if self.crate else None
        self.crates = {c.name: c for c in crates.load_all(self.music)}
        for crate in self.crates.values():
            for vid, path in crate.paths.items():
                if os.path.exists(path) and not self.library.path(vid):
                    self.library.files[vid] = path
        if self.crate is not None:
            self.crate = self.crates.get(name)
        if (self.music / crates.FOLDER).is_dir():  # not a music folder that is just not there
            self.covers.keep_crates(self.crates)
        self._mark_crate()

    def _mark_crate(self):
        """The crates on the shelf, the open one marked, their track counts up to date."""
        names = sorted(self.crates, key=str.lower)
        self.shelf.set_crates(
            [(name, len(self.crates[name].tracks)) for name in names],
            self.open_name if self.open_name in self.crates else None,
            lambda name, size: self.covers.icon(self.crates[name], size),  # an empty crate: plain cream
        )

    def _shelf_clicked(self, item):
        name = item.data(shelf.CRATE)
        if name is None:  # "New crate"
            self.new_crate(open_it=True)
        else:
            self.open_crate(name)

    def _on_shelf(self, action):
        """F2 or Delete on the shelf: on the crate with the focus."""
        item = self.shelf.currentItem()
        if item is not None and item.data(shelf.CRATE) is not None:
            action(item.data(shelf.CRATE))

    def _ask_name(self, title, text="") -> str | None:
        name, ok = QInputDialog.getText(self, title, "Crate name:", text=text)
        return name.strip() if ok and name.strip() else None

    def new_crate(self, name=None, tracks=(), open_it=False) -> crates.Crate | None:
        """A crate with these tracks; a name in use adds them to that crate."""
        name = name or self._ask_name("New crate")
        if not name:
            return None
        file = crates.file_for(self.music, name)
        crate = self.crates.get(file.stem) or crates.Crate(file)
        crate.add(tracks)
        if not self._save_crate(crate, show=False):
            return None
        self.crates[crate.name] = crate
        self._mark_crate()
        if open_it:
            self.open_crate(crate.name)
        else:
            self.statusBar().showMessage(f"Crate {crate.name}: {len(crate.tracks)} tracks")
        return crate

    def add_to_crate(self, name, tracks):
        crate = self.crates.get(name)
        if crate is None:
            return
        added = crate.add(tracks)
        if self._save_crate(crate):
            skipped = len(tracks) - added
            note = f", {skipped} already in it" if skipped else ""
            self.statusBar().showMessage(f"Added {added} to {name}{note}")

    def _dropped_on_crates(self, name, tracks):
        """Tracks dropped on the shelf: onto a crate, or beside the crates or on "New crate"."""
        if name is None:
            self.new_crate(tracks=tracks)
        else:
            self.add_to_crate(name, tracks)

    def _dropped_on_empty(self, tracks):
        """Tracks dropped onto an empty crate's area go into it, in their order; without an open
        crate into a new one."""
        if self.crate is not None:
            self.add_to_crate(self.crate.name, tracks)
        else:
            self.new_crate(tracks=tracks, open_it=True)

    def _empty_action(self, text: str):
        """A button of the empty area, by its text."""
        actions = {
            "Browse genres": lambda: self.show_tab("genres", focus=True),
            "Open my playlists": lambda: self.show_tab("playlists", focus=True),
            SET_CHANNEL: self.ask_channel,
            "New crate": lambda: self.new_crate(open_it=True),
        }
        if text in actions:
            actions[text]()

    def _update_empty(self):
        """The words and buttons of the empty area: an empty crate, no crate open, no crates."""
        if self.crate is not None:
            self.empty_crate.set_mode(EMPTY, "Browse genres", "Open my playlists" if self.channel else SET_CHANNEL)
        else:
            self.empty_crate.set_mode(PICK if self.crates else FIRST, "New crate", "Browse genres")

    def _remember_crate(self, name: str):
        self.open_name = name
        self.settings.setValue("crate", name)

    def open_crate(self, name):
        crate = self.crates.get(name)
        if crate is None:
            return
        self._stop_listing()
        self._set_tab("crates")
        self.current = None
        self.crate = crate
        self.back_page = None
        self.title_note = ""
        self.found_words = ""
        self.title.set_colour(FOG)
        self.end_mix()
        self._remember_crate(name)
        self._mark_crate()
        # Files downloaded or found elsewhere since it was written: into the M3U
        if any(self.library.path(t.id) != crate.paths.get(t.id) for t in crate.tracks):
            self._save_crate(crate, show=False)
        self._show_crate()

    def _show_no_crate(self):
        """The Crates tab without an open crate."""
        self._stop_listing()
        self.current = None
        self.crate = None
        self.back_page = None
        self.found_words = ""
        self.end_mix()
        self.title.set_colour(FOG)
        self.title.set_name("Crates")
        self.title_note = "Pick a crate on the shelf" if self.crates else "No crates yet"
        self._mark_crate()
        self.show_tracks([])

    def _show_crate(self, select=()):
        crate = self.crate
        self.title.set_name(crate.name)
        self.title_note = "" if crate.tracks else "No tracks yet"
        self.show_tracks(crate.tracks)
        self.table.clearSelection()  # rows moved: the old selection points elsewhere
        selection = self.table.selectionModel()
        for row in select:
            selection.select(
                self.table.model().index(row, 0),
                QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
            )

    def _save_crate(self, crate, show=True, select=()) -> bool:
        try:
            crate.save(self.library.path)
        except OSError as e:
            self.statusBar().showMessage(f"Could not save crate {crate.name}: {e}")
            return False
        self._mark_crate()
        if show and crate is self.crate:
            self._show_crate(select)
        self.crates_changed()
        return True

    def remove_from_crate(self):
        if self.crate is None or not self.table.rows():
            return
        rows = self.table.rows()
        self.crate.remove(rows)
        self._save_crate(self.crate, select=[min(rows[0], len(self.crate.tracks) - 1)] if self.crate.tracks else [])
        self.statusBar().showMessage(f"Removed {len(rows)} from {self.crate.name} (files stay)")

    def move_in_crate(self, rows, before):
        if self.crate is not None and rows:
            self._save_crate(self.crate, select=self.crate.move(rows, before))

    def move_selected(self, step):
        rows = self.table.rows()
        if self.crate is None or not rows:
            return
        # Past the next row that shows: a filter may hide the ones in between
        shown = [r for r in range(len(self.crate.tracks)) if not self.table.isRowHidden(r)]
        if step < 0:
            before = max((r for r in shown if r < rows[0]), default=-1)
        else:
            before = min((r for r in shown if r > rows[-1]), default=len(self.crate.tracks)) + 1
        if 0 <= before <= len(self.crate.tracks):
            self.move_in_crate(rows, before)

    def rename_crate(self, name, new=None):
        crate = self.crates.get(name)
        new = new or self._ask_name("Rename crate", name)
        if crate is None or not new:
            return
        file = crates.file_for(self.music, new)
        if file.stem in self.crates and self.crates[file.stem] is not crate:
            self.statusBar().showMessage(f"There is a crate {file.stem} already")
            return
        try:
            os.replace(crate.file, file)
        except OSError as e:
            self.statusBar().showMessage(f"Could not rename {name}: {e}")
            return
        del self.crates[name]
        crate.file = file
        self.crates[crate.name] = crate
        self.covers.rename_crate(name, crate.name)
        if self.open_name == name:
            self._remember_crate(crate.name)
        self._mark_crate()
        self.crates_changed()
        if crate is self.crate:
            self._show_crate()

    def delete_crate(self, name, ask=True):
        """Deletes the M3U only: the files stay."""
        crate = self.crates.get(name)
        if crate is None:
            return
        if ask and QMessageBox.question(
            self, "Delete crate", f"Delete the crate {name}? Its files stay in the music folder."
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            crate.file.unlink(missing_ok=True)
        except OSError as e:
            self.statusBar().showMessage(f"Could not delete {name}: {e}")
            return
        del self.crates[name]
        self.covers.forget_crate(name)
        if self.open_name == name:
            self._remember_crate("")
        self._mark_crate()
        if crate is self.crate:
            self._show_no_crate()
        self.statusBar().showMessage(f"Deleted crate {name} (files stay)")
        self.crates_changed()

    # ---- crates in Mixxx -------------------------------------------------------

    def crates_changed(self):
        """Write the crates into the DJ programs soon: changes in a row (downloads) go in together."""
        self.mixxx_pending = self.rekordbox_pending = True
        if not self.mixxx_timer.isActive():
            self.mixxx_timer.start()

    def sync_dj(self) -> bool:
        """Crates into every DJ program that is turned on; the timer retries what failed."""
        written = self.sync_rekordbox()
        written = self.sync_mixxx() and written
        if not written:
            self.mixxx_timer.start()
        return written

    def sync_rekordbox(self) -> bool:
        """Crates into the rekordbox XML file, if Rekordbox is turned on (nothing written if not)."""
        if not self.rekordbox_pending:
            return True
        if not self.dj_on("rekordbox"):
            self.rekordbox_pending = False
            return True
        file = self.rekordbox_file
        crate_list = [self.crates[name] for name in sorted(self.crates, key=str.lower)]
        try:
            changed = rekordbox.write_crates(
                file, crate_list, self.library.path,
                lambda entry: self.mixxx.get(entry.path) or self.index.bpm_key(entry.id),
            )
        except OSError as e:
            self.rekordbox_label.setText("Rekordbox: crates not written")
            self.rekordbox_label.setToolTip(f"{file}: {e}")
            return False
        self.rekordbox_pending = False
        self.rekordbox_label.setText(f"Rekordbox: {len(crate_list)} crates")
        self.rekordbox_label.setToolTip(
            f"In {file}: in Rekordbox under rekordbox xml → {rekordbox.FOLDER} (refresh it after a"
            " change). Options → DJ software → How to see the crates in Rekordbox…"
        )
        if changed:
            self.statusBar().showMessage(f"Crates written into {file.name} for Rekordbox")
        return True

    def sync_mixxx(self) -> bool:
        """Crates into Mixxx as "ytcrate: …" crates and playlists, only while Mixxx is closed.

        While Mixxx runs the timer keeps trying, so they go in as soon as it is closed.
        Mixxx turned off under DJ software: its database is not touched."""
        if not self.mixxx_pending or not self.dj_on("mixxx"):
            self.mixxx_pending = False
            if not self.rekordbox_pending:
                self.mixxx_timer.stop()
            return True
        db = self.mixxx.db
        try:
            result = mixxx_sync.sync_crates(
                db, self.crates.values(), self.library.path, self.mixxx_running,
                self.library.genres, self.replaced_genres,
            )
        except mixxx_sync.Running:
            self.mixxx_label.setText("Mixxx: crates and genres go in once it is closed")
            self.mixxx_label.setToolTip(
                "Mixxx keeps its library in memory, so ytcrate writes its crates and genres into "
                f"{db} only while Mixxx is closed."
            )
            self.mixxx_timer.start()
            return False
        except mixxx_sync.Error as e:
            self.mixxx_label.setText("Mixxx: crates not written")
            self.mixxx_label.setToolTip(f"{db}: {e}")
            self.mixxx_timer.start()
            return False
        self.mixxx_pending = False
        self.mixxx_timer.stop()
        if self.replaced_genres and db.is_file():  # Mixxx has the new genres now
            self.replaced_genres.clear()
            self._save_replaced()
        if not db.is_file():
            self.mixxx_label.setText("")
            self.mixxx_label.setToolTip("")
            return True
        self.mixxx_label.setText(f"Mixxx: {result.crates} crates")
        tip = f'In Mixxx as crates and playlists "{mixxx_sync.PREFIX}…"'
        if result.backup:
            tip += f"\nBackup before the last change: {result.backup}"
        self.mixxx_label.setToolTip(tip)
        if result.changed:
            added = f", {result.added} new tracks in its library" if result.added else ""
            genres = f", {result.genres} genres" if result.genres else ""
            self.statusBar().showMessage(f"Crates written into Mixxx{added}{genres}")
        self.read_mixxx()
        return True

    def _load_replaced(self) -> dict[str, str]:
        try:
            data = json.loads(self.settings.value("replaced_genres", "{}", type=str))
        except ValueError:
            return {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def _save_replaced(self):
        self.settings.setValue("replaced_genres", json.dumps(self.replaced_genres))

    def crate_menu(self, name, point):
        """Right-click (or the menu key) on the shelf: name is the crate's, None beside them."""
        self.crate_menu_for(name).exec(point)

    def crate_menu_for(self, name) -> QMenu:
        menu = QMenu(self)
        menu.addAction("New crate…", lambda: self.new_crate(open_it=True))
        if name is not None:
            menu.addAction("Rename…", lambda: self.rename_crate(name))
            menu.addAction("Delete (files stay)", lambda: self.delete_crate(name))
        folder = self.music / crates.FOLDER
        if folder.is_dir():
            menu.addAction("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
        return menu

    # ---- genre browser ------------------------------------------------------

    def open_genre(self, genre):
        if not genre.strip():
            return
        genre = genre.strip()
        genre = next((known for known in yt.GENRES if known.casefold() == genre.casefold()), genre)  # typed
        query = yt.genre_query(genre, self.extra_field.text())
        for name, button in self.genre_buttons.items():  # the chosen one in honey
            button.setChecked(name == genre)
        self.genre_chosen = genre
        self._stop_genre()
        self._set_tab("genres")
        self.genre_heading = query
        self.genre_note = "Looking for playlists …"
        self.genre_error = False
        self.show_playlists([])
        self._show_page(self.genre_page)  # only here: the results that come in later fill it, wherever you are

        def done(out):
            self.genre_process = None
            playlists = yt.parse_genre_playlists(out)
            for playlist in playlists:
                playlist.genre = genre
            self.genre_note = "" if playlists else "No playlists found"
            self.show_playlists(playlists)
            self.load_counts(playlists)

        def failed(message):
            self.genre_process = None
            self.genre_note, self.genre_error = message, True
            self.results.set_note(message, error=True)
            if self.stack.currentWidget() is self.genre_page:
                self._update_title()

        self.genre_process = self._run(yt.genre_args(query, self.cookie_browser), done, failed)

    def _reopen_genre(self):
        """Enter in the extra words field: search the selected genre again."""
        if self.genre_field.text().strip():
            self.open_genre(self.genre_field.text())
        elif self.genre_chosen:
            self.open_genre(self.genre_chosen)

    def _stop_genre(self):
        for process in [self.genre_process, *self.count_processes]:
            _kill(process)
        self.genre_process = None
        self.count_processes = []
        self.counting.clear()  # what was not counted yet is asked again when it shows

    def show_playlists(self, playlists):
        """The genre's playlists into the results; the page shows them only if it is open (a search
        that ends after another tab or a playlist was opened leaves those where they are)."""
        self.genre_playlists = playlists
        self.results.set_note(self.genre_note, error=self.genre_error)
        self.results.set_playlists(playlists)
        self.fetch_thumbnails()
        if self.stack.currentWidget() is self.genre_page:
            self._update_title()

    def load_counts(self, playlists):
        """Fill in the track counts not known yet, a few yt-dlp runs in parallel; each one shows
        as it comes in."""
        wanted = [p for p in dict((p.id, p) for p in playlists).values()
                  if p.id not in self.counts and p.id not in self.counting]
        size = -(-len(wanted) // COUNT_PROCESSES)  # rounded up
        for start in range(0, len(wanted), size or 1):
            self._load_counts(wanted[start : start + size])

    def _load_counts(self, playlists):
        process = QProcess(self)
        ids = {p.id for p in playlists}
        self.counting |= ids

        def read():
            while process.canReadLine():
                found = yt.parse_count(bytes(process.readLine()).decode("utf-8", "replace"))
                if found and found[0] in ids:
                    self.counts[found[0]] = found[1]
                    self.counting.discard(found[0])
                    self.show_covers()

        def finished(*_):
            read()
            if process in self.count_processes:
                self.count_processes.remove(process)
            for pid in ids:  # not found or failed: "?"
                if pid not in self.counts:
                    self.counts[pid] = None
                self.counting.discard(pid)
            self.show_covers()
            process.deleteLater()

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        self.count_processes.append(process)
        program, *first = yt.ytdlp_command()
        process.start(program, [*first, *yt.count_args(playlists, self.cookie_browser)])

    def open_genre_playlist(self, row):
        if row >= len(self.genre_playlists):
            return
        playlist = self.genre_playlists[row]
        # Followed already: keep the saved title, it names the folder
        playlist = self.followed_playlist(playlist.url) or playlist
        self._set_tab("genres")
        self._load_tracks(playlist.url, playlist.title, playlist, back=self.genre_page)

    def back_to_genre(self):
        self.back_to_list()

    # ---- tracks -----------------------------------------------------------

    def _load_tracks(self, url, heading, playlist: yt.Playlist | None, back: QWidget | None = None, colour=FOG,
                     found=""):
        """List a playlist (or a search if playlist is None) into the track table.
        back: the list "← Playlists" goes back to; found: words after the count (a search)."""
        self._stop_listing()
        self.current = playlist
        self.crate = None
        self.end_mix()
        self.back_page = back
        self.found_words = found
        self.title.set_colour(colour)
        self.title.set_name(heading)
        self.title_note = "Loading …"
        self.show_tracks([])
        self.table.set_note(f"Searching YouTube for “{heading}” …" if found else "Loading the tracks …")

        def done(out):
            self.listing = None
            info = yt.parse_playlist_info(out, url) if playlist is not None else None
            if playlist is not None and not playlist.title:  # a pasted link
                playlist.title, playlist.channel = info.title, info.channel
                self.title.set_name(info.title)
            if info is not None and info.thumbnail and not playlist.thumbnail:
                playlist.thumbnail = info.thumbnail
                self._followed_thumbnail(playlist)
            title, followed = (playlist.title, playlist.followed) if playlist else (None, False)
            tracks = yt.parse_tracks(out, title, followed)
            for track in tracks:
                track.source = playlist.url if playlist else url
                track.genre = playlist.genre if playlist else ""
            self.title_note = "" if tracks else "No tracks found"
            self.show_tracks(tracks)
            if not tracks:
                self.table.set_note(
                    f"Nothing found on YouTube for “{heading}”. Other words may find something."
                    if found else "There are no tracks in this playlist."
                )

        def failed(message):
            self.listing = None
            self._list_failed(message, lambda: self._load_tracks(url, heading, playlist, back, colour, found))

        self.listing = self._run(yt.list_args(url, self.cookie_browser), done, failed)

    def _list_failed(self, message: str, again):
        """A list could not be loaded: why, in the list area, with "Try again"."""
        self.title_note = "Could not load the tracks"
        self._update_title()
        self.table.set_note(message, retry=again)

    def _stop_listing(self):
        """Only the newest request may fill the table."""
        for process in [self.listing, *self.radio_processes]:
            _kill(process)
        self.listing = None
        self.radio_processes = []

    # ---- track radio --------------------------------------------------------

    def open_radio(self, seed: yt.Track):
        """Similar tracks: the seed's YouTube mix, then the mixes of a few tracks by
        other artists from it, merged into one list."""
        self._stop_listing()
        self.current = None
        self.crate = None
        self.end_mix()
        self._set_tab(None)
        self.back_page = None
        self.found_words = FOUND
        self.title.set_colour(CREAM)
        self.title.set_name(f"Similar to {seed.title}")
        self.title_note = "Loading …"
        self.show_tracks([])
        self.table.set_note(f"Finding tracks like “{seed.title}” …")
        mixes: dict[str, list[yt.Track]] = {}
        order = [seed.id]

        def finish():
            tracks = yt.mix_radio(seed, [mixes.get(vid, []) for vid in order])
            for track in tracks:
                track.source = yt.radio_url(seed.id)
            self.title_note = "" if tracks else "No similar tracks found"
            self.show_tracks(tracks)
            if not tracks:
                self.table.set_note(f"No tracks like “{seed.title}” found on YouTube.")

        def extra_done(process, vid, out=None):
            if out is not None:
                try:
                    mixes[vid] = yt.parse_tracks(out)
                except (ValueError, KeyError):
                    pass
            if process in self.radio_processes:
                self.radio_processes.remove(process)
                if not self.radio_processes:
                    finish()

        def first(out):
            self.listing = None
            mixes[seed.id] = mix = yt.parse_tracks(out)
            if not seed.channel:  # a file: the mix names the seed's channel
                seed.channel = next((t.channel for t in mix if t.id == seed.id), "")
            extra = yt.radio_seeds(seed, mix)
            if not extra:
                finish()
                return
            for track in extra:
                order.append(track.id)
                holder = []
                process = self._run(
                    yt.radio_args(track.id, self.cookie_browser),
                    lambda out, h=holder, vid=track.id: extra_done(h[0], vid, out),
                    lambda _, h=holder, vid=track.id: extra_done(h[0], vid),
                )
                holder.append(process)
                self.radio_processes.append(process)

        def failed(message):
            self.listing = None
            self._list_failed(message, lambda: self.open_radio(seed))

        self.listing = self._run(yt.radio_args(seed.id, self.cookie_browser), first, failed)

    def file_seed(self, text) -> yt.Track | None:
        """A track for an audio file (path or file:// link) that has its YouTube link in its tags."""
        text = text.strip()
        path = QUrl(text).toLocalFile() if text.startswith("file:") else text
        if not is_audio(path) or not Path(path).expanduser().is_file():
            return None
        path = str(Path(path).expanduser())
        tags = read_tags(path)
        vid = video_id(path, tags)
        if vid is None:
            self.statusBar().showMessage(f"No YouTube link in the tags of {Path(path).name}")
            return None
        return yt.Track(vid, tags.get("title") or Path(path).stem, tags.get("artist", ""))

    def dragEnterEvent(self, event):
        # Not our own rows: those already have "Similar tracks" in their menu
        if event.source() is None and any(self._dropped_seed_paths(event)):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        for path in self._dropped_seed_paths(event):
            seed = self.file_seed(path)
            if seed is not None:
                event.acceptProposedAction()
                self.open_radio(seed)
                return

    @staticmethod
    def _dropped_seed_paths(event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        return [u.toLocalFile() for u in urls if is_audio(u.toLocalFile())]

    # ---- table -----------------------------------------------------------

    def show_tracks(self, tracks):
        """The tracks in the table; none on the Crates tab: the empty area that takes dropped tracks."""
        empty_area = not tracks and self.place == "crates" and self.current is None and not self.found_words
        self.stack.setCurrentWidget(self.empty_crate if empty_area else self.table)
        self._show_follow_button()
        self.table.reorder = self.move_in_crate if self.crate is not None else None
        self.table.set_note("")
        if tracks:
            self.read_mixxx()
        self.table.set_found(bool(self.found_words))
        self.tracks = tracks
        self.row_values = [None] * len(tracks)
        self.table.setRowCount(len(tracks))
        for row, track in enumerate(tracks):
            length = f"{track.duration // 60}:{track.duration % 60:02d}" if track.duration else ""
            texts = {NUMBER: str(row + 1), TITLE: track.title, CHANNEL: track.channel, LENGTH: length}
            for column in range(len(HEADERS)):
                self.table.setItem(row, column, QTableWidgetItem(texts.get(column, "")))
            add = self.table.item(row, ADD)
            add.setData(tracklist.KIND, tracklist.ADD_KIND)
            add.setToolTip("Put it into a crate, or into a new one")
        self.refresh()

    def bpm_key(self, track) -> tuple[float | None, str] | None:
        """From Mixxx for the file on disk, else what the track index last saw."""
        return self.mixxx.get(self.library.path(track.id)) or self.index.bpm_key(track.id)

    def status_of(self, track) -> tuple[str, str, str, int]:
        """(kind, word, tooltip, progress) of a track's status (tracklist's kinds): each kind has
        its own sign and word, so none is told only by colour."""
        status, tip = self.state.get(track.id, ("", ""))
        if status == "failed":
            return tracklist.FAILED, "Retry", tip or "The download failed", 0
        if status == "waiting":
            return tracklist.WAITING, "Waiting", "Waits for its turn", 0
        if status.startswith("retry"):  # YouTube refused it, it is tried again in a moment
            return tracklist.WAITING, "Waiting", f"{tip}: trying again ({status.split()[-1]})", 0
        if status == "converting":
            return tracklist.PROGRESS_KIND, "Converting", "Downloaded, being converted", 100
        if status.endswith("%"):
            return tracklist.PROGRESS_KIND, status, "Downloading", int(status.split()[0])
        if status:
            return tracklist.WAITING, status, tip, 0
        if path := self.library.path(track.id):
            return tracklist.READY, "Ready", path, 0
        if not track.available:
            return tracklist.UNAVAILABLE, "Unavailable", "YouTube does not show this video", 0
        return tracklist.DOWNLOAD, "Download", "Click to download", 0

    def refresh(self):
        analysing = {t.id for t in self.to_analyse}
        seed = self.bpm_key(self.mix_seed) if self.mix_seed else None
        if self.mix_seed and not self.fits_seed(seed):
            self.end_mix()
            seed = None
        fitting, self.mix_left_out = 0, []
        self.findable_rows = 0  # rows that show and whose BPM and key can be found
        for row, track in enumerate(self.tracks):
            kind, word, tip, progress = self.status_of(track)
            item = self.table.item(row, STATUS)
            item.setText(word)
            item.setData(tracklist.KIND, kind)
            item.setData(tracklist.PROGRESS, progress)
            values = self.bpm_key(track)
            self.row_values[row] = values
            bpm, key = values or (None, "")
            findable = (
                not values and track.id not in analysing and track.available and (track.duration or 0) <= ANALYSE_MAX
            )
            item = self.table.item(row, BPM)
            item.setText("…" if track.id in analysing else "Find" if findable else index.format_bpm(bpm))
            item.setData(tracklist.KIND, tracklist.FIND if findable else "")
            item.setToolTip("Find BPM and key" if findable else tip)
            code = mix.key_text(key, "camelot")
            item = self.table.item(row, KEY)
            item.setText(code or key)
            item.setToolTip(mix.key_text(key) or tip)
            fit = mix.fits(seed, (bpm, key)) if seed else True
            self.table.setRowHidden(row, not fit)
            fitting += bool(fit)
            self.findable_rows += bool(fit and findable)
            if fit is None:
                self.mix_left_out.append(track)
            path = self.library.path(track.id)
            self.table.item(row, GENRE).setText(self.library.genre(path) if path else track.genre)
            for column in (NUMBER, TITLE, CHANNEL, LENGTH, GENRE, STATUS):
                self.table.item(row, column).setToolTip(tip)
        self.update_chips()
        if seed:
            left_out = len(self.mix_left_out)
            text = f"Mixes with <b>{escape(self.mix_seed.title)}</b>: {fitting} of {len(self.tracks)} tracks"
            self.mix_label.setText(text + (f", {left_out} without BPM or key left out" if left_out else ""))
            findable = len(self.without_bpm(self.mix_left_out))
            self.mix_find.setText(f"Find BPM and key ({findable})")
            self.mix_find.setVisible(bool(findable))
        missing = len(self.missing_tracks())
        from_playlist = bool(self.tracks) and self.tracks[0].playlist is not None
        bulk = from_playlist or self.crate is not None
        self.missing.setText(f"Download missing ({missing})" if missing and bulk else "Download missing")
        self.missing.setEnabled(bool(missing and bulk))
        self.missing.setVisible(bool(missing and bulk) and self.stack.currentWidget() is self.table)
        self._update_empty()
        self._update_title()
        self._update_dial()
        self._place_panel()
        if self.running or self.queue:
            self.statusBar().showMessage(f"Downloading {len(self.running)}, waiting {len(self.queue)}")

    def selected_row(self) -> int | None:
        """The selected track's row: the last one clicked if several are selected."""
        rows = self.table.rows()
        current = self.table.currentRow()
        return current if current in rows else (rows[-1] if rows else None)

    def update_chips(self):
        """Key chips of the tracks that fit the selected one, and its own, are filled."""
        row = self.selected_row()
        values = self.row_values
        seed = values[row] if row is not None and row < len(values) else None
        filled = set()
        if seed and mix.camelot(seed[1]):
            filled = {r for r, other in enumerate(values) if r == row or mix.fits(seed, other)}
        if filled != self.table.filled:
            self.table.filled = filled
            self.table.viewport().update()
        self.set_strip.dial.set_selected(row)
        self._update_panel(row)

    # ---- how the set moves ---------------------------------------------------

    def _update_dial(self):
        """The dial above a crate's tracks, from 2 tracks with BPM on (playlists have no set order)."""
        values = self.row_values
        on = self.crate is not None and self.stack.currentWidget() is self.table and setline.shows(values)
        if on:
            self.set_strip.show_set(values, [t.title for t in self.tracks])
            self.set_strip.dial.set_selected(self.selected_row())
        self.set_strip.setVisible(on)

    def dial_is_small(self) -> bool:
        return self.height() < DIAL_FOLD_BELOW

    def _fold_dial(self):
        """Folded as chosen by hand; below DIAL_FOLD_BELOW px height folded unless opened there."""
        self.set_strip.set_folded(not self.dial_small_open if self.dial_is_small() else self.dial_folded)

    def _dial_folded(self, folded: bool):
        if self.dial_is_small():
            self.dial_small_open = not folded
        else:
            self.dial_folded = folded
            self.settings.setValue("dial_folded", folded)

    # ---- the track panel ------------------------------------------------------

    def _place_panel(self):
        """The panel beside the tracks; below FOLD_BELOW px width folded, unless opened by hand."""
        tracks_shown = self.stack.currentWidget() is self.table
        narrow = self.width() < FOLD_BELOW
        self.track_panel.setVisible(tracks_shown and (not narrow or self.panel_open))
        self.panel_fold.setVisible(tracks_shown and narrow)
        unfolded = self.track_panel.isVisibleTo(self)
        self.panel_fold.setText("›" if unfolded else "‹")
        words = "Fold the track panel" if unfolded else "Show the selected track: BPM, key and what mixes with it"
        self.panel_fold.setToolTip(words)
        self.panel_fold.setAccessibleName(words)

    def toggle_panel(self):
        self.panel_open = not self.track_panel.isVisibleTo(self)
        self._place_panel()

    def _update_panel(self, row: int | None):
        track = self.tracks[row] if row is not None and row < len(self.tracks) else None
        self.panel_track = track
        self.track_panel.show_track(self.panel_view(row) if track is not None else None)

    def panel_view(self, row: int) -> trackpanel.View:
        """What the panel shows for the track in this row; the buttons as in its right-click menu."""
        track = self.tracks[row]
        values = self.row_values[row] if row < len(self.row_values) else None
        values = values or self.bpm_key(track)
        bpm, key = values or (None, "")
        code, bpm_text = mix.key_text(key, "camelot"), index.format_bpm(bpm)
        length = f"{track.duration // 60}:{track.duration % 60:02d}" if track.duration else ""
        name = mix.key_text(key)
        description = ", ".join([
            f"Key {code} ({name})" if code else "Key not known",
            f"{bpm_text} BPM" if bpm_text else "BPM not known",
            f"{length} long" if length else "length not known",
        ])
        path = self.library.path(track.id)
        genre = self.library.genre(path) if path else track.genre
        actions = []
        if track.available and not path and not self.is_busy(track):
            actions.append(trackpanel.DOWNLOAD)
        findable = bool(self.without_bpm([track]))
        if findable:
            actions.append(trackpanel.FIND)
        actions += [trackpanel.SIMILAR, trackpanel.ADD]
        if path:
            actions += [trackpanel.GENRE, trackpanel.TAGS]
        actions.append(trackpanel.YOUTUBE)
        mixes, left_out, why = None, 0, ""
        if self.fits_seed(values):
            fits = [(r, mix.fits(values, other)) for r, other in enumerate(self.row_values) if r != row]
            mixes = tuple(
                trackpanel.Mix(r, self.tracks[r].title, index.format_bpm(self.row_values[r][0]),
                               mix.key_text(self.row_values[r][1], "camelot"))
                for r, fit in fits if fit
            )
            left_out = sum(fit is None for _, fit in fits)
        elif any(t.id == track.id for t in self.to_analyse):
            why = "BPM and key are being found. Then they show on the record, with what mixes with it."
        elif findable:
            why = "Once BPM and key are known, they show on the record, with the tracks here that mix with it."
        elif not track.available:
            why = "YouTube does not show this video, so its BPM and key cannot be found."
        elif not values and (track.duration or 0) > ANALYSE_MAX:
            why = "Longer than 20 minutes: a DJ set has no one BPM and key."
        else:
            why = "What mixes with it needs both BPM and key."
        return trackpanel.View(
            title=track.title, line=", ".join(filter(None, [track.channel, genre])),
            code=code or "?", bpm=f"{bpm_text} BPM" if bpm_text else "BPM ?", length=length,
            description=description, actions=tuple(actions), why=why, mixes=mixes, left_out=left_out,
        )

    def select_track_row(self, row: int):
        """A mix in the panel was picked: select it in the list (shown, if a filter hid it)."""
        if not 0 <= row < len(self.tracks):
            return
        if self.table.isRowHidden(row):
            self.show_all()
        self.table.selectRow(row)
        self.table.scrollTo(self.table.model().index(row, TITLE))

    def cell_clicked(self, row, column):
        """A click on Download or Retry (status), on Find (BPM) or on Add to crate."""
        if row >= len(self.tracks):
            return
        if column == STATUS:
            self.download([self.tracks[row]])
        elif column == BPM:
            self.analyse([self.tracks[row]])
        elif column == ADD:
            rect = self.table.delegate.button_rect(self.table.visualRect(self.table.model().index(row, ADD)),
                                                   self.table.model().index(row, ADD))
            self.add_menu_for(row).popup(self.table.viewport().mapToGlobal(rect.bottomLeft()))

    def add_menu_for(self, row) -> QMenu:
        """The menu of a row's Add to crate button: the crates and "New crate…". For the selected
        tracks if the row is one of them."""
        rows = self.table.rows()
        tracks = [self.tracks[r] for r in rows] if row in rows else [self.tracks[row]]
        menu = QMenu(self)
        menu.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.fill_crate_menu(menu, tracks)
        return menu

    @staticmethod
    def fits_seed(values) -> bool:
        """BPM and key that "Mixes with this track" can go by."""
        return bool(values and values[0] and mix.camelot(values[1]))

    def show_mixes(self, track):
        """Only the tracks in the list that fit this one in key and tempo."""
        if not self.fits_seed(self.bpm_key(track)):
            return
        self.mix_seed = track
        self.mix_bar.show()
        self.refresh()

    def end_mix(self):
        self.mix_seed = None
        self.mix_left_out = []
        self.mix_bar.hide()

    def show_all(self):
        self.end_mix()
        self.refresh()

    def file_of_row(self, row):
        return self.library.path(self.tracks[row].id) if row < len(self.tracks) else None

    def context_menu(self, position):
        rows = self.table.rows()
        if rows:
            self.track_menu(rows).exec(self.table.viewport().mapToGlobal(position))

    def track_menu(self, rows) -> QMenu:
        menu = QMenu(self)
        menu.addAction("Download", self.download_selected)
        selected = [self.tracks[row] for row in rows]
        self.fill_crate_menu(menu.addMenu("Add to crate"), selected)
        if self.crate is not None:
            menu.addAction("Remove from crate", self.remove_from_crate)
            menu.addAction("Move up", lambda: self.move_selected(-1))
            menu.addAction("Move down", lambda: self.move_selected(1))
        on_disk = [t for t in selected if self.library.path(t.id)]
        if on_disk:
            several = f" of {len(on_disk)} files" if len(on_disk) > 1 else ""
            menu.addAction(f"Set genre{several}…", lambda: self.ask_genre(on_disk))
        if on_disk:
            files = f"{len(on_disk)} files" if len(on_disk) > 1 else "file"
            menu.addAction(f"Write BPM and key into {files}", lambda: self.write_bpm_key(on_disk))
        if unknown := self.without_bpm(selected):
            several = f" of {len(unknown)} tracks" if len(unknown) > 1 else ""
            menu.addAction(f"Find BPM and key{several}", lambda: self.analyse(unknown))
        track, path = self.tracks[rows[0]], self.file_of_row(rows[0])
        if self.fits_seed(self.bpm_key(track)):
            menu.addAction("Mixes with this track", lambda: self.show_mixes(track))
        else:
            menu.addAction("Mixes with this track (needs BPM and key)").setEnabled(False)
        menu.addAction("Similar tracks", lambda: self.open_radio(track))
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(track.url)))
        if path:
            folder = QUrl.fromLocalFile(str(Path(path).parent))
            menu.addAction("Open folder", lambda: QDesktopServices.openUrl(folder))
        return menu

    def fill_crate_menu(self, menu: QMenu, tracks: list[yt.Track]):
        """Add to crate: the crates (not the open one) and "New crate…"."""
        menu.clear()
        for name in self.crates:
            if self.crates[name] is not self.crate:
                menu.addAction(name, lambda n=name: self.add_to_crate(n, tracks))
        if menu.actions():
            menu.addSeparator()
        menu.addAction("New crate…", lambda: self.new_crate(tracks=tracks))

    # ---- genre tags ----------------------------------------------------------

    def ask_genre(self, tracks):
        """ "Set genre…": pick or type a genre for the files of these tracks."""
        paths = [p for t in tracks if (p := self.library.path(t.id))]
        if not paths:
            return
        current = [self.library.genre(p) for p in paths]
        preset = next(filter(None, current), "") or next((t.genre for t in tracks if t.genre), "")
        known = {real_genre(g) for g in self.library.genres.values()}
        choices = sorted({*yt.GENRES, *filter(None, known), *filter(None, [preset])}, key=str.lower)
        label = f"Genre for {len(paths)} files:" if len(paths) > 1 else f"Genre for {Path(paths[0]).name}:"
        genre, ok = QInputDialog.getItem(
            self, "Set genre", label, choices, choices.index(preset) if preset else -1, True
        )
        if ok:
            self.set_genre(tracks, genre)

    def ask_overwrite(self, clash: list[str], genre: str, total: int) -> bool | None:
        """Some files have a genre of their own: overwrite (True), keep it (False), cancel (None)."""
        counts = {}
        for old in clash:
            counts[old] = counts.get(old, 0) + 1
        have = ", ".join(f"{g} ({n})" if n > 1 else g for g, n in counts.items())
        files = "1 file has" if len(clash) == 1 else f"{len(clash)} files have"
        box = QMessageBox(QMessageBox.Icon.Question, "Set genre",
                          f"{files} a genre already: {have}.\nSet \"{genre}\" there too?", parent=self)
        overwrite = box.addButton("Overwrite", QMessageBox.ButtonRole.YesRole)
        keep = box.addButton("Keep theirs", QMessageBox.ButtonRole.NoRole) if total > len(clash) else None
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(keep or overwrite)
        box.exec()
        if box.clickedButton() is overwrite:
            return True
        return False if keep is not None and box.clickedButton() is keep else None

    def set_genre(self, tracks, genre: str, overwrite: bool | None = None) -> int:
        """Write the genre into the tracks' files. A file with a genre of its own (not just
        YouTube's category) is only changed if overwrite is True; None asks. Returns how many."""
        genre = " ".join(genre.split())
        files = [(t, p) for t in tracks if (p := self.library.path(t.id))]
        if not genre or not files:
            return 0
        clash = [old for _, p in files if (old := self.library.genre(p)) not in ("", genre)]
        if clash and overwrite is None:
            overwrite = self.ask_overwrite(clash, genre, len(files))
            if overwrite is None:
                return 0
        written, failed = 0, []
        for track, path in files:
            old = self.library.genre(path)
            if old == genre or (old and not overwrite):
                continue
            try:
                self.library.set_genre(path, genre)
            except (OSError, ValueError) as e:
                failed.append(f"{Path(path).name}: {e}")
                continue
            if old:
                self.replaced_genres.setdefault(path, old)
            self.index.set_genre(track.id, genre)
            written += 1
        self._save_replaced()
        if failed:
            self.statusBar().showMessage(f"Genre not written into {len(failed)} files: {failed[0]}")
        else:
            self.statusBar().showMessage(f"Genre \"{genre}\" written into {written} files")
        if written:
            self.crates_changed()  # Mixxx's genre column follows while it is closed
        self.refresh()
        return written

    def _tag_download(self, track, path, meta: dict | None = None) -> str:
        """Tags of a new download, written at once:
        - the video's link where ytcrate reads it (purl), and in the comment with the full
          video title;
        - artist and title from YouTube (yt-dlp's artist and track, else "Artist - Title"
          from the video title), over what yt-dlp wrote but never over anyone else's;
        - for a track from a genre playlist that genre, unless the file has one of its own;
        - BPM and key if Mixxx or an analysis knows them already.
        meta: what yt-dlp printed (yt.META). Returns why it could not be written, else ""."""
        self.library.genres.pop(path, None)  # a new file: read its tags again
        meta = meta or {}
        tags = read_tags(path)
        full = meta.get("title") or track.title
        artist, title = yt.artist_title(
            full, meta.get("channel") or meta.get("uploader") or track.channel,
            meta.get("artist", ""), meta.get("track", ""),
        )
        # yt-dlp's artist and title in a file it just wrote count as ytcrate's; a file
        # ytcrate tagged before (yt-dlp kept it) goes by its mark
        ours = () if MARK in tags else ("artist", "title")
        changes = own_tags(tags, {"artist": artist, "title": title, **self._bpm_key_tags(track, path)}, ours)
        if video_id(path, tags) != track.id or tags.get("purl") != track.url:
            changes["purl"] = track.url
        comment = f"{full} {track.url}"
        if tags.get("comment") != comment:
            changes["comment"] = comment
        genre = track.genre and not real_genre(tags.get("genre"))
        if genre:
            changes["genre"] = track.genre
        if not changes:
            self.library.genres[path] = tags.get("genre", "")
            return ""
        try:
            set_tags(path, changes)
        except (OSError, ValueError) as e:
            self.library.genres[path] = tags.get("genre", "")
            return f"tags not written: {e}"
        self.library.genres[path] = changes.get("genre", tags.get("genre", ""))
        if genre:
            self.crates_changed()  # a file Mixxx knew from an earlier download: its genre too
        return ""

    def _bpm_key_tags(self, track, path, values=None) -> dict[str, str]:
        """BPM and key (known ones, or values) as tags for this file, in the chosen notation."""
        bpm, key = values or self.bpm_key(track) or (None, "")
        found = {"bpm": bpm_text(bpm, whole_bpm(path)) if bpm else "", "initialkey": mix.key_text(key, self.key_notation)}
        return {k: v for k, v in found.items() if v}

    def write_bpm_key(self, tracks) -> int:
        """ "Write BPM and key into files": what Mixxx or ytcrate knows goes in now (never over
        someone else's values); files without are analysed first and written then.
        Returns how many files were written now."""
        written, failed, unknown = 0, [], []
        for track in tracks:
            path = self.library.path(track.id)
            if not path:
                continue
            values = self._bpm_key_tags(track, path)
            if not values:
                unknown.append(track)
                continue
            try:
                written += bool(write_own(path, values))
            except (OSError, ValueError) as e:
                failed.append(f"{Path(path).name}: {e}")
        if unknown:
            self.analyse(unknown)
        if failed:
            self.statusBar().showMessage(f"BPM and key not written into {len(failed)} files: {failed[0]}")
        else:
            later = f", {len(unknown)} after their analysis" if unknown else ""
            self.statusBar().showMessage(f"BPM and key written into {written} files{later}")
        return written

    # ---- downloads ---------------------------------------------------------

    def is_busy(self, track):
        return track.id in self.running or any(t.id == track.id for t in self.queue)

    def missing_tracks(self):
        return [
            t for row, t in enumerate(self.tracks)
            if not self.table.isRowHidden(row)  # a filter hides it
            and t.available and not self.library.path(t.id) and not self.is_busy(t)
            # In the archive without a file: deleted on purpose, only on request
            and not (yt.uses_archive(t) and t.id in self.library.archived)
        ]

    def activate(self, row):
        self.download([self.tracks[row]])

    def download_selected(self):
        self.download([self.tracks[row] for row in self.table.rows()])

    def download_missing(self):
        self.download(self.missing_tracks())

    def download(self, tracks):
        for track in tracks:
            if track.available and not self.is_busy(track) and not self.library.path(track.id):
                self.state[track.id] = ("waiting", "")
                self.queue.append(track)
        self._next()

    def cancel_waiting(self):
        for track in self.queue:
            self.state.pop(track.id, None)
        self.queue.clear()
        while len(self.to_analyse) > 1:  # the first one is running
            self.to_analyse.pop()
        self.refresh()

    def _next(self):
        while self.queue and len(self.running) < PARALLEL and not self.paused:
            self._start(self.queue.popleft())
            if len(self.queue) >= BULK:
                self.paused = True
                QTimer.singleShot(BULK_PAUSE_MS, self._resume)
        self.refresh()

    def _resume(self):
        self.paused = False
        self._next()

    def _start(self, track, attempt=1):
        process = QProcess(self)
        self.running[track.id] = process
        self.state[track.id] = ("0 %", "")
        result = {"path": None, "meta": {}}

        def read():
            while process.canReadLine():
                line = bytes(process.readLine()).decode("utf-8", "replace")
                kind, value = yt.parse_line(line) or (None, None)
                if kind == "progress":
                    text = f"{value} %" if value < 100 else "converting"
                    self.state[track.id] = (text, "")
                    self.refresh()
                elif kind == "file":
                    result["path"] = value
                elif kind == "meta":
                    result["meta"] = value

        def finished(*_):
            if self.running.pop(track.id, None) is None:
                return
            read()
            error = bytes(process.readAllStandardError()).decode("utf-8", "replace")
            process.deleteLater()
            path = result["path"]
            if path and Path(path).exists():
                self.state.pop(track.id, None)
                self.library.files[track.id] = path
                problem = self._tag_download(track, path, result["meta"])
                self.index.add(track, path, self.mixxx.get(path))
                if not self.bpm_key(track):  # known ones went in with the other tags
                    self.analyse([track])
                if yt.uses_archive(track):
                    self.library.archived.add(track.id)
                for crate in self.crates.values():  # its path into the M3U
                    if track.id in crate.ids():
                        self._save_crate(crate, show=False)
                self.statusBar().showMessage(f"Ready: {Path(path).name}" + (f" ({problem})" if problem else ""))
            elif attempt < ATTEMPTS and yt.worth_retrying(error):
                self._retry(track, attempt + 1)
            else:
                self.state[track.id] = ("failed", yt.error_text(error))
                self.statusBar().showMessage(f"{track.title}: {yt.error_text(error)}")
                if yt.looks_outdated(error):
                    self.check_ytdlp(failed=f"{track.title}: {yt.error_text(error)}")
            self._next()

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        archived = track.id in self.library.archived
        args = yt.download_args(track, self.music, self.temp, archived, self.cookie_browser, self.audio_format)
        program, *first = yt.ytdlp_command()
        process.start(program, [*first, *args])

    def _retry(self, track, attempt):
        self.running[track.id] = None  # keeps its place while waiting
        self.state[track.id] = (f"retry {attempt - 1}", "YouTube refused the download (403)")
        QTimer.singleShot(
            RETRY_PAUSE_MS,
            lambda: self._start(track, attempt) if track.id in self.running else None,
        )

    # ---- BPM and key ---------------------------------------------------------

    def without_bpm(self, tracks) -> list[yt.Track]:
        waiting = {t.id for t in self.to_analyse}
        return [
            t for t in tracks
            if t.available and (t.duration or 0) <= ANALYSE_MAX
            and t.id not in waiting and not self.bpm_key(t)
        ]

    def analyse(self, tracks):
        """BPM and key without Mixxx: from the file, else from the audio on YouTube, which is
        not kept. One after the other, for YouTube's sake."""
        idle = not self.to_analyse
        self.to_analyse.extend(self.without_bpm(tracks))
        if idle and self.to_analyse:
            self._analyse_first()
        self.refresh()

    def _analyse_first(self, attempt=1):
        if not self.to_analyse:  # the window was closed during a pause
            return
        track = self.to_analyse[0]
        process = self.analysis = QProcess(self)
        path = self.library.path(track.id)

        def finished(*_):
            if self.analysis is not process:
                return
            self.analysis = None
            out = bytes(process.readAllStandardOutput()).decode("utf-8", "replace")
            error = bytes(process.readAllStandardError()).decode("utf-8", "replace")
            process.deleteLater()
            try:
                found = json.loads(out)
                self.index.set_analysed(track.id, found["bpm"], found["key"])
                self._write_analysed(track, (found["bpm"], found["key"]))
            except ValueError:
                if attempt < ATTEMPTS and yt.worth_retrying(error):
                    QTimer.singleShot(RETRY_PAUSE_MS, lambda: self._analyse_first(attempt + 1))
                    return
                self.statusBar().showMessage(f"No BPM and key for {track.title}: {yt.error_text(error)}")
            self.to_analyse.popleft()
            bulk = not path and len(self.to_analyse) >= BULK
            QTimer.singleShot(BULK_PAUSE_MS if bulk else 0, self._analyse_first)
            self.refresh()

        process.finished.connect(finished)
        process.setWorkingDirectory(str(update.ROOT))
        source = [path] if path else [*yt.ytdlp_command(), *yt.audio_args(track, self.cookie_browser)]
        program, *args = system.helper("analyse", *source)
        process.start(program, args)

    def _write_analysed(self, track, values):
        """BPM and key an analysis found go into the track's file, if it has one by now."""
        path = self.library.path(track.id)
        tags = self._bpm_key_tags(track, path, values) if path else {}
        if not tags:
            return
        try:
            write_own(path, tags)
        except (OSError, ValueError) as e:
            self.statusBar().showMessage(f"BPM and key not written into {Path(path).name}: {e}")

    def closeEvent(self, event):
        if not self.isMaximized() and not self.isFullScreen():  # the size, for the next start
            self.settings.setValue("window_size", self.size())
        self.settings.setValue("maximized", self.isMaximized())
        self.queue.clear()
        self.to_analyse.clear()
        self.update_timer.stop()
        processes = [
            *self.running.values(), self.listing, self.playlists_process,
            self.genre_process, *self.count_processes, *self.radio_processes,
            self.analysis, self.thumb_process,
            self.update_process,  # only the helper ends, a git it has started finishes its work
            self.ytdlp_update,
        ]
        self.running.clear()
        for process in processes:
            try:
                if process is not None and process.state() != QProcess.ProcessState.NotRunning:
                    process.finished.disconnect()
                    if system.WINDOWS:  # terminate() asks a window to close: yt-dlp has none
                        process.kill()
                    else:
                        process.terminate()
                    process.waitForFinished(2000)
            except RuntimeError:  # already deleted by Qt
                pass
        shutil.rmtree(self.temp, ignore_errors=True)
        self.sync_dj()  # Mixxx closed: the last changes go in now
        self.mixxx_timer.stop()
        self.index.close()
        super().closeEvent(event)


def _kill(process):
    """Stop a list request whose answer is no longer wanted."""
    if process is None:
        return
    try:
        process.finished.disconnect()
        process.kill()
        process.waitForFinished(1000)  # SIGKILL: gone at once, no "destroyed while running"
        process.deleteLater()
    except RuntimeError:  # already deleted by Qt
        pass


def sync_mixxx(music: Path, db: Path = index.MIXXX_DB) -> int:
    """`--sync-mixxx`: write the crates into Mixxx without a window, e.g. before starting it."""
    library = Library(music)
    library.scan()
    try:
        result = mixxx_sync.sync_crates(db, crates.load_all(music), library.path, genres=library.genres)
    except mixxx_sync.Error as e:
        print(f"Crates not written into Mixxx: {e}", file=sys.stderr)
        return 1
    if not Path(db).is_file():
        print(f"No Mixxx library at {db} yet: start Mixxx once first", file=sys.stderr)
        return 1
    print(f"{result.crates} crates in Mixxx" + (
        f", {result.added} new tracks, {result.removed} removed, {result.genres} genres,"
        f" backup {result.backup}"
        if result.changed else ", nothing changed"
    ))
    return 0


def thumbs_command(folder: Path, urls: list[str]) -> list[str]:
    """The helper that loads thumbnails (tests: a stand-in without network)."""
    return system.helper("thumbs", str(folder), *urls)


def covers_folder() -> Path:
    """Where the playlist thumbnails are kept (thumbs.py): in ytcrate's data folder."""
    return (data_folder or ytdlp_folder().parent) / "covers"


def ytdlp_folder() -> Path:
    """Where ytcrate puts the yt-dlp it sets up (its data folder; needs the app name set)."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "bin"


def legal_notice(settings: QSettings, parent=None) -> bool:
    """At the first start: the user's part in one sentence. False if they quit instead."""
    if settings.value("legal_understood", False, type=bool):
        return True
    box = QMessageBox(QMessageBox.Icon.Information, "ytcrate", LEGAL, parent=parent)
    understood = box.addButton("I understand", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Quit", QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(understood)
    box.exec()
    if box.clickedButton() is not understood:
        return False
    settings.setValue("legal_understood", True)
    settings.sync()
    return True


# The app icon drawn at each size by packaging/make_icons.py (up to 32 px the simpler picture)
ICONS = Path(__file__).resolve().parent / "assets" / "icons"
ICON_SIZES = [16, 24, 32, 48, 64, 128, 256]


def window_icon() -> QIcon:
    """The app icon for title bars, task bars and window lists: Qt picks the size closest to the one asked for."""
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addFile(str(ICONS / f"ytcrate-{size}.png"), QSize(size, size))
    return icon


def own_taskbar_button():
    """Windows, from a checkout: the task bar groups the window under its own icon, not python.exe's
    (the downloadable app is ytcrate.exe, which has the icon)."""
    if system.WINDOWS and not system.frozen():
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("houmairi.ytcrate")
        except (AttributeError, OSError):
            pass


def main(args: list[str] | None = None):
    args = [a for a in (sys.argv[1:] if args is None else args) if not a.startswith("-psn_")]  # old macOS
    system.setup_path()
    only_sync = "--sync-mixxx" in args
    args = [a for a in args if a != "--sync-mixxx"]
    music = Path(args[0]).expanduser() if args else Path.home() / "Music"
    if not music.is_dir():
        sys.exit(f"Not a folder: {music}")
    if only_sync:
        sys.exit(sync_mixxx(music))
    own_taskbar_button()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("ytcrate")
    app.setDesktopFileName("ytcrate")
    app.setWindowIcon(window_icon())
    theme.apply(app)
    settings = QSettings("ytcrate", "ytcrate")
    if not legal_notice(settings):
        sys.exit(0)
    yt.own_folder = ytdlp_folder()
    global data_folder
    if system.frozen():
        data_folder = ytdlp_folder().parent
        release.cleanup(data_folder, system.app_version())
    window = Window(music, settings)
    window.showMaximized() if settings.value("maximized", False, type=bool) else window.show()
    QTimer.singleShot(0, window.first_start)
    window.start_updates()
    code = app.exec()
    window.settings.sync()  # exec skips the destructors that would write them
    args = [str(music.resolve())]
    if system.frozen():
        install = release.installed()
        # Windows, macOS: a new (or the previous) copy waits; it takes this one's place now
        finish = release.finish_command(data_folder, install, window.go_back, args if window.restart else None)
        if finish:
            release.detach(finish)
        elif window.restart and install is not None:
            release.launch(install.target, args)
        sys.exit(code)
    if window.restart:
        command = system.restart_command(update.ROOT, args)
        if system.WINDOWS:  # no exec there: a new process, this one ends
            subprocess.Popen(command, cwd=update.ROOT)
        else:
            os.execv(command[0], command)
    sys.exit(code)
