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

SAMPLE_RATE = 44100
ENGINE_BLOCK = 512
RENDER_BLOCK = 0.01      # seconds rendered per loop pass
RENDER_LEAD = 0.045       # how far ahead of the sound card we render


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
                start = self.render_time + delay
                self.plugin.add_midi_note(note, velocity, start, duration)
        elif kind == 'clear_midi':
            with self.lock:
                try:
                    self.plugin.clear_midi()
                except Exception:  # noqa: BLE001
                    pass
        elif kind == 'param':
            index = int(message.get('index', -1))
            value = float(message.get('value', 0.0))
            with self.lock:
                try:
                    self.plugin.set_parameter(index, value)
                except Exception:  # noqa: BLE001
                    pass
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
    def render_loop(self) -> None:
        frames = int(RENDER_BLOCK * SAMPLE_RATE)
        started = time.monotonic()
        previous = 0
        while self.running:
            if self.ring is not None and self.ring.free() < frames:
                time.sleep(0.002)
                continue
            elapsed = time.monotonic() - started
            if self.render_time < elapsed + RENDER_LEAD:
                try:
                    with self.lock:
                        target = self.render_time + RENDER_BLOCK
                        self.engine.render(target)
                        audio = self.engine.get_audio()
                        self.render_time = target
                except Exception as exc:  # noqa: BLE001
                    print(f'ERROR audio: {exc}', flush=True)
                    self.running = False
                    return
                total = audio.shape[1]
                if total <= previous:
                    continue
                chunk = np.asarray(audio[:, previous:total], dtype=np.float32)
                previous = total
                if chunk.shape[0] == 1:
                    chunk = np.vstack([chunk[0], chunk[0]])
                block = chunk[:2].T
                if self.ring is not None:
                    self.ring.write(block)
                elif self.output is not None:
                    self.output.push(block)
            else:
                time.sleep(0.002)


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

