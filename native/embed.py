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
    _user32.IsWindow.argtypes = [ctypes.c_void_p]
    _user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
    _user32.GetClientRect.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.RECT)]
    _user32.GetWindowThreadProcessId.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]


def _window_text(hwnd: int) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _class_name(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buffer, 256)
    return buffer.value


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


def detach_window(hwnd: int) -> None:
    """Return a previously embedded window to the desktop (best effort)."""
    if IS_WINDOWS and hwnd:
        _user32.SetParent(hwnd, None)
