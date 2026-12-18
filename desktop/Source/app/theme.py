"""Design tokens, stylesheet, icons and dialogs.

Black canvas, dark gray menus and red accents.
Change a token here and the whole app follows.
"""
from functools import lru_cache
from pathlib import Path
from string import Template

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPixmap)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

# ---- Color tokens -----------------------------------------------------------------
BG = "#000000"                 # matte backdrop
PANEL = "#171717"              # sidebar / player bar
CONTENT = "#101010"            # main content card
RAISED = "#252525"             # inputs, hovered surfaces
TEXT = "#f2f2f2"
MUTED = "#999999"
MUTED_BRIGHT = "#d2d2d2"
ACCENT = "#f60000"             # Mzeka red
ACCENT_HOVER = "#ff2424"
ACCENT_PRESSED = "#c60000"
ACCENT_BRIGHT = "#ff1010"      # progress fills, waveform
ACCENT_TEXT = "#ff3939"        # accent used as text (now playing)
ACCENT_SOFT = "rgba(255, 0, 0, 0.18)"
ACCENT_LINE = "rgba(255, 255, 255, 0.09)"   # thin outline around the sidebar
LINE = "rgba(255, 255, 255, 0.07)"
LINE_STRONG = "rgba(255, 255, 255, 0.13)"
GLASS = "rgba(255, 255, 255, 0.05)"
GLASS_HOVER = "rgba(255, 255, 255, 0.10)"
DANGER = "#ff3434"

FONT_DIR = Path(__file__).parent / "fonts"
ASSET_DIR = Path(__file__).parent / "assets"      # put logo.png here to replace the text logo
FONT_FAMILIES = ["Inter", "Helvetica Neue", "Helvetica", "Segoe UI Variable Text", "Segoe UI", "Arial"]

_QSS = Template("""
* { color: $text; font-size: 14px; }
QMainWindow { background: $bg; }
QLabel { background: transparent; }
QToolTip { background: #222222; color: $text; border: 1px solid $lineStrong; padding: 6px 10px; }

QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 0.13); border-radius: 2px; min-height: 36px; margin: 2px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

/* panels */
#sidebar, #playerPanel, #tools {
    background: $panel; border: none; border-radius: 14px;
}
#tools { border-radius: 12px; }
#versionPanel { background: transparent; }
#fullBar { background: #141414; border: none; }
#fullLabel { font-size: 14px; font-weight: 600; color: #e1dfe0; }
#fullTitle { font-size: 14px; font-weight: 600; color: #fafafa; }
#fullArtist { font-size: 12px; color: #afafaf; }
#fullPanel { background: rgba(18,18,18,0.91); border: 1px solid rgba(255,255,255,0.07); border-radius: 16px; }
#fullPanelTitle { color: $text; font-weight: 600; font-size: 20px; }
QToolButton#fullTab { background: transparent; border: none; border-radius: 10px; }
QToolButton#fullTab:hover { background: rgba(255,255,255,0.09); }
QToolButton#fullTab:disabled { background: transparent; }
QToolButton#fullTab:checked { background: rgba(255,0,0,0.12); }
#bottomPlayer { background: #141414; border: none; }
#playlistRule { background: #383838; }
#albumRow { background: transparent; border: none; border-radius: 6px; }
#albumRow:hover { background: #151515; }
#albumRow #trackTitle { font-size: 14px; font-weight: 500; }
#albumRow #trackMeta { font-size: 12px; }
#playlistStats { font-size: 13px; color: $muted; }
QPushButton#addTrack, QPushButton#playlistTitle {
    border: none; background: transparent; padding: 0; text-align: left; font-weight: 600;
}
QPushButton#addTrack { padding-right: 12px; font-size: 14px; }
QPushButton#addTrack:hover, QPushButton#playlistTitle:hover { color: $accentText; }
#emptyPlaylists { background: rgba(255,255,255,0.035); border: 1px solid rgba(255,255,255,0.055); border-radius: 12px; }
QMenu#bannerMenu::item:disabled { color: #888888; }
QToolButton#bannerEdit {
    background: rgba(12,12,12,0.56); border: 1px solid rgba(255,255,255,0.16);
    border-radius: 17px; padding: 0;
}
QToolButton#bannerEdit:hover { background: rgba(12,12,12,0.84); border-color: rgba(255,255,255,0.45); }
QToolButton#bannerEdit:focus { border-color: $accentText; }
QToolButton#bannerEdit:pressed { background: $accent; }
#heroMeta { color: #dedede; font-size: 14px; font-weight: 500; }
#section { font-size: 18px; font-weight: 600; }
#songTitle { font-size: 13px; font-weight: 600; }
#railHead { font-size: 14px; font-weight: 600; }
#playerTitle { font-size: 21px; font-weight: 700; }
#muted { color: $mutedBright; font-size: 12px; }
#fine { color: $muted; font-size: 11px; }
#eyebrow { color: $mutedBright; font-size: 10px; font-weight: 600; padding-top: 5px; }
#song { background: transparent; border: none; border-radius: 8px; }
#song:hover { background: $glass; }
QPushButton#paper, QPushButton#frost, QPushButton#profile, QPushButton#link {
    border: none; border-radius: 9px; font-size: 12px; font-weight: 600; padding: 0 14px;
}
QPushButton#paper { background: #f5f5f5; color: #121212; }
QPushButton#paper:hover { background: #e5e5e5; }
QPushButton#frost { background: rgba(255,255,255,0.15); border: 1px solid rgba(255,255,255,0.17); }
QPushButton#frost:hover { background: rgba(255,255,255,0.25); }
QPushButton#profile { background: transparent; color: $mutedBright; padding: 0 7px; }
QPushButton#link { background: $glass; padding: 0 12px; font-size: 11px; color: $mutedBright; }
QPushButton#link:hover, QPushButton#profile:hover { background: $glassHover; }
#playerBar { background: $panel; border: 1px solid $line; border-radius: 22px; }
#sep { background: $line; border: none; }
#brand { font-size: 13px; font-weight: 700; }
#menuCap { color: $muted; font-size: 11px; font-weight: 600; }
QPushButton#nav { text-align: left; padding: 0 6px 0 12px; border: none; border-radius: 9px;
                  background: transparent; font-size: 14px; font-weight: 500; color: $text; }
QPushButton#nav:hover { background: $glass; color: $text; }
QPushButton#nav:checked { background: $accent; color: #ffffff; }

/* type */
#display { font-size: 32px; font-weight: 700; }
#displaySm { font-size: 25px; font-weight: 700; }
#caption { color: $muted; font-size: 12px; font-weight: 600; }
#subtitle { color: $muted; font-size: 15px; }
#emptyTitle { font-size: 22px; font-weight: 600; }
#empty { color: $muted; font-size: 15px; }
QPushButton#deleteAll {
    border: 1px solid rgba(255,64,64,0.28); border-radius: 9px;
    color: #ff5454; font-size: 13px; font-weight: 600; background: transparent;
}
QPushButton#deleteAll:hover { background: rgba(255, 0, 0, 0.12); }
QPushButton#deleteAll:disabled { color: #727272; border-color: #292929; }
#trashBadge { background: rgba(255,28,28,0.13); border-radius: 23px; }
#removeHeading { font-size: 20px; font-weight: 700; }
#removeText { color: #dedede; font-size: 15px; }
#removeHint { color: #b3b3b3; font-size: 13px; }
QCheckBox#localAudioChoice { spacing: 8px; padding: 6px; font-size: 13px; color: #e0e0e0; }
QCheckBox#localAudioChoice::indicator:unchecked {
    width: 13px; height: 13px; background: #161616; border: 1px solid #858585; border-radius: 3px;
}
QCheckBox#localAudioChoice::indicator:unchecked:hover { border-color: $text; }
QPushButton#confirmDelete { background: #e00000; border: none; border-radius: 9px; font-weight: 600; }
QPushButton#confirmDelete:hover { background: $accentHover; }
QPushButton#confirmDelete:disabled { background: #353535; color: #959595; }
#dialogTitle { font-size: 17px; font-weight: 700; }
#trackTitle { font-weight: 600; font-size: 15px; }
#trackTitle[playing="true"] { color: $accentText; }
#trackMeta { color: $muted; font-size: 13px; }
#trackIdx { color: $muted; font-size: 12px; font-weight: 600; }

/* buttons */
QPushButton#primary, QPushButton#secondary, QPushButton#destructive,
QPushButton#ghost, QPushButton#ghostDanger { padding: 0 16px; border-radius: 9px; font-weight: 600; }
QPushButton#primary { background: $accent; color: #ffffff; border: none; }
QPushButton#primary:hover { background: $accentHover; }
QPushButton#primary:pressed { background: $accentPressed; }
QPushButton#secondary { background: transparent; color: $text; border: 1px solid rgba(255, 255, 255, 0.22); }
QPushButton#secondary:hover { background: $glassHover; }
QPushButton#destructive { background: $danger; color: #ffffff; border: none; }
QPushButton#ghost { background: transparent; color: $mutedBright; border: none; padding: 0 14px; }
QPushButton#ghost:hover { background: $glassHover; color: $text; }
QPushButton#ghostDanger { background: transparent; color: $danger; border: none; padding: 0 14px; }
QPushButton#ghostDanger:hover { background: $glassHover; }
QToolButton#roundBtn { background: $accent; border: none; border-radius: 16px; }
QToolButton#roundBtn:hover { background: $accentHover; }

/* inputs */
QLabel#pageHeading { color: #dedcdd; font-size: 34px; font-weight: 600; }
QLineEdit#search { background: $panel; border: 1px solid rgba(255,255,255,0.03); border-radius: 12px;
                   padding: 0 14px; font-size: 13px; selection-background-color: $accent; }
QLineEdit#search:focus { border: 1px solid $accent; }

/* rows */
#trackRow { background: transparent; border: none; border-bottom: 1px solid $line; }
#trackRow:hover { background: rgba(255, 255, 255, 0.04); }
#thumb { background: $raised; border-radius: 8px; }
QListWidget#plist { background: transparent; border: none; outline: 0; }
QListWidget#plist::item { padding: 7px 10px; border-radius: 12px; margin: 1px 0; font-weight: 600; color: $mutedBright; }
QListWidget#plist::item:hover { background: $glass; color: $text; }
QListWidget#plist::item:selected { background: $accent; color: #ffffff; }
#listPane { border-right: 1px solid $line; }
QProgressBar { background: rgba(255, 255, 255, 0.10); border: none; border-radius: 2px; }
QProgressBar::chunk { background: $accentBright; border-radius: 2px; }

/* menus + dialogs */
QMenu { background: #202020; border: 1px solid $lineStrong; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 24px; border-radius: 6px; }
QMenu::item:selected { background: rgba(255, 255, 255, 0.10); }
QMenu::separator { height: 1px; background: $line; margin: 6px 8px; }
#formatChoice { background: #282828; border: 1px solid $lineStrong; border-radius: 12px; }
#formatChoice:hover, #formatChoice:focus { background: #323232; border-color: $accentText; }
#formatChoice:pressed { background: #401919; }
#formatName { color: $text; font-size: 16px; font-weight: 700; }
#formatIcon { background: #421d1d; border-radius: 11px; }
QToolButton#songTool { border: 1px solid transparent; border-radius: 17px; background: transparent; }
QToolButton#songTool:hover { background: $glassHover; }
QToolButton#songTool:focus { border-color: $lineStrong; }
QToolButton#songTool:pressed { background: $accentSoft; }
#dialogCard { background: #1d1d1d; border: 1px solid $lineStrong; border-radius: 18px; }

/* expanded player tabs + lyrics + credit */
QPushButton#tabBtn { background: transparent; border: none; border-bottom: 2px solid transparent;
                     padding: 6px 2px; color: $muted; font-size: 12px; font-weight: 600; }
QPushButton#tabBtn:hover { color: $text; }
QPushButton#tabBtn:checked { color: $text; border-bottom: 2px solid $accentText; }
#lyricLine { color: #929292; font-size: 24px; font-weight: 700; }
#lyricLine[state="current"] { color: #ffffff; }
#lyricLine[state="past"] { color: #666666; }
#homeLyricsTitle { color: #ffffff; font-size: 18px; font-weight: 700; }
#lyricNoticeText { color: #dedede; font-size: 14px; font-weight: 500; }
#homeLyrics #lyricLine { color: rgba(255,255,255,0.64); font-size: 27px; font-weight: 700; }
#homeLyrics #lyricLine[state="current"] { color: #ffffff; }
#homeLyrics #lyricLine[state="past"] { color: rgba(255,255,255,0.49); }
#homeLyrics #lyricPlain { color: #fafafa; font-size: 23px; font-weight: 600; }
#lyricPlain { color: $mutedBright; font-size: 17px; font-weight: 400; }
#creditMessage { color: $mutedBright; font-size: 16px; }
#creditByline { color: $text; font-size: 17px; font-weight: 600; }
QPushButton#creditInstagram {
    background: transparent; color: $mutedBright; border: 1px solid transparent;
    border-radius: 9px; padding: 0 9px; font-size: 14px; font-weight: 500;
}
QPushButton#creditInstagram:hover { background: $glassHover; color: $text; }
QPushButton#creditInstagram:focus { border-color: $accentText; }
QPushButton#creditInstagram:pressed { background: $accentSoft; }

/* home cards, search suggestions, back chip, horizontal scroll */
#card { background: transparent; border: none; border-radius: 16px; }
#card:hover { background: rgba(255, 255, 255, 0.05); }
#suggest { background: #202020; border: 1px solid $lineStrong; border-radius: 16px; }
QPushButton#sugg { text-align: left; padding: 0 14px; border: none; border-radius: 10px; background: transparent;
                   color: $text; font-size: 14px; }
QPushButton#sugg:hover, QPushButton#sugg[sel="true"] { background: rgba(255, 255, 255, 0.09); }
#backChip { background: rgba(255, 255, 255, 0.06); border: none; border-radius: 16px; }
#backChip:hover { background: rgba(255, 255, 255, 0.12); }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: rgba(255, 255, 255, 0.13); border-radius: 2px; min-width: 36px; margin: 2px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

/* sidebar player, browse cards, pickers */
#sidePlayer { background: rgba(255, 255, 255, 0.035); border: 1px solid $line; border-radius: 16px; }
#version { color: $muted; font-size: 11px; font-weight: 600; }
QToolButton#ctlSm { background: transparent; border: none; border-radius: 16px; }
QToolButton#ctlSm:hover { background: rgba(255, 255, 255, 0.10); }
QToolButton#playBtnSm { background: #f1f2f5; border: none; border-radius: 20px; }
QToolButton#playBtnSm:hover { background: #ffffff; }
QToolButton#playBtnSm:disabled { background: #888888; }

QListWidget#pick { background: transparent; border: none; outline: 0; }
QListWidget#pick::item { padding: 9px 8px; border-radius: 8px; }
QListWidget#pick::item:hover { background: $glass; }

/* player bar */
#npTitle { font-weight: 600; font-size: 14px; }
#npSub, #timeLbl { color: $muted; font-size: 12px; }
#chip { background: transparent; border: none; }
QToolButton#ctl { background: transparent; border: none; border-radius: 20px; }
QToolButton#ctl:hover { background: rgba(255, 255, 255, 0.10); }
QToolButton#ctlBig { background: transparent; border: none; border-radius: 24px; }
QToolButton#ctlBig:hover { background: rgba(255, 255, 255, 0.10); }
QToolButton#playBtn { background: #f1f2f5; border: none; border-radius: 22px; }
QToolButton#playBtn:hover { background: #ffffff; }
QToolButton#playBtnBig { background: #f1f2f5; border: none; border-radius: 32px; }
QToolButton#playBtnBig:hover { background: #ffffff; }
QSlider::groove:horizontal { height: 4px; background: rgba(255, 255, 255, 0.16); border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accentBright; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; background: #ffffff; border-radius: 6px; }

/* mini player (cover card with floating glass controls) */
#miniPill { background: rgba(22, 22, 22, 0.64); border: none; border-radius: 20px; }
#miniTitle { color: #ffffff; font-weight: 700; font-size: 14px; }
#miniSub { color: rgba(255, 255, 255, 0.70); font-size: 12px; }
#miniTime { color: #ffffff; font-size: 12px; font-weight: 600; }
QToolButton#glassBtn { background: rgba(22, 22, 22, 0.60); border: none; border-radius: 23px; }
QToolButton#glassBtn:hover { background: rgba(22, 22, 22, 0.80); }
QToolButton#glassPlay { background: rgba(22, 22, 22, 0.60); border: none; border-radius: 28px; }
QToolButton#glassPlay:hover { background: rgba(22, 22, 22, 0.80); }
QToolButton#glassSmall { background: rgba(22, 22, 22, 0.60); border: none; border-radius: 20px; }
QToolButton#glassSmall:hover { background: rgba(22, 22, 22, 0.80); }
QSizeGrip { background: transparent; }
""")


def load_fonts():
    """Register the bundled Inter files so the app looks the same on every PC."""
    for f in sorted(FONT_DIR.glob("*.otf")) + sorted(FONT_DIR.glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))


def apply(app):
    """Install fonts, dark palette, Fusion style and the stylesheet."""
    load_fonts()
    app.setStyle("Fusion")
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    except Exception:
        pass
    pal = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, BG), (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Base, CONTENT), (QPalette.ColorRole.AlternateBase, PANEL),
        (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.Button, RAISED),
        (QPalette.ColorRole.ButtonText, TEXT), (QPalette.ColorRole.Highlight, ACCENT),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.PlaceholderText, MUTED),
    ):
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    font = QFont()
    font.setFamilies(FONT_FAMILIES)
    font.setPixelSize(14)
    app.setFont(font)
    app.setStyleSheet(_QSS.substitute(
        text=TEXT, bg=BG, panel=PANEL, content=CONTENT, raised=RAISED, muted=MUTED,
        mutedBright=MUTED_BRIGHT, line=LINE, lineStrong=LINE_STRONG, glass=GLASS, glassHover=GLASS_HOVER,
        accent=ACCENT, accentHover=ACCENT_HOVER, accentPressed=ACCENT_PRESSED, accentBright=ACCENT_BRIGHT,
        accentText=ACCENT_TEXT, accentSoft=ACCENT_SOFT, accentLine=ACCENT_LINE, danger=DANGER))


# ---- Icons (Feather-style SVG, tinted at runtime) ------------------------------------
_ICONS = {
    "trash": '<path d="M3 6h18M9 6V3h6v3M5 6l1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7"/>',
    "info": '<circle cx="12" cy="12" r="9.5"/><path d="M12 11v5M12 7.5v.3"/>',
    "lyrics": '<path d="M6 3.5h12a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3h-6L7 22v-3.5H6a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3Z"/>'
              '<path d="M7.5 8.5h9m-9 5h6"/>',
    "queue": '<rect x="3" y="3" width="18" height="7" rx="2"/><path d="M3 15h18M3 20h18"/>',
    "list-add": '<path d="M3 5h15M3 11h10M3 17h8M18 13v8M14 17h8"/>',
    "video": '<rect x="3" y="4.5" width="18" height="15" rx="3"/><path d="m10 9 5 3-5 3Z" fill="currentColor"/>',
    "next-option": '<path d="m9 6 6 6-6 6"/>',
    "save-song": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8M12 8v8"/>',
    "collapse": '<path d="M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5"/>',
    "menu": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "folder": '<path d="M2 6a2 2 0 0 1 2-2h6l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2z"/>',
    "arrow-right": '<path d="M4 12h16M13 5l7 7-7 7"/>',
    "play": '<polygon points="6 3 20 12 6 21 6 3" fill="currentColor"/>',
    "pause": '<rect x="6" y="4" width="4" height="16" rx="1" fill="currentColor"/>'
             '<rect x="14" y="4" width="4" height="16" rx="1" fill="currentColor"/>',
    "next": '<polygon points="5 4 15 12 5 20 5 4" fill="currentColor"/><line x1="19" y1="5" x2="19" y2="19"/>',
    "prev": '<polygon points="19 20 9 12 19 4 19 20" fill="currentColor"/><line x1="5" y1="19" x2="5" y2="5"/>',
    "shuffle": '<polyline points="16 3 21 3 21 8"/><line x1="4" y1="20" x2="21" y2="3"/>'
               '<polyline points="21 16 21 21 16 21"/><line x1="15" y1="15" x2="21" y2="21"/>'
               '<line x1="4" y1="4" x2="9" y2="9"/>',
    "repeat": '<polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/>'
              '<polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>',
    "repeat1": '<polyline points="17 1 21 5 17 9"/><path d="M3 11V9a4 4 0 0 1 4-4h14"/>'
               '<polyline points="7 23 3 19 7 15"/><path d="M21 13v2a4 4 0 0 1-4 4H3"/>'
               '<path d="M11 10h1v4"/>',
    "volume": '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/>'
              '<path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"/>',
    "search": '<circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>',
    "minus": '<line x1="5" y1="12" x2="19" y2="12"/>',
    "plus": '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
    "home": '<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/>',
    "list": '<line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/>'
            '<line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/>'
            '<line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/>',
    "wav": '<path d="M2 10v4m4-8v12m4-15v18m4-13v8m4-11v14m4-9v4"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "expand": '<polyline points="15 3 21 3 21 9"/><polyline points="9 21 3 21 3 15"/>'
              '<line x1="21" y1="3" x2="14" y2="10"/><line x1="3" y1="21" x2="10" y2="14"/>',
    "liked": '<path fill="currentColor" d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>',
    "equalizer": '<path d="M3 6h4m4 0h10M3 12h10m4 0h4M3 18h6m4 0h8"/><circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="11" cy="18" r="2"/>',
    "heart": '<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>',
    "pin": '<line x1="12" y1="17" x2="12" y2="22"/><path d="M5 17h14v-1.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V6h1a2 2 0 0 0 0-4H8a2 2 0 0 0 0 4h1v4.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24Z"/>',
    "miniplayer": '<rect x="2" y="4" width="20" height="16" rx="2"/><rect x="12" y="12" width="7" height="5" rx="1" fill="currentColor"/>',
    "more": '<circle cx="12" cy="12" r="1.6" fill="currentColor"/><circle cx="19" cy="12" r="1.6" fill="currentColor"/><circle cx="5" cy="12" r="1.6" fill="currentColor"/>',
    "mic": '<path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/>',
    "headphones": '<path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3zM3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/>',
    "zap": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "moon": '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>',
    "coffee": '<path d="M18 8h1a4 4 0 0 1 0 8h-1"/><path d="M2 8h16v9a4 4 0 0 1-4 4H6a4 4 0 0 1-4-4V8z"/><line x1="6" y1="1" x2="6" y2="4"/><line x1="10" y1="1" x2="10" y2="4"/><line x1="14" y1="1" x2="14" y2="4"/>',
    "globe": '<circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
    "trending": '<polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/>',
    "radio": '<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/>',
    "downloaded": '<circle cx="12" cy="12" r="10.7" fill="currentColor" stroke="none"/>'
                  '<path d="M12 6.7v10m-4.5-4.2L12 17l4.5-4.5" stroke="#121212" stroke-width="2.35"/>',
    "download": '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
    "chevron-down": '<polyline points="6 9 12 15 18 9"/>',
    "chevron-right": '<polyline points="9 18 15 12 9 6"/>',
    "x": '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4.2"/>'
                 '<circle cx="17.6" cy="6.5" r="1.2" fill="currentColor" stroke="none"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>',
    "arrow-left": '<line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/>',
}


@lru_cache(maxsize=160)
def icon(name, color=TEXT, size=22):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" '
           'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">%s</svg>'
           % (color, _ICONS[name].replace("currentColor", color)))
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    pm.setDevicePixelRatio(scale)
    return QIcon(pm)


@lru_cache(maxsize=1)
def app_icon():
    """App icon from assets/app_icon.png (falls back to a plain accent square)."""
    f = ASSET_DIR / "app_icon.png"
    if f.exists():
        return QIcon(str(f))
    pm = QPixmap(256, 256)
    pm.fill(QColor(ACCENT))
    return QIcon(pm)


# ---- Alert / prompt dialogs ------------------------------------------------------------
class AppleDialog(QDialog):
    """Centered dialog with pill buttons (used instead of the OS default alert)."""

    def __init__(self, parent, title, message="", ok="OK", cancel="Cancel",
                 destructive=False, field=None, placeholder=""):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(360)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("dialogCard")
        outer.addWidget(card)
        lay = QVBoxLayout(card)
        lay.setContentsMargins(28, 26, 28, 22)
        lay.setSpacing(10)
        t = QLabel(title)
        t.setObjectName("dialogTitle")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(t)
        if message:
            m = QLabel(message)
            m.setTextFormat(Qt.TextFormat.PlainText)
            m.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            m.setObjectName("subtitle")
            m.setWordWrap(True)
            m.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lay.addWidget(m)
        self.input = None
        if field is not None:
            self.input = QLineEdit(field)
            self.input.setObjectName("search")
            self.input.setFixedHeight(40)
            self.input.setPlaceholderText(placeholder)
            self.input.returnPressed.connect(self.accept)
            lay.addSpacing(6)
            lay.addWidget(self.input)
        lay.addSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(10)
        if cancel:
            b = QPushButton(cancel)
            b.setObjectName("secondary")
            b.setFixedHeight(36)
            b.clicked.connect(self.reject)
            row.addWidget(b, 1)
        okb = QPushButton(ok)
        okb.setObjectName("destructive" if destructive else "primary")
        okb.setFixedHeight(36)
        okb.setDefault(True)
        okb.clicked.connect(self.accept)
        row.addWidget(okb, 1)
        lay.addLayout(row)
        if self.input:
            self.input.setFocus()
            self.input.selectAll()

    def showEvent(self, event):
        super().showEvent(event)
        if self.parent():
            self.move(self.parent().window().frameGeometry().center() - self.rect().center())


def ask_text(parent, title, message="", default="", ok="Save", placeholder=""):
    d = AppleDialog(parent, title, message, ok=ok, field=default, placeholder=placeholder)
    return d.input.text().strip() if d.exec() else None


def confirm(parent, title, message="", ok="Delete", destructive=True):
    return AppleDialog(parent, title, message, ok=ok, destructive=destructive).exec() == QDialog.DialogCode.Accepted


def notify(parent, title, message=""):
    AppleDialog(parent, title, message, ok="OK", cancel=None).exec()
