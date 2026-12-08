"""Native plugin host process.

Owns exactly one VST (dawdreamer), shows its real editor on the OS main thread,
renders audio in a background thread and sends it straight to the sound card.
A localhost JSON socket accepts note/parameter commands from the DAW window.

Run:
    python plugin_host.py --plugin <path> --role instrument|effect
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time

import numpy as np

# Keep imports local to the host: the UI process never loads dawdreamer.
import dawdreamer as daw

import audio_bridge
import audio_out
import embed
import ipc

SAMPLE_RATE = 48000
ENGINE_BLOCK = 256
RENDER_BLOCK = ENGINE_BLOCK / SAMPLE_RATE  # dawdreamer renders whole blocks
RENDER_LEAD = 0.012       # how far ahead of the sound card we render
MAX_CATCHUP = 0.08        # never render a giant burst after a stall
# dawdreamer's render() always regenerates the timeline from time 0, so every
# call costs O(timeline length). Rendering one block at a time made playback get
# slower the longer it ran; instead render ahead in chunks and stream from cache.
RENDER_CHUNK = 0.5        # seconds of timeline to regenerate per render() call
FAULT_LOG_INTERVAL = 0.5  # throttle repeated render-fault messages


class HostState:
    def __init__(self, engine, plugin, output: audio_out.AudioOutput | None,
                 role: str, ring: audio_bridge.AudioRing | None = None):
        self.engine = engine
        self.plugin = plugin
        self.output = output
        self.ring = ring
        self.role = role
        self.lock = threading.Lock()
        self.render_time = 0.0
        # Absolute end (seconds) of the last note still to be rendered. While
        # the timeline is shorter than this, notes are still sounding; once we
        # pass it the timeline can be rewound so every note starts near 0.
        self._active_until = 0.0
        # Samples of the current render that have already been written out.
        self._previous = 0
        # Cached audio for the current timeline (regenerated in chunks because
        # render() cannot render incrementally).
        self._cache = None
        self._cache_until = 0.0
        self._last_fault = 0.0
        self.running = True
        self.editor_hwnd = 0
        self._server: ipc.CommandServer | None = None

    def attach_server(self, server: ipc.CommandServer) -> None:
        self._server = server

    # -- commands from the UI ------------------------------------------------
    def handle(self, message: dict) -> None:
        kind = message.get('type')
        if kind == 'note_on':
            note = int(message.get('note', 60)) & 0x7F
            velocity = max(1, min(127, int(message.get('velocity', 100))))
            duration = max(0.05, min(16.0, float(message.get('duration', 0.8))))
            delay = max(0.0, min(4.0, float(message.get('delay', 0.0))))
            with self.lock:
                # Rewind the timeline when nothing is sounding so a new note
                # starts near 0. Otherwise a long session would force every
                # render() to re-emit an ever-growing history (dawdreamer always
                # renders from time 0) and the host would fall further behind.
                now = self.render_time
                if now >= self._active_until:
                    try:
                        self.plugin.clear_midi()
                    except Exception:  # noqa: BLE001
                        pass
                    self.render_time = 0.0
                    self._previous = 0
                    self._active_until = 0.0
                    self._cache = None
                    self._cache_until = 0.0
                    now = 0.0
                else:
                    # A new note changes the timeline, so the cached tail is no
                    # longer valid; the next pass regenerates it.
                    self._cache = None
                    self._cache_until = 0.0
                start = now + delay
                self.plugin.add_midi_note(note, velocity, start, duration)
                self._active_until = max(self._active_until, start + duration)
        elif kind == 'clear_midi':
            with self.lock:
                try:
                    self.plugin.clear_midi()
                except Exception:  # noqa: BLE001
                    pass
                self._active_until = self.render_time
                self._cache = None
                self._cache_until = 0.0
        elif kind == 'param':
            index = int(message.get('index', -1))
            value = float(message.get('value', 0.0))
            with self.lock:
                try:
                    self.plugin.set_parameter(index, value)
                except Exception:  # noqa: BLE001
                    pass
                # The parameter only affects audio produced by the next render,
                # so drop the cached tail instead of streaming stale samples.
                self._cache = None
                self._cache_until = 0.0
        elif kind == 'quit':
            self.running = False
            if self.editor_hwnd and embed.is_valid(self.editor_hwnd):
                # Break JUCE's modal editor loop from the message thread so the
                # process shuts down cleanly instead of being killed mid-teardown.
                embed.close_window(self.editor_hwnd)
            if self._server is not None:
                self._server.close()
        # note_off cannot shorten an already-rendered dawdreamer note; notes are
        # voiced with a short fixed gate instead.

    # -- audio ---------------------------------------------------------------
    def _render_pass(self):
        """Return the next block of audio for the current timeline.

        dawdreamer's ``render(duration)`` always starts again from time 0 and
        ``get_audio()`` returns that whole render. Regenerating the whole
        timeline for every 256-sample block made playback progressively slower,
        so we regenerate ahead in ``RENDER_CHUNK`` steps and stream the cached
        samples between renders.
        """
        with self.lock:
            block_end = self.render_time + RENDER_BLOCK
            # Render up to the next block, and a little further so subsequent
            # blocks can be served from cache. Never render past the last note.
            want = max(block_end, self._cache_until + RENDER_CHUNK)
            if self._active_until > 0.0:
                want = min(want, max(block_end, self._active_until))
            if self._cache is None or self._cache_until < block_end:
                try:
                    self.engine.render(want)
                    audio = np.asarray(self.engine.get_audio(), dtype=np.float32)
                except Exception as exc:  # noqa: BLE001
                    # Loading a preset in the embedded editor mutates the plugin
                    # on JUCE's message thread; a render can throw if the two
                    # overlap. Recover instead of killing the render thread,
                    # otherwise audio stays silent until the host is restarted.
                    now = time.monotonic()
                    if now - self._last_fault >= FAULT_LOG_INTERVAL:
                        self._last_fault = now
                        print(f'ERROR audio: {exc}', flush=True)
                    self._cache = None
                    self._cache_until = 0.0
                    self.render_time = 0.0
                    self._previous = 0
                    self._active_until = 0.0
                    try:
                        self.plugin.clear_midi()
                    except Exception:  # noqa: BLE001
                        pass
                    return None
                self._cache = audio
                self._cache_until = want
            audio = self._cache
            total = audio.shape[1] if audio.ndim == 2 else 0
            end = min(total, self._previous + ENGINE_BLOCK)
            if end <= self._previous:
                self.render_time = block_end
                return None
            chunk = np.asarray(audio[:, self._previous:end], dtype=np.float32)
            self._previous = end
            self.render_time = end / SAMPLE_RATE
        if chunk.shape[0] == 1:
            chunk = np.vstack([chunk[0], chunk[0]])
        return np.ascontiguousarray(chunk[:2].T)

    def render_loop(self) -> None:
        frames = ENGINE_BLOCK
        started = time.monotonic()
        while self.running:
            if self.ring is not None and self.ring.free() < frames:
                time.sleep(0.001)
                continue
            with self.lock:
                idle = self.render_time >= self._active_until
            if idle:
                # No scheduled audio: rewind the timeline and stop rendering so
                # silence costs nothing and the next note starts fresh.
                with self.lock:
                    if self.render_time >= self._active_until and self._previous:
                        self.render_time = 0.0
                        self._previous = 0
                        self._active_until = 0.0
                        self._cache = None
                        self._cache_until = 0.0
                        try:
                            self.plugin.clear_midi()
                        except Exception:  # noqa: BLE001
                            pass
                time.sleep(0.001)
                continue
            elapsed = time.monotonic() - started
            if elapsed > self.render_time + MAX_CATCHUP:
                # A slow first render (plugin warm-up) or an editor stall must
                # not dump a huge burst into the ring; re-anchor the clock.
                started = time.monotonic() - self.render_time
                elapsed = self.render_time
            if self.render_time < elapsed + RENDER_LEAD:
                block = self._render_pass()
                if block is None or len(block) == 0:
                    continue
                if self.ring is not None:
                    self.ring.write(block)
                elif self.output is not None:
                    self.output.push(block)
            else:
                time.sleep(0.001)


def _report_editor(state: HostState, container, timeout: float = 15.0,
                   settle: float = 0.35) -> None:
    """Tell the UI where our editor window is so it can be embedded.

    The JUCE editor is moved into a plain container window owned by this
    process; only that container is exposed to the UI for cross-process
    embedding. Wait until the editor has been stable for a moment first.
    """
    deadline = time.monotonic() + timeout
    stable_hwnd = 0
    stable_since = 0.0
    while time.monotonic() < deadline:
        hwnd = embed.find_editor_window(os.getpid())
        now = time.monotonic()
        if hwnd:
            if hwnd != stable_hwnd:
                stable_hwnd = hwnd
                stable_since = now
            elif now - stable_since >= settle:
                state.editor_hwnd = hwnd
                target = hwnd
                if container is not None and container.hwnd:
                    container.adopt(hwnd)
                    target = container.hwnd
                width, height = embed.client_size(target)
                print(f'EDITOR {target} {width} {height}', flush=True)
                return
        else:
            stable_hwnd = 0
        time.sleep(0.05)


def _build_engine(plugin_path: str, role: str):
    engine = daw.RenderEngine(SAMPLE_RATE, ENGINE_BLOCK)
    plugin = engine.make_plugin_processor('plugin', plugin_path)
    if role == 'effect':
        osc = engine.make_oscillator_processor('osc', 220.0)
        engine.load_graph([(osc, []), (plugin, ['osc'])])
    else:
        engine.load_graph([(plugin, [])])
    return engine, plugin


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--plugin', required=True)
    parser.add_argument('--role', choices=['instrument', 'effect'], default='instrument')
    parser.add_argument('--device', type=int, default=None)
    parser.add_argument('--audio-shm', default=None)
    parser.add_argument('--audio-capacity', type=int, default=0)
    args = parser.parse_args(argv)

    if not os.path.exists(args.plugin):
        print(f'ERROR plugin not found: {args.plugin}', flush=True)
        return 2

    try:
        engine, plugin = _build_engine(args.plugin, args.role)
    except Exception as exc:  # noqa: BLE001
        print(f'ERROR could not load plugin: {exc}', flush=True)
        return 3

    ring = None
    output = None
    if args.audio_shm:
        try:
            ring = audio_bridge.AudioRing(
                name=args.audio_shm,
                capacity=args.audio_capacity or audio_bridge.DEFAULT_CAPACITY)
        except Exception as exc:  # noqa: BLE001
            print(f'ERROR audio bridge: {exc}', flush=True)
            return 6
    else:
        output = audio_out.AudioOutput(SAMPLE_RATE, 2, 512, args.device)
        try:
            output.start()
        except Exception as exc:  # noqa: BLE001
            print(f'ERROR audio output: {exc}', flush=True)
            return 4

    state = HostState(engine, plugin, output, args.role, ring)
    title = os.path.splitext(os.path.basename(args.plugin))[0]
    container = embed.ContainerWindow(title)
    server = ipc.CommandServer(state.handle)
    state.attach_server(server)
    port = server.start()
    threading.Thread(target=state.render_loop, daemon=True).start()

    print(f'READY {port}', flush=True)

    threading.Thread(target=_report_editor, args=(state, container),
                     daemon=True).start()

    exit_code = 0
    try:
        # Must run on the main thread: dawdreamer/JUCE pumps the editor loop
        # here and returns when the user closes the plugin window.
        plugin.open_editor()
    except Exception as exc:  # noqa: BLE001
        message = str(exc)
        # Plugins without an editor still make sound; keep the host alive.
        if 'editor' in message.lower() or 'main thread' in message.lower():
            print(f'ERROR editor: {message}', flush=True)
            exit_code = 5
        else:
            print(f'ERROR editor: {message}', flush=True)
            exit_code = 5
    finally:
        state.running = False
        if output is not None:
            output.stop()
        if ring is not None:
            ring.close()
        server.close()
    return exit_code


if __name__ == '__main__':
    sys.exit(main())

