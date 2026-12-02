# FL Studio–Style DAW

![Preview](assets/preview.png)

An Angular + Flask music workstation with a channel rack, piano roll, mixer, browser and a Web Audio synth engine.

## Run (native Python app — recommended)

The desktop app is a pure-Python replacement for the browser frontend. It opens
the **real plugin editor as its own native window** and plays audio **directly
through the sound card** — no WebSocket, no JPEG capture, no streaming.

```bat
run_native.bat
```

- `native/main.py` — PySide6 window with the browser, channel rack, on-screen
  piano and computer-keyboard input (Z–M / Q–U).
- `native/plugin_host.py` — one process **per plugin** (dawdreamer + sounddevice).
  It owns the plugin, shows its real editor on the OS main thread, renders audio
  in a background thread and writes it to the output device. The UI talks to it
  over a tiny localhost JSON socket (`native/ipc.py`).

Double-click a plugin in the browser to add it to the rack, then use
**Open Plugin** (or double-click the channel) to load it and show its editor.
Select a channel and play the computer keyboard or the on-screen piano. Each
channel runs as its own process, so multiple plugins can be open at once.

Install into the same `venv313` used for dawdreamer:

```bat
backend\venv313\Scripts\python -m pip install -r native\requirements.txt
```

Run the headless tests:

```bat
backend\venv313\Scripts\python native\test_core.py
```

## Run (legacy web version)

```bat
run.bat
```

- Frontend: http://localhost:4200 (Angular 17 dev server, binds `0.0.0.0`)
- Backend: http://localhost:5000 (Flask library API + songs CRUD)

### Backend Python environment

The backend must run on **Python 3.13** so `dawdreamer` can host native VSTs.
Create the venv once:

```bat
cd backend
py -3.13 -m venv venv313
venv313\Scripts\python -m pip install -r requirements.txt
```

(replace `py -3.13` with the path to your Python 3.13 if needed).

## Native VST hosting (live sound + UI)

Browsers can't load `.dll`/`.vst3` plugins. When you open a plugin from the
browser, the backend now **opens the real plugin** in a dedicated host process
(`backend/vst_live.py`) and streams it back:

- **Original audio** — dawdreamer renders the plugin in ~20 ms blocks; PCM16
  is streamed over a WebSocket and played through the shared master bus.
- **Original UI** — the plugin's native editor window is captured on the server
  with GDI (`PrintWindow`) and streamed as JPEG frames into the plugin window.
  Clicks, drags and the mouse wheel on that canvas are forwarded to the native
  editor, so the real controls work.
- Instruments get an on-screen keyboard; effects are fed a demo tone so you can
  hear them process.

Notes:

- **32-bit VST2 plugins** work too. Because the backend is 64-bit they are
  hosted in a separate 32-bit process (`backend/vst32_host.py`) and bridged
  back: real audio and the real editor are streamed exactly like 64-bit
  plugins, and offline note rendering works as well. The 32-bit host needs a
  32-bit CPython, which the backend downloads automatically into
  `backend/python32/` on the first 32-bit plugin load (~10 MB, network
  required once). 32-bit **VST3** plugins are not supported.
- The bundled `Dexed.vst3` (64-bit instrument), `OTT_x64.dll` (64-bit effect)
  and the DSK guitars (32-bit instruments) all load. DSK `.mse` files are
  sample data, not plugins, and are never offered as plugin channels.
- Unsupported plugins fall back to the webview + offline render path.
- The native editor is rendered on the machine running the backend, so this
  works best when the backend runs on the same desktop you're using.
- Audio/UI streaming needs `dawdreamer`, `numpy`, `pillow` and `websockets`
  (see `backend/requirements.txt`). The 32-bit host only uses the Python
  standard library (`ctypes`), in the separate `backend/python32` runtime.

Session endpoints: `POST /api/plugins/live`, `DELETE /api/plugins/live/<id>`.

## Panels

The **Channel Rack**, **Piano Roll** and **Mixer** are independent windows.

### Docked layout

- All three panels start docked inside the workspace.
- Drag the divider between the Channel Rack and Piano Roll to change the rack height.
- Drag the divider left of the Mixer to change the mixer width.
- Use the toolbar buttons `RACK`, `PIANO`, `MIXER` to show or hide each panel.

### Window controls

Each panel header has:

| Control | Action |
| --- | --- |
| `–` | Collapse / expand the panel body |
| `□` / `❐` | Maximize the panel over the workspace / restore it |
| `✕` | Close the panel (restore it from the toolbar) |

### Pop out (floating)

- **Double-click a panel header** to pop the panel out into a floating window.
- **Double-click its header again** to dock it back into the workspace.
- Drag a floating window by its header to place it anywhere.
- Resize a floating window with the grip in its bottom-right corner.
- Clicking/touching a floating window brings it to the front.
- Floating windows stay floating when closed and restored from the toolbar.

## Playback & keys

- `Space` — play / stop.
- `Z–M` and `Q–U` — play notes on the computer keyboard (toggle with the piano-key toolbar button).

## Project structure

```
backend/    Flask API (library browser, songs)
frontend/   Angular app (core / shared / layout / features)
  src/app/features/studio/
    components/   toolbar, browser, channel rack, piano roll, mixer, status bar
    pages/        studio page composition
    services/     signal-based studio store
    models/       domain models
    mappers/      DTO mappers
```
