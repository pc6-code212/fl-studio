"""Real sound-card output for a plugin host.

A render thread (see ``plugin_host.py``) keeps a small queue of rendered stereo
blocks filled; PortAudio drains that queue in its callback. No WebSocket, no
browser — the audio goes straight to the selected output device.
"""

from __future__ import annotations

import collections
import ctypes
import sys
import threading

import numpy as np

try:  # sounddevice is only needed by the host processes
    import sounddevice as sd
except Exception:  # pragma: no cover - keeps the UI importable without it
    sd = None

if sys.platform.startswith('win'):
    # Default Windows timer granularity is ~15.6 ms, so tiny render-loop sleeps
    # would stall in bursts and starve the shared audio rings. 1 ms keeps the
    # producer/consumer loops ticking smoothly.
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:  # noqa: BLE001
        pass


def pick_low_latency_device(hostapis) -> int | None:
    """Return the WASAPI default output device, or None if unavailable.

    PortAudio's default device on Windows is the MME mapper (~90-180 ms of
    latency), which makes keyboard playing feel delayed. WASAPI's default
    output is ~3 ms, so prefer it when present.
    """
    for api in hostapis:
        if 'WASAPI' in str(api.get('name', '')):
            device = api.get('default_output_device', -1)
            if device is not None and int(device) >= 0:
                return int(device)
    return None


class AudioOutput:
    def __init__(self, samplerate: int = 48000, channels: int = 2,
                 blocksize: int = 512, device=None):
        self.samplerate = samplerate
        self.channels = channels
        self.blocksize = blocksize
        if device is None and sd is not None:
            try:
                device = pick_low_latency_device(sd.query_hostapis())
            except Exception:  # noqa: BLE001
                device = None
        self.device = device
        self._queue: collections.deque[np.ndarray] = collections.deque()
        self._lock = threading.Lock()
        self._stream = None
        self._max_frames = samplerate * 2
        self.underruns = 0

    def start(self) -> None:
        if sd is None:
            raise RuntimeError('sounddevice is not installed')
        try:
            self._stream = sd.OutputStream(
                samplerate=self.samplerate,
                channels=self.channels,
                dtype='float32',
                blocksize=self.blocksize,
                latency='low',
                device=self.device,
                callback=self._callback,
            )
            self._stream.start()
        except Exception:
            # Fall back to the system default device if the low-latency one
            # cannot be opened (e.g. WASAPI exclusive device in use).
            self._stream = sd.OutputStream(
                samplerate=self.samplerate,
                channels=self.channels,
                dtype='float32',
                blocksize=self.blocksize,
                callback=self._callback,
            )
            self._stream.start()

    def push(self, frames: np.ndarray) -> None:
        """Queue a stereo block shaped ``(frames, channels)`` as float32."""
        if frames is None or len(frames) == 0:
            return
        block = np.ascontiguousarray(frames, dtype=np.float32)
        if block.ndim == 1:
            block = np.stack([block, block], axis=1)
        with self._lock:
            self._queue.append(block)
            total = sum(len(item) for item in self._queue)
            while total > self._max_frames and len(self._queue) > 1:
                total -= len(self._queue.popleft())

    def _callback(self, outdata, frame_count, time_info, status) -> None:  # noqa: ANN001
        filled = 0
        with self._lock:
            while filled < frame_count and self._queue:
                chunk = self._queue[0]
                take = min(frame_count - filled, len(chunk))
                outdata[filled:filled + take] = chunk[:take]
                filled += take
                if take >= len(chunk):
                    self._queue.popleft()
                else:
                    self._queue[0] = chunk[take:]
        if filled < frame_count:
            outdata[filled:] = 0.0
            self.underruns += 1

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:  # noqa: BLE001
                pass
            self._stream = None
