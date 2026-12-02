"""Native PySide6 studio shell — a pixel-faithful port of the Angular frontend.

Each plugin still runs in its own host process (``plugin_host.py``) which shows
the plugin's real editor and plays audio straight out of the sound card.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QEvent, QObject, QPoint, Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFrame, QHBoxLayout, QLineEdit, QMainWindow,
    QSpinBox, QVBoxLayout, QWidget,
)

import host
import keys
import library
import models
import store as store_module
import theme
import widgets

TOOLTIPS = theme.TEXT_DIM


class SplitHandle(QFrame):
    moved = Signal(int)

    def __init__(self, orientation: Qt.Orientation, parent=None):
        super().__init__(parent)
        self._orientation = orientation
        if orientation == Qt.Orientation.Horizontal:
            self.setObjectName('vsplit')
            self.setFixedWidth(6)
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        else:
            self.setObjectName('hsplit')
            self.setFixedHeight(6)
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        self._last: QPoint | None = None

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._last = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._last is None:
            return
        current = event.globalPosition().toPoint()
        if self._orientation == Qt.Orientation.Horizontal:
            self.moved.emit(current.x() - self._last.x())
        else:
            self.moved.emit(current.y() - self._last.y())
        self._last = current

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._last = None


class FloatingWindow(QWidget):
    closed = Signal()

    def __init__(self, title: str, parent=None):
        super().__init__(None, Qt.WindowType.Window)
        self.setObjectName('root')
        self.setWindowTitle(title)
        self.container = QVBoxLayout(self)
        self.container.setContentsMargins(0, 0, 0, 0)

    def closeEvent(self, event) -> None:  # noqa: N802
        self.closed.emit()
        event.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('FL Studio — Python Native')
        self.resize(1420, 880)
        self.setMinimumSize(1180, 700)
        self.store = store_module.StudioStore(self)
        self._held_keys: dict[int, str] = {}
        self._pending_notes: dict[int, list[int]] = {}
        self._floaters: dict[str, FloatingWindow] = {}

        self._build_ui()
        self.setStyleSheet(theme.stylesheet())
        self._connect()
        self._apply_layout()
        QApplication.instance().installEventFilter(self)

    # -- construction -------------------------------------------------------
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName('root')
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(widgets.TitleBar())
        outer.addWidget(widgets.Toolbar(self.store))

        self.workspace = QWidget()
        self.workspace.setObjectName('workspace')
        self.workspace_layout = QHBoxLayout(self.workspace)
        self.workspace_layout.setContentsMargins(8, 8, 8, 8)
        self.workspace_layout.setSpacing(8)

        self.browser = widgets.BrowserPanel(self.store)
        self.workspace_layout.addWidget(self.browser, 0)

        self.center = QWidget()
        self.center_layout = QVBoxLayout(self.center)
        self.center_layout.setContentsMargins(0, 0, 0, 0)
        self.center_layout.setSpacing(6)

        self.rack_panel = widgets.ChannelRackPanel(self.store)
        self.rack_split = SplitHandle(Qt.Orientation.Vertical)
        self.piano_panel = widgets.PianoRollPanel(self.store)
        self.playlist_split = SplitHandle(Qt.Orientation.Vertical)
        self.playlist_panel = widgets.PlaylistPanel(self.store)
        self.center_widgets = [
            self.rack_panel, self.rack_split, self.piano_panel,
            self.playlist_split, self.playlist_panel,
        ]
        for widget in self.center_widgets:
            self.center_layout.addWidget(widget)
        self.workspace_layout.addWidget(self.center, 1)

        self.mixer_split = SplitHandle(Qt.Orientation.Horizontal)
        self.mixer_panel = widgets.MixerPanel(self.store)
        self.workspace_layout.addWidget(self.mixer_split, 0)
        self.workspace_layout.addWidget(self.mixer_panel, 0)

        outer.addWidget(self.workspace, 1)
        self.status = widgets.StatusBar(self.store)
        outer.addWidget(self.status)
        self.setCentralWidget(root)

        self._panels = {
            'channelRack': self.rack_panel,
            'pianoRoll': self.piano_panel,
            'playlist': self.playlist_panel,
            'mixer': self.mixer_panel,
        }

        self.rack_split.moved.connect(
            lambda dy: self.store.set_rack_height(self.store.rack_height + dy))
        self.playlist_split.moved.connect(
            lambda dy: self.store.set_playlist_height(self.store.playlist_height - dy))
        self.mixer_split.moved.connect(
            lambda dx: self._resize_mixer(dx))

        for panel_id, panel in self._panels.items():
            panel.collapse_requested.connect(
                lambda pid=panel_id: self.store.toggle_panel_collapsed(pid))
            panel.maximize_requested.connect(
                lambda pid=panel_id: self.store.toggle_panel_maximized(pid))
            panel.close_requested.connect(
                lambda pid=panel_id: self.store.close_panel(pid))
            panel.float_requested.connect(
                lambda pid=panel_id: self.store.toggle_panel_floating(pid))

    def _connect(self) -> None:
        self.store.panel_changed.connect(self._apply_layout)
        self.store.channel_note.connect(self._play_channel_note)
        self.store.open_plugin.connect(self._open_plugin_window)
        self.store.status_message.connect(self.status.set_message)
        self.store.selection_changed.connect(self._on_selection)

    def _resize_mixer(self, dx: int) -> None:
        self.store.mixer_width = max(220, min(640, self.store.mixer_width - dx))
        self.store.panel_changed.emit()

    def _on_selection(self, index: int) -> None:
        for i, row in enumerate(self.rack_panel._rows):
            theme.set_prop(row, 'selected', i == index)

    # -- panel layout -------------------------------------------------------
    def _floating_set(self) -> set[str]:
        return set(self._floaters)

    def _sync_floater(self, panel_id: str, panel: QWidget, state) -> None:
        if state.floating and panel_id not in self._floaters:
            if not state.open:
                state.floating = False
                return
            if panel_id in ('channelRack', 'pianoRoll', 'playlist'):
                self.center_layout.removeWidget(panel)
            else:
                self.workspace_layout.removeWidget(panel)
            window = FloatingWindow(panel_id)
            window.container.addWidget(panel)
            panel.floating = True
            window.resize(max(280, state.width), max(140, state.height))
            window.move(state.x, state.y)
            window.closed.connect(lambda pid=panel_id: self._floater_closed(pid))
            window.show()
            self._floaters[panel_id] = window
            if panel_id in ('channelRack', 'pianoRoll', 'playlist'):
                self._reorder_center()
        elif not state.floating and panel_id in self._floaters:
            window = self._floaters.pop(panel_id)
            window.container.removeWidget(panel)
            panel.floating = False
            if panel_id in ('channelRack', 'pianoRoll', 'playlist'):
                self._reorder_center()
            else:
                self.workspace_layout.insertWidget(3, panel)
            panel.show()
            window.hide()
            window.deleteLater()

    def _floater_closed(self, panel_id: str) -> None:
        state = self.store.panel(panel_id)
        state.floating = False
        self.store.panel_changed.emit()

    def _reorder_center(self) -> None:
        while self.center_layout.count():
            self.center_layout.takeAt(0)
        for widget in self.center_widgets:
            if isinstance(widget, widgets.Panel) and widget.floating:
                continue
            self.center_layout.addWidget(widget)

    def _apply_layout(self) -> None:
        panels = self.store.panels
        for panel_id, panel in self._panels.items():
            self._sync_floater(panel_id, panel, panels[panel_id])

        max_center = self.store.any_center_maximized()
        mixer_state = panels['mixer']
        mixer_max = mixer_state.maximized and mixer_state.open
        mixer_visible = mixer_state.open and not mixer_state.floating

        self.browser.setVisible(not mixer_max)
        self.center.setVisible(not mixer_max)

        for panel_id in ('channelRack', 'pianoRoll', 'playlist'):
            panel = self._panels[panel_id]
            state = panels[panel_id]
            visible = state.open and not state.floating
            if max_center:
                visible = visible and panel_id == max_center
            panel.setVisible(visible)
            panel.set_collapsed(state.collapsed)
            panel.set_maximized(state.maximized)
            if state.collapsed:
                panel.setMinimumHeight(32)
                panel.setMaximumHeight(32)
            else:
                panel.setMinimumHeight(0)
                panel.setMaximumHeight(16_777_215)

        rack_state = panels['channelRack']
        rack_visible = (rack_state.open and not rack_state.collapsed
                        and not rack_state.floating and not max_center)
        piano_state = panels['pianoRoll']
        piano_visible = (piano_state.open and not piano_state.collapsed
                         and not piano_state.floating and not max_center)
        playlist_state = panels['playlist']
        playlist_visible = (playlist_state.open and not playlist_state.floating
                            and not max_center)

        self.rack_split.setVisible(rack_visible and (piano_visible or playlist_visible))
        self.playlist_split.setVisible(piano_visible and playlist_visible)

        for index in range(self.center_layout.count()):
            self.center_layout.setStretch(index, 0)

        if max_center:
            index = self.center_layout.indexOf(self._panels[max_center])
            if index >= 0:
                self.center_layout.setStretch(index, 1)
        else:
            if piano_visible:
                index = self.center_layout.indexOf(self.piano_panel)
                if index >= 0:
                    self.center_layout.setStretch(index, 1)
                self.piano_panel.setMinimumHeight(120)
                self.piano_panel.setMaximumHeight(16_777_215)
            if playlist_visible:
                index = self.center_layout.indexOf(self.playlist_panel)
                if piano_visible:
                    self.playlist_panel.setMinimumHeight(self.store.playlist_height)
                    self.playlist_panel.setMaximumHeight(self.store.playlist_height)
                else:
                    if index >= 0:
                        self.center_layout.setStretch(index, 1)
                    self.playlist_panel.setMinimumHeight(0)
                    self.playlist_panel.setMaximumHeight(16_777_215)

        rack = self.rack_panel
        if (rack_state.open and not rack_state.collapsed
                and not rack_state.maximized and not rack_state.floating
                and not max_center):
            rack.setMinimumHeight(self.store.rack_height)
            rack.setMaximumHeight(self.store.rack_height)

        mixer = self.mixer_panel
        mixer.setVisible(mixer_visible)
        mixer.set_collapsed(mixer_state.collapsed)
        mixer.set_maximized(mixer_state.maximized)
        if mixer_state.collapsed:
            mixer.setMinimumHeight(32)
            mixer.setMaximumHeight(32)
        else:
            mixer.setMinimumHeight(0)
            mixer.setMaximumHeight(16_777_215)
        self.mixer_split.setVisible(
            mixer_visible and not mixer_max and not mixer_state.collapsed)
        if mixer_visible and not mixer_max and not mixer_state.collapsed:
            mixer.setMinimumWidth(self.store.mixer_width)
            mixer.setMaximumWidth(self.store.mixer_width)
        else:
            mixer.setMinimumWidth(0)
            mixer.setMaximumWidth(16_777_215)

        # workspace stretch: browser fixed, center flexible, mixer fixed
        self.workspace_layout.setStretch(self.workspace_layout.indexOf(self.browser), 0)
        center_index = self.workspace_layout.indexOf(self.center)
        mixer_index = self.workspace_layout.indexOf(self.mixer_panel)
        if mixer_index < 0:
            mixer_index = None
        if mixer_max:
            if center_index >= 0:
                self.workspace_layout.setStretch(center_index, 0)
            if mixer_index is not None:
                self.workspace_layout.setStretch(mixer_index, 1)
        else:
            if center_index >= 0:
                self.workspace_layout.setStretch(center_index, 1)
            if mixer_index is not None:
                self.workspace_layout.setStretch(mixer_index, 0)

    # -- audio / plugin hosts ----------------------------------------------
    def _play_channel_note(self, channel, label: str) -> None:
        if channel is None:
            return
        if channel.kind != 'plugin' or not channel.plugin_path:
            return
        midi = models.note_to_midi(label)
        runner = self._ensure_host(channel)
        if runner is not None and runner.conn is not None:
            runner.note_on(midi)
        else:
            self._pending_notes.setdefault(id(channel), []).append(midi)

    def _ensure_host(self, channel):
        if channel.host is not None:
            return channel.host
        if channel.kind != 'plugin' or not channel.plugin_path:
            return None
        plugin = library.PluginInfo(
            name=channel.name, path=channel.plugin_path, category='instrument')
        runner = host.HostRunner(plugin, self)
        channel.host = runner
        channel.status = 'loading…'
        runner.ready.connect(lambda c=channel, r=runner: self._on_host_ready(c, r))
        runner.failed.connect(lambda message, c=channel: self._on_host_failed(c, message))
        runner.exited.connect(lambda c=channel: self._on_host_exited(c))
        return runner

    def _on_host_ready(self, channel, runner) -> None:
        channel.status = 'live (editor open)'
        pending = self._pending_notes.pop(id(channel), [])
        for midi in pending:
            runner.note_on(midi)
        self.store.status_message.emit(f'{channel.name} is live — play the keyboard')

    def _on_host_failed(self, channel, message: str) -> None:
        channel.status = f'error: {message[:60]}'
        self.store.status_message.emit(f'{channel.name}: {message}')

    def _on_host_exited(self, channel) -> None:
        channel.host = None
        channel.status = 'closed'
        self.store.status_message.emit(f'{channel.name} host closed')

    def _open_plugin_window(self, channel) -> None:
        if channel is None or channel.kind != 'plugin':
            return
        self.store.status_message.emit(f'Opening {channel.name}…')
        self._ensure_host(channel)

    # -- keyboard -----------------------------------------------------------
    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        event_type = event.type()
        if event_type == QEvent.Type.ApplicationDeactivate:
            self._release_all_keys()
            return False
        focus = QApplication.focusWidget()
        typing = isinstance(focus, (QSpinBox, QLineEdit, QComboBox))
        if event_type == QEvent.Type.KeyPress:
            if event.isAutoRepeat():
                return False
            if event.key() == Qt.Key.Key_Space and not typing:
                self.store.toggle_play()
                return True
            if typing:
                return False
            if event.modifiers() & (Qt.KeyboardModifier.ControlModifier |
                                    Qt.KeyboardModifier.AltModifier |
                                    Qt.KeyboardModifier.MetaModifier):
                return False
            if not self.store.keyboard_piano:
                return False
            midi = keys.key_to_note(event.text())
            if midi is not None:
                label = keys.note_name(midi)
                if event.key() not in self._held_keys:
                    self._held_keys[event.key()] = label
                    self.store.press_label(label)
                return True
        elif event_type == QEvent.Type.KeyRelease:
            if event.isAutoRepeat():
                return False
            label = self._held_keys.pop(event.key(), None)
            if label is not None:
                self.store.release_label(label)
                return True
        return False

    def _release_all_keys(self) -> None:
        for label in list(self._held_keys.values()):
            self.store.release_label(label)
        self._held_keys.clear()

    # -- lifecycle ----------------------------------------------------------
    def closeEvent(self, event) -> None:  # noqa: N802
        for widget in self._floaters.values():
            widget.hide()
        for channel in self.store.channels:
            if channel.host is not None:
                channel.host.stop()
        for pattern in self.store.patterns:
            for channel in pattern.channels:
                if channel.host is not None:
                    channel.host.stop()
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName('FL Studio (Python)')
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
