"""Colour tokens and Qt stylesheet that mirror the Angular frontend theme."""

from __future__ import annotations

from PySide6.QtWidgets import QWidget

BG = '#16171a'
PANEL = '#232529'
PANEL_2 = '#2b2e33'
PANEL_3 = '#34383e'
BORDER = '#111214'
LINE = '#3c4047'
TEXT = '#c9ccd1'
TEXT_DIM = '#83878e'
ACCENT = '#f5a623'
ACCENT_2 = '#ff7b00'
GREEN = '#63c74d'
RED = '#e2574c'
YELLOW = '#d8c049'
ORANGE_LIGHT = '#ffb347'
ORANGE_DARK = '#e88400'

_TOKENS = {
    '@bg': BG,
    '@panel': PANEL,
    '@panel2': PANEL_2,
    '@panel3': PANEL_3,
    '@border': BORDER,
    '@line': LINE,
    '@text': TEXT,
    '@textdim': TEXT_DIM,
    '@accent': ACCENT,
    '@accent2': ACCENT_2,
    '@green': GREEN,
    '@red': RED,
    '@yellow': YELLOW,
}

_QSS = """
* { outline: none; }
QWidget {
    color: @text;
    font-family: "Segoe UI";
    font-size: 12px;
}
QMainWindow, QWidget#root, QWidget#workspace { background: @bg; }
QLabel { background: transparent; }
QToolTip {
    background: #1b1e22;
    color: @text;
    border: 1px solid @line;
    padding: 4px;
}

/* ------------------------------- titlebar ------------------------------ */
QFrame#titlebar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2f3237, stop:1 #1c1e21);
    border-bottom: 1px solid @border;
}
QLabel#logoMark {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 @accent, stop:1 @accent2);
    color: #1a1a1a;
    font-weight: 900;
    font-size: 13px;
    border-radius: 4px;
}
QLabel#logoText { color: #e6e7e9; font-weight: 800; font-size: 12px; }
QLabel#menuLabel { color: @text; padding: 4px 9px; border-radius: 3px; }
QLabel#menuLabel:hover { background: @panel3; }
QLabel#titleRight { color: @textdim; font-size: 10px; }
QLabel#cpuValue { color: @green; font-size: 10px; }

/* ------------------------------- toolbar ------------------------------- */
QFrame#toolbar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #26292d, stop:1 #1e2023);
    border-bottom: 1px solid @border;
}
QPushButton#tbtn {
    min-width: 34px; max-width: 34px;
    min-height: 28px; max-height: 28px;
    border-radius: 4px;
    border: 1px solid #0f1012;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b3f45, stop:1 #292c30);
    color: #d5d8dc;
    font-size: 13px;
}
QPushButton#tbtn:hover { border-color: #5a6068; }
QPushButton#tbtn:pressed { background: #313843; }
QPushButton#tbtn:disabled { color: #5d6167; }
QPushButton#tbtn[on="true"][role="play"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #78d75f, stop:1 #469b34);
    color: #10240c; border-color: #2f6b22;
}
QPushButton#tbtn[on="true"][role="rec"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f06a5e, stop:1 #b83a30);
    color: #fff; border-color: #7a2720;
}
QPushButton#tbtn[role="stop"] { color: @red; }
QPushButton#tbtn[role="keys"] {
    min-width: 34px; max-width: 34px;
    font-size: 9px; font-weight: 800;
}
QPushButton#tbtn[role="keys"][on="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4a4026, stop:1 #2e2a1d);
    color: @accent; border-color: #6b4400;
}
QPushButton#tbtnSm {
    min-width: 24px; max-width: 24px;
    min-height: 24px; max-height: 24px;
    border-radius: 4px;
    border: 1px solid #0f1012;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b3f45, stop:1 #292c30);
    color: #d5d8dc; font-size: 15px;
}
QPushButton#tbtnSm[on="true"] { color: @accent; border-color: #6b4400; }

QFrame#modeSwitch { border: 1px solid #0f1012; border-radius: 4px; }
QPushButton#modeBtn {
    padding: 4px 10px; border: none; background: #2a2d31;
    color: @textdim; font-size: 10px; font-weight: 700;
}
QPushButton#modeBtn[active="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #d97f00);
    color: #1a1a1a;
}

QFrame#patternDisplay {
    min-width: 122px;
    background: #121316;
    border: 1px solid #0a0a0b;
    border-radius: 4px;
}
QLabel#patternNum { color: @textdim; font-size: 9px; }
QLabel#patternName { color: @accent; font-size: 12px; font-weight: 700; }

QLabel#toolLabel { color: @textdim; font-size: 9px; }
QLabel#toolValue { color: @textdim; font-size: 10px; min-width: 28px; }
QSpinBox#tempoInput {
    min-width: 62px; max-width: 62px;
    padding: 4px 6px;
    font-size: 14px; font-weight: 700;
    color: @accent; background: #101114;
    border: 1px solid #08090a; border-radius: 4px;
}
QSpinBox#tempoInput::up-button, QSpinBox#tempoInput::down-button { width: 0; }

QPushButton#panelBtn {
    padding: 6px 8px;
    font-size: 9px; font-weight: 700;
    color: @textdim; background: #2a2d31;
    border: 1px solid #0f1012; border-radius: 3px;
}
QPushButton#panelBtn:hover { color: @text; }
QPushButton#panelBtn[active="true"] {
    color: #1a1a1a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #d97f00);
}

/* -------------------------------- panels -------------------------------- */
QFrame#panel {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @panel, stop:1 #1f2125);
    border: 1px solid @border;
    border-radius: 6px;
}
QFrame#panelHeader {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #33373c, stop:1 #282b2f);
    border-bottom: 1px solid @border;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}
QLabel#panelTitle { color: @accent; font-size: 11px; font-weight: 700; }
QLabel#panelHint { color: @textdim; font-size: 10px; }
QPushButton#winBtn {
    min-width: 18px; max-width: 18px;
    min-height: 18px; max-height: 18px;
    padding: 0;
    border-radius: 3px;
    border: 1px solid #0d0e10;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3a3e44, stop:1 #272a2e);
    color: #b9bec5; font-size: 10px;
}
QPushButton#winBtn:hover { border-color: #5a6068; color: @accent; }
QPushButton#winBtn[close="true"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @red, stop:1 #a8352c);
    color: #fff;
}
QFrame#hsplit { background: rgba(255, 255, 255, 18); border-radius: 3px; }
QFrame#hsplit:hover { background: @accent; }
QFrame#vsplit { background: rgba(255, 255, 255, 18); border-radius: 3px; }
QFrame#vsplit:hover { background: @accent; }

/* --------------------------------- browser ------------------------------- */
QPushButton#tabBtn {
    padding: 4px 0;
    font-size: 10px; color: @textdim; background: #2a2d31;
    border: 1px solid #0f1012; border-radius: 3px;
}
QPushButton#tabBtn[active="true"] {
    color: #1a1a1a;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #d97f00);
    font-weight: 700;
}
QPushButton#refreshBtn {
    min-width: 26px; max-width: 26px;
    padding: 4px 0; font-size: 12px;
    color: @textdim; background: #2a2d31;
    border: 1px solid #0f1012; border-radius: 3px;
}
QLabel#sectionTitle { color: #9aa0a7; font-size: 10px; font-weight: 700; }
QPushButton#openBtn, QPushButton#addBtn {
    padding: 2px 8px;
    border-radius: 3px; border: 1px solid #0f1012;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3a3e44, stop:1 #2a2d31);
    color: @accent; font-size: 9px; font-weight: 700;
}
QPushButton#addBtn { min-width: 17px; max-width: 17px; min-height: 17px; max-height: 17px; font-size: 12px; padding: 0; }
QPushButton#treeRow {
    text-align: left;
    padding: 3px 6px;
    border: none; background: transparent;
    color: @text; font-size: 11px;
}
QPushButton#treeRow:hover { background: rgba(245, 166, 35, 0.12); color: @accent; }
QLabel#emptyHint { color: #6e737a; font-size: 10px; font-style: italic; }
QLabel#libraryPath { color: #6e737a; font-size: 9px; padding: 6px 7px; border-top: 1px solid @line; }

/* ------------------------------ channel rack ----------------------------- */
QLabel#rackCell { color: #6e737a; font-size: 8px; font-weight: 700; }
QLabel#stepNum { color: #6e737a; font-size: 9px; }
QLabel#stepNum[beat="true"] { color: @accent; font-weight: 700; }
QFrame#rackRow { border-bottom: 1px solid rgba(0, 0, 0, 64); }
QFrame#rackRow:hover { background: rgba(255, 255, 255, 5); }
QFrame#rackRow[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba(245, 166, 35, 0.16), stop:1 rgba(245, 166, 35, 0.02));
}
QPushButton#chName {
    text-align: left;
    padding: 4px 7px;
    border-radius: 3px;
    border: 1px solid #0e0f11;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3a3e44, stop:1 #2a2d31);
    color: #e2e4e7; font-size: 11px; font-weight: 600;
}
QPushButton#chName:hover { border-color: #5a6068; }
QLabel#pluginTag {
    background: @accent; color: #1a1a1a;
    font-size: 7px; font-weight: 800;
    border-radius: 2px; padding: 1px 4px;
}
QSpinBox#mixerInput {
    min-width: 42px; max-width: 42px; max-height: 24px;
    padding: 0 3px;
    font-size: 11px; font-weight: 700;
    color: @accent; background: #101114;
    border: 1px solid #08090a; border-radius: 3px;
}
QSpinBox#mixerInput::up-button, QSpinBox#mixerInput::down-button { width: 0; }
QPushButton#soloBtn {
    min-width: 24px; max-width: 24px;
    min-height: 24px; max-height: 24px;
    border-radius: 3px; border: 1px solid #0e0f11;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34383e, stop:1 #25272b);
    color: #7d828a; font-size: 9px;
}
QPushButton#soloBtn[on="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @yellow, stop:1 #a89025);
    color: #1a1a1a; border-color: #6b5a1a;
}
QPushButton#stepBtn {
    border-radius: 3px;
    border: 1px solid #0d0e10;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34383e, stop:1 #26282c);
}
QPushButton#stepBtn[beat="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #3b3f46, stop:1 #2b2e33);
    border-color: #4a4e55;
}
QPushButton#stepBtn:hover { border-color: #5a6068; }
QPushButton#stepBtn[playing="true"] { border: 2px solid rgba(255, 255, 255, 180); }

/* ------------------------------- piano roll ------------------------------ */
QPushButton#toolBtn {
    min-height: 22px; max-height: 22px;
    padding: 0 8px;
    border-radius: 3px; border: 1px solid #0e0f11;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34383e, stop:1 #25272b);
    color: #8b8f97; font-size: 9px; font-weight: 800;
}
QPushButton#toolBtn[on="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #c97e00);
    color: #1a1a1a; border-color: #6b4400;
}
QComboBox#snapSelect {
    min-height: 22px; max-height: 22px;
    background: #101114; color: #d7dade;
    border: 1px solid #0e0f11; border-radius: 3px;
    font-size: 9px; padding: 0 4px;
}
QComboBox#snapSelect::drop-down { border: none; width: 14px; }
QComboBox#snapSelect QAbstractItemView {
    background: #1b1e22; color: @text; selection-background-color: @accent;
    selection-color: #1a1a1a; border: 1px solid #0f1012;
}
QLabel#toolHint { color: @textdim; font-size: 9px; }
QFrame#miniToolbar { background: #141518; border-bottom: 1px solid #2a2d31; }

/* -------------------------------- playlist ------------------------------- */
QLabel#trackHead { color: @textdim; font-size: 9px; font-weight: 700; }
QPushButton#miniMute, QPushButton#miniSolo {
    min-width: 18px; max-width: 18px;
    max-height: 18px;
    border-radius: 3px; border: 1px solid #0e0f11;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34383e, stop:1 #25272b);
    color: #7d828a; font-size: 8px; font-weight: 700;
}
QPushButton#miniMute[on="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @red, stop:1 #a8352c);
    color: #fff;
}
QPushButton#miniSolo[on="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @yellow, stop:1 #a89025);
    color: #1a1a1a;
}

/* --------------------------------- mixer --------------------------------- */
QFrame#strip {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2c2f34, stop:1 #202226);
    border: 1px solid #0f1012; border-radius: 4px;
}
QLabel#stripCh { color: @accent; font-size: 9px; font-weight: 700; }
QLabel#stripValue { color: @textdim; font-size: 9px; }
QLabel#stripName { font-size: 9px; font-weight: 700; }
QPushButton#fxChip {
    padding: 2px 3px; border-radius: 2px; border: 1px solid #0f1012;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #34383e, stop:1 #25272b);
    color: #8fd0ff; font-size: 8px; font-weight: 700;
}
QPushButton#fxChip:hover { border-color: #5a6068; }

/* -------------------------------- statusbar ------------------------------ */
QFrame#statusbar {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2a2d31, stop:1 #1c1e21);
    border-top: 1px solid @border;
}
QLabel#statusItem { color: @textdim; font-size: 10px; }
QLabel#statusSelected { color: @accent; font-size: 10px; font-weight: 700; }
QLabel#statusRight { color: @textdim; font-size: 10px; }

/* ------------------------------- primitives ------------------------------ */
QSlider::groove:horizontal {
    height: 4px; background: #101114;
    border: 1px solid #08090a; border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 12px; height: 12px; margin: -5px 0;
    border-radius: 6px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #c97e00);
    border: 1px solid #6b4400;
}
QSlider::groove:vertical {
    width: 4px; background: #101114;
    border: 1px solid #08090a; border-radius: 3px;
}
QSlider::handle:vertical {
    height: 10px; margin: 0 -7px; width: 18px;
    border-radius: 2px;
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #d8dce1, stop:1 #8f959d);
    border: 1px solid #000;
}

QScrollBar:vertical { background: #141518; width: 13px; margin: 0; }
QScrollBar::handle:vertical {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #5c626b, stop:1 #3b3f45);
    border: 2px solid #141518; border-radius: 5px; min-height: 20px;
}
QScrollBar::handle:vertical:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 @accent, stop:1 #c97e00);
}
QScrollBar:horizontal { background: #141518; height: 13px; margin: 0; }
QScrollBar::handle:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #5c626b, stop:1 #3b3f45);
    border: 2px solid #141518; border-radius: 5px; min-width: 20px;
}
QScrollBar::handle:horizontal:hover {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 @accent, stop:1 #c97e00);
}
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

QMenu {
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #2d3136, stop:1 #1d1f22);
    border: 1px solid #0c0d0f; padding: 4px;
}
QMenu::item { padding: 6px 18px; border-radius: 3px; font-size: 11px; }
QMenu::item:selected { background: @accent; color: #1a1a1a; }
"""


def stylesheet() -> str:
    qss = _QSS
    for token, value in _TOKENS.items():
        qss = qss.replace(token, value)
    return qss


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def set_prop(widget: QWidget, name: str, value) -> None:
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    repolish(widget)


def mix(color: str, other: str = '#000000', amount: float = 0.6) -> str:
    """Blend ``color`` towards ``other`` (amount 0..1) and return a hex string."""
    c = color.lstrip('#')
    o = other.lstrip('#')
    cr, cg, cb = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    orr, og, ob = int(o[0:2], 16), int(o[2:4], 16), int(o[4:6], 16)
    r = round(cr + (orr - cr) * amount)
    g = round(cg + (og - cg) * amount)
    b = round(cb + (ob - cb) * amount)
    return f'#{r:02x}{g:02x}{b:02x}'
