"""The window: playlists on the left, tracks on the right, drag tracks to Mixxx."""

import shutil
import sys
import tempfile
from collections import deque
from pathlib import Path

from PySide6.QtCore import QMimeData, QProcess, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QPushButton, QSplitter, QTableWidget,
    QTableWidgetItem, QToolBar, QVBoxLayout, QWidget,
)

from . import yt
from .library import Library

PARALLEL = 2
ATTEMPTS = 8
RETRY_PAUSE_MS = 1000
BULK = 5  # from this many waiting tracks on, pause between downloads ...
BULK_PAUSE_MS = 3000  # ... so that YouTube does not block us
STATUS, TITLE, CHANNEL, LENGTH = range(4)
GREEN, RED, GREY = QColor("#3fa45b"), QColor("#d0503f"), QColor("#8a8a8a")


class TrackTable(QTableWidget):
    """Rows whose file exists can be dragged out as files."""

    def __init__(self, file_of):
        super().__init__(0, 4)
        self.file_of = file_of  # row -> path or None
        self.setHorizontalHeaderLabels(["", "Title", "Channel", "Length"])
        self.verticalHeader().hide()
        self.setShowGrid(False)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        header = self.horizontalHeader()
        header.setSectionResizeMode(TITLE, QHeaderView.ResizeMode.Stretch)
        for column, width in ((STATUS, 110), (CHANNEL, 200), (LENGTH, 70)):
            self.setColumnWidth(column, width)

    def rows(self) -> list[int]:
        return sorted({i.row() for i in self.selectedIndexes()})

    def supportedDropActions(self):
        return Qt.DropAction.CopyAction

    def mimeData(self, items):
        paths = [self.file_of(row) for row in sorted({i.row() for i in items})]
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(p) for p in paths if p])
        return data

    def startDrag(self, actions):
        if any(self.file_of(row) for row in self.rows()):
            super().startDrag(Qt.DropAction.CopyAction)


class Window(QMainWindow):
    def __init__(self, music: Path, settings: QSettings):
        super().__init__()
        self.music = Path(music)
        self.settings = settings
        self.library = Library(self.music)
        self.library.scan()
        self.tracks: list[yt.Track] = []
        self.state: dict[str, tuple[str, str]] = {}  # video id -> (status, tooltip)
        self.queue: deque[yt.Track] = deque()
        self.running: dict[str, QProcess] = {}
        self.listing: QProcess | None = None
        self.playlists_process: QProcess | None = None
        self.paused = False  # between two bulk downloads
        self.temp = Path(tempfile.mkdtemp(prefix="ytcrate-"))
        self._build()
        self.load_playlists()

    # ---- window ---------------------------------------------------------

    def _build(self):
        self.setWindowTitle("ytcrate")
        self.resize(1000, 650)

        self.search = QLineEdit(placeholderText="Search YouTube or paste a link, then Enter")
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(self.run_search)
        self.missing = QPushButton("Download missing")
        self.missing.clicked.connect(self.download_missing)

        bar = QToolBar(movable=False)
        bar.setIconSize(QSize(16, 16))
        bar.addWidget(self.search)
        bar.addWidget(self.missing)
        menu_button = QPushButton("Options")
        menu = QMenu(menu_button)
        self.cookies = QAction("Use Firefox cookies (if YouTube asks to sign in)", menu, checkable=True)
        self.cookies.setChecked(self.settings.value("cookies", False, type=bool))
        self.cookies.toggled.connect(lambda on: self.settings.setValue("cookies", on))
        menu.addAction(self.cookies)
        menu.addAction("Reload playlists and music folder", self.reload)
        menu.addAction("Cancel waiting downloads", self.cancel_waiting)
        menu_button.setMenu(menu)
        bar.addWidget(menu_button)
        self.addToolBar(bar)

        self.sidebar = QListWidget()
        self.sidebar.itemClicked.connect(self.open_playlist)
        self.sidebar.itemActivated.connect(self.open_playlist)

        self.table = TrackTable(self.file_of_row)
        self.table.doubleClicked.connect(lambda index: self.activate(index.row()))
        self.table.customContextMenuRequested.connect(self.context_menu)
        download = QAction("Download", self.table, shortcut=QKeySequence(Qt.Key.Key_Return))
        download.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        download.triggered.connect(self.download_selected)
        self.table.addAction(download)

        self.heading = QLabel("Pick a playlist or search")
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.addWidget(self.heading)
        layout.addWidget(self.table)

        splitter = QSplitter()
        splitter.addWidget(self.sidebar)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([200, 800])
        self.setCentralWidget(splitter)
        self.statusBar().showMessage(f"{len(self.library.files)} tracks from YouTube in {self.music}")
        self.missing.setEnabled(False)
        self.search.setFocus()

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
            lambda e: e == QProcess.ProcessError.FailedToStart and failed("yt-dlp not found")
        )
        process.start(yt.ytdlp(), args)
        return process

    def load_playlists(self):
        def done(out):
            self.sidebar.clear()
            for playlist in yt.parse_playlists(out):
                item = QListWidgetItem(playlist.title)
                item.setData(Qt.ItemDataRole.UserRole, playlist)
                self.sidebar.addItem(item)

        self.playlists_process = self._run(
            yt.list_args(yt.CHANNEL), done,
            lambda e: self.statusBar().showMessage(f"Could not load playlists: {e}"),
        )

    def reload(self):
        self.library.scan()
        self.load_playlists()
        self.refresh()

    def open_playlist(self, item):
        playlist = item.data(Qt.ItemDataRole.UserRole)
        self._load_tracks(playlist.url, playlist.title, playlist.title)

    def run_search(self):
        text = self.search.text().strip()
        if text:
            self.sidebar.clearSelection()
            self.sidebar.setCurrentItem(None)
            self._load_tracks(yt.search_url(text), f"Search: {text}", None)

    def _load_tracks(self, url, heading, playlist):
        # Only the newest request may fill the table
        if self.listing is not None:
            self.listing.finished.disconnect()
            self.listing.kill()
            self.listing.deleteLater()
            self.listing = None
        self.heading.setText(f"{heading} …")
        self.show_tracks([])

        def done(out):
            self.listing = None
            self.heading.setText(heading)
            self.show_tracks(yt.parse_tracks(out, playlist))

        def failed(message):
            self.listing = None
            self.heading.setText(f"{heading}: {message}")

        self.listing = self._run(yt.list_args(url), done, failed)

    # ---- table -----------------------------------------------------------

    def show_tracks(self, tracks):
        self.tracks = tracks
        self.table.setRowCount(len(tracks))
        for row, track in enumerate(tracks):
            length = f"{track.duration // 60}:{track.duration % 60:02d}" if track.duration else ""
            for column, text in enumerate(("", track.title, track.channel, length)):
                self.table.setItem(row, column, QTableWidgetItem(text))
        self.refresh()

    def status_of(self, track) -> tuple[str, str, QColor | None]:
        status, tip = self.state.get(track.id, ("", ""))
        if status == "failed":
            return "✗ failed", tip, RED
        if status:
            return status, tip, None
        if path := self.library.path(track.id):
            return "✓ ready", path, GREEN
        if not track.available:
            return "unavailable", "", GREY
        return "", "Double-click to download", None

    def refresh(self):
        for row, track in enumerate(self.tracks):
            text, tip, color = self.status_of(track)
            item = self.table.item(row, STATUS)
            item.setText(text)
            item.setForeground(color or self.palette().text())
            for column in range(4):
                self.table.item(row, column).setToolTip(tip)
        missing = len(self.missing_tracks())
        from_playlist = bool(self.tracks) and self.tracks[0].playlist is not None
        self.missing.setText(f"Download missing ({missing})" if missing and from_playlist else "Download missing")
        self.missing.setEnabled(bool(missing and from_playlist))
        if self.running or self.queue:
            self.statusBar().showMessage(f"Downloading {len(self.running)}, waiting {len(self.queue)}")

    def file_of_row(self, row):
        return self.library.path(self.tracks[row].id) if row < len(self.tracks) else None

    def context_menu(self, position):
        rows = self.table.rows()
        if not rows:
            return
        menu = QMenu(self)
        menu.addAction("Download", self.download_selected)
        track, path = self.tracks[rows[0]], self.file_of_row(rows[0])
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(track.url)))
        if path:
            folder = QUrl.fromLocalFile(str(Path(path).parent))
            menu.addAction("Open folder", lambda: QDesktopServices.openUrl(folder))
        menu.exec(self.table.viewport().mapToGlobal(position))

    # ---- downloads ---------------------------------------------------------

    def is_busy(self, track):
        return track.id in self.running or any(t.id == track.id for t in self.queue)

    def missing_tracks(self):
        return [
            t for t in self.tracks
            if t.available and not self.library.path(t.id) and not self.is_busy(t)
            # In the archive without a file: deleted on purpose, only on request
            and t.id not in self.library.archived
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
        result = {"path": None}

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
                if track.playlist is not None:
                    self.library.archived.add(track.id)
                self.statusBar().showMessage(f"Ready: {Path(path).name}")
            elif attempt < ATTEMPTS and yt.worth_retrying(error):
                self._retry(track, attempt + 1)
            else:
                self.state[track.id] = ("failed", yt.error_text(error))
                self.statusBar().showMessage(f"{track.title}: {yt.error_text(error)}")
            self._next()

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        archived = track.id in self.library.archived
        args = yt.download_args(track, self.music, self.temp, archived, self.cookies.isChecked())
        process.start(yt.ytdlp(), args)

    def _retry(self, track, attempt):
        self.running[track.id] = None  # keeps its place while waiting
        self.state[track.id] = (f"retry {attempt - 1}", "YouTube refused the download (403)")
        QTimer.singleShot(
            RETRY_PAUSE_MS,
            lambda: self._start(track, attempt) if track.id in self.running else None,
        )

    def closeEvent(self, event):
        self.queue.clear()
        processes = [*self.running.values(), self.listing, self.playlists_process]
        self.running.clear()
        for process in processes:
            try:
                if process is not None and process.state() != QProcess.ProcessState.NotRunning:
                    process.finished.disconnect()
                    process.terminate()
                    process.waitForFinished(2000)
            except RuntimeError:  # already deleted by Qt
                pass
        shutil.rmtree(self.temp, ignore_errors=True)
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ytcrate")
    app.setDesktopFileName("ytcrate")
    music = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path.home() / "Music"
    if not music.is_dir():
        sys.exit(f"Not a folder: {music}")
    window = Window(music, QSettings("ytcrate", "ytcrate"))
    window.show()
    sys.exit(app.exec())
