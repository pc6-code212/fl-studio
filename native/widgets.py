"""Qt widgets that reproduce the Angular frontend's studio UI."""

from __future__ import annotations

import os
from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QHBoxLayout, QLabel, QMenu,
    QPushButton, QScrollArea, QScrollBar, QSizePolicy, QSlider, QSpinBox,
    QVBoxLayout, QWidget,
)

import library
import models
import theme

ACCENT = theme.ACCENT
RED = theme.RED
YELLOW = theme.YELLOW
TEXT = theme.TEXT
TEXT_DIM = theme.TEXT_DIM


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.setParent(None)
            widget.deleteLater()


def hline(parent=None) -> QFrame:
    line = QFrame(parent)
    line.setObjectName('hsplit')
    line.setFixedHeight(6)
    return line


# ---------------------------------------------------------------------------
# small painted primitives
# ---------------------------------------------------------------------------
class Knob(QWidget):
    valueChanged = Signal(int)

    def __init__(self, value: int = 50, size: int = 26, parent=None):
        super().__init__(parent)
        self._value = max(0, min(100, int(value)))
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.SizeVerCursor)
        self._drag_y: float | None = None
        self._drag_start = self._value

    def value(self) -> int:
        return self._value

    def set_value(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value != self._value:
            self._value = value
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor('#4a4e55'))
        gradient.setColorAt(0.7, QColor('#1c1e21'))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor('#0c0d0e'), 1))
        painter.drawEllipse(rect)
        angle = -135 + (self._value / 100.0) * 270
        painter.translate(rect.center())
        painter.rotate(angle)
        painter.setPen(QPen(QColor(ACCENT), 2))
        painter.drawLine(QPointF(0, -rect.height() * 0.30),
                         QPointF(0, -rect.height() * 0.10))
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_y = event.globalPosition().y()
            self._drag_start = self._value
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_y is None:
            return
        delta = (self._drag_y - event.globalPosition().y()) * 0.6
        value = max(0, min(100, round(self._drag_start + delta)))
        if value != self._value:
            self._value = value
            self.update()
            self.valueChanged.emit(value)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_y = None


class Led(QWidget):
    clicked = Signal()

    def __init__(self, color: str, on: bool = True, size: int = 20, parent=None):
        super().__init__(parent)
        self._color = QColor(color)
        self._on = on
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_on(self, on: bool, color: str | None = None) -> None:
        self._on = on
        if color:
            self._color = QColor(color)
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor('#3a3e44'))
        gradient.setColorAt(0.72, QColor('#1a1c1f'))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor('#0c0d0e'), 1))
        painter.drawEllipse(rect)
        dot = rect.adjusted(rect.width() * 0.28, rect.height() * 0.28,
                            -rect.width() * 0.28, -rect.height() * 0.28)
        color = QColor(self._color)
        color.setAlpha(255 if self._on else 56)
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(dot)
        painter.end()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class MeterBar(QWidget):
    def __init__(self, orientation: Qt.Orientation = Qt.Orientation.Horizontal,
                 parent=None):
        super().__init__(parent)
        self._orientation = orientation
        self._level = 0
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def set_level(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value != self._level:
            self._level = value
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        painter.setBrush(QColor('#101114'))
        painter.setPen(QPen(QColor('#08090a'), 1))
        painter.drawRoundedRect(rect, 2, 2)
        if self._level <= 0:
            painter.end()
            return
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self._orientation == Qt.Orientation.Horizontal:
            gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
            gradient.setColorAt(0.0, QColor('#63c74d'))
            gradient.setColorAt(0.7, QColor(YELLOW))
            gradient.setColorAt(1.0, QColor(RED))
            fill = QRectF(rect.left() + 1, rect.top() + 1,
                          (rect.width() - 2) * self._level / 100.0,
                          rect.height() - 2)
        else:
            gradient = QLinearGradient(0, rect.bottom(), 0, rect.top())
            gradient.setColorAt(0.0, QColor('#63c74d'))
            gradient.setColorAt(0.4, QColor(YELLOW))
            gradient.setColorAt(1.0, QColor(RED))
            height = (rect.height() - 2) * self._level / 100.0
            fill = QRectF(rect.left() + 1, rect.bottom() - 1 - height,
                          rect.width() - 2, height)
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRect(fill)
        painter.end()


class PianoKeyboard(QWidget):
    """On-screen playable keyboard (used by the old shell and the piano roll)."""

    note_on = Signal(str)
    note_off = Signal(str)

    _WHITE = (0, 2, 4, 5, 7, 9, 11)
    _BLACK = {1: 0, 3: 1, 6: 3, 8: 4, 10: 5}

    def __init__(self, start_midi: int = 48, octaves: int = 3, parent=None):
        super().__init__(parent)
        self.start_midi = start_midi
        self.octaves = octaves
        self._held: set[str] = set()
        self._mouse_label: str | None = None
        self.setMinimumHeight(96)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def _white_count(self) -> int:
        return self.octaves * 7 + 1

    def _white_midi(self, index: int) -> int:
        octave, step = divmod(index, 7)
        return self.start_midi + octave * 12 + self._WHITE[step]

    def _white_width(self) -> float:
        return self.width() / self._white_count()

    def _black_rect(self, octave: int, semitone: int) -> QRectF:
        ww = self._white_width()
        bw = ww * 0.62
        left_white = octave * 7 + self._BLACK[semitone]
        return QRectF((left_white + 1) * ww - bw / 2, 0, bw, self.height() * 0.62)

    def _white_rect(self, index: int) -> QRectF:
        ww = self._white_width()
        return QRectF(index * ww, 0, ww, self.height())

    def _hit(self, x: float, y: float) -> str | None:
        for octave in range(self.octaves):
            for semitone in (1, 3, 6, 8, 10):
                if self._black_rect(octave, semitone).contains(x, y):
                    midi = self.start_midi + octave * 12 + semitone
                    return _midi_name(midi)
        for index in range(self._white_count()):
            if self._white_rect(index).contains(x, y):
                return _midi_name(self._white_midi(index))
        return None

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        for index in range(self._white_count()):
            label = _midi_name(self._white_midi(index))
            rect = self._white_rect(index)
            painter.fillRect(rect, QColor(ACCENT) if label in self._held
                             else QColor('#e9edf3'))
            painter.setPen(QColor('#11131a'))
            painter.drawRect(rect)
            painter.setPen(QColor('#5b6270'))
            painter.setFont(QFont('Segoe UI', 7))
            if label.startswith('C'):
                painter.drawText(rect.adjusted(2, 0, 0, -3),
                                 Qt.AlignmentFlag.AlignBottom, label)
        for octave in range(self.octaves):
            for semitone in (1, 3, 6, 8, 10):
                label = _midi_name(self.start_midi + octave * 12 + semitone)
                rect = self._black_rect(octave, semitone)
                painter.fillRect(rect, QColor(ACCENT) if label in self._held
                                 else QColor('#12141a'))
                painter.setPen(QColor('#000000'))
                painter.drawRect(rect)
        painter.end()

    def set_held(self, labels: set[str]) -> None:
        if labels != self._held:
            self._held = set(labels)
            self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        label = self._hit(event.position().x(), event.position().y())
        if label is not None:
            self._mouse_label = label
            self._held.add(label)
            self.update()
            self.note_on.emit(label)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._mouse_label is not None:
            label = self._mouse_label
            self._mouse_label = None
            self._held.discard(label)
            self.update()
            self.note_off.emit(label)


def _midi_name(midi: int) -> str:
    names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    return f'{names[midi % 12]}{midi // 12 - 1}'


# ---------------------------------------------------------------------------
# panel frame with the same window controls as the web app
# ---------------------------------------------------------------------------
class PanelHeader(QFrame):
    double_clicked = Signal()

    def __init__(self, panel: 'Panel', parent=None):
        super().__init__(parent)
        self._panel = panel
        self._drag_origin: QPoint | None = None

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        self.double_clicked.emit()
        event.accept()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._panel.floating:
            self._drag_origin = event.globalPosition().toPoint()
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._drag_origin is not None:
            window = self._panel.window()
            delta = event.globalPosition().toPoint() - self._drag_origin
            window.move(window.pos() + delta)
            self._drag_origin = event.globalPosition().toPoint()
            event.accept()


class Panel(QFrame):
    collapse_requested = Signal()
    maximize_requested = Signal()
    close_requested = Signal()
    float_requested = Signal()

    def __init__(self, title: str, hint: str = '', controls: bool = True,
                 parent=None):
        super().__init__(parent)
        self.setObjectName('panel')
        self.floating = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = PanelHeader(self)
        self.header.setObjectName('panelHeader')
        self.header.setFixedHeight(32)
        self.header.double_clicked.connect(self.float_requested)
        head = QHBoxLayout(self.header)
        head.setContentsMargins(10, 0, 8, 0)
        head.setSpacing(6)
        self.title_label = QLabel(title)
        self.title_label.setObjectName('panelTitle')
        self.hint_label = QLabel(hint)
        self.hint_label.setObjectName('panelHint')
        head.addWidget(self.title_label)
        head.addStretch(1)
        head.addWidget(self.hint_label)
        if controls:
            self.btn_collapse = self._win_button('–', 'Hide')
            self.btn_max = self._win_button('□', 'Maximize')
            self.btn_close = self._win_button('✕', 'Close', close=True)
            self.btn_collapse.clicked.connect(self.collapse_requested)
            self.btn_max.clicked.connect(self.maximize_requested)
            self.btn_close.clicked.connect(self.close_requested)
            head.addWidget(self.btn_collapse)
            head.addWidget(self.btn_max)
            head.addWidget(self.btn_close)
        else:
            self.btn_collapse = None
            self.btn_max = None
            self.btn_close = None
        outer.addWidget(self.header)

        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(0, 0, 0, 0)
        self.body_layout.setSpacing(0)
        outer.addWidget(self.body, 1)

    def _win_button(self, text: str, tooltip: str, close: bool = False) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName('winBtn')
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if close:
            button.setProperty('close', True)
        return button

    def set_content(self, widget: QWidget) -> None:
        self.body_layout.addWidget(widget, 1)

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def set_hint(self, text: str) -> None:
        self.hint_label.setText(text)

    def set_collapsed(self, collapsed: bool) -> None:
        self.body.setVisible(not collapsed)

    def set_maximized(self, maximized: bool) -> None:
        if self.btn_max is not None:
            self.btn_max.setText('▣' if maximized else '□')
            self.btn_max.setToolTip('Pop out' if maximized else 'Maximize')


# ---------------------------------------------------------------------------
# titlebar
# ---------------------------------------------------------------------------
class _MenuLabel(QLabel):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class TitleBar(QFrame):
    menu_clicked = Signal(str, QPoint)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('titlebar')
        self.setFixedHeight(38)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 14, 0)
        row.setSpacing(18)

        logo = QHBoxLayout()
        logo.setSpacing(6)
        mark = QLabel('FL')
        mark.setObjectName('logoMark')
        mark.setFixedSize(26, 22)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text = QLabel('STUDIO')
        text.setObjectName('logoText')
        logo.addWidget(mark)
        logo.addWidget(text)
        row.addLayout(logo)

        menus = QHBoxLayout()
        menus.setSpacing(2)
        for name in ('File', 'Edit', 'Add', 'Pattern', 'View', 'Options',
                     'Tools', 'Help'):
            label = _MenuLabel(name)
            label.setObjectName('menuLabel')
            label.setCursor(Qt.CursorShape.PointingHandCursor)
            label.clicked.connect(
                lambda n=name, widget=label: self.menu_clicked.emit(
                    n, widget.mapToGlobal(QPoint(0, widget.height()))))
            menus.addWidget(label)
        row.addLayout(menus)
        row.addStretch(1)

        cpu = QLabel('CPU ')
        cpu.setObjectName('titleRight')
        value = QLabel('12%')
        value.setObjectName('cpuValue')
        brand = QLabel('Python Native Audio Workstation')
        brand.setObjectName('titleRight')
        row.addWidget(cpu)
        row.addWidget(value)
        row.addSpacing(8)
        row.addWidget(brand)


# ---------------------------------------------------------------------------
# toolbar
# ---------------------------------------------------------------------------
class Toolbar(QFrame):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setObjectName('toolbar')
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(8)

        self.undo_btn = self._tbtn('↺', 'Undo (Ctrl+Z)')
        self.redo_btn = self._tbtn('↻', 'Redo (Ctrl+Y)')
        self.stop_btn = self._tbtn('■', 'Stop', role='stop')
        self.rewind_btn = self._tbtn('⏮', 'Rewind')
        self.play_btn = self._tbtn('▶', 'Play / Pause (Space)', role='play')
        self.rec_btn = self._tbtn('●', 'Record', role='rec')
        self.undo_btn.setEnabled(False)
        self.redo_btn.setEnabled(False)
        self.undo_btn.clicked.connect(store.undo)
        self.redo_btn.clicked.connect(store.redo)
        self.stop_btn.clicked.connect(store.stop)
        self.rewind_btn.clicked.connect(store.stop)
        self.play_btn.clicked.connect(store.toggle_play)
        self.rec_btn.clicked.connect(store.toggle_record)
        for button in (self.undo_btn, self.redo_btn, self.rewind_btn,
                       self.stop_btn, self.play_btn, self.rec_btn):
            row.addWidget(button)
        row.addSpacing(4)

        mode_box = QFrame()
        mode_box.setObjectName('modeSwitch')
        mode_row = QHBoxLayout(mode_box)
        mode_row.setContentsMargins(0, 0, 0, 0)
        mode_row.setSpacing(0)
        self.pat_btn = QPushButton('PAT')
        self.song_btn = QPushButton('SONG')
        for button in (self.pat_btn, self.song_btn):
            button.setObjectName('modeBtn')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            mode_row.addWidget(button)
        self.pat_btn.clicked.connect(lambda: store.set_song_mode(False))
        self.song_btn.clicked.connect(lambda: store.set_song_mode(True))
        row.addWidget(mode_box)

        pattern_box = QHBoxLayout()
        pattern_box.setSpacing(6)
        self.menu_btn = self._tbtn_sm('▾', 'Show pattern list')
        self.menu_btn.clicked.connect(self._show_pattern_menu)
        pattern_box.addWidget(self.menu_btn)

        display = QFrame()
        display.setObjectName('patternDisplay')
        display.setFixedHeight(40)
        display_col = QVBoxLayout(display)
        display_col.setContentsMargins(10, 2, 10, 2)
        display_col.setSpacing(0)
        self.pattern_num = QLabel('Pattern 1')
        self.pattern_num.setObjectName('patternNum')
        self.pattern_num.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pattern_name = QLabel('Intro')
        self.pattern_name.setObjectName('patternName')
        self.pattern_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        display_col.addWidget(self.pattern_num)
        display_col.addWidget(self.pattern_name)
        pattern_box.addWidget(display)

        self.add_pattern_btn = self._tbtn_sm('+', 'Add new pattern')
        self.add_pattern_btn.clicked.connect(store.add_pattern)
        pattern_box.addWidget(self.add_pattern_btn)
        row.addLayout(pattern_box)

        tempo = QHBoxLayout()
        tempo.setSpacing(6)
        bpm_label = QLabel('BPM')
        bpm_label.setObjectName('toolLabel')
        self.bpm_input = QSpinBox()
        self.bpm_input.setObjectName('tempoInput')
        self.bpm_input.setRange(20, 300)
        self.bpm_input.setValue(store.bpm)
        self.bpm_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.bpm_input.valueChanged.connect(store.set_bpm)
        tempo.addWidget(bpm_label)
        tempo.addWidget(self.bpm_input)
        row.addLayout(tempo)

        swing = QHBoxLayout()
        swing.setSpacing(6)
        swing_label = QLabel('SWING')
        swing_label.setObjectName('toolLabel')
        self.swing_slider = QSlider(Qt.Orientation.Horizontal)
        self.swing_slider.setRange(0, 100)
        self.swing_slider.setValue(store.swing)
        self.swing_slider.setFixedWidth(74)
        self.swing_value = QLabel('0%')
        self.swing_value.setObjectName('toolValue')
        self.swing_slider.valueChanged.connect(self._swing_changed)
        swing.addWidget(swing_label)
        swing.addWidget(self.swing_slider)
        swing.addWidget(self.swing_value)
        row.addLayout(swing)

        master = QHBoxLayout()
        master.setSpacing(6)
        master_label = QLabel('MASTER')
        master_label.setObjectName('toolLabel')
        self.master_meter = MeterBar(Qt.Orientation.Horizontal)
        self.master_meter.setFixedSize(90, 9)
        self.master_value = QLabel(str(store.master_volume))
        self.master_value.setObjectName('toolValue')
        master.addWidget(master_label)
        master.addWidget(self.master_meter)
        master.addWidget(self.master_value)
        row.addLayout(master)

        row.addStretch(1)

        self.keys_btn = self._tbtn('KEYS', 'Computer keyboard as piano (Z-M / Q-U)',
                                   role='keys')
        self.keys_btn.clicked.connect(self._toggle_keys)
        row.addWidget(self.keys_btn)

        toggles = QHBoxLayout()
        toggles.setSpacing(4)
        self.panel_buttons: dict[str, QPushButton] = {}
        for panel_id, label in (('channelRack', 'RACK'), ('pianoRoll', 'PIANO'),
                                ('playlist', 'PLAYLIST'), ('mixer', 'MIXER')):
            button = QPushButton(label)
            button.setObjectName('panelBtn')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, pid=panel_id: store.toggle_panel(pid))
            toggles.addWidget(button)
            self.panel_buttons[panel_id] = button
        row.addLayout(toggles)

        store.transport_changed.connect(self.refresh)
        store.changed.connect(self.refresh)
        store.panel_changed.connect(self.refresh)
        self.refresh()

    def _tbtn(self, text: str, tooltip: str, role: str = '') -> QPushButton:
        button = QPushButton(text)
        button.setObjectName('tbtn')
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if role:
            button.setProperty('role', role)
        return button

    def _tbtn_sm(self, text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName('tbtnSm')
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _swing_changed(self, value: int) -> None:
        self.store.set_swing(value)
        self.swing_value.setText(f'{value}%')

    def _toggle_keys(self) -> None:
        self.store.keyboard_piano = not self.store.keyboard_piano
        self.refresh()
        self.store.status_message.emit(
            'Computer keyboard piano ' + ('on' if self.store.keyboard_piano else 'off'))

    def _show_pattern_menu(self) -> None:
        menu = QMenu(self)
        for number, name in self.store.pattern_list():
            action = menu.addAction(f'{number}    {name}')
            action.triggered.connect(lambda _=False, n=number: self.store.set_pattern(n))
        menu.exec(self.menu_btn.mapToGlobal(QPoint(0, self.menu_btn.height() + 5)))

    def refresh(self) -> None:
        store = self.store
        self.undo_btn.setEnabled(store.can_undo)
        self.redo_btn.setEnabled(store.can_redo)
        theme.set_prop(self.play_btn, 'on', store.is_playing)
        theme.set_prop(self.rec_btn, 'on', store.is_recording)
        theme.set_prop(self.keys_btn, 'on', store.keyboard_piano)
        theme.set_prop(self.pat_btn, 'active', not store.song_mode)
        theme.set_prop(self.song_btn, 'active', store.song_mode)
        self.pattern_num.setText(f'Pattern {store.pattern_number}')
        self.pattern_name.setText(store.pattern_name)
        self.swing_value.setText(f'{store.swing}%')
        self.master_value.setText(str(store.master_volume))
        self.master_meter.set_level(74 if store.is_playing else 0)
        if self.bpm_input.value() != store.bpm:
            self.bpm_input.blockSignals(True)
            self.bpm_input.setValue(store.bpm)
            self.bpm_input.blockSignals(False)
        if self.swing_slider.value() != store.swing:
            self.swing_slider.blockSignals(True)
            self.swing_slider.setValue(store.swing)
            self.swing_slider.blockSignals(False)
        for panel_id, button in self.panel_buttons.items():
            state = store.panel(panel_id)
            theme.set_prop(button, 'active',
                           state.open and not state.collapsed)


# ---------------------------------------------------------------------------
# browser
# ---------------------------------------------------------------------------
class BrowserPanel(Panel):
    def __init__(self, store, parent=None):
        super().__init__('Browser', 'library', controls=False, parent=parent)
        self.store = store
        self.setMinimumWidth(236)
        self.setMaximumWidth(320)
        self.plugins = library.scan()
        self.tab = 'packs'
        self._tabs: dict[str, QPushButton] = {}

        tabs = QFrame()
        tab_row = QHBoxLayout(tabs)
        tab_row.setContentsMargins(6, 6, 6, 6)
        tab_row.setSpacing(3)
        for key, label in (('packs', 'Packs'), ('files', 'Files'),
                           ('plugins', 'Plugins')):
            button = QPushButton(label)
            button.setObjectName('tabBtn')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self._set_tab(k))
            tab_row.addWidget(button, 1)
            self._tabs[key] = button
        refresh_btn = QPushButton('↻')
        refresh_btn.setObjectName('refreshBtn')
        refresh_btn.setToolTip('Reload library')
        refresh_btn.clicked.connect(self.reload)
        tab_row.addWidget(refresh_btn)
        self.body_layout.addWidget(tabs)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.body_layout.addWidget(self.scroll, 1)
        self._build()

    def _set_tab(self, key: str) -> None:
        self.tab = key
        self._build()

    def reload(self) -> None:
        self.plugins = library.scan()
        self._build()

    def _build(self) -> None:
        for key, button in self._tabs.items():
            theme.set_prop(button, 'active', key == self.tab)
        container = QWidget()
        box = QVBoxLayout(container)
        box.setContentsMargins(4, 4, 4, 4)
        box.setSpacing(8)
        if self.tab == 'packs':
            self._build_packs(box)
        elif self.tab == 'files':
            self._build_files(box)
        else:
            self._build_plugins(box)
        box.addStretch(1)
        self.hint_label.setText('scanning...' if self.tab == 'plugins' and not self.plugins
                                else 'library')
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll.setWidget(container)

    def _section(self, box: QVBoxLayout, title: str, open_folder: str | None = None):
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(4, 4, 6, 4)
        row.setSpacing(6)
        label = QLabel(f'▾ {title}')
        label.setObjectName('sectionTitle')
        row.addWidget(label)
        row.addStretch(1)
        if open_folder:
            button = QPushButton('OPEN')
            button.setObjectName('openBtn')
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda: self._open_folder(open_folder))
            row.addWidget(button)
        box.addWidget(head)
        return box

    def _row(self, box: QVBoxLayout, text: str, indent: int = 0,
             plugin: library.PluginInfo | None = None) -> None:
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(6 + indent * 14, 0, 6, 0)
        line.setSpacing(5)
        button = QPushButton(text)
        button.setObjectName('treeRow')
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        if plugin is not None:
            button.clicked.connect(lambda _=False, p=plugin: self._open_plugin(p))
            button.setToolTip(plugin.path)
        line.addWidget(button, 1)
        if plugin is not None:
            add = QPushButton('+')
            add.setObjectName('addBtn')
            add.setToolTip('Add to channel rack' if plugin.category == 'instrument'
                           else 'Add to mixer FX')
            add.setCursor(Qt.CursorShape.PointingHandCursor)
            add.clicked.connect(lambda _=False, p=plugin: self._add_plugin(p))
            line.addWidget(add)
        box.addWidget(row)

    def _build_packs(self, box: QVBoxLayout) -> None:
        sections = [
            ('Packs', ['Kicks', 'Snares', 'Claps', 'Hats', 'Percussion',
                       'Bass', 'Synths', 'FX']),
            ('Channel presets', ['3xOsc', 'FLEX', 'Sytrus', 'Sakura',
                                 'Drumaxx', 'Slicex']),
            ('Mixer presets', ['Vocal chain', 'Drum bus', 'Master glue',
                               'Reverb send']),
            ('Projects', ['New project', 'Demo track', 'Template']),
        ]
        for title, items in sections:
            self._section(box, title)
            for item in items:
                self._row(box, f'▸  {item}')

    def _build_files(self, box: QVBoxLayout) -> None:
        self._section(box, 'Samples', 'samples')
        path = os.path.join(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__))), 'backend', 'samples')
        entries = []
        if os.path.isdir(path):
            try:
                entries = sorted(os.listdir(path))
            except OSError:
                entries = []
        if not entries:
            label = QLabel('(empty) - drop samples in backend/samples')
            label.setObjectName('emptyHint')
            box.addWidget(label)
        else:
            for name in entries:
                self._row(box, f'♪  {name}')
        root = QLabel(f'root: {os.path.dirname(os.path.dirname(path))}')
        root.setObjectName('libraryPath')
        root.setWordWrap(True)
        box.addWidget(root)

    def _build_plugins(self, box: QVBoxLayout) -> None:
        for category, title in (('instrument', 'Instrument plugins'),
                                ('effect', 'Effect plugins')):
            self._section(box, title, category if category == 'effect' else 'instruments')
            items = [p for p in self.plugins if p.category == category]
            if not items:
                label = QLabel('(empty) - drop VST .dll files here')
                label.setObjectName('emptyHint')
                box.addWidget(label)
            for plugin in items:
                self._row(box, f'⚙  {plugin.name}', plugin=plugin)
        hint = QLabel('Click to open in the native host · + adds (instruments '
                      'to the rack, effects to the mixer)')
        hint.setObjectName('libraryPath')
        hint.setWordWrap(True)
        box.addWidget(hint)
        path = QLabel(f'root: {library.PLUGIN_ROOT}')
        path.setObjectName('libraryPath')
        path.setWordWrap(True)
        box.addWidget(path)

    def _open_folder(self, folder: str) -> None:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        target = os.path.join(base, 'backend', folder)
        os.makedirs(target, exist_ok=True)
        try:
            os.startfile(target)  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001
            self.store.status_message.emit(f'Could not open {target}')

    def _open_plugin(self, plugin: library.PluginInfo) -> None:
        self.store.add_plugin(plugin)
        channel = self.store.selected
        if plugin.category == 'instrument' and channel is not None:
            self.store.open_plugin.emit(channel)
        elif plugin.category == 'effect':
            self.store.status_message.emit(f'{plugin.name} added to mixer FX')

    def _add_plugin(self, plugin: library.PluginInfo) -> None:
        self.store.add_plugin(plugin)


# ---------------------------------------------------------------------------
# channel rack
# ---------------------------------------------------------------------------
class RackRow(QFrame):
    clicked = Signal()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ChannelRackPanel(Panel):
    def __init__(self, store, parent=None):
        super().__init__('Channel Rack', '0 channels · 16 steps', parent=parent)
        self.store = store
        self._step_buttons: list[list[QPushButton]] = []
        self._rows: list[RackRow] = []

        self.ruler = QWidget()
        self.ruler.setFixedHeight(20)
        self._ruler_layout = QHBoxLayout(self.ruler)
        self._ruler_layout.setContentsMargins(8, 5, 8, 2)
        self._ruler_layout.setSpacing(4)
        self._build_ruler()

        self.body_layout.addWidget(self.ruler)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.rows_host = QWidget()
        self.rows_layout = QVBoxLayout(self.rows_host)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(0)
        self.scroll.setWidget(self.rows_host)
        self.body_layout.addWidget(self.scroll, 1)
        self.rebuild()

        store.changed.connect(self.refresh)
        store.playhead_changed.connect(self._on_playhead)
        store.selection_changed.connect(lambda _i: self._apply_selection())

    def _build_ruler(self) -> None:
        widths = [20, 26, 26, 42, 24]
        labels = ['', 'PAN', 'VOL', 'MIX', 'CHANNEL', 'SOLO']
        spacer = QLabel('')
        spacer.setFixedWidth(20)
        self._ruler_layout.addWidget(spacer)
        for label, width in zip(('PAN', 'VOL', 'MIX'), (26, 26, 42)):
            cell = QLabel(label)
            cell.setObjectName('rackCell')
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setFixedWidth(width)
            self._ruler_layout.addWidget(cell)
        channel_cell = QLabel('CHANNEL')
        channel_cell.setObjectName('rackCell')
        channel_cell.setContentsMargins(4, 0, 0, 0)
        self._ruler_layout.addWidget(channel_cell, 1)
        solo = QLabel('SOLO')
        solo.setObjectName('rackCell')
        solo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        solo.setFixedWidth(24)
        self._ruler_layout.addWidget(solo)
        step_box = QWidget()
        step_row = QHBoxLayout(step_box)
        step_row.setContentsMargins(0, 0, 0, 0)
        step_row.setSpacing(3)
        for step in range(models.STEPS):
            label = QLabel(str(step + 1))
            label.setObjectName('stepNum')
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            theme.set_prop(label, 'beat', step % 4 == 0)
            step_row.addWidget(label, 1)
        self._ruler_layout.addWidget(step_box, 1)

    def rebuild(self) -> None:
        clear_layout(self.rows_layout)
        self._step_buttons = []
        self._rows = []
        for index, channel in enumerate(self.store.channels):
            row = self._build_row(index, channel)
            self.rows_layout.addWidget(row)
            self._rows.append(row)
        self.rows_layout.addStretch(1)
        self.set_hint(f'{len(self.store.channels)} channels · 16 steps')
        self._apply_selection()

    def _build_row(self, index: int, channel: models.Channel) -> RackRow:
        row = RackRow()
        row.setObjectName('rackRow')
        row.setFixedHeight(38)
        row.setCursor(Qt.CursorShape.PointingHandCursor)
        row.clicked.connect(lambda: self.store.select_channel(index))
        line = QHBoxLayout(row)
        line.setContentsMargins(8, 4, 8, 4)
        line.setSpacing(4)

        led = Led(channel.color, on=not channel.muted, size=20)
        led.setToolTip('Mute / unmute')
        led.clicked.connect(lambda: self.store.toggle_mute(channel.id))
        line.addWidget(led)

        pan = Knob(channel.pan, 26)
        pan.setToolTip(f'Pan {channel.pan}')
        pan.valueChanged.connect(lambda value, cid=channel.id: self.store.set_channel_pan(cid, value))
        line.addWidget(pan, 0, Qt.AlignmentFlag.AlignHCenter)

        volume = Knob(channel.volume, 26)
        volume.setToolTip(f'Volume {channel.volume}')
        volume.valueChanged.connect(lambda value, cid=channel.id: self.store.set_channel_volume(cid, value))
        line.addWidget(volume, 0, Qt.AlignmentFlag.AlignHCenter)

        mixer = QSpinBox()
        mixer.setObjectName('mixerInput')
        mixer.setRange(1, 99)
        mixer.setValue(channel.mixer_channel)
        mixer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mixer.valueChanged.connect(lambda value, cid=channel.id: self.store.set_channel_mixer(cid, value))
        line.addWidget(mixer)

        name = QPushButton(channel.name + ('   VST' if channel.kind == 'plugin' else ''))
        name.setObjectName('chName')
        name.setCursor(Qt.CursorShape.PointingHandCursor)
        name.setStyleSheet(f'border-left: 4px solid {channel.color};')
        name.setToolTip(channel.plugin_path or channel.name)
        name.clicked.connect(lambda: self._preview(index, channel))
        name.mouseDoubleClickEvent = lambda event: self._open_piano_roll(index)
        line.addWidget(name, 1)

        solo = QPushButton('▶')
        solo.setObjectName('soloBtn')
        solo.setToolTip('Solo')
        solo.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.set_prop(solo, 'on', channel.solo)
        solo.clicked.connect(lambda: self.store.toggle_solo(channel.id))
        line.addWidget(solo)

        steps_box = QWidget()
        steps_row = QHBoxLayout(steps_box)
        steps_row.setContentsMargins(0, 0, 0, 0)
        steps_row.setSpacing(3)
        buttons: list[QPushButton] = []
        states = channel.steps
        for step in range(models.STEPS):
            button = QPushButton()
            button.setObjectName('stepBtn')
            button.setMinimumWidth(8)
            button.setFixedHeight(26)
            button.setSizePolicy(QSizePolicy.Policy.Expanding,
                                 QSizePolicy.Policy.Fixed)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            theme.set_prop(button, 'beat', step % 4 == 0)
            self._paint_step(button, channel, channel.steps[step])
            button.clicked.connect(
                lambda _=False, cid=channel.id, s=step, on=states[step]:
                self.store.set_step(cid, s, not on))
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda _pos, cid=channel.id, s=step: self.store.set_step(cid, s, False))
            steps_row.addWidget(button, 1)
            buttons.append(button)
        self._step_buttons.append(buttons)
        line.addWidget(steps_box, 1)
        return row

    def _paint_step(self, button: QPushButton, channel: models.Channel,
                    active: bool) -> None:
        if active:
            dark = theme.mix(channel.color, '#000000', 0.4)
            button.setStyleSheet(
                'border: 1px solid #0a0b0c; border-radius: 3px;'
                'background: qlineargradient(x1:0, y1:0, x2:0, y2:1,'
                f' stop:0 {channel.color}, stop:1 {dark});')
        else:
            button.setStyleSheet('')

    def _preview(self, index: int, channel: models.Channel) -> None:
        self.store.select_channel(index)
        self.store.preview_channel(channel)

    def _open_piano_roll(self, index: int) -> None:
        self.store.select_channel(index)
        self.store.open_panel('pianoRoll')

    def _apply_selection(self) -> None:
        for index, row in enumerate(self._rows):
            theme.set_prop(row, 'selected', index == self.store.selected_channel)

    def refresh(self) -> None:
        channels = self.store.channels
        if len(channels) != len(self._rows):
            self.rebuild()
            return
        for index, (row, channel) in enumerate(zip(self._rows, channels)):
            states = channel.steps
            for step, button in enumerate(self._step_buttons[index]):
                self._paint_step(button, channel, states[step])
            theme.set_prop(row, 'selected', index == self.store.selected_channel)
        self.set_hint(f'{len(channels)} channels · 16 steps')

    def _on_playhead(self, step: int, _song_step: int) -> None:
        if not self.store.is_playing:
            for buttons in self._step_buttons:
                for button in buttons:
                    theme.set_prop(button, 'playing', False)
            return
        channel_step = self.store.channel_step()
        for buttons in self._step_buttons:
            for index, button in enumerate(buttons):
                theme.set_prop(button, 'playing', index == channel_step)


# ---------------------------------------------------------------------------
# piano roll
# ---------------------------------------------------------------------------
class PianoRollRuler(QWidget):
    KEY_W = 45
    STEP_W = 10

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(24)
        self.offset = 0

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#15161a'))
        painter.fillRect(QRectF(0, 0, self.KEY_W, self.height()), QColor('#141518'))
        painter.setPen(QPen(QColor('#2a2d31'), 1))
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        painter.setPen(QColor(ACCENT))
        font = QFont('Segoe UI', 7)
        font.setBold(True)
        painter.setFont(font)
        for bar in range(0, 64):
            x = self.KEY_W + bar * models.STEPS_PER_BAR * self.STEP_W - self.offset
            if x > self.width():
                break
            if x < self.KEY_W - 40:
                continue
            painter.drawText(QPointF(x + 5, self.height() / 2 + 3), f'Bar {bar + 1}')
        painter.end()


class PianoRollCanvas(QWidget):
    KEY_W = 45
    ROW_H = 22
    CELL_W = 7
    GAP = 3
    STEP_W = 10

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.offset = 0
        self.snap_on = True
        self.snap_division = 16
        self.current_step = -1
        self._pressed_label: str | None = None
        self.setMouseTracking(True)
        self.setMinimumHeight(132 * self.ROW_H)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    # -- helpers ------------------------------------------------------------
    def snap_steps(self) -> int:
        if not self.snap_on:
            return 3
        division = self.snap_division
        if division <= 0:
            return 1
        return max(1, round(models.STEPS_PER_BAR / division))

    def lane_width(self) -> int:
        return max(1, models.PIANO_ROLL_STEPS * self.STEP_W - self.GAP)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)

    # -- painting -----------------------------------------------------------
    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.fillRect(self.rect(), QColor('#15161a'))
        visible = self.visibleRegion().boundingRect()
        rows = self.store.piano_rows
        row_start = max(0, visible.top() // self.ROW_H)
        row_end = min(len(rows), visible.bottom() // self.ROW_H + 2)
        snap = self.snap_steps()
        cell_w = snap * self.STEP_W - self.GAP
        lane_left = self.KEY_W
        view_w = max(1, self.width() - lane_left)
        first_cell = max(0, (self.offset // (snap * self.STEP_W)))
        last_cell = min((models.PIANO_ROLL_STEPS // snap) + 1,
                        (self.offset + view_w) // (snap * self.STEP_W) + 2)

        for row_index in range(row_start, row_end):
            row = rows[row_index]
            y = row_index * self.ROW_H
            white = not row.black
            base = QColor('#2c2f34') if white else QColor('#24262a')
            for cell in range(first_cell, last_cell):
                start = cell * snap
                if start >= models.PIANO_ROLL_STEPS:
                    break
                x = lane_left + start * self.STEP_W - self.offset
                if x + cell_w < lane_left:
                    continue
                painter.fillRect(QRectF(x + 1, y + 1, cell_w - 1, self.ROW_H - 3), base)
                if start % models.STEPS_PER_BAR == 0:
                    painter.setPen(QColor(ACCENT))
                elif start % 12 == 0:
                    painter.setPen(QColor(255, 255, 255, 72))
                else:
                    continue
                painter.drawLine(QPointF(x, y), QPointF(x, y + self.ROW_H))
            painter.setPen(QPen(QColor('#131417'), 1))
            painter.drawRect(QRectF(0, y, lane_left, self.ROW_H))
            # key
            key_rect = QRectF(0.5, y + 0.5, self.KEY_W - 1, self.ROW_H - 1)
            pressed = row.label in self.store.active_notes
            if pressed:
                painter.fillRect(key_rect, QColor(ACCENT))
            else:
                gradient = QLinearGradient(key_rect.topLeft(), key_rect.bottomLeft())
                if row.black:
                    gradient.setColorAt(0.0, QColor('#3a3a3a'))
                    gradient.setColorAt(1.0, QColor('#121212'))
                elif row.label.startswith('C'):
                    gradient.setColorAt(0.0, QColor('#c8c8c8'))
                    gradient.setColorAt(1.0, QColor('#b1b1b1'))
                else:
                    gradient.setColorAt(0.0, QColor('#f5f5f5'))
                    gradient.setColorAt(1.0, QColor('#dcdcdc'))
                painter.fillRect(key_rect, gradient)
            painter.setPen(QColor('#a6a6a6'))
            if row.black:
                cap = QRectF(0.5, y + 0.5, (self.KEY_W - 1) * 0.62, self.ROW_H - 1)
                painter.fillRect(cap, QColor(ACCENT) if pressed else QColor('#161616'))
                painter.setPen(QColor('#050505'))
                painter.drawRect(cap)
            if row.label.startswith('C'):
                painter.setPen(QColor('#1a1a1a') if pressed else QColor('#4a4a4a'))
                painter.setFont(QFont('Segoe UI', 7))
                painter.drawText(QRectF(0, y, self.KEY_W - 4, self.ROW_H),
                                 Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                                 row.label)
            # notes
            for step, length in row.notes.items():
                nx = lane_left + step * self.STEP_W - self.offset
                nw = max(16.0, length * self.STEP_W - self.GAP)
                if nx + nw < lane_left or nx > self.width():
                    continue
                note_rect = QRectF(nx, y + 1, nw, self.ROW_H - 3)
                gradient = QLinearGradient(note_rect.topLeft(), note_rect.bottomLeft())
                gradient.setColorAt(0.0, QColor('#ffb347'))
                gradient.setColorAt(1.0, QColor('#e88400'))
                painter.setBrush(gradient)
                painter.setPen(QPen(QColor('#7a4a00'), 1))
                painter.drawRoundedRect(note_rect, 2, 2)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(0, 0, 0, 115))
                painter.drawRect(QRectF(nx, y + 1, 7, self.ROW_H - 3))
                painter.drawRect(QRectF(nx + nw - 7, y + 1, 7, self.ROW_H - 3))
                painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.current_step >= 0:
            x = lane_left + self.current_step * self.STEP_W - self.offset
            if lane_left <= x <= self.width():
                painter.setPen(QPen(QColor(255, 255, 255, 150), 1))
                painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    # -- mouse --------------------------------------------------------------
    def _row_at(self, y: float) -> int:
        rows = self.store.piano_rows
        index = int(y // self.ROW_H)
        return max(0, min(len(rows) - 1, index))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        row_index = self._row_at(pos.y())
        rows = self.store.piano_rows
        if not rows:
            return
        row = rows[row_index]
        if pos.x() < self.KEY_W:
            self._pressed_label = row.label
            self.store.press_label(row.label)
            self.update()
            return
        step = int((pos.x() - self.KEY_W + self.offset) // self.STEP_W)
        step = max(0, min(models.PIANO_ROLL_STEPS - 1, step))
        if event.button() == Qt.MouseButton.RightButton:
            self.store.remove_note(row_index, step)
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if step in row.notes:
            if self.snap_on:
                self.store.remove_note(row_index, step)
            else:
                self.store.remove_note(row_index, step)
            return
        self.store.set_note(row_index, step, True, self.snap_steps())

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._pressed_label is None:
            return
        pos = event.position()
        if pos.x() >= self.KEY_W:
            return
        rows = self.store.piano_rows
        row_index = self._row_at(pos.y())
        if not rows:
            return
        label = rows[row_index].label
        if label != self._pressed_label:
            self.store.release_label(self._pressed_label)
            self._pressed_label = label
            self.store.press_label(label)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._pressed_label is not None:
            self.store.release_label(self._pressed_label)
            self._pressed_label = None
            self.update()


class PianoRollPanel(Panel):
    def __init__(self, store, parent=None):
        super().__init__('Piano Roll', 'C0–C10 · scroll for full range', parent=parent)
        self.store = store

        toolbar = QFrame()
        toolbar.setObjectName('miniToolbar')
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(8, 4, 8, 4)
        bar.setSpacing(8)
        self.mag_btn = QPushButton('MAG')
        self.mag_btn.setObjectName('toolBtn')
        self.mag_btn.setCheckable(True)
        self.mag_btn.setChecked(True)
        self.mag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mag_btn.clicked.connect(self._toggle_snap)
        bar.addWidget(self.mag_btn)
        self.snap_combo = QComboBox()
        self.snap_combo.setObjectName('snapSelect')
        for value, label in ((0, 'None'), (1, 'Bar'), (4, '1/4 bar · Beat'),
                             (8, '1/2 beat'), (12, '1/3 beat'),
                             (16, '1/4 beat'), (24, '1/6 beat')):
            self.snap_combo.addItem(label, value)
        self.snap_combo.setCurrentIndex(5)
        self.snap_combo.currentIndexChanged.connect(self._snap_changed)
        bar.addWidget(self.snap_combo)
        hint = QLabel('Drag note edges to resize · magnet off = free')
        hint.setObjectName('toolHint')
        bar.addStretch(1)
        bar.addWidget(hint)
        self.body_layout.addWidget(toolbar)

        self.ruler = PianoRollRuler()
        self.body_layout.addWidget(self.ruler)

        self.hscroll = QScrollBar(Qt.Orientation.Horizontal)
        self.hscroll.setFixedHeight(13)
        self.hscroll.valueChanged.connect(self._hscroll_changed)
        self.body_layout.addWidget(self.hscroll)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.canvas = PianoRollCanvas(store)
        self.scroll.setWidget(self.canvas)
        self.body_layout.addWidget(self.scroll, 1)

        store.selection_changed.connect(lambda _index: self.refresh(center=True))
        store.notes_changed.connect(self._on_notes)
        store.changed.connect(self._maybe_refresh)
        store.playhead_changed.connect(self._on_playhead)
        self._last_channel = None
        self.refresh(center=True)

    def _toggle_snap(self) -> None:
        self.canvas.snap_on = self.mag_btn.isChecked()
        self.snap_combo.setEnabled(self.canvas.snap_on)
        theme.set_prop(self.mag_btn, 'on', self.canvas.snap_on)
        self.canvas.update()

    def _snap_changed(self, index: int) -> None:
        self.canvas.snap_division = int(self.snap_combo.itemData(index))
        self.canvas.update()

    def _hscroll_changed(self, value: int) -> None:
        self.canvas.offset = value
        self.ruler.offset = value
        self.canvas.update()
        self.ruler.update()

    def _update_scroll_range(self) -> None:
        lane_area = max(1, self.scroll.viewport().width() - PianoRollCanvas.KEY_W)
        maximum = max(0, self.canvas.lane_width() - lane_area)
        self.hscroll.setRange(0, maximum)
        self.hscroll.setPageStep(lane_area)

    def _on_notes(self) -> None:
        self.canvas.update()

    def _maybe_refresh(self) -> None:
        channel = self.store.selected
        if channel is None:
            return
        if self._last_channel is not channel:
            self.refresh(center=False)

    def _on_playhead(self, step: int, _song_step: int) -> None:
        self.canvas.current_step = step if self.store.is_playing else -1
        self.canvas.update()

    def refresh(self, center: bool = False) -> None:
        channel = self.store.selected
        self._last_channel = channel
        name = channel.name if channel else '—'
        self.set_title(f'Piano Roll — {name}')
        self.canvas.update()
        self.ruler.update()
        self._update_scroll_range()
        if channel is not None:
            self.canvas.setMinimumHeight(len(channel.notes) * PianoRollCanvas.ROW_H)
            if center:
                QTimer.singleShot(60, self.center_on_c5)

    def center_on_c5(self) -> None:
        rows = self.store.piano_rows
        try:
            index = next(i for i, row in enumerate(rows) if row.label == 'C5')
        except StopIteration:
            return
        target = max(0, index * PianoRollCanvas.ROW_H - self.scroll.viewport().height() // 2)
        self.scroll.verticalScrollBar().setValue(target)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        QTimer.singleShot(0, self._update_scroll_range)


# ---------------------------------------------------------------------------
# playlist
# ---------------------------------------------------------------------------
class PlaylistRuler(QWidget):
    HEAD_W = 168
    CELL_W = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(24)
        self.offset = 0
        self.bars = models.PLAYLIST_BARS

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, QColor('#2c3035'))
        gradient.setColorAt(1.0, QColor('#222529'))
        painter.fillRect(self.rect(), gradient)
        painter.fillRect(QRectF(0, 0, self.HEAD_W, self.height()), gradient)
        painter.setPen(QPen(QColor('#3c4047'), 1))
        painter.drawLine(self.HEAD_W, 0, self.HEAD_W, self.height())
        painter.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        painter.setPen(QColor(TEXT_DIM))
        painter.setFont(QFont('Segoe UI', 7))
        painter.drawText(QRectF(8, 0, self.HEAD_W - 8, self.height()),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         'TRACKS')
        painter.setPen(QColor(ACCENT))
        for bar in range(self.bars):
            x = self.HEAD_W + bar * models.STEPS_PER_BAR * self.CELL_W - self.offset
            if x > self.width():
                break
            if x < self.HEAD_W - 30:
                continue
            painter.drawText(QPointF(x + 5, self.height() / 2 + 3), f'Bar {bar + 1}')
        painter.end()


class PlaylistCanvas(QWidget):
    HEAD_W = 168
    CELL_W = 6
    ROW_H = 34

    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.offset = 0
        self.bars = models.PLAYLIST_BARS
        self.current_step = -1
        self._blocks: dict[int, list[tuple[float, float, float, float]]] = {}
        self.setMinimumHeight(len(store.playlist_tracks) * self.ROW_H)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._rebuild_blocks()

    def lane_width(self) -> int:
        return self.bars * models.STEPS_PER_BAR * self.CELL_W

    def _rebuild_blocks(self) -> None:
        self._blocks = {}
        pattern_length = models.PIANO_ROLL_STEPS
        rows_total = len(self.store.selected.notes) if self.store.selected else 132
        for clip in self.store.playlist_clips:
            notes = self.store.clip_notes(clip)
            if not notes:
                self._blocks[clip.id] = []
                continue
            min_row = min(note[0] for note in notes)
            max_row = max(note[0] for note in notes)
            span = max(12, max_row - min_row + 1)
            blocks: list[tuple[float, float, float, float]] = []
            repeats = max(1, -(-clip.length // pattern_length))
            for repeat in range(repeats):
                for row, step, length in notes:
                    offset = repeat * pattern_length + step
                    if offset >= clip.length:
                        continue
                    seg = min(length, clip.length - offset)
                    blocks.append((
                        offset / clip.length,
                        seg / clip.length,
                        (row - min_row) / span,
                        1.0 / span,
                    ))
            self._blocks[clip.id] = blocks

    def refresh(self) -> None:
        self.bars = self.store.playlist_bars
        self.setMinimumHeight(len(self.store.playlist_tracks) * self.ROW_H)
        self._rebuild_blocks()
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        visible = self.visibleRegion().boundingRect()
        tracks = self.store.playlist_tracks
        start = max(0, visible.top() // self.ROW_H)
        end = min(len(tracks), visible.bottom() // self.ROW_H + 2)
        lane_left = self.HEAD_W
        width = max(1, self.width() - lane_left)
        bar_w = models.STEPS_PER_BAR * self.CELL_W
        snap_w = bar_w // 4

        for index in range(start, end):
            track = tracks[index]
            y = index * self.ROW_H
            lane = QRectF(lane_left, y, width, self.ROW_H)
            painter.fillRect(lane, QColor('#1b1d21'))
            if track.muted:
                painter.fillRect(lane, QColor(0, 0, 0, 40))
            x = lane_left - (self.offset % bar_w)
            while x < self.width():
                painter.setPen(QPen(QColor(245, 166, 35, 82), 1))
                painter.drawLine(QPointF(x, y), QPointF(x, y + self.ROW_H))
                x += bar_w
            x = lane_left - (self.offset % snap_w)
            while x < self.width():
                painter.setPen(QPen(QColor(255, 255, 255, 23), 1))
                painter.drawLine(QPointF(x, y), QPointF(x, y + self.ROW_H))
                x += snap_w
            painter.setPen(QPen(QColor(0, 0, 0, 90), 1))
            painter.drawLine(QPointF(lane_left, y + self.ROW_H), QPointF(self.width(), y + self.ROW_H))

            for clip in self.store.playlist_clips:
                if clip.track != track.id:
                    continue
                cx = lane_left + clip.start * self.CELL_W - self.offset
                cw = clip.length * self.CELL_W
                if cx + cw < lane_left or cx > self.width():
                    continue
                clip_rect = QRectF(cx, y + 3, cw, self.ROW_H - 6)
                color = QColor(clip.color)
                fill = QColor(color)
                fill.setAlpha(58)
                border = QColor(color)
                border = border.darker(170)
                painter.setBrush(fill)
                painter.setPen(QPen(border, 1))
                painter.drawRoundedRect(clip_rect, 3, 3)
                note_color = QColor(color).lighter(150)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(note_color)
                inner = clip_rect.adjusted(1, 1, -1, -1)
                for left, wfrac, top, hfrac in self._blocks.get(clip.id, []):
                    nx = inner.left() + left * inner.width()
                    nw = max(1.0, wfrac * inner.width())
                    ny = inner.top() + top * inner.height()
                    nh = max(1.0, hfrac * inner.height())
                    if nx + nw < lane_left or nx > self.width():
                        continue
                    painter.drawRect(QRectF(nx, ny, nw, nh))
                painter.setPen(QColor(240, 244, 250, 235))
                painter.setFont(QFont('Segoe UI', 7))
                painter.drawText(clip_rect.adjusted(5, 1, -4, 0),
                                 Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                                 clip.name)

            # header
            grad = QLinearGradient(0, y, 0, y + self.ROW_H)
            grad.setColorAt(0.0, QColor('#2e3237'))
            grad.setColorAt(1.0, QColor('#24272b'))
            painter.fillRect(QRectF(0, y, self.HEAD_W, self.ROW_H), grad)
            painter.setPen(QPen(QColor('#3c4047'), 1))
            painter.drawLine(self.HEAD_W, y, self.HEAD_W, y + self.ROW_H)
            painter.drawLine(0, y + self.ROW_H, self.HEAD_W, y + self.ROW_H)
            led = QColor(track.color)
            if track.muted:
                led.setAlpha(90)
            painter.setBrush(led)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(8, y + 13, 8, 8), 2, 2)
            painter.setPen(QColor('#d7dade') if not track.muted else QColor('#7a7f86'))
            painter.setFont(QFont('Segoe UI', 8))
            painter.drawText(QRectF(22, y, self.HEAD_W - 22 - 50, self.ROW_H),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                             track.name)
            self._draw_ms(painter, self.HEAD_W - 46, y + 8, 'M', track.muted, RED)
            self._draw_ms(painter, self.HEAD_W - 26, y + 8, 'S', track.solo, YELLOW)

        if self.current_step >= 0:
            x = lane_left + self.current_step * self.CELL_W - self.offset
            if lane_left <= x <= self.width():
                painter.setPen(QPen(QColor(255, 255, 255), 2))
                painter.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        painter.end()

    def _draw_ms(self, painter: QPainter, x: float, y: float, text: str,
                 on: bool, on_color: str) -> None:
        rect = QRectF(x, y, 18, 18)
        painter.setBrush(QColor(on_color) if on else QColor('#2a2d31'))
        painter.setPen(QPen(QColor('#0e0f11'), 1))
        painter.drawRoundedRect(rect, 3, 3)
        painter.setPen(QColor('#1a1a1a') if on else QColor('#7d828a'))
        painter.setFont(QFont('Segoe UI', 6))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)

    def _track_at(self, y: float) -> int:
        tracks = self.store.playlist_tracks
        return max(0, min(len(tracks) - 1, int(y // self.ROW_H)))

    def _clip_at(self, track_id: int, x: float) -> models.PlaylistClip | None:
        step = (x - self.HEAD_W + self.offset) / self.CELL_W
        for clip in self.store.playlist_clips:
            if clip.track == track_id and clip.start <= step < clip.start + clip.length:
                return clip
        return None

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        track_index = self._track_at(pos.y())
        track = self.store.playlist_tracks[track_index]
        clip = self._clip_at(track.id, pos.x())
        if clip is not None:
            self.store.open_clip(clip)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        track_index = self._track_at(pos.y())
        track = self.store.playlist_tracks[track_index]
        if pos.x() < self.HEAD_W:
            if self.HEAD_W - 46 <= pos.x() < self.HEAD_W - 28:
                self.store.toggle_playlist_mute(track.id)
            elif self.HEAD_W - 26 <= pos.x() < self.HEAD_W - 8:
                self.store.toggle_playlist_solo(track.id)
            return
        clip = self._clip_at(track.id, pos.x())
        if event.button() == Qt.MouseButton.RightButton:
            if clip is not None:
                self.store.remove_playlist_clip(clip.id)
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if clip is not None:
                self.store.open_clip(clip)
            else:
                step = int((pos.x() - self.HEAD_W + self.offset) // self.CELL_W)
                self.store.toggle_playlist_clip(track.id, step)


class PlaylistPanel(Panel):
    def __init__(self, store, parent=None):
        super().__init__('Playlist', f'{models.PLAYLIST_BARS} bars · click a lane to add / remove pattern clips', parent=parent)
        self.store = store

        toolbar = QFrame()
        toolbar.setObjectName('miniToolbar')
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(8, 4, 8, 4)
        bar.setSpacing(8)
        self.mag_btn = QPushButton('MAG')
        self.mag_btn.setObjectName('toolBtn')
        self.mag_btn.setCheckable(True)
        self.mag_btn.setChecked(True)
        self.mag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        bar.addWidget(self.mag_btn)
        self.snap_combo = QComboBox()
        self.snap_combo.setObjectName('snapSelect')
        for label in ('Bar', '1/4 bar · Beat', '1/2 beat', '1/3 beat',
                      '1/4 beat', '1/6 beat'):
            self.snap_combo.addItem(label)
        self.snap_combo.setCurrentIndex(1)
        bar.addWidget(self.snap_combo)
        hint = QLabel('Drag clip edges to resize · magnet off = free')
        hint.setObjectName('toolHint')
        bar.addStretch(1)
        bar.addWidget(hint)
        self.body_layout.addWidget(toolbar)

        self.ruler = PlaylistRuler()
        self.body_layout.addWidget(self.ruler)
        self.hscroll = QScrollBar(Qt.Orientation.Horizontal)
        self.hscroll.setFixedHeight(13)
        self.hscroll.valueChanged.connect(self._hscroll_changed)
        self.body_layout.addWidget(self.hscroll)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.canvas = PlaylistCanvas(store)
        self.scroll.setWidget(self.canvas)
        self.body_layout.addWidget(self.scroll, 1)

        store.changed.connect(self.refresh)
        store.playhead_changed.connect(self._on_playhead)
        self._update_scroll_range()
        self.canvas.refresh()

    def _hscroll_changed(self, value: int) -> None:
        self.canvas.offset = value
        self.ruler.offset = value
        self.canvas.update()
        self.ruler.update()

    def _update_scroll_range(self) -> None:
        lane_area = max(1, self.scroll.viewport().width() - PlaylistCanvas.HEAD_W)
        maximum = max(0, self.canvas.lane_width() - lane_area)
        self.hscroll.setRange(0, maximum)
        self.hscroll.setPageStep(lane_area)

    def _on_playhead(self, _step: int, song_step: int) -> None:
        self.canvas.current_step = song_step if self.store.song_mode and self.store.is_playing else -1
        self.canvas.update()

    def refresh(self) -> None:
        self.ruler.bars = self.store.playlist_bars
        self.ruler.update()
        self.canvas.refresh()
        self._update_scroll_range()
        self.set_hint(f'{self.store.playlist_bars} bars · click a lane to add / remove pattern clips')

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        QTimer.singleShot(0, self._update_scroll_range)


# ---------------------------------------------------------------------------
# mixer
# ---------------------------------------------------------------------------
class MixerPanel(Panel):
    def __init__(self, store, parent=None):
        super().__init__('Mixer', 'master bus', parent=parent)
        self.store = store
        self._cache_key = None
        self._meters: list[MeterBar] = []
        self._faders: dict[int, QSlider] = {}
        self._knobs: dict[int, Knob] = {}
        self._values: dict[int, QLabel] = {}
        self._mute_buttons: dict[int, QPushButton] = {}
        self._solo_buttons: dict[int, QPushButton] = {}
        self._master_meter: MeterBar | None = None
        self._master_fader: QSlider | None = None
        self._master_value: QLabel | None = None

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.strips_host = QWidget()
        self.strips = QHBoxLayout(self.strips_host)
        self.strips.setContentsMargins(8, 8, 6, 8)
        self.strips.setSpacing(4)
        self.scroll.setWidget(self.strips_host)
        self.body_layout.addWidget(self.scroll, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        store.changed.connect(self.refresh)
        self.refresh()

    def _key(self):
        return tuple((c.id, tuple(c.effects), len(c.effects)) for c in self.store.channels)

    def _clear(self) -> None:
        clear_layout(self.strips)
        self._meters = []
        self._faders = {}
        self._knobs = {}
        self._values = {}
        self._mute_buttons = {}
        self._solo_buttons = {}

    def refresh(self) -> None:
        key = self._key()
        if key != self._cache_key:
            self._cache_key = key
            self._rebuild()
            return
        for channel in self.store.channels:
            fader = self._faders.get(channel.id)
            if fader is not None and fader.value() != channel.volume:
                fader.blockSignals(True)
                fader.setValue(channel.volume)
                fader.blockSignals(False)
            knob = self._knobs.get(channel.id)
            if knob is not None:
                knob.set_value(channel.pan)
            value = self._values.get(channel.id)
            if value is not None:
                value.setText(str(channel.volume))
            theme.set_prop(self._mute_buttons[channel.id], 'on', channel.muted)
            theme.set_prop(self._solo_buttons[channel.id], 'on', channel.solo)
        if self._master_fader is not None:
            if self._master_fader.value() != self.store.master_volume:
                self._master_fader.blockSignals(True)
                self._master_fader.setValue(self.store.master_volume)
                self._master_fader.blockSignals(False)
        if self._master_value is not None:
            self._master_value.setText(str(self.store.master_volume))

    def _rebuild(self) -> None:
        self._clear()
        for channel in self.store.channels:
            self.strips.addWidget(self._build_strip(channel))
        self.strips.addWidget(self._build_master())
        self.strips.addStretch(1)

    def _build_strip(self, channel: models.Channel) -> QWidget:
        strip = QFrame()
        strip.setObjectName('strip')
        strip.setFixedWidth(56)
        col = QVBoxLayout(strip)
        col.setContentsMargins(3, 6, 3, 6)
        col.setSpacing(5)
        col.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        number = QLabel(str(channel.mixer_channel))
        number.setObjectName('stripCh')
        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(number)

        knob = Knob(channel.pan, 22)
        knob.valueChanged.connect(
            lambda value, cid=channel.id: self.store.set_channel_pan(cid, value))
        col.addWidget(knob, 0, Qt.AlignmentFlag.AlignHCenter)
        self._knobs[channel.id] = knob

        meter = MeterBar(Qt.Orientation.Vertical)
        meter.setFixedSize(10, 34)
        col.addWidget(meter, 0, Qt.AlignmentFlag.AlignHCenter)
        self._meters.append(meter)

        fader = QSlider(Qt.Orientation.Vertical)
        fader.setRange(0, 100)
        fader.setValue(channel.volume)
        fader.setFixedSize(22, 104)
        fader.valueChanged.connect(
            lambda value, cid=channel.id: self.store.set_channel_volume(cid, value))
        col.addWidget(fader, 0, Qt.AlignmentFlag.AlignHCenter)
        self._faders[channel.id] = fader

        value = QLabel(str(channel.volume))
        value.setObjectName('stripValue')
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(value)
        self._values[channel.id] = value

        buttons = QHBoxLayout()
        buttons.setSpacing(3)
        mute = QPushButton('M')
        mute.setObjectName('miniMute')
        mute.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.set_prop(mute, 'on', channel.muted)
        mute.clicked.connect(lambda: self.store.toggle_mute(channel.id))
        solo = QPushButton('S')
        solo.setObjectName('miniSolo')
        solo.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.set_prop(solo, 'on', channel.solo)
        solo.clicked.connect(lambda: self.store.toggle_solo(channel.id))
        buttons.addWidget(mute)
        buttons.addWidget(solo)
        col.addLayout(buttons)
        self._mute_buttons[channel.id] = mute
        self._solo_buttons[channel.id] = solo

        name = QLabel(channel.name)
        name.setObjectName('stripName')
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f'color: {channel.color};')
        name.setToolTip(channel.name)
        col.addWidget(name)

        for index, effect in enumerate(channel.effects):
            chip = QPushButton(effect)
            chip.setObjectName('fxChip')
            chip.setToolTip(f'Remove {effect}')
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(
                lambda _=False, cid=channel.id, i=index:
                self.store.remove_effect(cid, i))
            col.addWidget(chip)

        col.addStretch(1)
        if channel.muted:
            strip.setStyleSheet('QFrame#strip { background: rgba(40,42,46,0.6); }')
        return strip

    def _build_master(self) -> QWidget:
        strip = QFrame()
        strip.setObjectName('strip')
        strip.setFixedWidth(62)
        strip.setStyleSheet(
            'QFrame#strip { border-color: rgba(245,166,35,0.4);'
            'background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #34373c, stop:1 #232529); }')
        col = QVBoxLayout(strip)
        col.setContentsMargins(3, 6, 3, 6)
        col.setSpacing(5)
        col.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        tag = QLabel('MASTER')
        tag.setObjectName('stripCh')
        tag.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(tag)

        meter = MeterBar(Qt.Orientation.Vertical)
        meter.setFixedSize(10, 60)
        col.addWidget(meter, 0, Qt.AlignmentFlag.AlignHCenter)
        self._master_meter = meter

        fader = QSlider(Qt.Orientation.Vertical)
        fader.setRange(0, 100)
        fader.setValue(self.store.master_volume)
        fader.setFixedSize(22, 104)
        fader.valueChanged.connect(self.store.set_master_volume)
        col.addWidget(fader, 0, Qt.AlignmentFlag.AlignHCenter)
        self._master_fader = fader

        value = QLabel(str(self.store.master_volume))
        value.setObjectName('stripValue')
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(value)
        self._master_value = value

        name = QLabel('Master')
        name.setObjectName('stripName')
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(f'color: {ACCENT};')
        col.addWidget(name)
        col.addStretch(1)
        return strip

    def _tick(self) -> None:
        playing = self.store.is_playing
        for index, meter in enumerate(self._meters):
            meter.set_level(self.store.meter_level(index) if playing else 0)
        if self._master_meter is not None:
            self._master_meter.set_level(74 if playing else 0)
        if self._master_value is not None:
            self._master_value.setText(str(self.store.master_volume))


# ---------------------------------------------------------------------------
# status bar
# ---------------------------------------------------------------------------
class StatusBar(QFrame):
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.setObjectName('statusbar')
        self.setFixedHeight(24)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(18)
        self.pattern = QLabel()
        self.pattern.setObjectName('statusItem')
        self.selected = QLabel()
        self.selected.setObjectName('statusItem')
        self.bpm = QLabel()
        self.bpm.setObjectName('statusItem')
        right = QLabel('Space = Play/Stop · click steps / keys to hear sound')
        right.setObjectName('statusRight')
        self._right = right
        self._right_text = right.text()
        row.addWidget(self.pattern)
        row.addWidget(self.selected)
        row.addWidget(self.bpm)
        row.addStretch(1)
        row.addWidget(right)
        store.changed.connect(self.refresh)
        store.selection_changed.connect(lambda _i: self.refresh())
        store.transport_changed.connect(self.refresh)
        self.refresh()

    def set_message(self, text: str) -> None:
        self._right.setText(text)
        QTimer.singleShot(3000, self._restore_message)

    def _restore_message(self) -> None:
        self._right.setText(self._right_text)

    def refresh(self) -> None:
        store = self.store
        self.pattern.setText(f'Pattern {store.pattern_number}: {store.pattern_name}')
        channel = store.selected
        self.selected.setText(f'Selected: {channel.name if channel else "—"}')
        self.bpm.setText(f'BPM {store.bpm} · Swing {store.swing}%')
