"""The first start on one screen (issues/27-first-start.md, design/first-start.png): left a fog
block with "ytcrate" and bars, right "Set up yt-dlp" and "Your YouTube channel", "Start" once
the channel is saved or skipped. The two parts are widgets of their own: Options → Set up yt-dlp…
and My YouTube channel… show the same ones in a dialog (app.YtdlpDialog, app.ChannelDialog)."""

from html import escape
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout,
    QWidget,
)

from . import system, theme, update, yt, ytdlp_fetch

NO_JS_RUNTIME = (
    "yt-dlp needs Deno (deno.com) or Node.js (nodejs.org) for YouTube: install one of them"
)
NO_CHANNEL_SAVED = "No own channel: My playlists stays empty. Options changes it later."
TAGLINE = "Your playlists, crates and set lists in one place, with BPM and key."
# The bars in the fog block (design/first-start.png): colour and height out of BARS_HEIGHT
BARS = [(theme.RUST, 190), (theme.DARK, 340), (theme.CREAM, 260), (theme.HONEY, 420), (theme.DARK, 150),
        (theme.RUST, 300)]
BARS_HEIGHT, BAR_WIDTH, BAR_GAP = 440, 62, 22
FOG_MARGIN = 48  # around the name in the fog block
SIDE_MARGIN = 64  # left and right of the two parts


def _label(text: str = "", name: str = "", rich: bool = False) -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    if rich:
        label.setOpenExternalLinks(True)
    return label


def manual_hint() -> str:
    return (
        f"You can also install it yourself (<a href='{ytdlp_fetch.INSTALL_HELP}'>how</a>,"
        " e.g. with pip or your package manager) and start ytcrate again."
    )


def ready_text(found: yt.Ytdlp | None) -> str:
    return f"yt-dlp {found.version} is ready" if found and found.version else "yt-dlp is ready"


class YtdlpSetup(QWidget):
    """Says what is downloaded from where, then fetches and checks it, on a click only.
    Progress and errors show in it; installed(path) once it is there."""

    installed = Signal(str)
    resized = Signal()  # a part was shown or hidden (a dialog fits its size again)

    releases = ytdlp_fetch.RELEASES  # tests point it at a local folder

    def __init__(self, folder: Path, missing: bool = True):
        super().__init__()
        self.folder = Path(folder)
        self.process: QProcess | None = None
        self.path: str | None = None  # the installed yt-dlp once done
        self.name = name = ytdlp_fetch.asset()
        intro = "ytcrate uses yt-dlp to download" + (", and none was found on this computer." if missing else ".")
        if name:
            intro += (
                " It comes from its official releases on GitHub (about 25-40 MB), and its checksum is"
                " checked. yt-dlp is a separate free program, not part of ytcrate."
            )
        else:
            intro += f" yt-dlp has no standalone binary for this system. {manual_hint()}"
        self.text = _label(intro, "setupText", rich=True)
        self.details = _label(self.details_text() if name else "", "setupText", rich=True)
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.details.hide()
        self.details_button = theme.kind(QPushButton("Details"), theme.OUTLINE)
        self.details_button.setCheckable(True)
        self.details_button.setAccessibleDescription("Which file, where it goes, how to install it yourself")
        self.details_button.toggled.connect(self._show_details)
        self.details_button.setVisible(bool(name))
        self.runtime = _label(f"{NO_JS_RUNTIME}.", "setupWarning")
        self.runtime.setVisible(yt.js_runtime() is None)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName("Downloading yt-dlp")
        self.bar.hide()
        self.error = _label("", "setupError", rich=True)
        self.error.hide()
        self.ready = _label("", "setupReady")
        self.ready.hide()
        self.download = theme.kind(QPushButton("Download yt-dlp"), theme.MAIN)
        self.download.setEnabled(bool(name))
        self.download.clicked.connect(self.start)
        self.later = QPushButton("Not now")
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(10)
        self.buttons.addWidget(self.download)
        self.buttons.addWidget(self.later)
        self.buttons.addStretch(1)
        self.buttons.addWidget(self.details_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self.ready)
        layout.addWidget(self.text)
        layout.addWidget(self.details)
        layout.addWidget(self.runtime)
        layout.addWidget(self.bar)
        layout.addWidget(self.error)
        layout.addLayout(self.buttons)

    def details_text(self) -> str:
        return (
            f"<p>It downloads <b>{escape(self.name or '')}</b>, the standalone yt-dlp for this system, from"
            f" <a href='{ytdlp_fetch.PROJECT}/releases'>github.com/yt-dlp/yt-dlp</a>. Its SHA-256 checksum"
            f" is checked against the release's {ytdlp_fetch.SUMS}, then it goes to<br>"
            f"<code>{escape(str(self.folder))}</code></p>"
            "<p>yt-dlp has its own licences. A newer yt-dlp you install yourself is used instead.</p>"
            f"<p>{manual_hint()}</p>"
        )

    def _show_details(self, on: bool):
        self.details.setVisible(on)
        self.resized.emit()

    def show_ready(self, found: yt.Ytdlp | None):
        """yt-dlp is there: one line instead of the text and the buttons."""
        self.ready.setText(ready_text(found))
        self.ready.show()
        for widget in (self.text, self.details, self.details_button, self.bar, self.error, self.download, self.later):
            widget.hide()
        self.runtime.setVisible(yt.js_runtime() is None)
        self.resized.emit()

    def start(self):
        if self.process is not None:
            return
        self.error.hide()
        self.download.setEnabled(False)
        self.bar.setValue(0)
        self.bar.show()
        self.resized.emit()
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
                self.show_ready(yt.ytdlp_info(refresh=True))
                self.installed.emit(self.path)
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
        self.resized.emit()

    def cancel(self):
        """Stops a download: nothing is half set up (yt-dlp only takes its place once checked)."""
        process, self.process = self.process, None
        if process is None:
            return
        try:
            process.finished.disconnect()
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()
        except RuntimeError:  # already deleted by Qt
            pass
        (self.folder / (ytdlp_fetch.binary_name() + ".part")).unlink(missing_ok=True)
        self.bar.hide()
        self.download.setEnabled(bool(self.name))


class ChannelForm(QWidget):
    """Asks for the own YouTube channel: @handle or link, checked. saved(url) on "Save channel"
    ("" = none), skipped() on "Skip" (first=True only)."""

    saved = Signal(str)
    skipped = Signal()

    def __init__(self, current: str = "", first: bool = False):
        super().__init__()
        intro = (
            "Its playlists show under \"My playlists\". Type its @handle (e.g. @Roktoru) or paste a"
            " link to it."
        )
        intro += (" Skip it to use ytcrate without one; Options changes it later." if first
                  else " Leave it empty for none.")
        self.text = _label(intro, "setupText")
        self.label = QLabel("@handle or channel link")
        self.label.setObjectName("setupLabel")
        self.field = QLineEdit(yt.channel_name(current), placeholderText="@yourchannel")
        self.field.setAccessibleName("@handle or channel link")
        self.field.setClearButtonEnabled(True)
        self.field.setMinimumWidth(320)
        self.field.returnPressed.connect(self.save)
        self.label.setBuddy(self.field)
        self.error = _label("", "setupError")
        self.error.hide()
        self.note = _label("", "setupReady")  # what was saved, once it is
        self.note.hide()
        self.save_button = theme.kind(QPushButton("Save channel"), theme.MAIN)
        self.save_button.clicked.connect(self.save)
        self.skip_button = QPushButton("Skip")
        self.skip_button.clicked.connect(self.skip)
        self.skip_button.setVisible(first)
        self.buttons = QHBoxLayout()
        self.buttons.setSpacing(10)
        self.buttons.addWidget(self.save_button)
        self.buttons.addWidget(self.skip_button)
        self.buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self.text)
        layout.addWidget(self.label)
        layout.addWidget(self.field)
        layout.addWidget(self.error)
        layout.addLayout(self.buttons)
        layout.addWidget(self.note)

    def url(self) -> str | None:
        """The channel typed ("" = none), None (and the error shown) if it is not one."""
        url = yt.channel_url(self.field.text())
        self.error.setVisible(url is None)
        if url is None:
            self.error.setText("Not a channel: type @handle or paste a youtube.com/@… link")
        return url

    def save(self):
        url = self.url()
        if url is None:
            return
        self.note.setText(f"Saved: {yt.channel_name(url)}. Its playlists show under My playlists."
                          if url else NO_CHANNEL_SAVED)
        self.saved.emit(url)

    def skip(self):
        self.error.hide()
        self.note.setText(NO_CHANNEL_SAVED)
        self.skipped.emit()


class Bars(QWidget):
    """The fog block's six bars, standing on its lower edge; lower when there is less room."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def paintEvent(self, event):
        painter = QPainter(self)
        scale = min(1.0, self.height() / BARS_HEIGHT)
        width = min(BAR_WIDTH, (self.width() - (len(BARS) - 1) * BAR_GAP) / len(BARS))
        for i, (colour, height) in enumerate(BARS):
            h = round(height * scale)
            painter.fillRect(round(i * (width + BAR_GAP)), self.height() - h, round(width), h, QColor(colour))


class FirstStart(QFrame):
    """The screen. channel_saved(url) on Save or Skip ("" = none), ytdlp_installed(path),
    started() on "Start"; the window does the rest. need_channel=False: the channel part stays
    out and Start shows at once."""

    channel_saved = Signal(str)
    ytdlp_installed = Signal(str)
    started = Signal()

    def __init__(self, folder: Path, found: yt.Ytdlp | None, need_channel: bool):
        super().__init__()
        self.setObjectName("firstStart")
        self.setAccessibleName("First start")
        fog = QFrame()
        fog.setObjectName("firstFog")
        name = QLabel("ytcrate")
        name.setObjectName("firstName")
        tagline = _label(TAGLINE, "firstTagline")
        tagline.setMaximumWidth(440)
        self.bars = Bars()
        left = QVBoxLayout(fog)
        left.setContentsMargins(FOG_MARGIN, FOG_MARGIN, FOG_MARGIN, 0)
        left.setSpacing(14)
        left.addWidget(name)
        left.addWidget(tagline)
        left.addSpacing(26)
        left.addWidget(self.bars, 1)

        self.ytdlp = YtdlpSetup(folder, missing=found is None)
        self.ytdlp.installed.connect(self.ytdlp_installed)
        self.ytdlp.later.clicked.connect(self.not_now)
        if found is not None:
            self.ytdlp.show_ready(found)
        self.later_note = _label("Later under Options → Set up yt-dlp…", "setupText")
        self.later_note.hide()
        self.channel = ChannelForm(first=True)
        self.channel.field.setObjectName("channelField")  # on the ground's colour, as in the picture
        self.channel.saved.connect(self._channel_done)
        self.channel.skipped.connect(lambda: self._channel_done(""))
        self.start = theme.kind(QPushButton("Start"), theme.MAIN)
        self.start.setMinimumWidth(120)
        self.start.setVisible(not need_channel)
        self.start.clicked.connect(self.started)

        parts = QWidget()
        parts.setObjectName("firstParts")
        column = QVBoxLayout(parts)
        column.setContentsMargins(SIDE_MARGIN, FOG_MARGIN, SIDE_MARGIN, 24)
        column.setSpacing(14)
        column.addStretch(1)
        column.addWidget(_label("Set up yt-dlp", "firstHeading"))
        column.addWidget(self.ytdlp)
        column.addWidget(self.later_note)
        self.channel_part = [self._line(), _label("Your YouTube channel", "firstHeading"), self.channel]
        column.addSpacing(30)
        column.addWidget(self.channel_part[0])
        column.addSpacing(30)
        for widget in self.channel_part[1:]:
            column.addWidget(widget)
            widget.setVisible(need_channel)
        self.channel_part[0].setVisible(need_channel)
        column.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("firstScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(parts)
        foot = QHBoxLayout()
        foot.setContentsMargins(SIDE_MARGIN, 0, 32, 28)
        foot.addStretch(1)
        foot.addWidget(self.start)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        right.addWidget(scroll, 1)
        right.addLayout(foot)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(fog, 1)
        row.addLayout(right, 1)
        self.need_channel = need_channel

    @staticmethod
    def _line() -> QFrame:
        line = QFrame()
        line.setObjectName("firstLine")
        line.setFixedHeight(1)
        return line

    def not_now(self):
        """yt-dlp later: a running download stops, Download stays for a change of mind."""
        self.ytdlp.cancel()
        self.ytdlp.later.hide()
        self.later_note.show()

    def _channel_done(self, url: str):
        self.channel.note.show()
        self.start.show()
        self.channel_saved.emit(url)
        self.start.setFocus()

    def focus_first(self):
        """The keyboard starts on the first thing to do."""
        if self.ytdlp.download.isVisibleTo(self) and self.ytdlp.download.isEnabled():
            self.ytdlp.download.setFocus()
        elif self.need_channel:
            self.channel.field.setFocus()
        else:
            self.start.setFocus()

    def stop(self):
        """The window closes: a download still running stops, nothing is half set up."""
        self.ytdlp.cancel()
