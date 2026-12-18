"""The window: playlists and genres on the left, tracks on the right, drag tracks to Mixxx."""

import json
import shutil
import sys
import tempfile
from collections import deque
from pathlib import Path

from PySide6.QtCore import QMimeData, QProcess, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QPushButton, QSplitter,
    QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar, QVBoxLayout, QWidget,
)

from . import index, yt
from .library import Library, flac_tags, video_id

PARALLEL = 2
ATTEMPTS = 8
RETRY_PAUSE_MS = 1000
BULK = 5  # from this many waiting tracks on, pause between downloads ...
BULK_PAUSE_MS = 3000  # ... so that YouTube does not block us
STATUS, TITLE, CHANNEL, LENGTH, BPM, KEY = range(6)
HEADERS = ["", "Title", "Channel", "Length", "BPM", "Key"]
COUNT_PROCESSES = 4  # parallel yt-dlp runs that fetch playlist track counts
GREEN, RED, GREY = QColor("#3fa45b"), QColor("#d0503f"), QColor("#8a8a8a")


class TrackTable(QTableWidget):
    """Rows whose file exists can be dragged out as files."""

    def __init__(self, file_of):
        super().__init__(0, len(HEADERS))
        self.file_of = file_of  # row -> path or None
        self.setHorizontalHeaderLabels(HEADERS)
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
        for column, width in ((STATUS, 110), (CHANNEL, 200), (LENGTH, 70), (BPM, 60), (KEY, 50)):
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
    def __init__(self, music: Path, settings: QSettings, mixxx_db: Path | None = None):
        super().__init__()
        self.music = Path(music)
        self.settings = settings
        self.library = Library(self.music)
        self.library.scan()
        self.index = index.TrackIndex(self.music / index.INDEX_NAME)
        self.mixxx = index.Mixxx(mixxx_db or index.MIXXX_DB)
        self.read_mixxx()
        self.tracks: list[yt.Track] = []
        self.current: yt.Playlist | None = None  # the playlist in the track table
        self.state: dict[str, tuple[str, str]] = {}  # video id -> (status, tooltip)
        self.queue: deque[yt.Track] = deque()
        self.running: dict[str, QProcess] = {}
        self.listing: QProcess | None = None
        self.radio_processes: list[QProcess] = []  # the extra mixes of a track radio
        self.playlists_process: QProcess | None = None
        self.genre_playlists: list[yt.Playlist] = []
        self.genre_heading = ""
        self.genre_process: QProcess | None = None
        self.count_processes: list[QProcess] = []
        self.paused = False  # between two bulk downloads
        self.temp = Path(tempfile.mkdtemp(prefix="ytcrate-"))
        self._build()
        self.setAcceptDrops(True)  # a file from Mixxx or ~/Music: its similar tracks
        self.load_playlists()

    # ---- window ---------------------------------------------------------

    def _build(self):
        self.setWindowTitle("ytcrate")
        self.resize(1000, 650)

        self.search = QLineEdit(placeholderText="Search YouTube, paste a link or a file, then Enter")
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

        self.followed = QListWidget()
        self.followed.itemClicked.connect(self.open_followed)
        self.followed.itemActivated.connect(self.open_followed)
        self.followed.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.followed.customContextMenuRequested.connect(self.followed_menu)
        self.show_followed()

        self.genres = QListWidget()
        self.genres.addItems(yt.GENRES)
        self.genres.itemClicked.connect(lambda item: self.open_genre(item.text()))
        self.genres.itemActivated.connect(lambda item: self.open_genre(item.text()))
        self.genre_field = QLineEdit(placeholderText="Other genre, then Enter")
        self.genre_field.setClearButtonEnabled(True)
        self.genre_field.returnPressed.connect(lambda: self.open_genre(self.genre_field.text()))
        self.extra_field = QLineEdit(placeholderText="Extra words: 2026, melodic …")
        self.extra_field.setClearButtonEnabled(True)
        self.extra_field.setText(self.settings.value("genre_extra", "", type=str))
        self.extra_field.textChanged.connect(lambda text: self.settings.setValue("genre_extra", text))
        self.extra_field.returnPressed.connect(self._reopen_genre)

        left = QWidget()
        side = QVBoxLayout(left)
        side.setContentsMargins(0, 6, 0, 0)
        side.addWidget(QLabel("<b>My playlists</b>"))
        side.addWidget(self.sidebar, 3)
        side.addWidget(QLabel("<b>Followed</b>"))
        side.addWidget(self.followed, 2)
        side.addWidget(QLabel("<b>Genres</b>"))
        side.addWidget(self.genres, 2)
        side.addWidget(self.genre_field)
        side.addWidget(self.extra_field)

        self.results = QTableWidget(0, 3)
        self.results.setHorizontalHeaderLabels(["Playlist", "Channel", "Tracks"])
        self.results.verticalHeader().hide()
        self.results.setShowGrid(False)
        self.results.setAlternatingRowColors(True)
        self.results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.results.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.results.setColumnWidth(1, 220)
        self.results.setColumnWidth(2, 70)
        self.results.clicked.connect(lambda index: self.open_genre_playlist(index.row()))
        self.results.activated.connect(lambda index: self.open_genre_playlist(index.row()))
        self.results.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.results.customContextMenuRequested.connect(self.results_menu)

        self.table = TrackTable(self.file_of_row)
        self.table.doubleClicked.connect(lambda index: self.activate(index.row()))
        self.table.customContextMenuRequested.connect(self.context_menu)
        download = QAction("Download", self.table, shortcut=QKeySequence(Qt.Key.Key_Return))
        download.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        download.triggered.connect(self.download_selected)
        self.table.addAction(download)

        self.heading = QLabel("Pick a playlist or a genre, or search")
        self.back = QPushButton("← Playlists")
        self.back.clicked.connect(self.back_to_genre)
        self.back.hide()
        self.follow_button = QPushButton("Follow")
        self.follow_button.setToolTip("Keep this playlist in the sidebar under Followed")
        self.follow_button.clicked.connect(lambda: self.toggle_follow(self.current))
        self.follow_button.hide()
        head = QHBoxLayout()
        head.addWidget(self.back)
        head.addWidget(self.heading, 1)
        head.addWidget(self.follow_button)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(self.results)
        right = QWidget()
        layout = QVBoxLayout(right)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.addLayout(head)
        layout.addWidget(self.stack)

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([220, 780])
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
        _kill(self.playlists_process)  # a reload while the last list is still coming

        def done(out):
            self.playlists_process = None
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
        self.read_mixxx()
        self.load_playlists()
        self.show_tracks(self.tracks)

    def read_mixxx(self):
        """BPM and key from Mixxx, if its database changed; copied into the track index."""
        if self.mixxx.load():
            self.index.sync(self.mixxx)

    def _select_only(self, keep=None):
        for side in (self.sidebar, self.followed, self.genres):
            if side is not keep:
                side.clearSelection()
                side.setCurrentItem(None)

    def open_playlist(self, item):
        playlist = item.data(Qt.ItemDataRole.UserRole)
        self._select_only(self.sidebar)
        self._load_tracks(playlist.url, playlist.title, playlist)

    def run_search(self):
        text = self.search.text().strip()
        if not text:
            return
        self._select_only()
        seed = self.file_seed(text)
        if seed is not None:
            self.open_radio(seed)
            return
        url = yt.playlist_link(text)
        if url is None:
            self._load_tracks(yt.search_url(text), f"Search: {text}", None)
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
        for row in range(self.sidebar.count()):
            playlist = self.sidebar.item(row).data(Qt.ItemDataRole.UserRole)
            if playlist.id == wanted:
                return playlist
        return None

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
        self._show_follow_button()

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
        selected = self.followed.currentItem()
        selected = selected.data(Qt.ItemDataRole.UserRole).id if selected else None
        self.followed.clear()
        for playlist in self.followed_playlists():
            item = QListWidgetItem(playlist.title)
            tip = " · ".join(filter(None, [playlist.channel, playlist.genre]))
            item.setToolTip(tip or playlist.url)
            item.setData(Qt.ItemDataRole.UserRole, playlist)
            self.followed.addItem(item)
            if playlist.id == selected:
                self.followed.setCurrentItem(item)

    def open_followed(self, item):
        playlist = item.data(Qt.ItemDataRole.UserRole)
        self._select_only(self.followed)
        self._load_tracks(playlist.url, playlist.title, playlist)

    def _show_follow_button(self):
        playlist = self.current
        on_table = self.stack.currentWidget() is self.table
        self.follow_button.setVisible(bool(on_table and playlist and playlist.followed and playlist.title))
        if playlist is not None:
            followed = self.followed_playlist(playlist.url) is not None
            self.follow_button.setText("✓ Following" if followed else "Follow")
            self.follow_button.setToolTip(
                "Click to unfollow (files stay)" if followed
                else "Keep this playlist in the sidebar under Followed"
            )

    def _playlist_menu(self, playlist, widget, position):
        menu = QMenu(self)
        if self.followed_playlist(playlist.url):
            menu.addAction("Unfollow", lambda: self.unfollow(playlist))
        else:
            menu.addAction("Follow", lambda: self.follow(playlist))
        menu.addAction("Open on YouTube", lambda: QDesktopServices.openUrl(QUrl(playlist.url)))
        folder = self.music / yt.FOLLOWED_FOLDER / yt.folder_name(playlist.title)
        if folder.is_dir():
            menu.addAction("Open folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))))
        menu.exec(widget.viewport().mapToGlobal(position))

    def followed_menu(self, position):
        item = self.followed.itemAt(position)
        if item is not None:
            self._playlist_menu(item.data(Qt.ItemDataRole.UserRole), self.followed, position)

    def results_menu(self, position):
        row = self.results.rowAt(position.y())
        if 0 <= row < len(self.genre_playlists):
            self._playlist_menu(self.genre_playlists[row], self.results, position)

    # ---- genre browser ------------------------------------------------------

    def open_genre(self, genre):
        if not genre.strip():
            return
        genre = genre.strip()
        query = yt.genre_query(genre, self.extra_field.text())
        self._select_only(self.genres)
        self._stop_genre()
        self.genre_heading = f"Genre: {query}"
        self.genre_playlists = []
        self.show_playlists([])
        self.heading.setText(f"{self.genre_heading} …")

        def done(out):
            self.genre_process = None
            playlists = yt.parse_genre_playlists(out)
            for playlist in playlists:
                playlist.genre = genre
            self.show_playlists(playlists)
            self.heading.setText(f"{self.genre_heading} ({len(self.genre_playlists)} playlists)")
            self.load_counts()

        def failed(message):
            self.genre_process = None
            self.heading.setText(f"{self.genre_heading}: {message}")

        self.genre_process = self._run(yt.genre_args(query), done, failed)

    def _reopen_genre(self):
        """Enter in the extra words field: search the selected genre again."""
        genre = self.genres.currentItem()
        if self.genre_field.text().strip():
            self.open_genre(self.genre_field.text())
        elif genre is not None:
            self.open_genre(genre.text())

    def _stop_genre(self):
        for process in [self.genre_process, *self.count_processes]:
            _kill(process)
        self.genre_process = None
        self.count_processes = []

    def show_playlists(self, playlists):
        self.genre_playlists = playlists
        self.back.hide()
        self.stack.setCurrentWidget(self.results)
        self._show_follow_button()
        self.results.setRowCount(len(playlists))
        for row, playlist in enumerate(playlists):
            for column, text in enumerate((playlist.title, playlist.channel, "…")):
                self.results.setItem(row, column, QTableWidgetItem(text))
            self.results.item(row, 0).setToolTip(playlist.url)
            self.results.item(row, 2).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self._show_count(row)

    def _show_count(self, row):
        count = self.genre_playlists[row].count
        self.results.item(row, 2).setText("…" if count is None else str(count))

    def load_counts(self):
        """Fill in the track counts, a few yt-dlp runs in parallel."""
        playlists = self.genre_playlists
        size = -(-len(playlists) // COUNT_PROCESSES)  # rounded up
        for start in range(0, len(playlists), size or 1):
            self._load_counts(playlists[start : start + size])

    def _load_counts(self, playlists):
        process = QProcess(self)
        rows = {p.id: row for row, p in enumerate(self.genre_playlists)}

        def read():
            while process.canReadLine():
                found = yt.parse_count(bytes(process.readLine()).decode("utf-8", "replace"))
                if found and found[0] in rows:
                    row = rows[found[0]]
                    self.genre_playlists[row].count = found[1]
                    self._show_count(row)

        def finished(*_):
            read()
            if process in self.count_processes:
                self.count_processes.remove(process)
            for playlist in playlists:  # not found or failed
                if playlist.count is None and playlist.id in rows:
                    self.results.item(rows[playlist.id], 2).setText("?")
            process.deleteLater()

        process.readyReadStandardOutput.connect(read)
        process.finished.connect(finished)
        process.errorOccurred.connect(
            lambda e: e == QProcess.ProcessError.FailedToStart and finished()
        )
        self.count_processes.append(process)
        process.start(yt.ytdlp(), yt.count_args(playlists))

    def open_genre_playlist(self, row):
        if row >= len(self.genre_playlists):
            return
        playlist = self.genre_playlists[row]
        # Followed already: keep the saved title, it names the folder
        playlist = self.followed_playlist(playlist.url) or playlist
        self._load_tracks(playlist.url, playlist.title, playlist, from_genre=True)

    def back_to_genre(self):
        self._stop_listing()
        self.back.hide()
        self.stack.setCurrentWidget(self.results)
        self._show_follow_button()
        self.heading.setText(f"{self.genre_heading} ({len(self.genre_playlists)} playlists)")

    # ---- tracks -----------------------------------------------------------

    def _load_tracks(self, url, heading, playlist: yt.Playlist | None, from_genre=False):
        """List a playlist (or a search if playlist is None) into the track table."""
        self._stop_listing()
        self.current = playlist
        self.heading.setText(f"{heading} …")
        self.back.setVisible(from_genre and bool(self.genre_playlists))
        self.show_tracks([])

        def done(out):
            nonlocal heading
            self.listing = None
            if playlist is not None and not playlist.title:  # a pasted link
                info = yt.parse_playlist_info(out, url)
                playlist.title, playlist.channel = info.title, info.channel
                heading = f"{info.title} ({info.channel})" if info.channel else info.title
            self.heading.setText(heading)
            title, followed = (playlist.title, playlist.followed) if playlist else (None, False)
            tracks = yt.parse_tracks(out, title, followed)
            for track in tracks:
                track.source = playlist.url if playlist else url
                track.genre = playlist.genre if playlist else ""
            self.show_tracks(tracks)

        def failed(message):
            self.listing = None
            self.heading.setText(f"{heading}: {message}")

        self.listing = self._run(yt.list_args(url), done, failed)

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
        heading = f"Similar to: {seed.title}"
        self.heading.setText(f"{heading} …")
        self.back.hide()
        self.show_tracks([])
        mixes: dict[str, list[yt.Track]] = {}
        order = [seed.id]

        def finish():
            tracks = yt.mix_radio(seed, [mixes.get(vid, []) for vid in order])
            for track in tracks:
                track.source = yt.radio_url(seed.id)
            self.heading.setText(f"{heading} ({len(tracks)} tracks)" if tracks else f"{heading}: none found")
            self.show_tracks(tracks)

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
                    yt.radio_args(track.id),
                    lambda out, h=holder, vid=track.id: extra_done(h[0], vid, out),
                    lambda _, h=holder, vid=track.id: extra_done(h[0], vid),
                )
                holder.append(process)
                self.radio_processes.append(process)

        def failed(message):
            self.listing = None
            self.heading.setText(f"{heading}: {message}")

        self.listing = self._run(yt.radio_args(seed.id), first, failed)

    def file_seed(self, text) -> yt.Track | None:
        """A track for a FLAC file (path or file:// link) that has its YouTube id in "purl"."""
        text = text.strip()
        path = QUrl(text).toLocalFile() if text.startswith("file:") else text
        if not path.lower().endswith(".flac") or not Path(path).expanduser().is_file():
            return None
        path = str(Path(path).expanduser())
        vid = video_id(path)
        if vid is None:
            self.statusBar().showMessage(f"No YouTube link in the tags of {Path(path).name}")
            return None
        tags = flac_tags(path)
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
                self._select_only()
                self.open_radio(seed)
                return

    @staticmethod
    def _dropped_seed_paths(event):
        urls = event.mimeData().urls() if event.mimeData().hasUrls() else []
        return [u.toLocalFile() for u in urls if u.toLocalFile().lower().endswith(".flac")]

    # ---- table -----------------------------------------------------------

    def show_tracks(self, tracks):
        self.stack.setCurrentWidget(self.table)
        self._show_follow_button()
        if tracks:
            self.read_mixxx()
        self.tracks = tracks
        self.table.setRowCount(len(tracks))
        for row, track in enumerate(tracks):
            length = f"{track.duration // 60}:{track.duration % 60:02d}" if track.duration else ""
            for column, text in enumerate(("", track.title, track.channel, length, "", "")):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.table.item(row, BPM).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.refresh()

    def bpm_key(self, track) -> tuple[float | None, str] | None:
        """From Mixxx for the file on disk, else what the track index last saw."""
        return self.mixxx.get(self.library.path(track.id)) or self.index.bpm_key(track.id)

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
            bpm, key = self.bpm_key(track) or (None, "")
            self.table.item(row, BPM).setText(index.format_bpm(bpm))
            self.table.item(row, KEY).setText(key)
            for column in range(len(HEADERS)):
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
        menu.addAction("Similar tracks", lambda: self.open_radio(track))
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
                self.index.add(track, path, self.mixxx.get(path))
                if yt.uses_archive(track):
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
        processes = [
            *self.running.values(), self.listing, self.playlists_process,
            self.genre_process, *self.count_processes, *self.radio_processes,
        ]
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
