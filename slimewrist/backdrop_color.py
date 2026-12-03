# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Read tiny, already-composited patches OUTSIDE our opaque window.

Never ask another application to repaint. No window hiding, style changes,
capture exclusion, screen writes or saved screenshots. WGC remains opt-in.
"""

import ctypes as C
import threading
import time
from collections import OrderedDict
from contextlib import ExitStack, contextmanager
from ctypes import wintypes as W

from PIL import Image

from . import log
from .ambient_field import COLS, ROWS, ColorField, field_from_samples, smooth, uniform


def tint_offset(rgb):
    if rgb is None:
        return (0, 0, 0)
    luminance = sum(c * w for c, w in zip(rgb, (0.2126, 0.7152, 0.0722)))
    return tuple(round(max(-8, min(8, (c - luminance) * 0.09))) for c in rgb)


def probes(rect):
    x, y, right, bottom = rect
    return [
        (round(x + (right - x) * (col + 0.5) / 5), round(y + (bottom - y) * (row + 0.5) / 3))
        for row in range(3)
        for col in range(5)
    ]


def ambient_regions(rect, monitors):
    """36–80 small patches outside the window/shadow, clipped to real monitors."""
    x, y, right, bottom = rect
    points = []
    columns = max(10, min(24, round((right - x) / 64)))
    rows = max(8, min(16, round((bottom - y) / 64)))
    for col in range(columns):
        px = round(x + (right - x) * (col + 0.5) / columns)
        points.extend(((px, y - 32), (px, bottom + 32)))
    for row in range(rows):
        py = round(y + (bottom - y) * (row + 0.5) / rows)
        points.extend(((x - 32, py), (right + 32, py)))
    return [
        (px - 4, py - 4, 8, 8)
        for px, py in points
        if any(mx <= px - 4 and my <= py - 4 and px + 4 <= mr and py + 4 <= mb for mx, my, mr, mb in monitors)
    ]


class BITMAPINFOHEADER(C.Structure):
    _fields_ = [
        ('biSize', W.DWORD),
        ('biWidth', W.LONG),
        ('biHeight', W.LONG),
        ('biPlanes', W.WORD),
        ('biBitCount', W.WORD),
        ('biCompression', W.DWORD),
        ('biSizeImage', W.DWORD),
        ('biXPelsPerMeter', W.LONG),
        ('biYPelsPerMeter', W.LONG),
        ('biClrUsed', W.DWORD),
        ('biClrImportant', W.DWORD),
    ]


class MONITORINFO(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('rcMonitor', W.RECT), ('rcWork', W.RECT), ('dwFlags', W.DWORD)]


class NativeBackdrop:
    def __init__(self):
        self.api = C.WinDLL('user32', use_last_error=True)
        self.gdi = C.WinDLL('gdi32', use_last_error=True)
        self.dwm = C.WinDLL('dwmapi')
        self.buffers = OrderedDict()
        self._monitors = []
        self._monitor_until = 0.0
        signatures = (
            (self.api, 'GetWindow', [W.HWND, W.UINT], W.HWND),
            (self.api, 'IsWindowVisible', [W.HWND], W.BOOL),
            (self.api, 'IsIconic', [W.HWND], W.BOOL),
            (self.api, 'GetWindowRect', [W.HWND, C.POINTER(W.RECT)], W.BOOL),
            (self.api, 'GetWindowThreadProcessId', [W.HWND, C.POINTER(W.DWORD)], W.DWORD),
            (self.api, 'GetDC', [W.HWND], W.HDC),
            (self.api, 'ReleaseDC', [W.HWND, W.HDC], C.c_int),
            (self.gdi, 'CreateCompatibleDC', [W.HDC], W.HDC),
            (
                self.gdi,
                'CreateDIBSection',
                [W.HDC, C.c_void_p, W.UINT, C.POINTER(C.c_void_p), W.HANDLE, W.DWORD],
                W.HBITMAP,
            ),
            (self.gdi, 'SelectObject', [W.HDC, W.HANDLE], W.HANDLE),
            (self.gdi, 'DeleteObject', [W.HANDLE], W.BOOL),
            (self.gdi, 'DeleteDC', [W.HDC], W.BOOL),
            (self.gdi, 'GdiFlush', [], W.BOOL),
            (
                self.gdi,
                'BitBlt',
                [W.HDC, C.c_int, C.c_int, C.c_int, C.c_int, W.HDC, C.c_int, C.c_int, W.DWORD],
                W.BOOL,
            ),
            (self.gdi, 'CreateRectRgn', [C.c_int, C.c_int, C.c_int, C.c_int], W.HANDLE),
            (self.gdi, 'CombineRgn', [W.HANDLE, W.HANDLE, W.HANDLE, C.c_int], C.c_int),
            (self.gdi, 'SelectClipRgn', [W.HDC, W.HANDLE], C.c_int),
            (self.dwm, 'DwmGetWindowAttribute', [W.HWND, W.DWORD, C.c_void_p, W.DWORD], C.c_long),
        )
        self._monitor_proc = C.WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, C.POINTER(W.RECT), W.LPARAM)
        self.api.EnumDisplayMonitors.argtypes = [W.HDC, C.POINTER(W.RECT), self._monitor_proc, W.LPARAM]
        self.api.EnumDisplayMonitors.restype = W.BOOL
        for api, name, args, result in signatures:
            fn = getattr(api, name)
            fn.argtypes = args
            fn.restype = result

    def rect(self, hwnd):
        rect = W.RECT()
        if self.api.GetWindowRect(hwnd, C.byref(rect)):
            return (rect.left, rect.top, rect.right, rect.bottom)

    @contextmanager
    def _bitmap(self, width, height):
        dc = self.gdi.CreateCompatibleDC(None)
        if not dc:
            yield None, None
            return
        bitmap = old = None
        try:
            header = BITMAPINFOHEADER()
            header.biSize = C.sizeof(header)
            header.biWidth = width
            header.biHeight = -height
            header.biPlanes = 1
            header.biBitCount = 32
            pixels = C.c_void_p()
            bitmap = self.gdi.CreateDIBSection(dc, C.byref(header), 0, C.byref(pixels), None, 0)
            if not bitmap or not pixels.value:
                yield None, None
                return
            old = self.gdi.SelectObject(dc, bitmap)
            if not old or old == C.c_void_p(-1).value:
                old = None
                yield None, None
                return
            yield dc, pixels
        finally:
            if old:
                self.gdi.SelectObject(dc, old)
            if bitmap:
                self.gdi.DeleteObject(bitmap)
            self.gdi.DeleteDC(dc)

    def close(self):
        for entry in self.buffers.values():
            entry[1].close()
        self.buffers.clear()

    def monitors(self):
        if time.monotonic() >= self._monitor_until:
            found = []

            @self._monitor_proc
            def collect(handle, dc, area, data):
                r = area.contents
                found.append((r.left, r.top, r.right, r.bottom))
                return True

            if self.api.EnumDisplayMonitors(None, None, collect, 0):
                self._monitors = found
            self._monitor_until = time.monotonic() + 1.0
        return self._monitors

    def read_regions(self, source, regions, *, colors=False):
        if not regions:
            return None
        # ONE readback, clipped to the small perimeter patches. Separate screen
        # BitBlt calls each incur a compositor synchronization on Windows 10.
        left = min(r[0] for r in regions)
        top = min(r[1] for r in regions)
        width = max(x + w for x, y, w, h in regions) - left
        height = max(y + h for x, y, w, h in regions) - top
        if width <= 0 or height <= 0 or width * height > 16_777_216:
            return None
        relative = tuple((x - left, y - top, w, h) for x, y, w, h in regions)
        key = (width, height, relative)
        entry = self.buffers.get(key)
        if entry is None:
            stack = ExitStack()
            dc, pixels = stack.enter_context(self._bitmap(width, height))
            if not dc:
                stack.close()
                return None
            clip = self.gdi.CreateRectRgn(0, 0, 0, 0)
            if not clip:
                stack.close()
                return None
            try:
                for x, y, w, h in relative:
                    patch = self.gdi.CreateRectRgn(x, y, x + w, y + h)
                    if not patch:
                        stack.close()
                        return None
                    try:
                        if not self.gdi.CombineRgn(clip, clip, patch, 2):
                            stack.close()
                            return None
                    finally:
                        self.gdi.DeleteObject(patch)
                if not self.gdi.SelectClipRgn(dc, clip):
                    stack.close()
                    return None
            finally:
                self.gdi.DeleteObject(clip)  # SelectClipRgn owns a copy.
            entry = (width, stack, dc, pixels)
            self.buffers[key] = entry
            while len(self.buffers) > 2:
                self.buffers.popitem(last=False)[1][1].close()
        self.buffers.move_to_end(key)
        _, _, destination, pixels = entry
        if not self.gdi.BitBlt(destination, 0, 0, width, height, source, left, top, 0x00CC0020):
            return None
        self.gdi.GdiFlush()
        # Read only the chosen patch rows, never our panel/intervening pixels.
        raw = b''.join(
            C.string_at(pixels.value + ((y + row) * width + x) * 4, w * 4)
            for x, y, w, h in relative
            for row in range(h)
        )
        with Image.frombytes('RGB', (8, len(regions) * 8), raw, 'raw', 'BGRX') as image:
            if colors:
                with image.resize((1, len(regions)), Image.Resampling.BOX) as reduced:
                    return tuple(reduced.getpixel((0, i)) for i in range(len(regions)))
            with image.resize((1, 1), Image.Resampling.BOX) as average:
                return average.getpixel((0, 0))

    def layers(self, hwnd, rect):
        points = probes(rect)
        owner = W.DWORD()
        self.api.GetWindowThreadProcessId(hwnd, C.byref(owner))
        assigned = {}
        remaining = set(range(len(points)))
        current = self.api.GetWindow(hwnd, 2)  # GW_HWNDNEXT: windows BELOW ours only.
        for _ in range(256):
            if not current or not remaining:
                break
            pid = W.DWORD()
            self.api.GetWindowThreadProcessId(current, C.byref(pid))
            cloaked = W.DWORD()
            self.dwm.DwmGetWindowAttribute(current, 14, C.byref(cloaked), C.sizeof(cloaked))
            area = self.rect(current)
            if (
                pid.value != owner.value
                and area
                and not cloaked.value
                and self.api.IsWindowVisible(current)
                and not self.api.IsIconic(current)
            ):
                indices = [
                    i
                    for i in remaining
                    if area[0] <= points[i][0] < area[2] and area[1] <= points[i][1] < area[3]
                ]
                if indices:
                    assigned[int(current)] = (area, indices)
                    remaining.difference_update(indices)
            current = self.api.GetWindow(current, 2)
        return sorted(assigned.items(), key=lambda x: -len(x[1][1]))[:2]

    def sample(self, hwnd, rect):
        regions = ambient_regions(rect, self.monitors())
        if not regions:
            return None  # Maximized: no visible surroundings to read.
        screen = self.api.GetDC(None)
        if not screen:
            return None
        try:
            colors = self.read_regions(screen, regions, colors=True)
        finally:
            self.api.ReleaseDC(None, screen)
        if not colors:
            return None
        x, y, right, bottom = rect
        samples = [
            (
                max(0, min(1, (rx + 4 - x) / max(1, right - x))),
                max(0, min(1, (ry + 4 - y) / max(1, bottom - y))),
                color,
            )
            for (rx, ry, w, h), color in zip(regions, colors)
        ]
        return field_from_samples(samples)


class GPUBackdrop(NativeBackdrop):
    """Explicit experimental WGC mode; Windows may draw its capture border."""

    def __init__(self):
        super().__init__()
        from .gpu_material import GPU, api

        self.api_gpu = api()
        self.com = bool(self.api_gpu.sw_thread_init())
        self.gpu = None
        self.captures = {}
        self.colors = {}
        self.unavailable = set()
        try:
            self.gpu = GPU()
        except Exception:
            if self.com:
                self.api_gpu.sw_thread_uninit()
            raise

    def sample(self, hwnd, rect):
        from .gpu_material import Capture

        layers = self.layers(hwnd, rect)
        active = {key for key, _ in layers}
        self.unavailable.intersection_update(active)
        for key in list(self.captures):
            if key not in active:
                self.captures.pop(key).close()
                self.colors.pop(key, None)
        samples = []
        points = probes(rect)
        for window, (area, indices) in layers:
            w, h = area[2] - area[0], area[3] - area[1]
            xs = [points[i][0] for i in indices]
            ys = [points[i][1] for i in indices]
            rx = (rect[2] - rect[0]) / 10
            ry = (rect[3] - rect[1]) / 6
            crop = (
                max(0, (min(xs) - rx - area[0]) / w),
                max(0, (min(ys) - ry - area[1]) / h),
                min(1, (max(xs) + rx - area[0]) / w),
                min(1, (max(ys) + ry - area[1]) / h),
            )
            if window not in self.captures and window not in self.unavailable:
                try:
                    self.captures[window] = Capture(self.gpu, window)
                except RuntimeError:
                    self.unavailable.add(window)
            if window in self.unavailable:
                continue
            try:
                color = self.captures[window].field(crop)
            except RuntimeError:
                self.captures.pop(window).close()
                self.colors.pop(window, None)
                self.unavailable.add(window)
                continue
            if color is not None:
                self.colors[window] = color
            color = self.colors.get(window)
            if color is not None:
                for index, rgb in enumerate(color):
                    if rgb is None:
                        continue
                    u = (index % COLS + 0.5) / COLS
                    v = (index // COLS + 0.5) / ROWS
                    px = area[0] + (crop[0] + u * (crop[2] - crop[0])) * w
                    py = area[1] + (crop[1] + v * (crop[3] - crop[1])) * h
                    nearest = min(
                        range(len(points)), key=lambda i: (points[i][0] - px) ** 2 + (points[i][1] - py) ** 2
                    )
                    if nearest not in indices:
                        continue
                    samples.append(
                        (
                            max(0, min(1, (px - rect[0]) / max(1, rect[2] - rect[0]))),
                            max(0, min(1, (py - rect[1]) / max(1, rect[3] - rect[1]))),
                            rgb,
                        )
                    )
        return field_from_samples(samples) if samples else super().sample(hwnd, rect)

    def close(self):
        for capture in self.captures.values():
            capture.close()
        self.captures.clear()
        if self.gpu:
            self.gpu.close()
            self.gpu = None
        if self.com:
            self.api_gpu.sw_thread_uninit()
            self.com = False
        super().close()


class DXGIBackdrop(NativeBackdrop):
    """Default: asynchronous GPU desktop sampling; no WGC border or GDI sync."""

    def __init__(self):
        super().__init__()
        from .gpu_material import GPU

        self.gpu = GPU()
        self.captures = {}
        self.failed = {}
        self.latest = {}
        self.previous = {}
        self.fallback_at = 0.0
        self.fallback_color = None
        self.api.MonitorFromRect.argtypes = [C.POINTER(W.RECT), W.DWORD]
        self.api.MonitorFromRect.restype = W.HANDLE
        self.api.GetMonitorInfoW.argtypes = [W.HANDLE, C.POINTER(MONITORINFO)]
        self.api.GetMonitorInfoW.restype = W.BOOL

    def sample(self, hwnd, rect):
        from .gpu_material import DesktopCapture

        x, y, right, bottom = rect
        now = time.monotonic()
        samples = []
        active = set()
        monitors = [
            m
            for m in self.monitors()
            if m[0] < right + 96 and m[2] > x - 96 and m[1] < bottom + 96 and m[3] > y - 96
        ][:2]
        for bounds in monitors:
            area = W.RECT(*bounds)
            monitor = self.api.MonitorFromRect(C.byref(area), 2)
            active.add(monitor)
            if monitor not in self.captures and now >= self.failed.get(monitor, 0):
                try:
                    self.captures[monitor] = DesktopCapture(self.gpu, monitor)
                except RuntimeError:
                    self.failed[monitor] = now + 3.0
            capture = self.captures.get(monitor)
            if capture is None:
                continue
            left, top, mr, mb = capture.rect
            w, h = mr - left, mb - top
            info = MONITORINFO()
            info.cbSize = C.sizeof(info)
            work = (
                info.rcWork if self.api.GetMonitorInfoW(monitor, C.byref(info)) else W.RECT(left, top, mr, mb)
            )
            crop = (
                (max(work.left, x - 96) - left) / w,
                (max(work.top, y - 96) - top) / h,
                (min(work.right, right + 96) - left) / w,
                (min(work.bottom, bottom + 96) - top) / h,
            )
            if crop[2] <= crop[0] or crop[3] <= crop[1]:
                continue
            old = self.previous.get(monitor, rect)
            self.previous[monitor] = rect
            mask = (
                (min(x, old[0]) - 24 - left) / w,
                (min(y, old[1]) - 24 - top) / h,
                (max(right, old[2]) + 24 - left) / w,
                (max(bottom, old[3]) + 24 - top) / h,
            )
            try:
                result = capture.field(crop, mask)
            except RuntimeError:
                self.captures.pop(monitor).close()
                self.latest.pop(monitor, None)
                self.failed[monitor] = now + 1.0
                continue
            if result is not None:
                self.latest[monitor] = result
            values, used_crop = self.latest.get(monitor, (None, crop))
            if values is None:
                continue
            for index, rgb in enumerate(values):
                if rgb is None:
                    continue
                px = left + (used_crop[0] + (index % COLS + 0.5) / COLS * (used_crop[2] - used_crop[0])) * w
                py = top + (used_crop[1] + (index // COLS + 0.5) / ROWS * (used_crop[3] - used_crop[1])) * h
                u = (px - x) / max(1, right - x)
                v = (py - y) / max(1, bottom - y)
                if 0 < u < 1 and 0 < v < 1:
                    side = min((u, 'l'), (1 - u, 'r'), (v, 't'), (1 - v, 'b'))[1]
                    if side == 'l':
                        u = 0
                    elif side == 'r':
                        u = 1
                    elif side == 't':
                        v = 0
                    else:
                        v = 1
                samples.append((max(0, min(1, u)), max(0, min(1, v)), rgb))
        for monitor in list(self.captures):
            if monitor not in active:
                self.captures.pop(monitor).close()
                self.latest.pop(monitor, None)
                self.previous.pop(monitor, None)
        if samples:
            return field_from_samples(samples)
        if self.captures:
            return None  # GPU warm-up or no visible surroundings.
        # Remote desktops/other adapters/duplication limits: conservative safe
        # fallback. Never turn a failure into frequent synchronous GDI readbacks.
        if now >= self.fallback_at:
            self.fallback_color = super().sample(hwnd, rect)
            self.fallback_at = now + 0.2
        return self.fallback_color

    def close(self):
        for capture in self.captures.values():
            capture.close()
        self.captures.clear()
        self.gpu.close()
        super().close()


class ConservativeBackdrop(NativeBackdrop):
    def __init__(self):
        super().__init__()
        self.next_sample = 0.0
        self.cached = None

    def sample(self, hwnd, rect):
        now = time.monotonic()
        if now >= self.next_sample:
            self.cached = super().sample(hwnd, rect)
            self.next_sample = now + 0.2
        return self.cached


class BackdropSampler:
    """Single worker, latest request only, 20 Hz target with a adaptive CPU budget."""

    def __init__(self, source_factory=None, notify=None):
        self._factory = source_factory
        self._notify = notify
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread = None
        self._closed = False
        self._busy = False
        self._job = None
        self._result = None
        self._backend = None
        self.stats = {'samples': 0, 'duration_ms': 0.0, 'interval_ms': 50.0, 'error': ''}

    def request(self, hwnd, rect, backend='balanced'):
        with self._lock:
            if self._closed:
                return
            idle = self._job is None
            self._job = (hwnd, rect, backend)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, name='backdrop-colour', daemon=True)
                self._thread.start()
            if idle:
                self._wake.set()

    def take(self, rect):
        with self._lock:
            result = self._result
            self._result = None
        if not result or time.monotonic() - result[2] > 0.25:
            return None
        previous = result[0]
        # During native drag, pixels necessarily belong to the immediately
        # preceding position. Do not discard every moving frame as "stale".
        if max(abs(a - b) for a, b in zip(previous, rect)) > 512:
            return None
        return result[:2]

    def pause(self):
        with self._lock:
            self._job = None
            self._result = None
        self._wake.set()

    def _run(self):
        source = None
        backend = None
        previous = None
        try:
            while True:
                with self._lock:
                    if self._closed:
                        return
                    job = self._job
                if job is None:
                    if source is not None:
                        getattr(source, 'close', lambda: None)()
                        source = None
                    self._wake.wait()
                    self._wake.clear()
                    continue
                hwnd, rect, requested_backend = job
                started = time.monotonic()
                color = None
                try:
                    if source is None or requested_backend != backend:
                        if source is not None:
                            getattr(source, 'close', lambda: None)()
                        source = None
                        backend = requested_backend
                        if self._factory:
                            source = self._factory()
                        else:
                            try:
                                source = GPUBackdrop() if backend == 'gpu' else DXGIBackdrop()
                            except Exception as e:  # no capture on this PC: a plain backdrop
                                log.once("Захват фона окна", e)
                                source = ConservativeBackdrop()
                    with self._lock:
                        self._busy = True
                    color = source.sample(hwnd, rect)
                    if isinstance(color, ColorField):
                        color = smooth(previous, color)
                        previous = color
                    elif color is None and isinstance(previous, ColorField):
                        color = smooth(previous, uniform())
                        previous = color
                except Exception as exc:
                    self.stats['error'] = str(exc)
                    if source is None and backend == 'gpu':
                        source = ConservativeBackdrop()
                elapsed = time.monotonic() - started
                # 50 ms nominal; back off on slow capture/readback.
                interval = max(0.05, min(1.0, elapsed * 12))
                with self._lock:
                    self._busy = False
                    if self._closed:
                        return
                    self.stats.update(
                        samples=self.stats['samples'] + 1,
                        duration_ms=elapsed * 1000,
                        interval_ms=interval * 1000,
                    )
                    if self._job is not None:
                        self._result = (rect, color, time.monotonic())
                if self._notify:
                    try:
                        self._notify()
                    except Exception as e:
                        log.once("Сигнал о новом цвете фона", e)
                # Requests overwrite geometry, not this pacing deadline.
                deadline = started + interval
                while time.monotonic() < deadline:
                    self._wake.wait(deadline - time.monotonic())
                    self._wake.clear()
                    with self._lock:
                        if self._closed or self._job is None:
                            break
        finally:
            if source is not None:
                getattr(source, 'close', lambda: None)()

    def close(self):
        with self._lock:
            self._closed = True
            self._result = None
        self._wake.set()  # Never join a potentially unresponsive third-party render.
