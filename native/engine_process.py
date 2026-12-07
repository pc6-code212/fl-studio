"""Out-of-process audio engine.

Owns the single PortAudio output stream, mixes every plugin ring and the
built-in synth, and listens for commands from the UI on a localhost socket.
Keeping this separate from both the Qt UI and the plugin hosts means plugin
editors stay responsive while one clock drives the whole transport.

Run: python engine_process.py
"""

from __future__ import annotations

import threading

import audio_bridge
import audio_engine
import ipc


def main() -> int:
    engine = audio_engine.AudioEngine()
    quit_event = threading.Event()

    def handle(message: dict) -> None:
        kind = message.get('type')
        if kind == 'attach':
            try:
                ring = audio_bridge.AudioRing(
                    name=str(message['name']),
                    capacity=int(message['capacity']),
                )
            except Exception:  # noqa: BLE001
                return
            engine.add_source(message.get('key'), ring)
            if not engine.ensure_started():
                print('ERROR audio output unavailable', flush=True)
        elif kind == 'detach':
            engine.remove_source(message.get('key'))
        elif kind == 'mix':
            engine.set_source_mix(
                message.get('key'),
                int(message.get('volume', 78)),
                int(message.get('pan', 50)),
            )
        elif kind == 'master':
            engine.set_master(int(message.get('volume', 82)))
        elif kind == 'note_on':
            engine.note_on(
                int(message.get('note', 60)),
                float(message.get('duration', 0.8)),
                float(message.get('delay', 0.0)),
                str(message.get('name', '')),
                int(message.get('volume', 78)),
                int(message.get('pan', 50)),
            )
        elif kind == 'panic':
            engine.panic()
        elif kind == 'stats':
            print(f'STATS {engine.stats()}', flush=True)
        elif kind == 'quit':
            quit_event.set()

    server = ipc.CommandServer(handle)
    port = server.start()
    print(f'READY {port}', flush=True)
    try:
        quit_event.wait()
    finally:
        server.close()
        engine.stop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
