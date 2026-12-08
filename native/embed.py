"""Windows helpers for embedding a foreign top-level window in a Qt widget.

The plugin editor is created by ``plugin_host.py`` in another process. On
Windows a window owned by one process can be reparented into a native window
owned by another process with ``SetParent``. The helpers below locate that
editor window and move it inside the DAW window.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys

IS_WINDOWS = sys.platform == 'win32'

if IS_WINDOWS:
    _user32 = ctypes.windll.user32

    GWL_STYLE = -16
    GWL_EXSTYLE = -20
    WS_EX_NOACTIVATE = 0x08000000
    WS_CHILD = 0x40000000
    WS_POPUP = 0x80000000
    WS_CAPTION = 0x00C00000
    WS_THICKFRAME = 0x00040000
    WS_SYSMENU = 0x00080000
    WS_MINIMIZEBOX = 0x00020000
    WS_MAXIMIZEBOX = 0x00010000
    WS_VISIBLE = 0x10000000

    SWP_FRAMECHANGED = 0x0020
    SWP_NOSIZE = 0x0001
    SWP_NOMOVE = 0x0002
    SWP_NOZORDER = 0x0004
    SWP_NOACTIVATE = 0x0010
    SW_HIDE = 0
    SW_SHOW = 5
    WM_CLOSE = 0x0010
    WM_DESTROY = 0x0002
    WM_SIZE = 0x0005
    WM_APP_ADOPT = 0x8001
    WS_OVERLAPPEDWINDOW = 0x00CF0000

    _user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _user32.SetWindowLongPtrW.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    _user32.SetParent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _user32.SetWindowPos.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_uint]
    _user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    _user32.PostMessageW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    _user32.SendMessageW.restype = ctypes.c_ssize_t
    _user32.SendMessageW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    _user32.DefWindowProcW.restype = ctypes.c_ssize_t
    _user32.DefWindowProcW.argtypes = [
        ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    _user32.IsWindow.argtypes = [ctypes.c_void_p]
    _user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    _user32.GetClientRect.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.RECT)]
    _user32.GetWindowThreadProcessId.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    _user32.DestroyWindow.argtypes = [ctypes.c_void_p]


def _window_text(hwnd: int) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


if IS_WINDOWS:
    _kernel32 = ctypes.windll.kernel32
    _kernel32.GetModuleHandleW.restype = ctypes.c_void_p
    _kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]

    _WNDPROC = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint,
        ctypes.c_void_p, ctypes.c_void_p)

    class _WNDCLASSW(ctypes.Structure):
        _fields_ = [
            ('style', ctypes.c_uint),
            ('lpfnWndProc', _WNDPROC),
            ('cbClsExtra', ctypes.c_int),
            ('cbWndExtra', ctypes.c_int),
            ('hInstance', ctypes.c_void_p),
            ('hIcon', ctypes.c_void_p),
            ('hCursor', ctypes.c_void_p),
            ('hbrBackground', ctypes.c_void_p),
            ('lpszMenuName', ctypes.c_wchar_p),
            ('lpszClassName', ctypes.c_wchar_p),
        ]

    _user32.RegisterClassW.restype = ctypes.c_ushort
    _user32.RegisterClassW.argtypes = [ctypes.POINTER(_WNDCLASSW)]
    _user32.CreateWindowExW.restype = ctypes.c_void_p
    _user32.CreateWindowExW.argtypes = [
        ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]


class ContainerWindow:
    """A plain Win32 window owned by the plugin host.

    The JUCE editor is reparented into this window *inside its own process*.
    Only this neutral window is handed to the UI process, so the UI never
    reparents a foreign JUCE peer directly (which some plugins answer by
    closing their editor).
    """

    def __init__(self, title: str = 'Dawn editor host',
                 width: int = 866, height: int = 674):
        self.hwnd = 0
        self._editor = 0
        self._callback = None
        if not IS_WINDOWS:
            return
        instance = _kernel32.GetModuleHandleW(None)
        class_name = 'DawnNativeEditorHost'
        self._callback = _WNDPROC(self._wndproc)
        wc = _WNDCLASSW()
        wc.lpfnWndProc = self._callback
        wc.hInstance = instance
        wc.lpszClassName = class_name
        _user32.RegisterClassW(ctypes.byref(wc))
        # WS_EX_NOACTIVATE keeps the embedded plugin from becoming the
        # foreground window, so clicking its controls (e.g. a preset dropdown)
        # never steals the computer keyboard from the DAW.
        self.hwnd = int(_user32.CreateWindowExW(
            WS_EX_NOACTIVATE, class_name, title, WS_OVERLAPPEDWINDOW,
            0, 0, max(1, int(width)), max(1, int(height)),
            None, None, instance, None) or 0)

    def _wndproc(self, hwnd, message, wparam, lparam):
        if message == WM_APP_ADOPT:
            self._adopt(int(wparam or 0))
            return 0
        if message == WM_SIZE:
            if self._editor and is_valid(self._editor):
                width = int(lparam) & 0xFFFF
                height = (int(lparam) >> 16) & 0xFFFF
                resize_window(self._editor, width, height)
            return 0
        if message == WM_CLOSE:
            return 0
        return int(_user32.DefWindowProcW(hwnd, message, wparam, lparam))

    def _adopt(self, editor: int) -> None:
        if not editor or not self.hwnd:
            return
        style = _user32.GetWindowLongPtrW(editor, GWL_STYLE)
        style &= ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_SYSMENU
                   | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
        style |= WS_CHILD
        _user32.SetWindowLongPtrW(editor, GWL_STYLE, style)
        ex_style = _user32.GetWindowLongPtrW(editor, GWL_EXSTYLE)
        _user32.SetWindowLongPtrW(editor, GWL_EXSTYLE,
                                  ex_style | WS_EX_NOACTIVATE)
        _user32.SetParent(editor, self.hwnd)
        self._editor = editor
        width, height = client_size(self.hwnd)
        _user32.SetWindowPos(editor, None, 0, 0, width, height,
                             SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOACTIVATE)
        _user32.ShowWindow(editor, SW_SHOW)
        _user32.ShowWindow(self.hwnd, SW_HIDE)

    def adopt(self, editor: int) -> bool:
        if not IS_WINDOWS or not self.hwnd or not editor:
            return False
        _user32.SendMessageW(self.hwnd, WM_APP_ADOPT, editor, 0)
        return True

    def close(self) -> None:
        if IS_WINDOWS and self.hwnd:
            _user32.DestroyWindow(self.hwnd)
            self.hwnd = 0


def find_editor_window(pid: int) -> int | None:
    """Return the first visible JUCE editor window owned by ``pid``."""
    if not IS_WINDOWS:
        return None
    matches: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def callback(hwnd, _lparam):
        if not _user32.IsWindowVisible(hwnd):
            return True
        owner = ctypes.c_ulong()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid:
            return True
        title = _window_text(hwnd)
        klass = _class_name(hwnd)
        if klass.startswith('JUCE_') or title.startswith('DawDreamer'):
            matches.append((0 if title.startswith('DawDreamer') else 1, hwnd))
        return True

    _user32.EnumWindows(callback, 0)
    matches.sort(key=lambda item: item[0])
    return int(matches[0][1]) if matches else None


def client_size(hwnd: int) -> tuple[int, int]:
    if not IS_WINDOWS:
        return 0, 0
    rect = ctypes.wintypes.RECT()
    _user32.GetClientRect(hwnd, ctypes.byref(rect))
    return max(1, rect.right), max(1, rect.bottom)


def is_valid(hwnd: int) -> bool:
    return bool(IS_WINDOWS and hwnd and _user32.IsWindow(hwnd))


def embed_window(hwnd: int, parent: int) -> bool:
    """Reparent ``hwnd`` into ``parent`` and make it a borderless child."""
    if not IS_WINDOWS or not hwnd or not parent:
        return False
    style = _user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    style &= ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME | WS_SYSMENU
               | WS_MINIMIZEBOX | WS_MAXIMIZEBOX)
    style |= WS_CHILD | WS_VISIBLE
    _user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
    if not _user32.SetParent(hwnd, parent):
        return False
    width, height = client_size(hwnd)
    _user32.SetWindowPos(hwnd, None, 0, 0, width, height,
                         SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOACTIVATE)
    _user32.ShowWindow(hwnd, SW_SHOW)
    return True


def resize_window(hwnd: int, width: int, height: int) -> None:
    if not IS_WINDOWS or not hwnd:
        return
    _user32.SetWindowPos(hwnd, None, 0, 0, max(1, int(width)),
                         max(1, int(height)),
                         SWP_NOZORDER | SWP_NOACTIVATE)


def hide_window(hwnd: int) -> None:
    if IS_WINDOWS and hwnd:
        _user32.ShowWindow(hwnd, SW_HIDE)


def show_window(hwnd: int) -> None:
    if IS_WINDOWS and hwnd:
        _user32.ShowWindow(hwnd, SW_SHOW)


def raise_window(hwnd: int) -> None:
    if IS_WINDOWS and hwnd:
        _user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def close_window(hwnd: int) -> None:
    """Ask a foreign window to close (the plugin then leaves its editor loop)."""
    if IS_WINDOWS and hwnd:
        _user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def detach_window(hwnd: int) -> None:
    """Return a previously embedded window to the desktop (best effort)."""
    if IS_WINDOWS and hwnd:
        _user32.SetParent(hwnd, None)
