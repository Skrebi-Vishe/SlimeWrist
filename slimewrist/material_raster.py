# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Full-resolution opaque material, computed off the GUI thread; latest job only."""

import ctypes as C
import threading
import time
from dataclasses import dataclass

from .ambient_field import STRENGTH


@dataclass
class Raster:
    key: tuple
    size: tuple
    dpr: float
    pixels: bytearray


def job_key(field, size, dpr):
    # Ignore sub-visible sensor jitter. Precision in the rendered gradient is
    # retained; this key only decides WHEN a fresh image is worth generating.
    values = tuple(round((c - min(rgb)) * STRENGTH * 2) for rgb in field.colors for c in rgb)
    return size, round(dpr, 3), values


def render(field, size, dpr):
    from .gpu_material import F96, api, failure

    dll = api()
    w, h = size
    if w * h > 16_777_216:
        raise ValueError('Material surface is too large')
    pixels = bytearray(w * h * 4)
    data = (C.c_ubyte * len(pixels)).from_buffer(pixels)
    lights = F96(*(v for rgb in field.colors for v in (*[c / 255 for c in rgb], 1)))
    if dll.sw_cpu_render(w, h, dpr, lights, data) < 0:
        raise failure(dll)
    return Raster(job_key(field, size, dpr), size, dpr, pixels)


class Rasterizer:
    def __init__(self, notify):
        self.notify = notify
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.job = None
        self.thread = None
        self.closed = False
        self.last_key = None
        self.result = None
        self.notified = False
        self.stats = {'frames': 0, 'render_ms': 0.0, 'cpu_ms': 0.0, 'interval_ms': 0.0, 'error': ''}

    def request(self, field, size, dpr):
        if not size[0] or not size[1]:
            return None
        key = job_key(field, size, dpr)
        with self.lock:
            if self.closed:
                return key
            if key == self.last_key:
                return key
            self.last_key = key
            self.job = (field, size, dpr, key)
            if self.thread is None:
                self.thread = threading.Thread(target=self.run, name='material-raster', daemon=True)
                self.thread.start()
            self.wake.set()
        return key

    def run(self):
        deadline = 0.0
        while True:
            self.wake.wait()
            self.wake.clear()
            while True:
                with self.lock:
                    if self.closed:
                        return
                    pending = self.job
                if pending is None:
                    break
                delay = deadline - time.monotonic()
                if delay > 0:
                    self.wake.wait(delay)
                    self.wake.clear()
                    continue
                with self.lock:
                    job = self.job
                    self.job = None
                if job is None:
                    break
                field, size, dpr, _key = job
                start = time.monotonic()
                cpu = time.thread_time()
                try:
                    raster = render(field, size, dpr)
                    elapsed = time.monotonic() - start
                    used = time.thread_time() - cpu
                    # Deterministic pixel budget; GetThreadTimes is quantised
                    # to ~15.6 ms on some Windows systems and made pacing jump.
                    interval = max(1 / 15, min(0.5, size[0] * size[1] / 48_000_000))
                    self.stats.update(
                        frames=self.stats['frames'] + 1,
                        render_ms=elapsed * 1000,
                        cpu_ms=used * 1000,
                        interval_ms=interval * 1000,
                        error='',
                    )
                    with self.lock:
                        if self.closed:
                            return
                        obsolete = self.job is not None and self.job[1:3] != (size, dpr)
                    if not obsolete:
                        with self.lock:
                            self.result = raster
                            notify = not self.notified
                            self.notified = True
                        if notify:
                            self.notify(None)
                    deadline = start + interval
                except Exception as exc:
                    self.stats['error'] = str(exc)
                    deadline = time.monotonic() + 0.2

    def pause(self):
        with self.lock:
            self.job = None
            self.last_key = None
        self.wake.set()

    def take(self):
        with self.lock:
            result = self.result
            self.result = None
            self.notified = False
        return result

    def close(self):
        with self.lock:
            self.closed = True
            self.job = None
            self.result = None
        self.wake.set()  # Never block closing the GUI.
