"""Keep the computer keyboard on the DAW even after using an embedded editor.

Each plugin editor is a window owned by another process that we reparent into a
Qt widget. Clicking its controls moves the OS keyboard focus onto that foreign
window (or its thread), so ``QApplication`` stops receiving key presses and the
computer keyboard piano goes silent until the user clicks the DAW again.

``FocusGuard`` reproduces that click automatically. It watches the threads that
own the embedded editor windows: when the DAW is the foreground window but one
of those editor threads holds keyboard focus, it hands focus back to the DAW.
Plugin popup menus (e.g. an open preset dropdown) are their own foreground
window, so they are left untouched and still work normally.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys

from PySide6.QtCore import QObject, QTimer

IS_WINDOWS = sys.platform == 'win32'

INTERVAL_MS = 60


def should_restore(fg_pid: int, focus_pid: int, our_pid: int) -> bool:
    """Return True when focus must be pulled back from a foreign editor window.

    Only act when our own window is in front (never while a plugin popup menu or
    another app is in front) and some *other* process holds the keyboard focus.
    """
    if fg_pid != our_pid:
        return False
    return focus_pid != 0 and focus_pid != our_pid


if IS_WINDOWS:
    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32

    class GUITHREADINFO(ctypes.Structure):
        _fields_ = [
            ('cbSize', wt.DWORD),
            ('flags', wt.DWORD),
            ('hwndActive', wt.HWND),
            ('hwndFocus', wt.HWND),
            ('hwndCapture', wt.HWND),
            ('hwndMenuOwner', wt.HWND),
            ('hwndMoveSize', wt.HWND),
            ('hwndCaret', wt.HWND),
            ('rcCaret', wt.RECT),
        ]

    _user32.GetForegroundWindow.restype = wt.HWND
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _user32.SetFocus.argtypes = [wt.HWND]
    _user32.SetFocus.restype = wt.HWND
    _user32.GetWindowThreadProcessId.argtypes = [
        wt.HWND, ctypes.POINTER(wt.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wt.DWORD
    _user32.GetGUIThreadInfo.argtypes = [
        wt.DWORD, ctypes.POINTER(GUITHREADINFO)]
    _user32.GetGUIThreadInfo.restype = wt.BOOL
    _user32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
    _user32.AttachThreadInput.restype = wt.BOOL
    _kernel32.GetCurrentThreadId.restype = wt.DWORD

    def _pid_of(hwnd: int) -> int:
        if not hwnd:
            return 0
        pid = wt.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)

    def _thread_of(hwnd: int) -> int:
        if not hwnd:
            return 0
        pid = wt.DWORD()
        return int(_user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid)))

    def _focused_hwnd(thread: int) -> int:
        info = GUITHREADINFO()
        info.cbSize = ctypes.sizeof(GUITHREADINFO)
        if _user32.GetGUIThreadInfo(thread, ctypes.byref(info)):
            return int(info.hwndFocus or 0)
        return 0

    def _mouse_down() -> bool:
        # Never steal focus mid-drag (e.g. moving a slider in the editor).
        return any(_user32.GetAsyncKeyState(vk) & 0x8000
                   for vk in (0x01, 0x02, 0x04))


class FocusGuard(QObject):
    """QTimer that returns keyboard focus to ``window`` from embedded editors."""

    def __init__(self, window, active=None, foreign_windows=None,
                 on_restore=None):
        super().__init__(window)
        self._window = window
        self._active = active
        self._foreign_windows = foreign_windows or (lambda: [])
        self._on_restore = on_restore
        self._timer = QTimer(self)
        self._timer.setInterval(INTERVAL_MS)
        self._timer.timeout.connect(self._tick)
        if IS_WINDOWS:
            self._timer.start()

    def _tick(self) -> None:
        if self._active is not None and not self._active():
            return
        try:
            self._restore_if_stolen()
        except Exception:  # noqa: BLE001
            pass

    def _restore_if_stolen(self) -> None:
        try:
            target = int(self._window.winId())
        except Exception:  # noqa: BLE001
            return
        if not target:
            return
        fg = int(_user32.GetForegroundWindow() or 0)
        if not fg:
            return
        our_pid = _pid_of(target)
        fg_pid = _pid_of(fg)
        # Never touch focus while a plugin popup menu (its own foreground
        # window) or another application is in front.
        if fg_pid != our_pid:
            return
        if _mouse_down():
            return
        for hwnd in self._foreign_windows():
            if not hwnd:
                continue
            thread = _thread_of(hwnd)
            if not thread:
                continue
            focus = _focused_hwnd(thread)
            if not should_restore(fg_pid, _pid_of(focus), our_pid):
                continue
            self._reclaim(target, thread)
            return

    def _reclaim(self, target: int, foreign_thread: int) -> None:
        our_thread = _kernel32.GetCurrentThreadId()
        if foreign_thread == our_thread:
            _user32.SetFocus(target)
            self._notify_restored()
            return
        attached = _user32.AttachThreadInput(foreign_thread, our_thread, True)
        try:
            _user32.SetFocus(target)
        finally:
            if attached:
                _user32.AttachThreadInput(foreign_thread, our_thread, False)
        self._notify_restored()

    def _notify_restored(self) -> None:
        if self._on_restore is not None:
            self._on_restore()
