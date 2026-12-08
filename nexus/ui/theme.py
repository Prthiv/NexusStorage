"""Nexus theme: one place for every colour, size and rule.

QSS is built with %-formatting so the CSS braces stay readable.
Never call setStyleSheet() on a container - it cascades to every child.
Literal percent signs must be avoided (or doubled) because of the formatting.
"""

ACCENT = "#7c8cff"
ACCENT_2 = "#4fe3c1"
ACCENT_SOFT = "#aebaff"
DANGER = "#ff6b81"
WARN = "#ffbe5c"
TEXT = "#eceef5"
MUTED = "#9aa0b2"
DIM = "#6f7484"
BG = "#0a0a10"
PANEL = "#0e0e15"
CARD = "#121219"
CARD_2 = "#181820"
LINE = "rgba(255, 255, 255, 0.07)"
LINE_2 = "rgba(255, 255, 255, 0.13)"

PALETTE = ["#7c8cff", "#4fe3c1", "#b39cff", "#ffbe5c", "#ff8fa3",
           "#59d6ff", "#b7ec7c", "#ffab7a", "#8fa3bd", "#7ce8ff"]

QSS = """
QWidget {
    color: %(TEXT)s;
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: 16px;
}
QMainWindow { background: %(BG)s; }
#Root { background: transparent; }

/* ------------------------------------------------------------------ header */
#Header {
    background: transparent;
    border-bottom: 1px solid rgba(255, 255, 255, 0.05);
}
#Logo {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 %(ACCENT)s, stop:1 %(ACCENT_2)s);
    border-radius: 9px;
    color: #08080e;
    font-size: 15px;
    font-weight: 800;
}
#Brand { color: #ffffff; font-size: 16px; font-weight: 600; }
#Tagline { color: %(DIM)s; font-size: 11px; }
#StatusPill {
    background: rgba(255, 255, 255, 0.045);
    border: 1px solid %(LINE)s;
    border-radius: 14px;
    padding: 6px 13px;
    color: #b9bfd0;
    font-size: 13px;
}
#IconBtn {
    background: transparent;
    border: none;
    border-radius: 10px;
    color: #8f95a8;
    font-size: 16px;
    padding: 0;
}
#IconBtn:hover { background: rgba(255, 255, 255, 0.07); color: #ffffff; }
#IconBtn:checked { background: rgba(124, 140, 255, 0.16); color: #ffffff; }

/* ----------------------------------------------------------------- sidebar */
#Sidebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 0.045),
                                stop:1 rgba(255, 255, 255, 0.012));
    border-right: 1px solid rgba(255, 255, 255, 0.055);
}
#SideHead {
    color: #5f6473;
    font-size: 10px;
    font-weight: 800;
    padding: 2px 9px;
}
QPushButton#SidePrimary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 rgba(124, 140, 255, 0.22),
                                stop:1 rgba(79, 227, 193, 0.15));
    border: 1px solid rgba(124, 140, 255, 0.32);
    border-radius: 11px;
    color: #ffffff;
    font-size: 13px;
    font-weight: 600;
    text-align: left;
    padding: 9px 13px;
}
QPushButton#SidePrimary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 rgba(124, 140, 255, 0.34),
                                stop:1 rgba(79, 227, 193, 0.22));
    border-color: rgba(124, 140, 255, 0.55);
}
QPushButton#SideBtn {
    background: transparent;
    border: none;
    border-radius: 9px;
    color: #b6bccb;
    font-size: 13px;
    text-align: left;
    padding: 8px 11px;
}
QPushButton#SideBtn:hover { background: rgba(255, 255, 255, 0.06); color: #ffffff; }
#DriveRow { background: transparent; border-radius: 11px; }
#DriveRow:hover { background: rgba(255, 255, 255, 0.055); }
#DriveLetter {
    color: #e7e9f3;
    font-size: 12px;
    font-weight: 700;
    background: rgba(124, 140, 255, 0.16);
    border-radius: 6px;
    padding: 1px 6px;
}
#DriveMeta { color: #7b8193; font-size: 11px; }
#SideFoot { color: #5c6170; font-size: 11px; }

/* -------------------------------------------------------------------- chat */
#ChatArea, #ChatArea > QWidget, #ChatHost { background: transparent; border: none; }
#MsgAi { background: transparent; }
#MsgUser {
    background: rgba(255, 255, 255, 0.075);
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 18px;
}
#MsgUser:hover {
    background: rgba(255, 255, 255, 0.10);
    border-color: rgba(255, 255, 255, 0.15);
}
#MsgText { color: #e6e8f2; font-size: 16px; }
#MsgUserText { color: #f4f5fa; font-size: 16px; }
#Avatar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 %(ACCENT)s, stop:1 %(ACCENT_2)s);
    border-radius: 13px;
    color: #08080e;
    font-size: 13px;
    font-weight: 800;
}

/* ------------------------------------------------------------------- cards */
#ToolCard {
    background: %(CARD)s;
    border: 1px solid %(LINE)s;
    border-radius: 16px;
}
#ToolCard:hover { border-color: rgba(124, 140, 255, 0.26); }
#Glyph {
    background: rgba(255, 255, 255, 0.05);
    border-radius: 9px;
    font-size: 14px;
}
#CardTitle { color: #f3f4fa; font-size: 15px; font-weight: 600; }
#CardSub { color: %(MUTED)s; font-size: 13px; }
#RowName { color: #d7dae5; font-size: 14px; }
#Muted { color: %(MUTED)s; font-size: 14px; }
#Small { color: %(DIM)s; font-size: 12px; }
#Key { color: #e9ebf4; font-size: 14px; font-weight: 600; }
#Value { color: #ffffff; font-size: 20px; font-weight: 700; }
#Hero { color: #f7f8fc; font-size: 34px; font-weight: 700; }
#HeroSub { color: %(MUTED)s; font-size: 16px; }
#Hairline { background: rgba(255, 255, 255, 0.06); }
#TagSafe {
    color: %(ACCENT_2)s;
    background: rgba(79, 227, 193, 0.11);
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}
#TagReview {
    color: %(WARN)s;
    background: rgba(255, 190, 92, 0.12);
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 10px;
    font-weight: 700;
}

/* -------------------------------------------------------------------- hero */
#ChipTitle { color: #e8eaf3; font-size: 14px; font-weight: 600; background: transparent; }
#ChipHint { color: %(DIM)s; font-size: 12px; background: transparent; }
#CheckLabel { color: #d7dae5; font-size: 14px; background: transparent; }

/* ----------------------------------------------------------------- buttons */
QPushButton {
    background: rgba(255, 255, 255, 0.055);
    border: 1px solid %(LINE_2)s;
    border-radius: 10px;
    padding: 8px 14px;
    color: %(TEXT)s;
    font-size: 14px;
}
QPushButton:hover { background: rgba(255, 255, 255, 0.10); border-color: rgba(255, 255, 255, 0.18); }
QPushButton:pressed { background: rgba(255, 255, 255, 0.04); }
QPushButton:disabled { color: #565b6b; border-color: rgba(255, 255, 255, 0.05); background: rgba(255, 255, 255, 0.02); }

QPushButton#Primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 %(ACCENT)s, stop:1 #a07dff);
    border: none;
    color: #08080e;
    font-weight: 700;
    padding: 9px 18px;
}
QPushButton#Primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #97a5ff, stop:1 #b493ff);
}
QPushButton#Primary:disabled { background: rgba(255, 255, 255, 0.06); color: #656a7a; }

QPushButton#ComposerBtn {
    background: rgba(255, 255, 255, 0.05);
    border: none;
    border-radius: 19px;
    color: #b7bccb;
    font-size: 19px;
    font-weight: 500;
    padding: 0;
}
QPushButton#ComposerBtn:hover { background: rgba(255, 255, 255, 0.10); color: #ffffff; }

QPushButton#Copy {
    background: transparent;
    border: none;
    border-radius: 6px;
    color: %(DIM)s;
    font-size: 12px;
    padding: 2px 6px;
}
QPushButton#Copy:hover { color: %(TEXT)s; background: rgba(255, 255, 255, 0.07); }

QPushButton#Ghost {
    background: transparent;
    border: 1px solid %(LINE_2)s;
    color: #c9cfdd;
    font-size: 13px;
    padding: 7px 13px;
}
QPushButton#Ghost:hover { background: rgba(255, 255, 255, 0.06); color: #ffffff; }

QPushButton#Danger {
    background: rgba(255, 107, 129, 0.10);
    border: 1px solid rgba(255, 107, 129, 0.34);
    color: #ff9aa9;
    font-weight: 600;
}
QPushButton#Danger:hover { background: rgba(255, 107, 129, 0.18); border-color: rgba(255, 107, 129, 0.5); }

QPushButton#Link {
    background: transparent;
    border: none;
    color: %(ACCENT_SOFT)s;
    padding: 4px 0;
    text-align: left;
}
QPushButton#Link:hover { color: #ffffff; }

/* ------------------------------------------------------------------ inputs */
#Composer { background: transparent; border: none; }
QPlainTextEdit#ComposerInput {
    background: transparent;
    border: none;
    padding: 5px 0;
    font-size: 16px;
    color: %(TEXT)s;
    selection-background-color: %(ACCENT)s;
    selection-color: #08080e;
}
#Disclaimer { color: #565b6a; font-size: 11px; }

QLineEdit, QComboBox {
    background: rgba(255, 255, 255, 0.045);
    border: 1px solid %(LINE_2)s;
    border-radius: 9px;
    padding: 8px 11px;
    min-height: 18px;
    font-size: 14px;
    selection-background-color: %(ACCENT)s;
    selection-color: #08080e;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid %(ACCENT)s;
    background: rgba(124, 140, 255, 0.07);
}
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: #111118;
    border: 1px solid %(LINE_2)s;
    border-radius: 10px;
    padding: 4px;
    outline: none;
    selection-background-color: rgba(124, 140, 255, 0.18);
    selection-color: #ffffff;
}
QMenu {
    background: #111118;
    border: 1px solid %(LINE_2)s;
    border-radius: 12px;
    padding: 6px;
}
QMenu::item { padding: 9px 20px; border-radius: 8px; color: %(TEXT)s; font-size: 14px; }
QMenu::item:selected { background: rgba(124, 140, 255, 0.16); }
QMenu::separator { height: 1px; background: %(LINE)s; margin: 5px 8px; }

/* ---------------------------------------------------------------- checkbox */
QCheckBox { color: #d3dff0; spacing: 10px; font-size: 14px; }
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 5px;
    border: 1px solid rgba(255, 255, 255, 0.22);
    background: rgba(255, 255, 255, 0.03);
}
QCheckBox::indicator:hover { border: 1px solid %(ACCENT)s; }
QCheckBox::indicator:checked { background: %(ACCENT)s; border: 1px solid %(ACCENT)s; image: none; }

/* ------------------------------------------------------------------ tables */
QTableWidget, QTreeWidget {
    background: transparent;
    border: none;
    gridline-color: transparent;
    outline: none;
    selection-background-color: rgba(124, 140, 255, 0.16);
    selection-color: #ffffff;
}
QTableWidget::item, QTreeWidget::item {
    padding: 8px 10px;
    border: none;
    color: %(TEXT)s;
}
QTableWidget::item:hover, QTreeWidget::item:hover { background: rgba(255, 255, 255, 0.04); }
QTableWidget::item:selected, QTreeWidget::item:selected {
    background: rgba(124, 140, 255, 0.16);
    color: #ffffff;
}
QHeaderView { background: transparent; }
QHeaderView::section {
    background: transparent;
    color: %(DIM)s;
    border: none;
    border-bottom: 1px solid %(LINE)s;
    padding: 9px;
    font-size: 11px;
    font-weight: 700;
}
QTableCornerButton::section { background: transparent; border: none; }

QPlainTextEdit {
    background: #0c0c12;
    border: 1px solid %(LINE)s;
    border-radius: 10px;
    padding: 8px;
    color: #c8ccda;
    font-family: "Consolas", "Cascadia Mono", monospace;
    font-size: 12px;
}

/* --------------------------------------------------------------- scrollbars */
QScrollArea { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.12);
    border-radius: 4px;
    min-height: 40px;
}
QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 0.2); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: rgba(255, 255, 255, 0.12); border-radius: 4px; min-width: 40px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }

/* -------------------------------------------------------------------- misc */
QDialog { background: %(BG)s; }
QDialog QLabel { font-size: 14px; }
QDialog #CardTitle { font-size: 16px; }
QToolTip {
    background: #15151d;
    color: %(TEXT)s;
    border: 1px solid %(LINE_2)s;
    padding: 6px 9px;
    border-radius: 8px;
    font-size: 12px;
}
""" % {
    "ACCENT": ACCENT, "ACCENT_2": ACCENT_2, "ACCENT_SOFT": ACCENT_SOFT,
    "DANGER": DANGER, "WARN": WARN, "TEXT": TEXT, "MUTED": MUTED, "DIM": DIM,
    "BG": BG, "PANEL": PANEL, "CARD": CARD, "CARD_2": CARD_2,
    "LINE": LINE, "LINE_2": LINE_2,
}


def size_str(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:,.0f} {unit}" if unit == "B" else f"{n:,.1f} {unit}"
        n /= 1024
    return f"{n:,.1f} TB"
