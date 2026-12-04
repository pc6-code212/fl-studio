"""UI-side client for the out-of-process audio engine.

The engine owns the only sound-card stream. The UI creates a shared ring for
each plugin, tells the engine to attach it, and sends transport/note commands
over the same localhost JSON protocol used by plugin hosts. Keeping the audio
thread out of the Qt process keeps the plugin editors responsive.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading

import audio_bridge
import ipc

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE_SCRIPT = os.path.join(HERE, 'engine_process.py')
_NATIVE_PY = os.path.join(HERE, 'venv313', 'Scripts', 'python.exe')
PYTHON_EXE = _NATIVE_PY if os.path.isfile(_NATIVE_PY) else sys.executable


class AudioEngineClient:
    def __init__(self):
        self._proc: subprocess.Popen | None = None
        self._conn: ipc.HostConnection | None = None
        self._rings: dict[object, audio_bridge.AudioRing] = {}
        self._ready = threading.Event()
        self._port: int | None = None
        self._log: list[str] = []
        self._lock = threading.Lock()
        self._master = 82

    # -- process ------------------------------------------------------------
    def ensure_started(self) -> bool:
        with self._lock:
            if self._conn is not None:
                return True
            if self._proc is not None and self._proc.poll() is not None:
                self._proc = None
                self._conn = None
            self._ready.clear()
            self._port = None
            self._log.clear()
            try:
                self._proc = subprocess.Popen(
                    [PYTHON_EXE, ENGINE_SCRIPT],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    creationflags=0x08000000 if sys.platform.startswith('win') else 0,
                )
            except Exception:  # noqa: BLE001
                self._proc = None
                return False
            threading.Thread(target=self._read_log, daemon=True).start()
        if not self._ready.wait(8.0):
            self.stop()
            return False
        try:
            conn = ipc.HostConnection(self._port or 0)
        except Exception:  # noqa: BLE001
            self.stop()
            return False
        with self._lock:
            self._conn = conn
        self.set_master(self._master)
        return True

    def _read_log(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            return
        try:
            for raw in proc.stdout:
                line = raw.strip()
                if not line:
                    continue
                self._log.append(line)
                del self._log[:-30]
                if line.startswith('READY '):
                    try:
                        self._port = int(line.split()[1])
                    except (ValueError, IndexError):
                        continue
                    self._ready.set()
        except Exception:  # noqa: BLE001
            pass

    # -- sources ------------------------------------------------------------
    def create_source(self, key: object,
                      capacity: int = audio_bridge.DEFAULT_CAPACITY):
        if not self.ensure_started():
            return None, 0
        ring = audio_bridge.AudioRing(create=True, capacity=capacity)
        with self._lock:
            old = self._rings.pop(key, None)
            if old is not None:
                old.close(unlink=True)
            self._rings[key] = ring
            conn = self._conn
        if conn is not None:
            conn.send({
                'type': 'attach',
                'key': key,
                'name': ring.name,
                'capacity': ring.capacity,
            })
        return ring.name, ring.capacity

    def remove_source(self, key: object) -> None:
        with self._lock:
            ring = self._rings.pop(key, None)
            conn = self._conn
        if conn is not None:
            conn.send({'type': 'detach', 'key': key})
        if ring is not None:
            ring.close(unlink=True)

    def set_source_mix(self, key: object, volume: int, pan: int) -> None:
        conn = self._conn
        if conn is not None:
            conn.send({'type': 'mix', 'key': key,
                       'volume': int(volume), 'pan': int(pan)})

    def set_master(self, volume: int) -> None:
        self._master = max(0, min(100, int(volume)))
        conn = self._conn
        if conn is not None:
            conn.send({'type': 'master', 'volume': self._master})

    # -- notes --------------------------------------------------------------
    def note_on(self, midi: int, duration: float, delay: float, name: str,
                volume: int, pan: int) -> None:
        if not self.ensure_started():
            return
        conn = self._conn
        if conn is not None:
            conn.send({
                'type': 'note_on',
                'note': int(midi),
                'duration': float(duration),
                'delay': float(delay),
                'name': name,
                'volume': int(volume),
                'pan': int(pan),
            })

    def panic(self) -> None:
        with self._lock:
            for ring in self._rings.values():
                ring.skip(ring.available())
            conn = self._conn
        if conn is not None:
            conn.send({'type': 'panic'})

    # -- lifecycle ----------------------------------------------------------
    def stop(self) -> None:
        with self._lock:
            conn = self._conn
            self._conn = None
            proc = self._proc
            self._proc = None
            for ring in self._rings.values():
                ring.close(unlink=True)
            self._rings.clear()
        if conn is not None:
            try:
                conn.send({'type': 'quit'})
                conn.close()
            except Exception:  # noqa: BLE001
                pass
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:  # noqa: BLE001
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
