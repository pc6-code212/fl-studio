"""Render native plugin sound on the server.

Browsers cannot host VST binaries, so plugin notes are rendered here (through
``dawdreamer``) and streamed to the client as WAV. Renders are cached by plugin
path + note + duration so the same note is only generated once.
"""

import hashlib
import io
import os
import subprocess
import sys
import threading
import wave

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, '.render_cache')
SAMPLE_RATE = 44100
BLOCK_SIZE = 512
PLUGIN_EXTENSIONS = ('.dll', '.vst3', '.vst', '.so')

_lock = threading.Lock()
_cached_python = None
_cached_available = None


class HostUnavailable(RuntimeError):
    """Raised when no VST host is installed on the machine."""


def _interpreter_candidates():
    """Interpreters that might be able to import dawdreamer, best first."""
    yield sys.executable
    if sys.platform.startswith('win'):
        yield os.path.join(BASE_DIR, 'venv313', 'Scripts', 'python.exe')
    else:
        yield os.path.join(BASE_DIR, 'venv313', 'bin', 'python')


def _can_host(python_exe):
    try:
        probe = subprocess.run(
            [python_exe, '-c', 'import dawdreamer'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
        )
        return probe.returncode == 0
    except Exception:
        return False


def _resolve_vst_python():
    global _cached_python, _cached_available
    if _cached_available is not None:
        return
    seen = set()
    for exe in _interpreter_candidates():
        if not exe or exe in seen:
            continue
        seen.add(exe)
        if os.path.isfile(exe) and _can_host(exe):
            _cached_python = exe
            _cached_available = True
            return
    _cached_python = sys.executable
    _cached_available = False


def vst_python():
    """Path to the interpreter that can host plugins (venv313 if needed)."""
    _resolve_vst_python()
    return _cached_python


def host_name():
    """Return the name of the available host, or ``None``."""
    return 'dawdreamer' if host_available() else None


def host_available():
    _resolve_vst_python()
    return bool(_cached_available)


_PE_MACHINES = {0x8664: 'x64', 0x14C: 'x86'}


def plugin_arch(path):
    """Best-effort PE bitness: ``'x64'``, ``'x86'`` or ``None`` if unknown."""
    try:
        with open(path, 'rb') as handle:
            if handle.read(2) != b'MZ':
                return None
            handle.seek(0x3C)
            offset = handle.read(4)
            if len(offset) < 4:
                return None
            handle.seek(int.from_bytes(offset, 'little'))
            if handle.read(4) != b'PE\x00\x00':
                return None
            machine = int.from_bytes(handle.read(2), 'little')
    except OSError:
        return None
    return _PE_MACHINES.get(machine)


def resolve_plugin_path(rel_path):
    """Resolve a library-relative plugin path inside BASE_DIR (or None)."""
    if not rel_path:
        return None
    normalised = rel_path.replace('\\', os.sep).replace('/', os.sep)
    candidate = os.path.abspath(os.path.join(BASE_DIR, normalised))
    root = os.path.abspath(BASE_DIR)
    if os.path.commonpath([root, candidate]) != root:
        return None
    if not candidate.lower().endswith(PLUGIN_EXTENSIONS):
        return None
    return candidate


def _cache_key(plugin_path, note, duration, velocity, sample_rate):
    try:
        stamp = os.path.getmtime(plugin_path)
    except OSError:
        stamp = 0
    raw = f'{plugin_path}|{note}|{duration}|{velocity}|{sample_rate}|{stamp}'
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()


def _render_dawdreamer(plugin_path, note, duration, velocity, sample_rate):
    import numpy as np
    import dawdreamer as daw

    engine = daw.RenderEngine(sample_rate, BLOCK_SIZE)
    plugin = engine.make_plugin_processor('plugin', plugin_path)
    if not hasattr(plugin, 'add_midi_note'):
        raise RuntimeError('Plugin does not accept MIDI notes (is it an effect?)')
    plugin.add_midi_note(int(note), int(velocity), 0.0, float(duration))
    engine.load_graph([(plugin, [])])
    tail = 1.5
    engine.render(float(duration) + tail)
    audio = np.asarray(engine.get_audio())
    return audio, sample_rate


def _to_wav(audio, sample_rate):
    import numpy as np

    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    if arr.shape[0] > arr.shape[1]:
        arr = arr.T
    peak = float(np.max(np.abs(arr))) if arr.size else 0.0
    if peak > 0.99:
        arr = arr * (0.99 / peak)
    frames = np.clip(arr, -1.0, 1.0).T
    pcm = (frames * 32767.0).astype('<i2')

    buffer = io.BytesIO()
    with wave.open(buffer, 'wb') as handle:
        handle.setnchannels(arr.shape[0])
        handle.setsampwidth(2)
        handle.setframerate(int(sample_rate))
        handle.writeframes(pcm.tobytes())
    return buffer.getvalue()


def render_plugin_note(plugin_path, note, duration=1.0, velocity=100,
                       sample_rate=SAMPLE_RATE):
    """Render one note and return the cached WAV file path."""
    host = host_name()
    if host is None:
        raise HostUnavailable(
            'No VST host installed. Run: pip install dawdreamer'
        )
    if not os.path.isfile(plugin_path):
        raise FileNotFoundError(plugin_path)

    key = _cache_key(plugin_path, note, duration, velocity, sample_rate)
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, key + '.wav')
    if os.path.exists(cache_file):
        return cache_file

    if host == 'dawdreamer':
        audio, rate = _render_dawdreamer(
            plugin_path, note, duration, velocity, sample_rate
        )
    else:  # pragma: no cover - defensive
        raise HostUnavailable(f'Unsupported VST host: {host}')

    wav_bytes = _to_wav(audio, rate)
    with _lock:
        with open(cache_file, 'wb') as handle:
            handle.write(wav_bytes)
    return cache_file
