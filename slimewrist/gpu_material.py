# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Small typed C ABI for D3D11. No OpenVR init or capture on module import."""

import ctypes as C
import threading
from pathlib import Path

_api = None
_api_lock = threading.Lock()
F4 = C.c_float * 4
F96 = C.c_float * 96
FP = C.POINTER(C.c_float)


def api():
    global _api
    with _api_lock:
        if _api is None:
            dll = C.CDLL(str(Path(__file__).with_name('assets') / 'ambient_gpu.dll'))
            signatures = {
                'sw_gpu_version': ([], C.c_int),
                'sw_gpu_error': ([], C.c_char_p),
                'sw_thread_init': ([], C.c_int),
                'sw_thread_uninit': ([], None),
                'sw_gpu_create': ([C.c_int], C.c_void_p),
                'sw_gpu_destroy': ([C.c_void_p], None),
                'sw_gpu_device': ([C.c_void_p], C.c_void_p),
                'sw_gpu_sample': ([C.c_void_p, C.c_void_p, FP, FP, FP], C.c_int),
                'sw_wgc_open': ([C.c_void_p, C.c_void_p], C.c_void_p),
                'sw_wgc_close': ([C.c_void_p], None),
                'sw_wgc_sample': ([C.c_void_p, FP, FP], C.c_int),
                'sw_gpu_background': ([C.c_void_p, C.c_uint, C.c_uint, FP], C.c_void_p),
                'sw_gpu_background_field': ([C.c_void_p, C.c_uint, C.c_uint, FP], C.c_void_p),
                'sw_desktop_open': ([C.c_void_p, C.c_void_p, C.POINTER(C.c_long)], C.c_void_p),
                'sw_desktop_close': ([C.c_void_p], None),
                'sw_desktop_sample': ([C.c_void_p, FP, FP, FP, FP], C.c_int),
                'sw_cpu_render': ([C.c_uint, C.c_uint, C.c_float, FP, C.c_void_p], C.c_int),
                'sw_gpu_fixture': ([C.c_void_p, C.c_uint, C.c_uint, C.c_void_p], C.c_void_p),
                'sw_gpu_test_pixel': ([C.c_void_p, C.c_uint, C.c_uint, C.c_void_p], C.c_int),
            }
            for name, (arguments, result) in signatures.items():
                fn = getattr(dll, name)
                fn.argtypes = arguments
                fn.restype = result
            if dll.sw_gpu_version() != 3:
                raise RuntimeError('Unsupported ambient bridge version')
            _api = dll
        return _api


def failure(dll):
    return RuntimeError((dll.sw_gpu_error() or b'GPU unavailable').decode('utf-8', errors='replace'))


def decode_field(output):
    return tuple(
        tuple(round(max(0, min(1, output[k * 4 + c])) * 255, 3) for c in range(3))
        if output[k * 4 + 3] > 0.5
        else None
        for k in range(24)
    )


def average(values):
    colors = [v for v in (values or ()) if v is not None]
    return tuple(round(sum(v[c] for v in colors) / len(colors)) for c in range(3)) if colors else None


class GPU:
    def __init__(self, adapter=-1):
        self.api = api()
        self.handle = self.api.sw_gpu_create(adapter)
        if not self.handle:
            raise failure(self.api)

    @property
    def device(self):
        return self.api.sw_gpu_device(self.handle)

    def field(self, view, crop=(0, 0, 1, 1), exclude=(-2, -2, -1, -1)):
        out = F96()
        status = self.api.sw_gpu_sample(self.handle, view, F4(*crop), F4(*exclude), out)
        if status < 0:
            raise failure(self.api)
        return decode_field(out) if status else None

    def sample(self, view, crop=(0, 0, 1, 1), exclude=(-2, -2, -1, -1)):
        values = self.field(view, crop, exclude)
        return average(values)

    def background(self, size, rgb):
        from .ambient_field import ColorField

        if isinstance(rgb, ColorField):
            data = F96(*(v for color in rgb.colors for v in (*[c / 255 for c in color], 1)))
            pointer = self.api.sw_gpu_background_field(self.handle, *size, data)
        else:
            pointer = self.api.sw_gpu_background(
                self.handle, *size, (C.c_float * 3)(*(c / 255 for c in (rgb or (0, 0, 0))))
            )
        if not pointer:
            raise failure(self.api)
        return pointer

    def fixture(self, image):
        raw = image.convert('RGBA').tobytes()
        data = (C.c_char * len(raw)).from_buffer_copy(raw)
        pointer = self.api.sw_gpu_fixture(self.handle, *image.size, data)
        if not pointer:
            raise failure(self.api)
        return pointer

    def close(self):
        if self.handle:
            self.api.sw_gpu_destroy(self.handle)
            self.handle = None


class Capture:
    def __init__(self, gpu, hwnd):
        self.api = gpu.api
        self.handle = self.api.sw_wgc_open(gpu.handle, hwnd)
        if not self.handle:
            raise failure(self.api)

    def field(self, crop):
        out = F96()
        status = self.api.sw_wgc_sample(self.handle, F4(*crop), out)
        if status < 0:
            raise failure(self.api)
        return decode_field(out) if status else None

    def sample(self, crop):
        return average(self.field(crop))

    def close(self):
        if self.handle:
            self.api.sw_wgc_close(self.handle)
            self.handle = None


class DesktopCapture:
    def __init__(self, gpu, monitor):
        self.api = gpu.api
        rect = (C.c_long * 4)()
        self.handle = self.api.sw_desktop_open(gpu.handle, monitor, rect)
        if not self.handle:
            raise failure(self.api)
        self.rect = tuple(rect)

    def field(self, crop, mask):
        out = F96()
        actual = F4()
        status = self.api.sw_desktop_sample(self.handle, F4(*crop), F4(*mask), out, actual)
        if status < 0:
            raise failure(self.api)
        return (decode_field(out), tuple(actual)) if status else None

    def close(self):
        if self.handle:
            self.api.sw_desktop_close(self.handle)
            self.handle = None
