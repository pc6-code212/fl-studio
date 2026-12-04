"""Low-latency stereo ring buffer shared between a plugin host and the engine.

A plugin host renders into its own ring; the central audio engine mixes every
ring into a single sound-card stream. This is the same out-of-process audio
pattern used by real DAWs (one transport/output clock, plugins only produce
samples), instead of letting every plugin process open the output device.

Layout (little endian, page-aligned shared memory):

    offset 0   uint64 write_frame (monotonic, producer owned)
    offset 8   uint64 read_frame  (monotonic, consumer owned)
    offset 16  float32 stereo frames, capacity * 2 samples

Single-producer/single-consumer: the producer writes samples, then publishes
``write_frame``; the consumer reads ``write_frame``, copies samples, then
publishes ``read_frame``. Aligned 64-bit loads/stores are atomic on x64 and
the producer/consumer order is preserved, so no lock is needed.
"""

from __future__ import annotations

import ctypes
from multiprocessing import shared_memory

import numpy as np

HEADER_BYTES = 16
DEFAULT_CAPACITY = 65536  # frames (~1.5 s at 44.1 kHz)


class AudioRing:
    def __init__(self, name: str | None = None, capacity: int = DEFAULT_CAPACITY,
                 create: bool = False):
        self.capacity = int(capacity)
        size = HEADER_BYTES + self.capacity * 2 * np.dtype(np.float32).itemsize
        self._shm = shared_memory.SharedMemory(
            name=name, create=create, size=size, track=False)
        self.name = self._shm.name
        self._positions = (ctypes.c_uint64 * 2).from_buffer(self._shm.buf, 0)
        data = np.frombuffer(
            self._shm.buf, dtype=np.float32,
            count=self.capacity * 2, offset=HEADER_BYTES)
        self._frames = data.reshape(self.capacity, 2)

    # -- indices ------------------------------------------------------------
    @property
    def write_frame(self) -> int:
        return int(self._positions[0])

    @property
    def read_frame(self) -> int:
        return int(self._positions[1])

    def available(self) -> int:
        return max(0, self.write_frame - self.read_frame)

    def free(self) -> int:
        return max(0, self.capacity - self.available())

    def reset(self) -> None:
        self._positions[0] = 0
        self._positions[1] = 0

    # -- producer -----------------------------------------------------------
    def write(self, frames: np.ndarray) -> int:
        block = np.asarray(frames, dtype=np.float32)
        if block.ndim != 2 or block.shape[1] != 2:
            raise ValueError('audio blocks must be shaped (frames, 2)')
        count = min(len(block), self.free())
        if count <= 0:
            return 0
        write = self.write_frame
        start = write % self.capacity
        first = min(count, self.capacity - start)
        self._frames[start:start + first] = block[:first]
        rest = count - first
        if rest:
            self._frames[:rest] = block[first:count]
        self._positions[0] = write + count
        return count

    # -- consumer -----------------------------------------------------------
    def read(self, frames: int) -> np.ndarray:
        count = min(int(frames), self.available())
        if count <= 0:
            return np.empty((0, 2), dtype=np.float32)
        read = self.read_frame
        start = read % self.capacity
        first = min(count, self.capacity - start)
        out = np.empty((count, 2), dtype=np.float32)
        out[:first] = self._frames[start:start + first]
        rest = count - first
        if rest:
            out[first:] = self._frames[:rest]
        self._positions[1] = read + count
        return out

    def skip(self, frames: int) -> int:
        count = min(max(0, int(frames)), self.available())
        if count:
            self._positions[1] = self.read_frame + count
        return count

    # -- lifecycle ----------------------------------------------------------
    def close(self, unlink: bool = False) -> None:
        # numpy/ctypes views keep the mmap exported; drop them before closing.
        self._frames = None
        self._positions = None
        try:
            self._shm.close()
        except Exception:  # noqa: BLE001
            pass
        if unlink:
            try:
                self._shm.unlink()
            except Exception:  # noqa: BLE001
                pass
