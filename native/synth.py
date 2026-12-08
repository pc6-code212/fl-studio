"""Polyphonic built-in instrument for channels that are not VST plugins.

The central audio engine pulls blocks from :meth:`InternalSynth.render` and
mixes them with the plugin rings, so stock channel-rack sounds (Kick, Hat,
808, Lead, Pad, …) play through the same single output stream.
"""

from __future__ import annotations

import math
import threading

import numpy as np

SAMPLE_RATE = 48000


def _midi_freq(note: int) -> float:
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


class _Voice:
    def __init__(self, start: float, duration: float, midi: int,
                 name: str, gain: float, pan: float):
        self.start = start
        self.duration = max(0.05, duration)
        self.midi = midi
        self.name = name.lower()
        self.gain = max(0.0, min(1.0, gain))
        self.pan = max(0.0, min(1.0, pan))


class InternalSynth:
    def __init__(self):
        self._voices: list[_Voice] = []
        self._lock = threading.Lock()
        self._render_time = 0.0
        self._rng = np.random.default_rng()

    # -- playback -----------------------------------------------------------
    def note_on(self, midi: int, duration: float = 0.5, delay: float = 0.0,
                name: str = '', volume: int = 78, pan: int = 50,
                master: int = 82) -> None:
        gain = (max(0, min(100, volume)) / 100.0) ** 2
        stereo = max(0, min(100, pan)) / 100.0
        with self._lock:
            self._voices.append(_Voice(
                start=self._render_time + max(0.0, delay),
                duration=duration,
                midi=int(midi) & 0x7F,
                name=name,
                gain=gain,
                pan=stereo,
            ))

    def panic(self) -> None:
        with self._lock:
            self._voices.clear()

    # -- rendering ----------------------------------------------------------
    def render(self, frames: int) -> np.ndarray:
        with self._lock:
            start = self._render_time
            self._render_time += frames / SAMPLE_RATE
            voices = list(self._voices)
            self._voices = [voice for voice in voices
                            if start < voice.start + voice.duration + 0.05]

        t = start + np.arange(frames, dtype=np.float64) / SAMPLE_RATE
        left = np.zeros(frames, dtype=np.float64)
        right = np.zeros(frames, dtype=np.float64)
        for voice in voices:
            self._mix_voice(voice, t, left, right)
        out = np.stack([left, right], axis=1).astype(np.float32)
        return np.clip(out, -1.0, 1.0)

    def _mix_voice(self, voice: _Voice, t: np.ndarray,
                   left: np.ndarray, right: np.ndarray) -> None:
        local = t - voice.start
        active = (local >= 0.0) & (local < voice.duration)
        if not active.any():
            return
        local = local[active]
        base = _midi_freq(voice.midi)
        name = voice.name

        if 'kick' in name or (voice.midi <= 40 and 'bass' not in name):
            freq = 52.0 + 95.0 * np.exp(-local * 26.0)
            wave = np.sin(2.0 * np.pi * np.cumsum(freq) / SAMPLE_RATE)
            env = np.exp(-local * 15.0)
        elif any(word in name for word in ('hat', 'clap', 'snare', 'perc')):
            wave = self._noise(local)
            env = np.exp(-local * 55.0)
        elif 'pad' in name:
            wave = (self._saw(base * 0.997, local)
                    + self._saw(base * 1.003, local)) * 0.5
            env = self._adsr(local, voice.duration, attack=0.18)
        elif 'lead' in name or 'sax' in name:
            wave = self._saw(base, local) * 0.7 + np.sin(
                2.0 * np.pi * base * local) * 0.3
            env = self._adsr(local, voice.duration, attack=0.01)
        else:
            wave = self._saw(base, local) * 0.6 + np.sin(
                2.0 * np.pi * base * local) * 0.4
            env = self._adsr(local, voice.duration, attack=0.01)

        signal = wave * env * voice.gain
        pan = voice.pan
        left[active] += signal * math.sqrt(1.0 - pan)
        right[active] += signal * math.sqrt(pan)

    @staticmethod
    def _saw(freq: float, local: np.ndarray) -> np.ndarray:
        cycles = freq * local
        return 2.0 * (cycles - np.floor(cycles + 0.5))

    def _noise(self, local: np.ndarray) -> np.ndarray:
        return self._rng.uniform(-1.0, 1.0, size=len(local))

    @staticmethod
    def _adsr(local: np.ndarray, duration: float,
              attack: float = 0.01) -> np.ndarray:
        attack_env = np.clip(local / max(0.001, attack), 0.0, 1.0)
        release = np.clip((duration - local) / 0.08, 0.0, 1.0)
        return attack_env * release
