"""The look: colours, edges, sizes and Jost (issues/18-redesign.md), one style sheet made from them.

`apply(app)` before the first window: Qt's Fusion style, a palette with these colours (so
nothing falls back to the system's light or dark theme), Jost and the style sheet. One dark
look, whatever the system's theme is.

Buttons come in these kinds: second (raised, every QPushButton), main (honey: `kind(button,
MAIN)`, and a dialog's default button), outline (`kind(button, OUTLINE)`), tab and genre (honey
when checked)."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory, QWidget

# Colours (issues/18-redesign.md)
SHELL = "#211712"  # window ground
PANEL = "#2f211a"  # panels, fields, buttons on the ground
RAISED = "#473328"  # selected row, active tab, second buttons
INK = "#f6ece2"  # text
MUTED = "#cdb5a3"  # second text
LINE = "#4a362b"  # between rows
STRONG_LINE = "#8d705d"  # borders, header line
HONEY = "#e0a557"  # accent: main button, ready, fitting keys
FOG = "#a9cdd3"  # title blocks
CREAM = "#f1e2c6"  # title blocks, covers, dial
RUST = "#b5532a"  # covers, dial
DARK = "#1f1510"  # text on honey, fog and cream
ERROR = "#ffa793"  # failed
WAX = "#0f0a08"  # records
SAND = "#d9c3a0"  # dial: tracks that do not mix with the selected one
DEEP_RUST = "#8f2f17"  # dial: two tracks in a row that do not mix
BROWN = "#7a5f4c"  # dial: BPM or key missing
WHITE = "#ffffff"  # dial: the selected track's code
GROOVE = "#46342a"  # records
# In between: hovered and pressed buttons, every other row, what is switched off
RAISED_HOVER = "#523b2f"
HONEY_HOVER = "#eab66e"
ALTERNATE = "#281c16"
DISABLED = "#8d705d"  # switched-off text (needs no contrast, WCAG 1.4.3)
CREAM_HOVER = "#f9efdc"  # buttons on a title block, under the mouse
FOG_HOVER = "#c0dbdf"
DARK_HOVER = "#3a2a21"

# Edges, in pixels
PANEL_RADIUS = 14
BUTTON_RADIUS = 6  # buttons and fields
COVER_RADIUS = 4
CHIP_RADIUS = 3  # key chips

# Sizes, in pixels
FONT_SIZE = 15
SMALL_FONT_SIZE = 13  # table header, small buttons
BUTTON_HEIGHT = 38  # buttons and fields
HEADER_HEIGHT = 32  # table header
FOCUS = 2  # the ring around what has the keyboard focus
TITLE_SIZE, COMPACT_TITLE_SIZE = 60, 30  # the name in a title block, normal and one line
TRACK_NAME_SIZE = 26  # the selected track's title in the track panel
EMPTY_HEADING_SIZE = 36  # "Drop tracks here" in an empty crate
FIRST_NAME_SIZE, FIRST_HEADING_SIZE = 92, 34  # the first start screen: "ytcrate", "Set up yt-dlp"

# Text on ground: every pair is checked for a contrast of at least 4.5:1 (tests/test_theme.py)
TEXT_PAIRS = [
    (fg, bg) for fg in (INK, MUTED, HONEY, ERROR) for bg in (SHELL, PANEL, RAISED, RAISED_HOVER, ALTERNATE)
] + [(DARK, bg) for bg in (HONEY, HONEY_HOVER, FOG, FOG_HOVER, CREAM, CREAM_HOVER)] + [
    (INK, bg) for bg in (DARK, DARK_HOVER)  # the main button on a title block, dial dots
] + [(DARK, SAND), (WHITE, RUST)]  # dial dots

MAIN, OUTLINE, TAB, GENRE = "main", "outline", "tab", "genre"  # button kinds (kind())
# Jost 3.7 from github.com/indestructible-type/Jost (fonts/ttf at commit 35f141c), OFL.txt beside it
FONTS = Path(__file__).resolve().parent / "assets" / "fonts"
FONT_FILES = ["Jost-400-Book.ttf", "Jost-500-Medium.ttf", "Jost-600-Semi.ttf", "Jost-700-Bold.ttf"]
_family: list[str | None] = []  # load_fonts(), once


def contrast(a: str, b: str) -> float:
    """WCAG 2 contrast ratio of two colours (1 to 21)."""
    def luminance(colour: str) -> float:
        channels = [int(colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def load_fonts() -> str | None:
    """Jost from assets/fonts into Qt (needs a QGuiApplication): its family name, None if that fails."""
    if not _family:
        families = []
        for name in FONT_FILES:
            found = QFontDatabase.addApplicationFont(str(FONTS / name))
            families += QFontDatabase.applicationFontFamilies(found) if found >= 0 else []
        _family.append(min(families, key=len) if families else None)  # "Jost*", not "Jost* Medium"
    return _family[0]


def font() -> QFont:
    """Jost, or the system's sans-serif when it could not be loaded."""
    family = load_fonts()
    if family:
        result = QFont(family)
    else:
        result = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
        result.setStyleHint(QFont.StyleHint.SansSerif)
    result.setPixelSize(FONT_SIZE)
    result.setWeight(QFont.Weight.Normal)
    return result


def palette() -> QPalette:
    result = QPalette()
    roles = QPalette.ColorRole
    colours = {
        roles.Window: SHELL, roles.WindowText: INK, roles.Base: PANEL, roles.AlternateBase: ALTERNATE,
        roles.Text: INK, roles.PlaceholderText: MUTED, roles.Button: RAISED, roles.ButtonText: INK,
        roles.BrightText: ERROR, roles.Highlight: RAISED, roles.HighlightedText: INK,
        roles.ToolTipBase: RAISED, roles.ToolTipText: INK, roles.Link: HONEY, roles.LinkVisited: HONEY,
        roles.Light: RAISED_HOVER, roles.Midlight: RAISED, roles.Mid: LINE, roles.Dark: PANEL, roles.Shadow: WAX,
    }
    if hasattr(roles, "Accent"):  # Qt 6.6
        colours[roles.Accent] = HONEY
    for role, colour in colours.items():
        result.setColor(role, QColor(colour))
    for role in (roles.WindowText, roles.Text, roles.ButtonText, roles.HighlightedText, roles.PlaceholderText):
        result.setColor(QPalette.ColorGroup.Disabled, role, QColor(DISABLED))
    result.setColor(QPalette.ColorGroup.Disabled, roles.Button, QColor(PANEL))
    return result


def style_sheet() -> str:
    small = f"font-size: {SMALL_FONT_SIZE}px;"
    inner = BUTTON_HEIGHT - 2 * FOCUS  # min-height counts without the border
    return f"""
QWidget {{ color: {INK}; }}
QMainWindow, QDialog, QMessageBox {{ background: {SHELL}; }}
QMainWindow::separator, QSplitter::handle {{ background: {SHELL}; width: 6px; height: 6px; }}
QToolBar {{ background: {SHELL}; border: 0; spacing: 10px; padding: 10px 14px; }}
QToolBar::separator {{ background: {LINE}; width: 1px; margin: 4px 6px; }}
QLabel {{ background: transparent; }}

QPushButton {{
    background: {RAISED}; color: {INK}; border: {FOCUS}px solid {RAISED}; border-radius: {BUTTON_RADIUS}px;
    padding: 0 12px; min-height: {inner}px; font-weight: 600;
}}
QPushButton:hover {{ background: {RAISED_HOVER}; border-color: {RAISED_HOVER}; }}
QPushButton:pressed {{ background: {PANEL}; border-color: {PANEL}; }}
QPushButton:focus {{ border-color: {INK}; }}
QPushButton::menu-indicator {{ subcontrol-origin: padding; subcontrol-position: right center; right: 2px; }}
QPushButton[kind="{OUTLINE}"] {{
    background: transparent; border: 1px solid {STRONG_LINE}; padding: 1px 13px; {small}
}}
QPushButton[kind="{OUTLINE}"]:hover {{ background: {PANEL}; }}
QPushButton[kind="{OUTLINE}"]:pressed {{ background: {RAISED}; }}
QPushButton[kind="{OUTLINE}"]:focus {{ border: {FOCUS}px solid {INK}; padding: 0 12px; }}
QPushButton[kind="{MAIN}"], QPushButton:default {{
    background: {HONEY}; color: {DARK}; border-color: {HONEY};
}}
QPushButton[kind="{MAIN}"]:hover, QPushButton:default:hover {{ background: {HONEY_HOVER}; border-color: {HONEY_HOVER}; }}
QPushButton[kind="{MAIN}"]:focus, QPushButton:default:focus {{ border-color: {INK}; }}
QPushButton:disabled, QPushButton[kind="{MAIN}"]:disabled, QPushButton:default:disabled {{
    background: {PANEL}; color: {DISABLED}; border-color: {PANEL};
}}
QPushButton[kind="{OUTLINE}"]:disabled {{ background: transparent; border-color: {LINE}; }}

QLineEdit {{
    background: {PANEL}; color: {INK}; border: 1px solid {STRONG_LINE}; border-radius: {BUTTON_RADIUS}px;
    padding: 1px 13px; min-height: {inner}px;
    selection-background-color: {HONEY}; selection-color: {DARK};
}}
QLineEdit:focus {{ border: {FOCUS}px solid {HONEY}; padding: 0 12px; }}
QLineEdit:disabled {{ color: {DISABLED}; border-color: {LINE}; }}
QLineEdit[shown="true"] {{ border: {FOCUS}px solid {HONEY}; padding: 0 12px; }}

QAbstractItemView {{
    background: {PANEL}; alternate-background-color: {ALTERNATE}; border: 1px solid {LINE};
    border-radius: {BUTTON_RADIUS}px; padding: 1px; outline: 0;
    selection-background-color: {RAISED}; selection-color: {INK};
}}
QAbstractItemView:focus {{ border: {FOCUS}px solid {HONEY}; padding: 0; }}
QAbstractItemView::item {{ padding: 4px 6px; }}
QAbstractItemView::item:hover {{ background: {ALTERNATE}; }}
QAbstractItemView::item:selected {{ background: {RAISED}; color: {INK}; }}
QHeaderView {{ background: {PANEL}; border: 0; }}
QHeaderView::section {{
    background: {PANEL}; color: {MUTED}; border: 0; border-bottom: 1px solid {STRONG_LINE};
    padding: 0 10px; min-height: {HEADER_HEIGHT}px; font-weight: 500; {small}
}}
QTableCornerButton::section {{ background: {PANEL}; border: 0; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {STRONG_LINE}; border-radius: 4px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::handle:hover, QScrollBar::handle:pressed {{ background: {MUTED}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QMenu {{ background: {PANEL}; border: 1px solid {STRONG_LINE}; padding: 6px; }}
QMenu::item {{ background: transparent; color: {INK}; padding: 7px 24px 7px 30px; border-radius: 4px; }}
QMenu::item:selected {{ background: {RAISED}; }}
QMenu::item:disabled {{ color: {DISABLED}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 6px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 8px; }}
QMenu::indicator:non-exclusive {{ border: 1px solid {STRONG_LINE}; border-radius: {CHIP_RADIUS}px; background: {SHELL}; }}
QMenu::indicator:exclusive {{ border: 1px solid {STRONG_LINE}; border-radius: 8px; background: {SHELL}; }}
QMenu::indicator:checked {{ border-color: {HONEY}; background: {HONEY}; }}
QMenu::right-arrow {{ right: 8px; }}

QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 14px; height: 14px; border: 1px solid {STRONG_LINE}; background: {SHELL};
}}
QCheckBox::indicator {{ border-radius: {CHIP_RADIUS}px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ border-color: {HONEY}; background: {HONEY}; }}
QCheckBox:focus, QRadioButton:focus {{ color: {HONEY}; }}

QToolTip {{ background: {RAISED}; color: {INK}; border: 1px solid {STRONG_LINE}; padding: 6px 8px; }}

QProgressBar {{
    background: {PANEL}; border: 1px solid {STRONG_LINE}; border-radius: {BUTTON_RADIUS}px;
    min-height: 10px; max-height: 10px; text-align: center;
}}
QProgressBar::chunk {{ background: {HONEY}; border-radius: {BUTTON_RADIUS - 1}px; }}

QStatusBar {{ background: {SHELL}; color: {MUTED}; border-top: 1px solid {LINE}; }}
QStatusBar::item {{ border: 0; }}
QStatusBar QLabel {{ color: {MUTED}; padding: 0 6px; }}

QLabel#logo {{ font-size: 28px; font-weight: 500; padding: 0 8px 0 10px; }}
QPushButton[kind="{TAB}"] {{ background: transparent; color: {MUTED}; border-color: {SHELL}; padding: 0 14px; }}
QPushButton[kind="{TAB}"]:hover {{ background: {PANEL}; color: {INK}; border-color: {PANEL}; }}
QPushButton[kind="{TAB}"]:checked {{ background: {RAISED}; color: {INK}; border-color: {RAISED}; }}
QPushButton[kind="{TAB}"]:focus {{ border-color: {INK}; }}
QListWidget#shelf, QListWidget#shelf:focus {{ background: transparent; border: 0; padding: 0; }}
QListWidget#shelf::item, QListWidget#shelf::item:hover, QListWidget#shelf::item:selected {{
    background: transparent; padding: 0;
}}
QPushButton[kind="{GENRE}"] {{ background: {PANEL}; color: {INK}; border-color: {PANEL}; padding: 0 12px; }}
QPushButton[kind="{GENRE}"]:hover {{ background: {RAISED}; border-color: {RAISED}; }}
QPushButton[kind="{GENRE}"]:checked {{ background: {HONEY}; color: {DARK}; border-color: {HONEY}; }}
QPushButton[kind="{GENRE}"]:checked:hover {{ background: {HONEY_HOVER}; border-color: {HONEY_HOVER}; }}
QPushButton[kind="{GENRE}"]:focus {{ border-color: {INK}; }}
QListWidget#sleeves, QListWidget#sleeves:focus {{ background: transparent; border: 0; padding: 0; }}
QListWidget#sleeves::item, QListWidget#sleeves::item:hover, QListWidget#sleeves::item:selected {{
    background: transparent; padding: 0;
}}
QFrame#panel {{ background: {PANEL}; border-radius: {PANEL_RADIUS}px; }}
QStatusBar#foot {{ background: transparent; border: 0; padding: 0 14px 4px; }}
QFrame#titleBlock {{ border-top-left-radius: {PANEL_RADIUS}px; border-top-right-radius: {PANEL_RADIUS}px; }}
QFrame#trackPanel {{ background: {PANEL}; border-radius: {PANEL_RADIUS}px; }}
QLabel#emptyHeading {{ font-size: {EMPTY_HEADING_SIZE}px; font-weight: 500; }}
QLabel#emptyText {{ color: {MUTED}; font-size: 16px; }}
QLabel#listNote {{ color: {MUTED}; font-size: 16px; }}
QLabel#listNote[error="true"] {{ color: {ERROR}; }}
QLabel#trackName {{ font-size: {TRACK_NAME_SIZE}px; font-weight: 500; }}
QLabel#trackLine, QLabel#trackWhy {{ color: {MUTED}; }}
QLabel#mixesHeading {{ font-size: 16px; font-weight: 700; padding-top: 6px; }}
QPushButton[small="true"] {{ padding: 0 14px; {small} }}
QListWidget#mixes {{ background: transparent; border: 0; padding: {FOCUS}px; }}
QListWidget#mixes:focus {{ border: {FOCUS}px solid {HONEY}; padding: 0; }}
QPushButton#panelFold {{ background: {PANEL}; border-color: {PANEL}; padding: 0; min-width: 24px; max-width: 24px; }}
QPushButton#panelFold:hover {{ background: {RAISED}; border-color: {RAISED}; }}
QPushButton#panelFold:focus {{ border-color: {INK}; }}
QFrame#titleBlock[place="fog"] {{ background: {FOG}; }}
QFrame#titleBlock[place="honey"] {{ background: {HONEY}; }}
QFrame#titleBlock[place="cream"] {{ background: {CREAM}; }}
QFrame#titleBlock QLabel {{ color: {DARK}; }}
QLabel#titleName {{ font-size: {TITLE_SIZE}px; font-weight: 500; }}
QFrame#titleBlock[compact="true"] QLabel#titleName {{ font-size: {COMPACT_TITLE_SIZE}px; }}
QLabel#titleLine {{ font-weight: 600; }}
QPushButton#dialHeading {{
    background: transparent; color: {INK}; border: {FOCUS}px solid transparent; padding: 0 4px; margin-left: -6px;
    min-height: 26px; font-size: {FONT_SIZE}px; font-weight: 700; text-align: left;
}}
QPushButton#dialHeading:hover {{ color: {HONEY}; }}
QPushButton#dialHeading:focus {{ border-color: {HONEY}; }}
QLabel#dialSummary {{ color: {MUTED}; font-size: 14px; }}
QFrame#titleBlock QPushButton {{ background: {CREAM}; color: {DARK}; border-color: {CREAM}; padding: 0 18px; }}
QFrame#titleBlock QPushButton:hover {{ background: {CREAM_HOVER}; border-color: {CREAM_HOVER}; }}
QFrame#titleBlock[place="cream"] QPushButton {{ background: {FOG}; border-color: {FOG}; }}
QFrame#titleBlock[place="cream"] QPushButton:hover {{ background: {FOG_HOVER}; border-color: {FOG_HOVER}; }}
QFrame#titleBlock QPushButton:focus {{ border-color: {DARK}; }}
QFrame#titleBlock QPushButton[kind="{MAIN}"] {{ background: {DARK}; color: {INK}; border-color: {DARK}; }}
QFrame#titleBlock QPushButton[kind="{MAIN}"]:hover {{ background: {DARK_HOVER}; border-color: {DARK_HOVER}; }}
QFrame#titleBlock QPushButton[kind="{MAIN}"]:focus {{ border-color: {CREAM}; }}
QFrame#firstStart {{ background: {PANEL}; border-radius: {PANEL_RADIUS}px; }}
QFrame#firstFog {{
    background: {FOG}; border-top-left-radius: {PANEL_RADIUS}px; border-bottom-left-radius: {PANEL_RADIUS}px;
}}
QFrame#firstFog QLabel {{ color: {DARK}; }}
QLabel#firstName {{ font-size: {FIRST_NAME_SIZE}px; font-weight: 500; }}
QLabel#firstTagline {{ font-size: 20px; }}
QScrollArea#firstScroll, QScrollArea#firstScroll > QWidget, QWidget#firstParts {{ background: transparent; border: 0; }}
QLabel#firstHeading {{ font-size: {FIRST_HEADING_SIZE}px; font-weight: 500; }}
QFrame#firstLine {{ background: {LINE}; }}
QLabel#setupText {{ color: {MUTED}; font-size: 16px; }}
QLabel#setupLabel {{ font-weight: 600; }}
QLabel#setupReady {{ font-size: 16px; font-weight: 600; }}
QLabel#setupWarning {{ color: {HONEY}; font-size: 16px; }}
QLabel#setupError {{ color: {ERROR}; font-size: 16px; }}
QLineEdit#channelField {{ background: {SHELL}; }}
"""


def kind(button: QWidget, name: str) -> QWidget:
    """Makes a button a MAIN (honey) or OUTLINE one."""
    button.setProperty("kind", name)
    button.style().unpolish(button)
    button.style().polish(button)
    return button


def apply(app: QApplication):
    """Fusion, our palette, Jost and the style sheet; before the first window."""
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):  # Qt 6.8: a dark title bar on Windows, whatever the system's theme
        hints.setColorScheme(Qt.ColorScheme.Dark)
    style = QStyleFactory.create("Fusion")
    if style is not None:
        app.setStyle(style)
    app.setPalette(palette())
    app.setFont(font())
    app.setStyleSheet(style_sheet())
