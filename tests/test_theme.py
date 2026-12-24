import os
import re

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import pytest
from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtGui import QFontInfo, QPalette
from PySide6.QtWidgets import QApplication, QPushButton

from ytcrate import theme


@pytest.fixture
def qt():
    """The QApplication with the theme applied; afterwards back to plain Qt for the other tests."""
    app = QApplication.instance() or QApplication([])
    style, palette, font = app.style().name(), app.palette(), app.font()
    warnings = []
    previous = qInstallMessageHandler(
        lambda kind, _, text: warnings.append(text) if kind != QtMsgType.QtDebugMsg else None)
    theme.apply(app)
    app.warnings = warnings
    yield app
    qInstallMessageHandler(previous)
    app.setStyleSheet("")
    app.setStyle(style)
    app.setPalette(palette)
    app.setFont(font)


def test_text_contrast():
    """Every text colour on every ground it is used on: at least 4.5:1 (WCAG AA)."""
    assert round(theme.contrast("#000000", "#ffffff"), 2) == 21
    assert theme.contrast(theme.INK, theme.SHELL) == theme.contrast(theme.SHELL, theme.INK)
    low = [(fg, bg, round(theme.contrast(fg, bg), 2)) for fg, bg in theme.TEXT_PAIRS if theme.contrast(fg, bg) < 4.5]
    assert not low
    # the focus ring (ink around buttons, honey around fields and lists) stands out from its ground: 3:1
    assert theme.contrast(theme.INK, theme.SHELL) >= 3 and theme.contrast(theme.HONEY, theme.SHELL) >= 3
    assert theme.contrast(theme.HONEY, theme.PANEL) >= 3


def test_style_sheet_colours_are_checked():
    """Text colours in the style sheet are ones the contrast test checks."""
    sheet = theme.style_sheet()
    checked = {fg for fg, _ in theme.TEXT_PAIRS} | {theme.DISABLED}
    used = set(re.findall(r"(?<![-\w])color: (#[0-9a-f]{6})", sheet))
    assert used and used <= checked


def test_apply(qt):
    assert qt.palette().color(QPalette.ColorRole.Window).name() == theme.SHELL
    assert qt.palette().color(QPalette.ColorRole.Text).name() == theme.INK
    assert qt.palette().color(QPalette.ColorRole.Highlight).name() == theme.RAISED
    assert "Jost" in qt.font().family() and qt.font().pixelSize() == theme.FONT_SIZE
    assert "Jost" in QFontInfo(qt.font()).family()  # the font that is really used
    button = theme.kind(QPushButton("Download"), theme.MAIN)
    button.ensurePolished()
    assert button.property("kind") == theme.MAIN
    assert button.palette().color(QPalette.ColorRole.Button).name() == theme.HONEY
    assert button.palette().color(QPalette.ColorRole.ButtonText).name() == theme.DARK
    qt.processEvents()
    assert not [w for w in qt.warnings if "style" in w.lower() or "parse" in w.lower()]
    qt.setStyleSheet("")  # the style below the style sheet
    assert qt.style().name().lower() == "fusion"


def test_without_jost(qt, monkeypatch, tmp_path):
    """No font files: the system's sans-serif, no crash."""
    monkeypatch.setattr(theme, "FONTS", tmp_path)
    monkeypatch.setattr(theme, "_family", [])
    assert theme.load_fonts() is None
    font = theme.font()
    assert font.pixelSize() == theme.FONT_SIZE and font.family()
    theme.apply(qt)


def test_font_files():
    """The four weights and the licence are in the package (packaging/ytcrate.spec takes the folder)."""
    for name in [*theme.FONT_FILES, "OFL.txt"]:
        assert (theme.FONTS / name).is_file(), name
    assert "SIL OPEN FONT LICENSE" in (theme.FONTS / "OFL.txt").read_text(encoding="utf-8")


def test_main_applies_it_before_the_legal_notice(qt, monkeypatch, tmp_path):
    """The first dialog (the legal notice) already has the look."""
    from ytcrate import app as app_module

    seen = []
    qt.setStyleSheet("")
    monkeypatch.setattr(app_module, "QApplication", lambda args: qt)
    monkeypatch.setattr(app_module, "legal_notice", lambda settings: seen.append(qt.styleSheet()) or False)
    monkeypatch.setattr(qt, "setApplicationName", lambda name: None)
    monkeypatch.setattr(qt, "setDesktopFileName", lambda name: None)
    with pytest.raises(SystemExit):
        app_module.main([str(tmp_path)])
    assert seen == [theme.style_sheet()]
