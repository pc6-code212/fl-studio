"""Live native-plugin host with audio + UI streaming.

Browsers cannot load VST binaries, so this process opens the real plugin here,
streams its rendered audio and its native editor window to the Angular client
over a WebSocket.

Lifecycle (must be a dedicated process):

* the *main* thread calls ``plugin.open_editor()`` which blocks while the
  native UI message loop runs (dawdreamer requires the main thread for this),
* an audio thread keeps rendering small blocks and pushes PCM to the socket,
* a capture thread grabs the editor window with GDI (``PrintWindow``) and
  pushes JPEG frames,
* a WebSocket server (in its own asyncio thread) fans everything out.

Binary frame layout (server -> client): ``[type][payload]`` where
``type`` 0x01 = interleaved stereo PCM16, 0x02 = JPEG. Text frames are JSON.

Run as::

    python vst_live.py --plugin <abs path> --role instrument|effect --port 8765

It prints ``READY`` on stdout once the socket server is listening, then blocks
on the editor loop until the process is terminated.
"""

import argparse
import asyncio
import ctypes
import ctypes.wintypes as wt
import io
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import zlib

import vst_host

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault('OMP_NUM_THREADS', '1')

FRAME_AUDIO = 0x01
FRAME_VIDEO = 0x02

SAMPLE_RATE = 44100
BLOCK_SIZE = 512
AUDIO_BLOCK = 0.02          # seconds rendered per audio iteration
AUDIO_LEAD = 0.10           # how far ahead of wall-clock we render
CAPTURE_INTERVAL = 0.05     # ~20 fps
JPEG_QUALITY = 78

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32

user32.GetWindowDC.restype = ctypes.c_void_p
user32.GetWindowDC.argtypes = [ctypes.c_void_p]
user32.PrintWindow.restype = wt.BOOL
user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.RECT)]
user32.GetClientRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.RECT)]
user32.ClientToScreen.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.POINT)]
user32.ScreenToClient.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.POINT)]
user32.GetWindowTextW.argtypes = [ctypes.c_void_p, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
user32.GetClassNameW.argtypes = [ctypes.c_void_p, wt.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wt.DWORD)]
user32.WindowFromPoint.restype = ctypes.c_void_p
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.PostMessageW.argtypes = [ctypes.c_void_p, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]

gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
gdi32.GetDIBits.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wt.UINT, wt.UINT,
    ctypes.c_void_p, ctypes.c_void_p, wt.UINT,
]

WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEWHEEL = 0x020A
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_CLOSE = 0x0010
WM_QUIT = 0x0012
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002

WS_OVERLAPPEDWINDOW = 0x00CF0000
SW_SHOW = 5
CW_USEDEFAULT = -2147483648

msg_buffer = wt.MSG()


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ('style', wt.UINT),
        ('lpfnWndProc', ctypes.c_void_p),
        ('cbClsExtra', ctypes.c_int),
        ('cbWndExtra', ctypes.c_int),
        ('hInstance', wt.HINSTANCE),
        ('hIcon', wt.HICON),
        ('hCursor', wt.HANDLE),
        ('hbrBackground', wt.HBRUSH),
        ('lpszMenuName', wt.LPCWSTR),
        ('lpszClassName', wt.LPCWSTR),
    ]


WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = wt.ATOM
user32.AdjustWindowRectEx.argtypes = [
    ctypes.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD,
]
kernel32.GetModuleHandleW.restype = wt.HINSTANCE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT,
]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = ctypes.c_ssize_t
user32.DestroyWindow.argtypes = [wt.HWND]
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.BringWindowToTop.argtypes = [wt.HWND]
user32.SetForegroundWindow.argtypes = [wt.HWND]


@WNDPROC
def _host_wnd_proc(hwnd, message, wparam, lparam):
    if message == WM_CLOSE:
        user32.DestroyWindow(hwnd)
        user32.PostQuitMessage(0)
        return 0
    return user32.DefWindowProcW(hwnd, message, wparam, lparam)


_host_class_registered = False


def create_host_window(title, width, height):
    """Create the native parent window a 32-bit plugin editor draws into."""
    global _host_class_registered
    instance = kernel32.GetModuleHandleW(None)
    class_name = 'CodebuffVstHost'
    if not _host_class_registered:
        wc = WNDCLASSW()
        wc.style = 0
        wc.lpfnWndProc = ctypes.cast(_host_wnd_proc, ctypes.c_void_p)
        wc.hInstance = instance
        wc.hCursor = None
        wc.hbrBackground = wt.HBRUSH(6)  # COLOR_WINDOW + 1
        wc.lpszClassName = class_name
        if not user32.RegisterClassW(ctypes.byref(wc)):
            raise RuntimeError('could not register the plugin host window class')
        _host_class_registered = True

    rect = wt.RECT(0, 0, int(width), int(height))
    user32.AdjustWindowRectEx(ctypes.byref(rect), WS_OVERLAPPEDWINDOW, False, 0)
    outer_w = rect.right - rect.left
    outer_h = rect.bottom - rect.top
    hwnd = user32.CreateWindowExW(
        0, class_name, title, WS_OVERLAPPEDWINDOW,
        CW_USEDEFAULT, CW_USEDEFAULT, outer_w, outer_h,
        None, None, instance, None,
    )
    if not hwnd:
        raise RuntimeError('could not create the plugin host window')
    client = client_rect(hwnd)
    return hwnd, client


def show_window(hwnd):
    user32.ShowWindow(hwnd, SW_SHOW)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)


def client_rect(hwnd):
    rect = wt.RECT()
    if user32.GetClientRect(hwnd, ctypes.byref(rect)):
        return rect.right - rect.left, rect.bottom - rect.top
    return 0, 0


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG),
        ('biPlanes', wt.WORD), ('biBitCount', wt.WORD),
        ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD),
        ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG),
        ('biClrUsed', wt.DWORD), ('biClrImportant', wt.DWORD),
    ]


def _enum_process_windows():
    """Yield (hwnd, title, class, visible, rect) for this process' windows."""
    out = []
    pid = os.getpid()
    proc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def cb(hwnd, _lparam):
        window_pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
        if window_pid.value != pid:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        title = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, title, length + 1)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        rect = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        out.append((
            hwnd, title.value, cls.value, bool(user32.IsWindowVisible(hwnd)),
            (rect.left, rect.top, rect.right, rect.bottom),
        ))
        return True

    user32.EnumWindows(proc(cb), 0)
    return out


def _find_editor_window():
    for hwnd, title, cls, visible, rect in _enum_process_windows():
        if visible and title.startswith('DawDreamer') and cls.startswith('JUCE'):
            return hwnd, rect
    return None, None


def capture_client_bgra(hwnd):
    """Grab the window's client area as raw BGRA plus its size."""
    win_rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(win_rect))
    win_w = win_rect.right - win_rect.left
    win_h = win_rect.bottom - win_rect.top
    if win_w <= 0 or win_h <= 0:
        return None

    client = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(client))
    origin = wt.POINT(client.left, client.top)
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    off_x = origin.x - win_rect.left
    off_y = origin.y - win_rect.top
    client_w = client.right - client.left
    client_h = client.bottom - client.top
    if client_w <= 0 or client_h <= 0:
        return None

    win_dc = user32.GetWindowDC(hwnd)
    if not win_dc:
        return None
    mem_dc = gdi32.CreateCompatibleDC(win_dc)
    bitmap = gdi32.CreateCompatibleBitmap(win_dc, win_w, win_h)
    gdi32.SelectObject(mem_dc, bitmap)
    user32.PrintWindow(hwnd, mem_dc, 2)

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth = win_w
    header.biHeight = -win_h
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    buffer = ctypes.create_string_buffer(win_w * win_h * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, win_h, buffer, ctypes.byref(header), 0)

    try:
        # Crop the title bar/border away; the plugin lives in the client area.
        rows = []
        width = client_w * 4
        raw = buffer.raw
        for row in range(off_y, off_y + client_h):
            start = (row * win_w + off_x) * 4
            rows.append(raw[start:start + width])
        return b''.join(rows), client_w, client_h
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(hwnd, win_dc)


def _capture_client_jpeg(hwnd):
    """Grab the plugin's client area and return (jpeg_bytes, width, height)."""
    from PIL import Image

    result = capture_client_bgra(hwnd)
    if not result:
        return None
    raw, client_w, client_h = result
    image = Image.frombuffer(
        'RGBA', (client_w, client_h), raw, 'raw', 'BGRA', 0, 1
    ).convert('RGB')
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=JPEG_QUALITY)
    return out.getvalue(), client_w, client_h


def forward_mouse(hwnd, size, command):
    """Post a normalized mouse command to the editor window under a point."""
    width, height = size
    if width <= 0 or height <= 0:
        return
    nx = min(1.0, max(0.0, float(command.get('x', 0))))
    ny = min(1.0, max(0.0, float(command.get('y', 0))))
    local_x = int(nx * width)
    local_y = int(ny * height)

    screen = wt.POINT(local_x, local_y)
    user32.ClientToScreen(hwnd, ctypes.byref(screen))
    target = user32.WindowFromPoint(screen) or hwnd
    pt = wt.POINT(screen.x, screen.y)
    user32.ScreenToClient(target, ctypes.byref(pt))
    lparam = (pt.y << 16) | (pt.x & 0xFFFF)
    screen_lparam = ((screen.y & 0xFFFF) << 16) | (screen.x & 0xFFFF)

    action = command.get('action')
    if action == 'move':
        user32.PostMessageW(target, WM_MOUSEMOVE, 0, lparam)
    elif action == 'down':
        button = command.get('button')
        if button == 2:
            user32.PostMessageW(target, WM_RBUTTONDOWN, MK_RBUTTON, lparam)
        else:
            user32.PostMessageW(target, WM_LBUTTONDOWN, MK_LBUTTON, lparam)
    elif action == 'up':
        button = command.get('button')
        if button == 2:
            user32.PostMessageW(target, WM_RBUTTONUP, 0, lparam)
        else:
            user32.PostMessageW(target, WM_LBUTTONUP, 0, lparam)
    elif action == 'wheel':
        delta = int(command.get('delta', 0)) * 120
        packed = ((delta & 0xFFFF) << 16)
        user32.PostMessageW(target, WM_MOUSEWHEEL, packed, screen_lparam)


def _pcm16_interleaved(audio):
    """Convert dawdreamer's (channels, samples) float array to stereo PCM16."""
    import numpy as np

    if audio is None or audio.size == 0:
        return b''
    arr = np.asarray(audio, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    channels = arr.shape[0]
    if channels == 1:
        stereo = np.vstack([arr[0], arr[0]])
    else:
        stereo = arr[:2]
    stereo = np.clip(stereo, -1.0, 1.0).T
    return (stereo * 32767.0).astype('<i2').tobytes()


SIGNAL_AUDIO = 0x01
SIGNAL_VIDEO = 0x02
SIGNAL_JSON = 0x03
SIGNAL_COMMAND = 0x10


class BridgeSession:
    """Talks to a 32-bit plugin host child process (`vst32_host.py`).

    The 64-bit backend cannot load 32-bit DLLs, so the child owns the plugin,
    its editor window and the audio loop; this side pumps the frames it sends
    into the same WebSocket broadcast used by the native dawdreamer host.
    """

    def __init__(self, host, plugin_path, role):
        self.host = host
        self.plugin_path = plugin_path
        self.role = role
        self.proc = None
        self.sock = None
        self.running = False
        self.ready = threading.Event()
        self.error = None
        self.log = []
        self.send_lock = threading.Lock()
        self.header_size = struct.calcsize('<BI')

    def start(self):
        exe = vst_host.ensure_python32()
        if not exe:
            raise RuntimeError(
                '32-bit plugin support needs the 32-bit Python runtime, which '
                'could not be provisioned (check the network connection)'
            )

        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        server.settimeout(1.0)
        port = server.getsockname()[1]

        flags = 0x08000000 if sys.platform.startswith('win') else 0  # CREATE_NO_WINDOW
        self.proc = subprocess.Popen(
            [
                exe,
                os.path.join(BASE_DIR, 'vst32_host.py'),
                '--bridge',
                '--plugin', self.plugin_path,
                '--role', self.role,
                '--port', str(port),
            ],
            cwd=BASE_DIR,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=flags,
        )
        threading.Thread(target=self._log_reader, daemon=True).start()

        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            try:
                self.sock, _addr = server.accept()
                break
            except socket.timeout:
                if self.proc.poll() is not None:
                    break
            except OSError:
                break
        server.close()
        if not self.sock:
            self.shutdown()
            detail = next(
                (line for line in reversed(self.log) if line.startswith('ERROR')),
                None,
            )
            raise RuntimeError(detail or 'The 32-bit plugin host did not start')
        self.running = True
        threading.Thread(target=self._reader, daemon=True).start()

        if not self.ready.wait(timeout=60):
            self._fail('Timed out loading the 32-bit plugin')
        if self.error:
            self.shutdown()
            raise RuntimeError(self.error)

    def _fail(self, message):
        self.error = message
        self.ready.set()

    def _log_reader(self):
        try:
            for raw in self.proc.stdout:
                line = raw.rstrip('\r\n')
                if line:
                    self.log.append(line)
                    del self.log[:-20]
                    print(line, flush=True)
        except Exception:
            pass

    def send_json(self, message):
        if not self.sock or not self.running:
            return
        payload = json.dumps(message).encode('utf-8')
        frame = struct.pack('<BI', SIGNAL_COMMAND, len(payload)) + payload
        try:
            with self.send_lock:
                self.sock.sendall(frame)
        except OSError:
            self.running = False

    def _reader(self):
        buffer = bytearray()
        try:
            while self.running:
                chunk = self.sock.recv(1 << 20)
                if not chunk:
                    break
                buffer.extend(chunk)
                while len(buffer) >= self.header_size:
                    kind, length = struct.unpack_from('<BI', buffer)
                    total = self.header_size + length
                    if len(buffer) < total:
                        break
                    payload = bytes(buffer[self.header_size:total])
                    del buffer[:total]
                    if kind == SIGNAL_AUDIO:
                        self.host._schedule('audio', payload)
                    elif kind == SIGNAL_VIDEO:
                        jpeg = self._decode_video(payload)
                        if jpeg:
                            self.host._schedule('video', jpeg)
                    elif kind == SIGNAL_JSON:
                        self._handle_message(json.loads(payload.decode('utf-8')))
        except Exception as exc:
            if self.running:
                self._fail(f'32-bit host connection lost: {exc}')
        finally:
            self.running = False

    def _decode_video(self, payload):
        try:
            from PIL import Image

            width, height = struct.unpack('<II', payload[:8])
            raw = zlib.decompress(payload[8:])
            image = Image.frombuffer(
                'RGBA', (width, height), raw, 'raw', 'BGRA', 0, 1
            ).convert('RGB')
            out = io.BytesIO()
            image.save(out, 'JPEG', quality=JPEG_QUALITY)
            return out.getvalue()
        except Exception:
            return None

    def _handle_message(self, message):
        kind = message.get('type')
        if kind == 'info':
            if isinstance(message.get('parameters'), list):
                self.host.parameters = message['parameters']
            size = message.get('size') or {}
            if size.get('w') and size.get('h'):
                self.host.client_size = (int(size['w']), int(size['h']))
            self.ready.set()
        elif kind == 'size':
            self.host.client_size = (int(message.get('w', 0)), int(message.get('h', 0)))
            self.host.send_json({
                'type': 'size',
                'w': self.host.client_size[0],
                'h': self.host.client_size[1],
            })
        elif kind == 'error':
            text = message.get('message', '32-bit plugin error')
            if not self.ready.is_set():
                self._fail(text)
            else:
                self.host.send_json({'type': 'error', 'message': text})

    def wait(self):
        while self.running:
            if self.proc and self.proc.poll() is not None:
                self.running = False
                break
            time.sleep(0.2)

    def shutdown(self):
        self.running = False
        if self.sock:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
            except OSError:
                pass


class LiveHost:
    def __init__(self, plugin_path, role, port):
        self.plugin_path = plugin_path
        self.role = role
        self.port = port

        self.loop = None
        self.server_ready = threading.Event()
        self.running = True

        self.clients = set()
        self.out_queue = None
        self.had_client = False
        self.last_client_time = time.monotonic()

        self.lock = threading.Lock()
        self.render_time = 0.0
        self.editor_hwnd = None
        self.client_size = (0, 0)
        self._last_size = None

        self.mode = 'native'
        self.bridge = None
        if vst_host.plugin_arch(plugin_path) == 'x86':
            self.mode = 'bridge'
            self.parameters = []
            self.bridge = BridgeSession(self, plugin_path, role)
            return

        import dawdreamer as daw

        self.engine = daw.RenderEngine(SAMPLE_RATE, BLOCK_SIZE)
        self.plugin = self.engine.make_plugin_processor('plugin', plugin_path)

        if role == 'effect':
            self.osc = self.engine.make_oscillator_processor('osc', 220.0)
            self.engine.load_graph([(self.osc, []), (self.plugin, ['osc'])])
        else:
            self.osc = None
            self.engine.load_graph([(self.plugin, [])])

        try:
            self.parameters = self.plugin.get_parameters_description()
        except Exception:
            self.parameters = []

    # -- cross-thread plumbing ------------------------------------------------
    def _schedule(self, kind, payload):
        if not self.loop or not self.running:
            return
        try:
            self.loop.call_soon_threadsafe(self._enqueue, kind, payload)
        except RuntimeError:
            pass

    def _enqueue(self, kind, payload):
        if self.out_queue is None:
            return
        try:
            self.out_queue.put_nowait((kind, payload))
        except asyncio.QueueFull:
            try:
                self.out_queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                self.out_queue.put_nowait((kind, payload))
            except asyncio.QueueFull:
                pass

    def send_json(self, message):
        self._schedule('json', json.dumps(message))

    # -- audio ---------------------------------------------------------------
    def audio_loop(self):
        started = time.monotonic()
        previous = 0
        while self.running:
            elapsed = time.monotonic() - started
            if self.render_time < elapsed + AUDIO_LEAD:
                try:
                    # Advance render_time while still holding the lock so a
                    # note arriving mid-render is never scheduled at a position
                    # the engine has already passed (which would drop it).
                    with self.lock:
                        target = self.render_time + AUDIO_BLOCK
                        self.engine.render(target)
                        audio = self.engine.get_audio()
                        self.render_time = target
                except Exception as exc:  # render failures are fatal for audio
                    self.send_json({'type': 'error', 'message': f'audio: {exc}'})
                    return
                total = audio.shape[1]
                chunk = audio[:, previous:total]
                previous = total
                pcm = _pcm16_interleaved(chunk)
                if pcm:
                    self._schedule('audio', pcm)
            else:
                time.sleep(0.004)

    # -- UI capture ----------------------------------------------------------
    def capture_loop(self):
        while self.running:
            hwnd, _rect = _find_editor_window()
            if hwnd:
                if self.editor_hwnd != hwnd:
                    self.editor_hwnd = hwnd
                    # Surface the real plugin popup on the desktop.
                    try:
                        user32.ShowWindow(hwnd, 5)  # SW_SHOW
                        user32.BringWindowToTop(hwnd)
                        user32.SetForegroundWindow(hwnd)
                    except Exception:
                        pass
                try:
                    result = _capture_client_jpeg(hwnd)
                except Exception:
                    result = None
                if result:
                    jpeg, width, height = result
                    self.client_size = (width, height)
                    self._schedule('video', jpeg)
                    if (width, height) != self._last_size:
                        self._last_size = (width, height)
                        self.send_json({'type': 'size', 'w': width, 'h': height})
            time.sleep(CAPTURE_INTERVAL)

    # -- commands ------------------------------------------------------------
    def _client_size(self):
        if not self.editor_hwnd:
            return self.client_size
        rect = wt.RECT()
        if user32.GetClientRect(self.editor_hwnd, ctypes.byref(rect)):
            return rect.right - rect.left, rect.bottom - rect.top
        return self.client_size

    def handle_command(self, command):
        if self.mode == 'bridge':
            self.bridge.send_json(command)
            return
        kind = command.get('type')
        if kind == 'note_on':
            note = int(command.get('note', 60)) & 0x7F
            velocity = max(1, min(127, int(command.get('velocity', 100))))
            duration = max(0.05, min(8.0, float(command.get('duration', 0.6))))
            with self.lock:
                start = self.render_time
                try:
                    self.plugin.add_midi_note(note, velocity, start, duration)
                except Exception as exc:
                    self.send_json({'type': 'error', 'message': str(exc)})
        elif kind == 'param':
            index = int(command.get('index', -1))
            value = float(command.get('value', 0.0))
            with self.lock:
                try:
                    self.plugin.set_parameter(index, value)
                except Exception:
                    pass
        elif kind == 'mouse':
            self._forward_mouse(command)

    def _forward_mouse(self, command):
        if not self.editor_hwnd:
            return
        forward_mouse(self.editor_hwnd, self._client_size(), command)

    # -- websocket -----------------------------------------------------------
    async def _broadcast(self):
        while True:
            kind, payload = await self.out_queue.get()
            if not self.clients:
                continue
            if kind == 'json':
                data = payload
            elif kind == 'audio':
                data = bytes([FRAME_AUDIO]) + payload
            else:
                data = bytes([FRAME_VIDEO]) + payload
            for ws in list(self.clients):
                try:
                    await ws.send(data)
                except Exception:
                    self.clients.discard(ws)

    async def _handler(self, ws):
        self.clients.add(ws)
        self.had_client = True
        self.last_client_time = time.monotonic()
        hello = {
            'type': 'hello',
            'name': os.path.splitext(os.path.basename(self.plugin_path))[0],
            'role': self.role,
            'sampleRate': SAMPLE_RATE,
            'parameters': self.parameters,
            'size': {'w': self.client_size[0], 'h': self.client_size[1]},
        }
        try:
            await ws.send(json.dumps(hello))
            async for message in ws:
                if isinstance(message, str):
                    try:
                        self.handle_command(json.loads(message))
                    except Exception:
                        pass
        except Exception:
            pass
        finally:
            self.clients.discard(ws)
            self.last_client_time = time.monotonic()

    def websocket_thread(self):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self.loop = loop
        self.out_queue = asyncio.Queue(maxsize=240)

        from websockets.asyncio.server import serve

        async def runner():
            asyncio.create_task(self._broadcast())
            async with serve(self._handler, '127.0.0.1', self.port, max_size=None):
                self.server_ready.set()
                await asyncio.Future()

        try:
            loop.run_until_complete(runner())
        except Exception as exc:  # pragma: no cover - defensive
            print(f'ERROR: websocket server failed: {exc}', file=sys.stderr, flush=True)

    def watchdog_loop(self):
        """Exit when the browser goes away so the native window doesn't linger."""
        while self.running:
            time.sleep(1.0)
            if self.had_client and not self.clients:
                if time.monotonic() - self.last_client_time > 6:
                    os._exit(0)

    # -- lifecycle -----------------------------------------------------------
    def serve(self):
        threading.Thread(target=self.websocket_thread, daemon=True).start()
        if not self.server_ready.wait(timeout=10):
            print('ERROR: websocket server did not start', file=sys.stderr, flush=True)
            return 1
        if self.mode == 'bridge':
            return self.serve_bridge()
        threading.Thread(target=self.audio_loop, daemon=True).start()
        threading.Thread(target=self.capture_loop, daemon=True).start()
        threading.Thread(target=self.watchdog_loop, daemon=True).start()
        print('READY', flush=True)
        try:
            self.plugin.open_editor()
        except Exception as exc:
            self.send_json({'type': 'error', 'message': f'editor: {exc}'})
            time.sleep(0.3)
        self.running = False
        time.sleep(0.2)
        return 0

    def serve_bridge(self):
        try:
            self.bridge.start()
        except Exception as exc:
            print(f'ERROR: {exc}', file=sys.stderr, flush=True)
            self.bridge.shutdown()
            return 3
        threading.Thread(target=self.watchdog_loop, daemon=True).start()
        print('READY', flush=True)
        self.bridge.wait()
        self.running = False
        self.bridge.shutdown()
        time.sleep(0.1)
        return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plugin', required=True)
    parser.add_argument('--role', choices=['instrument', 'effect'], default='instrument')
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()

    if not os.path.isfile(args.plugin):
        print(f'ERROR: plugin not found: {args.plugin}', file=sys.stderr, flush=True)
        return 2

    try:
        host = LiveHost(args.plugin, args.role, args.port)
    except Exception as exc:
        print(f'ERROR: could not load plugin: {exc}', file=sys.stderr, flush=True)
        return 3

    return host.serve()


if __name__ == '__main__':
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
    sys.exit(main())
