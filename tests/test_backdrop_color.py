"""Bounded chroma and the asynchronous sampler's concurrency/shutdown contract."""

import ctypes as C
import threading
import time
import unittest
from ctypes import wintypes as W
from unittest.mock import patch

from slimewrist.backdrop_color import (
    BackdropSampler,
    DXGIBackdrop,
    GPUBackdrop,
    NativeBackdrop,
    ambient_regions,
    probes,
    tint_offset,
)


class TestBackdropColor(unittest.TestCase):
    def test_unsupported_gpu_window_falls_back_without_reopening_each_frame(self):
        source = GPUBackdrop.__new__(GPUBackdrop)
        source.gpu = object()
        source.captures = {}
        source.colors = {}
        source.unavailable = set()
        source.layers = lambda *args: [(20, ((0, 0, 1000, 600), list(range(15))))]
        with (
            patch.object(NativeBackdrop, 'sample', return_value=None) as fallback,
            patch('slimewrist.gpu_material.Capture', side_effect=RuntimeError('unsupported')) as factory,
        ):
            for _ in range(5):
                self.assertIsNone(source.sample(10, (0, 0, 1000, 600)))
            self.assertEqual(factory.call_count, 1)
            fallback.return_value = (20, 180, 70)
            self.assertEqual(source.sample(10, (0, 0, 1000, 600)), (20, 180, 70))

    def test_read_only_source_never_sends_render_messages_to_another_window(self):
        class API:
            def GetDC(self, hwnd):
                self.hwnd = hwnd
                return 42

            def ReleaseDC(self, hwnd, dc):
                self.released = (hwnd, dc)

            def __getattr__(self, name):
                raise AssertionError('Unexpected window interaction: ' + name)

        source = NativeBackdrop.__new__(NativeBackdrop)
        source.api = API()
        source.monitors = lambda: [(-1920, 0, 0, 1080), (0, 0, 1920, 1080)]
        captured = []
        source.read_regions = lambda dc, regions, **kwargs: (
            captured.extend(regions) or ((20, 180, 70),) * len(regions)
        )
        self.assertEqual(source.sample(10, (100, 100, 1100, 800)).average, (20, 180, 70))
        self.assertIsNone(source.api.hwnd)
        self.assertEqual(source.api.released, (None, 42))
        self.assertGreater(len(captured), 36)
        self.assertTrue(all(x + w <= 100 or x >= 1100 or y + h <= 100 or y >= 800 for x, y, w, h in captured))
        import inspect

        runtime = (
            inspect.getsource(NativeBackdrop)
            + inspect.getsource(GPUBackdrop)
            + inspect.getsource(DXGIBackdrop)
        )
        for forbidden in ('PrintWindow', 'SendMessage', 'SetWindowPos', 'ShowWindow', 'SetWindowLong'):
            self.assertNotIn(forbidden, runtime)

    def test_ambient_regions_never_read_our_panel_or_monitor_gaps(self):
        monitors = [(-1920, -1080, 0, 0), (0, 0, 1920, 1080)]
        for rect in ((-1900, -1000, -100, -100), (-200, -200, 100, 100), (0, 0, 1920, 1080)):
            for x, y, w, h in ambient_regions(rect, monitors):
                self.assertTrue(
                    any(mx <= x and my <= y and x + w <= mr and y + h <= mb for mx, my, mr, mb in monitors)
                )
                self.assertFalse(x < rect[2] and x + w > rect[0] and y < rect[3] and y + h > rect[1])
        self.assertEqual(ambient_regions((0, 0, 1920, 1080), [(0, 0, 1920, 1080)]), [])

    def test_only_chroma_affects_the_original_material(self):
        for value in (0, 40, 128, 255):
            self.assertEqual(tint_offset((value,) * 3), (0, 0, 0))
        for color in ((255, 0, 0), (0, 255, 0), (0, 0, 255)):
            offset = tint_offset(color)
            self.assertTrue(all(abs(c) <= 8 for c in offset))
            self.assertGreater(offset[color.index(255)], 0)
        self.assertEqual(tint_offset(None), (0, 0, 0))

    def test_points_stay_inside_negative_monitor_bounds(self):
        points = probes((-1920, -100, 0, 900))
        self.assertEqual(len(points), 15)
        self.assertTrue(all(-1920 < x < 0 and -100 < y < 900 for x, y in points))

    def test_blocked_render_never_queues_more_workers_or_blocks_close(self):
        entered = threading.Event()
        release = threading.Event()
        calls = []

        class Source:
            def sample(self, *args):
                calls.append(args)
                entered.set()
                release.wait(2)
                return (80, 50, 180)

        sampler = BackdropSampler(Source)
        try:
            sampler.request(1, (0, 0, 100, 100))
            self.assertTrue(entered.wait(1))
            for _ in range(100):
                sampler.request(1, (0, 0, 100, 100))
            self.assertEqual(len(calls), 1)
            worker = sampler._thread
            start = time.monotonic()
            sampler.close()
            self.assertLess(time.monotonic() - start, 0.1)
            self.assertTrue(worker.daemon)
            sampler.request(1, (0, 0, 100, 100))
            self.assertIs(sampler._thread, worker)
        finally:
            release.set()
            sampler.close()

    def test_result_from_previous_window_position_is_discarded(self):
        sampler = BackdropSampler()
        try:
            sampler._result = ((-2000, 0, -1800, 100), (255, 0, 0), time.monotonic())
            self.assertIsNone(sampler.take((0, 0, 200, 100)))
            sampler._result = ((0, 0, 200, 100), None, time.monotonic())
            self.assertEqual(sampler.take((0, 0, 200, 100)), ((0, 0, 200, 100), None))
        finally:
            sampler.close()

    def test_nearby_drag_result_is_used_but_old_frames_are_not(self):
        sampler = BackdropSampler()
        try:
            sampler._result = ((0, 0, 1000, 700), (80, 50, 180), time.monotonic())
            self.assertEqual(sampler.take((30, 10, 1030, 710))[1], (80, 50, 180))
            sampler._result = ((0, 0, 1000, 700), (80, 50, 180), time.monotonic() - 1)
            self.assertIsNone(sampler.take((0, 0, 1000, 700)))
        finally:
            sampler.close()

    def test_worker_continues_on_latest_geometry_without_gui_poll(self):
        frames = threading.Event()
        calls = []

        class Source:
            def sample(self, hwnd, rect):
                calls.append(rect)
                if len(calls) >= 3:
                    frames.set()
                return (80, 50, 180)

        sampler = BackdropSampler(Source)
        try:
            sampler.request(1, (0, 0, 1000, 700))
            sampler.request(1, (30, 10, 1030, 710))
            self.assertTrue(frames.wait(0.7))
            self.assertTrue(all(rect == (30, 10, 1030, 710) for rect in calls[1:]))
            sampler.pause()
        finally:
            sampler.close()

    def test_only_visible_windows_below_the_app_contribute_to_colour(self):
        class API:
            def GetWindow(self, hwnd, _):
                return {10: 20, 20: 30}.get(hwnd, 0)

            def GetWindowThreadProcessId(self, hwnd, pid):
                C.cast(pid, C.POINTER(W.DWORD))[0] = 1 if hwnd == 10 else 2

            def IsWindowVisible(self, hwnd):
                return True

            def IsIconic(self, hwnd):
                return False

        class DWM:
            def DwmGetWindowAttribute(self, hwnd, key, output, size):
                C.cast(output, C.POINTER(W.DWORD))[0] = 0

        source = NativeBackdrop.__new__(NativeBackdrop)
        source.api = API()
        source.dwm = DWM()
        source.rect = lambda hwnd: {20: (0, 0, 600, 600), 30: (0, 0, 1000, 600)}[hwnd]
        layers = source.layers(10, (0, 0, 1000, 600))
        self.assertEqual([key for key, _ in layers], [20, 30])
        self.assertEqual([len(value[1]) for _, value in layers], [9, 6])
