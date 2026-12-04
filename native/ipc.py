"""Tiny newline-delimited JSON transport between the DAW UI and a plugin host.

The UI and each plugin host are separate processes (dawdreamer can only open a
plugin editor on the OS main thread, so every hosted plugin needs its own
process). They talk over a localhost TCP socket instead of streaming audio/UI.
"""

from __future__ import annotations

import json
import socket
import threading


class CommandServer:
    """Host side: listen on localhost and dispatch JSON commands to a handler."""

    def __init__(self, handler):
        self._handler = handler
        self._server: socket.socket | None = None
        self._conn: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self.port = 0
        self._closing = False
        self._write_lock = threading.Lock()

    def start(self) -> int:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        self._server = server
        self.port = server.getsockname()[1]
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self.port

    def _serve(self) -> None:
        assert self._server is not None
        try:
            conn, _addr = self._server.accept()
        except OSError:
            return
        self._conn = conn
        buffer = bytearray()
        try:
            while not self._closing:
                chunk = conn.recv(65536)
                if not chunk:
                    break
                buffer.extend(chunk)
                while b'\n' in buffer:
                    line, _, rest = buffer.partition(b'\n')
                    buffer = bytearray(rest)
                    if not line.strip():
                        continue
                    try:
                        message = json.loads(line.decode('utf-8'))
                    except (ValueError, UnicodeDecodeError):
                        continue
                    try:
                        self._handler(message)
                    except Exception:  # noqa: BLE001 - never kill the host
                        pass
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
            self._closing = True

    def send(self, message: dict) -> None:
        if self._conn is None:
            return
        payload = (json.dumps(message) + '\n').encode('utf-8')
        try:
            with self._write_lock:
                self._conn.sendall(payload)
        except OSError:
            self._closing = True

    def close(self) -> None:
        self._closing = True
        if self._conn is not None:
            try:
                self._conn.close()
            except OSError:
                pass
            self._conn = None
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
            self._server = None


class HostConnection:
    """UI side: connect to one host's command server and send commands."""

    def __init__(self, port: int, timeout: float = 10.0):
        self._sock = socket.create_connection(('127.0.0.1', port), timeout=timeout)
        self._sock.settimeout(None)
        self._lock = threading.Lock()

    def send(self, message: dict) -> None:
        payload = (json.dumps(message) + '\n').encode('utf-8')
        try:
            with self._lock:
                self._sock.sendall(payload)
        except OSError:
            pass

    def note_on(self, note: int, velocity: int = 100, duration: float = 0.8,
                delay: float = 0.0) -> None:
        self.send({
            'type': 'note_on',
            'note': int(note),
            'velocity': int(velocity),
            'duration': float(duration),
            'delay': float(delay),
        })

    def note_off(self, note: int) -> None:
        self.send({'type': 'note_off', 'note': int(note)})

    def clear_midi(self) -> None:
        self.send({'type': 'clear_midi'})

    def set_param(self, index: int, value: float) -> None:
        self.send({'type': 'param', 'index': int(index), 'value': float(value)})

    def quit(self) -> None:
        self.send({'type': 'quit'})

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass
