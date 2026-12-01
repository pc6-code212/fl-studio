# FL Studio–Style DAW

![Preview](assets/preview.png)

An Angular + Flask music workstation with a channel rack, piano roll, mixer, browser and a Web Audio synth engine.

## Run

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

- **Original audio** — dawdreamer renders the plugin in ~40 ms blocks; PCM16
  is streamed over a WebSocket and played through the shared master bus.
- **Original UI** — the plugin's native editor window is captured on the server
  with GDI (`PrintWindow`) and streamed as JPEG frames into the plugin window.
  Clicks, drags and the mouse wheel on that canvas are forwarded to the native
  editor, so the real controls work.
- Instruments get an on-screen keyboard; effects are fed a demo tone so you can
  hear them process.

Notes:

- Only **64-bit** plugins load. The bundled `Dexed.vst3` (instrument) and
  `OTT_x64.dll` (effect) work; the bundled DSK guitars are 32-bit and are
  rejected with a clear message. DSK `.mse` files are sample data, not plugins,
  and are never offered as plugin channels.
- 32-bit / unsupported plugins fall back to the webview + offline render path.
- The native editor is rendered on the machine running the backend, so this
  works best when the backend runs on the same desktop you're using.
- Audio/UI streaming needs `dawdreamer`, `numpy`, `pillow` and `websockets`
  (see `backend/requirements.txt`).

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
