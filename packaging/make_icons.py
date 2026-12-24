"""The app icon from design/icon.svg (and design/icon-small.svg up to 32 px), drawn with QtSvg.

Writes packaging/ytcrate.ico (Windows), packaging/ytcrate.icns (macOS) and ytcrate/assets/icons/
ytcrate-<size>.png (the window icon, app.window_icon(), and the AppImage's icon folders). The results
are in the repository, so a build needs no tool for this: run it again after the SVGs change.

    python3 packaging/make_icons.py
"""

import struct
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
BIG, SMALL = ROOT / "design" / "icon.svg", ROOT / "design" / "icon-small.svg"
SMALL_UP_TO = 32  # px: the simpler picture up to here
ICO, ICNS = ROOT / "packaging" / "ytcrate.ico", ROOT / "packaging" / "ytcrate.icns"
PNG_FOLDER = ROOT / "ytcrate" / "assets" / "icons"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
PNG_SIZES = ICO_SIZES  # the window icon and the AppImage's hicolor folders
# icns: PNG entries (macOS 10.7 and later); @2x entries are the doubled size, drawn for it
ICNS_TYPES = [
    (b"icp4", 16), (b"ic11", 32), (b"icp5", 32), (b"ic12", 64), (b"icp6", 64),
    (b"ic07", 128), (b"ic13", 256), (b"ic08", 256), (b"ic14", 512), (b"ic09", 512), (b"ic10", 1024),
]


def svg_for(size: int) -> Path:
    return SMALL if size <= SMALL_UP_TO else BIG


def draw(size: int) -> QImage:
    renderer = QSvgRenderer(str(svg_for(size)))
    if not renderer.isValid():
        sys.exit(f"Not a valid SVG: {svg_for(size)}")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return image


def png(size: int) -> bytes:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    draw(size).save(buffer, "PNG")
    buffer.close()
    return bytes(data)


def ico(images: dict[int, bytes]) -> bytes:
    """An .ico with PNG entries (Windows Vista and later)."""
    head = struct.pack("<HHH", 0, 1, len(images))
    entries, body = b"", b""
    offset = len(head) + 16 * len(images)
    for size, data in sorted(images.items()):
        side = 0 if size >= 256 else size  # 0 means 256
        entries += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    return head + entries + body


def icns(images: dict[bytes, bytes]) -> bytes:
    body = b"".join(struct.pack(">4sI", kind, 8 + len(data)) + data for kind, data in images.items())
    return struct.pack(">4sI", b"icns", 8 + len(body)) + body


def main():
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])  # noqa: F841
    pngs = {size: png(size) for size in sorted(set(ICO_SIZES + PNG_SIZES + [s for _, s in ICNS_TYPES]))}
    ICO.write_bytes(ico({size: pngs[size] for size in ICO_SIZES}))
    ICNS.write_bytes(icns({kind: pngs[size] for kind, size in ICNS_TYPES}))
    PNG_FOLDER.mkdir(parents=True, exist_ok=True)
    for size in PNG_SIZES:
        (PNG_FOLDER / f"ytcrate-{size}.png").write_bytes(pngs[size])
    print(f"{ICO.relative_to(ROOT)}, {ICNS.relative_to(ROOT)}, {PNG_FOLDER.relative_to(ROOT)}/ytcrate-*.png")


if __name__ == "__main__":
    main()
