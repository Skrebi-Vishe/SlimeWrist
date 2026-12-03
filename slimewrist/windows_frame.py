# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Native Windows 10/11 sizing, caption drag, Aero Snap and snap layouts.

Custom client painting follows Microsoft's custom-frame guidance:
https://learn.microsoft.com/windows/win32/dwm/customframe
https://learn.microsoft.com/windows/apps/desktop/modernize/ui/apply-snap-layout-menu
No polling, manual drag geometry or global mouse hooks are used.
"""

import ctypes as C
import sys
from ctypes import wintypes as W

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QAbstractButton, QApplication

GWL_STYLE = -16
WS_POPUP = 0x80000000
NATIVE_STYLE = 0x00C00000 | 0x00040000 | 0x00080000 | 0x00020000 | 0x00010000
WM_NCCALCSIZE, WM_NCHITTEST, WM_GETMINMAXINFO = 0x83, 0x84, 0x24
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP = 0xA0, 0xA1, 0xA2
WM_NCLBUTTONDBLCLK, WM_NCRBUTTONUP, WM_NCMOUSELEAVE = 0xA3, 0xA5, 0x2A2
HTCLIENT, HTCAPTION, HTMINBUTTON, HTMAXBUTTON, HTCLOSE = 1, 2, 8, 9, 20
WM_MOUSEMOVE, WM_LBUTTONUP, WM_CANCELMODE, WM_CAPTURECHANGED = 0x200, 0x202, 0x1F, 0x215
BUTTONS = {HTMINBUTTON: 'btn_min', HTMAXBUTTON: 'btn_max', HTCLOSE: 'btn_close'}


class MINMAXINFO(C.Structure):
    _fields_ = [
        ('ptReserved', W.POINT),
        ('ptMaxSize', W.POINT),
        ('ptMaxPosition', W.POINT),
        ('ptMinTrackSize', W.POINT),
        ('ptMaxTrackSize', W.POINT),
    ]


class MONITORINFO(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('rcMonitor', W.RECT), ('rcWork', W.RECT), ('dwFlags', W.DWORD)]


class TRACKMOUSEEVENT(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('dwFlags', W.DWORD), ('hwndTrack', W.HWND), ('dwHoverTime', W.DWORD)]


def signed_point(lparam):
    """Screen coordinates can be negative on monitors to the left/above."""
    return C.c_short(lparam & 0xFFFF).value, C.c_short((lparam >> 16) & 0xFFFF).value


def edge_hit(x, y, width, height, border):
    left, right = x < border, x >= width - border
    top, bottom = y < border, y >= height - border
    return (
        13
        if top and left
        else 14
        if top and right
        else 16
        if bottom and left
        else 17
        if bottom and right
        else 12
        if top
        else 15
        if bottom
        else 10
        if left
        else 11
        if right
        else 0
    )


def maximized_geometry(work, monitor, border):
    # Windows keeps its invisible resize frame outside the work area. Content
    # must instead be clipped to rcWork in WM_NCCALCSIZE (both message forms).
    left, top, right, bottom = work
    mx, my, _, _ = monitor
    return left - mx - border, top - my - border, right - left + 2 * border, bottom - top + 2 * border


class WindowsFrame:
    def __init__(self, window):
        self.window = window
        self.enabled = sys.platform == 'win32' and QApplication.platformName() == 'windows'
        self.hwnd = None
        self._hover = None
        self._pressed_hit = 0
        self._borders = {}
        self.in_size_move = False
        if not self.enabled:
            return
        self.api = C.WinDLL('user32', use_last_error=True)
        suffix = 'PtrW' if C.sizeof(C.c_void_p) == 8 else 'W'
        self.get_style = getattr(self.api, 'GetWindowLong' + suffix)
        self.get_style.argtypes, self.get_style.restype = [W.HWND, C.c_int], C.c_ssize_t
        self.set_style = getattr(self.api, 'SetWindowLong' + suffix)
        self.set_style.argtypes, self.set_style.restype = [W.HWND, C.c_int, C.c_ssize_t], C.c_ssize_t
        self.api.SetWindowPos.argtypes = [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]
        self.api.SetWindowPos.restype = W.BOOL
        self.api.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        self.api.PostMessageW.restype = W.BOOL
        self.api.GetWindowRect.argtypes = [W.HWND, C.POINTER(W.RECT)]
        self.api.GetWindowRect.restype = W.BOOL
        self.api.ScreenToClient.argtypes = [W.HWND, C.POINTER(W.POINT)]
        self.api.ScreenToClient.restype = W.BOOL
        self.api.MonitorFromWindow.argtypes = [W.HWND, W.DWORD]
        self.api.MonitorFromWindow.restype = W.HANDLE
        self.api.GetMonitorInfoW.argtypes = [W.HANDLE, C.POINTER(MONITORINFO)]
        self.api.GetMonitorInfoW.restype = W.BOOL
        self.api.MonitorFromRect.argtypes = [C.POINTER(W.RECT), W.DWORD]
        self.api.MonitorFromRect.restype = W.HANDLE
        self.api.IsZoomed.argtypes = [W.HWND]
        self.api.IsZoomed.restype = W.BOOL
        if hasattr(self.api, 'GetDpiForWindow'):
            self.api.GetDpiForWindow.argtypes = [W.HWND]
            self.api.GetDpiForWindow.restype = W.UINT
        self.api.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
        self.api.DefWindowProcW.restype = C.c_ssize_t
        self.api.ClientToScreen.argtypes = [W.HWND, C.POINTER(W.POINT)]
        self.api.ClientToScreen.restype = W.BOOL
        self.api.SetCapture.argtypes, self.api.SetCapture.restype = [W.HWND], W.HWND
        self.api.ReleaseCapture.argtypes, self.api.ReleaseCapture.restype = [], W.BOOL
        self.api.GetCapture.argtypes, self.api.GetCapture.restype = [], W.HWND
        self.api.TrackMouseEvent.argtypes = [C.POINTER(TRACKMOUSEEVENT)]
        self.api.TrackMouseEvent.restype = W.BOOL
        if hasattr(self.api, 'GetSystemMetricsForDpi'):
            self.api.GetSystemMetricsForDpi.argtypes = [C.c_int, W.UINT]
            self.api.GetSystemMetricsForDpi.restype = C.c_int

    def install(self):
        if not self.enabled:
            return
        self.hwnd = int(self.window.winId())
        style = self.get_style(self.hwnd, GWL_STYLE) & 0xFFFFFFFF
        desired = (style | NATIVE_STYLE) & ~WS_POPUP
        if style == desired:
            return
        C.set_last_error(0)
        previous = self.set_style(self.hwnd, GWL_STYLE, desired)
        if not previous and C.get_last_error():
            raise C.WinError(C.get_last_error())
        # Recalculate once. Doing this on every move causes visible stutters.
        if not self.api.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x37):
            raise C.WinError(C.get_last_error())

    def _border(self):
        dpi = (
            self.api.GetDpiForWindow(self.hwnd) if self.hwnd and hasattr(self.api, 'GetDpiForWindow') else 0
        ) or round(self.window.devicePixelRatioF() * 96)
        if dpi not in self._borders:
            if hasattr(self.api, 'GetSystemMetricsForDpi'):
                size = self.api.GetSystemMetricsForDpi(32, dpi) + self.api.GetSystemMetricsForDpi(92, dpi)
            else:
                size = round(8 * dpi / 96)
            self._borders[dpi] = max(4, size)
        return self._borders[dpi]

    def hit_test(self, lparam):
        x, y = signed_point(lparam)
        rect = W.RECT()
        if not self.api.GetWindowRect(self.hwnd, C.byref(rect)):
            return HTCLIENT
        if not self.window.isMaximized() and not self.window.isFullScreen():
            hit = edge_hit(
                x - rect.left, y - rect.top, rect.right - rect.left, rect.bottom - rect.top, self._border()
            )
            if hit:
                return hit
        point = W.POINT(x, y)
        if not self.api.ScreenToClient(self.hwnd, C.byref(point)):
            return HTCLIENT
        dpr = self.window.devicePixelRatioF()
        local = QPoint(round(point.x / dpr), round(point.y / dpr))
        for name, hit in (('btn_min', HTMINBUTTON), ('btn_max', HTMAXBUTTON), ('btn_close', HTCLOSE)):
            button = getattr(self.window, name, None)
            if button is not None and button.isVisibleTo(self.window):
                if button.rect().contains(button.mapFrom(self.window, local)):
                    return hit
        child = self.window.childAt(local)
        while child is not None and child is not self.window:
            if isinstance(child, QAbstractButton):
                return HTCLIENT
            if child.property('systemTitleBar'):
                return HTCAPTION
            child = child.parentWidget()
        return HTCLIENT

    def _hover_button(self, hit):
        button = getattr(self.window, BUTTONS.get(hit, ''), None)
        if button is self._hover:
            return
        if self._hover is not None:
            self._hover.native_hover = False
            self._hover.update()
        self._hover = button
        if button is not None:
            button.native_hover = True
            button.update()
            track = TRACKMOUSEEVENT(C.sizeof(TRACKMOUSEEVENT), 0x12, self.hwnd, 0)  # LEAVE | NONCLIENT
            self.api.TrackMouseEvent(C.byref(track))

    def handle(self, message):
        if not self.enabled or not self.hwnd:
            return False, 0
        msg = W.MSG.from_address(int(message))
        if msg.message == 0x8427:
            self.window.refresh_backdrop()
            return True, 0
        if msg.message in (0x231, 0x232):  # WM_ENTERSIZEMOVE / WM_EXITSIZEMOVE
            self.in_size_move = msg.message == 0x231
        if msg.message == WM_NCCALCSIZE:
            # RECT is the first member of NCCALCSIZE_PARAMS, and also the whole
            # payload when wParam=FALSE. Never leave the native caption in that
            # second path or Qt caches a mismatching frame/client offset.
            if msg.lParam and self.api.IsZoomed(self.hwnd) and not self.window.isFullScreen():
                rect = C.cast(msg.lParam, C.POINTER(W.RECT)).contents
                monitor = self.api.MonitorFromRect(C.byref(rect), 2)
                info = MONITORINFO()
                info.cbSize = C.sizeof(info)
                if self.api.GetMonitorInfoW(monitor, C.byref(info)):
                    rect.left = max(rect.left, info.rcWork.left)
                    rect.top = max(rect.top, info.rcWork.top)
                    rect.right = min(rect.right, info.rcWork.right)
                    rect.bottom = min(rect.bottom, info.rcWork.bottom)
            return True, 0
        if msg.message == WM_GETMINMAXINFO:
            monitor = self.api.MonitorFromWindow(self.hwnd, 2)
            info = MONITORINFO()
            info.cbSize = C.sizeof(info)
            if self.api.GetMonitorInfoW(monitor, C.byref(info)):
                target = C.cast(msg.lParam, C.POINTER(MINMAXINFO)).contents
                r = info.rcWork
                m = info.rcMonitor
                x, y, w, h = maximized_geometry(
                    (r.left, r.top, r.right, r.bottom), (m.left, m.top, m.right, m.bottom), self._border()
                )
                target.ptMaxPosition.x = x
                target.ptMaxPosition.y = y
                target.ptMaxSize.x = w
                target.ptMaxSize.y = h
                dpr = self.window.devicePixelRatioF()
                target.ptMinTrackSize.x = round(self.window.minimumWidth() * dpr)
                target.ptMinTrackSize.y = round(self.window.minimumHeight() * dpr)
                return True, 0
        if msg.message == WM_NCHITTEST:
            return True, self.hit_test(msg.lParam)
        if msg.message in (WM_CANCELMODE, WM_CAPTURECHANGED):
            self._release_button(0)
        elif msg.message == WM_NCMOUSELEAVE:
            self._hover_button(0)
        elif msg.message == WM_NCMOUSEMOVE:
            self._hover_button(int(msg.wParam))
            # HTMAXBUTTON + default hover processing preserve Win11 snap layouts.
            return True, int(self.api.DefWindowProcW(self.hwnd, msg.message, msg.wParam, msg.lParam))
        if msg.message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONDBLCLK) and msg.wParam in BUTTONS:
            hit = int(msg.wParam)
            self._hover_button(hit)
            self._pressed_hit = hit
            button = getattr(self.window, BUTTONS[hit])
            button.native_pressed = True
            button.update()
            # Caption buttons are painted by Qt. DefWindowProc's native tracking
            # does not deliver QPushButton.clicked; bridge the complete click.
            # Capture also lets dragging outside cancel instead of leaving it down.
            self.api.SetCapture(self.hwnd)
            return True, 0
        if self._pressed_hit:
            if msg.message in (WM_MOUSEMOVE, WM_LBUTTONUP):
                x, y = signed_point(msg.lParam)
                point = W.POINT(x, y)
                if self.api.ClientToScreen(self.hwnd, C.byref(point)):
                    hit = self.hit_test((point.y & 0xFFFF) << 16 | (point.x & 0xFFFF))
                else:
                    hit = 0
                self._hover_button(hit)
                if msg.message == WM_LBUTTONUP:
                    self._release_button(hit)
                return True, 0
            if msg.message == WM_NCLBUTTONUP:
                self._release_button(self.hit_test(msg.lParam))
                return True, 0
        if (
            msg.message in (WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCLBUTTONDBLCLK, WM_NCRBUTTONUP)
            and msg.wParam == HTCAPTION
        ):
            # Keep native moving/snapping and the title's system menu.
            return True, int(self.api.DefWindowProcW(self.hwnd, msg.message, msg.wParam, msg.lParam))
        return False, 0

    def _release_button(self, hit):
        pressed, self._pressed_hit = self._pressed_hit, 0
        if not pressed:
            return
        button = getattr(self.window, BUTTONS[pressed])
        button.native_pressed = False
        button.update()
        if self.api.GetCapture() == self.hwnd:
            self.api.ReleaseCapture()
        if pressed == hit and button.isEnabled():
            button.click()
