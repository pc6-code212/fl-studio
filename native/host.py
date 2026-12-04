"""Wrapper around one ``plugin_host.py`` child process."""

from __future__ import annotations

import os
import sys

from PySide6.QtCore import QObject, QProcess, Signal

import ipc
import library

HERE = os.path.dirname(os.path.abspath(__file__))
HOST_SCRIPT = os.path.join(HERE, 'plugin_host.py')
NOTE_GATE = 1.2


class HostRunner(QObject):
    ready = Signal()
    editor_ready = Signal(int, int, int)
    failed = Signal(str)
    exited = Signal()

    def __init__(self, plugin: library.PluginInfo, parent=None):
        super().__init__(parent)
        self.plugin = plugin
        self.conn: ipc.HostConnection | None = None
        self._buffer = ''
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._proc.readyReadStandardOutput.connect(self._on_output)
        self._proc.finished.connect(self._on_finished)
        self._proc.start(sys.executable, [
            HOST_SCRIPT,
            '--plugin', plugin.path,
            '--role', plugin.role,
        ])

    def _on_output(self) -> None:
        data = bytes(self._proc.readAllStandardOutput()).decode('utf-8', 'replace')
        self._buffer += data
        while '\n' in self._buffer:
            line, self._buffer = self._buffer.split('\n', 1)
            line = line.strip()
            if not line:
                continue
            if line.startswith('READY '):
                try:
                    port = int(line.split()[1])
                    self.conn = ipc.HostConnection(port)
                except Exception as exc:  # noqa: BLE001
                    self.failed.emit(str(exc))
                    continue
                self.ready.emit()
            elif line.startswith('EDITOR '):
                try:
                    _, hwnd, width, height = line.split()
                    self.editor_ready.emit(int(hwnd), int(width), int(height))
                except ValueError:
                    continue
            elif line.startswith('ERROR '):
                self.failed.emit(line[len('ERROR '):])

    def _on_finished(self, *_args) -> None:
        self.conn = None
        self.exited.emit()

    def note_on(self, note: int, velocity: int = 100,
                duration: float = NOTE_GATE, delay: float = 0.0) -> None:
        if self.conn is not None:
            self.conn.note_on(note, velocity, duration, delay)

    def note_off(self, note: int) -> None:
        if self.conn is not None:
            self.conn.note_off(note)

    def clear_midi(self) -> None:
        if self.conn is not None:
            self.conn.clear_midi()

    def stop(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:  # noqa: BLE001
                pass
            self.conn = None
        if self._proc.state() != QProcess.ProcessState.NotRunning:
            self._proc.terminate()
            if not self._proc.waitForFinished(1500):
                self._proc.kill()
