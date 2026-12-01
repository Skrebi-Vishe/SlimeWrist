"""Native window geometry, asynchronous SteamVR presence and the PC background."""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import threading
import types
import unittest
from unittest.mock import Mock, patch

import test_regressions as regressions
from test_all import FakeCfg, FakeClient, make_panel

from slimewrist.runtime_probe import ProcessMonitor
from slimewrist.windows_frame import edge_hit, maximized_geometry, signed_point


class TestNativeGeometry(unittest.TestCase):
    def test_maximized_outer_frame_covers_work_area_for_all_taskbar_edges_and_dpis(self):
        monitor = (-1920, -1080, 0, 0)
        for work in (
            (-1920, -1080, 0, -40),
            (-1880, -1080, 0, 0),
            (-1920, -1040, 0, 0),
            (-1920, -1080, -40, 0),
        ):
            for border in (8, 10, 12, 16):
                x, y, w, h = maximized_geometry(work, monitor, border)
                left = monitor[0] + x
                top = monitor[1] + y
                self.assertEqual((left + border, top + border, left + w - border, top + h - border), work)

    def test_monitor_coordinates_preserve_negative_values(self):
        for x, y in ((-1920, -1080), (-1, 40), (30, -500), (1920, 1080)):
            packed = (y & 0xFFFF) << 16 | (x & 0xFFFF)
            self.assertEqual(signed_point(packed), (x, y))

    def test_edges_corners_and_client_are_distinct(self):
        for (x, y), expected in (
            ((1, 1), 13),
            ((999, 1), 14),
            ((1, 699), 16),
            ((999, 699), 17),
            ((500, 1), 12),
            ((500, 699), 15),
            ((1, 350), 10),
            ((999, 350), 11),
            ((500, 350), 0),
        ):
            self.assertEqual(edge_hit(x, y, 1000, 700, 8), expected)


class TestPresenceWorker(unittest.TestCase):
    def test_slow_probe_does_not_block_reading_state_and_stops_cleanly(self):
        entered, release = threading.Event(), threading.Event()

        def query():
            entered.set()
            release.wait(2)
            return True

        monitor = ProcessMonitor(query, interval=60)
        monitor.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertFalse(monitor.ready)
            release.set()
            self.assertTrue(monitor.present.wait(1))
            self.assertTrue(monitor.ready)
        finally:
            release.set()
            monitor.stop()
        self.assertFalse(monitor._thread.is_alive())

    def test_probe_failure_does_not_claim_steamvr_is_ready(self):
        called = threading.Event()

        def query():
            called.set()
            raise OSError('snapshot unavailable')

        monitor = ProcessMonitor(query, interval=60)
        monitor.start()
        try:
            self.assertTrue(called.wait(1))
            self.assertFalse(monitor.ready)
        finally:
            monitor.stop()

    def run_vr_fixture(self, ready, overlay, ticks):
        from slimewrist import app
        from slimewrist.pc import window as desktop_window

        cfg = FakeCfg()
        cfg.reload = lambda: False
        panel = make_panel(cfg, FakeClient())
        panel.draw = Mock(return_value=None)
        monitor = types.SimpleNamespace(ready=ready, start=Mock(), stop=Mock())
        root = types.SimpleNamespace(set_vr_active=Mock())
        factory = Mock(return_value=overlay)

        def desktop_run(*args, **callbacks):
            for _ in range(ticks):
                callbacks['on_vr_tick'](root)

        module = types.SimpleNamespace(WristOverlay=factory)
        with (
            patch.dict('sys.modules', {'slimewrist.overlay': module}),
            patch.object(app, 'Config', return_value=cfg),
            patch.object(app, 'Panel', return_value=panel),
            patch.object(app, 'ProcessMonitor', return_value=monitor),
            patch.object(app, 'lower_priority'),
            patch.object(app, 'fine_timer') as timer,
            patch.object(desktop_window, 'run', side_effect=desktop_run),
            patch('builtins.print'),
        ):
            app.run_vr()
        monitor.start.assert_called_once()
        monitor.stop.assert_called_once()
        return panel, root, factory, timer

    def test_waiting_for_headset_does_not_draw_or_start_precision_timer(self):
        panel, root, factory, timer = self.run_vr_fixture(False, None, 5)
        panel.draw.assert_not_called()
        factory.assert_not_called()
        self.assertFalse(any(call.args == (True,) for call in timer.call_args_list))

    def test_broken_vr_overlay_returns_to_slow_retry_instead_of_busy_errors(self):
        overlay = types.SimpleNamespace(
            set_image=Mock(),
            preload_highlights=Mock(),
            update=Mock(side_effect=RuntimeError('bridge lost')),
            close=Mock(),
        )
        panel, root, factory, timer = self.run_vr_fixture(True, overlay, 12)
        factory.assert_called_once()
        overlay.close.assert_called_once()
        self.assertEqual(overlay.update.call_count, 10)
        self.assertEqual(root.set_vr_active.call_args.args, (False,))
        self.assertIn((True,), [call.args for call in timer.call_args_list])


class TestGradientFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        regressions.TestDesktop.setUpClass()
        cls.app = regressions.TestDesktop.app

    def test_steamvr_background_keeps_its_shade_when_resized(self):
        from slimewrist.desktop_surface import GradientFrame
        from slimewrist.panel import Canvas, draw_background

        surface = GradientFrame()
        try:
            surface.resize(800, 720)
            surface.show()
            self.app.processEvents()
            first = surface.grab().toImage()
            points = ((100, 60), (100, 300), (100, 600))
            shades = [first.pixelColor(x, y).getRgb() for x, y in points]
            self.assertNotEqual(shades[0], shades[-1])
            self.assertLess(max(abs(a - b) for a, b in zip(shades[0][:3], shades[-1][:3])), 20)
            surface.resize(1200, 1000)
            surface.move(50, 50)
            self.app.processEvents()
            second = surface.grab().toImage()
            self.assertEqual(shades, [second.pixelColor(x, y).getRgb() for x, y in points])
            short, tall = Canvas(600, 700), Canvas(600, 1000)
            draw_background(short)
            draw_background(tall)
            for x, y in points:
                self.assertEqual(short.img.getpixel((x * 2, y * 2)), tall.img.getpixel((x * 2, y * 2)))
        finally:
            surface.close()
