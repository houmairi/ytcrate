"""Covers of crates and playlists (issues/21-covers.md): `Covers.cover(crate or playlist, size)`.

Crates show one of the drawings in assets/covers, each also turned by 180° (DRAWINGS). A new
crate gets the one used least; which one is kept in the app settings ("crate_covers", by crate
name), moves along when the crate is renamed and goes when it is deleted. An empty crate is a
plain cream sleeve.

Playlists show their YouTube thumbnail, cropped to a square from the middle, once thumbs.py has
loaded it into the covers folder; until then (or without internet) a drawing chosen by the
playlist's id, so it is always the same one.

Pixmaps are drawn for the screen's device pixel ratio, so they are sharp on high-DPI screens.
"""

import json
import os
import zlib
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtSvg import QSvgRenderer

from . import crates, theme, thumbs, yt

FOLDER = Path(__file__).resolve().parent / "assets" / "covers"
TURNED = "-turned"  # a drawing's name with this: the same turned by 180°
SETTING = "crate_covers"  # crate name -> drawing, as JSON
PIXMAPS = 600  # pixmaps kept drawn; more: start again
_STEMS = sorted(f.stem for f in FOLDER.glob("*.svg"))
DRAWINGS = _STEMS + [stem + TURNED for stem in _STEMS]


def drawn() -> int:
    """How many drawings QtSvg can draw (all of DRAWINGS: the build brought them and QtSvg)."""
    valid = [stem for stem in _STEMS if QSvgRenderer(str(FOLDER / f"{stem}.svg")).isValid()]
    return 2 * len(valid)


def least_used(used) -> str:
    """The drawing a new crate gets: the one the fewest crates have, the first of them on a tie."""
    counts = {drawing: 0 for drawing in DRAWINGS}
    for drawing in used:
        if drawing in counts:
            counts[drawing] += 1
    return min(DRAWINGS, key=lambda d: counts[d])  # min keeps the first of equal ones


def drawing_for(key: str) -> str:
    """A drawing chosen by a playlist's id: always the same one for the same id."""
    return DRAWINGS[zlib.crc32(key.encode("utf-8")) % len(DRAWINGS)]


def crop_square(image: QImage) -> QImage:
    """The biggest square from the middle of a picture."""
    side = min(image.width(), image.height())
    return image.copy((image.width() - side) // 2, (image.height() - side) // 2, side, side)


def drawing_image(drawing: str, side: int) -> QImage:
    """A drawing, side × side pixels; a name it does not know: plain cream."""
    image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(theme.CREAM))
    stem = drawing.removesuffix(TURNED)
    renderer = QSvgRenderer(str(FOLDER / f"{stem}.svg")) if stem in _STEMS else None
    if renderer is not None and renderer.isValid():
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if drawing.endswith(TURNED):
            painter.translate(side, side)
            painter.rotate(180)
        renderer.render(painter, QRectF(0, 0, side, side))
        painter.end()
    return image


def sleeve(image: QImage | None, size: int, ratio: float) -> QPixmap:
    """A square pixmap of size logical pixels for a screen of this device pixel ratio, its corners
    rounded (theme.COVER_RADIUS): the picture scaled to fill it, plain cream without one."""
    side = max(1, round(size * ratio))
    pixmap = QPixmap(side, side)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    path = QPainterPath()
    radius = theme.COVER_RADIUS * ratio
    path.addRoundedRect(QRectF(0, 0, side, side), radius, radius)
    painter.setClipPath(path)
    painter.fillRect(0, 0, side, side, QColor(theme.CREAM))
    if image is not None and not image.isNull():
        scaled = image.scaled(side, side, Qt.AspectRatioMode.IgnoreAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
        painter.drawImage(0, 0, scaled)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def screen_ratio() -> float:
    """The device pixel ratio of the screen with the highest one (1.0 without a screen)."""
    app = QGuiApplication.instance()
    screens = QGuiApplication.screens() if app is not None else []
    return max([s.devicePixelRatio() for s in screens] or [1.0])


class Covers:
    """The covers of one window: crate drawings in its settings, thumbnails in folder."""

    def __init__(self, settings, folder: Path):
        self.settings = settings
        self.folder = Path(folder)
        self.failed: set[str] = set()  # thumbnails that did not load this time: drawings
        self._pixmaps: dict[tuple, QPixmap] = {}
        self._used: set[Path] = set()  # thumbnails shown this time (made young again once)

    # ---- which drawing a crate has -----------------------------------------------------

    def crate_drawings(self) -> dict[str, str]:
        try:
            data = json.loads(self.settings.value(SETTING, "{}", type=str) or "{}")
        except (ValueError, TypeError):
            return {}
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}

    def _save(self, drawings: dict[str, str]):
        self.settings.setValue(SETTING, json.dumps(drawings, ensure_ascii=False, sort_keys=True))
        self.settings.sync()

    def crate_drawing(self, name: str) -> str:
        """The crate's drawing; a crate that has none yet gets the one used least."""
        drawings = self.crate_drawings()
        if drawings.get(name) not in DRAWINGS:
            drawings[name] = least_used(d for n, d in drawings.items() if n != name)
            self._save(drawings)
        return drawings[name]

    def keep_crates(self, names):
        """Crates not among names are gone (deleted outside ytcrate): their drawings are free again.
        Crates without one get theirs, in the order of their names."""
        names = sorted(set(names), key=str.lower)
        drawings = {n: d for n, d in self.crate_drawings().items() if n in names and d in DRAWINGS}
        for name in names:
            if name not in drawings:
                drawings[name] = least_used(drawings.values())
        if drawings != self.crate_drawings():
            self._save(drawings)

    def rename_crate(self, old: str, new: str):
        drawings = self.crate_drawings()
        if old in drawings and old != new:
            drawings[new] = drawings.pop(old)
            self._save(drawings)

    def forget_crate(self, name: str):
        drawings = self.crate_drawings()
        if drawings.pop(name, None) is not None:
            self._save(drawings)

    # ---- thumbnails ----------------------------------------------------------------------

    def thumbnail_file(self, playlist: yt.Playlist) -> Path | None:
        """The loaded thumbnail of a playlist, None if it has none (yet)."""
        if not playlist.thumbnail or playlist.thumbnail in self.failed:
            return None
        file = self.folder / thumbs.file_name(playlist.thumbnail)
        return file if file.is_file() else None

    def wanted(self, playlists) -> list[str]:
        """Thumbnails of these playlists still to load (not loaded, not failed this time)."""
        urls = (p.thumbnail for p in playlists if p is not None and p.thumbnail)
        return [u for u in dict.fromkeys(urls) if u not in self.failed and thumbs.allowed(u)
                and not (self.folder / thumbs.file_name(u)).is_file()]

    def _thumbnail_image(self, file: Path) -> QImage | None:
        image = QImage(str(file))
        if image.isNull():
            return None
        if file not in self._used:  # shown: the cache keeps it longest (thumbs.trim)
            self._used.add(file)
            try:
                os.utime(file)
            except OSError:
                pass
        return crop_square(image)

    # ---- pixmaps ---------------------------------------------------------------------------

    def cover(self, thing, size: int, ratio: float | None = None) -> QPixmap:
        """The cover of a crate (crates.Crate) or a playlist (yt.Playlist), size × size logical
        pixels, drawn for the device pixel ratio (the screen's highest if not given)."""
        ratio = ratio or screen_ratio()
        if isinstance(thing, crates.Crate):
            drawing = self.crate_drawing(thing.name)  # an empty one has its drawing too, for later
            key = ("drawing", drawing) if thing.tracks else ("empty",)
        else:
            file = self.thumbnail_file(thing)
            key = ("thumbnail", file) if file is not None else ("drawing", drawing_for(thing.id))
        key += (size, ratio)
        if key in self._pixmaps:
            return self._pixmaps[key]
        side = max(1, round(size * ratio))
        image = None
        if key[0] == "drawing":
            image = drawing_image(key[1], side)
        elif key[0] == "thumbnail":
            image = self._thumbnail_image(key[1])
            if image is None:  # a broken file: never again this time, the drawing instead
                self.failed.add(thing.thumbnail)
                return self.cover(thing, size, ratio)
        if len(self._pixmaps) > PIXMAPS:
            self._pixmaps.clear()
        pixmap = self._pixmaps[key] = sleeve(image, size, ratio)
        return pixmap

    def icon(self, thing, size: int) -> QIcon:
        """The cover as an icon, sharp on normal and high-DPI screens."""
        icon = QIcon()
        for ratio in sorted({1.0, 2.0, screen_ratio()}):
            icon.addPixmap(self.cover(thing, size, ratio))
        return icon
