"""Render native plugin sound on the server.

Browsers cannot host VST binaries, so plugin notes are rendered here (through
``dawdreamer``) and streamed to the client as WAV. Renders are cached by plugin
path + note + duration so the same note is only generated once.
"""

import hashlib
import io
import os
import threading
import wave

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_DIR = os.path.join(BASE_DIR, '.render_cache')
SAMPLE_RATE = 44100
BLOCK_SIZE = 512
PLUGIN_EXTENSIONS = ('.dll', '.vst3', '.vst', '.so')

_lock = threading.Lock()
_cached_host = None
_host_checked = False


class HostUnavailable(RuntimeError):
    """Raised when no VST host is installed on the machine."""


def host_name():
    """Return the name of the available host, or ``None``."""
    global _cached_host, _host_checked
    if not _host_checked:
        try:
            import dawdreamer  # noqa: F401

            _cached_host = 'dawdreamer'
        except Exception:
            _cached_host = None
        _host_checked = True
    return _cached_host


def host_available():
    return host_name() is not None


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
