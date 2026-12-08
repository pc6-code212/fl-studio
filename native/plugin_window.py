"""Floating window that hosts an embedded plugin editor."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, Qt, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

import embed


class _HostView(QWidget):
    resized = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self.setStyleSheet('background: #0b0c0e;')

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self.resized.emit(self.width(), self.height())


class PluginWindow(QFrame):
    """A child window inside the DAW that contains the real VST editor."""

    closed = Signal()

    HEADER_H = 30

    def __init__(self, title: str, hwnd: int, width: int, height: int,
                 parent=None):
        super().__init__(parent)
        self.setObjectName('panel')
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._hwnd = 0
        self._drag_offset: QPoint | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self._header = QFrame()
        self._header.setObjectName('panelHeader')
        self._header.setFixedHeight(self.HEADER_H)
        head = QHBoxLayout(self._header)
        head.setContentsMargins(10, 0, 6, 0)
        head.setSpacing(6)
        name = QLabel(title)
        name.setObjectName('panelTitle')
        tag = QLabel('VST · embedded')
        tag.setObjectName('panelHint')
        close = QPushButton('✕')
        close.setObjectName('winBtn')
        close.setProperty('close', True)
        close.setToolTip('Close editor (plugin keeps running)')
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self._hide_clicked)
        head.addWidget(name)
        head.addWidget(tag)
        head.addStretch(1)
        head.addWidget(close)
        outer.addWidget(self._header)

        self.view = _HostView(self)
        self.view.resized.connect(self._sync_size)
        outer.addWidget(self.view, 1)

        self._header.installEventFilter(self)
        self.set_editor(hwnd, width, height)

    @property
    def editor_hwnd(self) -> int:
        """Native handle of the embedded (foreign-process) editor container."""
        return self._hwnd

    # -- editor -------------------------------------------------------------
    def set_editor(self, hwnd: int, width: int, height: int) -> None:
        self.release()
        width = max(240, int(width))
        height = max(140, int(height))
        self._hwnd = int(hwnd)
        self.view.setFixedSize(width, height)
        self.setFixedSize(width + 2, height + self.HEADER_H + 2)
        self.view.winId()
        embed.embed_window(self._hwnd, int(self.view.winId()))
        embed.resize_window(self._hwnd, self.view.width(), self.view.height())

    def release(self) -> None:
        if self._hwnd and embed.is_valid(self._hwnd):
            embed.hide_window(self._hwnd)
            embed.detach_window(self._hwnd)
        self._hwnd = 0

    def _sync_size(self, width: int, height: int) -> None:
        if self._hwnd and embed.is_valid(self._hwnd):
            embed.resize_window(self._hwnd, width, height)

    def bring_to_front(self) -> None:
        self.raise_()
        if self._hwnd and embed.is_valid(self._hwnd):
            embed.raise_window(self._hwnd)

    def _hide_clicked(self) -> None:
        self.hide()
        self.closed.emit()

    # -- dragging -----------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._header:
            kind = event.type()
            if kind == QEvent.Type.MouseButtonPress and \
                    event.button() == Qt.MouseButton.LeftButton:
                self._drag_offset = (event.globalPosition().toPoint()
                                     - self.pos())
                self.raise_()
                self.bring_to_front()
                return True
            if kind == QEvent.Type.MouseMove and self._drag_offset is not None:
                if event.buttons() & Qt.MouseButton.LeftButton:
                    self._move_to(event.globalPosition().toPoint()
                                  - self._drag_offset)
                    return True
            if kind == QEvent.Type.MouseButtonRelease:
                self._drag_offset = None
        return super().eventFilter(obj, event)

    def _move_to(self, pos: QPoint) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        limit_x = parent.width() - self.width()
        limit_y = parent.height() - self.height()
        if limit_x < 0:
            limit_x = 0
        if limit_y < 0:
            limit_y = 0
        x = pos.x()
        y = pos.y()
        if x < 0:
            x = 0
        elif x > limit_x:
            x = limit_x
        if y < 0:
            y = 0
        elif y > limit_y:
            y = limit_y
        self.move(x, y)

    # -- lifecycle ----------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._hwnd and embed.is_valid(self._hwnd):
            embed.show_window(self._hwnd)
            embed.resize_window(self._hwnd, self.view.width(), self.view.height())
            embed.raise_window(self._hwnd)

    def hideEvent(self, event) -> None:  # noqa: N802
        if self._hwnd and embed.is_valid(self._hwnd):
            embed.hide_window(self._hwnd)
        super().hideEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        event.ignore()
        self.hide()
        self.closed.emit()

    def destroy_editor(self) -> None:
        self.release()
        self.hide()
        self.deleteLater()
