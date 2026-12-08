"""Central audio engine: one output stream, all plugins played as samples.

Plugin hosts no longer open the sound card. Each one renders into a shared
:class:`audio_bridge.AudioRing`; this engine mixes every ring plus the built-in
synth, applies channel volume/pan and master volume, and drives the single
PortAudio stream. Transport/notes use one clock, which is the standard DAW
architecture and removes the drift/contention of several output streams.
"""

from __future__ import annotations

import math
import threading
import time

import numpy as np

import audio_bridge
import audio_out
import synth

SAMPLE_RATE = 48000
OUTPUT_BLOCK = 256
RENDER_LEAD = 0.010
MAX_LATENCY = 0.035
MAX_CATCHUP = 0.05


class _Source:
    def __init__(self, ring: audio_bridge.AudioRing, owned: bool = False):
        self.ring = ring
        self.owned = owned
        self.gain = 1.0
        self.pan = 0.5
        self.starved = 0


class AudioEngine:
    def __init__(self):
        self.synth = synth.InternalSynth()
        self._output: audio_out.AudioOutput | None = None
        self._sources: dict[object, _Source] = {}
        self._lock = threading.RLock()
        self._running = False
        self._thread: threading.Thread | None = None
        self._master = 0.82
        self._rendered = 0.0

    # -- lifecycle ----------------------------------------------------------
    def ensure_started(self) -> bool:
        with self._lock:
            if self._running:
                return True
            if self._output is None:
                try:
                    output = audio_out.AudioOutput(SAMPLE_RATE, 2, OUTPUT_BLOCK)
                    output.start()
                except Exception:  # noqa: BLE001
                    return False
                self._output = output
            self._rendered = 0.0
            self._running = True
            self._thread = threading.Thread(target=self._render_loop, daemon=True)
            self._thread.start()
            return True

    def stop(self) -> None:
        self._running = False
        thread = self._thread
        if thread is not None:
            thread.join(timeout=0.5)
        self._thread = None
        with self._lock:
            for source in self._sources.values():
                source.ring.close(unlink=source.owned)
            self._sources.clear()
            self.synth.panic()
        if self._output is not None:
            self._output.stop()
            self._output = None

    # -- plugin sources -----------------------------------------------------
    def add_source(self, key: object, ring: audio_bridge.AudioRing,
                   owned: bool = False) -> None:
        with self._lock:
            old = self._sources.pop(key, None)
            if old is not None:
                old.ring.close(unlink=old.owned)
            self._sources[key] = _Source(ring, owned=owned)
        self.ensure_started()

    def create_source(self, key: object,
                      capacity: int = audio_bridge.DEFAULT_CAPACITY):
        ring = audio_bridge.AudioRing(create=True, capacity=capacity)
        self.add_source(key, ring, owned=True)
        return ring.name, ring.capacity

    def remove_source(self, key: object, unlink: bool | None = None) -> None:
        with self._lock:
            source = self._sources.pop(key, None)
            if source is not None:
                source.ring.close(
                    unlink=source.owned if unlink is None else unlink)

    def set_source_mix(self, key: object, volume: int, pan: int) -> None:
        with self._lock:
            source = self._sources.get(key)
            if source is None:
                return
            source.gain = (max(0, min(100, int(volume))) / 100.0) ** 2
            source.pan = max(0, min(100, int(pan))) / 100.0

    def set_master(self, volume: int) -> None:
        with self._lock:
            self._master = max(0, min(100, int(volume))) / 100.0

    # -- notes --------------------------------------------------------------
    def note_on(self, midi: int, duration: float, delay: float, name: str,
                volume: int, pan: int) -> None:
        self.synth.note_on(midi, duration, delay, name, volume, pan)
        self.ensure_started()

    def panic(self) -> None:
        self.synth.panic()
        with self._lock:
            for source in self._sources.values():
                source.ring.skip(source.ring.available())

    def stats(self) -> dict:
        with self._lock:
            backlogs = [source.ring.available()
                        for source in self._sources.values()]
            starved = sum(source.starved for source in self._sources.values())
            output = self._output
            return {
                'running': self._running,
                'underruns': output.underruns if output is not None else -1,
                'sources': len(self._sources),
                'backlog_max': max(backlogs, default=0),
                'backlog_total': sum(backlogs),
                'starved': starved,
            }

    # -- rendering ----------------------------------------------------------
    def _render_loop(self) -> None:
        started = time.monotonic()
        while self._running:
            elapsed = time.monotonic() - started
            goal = min(elapsed + RENDER_LEAD, self._rendered + MAX_CATCHUP)
            while self._running and self._rendered < goal:
                remaining = max(1, int((goal - self._rendered) * SAMPLE_RATE))
                frames = min(OUTPUT_BLOCK, remaining)
                block = self._render(frames)
                if self._output is not None:
                    self._output.push(block)
                self._rendered += frames / SAMPLE_RATE
            if self._rendered >= goal:
                time.sleep(0.001)

    def _render(self, frames: int) -> np.ndarray:
        with self._lock:
            mix = self.synth.render(frames).astype(np.float64)
            limit = int(MAX_LATENCY * SAMPLE_RATE)
            for source in self._sources.values():
                ring = source.ring
                backlog = ring.available()
                if backlog > limit:
                    ring.skip(backlog - limit)
                data = ring.read(frames)
                if not len(data):
                    source.starved += 1
                    continue
                count = len(data)
                pan = source.pan
                left_gain = source.gain * math.sqrt(1.0 - pan)
                right_gain = source.gain * math.sqrt(pan)
                mix[:count, 0] += data[:, 0] * left_gain
                mix[:count, 1] += data[:, 1] * right_gain
            mix *= self._master
        return np.clip(mix, -1.0, 1.0).astype(np.float32)
