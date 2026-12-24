import os
import struct
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "packaging"))
import make_icons  # noqa: E402

from ytcrate import app as app_module  # noqa: E402


@pytest.fixture(scope="module")
def qt():
    return QApplication.instance() or QApplication([])


def image(data: bytes) -> QImage:
    result = QImage()
    assert result.loadFromData(data, "PNG")
    return result.convertToFormat(QImage.Format.Format_ARGB32)


def ico_entries(data: bytes) -> list[tuple[int, bytes]]:
    reserved, kind, count = struct.unpack_from("<HHH", data)
    assert (reserved, kind) == (0, 1)
    entries = []
    for i in range(count):
        side, _, _, _, _, bits, length, offset = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        assert bits == 32
        entries.append((side or 256, data[offset:offset + length]))
    return entries


def icns_entries(data: bytes) -> list[tuple[bytes, bytes]]:
    magic, length = struct.unpack_from(">4sI", data)
    assert magic == b"icns" and length == len(data)
    entries, at = [], 8
    while at < len(data):
        kind, size = struct.unpack_from(">4sI", data, at)
        entries.append((kind, data[at + 8:at + size]))
        at += size
    assert at == len(data)
    return entries


def differs(a: QImage, b: QImage) -> int:
    """The biggest difference of a colour channel between two pictures of the same size."""
    assert a.size() == b.size()
    worst = 0
    for y in range(a.height()):
        for x in range(a.width()):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            worst = max(worst, *(abs((pa >> s & 255) - (pb >> s & 255)) for s in (0, 8, 16, 24)))
    return worst


def test_windows_icon_has_every_size_drawn_for_it(qt):
    entries = ico_entries(make_icons.ICO.read_bytes())
    assert [side for side, _ in entries] == [16, 24, 32, 48, 64, 128, 256]
    for side, data in entries:
        assert image(data).size() == QSize(side, side)


def test_macos_icon_has_the_retina_sizes(qt):
    entries = icns_entries(make_icons.ICNS.read_bytes())
    sizes = dict(make_icons.ICNS_TYPES)
    assert [kind for kind, _ in entries] == [kind for kind, _ in make_icons.ICNS_TYPES]
    for kind, data in entries:
        assert image(data).size() == QSize(sizes[kind], sizes[kind]), kind


def test_small_sizes_use_the_simpler_picture():
    assert [make_icons.svg_for(s).name for s in (16, 24, 32, 48, 1024)] == \
        ["icon-small.svg"] * 3 + ["icon.svg"] * 2


def test_kept_icons_match_the_svgs(qt):
    """After a change to design/icon*.svg, packaging/make_icons.py has to run again."""
    assert app_module.ICON_SIZES == make_icons.PNG_SIZES
    for size in make_icons.PNG_SIZES:
        kept = QImage(str(app_module.ICONS / f"ytcrate-{size}.png")).convertToFormat(QImage.Format.Format_ARGB32)
        assert differs(kept, make_icons.draw(size)) <= 24, size  # other Qt versions draw edges a little differently
    for side, data in ico_entries(make_icons.ICO.read_bytes()):
        assert differs(image(data), make_icons.draw(side)) <= 24, side


def test_small_icons_sit_on_whole_pixels(qt):
    """Sharp at 16 and 32 px: the sleeve and its bars of the small picture fill whole pixels."""
    for size in (16, 32):
        drawn = make_icons.draw(size)
        middle = drawn.pixelColor(size * 5 // 16, size * 12 // 16)  # inside the middle bar
        edge = drawn.pixelColor(size * 7 // 16, size * 12 // 16)  # just right of it: the sleeve
        assert middle.name() == "#1f1510", size
        assert edge.name() == "#a9cdd3", size


def test_window_icon_has_every_size(qt):
    icon = app_module.window_icon()
    assert not icon.isNull()
    assert sorted(s.width() for s in icon.availableSizes()) == app_module.ICON_SIZES


def test_main_sets_the_window_icon(qt, monkeypatch, tmp_path):
    """The icon also shows when ytcrate runs from the git checkout."""
    seen = []
    monkeypatch.setattr(app_module, "QApplication", lambda args: qt)
    monkeypatch.setattr(app_module, "legal_notice", lambda settings: False)
    monkeypatch.setattr(app_module.theme, "apply", lambda app: None)
    monkeypatch.setattr(qt, "setApplicationName", lambda name: None)
    monkeypatch.setattr(qt, "setDesktopFileName", lambda name: None)
    monkeypatch.setattr(qt, "setWindowIcon", lambda icon: seen.append(icon))
    with pytest.raises(SystemExit):
        app_module.main([str(tmp_path)])
    assert len(seen) == 1 and not seen[0].isNull()


def test_builds_use_the_icon():
    spec = (ROOT / "packaging" / "ytcrate.spec").read_text(encoding="utf-8")
    assert '"packaging" / "ytcrate.ico"' in spec and "icon=str(icon)" in spec and "icon=str(icns)" in spec
    appimage = (ROOT / "packaging" / "appimage.sh").read_text(encoding="utf-8")
    assert "design/icon.svg" in appimage and "hicolor" in appimage
    assert "Icon=ytcrate\n" in (ROOT / "packaging" / "ytcrate.desktop").read_text(encoding="utf-8")
