"""Regression checks: tracker state, connection handling and the PC window."""

import json
import os
import socket
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_all import PARTS, FakeCfg, FakeClient, make_panel, tracker

from slimewrist import solarxr as S
from slimewrist.config import DEFAULTS, Config
from slimewrist.model import MIN_WARMUP, Model
from slimewrist.slime import SlimeClient, TrackerState
from slimewrist.ws import WebSocket, WSClosed


class TestRegressions(unittest.TestCase):
    def test_invalid_offset_loads_defaults(self):
        for value in (None, 5, []):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as folder:
                path = os.path.join(folder, "config.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"offset": value}, f)
                cfg = Config(path)
                self.assertEqual(cfg["offset"], DEFAULTS["offset"])
                self.assertTrue(cfg.error)

    def test_warmup_rechecks_temperature_and_missing_samples(self):
        model = Model(FakeCfg())
        start = 1_000_000
        for seconds in range(0, int(MIN_WARMUP) + 10, 10):
            rows, _ = model.build([tracker(1, temp=30, updated=start + seconds)], now=start + seconds)
        self.assertTrue(rows[0].ready)
        end = start + MIN_WARMUP
        rows, _ = model.build([tracker(1, temp=31, updated=end + 10)], now=end + 10)
        self.assertFalse(rows[0].ready)
        # Two equal values across a long gap do not prove five quiet minutes.
        rows, _ = model.build([tracker(1, temp=31, updated=end + 400)], now=end + 400)
        self.assertFalse(rows[0].ready)

    def test_cooling_does_not_count_as_stable(self):
        model = Model(FakeCfg())
        start = 1_000_000
        for seconds in range(0, int(MIN_WARMUP) + 10, 10):
            rows, _ = model.build(
                [tracker(1, temp=40 - seconds / 100, updated=start + seconds)],
                now=start + seconds,
            )
        self.assertFalse(rows[0].ready)

    def test_snapshot_is_detached_and_disconnected(self):
        client = SlimeClient(log=lambda *_: None)
        state = TrackerState((1, 0))
        state.status = S.TrackerStatus.OK
        state.updated = time.time()
        client.trackers[state.key] = state
        client.connected = True
        values, _, _, _ = client.snapshot()
        values[0].status = S.TrackerStatus.ERROR
        self.assertEqual(state.status, S.TrackerStatus.OK)
        client.connected = False
        values, _, _, _ = client.snapshot()
        self.assertEqual(values[0].status, S.TrackerStatus.DISCONNECTED)

    def test_stale_feed_forces_websocket_reconnect(self):
        client = SlimeClient(log=lambda *_: None)
        client.connected = True
        client.last_data_at = time.time() - 20
        client.reconnect = Mock()
        client.snapshot()
        client.reconnect.assert_called_once_with()

    def test_zero_temperature_received(self):
        client = SlimeClient(log=lambda *_: None)
        item = types.SimpleNamespace(
            trackerId=None, info=None, status=S.TrackerStatus.OK, temp=types.SimpleNamespace(temp=0.0)
        )
        device = types.SimpleNamespace(id=types.SimpleNamespace(id=1), hardwareStatus=None, trackers=[item])
        client._apply_update(types.SimpleNamespace(devices=[device]))
        self.assertEqual(client.trackers[(1, 0)].temp, 0.0)

    def test_websocket_refuses_a_huge_message(self):
        """A program pretending to be SlimeVR cannot make the app allocate gigabytes."""
        import struct

        ws = WebSocket.__new__(WebSocket)
        ws.sock = None
        ws.buf = bytes([0x82, 127]) + struct.pack(">Q", 1 << 40)  # a 1 TB binary frame header
        with self.assertRaises(WSClosed):
            ws.recv()

    def test_close_unblocks_websocket_reader(self):
        first, second = socket.socketpair()
        ws = WebSocket.__new__(WebSocket)
        ws.sock = first
        ws._closed = False
        ws.buf = b""
        ws._wlock = threading.Lock()
        done = threading.Event()

        def receive():
            try:
                ws.recv()
            except (OSError, WSClosed):
                pass
            finally:
                done.set()

        worker = threading.Thread(target=receive, daemon=True)
        worker.start()
        try:
            ws.close()
            self.assertTrue(done.wait(2))
            ws.close()
        finally:
            second.close()
            worker.join(2)

    def test_window_scale_is_validated(self):
        data = dict(DEFAULTS, pc_scale=75)
        from slimewrist.config import validate

        self.assertIn("pc_scale", validate(data))
        self.assertEqual(data["pc_scale"], 100)
        data["pc_scale"] = 90
        self.assertNotIn("pc_scale", validate(data))

    def test_failed_command_is_reported(self):
        client = FakeClient([tracker(1)])
        client.reset_full = lambda: False
        panel = make_panel(FakeCfg(), client)
        with self.assertRaises(RuntimeError):
            panel.do_command("full", None)

    def test_steamvr_quit_keeps_desktop_running(self):
        from slimewrist import app
        from slimewrist.pc import window as desktop_window

        panel = make_panel(FakeCfg(), FakeClient())
        cfg = FakeCfg()
        cfg.reload = lambda: False
        overlay = types.SimpleNamespace(
            set_image=lambda _image, **_kwargs: None,
            preload_highlights=lambda _regions: None,
            update=lambda: (None, True),
            close=lambda: closed.append(True),
        )
        closed = []
        logs = []

        def desktop_run(_panel, _reload, **callbacks):
            callbacks["on_vr_tick"](object())
            callbacks["on_vr_tick"](object())

        fake_module = types.SimpleNamespace(WristOverlay=lambda *_args: overlay)
        with (
            patch.dict("sys.modules", {"slimewrist.overlay": fake_module}),
            patch.object(app, "Config", return_value=cfg),
            patch.object(app, "Panel", return_value=panel),
            patch.object(app, "_steamvr_has_headset", return_value=True),
            patch.object(
                app,
                "ProcessMonitor",
                return_value=types.SimpleNamespace(ready=True, start=lambda: None, stop=lambda: None),
            ),
            patch.object(app, "lower_priority"),
            patch.object(app, "fine_timer"),
            patch.object(desktop_window, "run", side_effect=desktop_run),
            patch("builtins.print", side_effect=lambda *args: logs.append(" ".join(map(str, args)))),
        ):
            app.run_vr()
        self.assertEqual(closed, [True])
        self.assertFalse(any("Ошибка" in text for text in logs), logs)


class DesktopClient(FakeClient):
    def reconnect(self):
        self.calls.append("reconnect")

    def configure(self, host, port):
        self.calls.append(("configure", host, port))


class TestDesktop(unittest.TestCase):
    """The PC window (needs PySide6)."""

    @classmethod
    def setUpClass(cls):
        from PySide6.QtGui import QFont, QFontDatabase
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        if os.path.isfile("C:/Windows/Fonts/segoeui.ttf"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/seguisb.ttf")
        cls.app.setFont(QFont("Segoe UI", 10))
        cls.app.setQuitOnLastWindowClosed(False)

    def create_window(self, count=0, connected=True):
        from slimewrist.pc.window import Window

        client = DesktopClient([tracker(i, PARTS[i % len(PARTS)]) for i in range(count)], connected=connected)
        panel = make_panel(FakeCfg(), client)
        win = Window(panel, lambda: False)
        win.show()
        self.app.processEvents()
        return win, client

    def test_link_states_follow_server_and_trackers(self):
        win, client = self.create_window(connected=False)
        try:
            self.assertEqual(win.link, "noserver")
            client.connected = True
            win.refresh()
            self.assertEqual(win.link, "notrackers")
            client.trackers = [tracker(1)]
            win.refresh()
            self.assertEqual(win.link, "ok")
        finally:
            win.close()

    def test_every_page_survives_every_size(self):
        win, _ = self.create_window(19)
        try:
            for page in ("trackers", "settings", "help"):
                win.navigate(page)
                for width, height in ((640, 480), (900, 580), (1280, 900), (1920, 1080)):
                    win.resize(width, height)
                    self.app.processEvents()
                    win.refresh()
        finally:
            win.close()

    def test_commands_reach_the_panel(self):
        win, _ = self.create_window(8)
        try:
            with patch.object(win.panel, "do_command") as command:
                for bid in ("full", "yaw", "mount", "feet", "pause"):
                    win.do_action(bid)
                    self.assertEqual(command.call_args.args, (bid,))
        finally:
            win.close()

    def test_window_scale_setting_sets_qt_factor_once(self):
        from slimewrist.pc import common
        from slimewrist.pc.window import apply_scale

        self.addCleanup(setattr, common, "SCALED_TEXT", False)

        for scale, expected in ((90, "0.9"), (110, "1.1"), (100, None)):
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("QT_SCALE_FACTOR", None)
                apply_scale(FakeCfg(pc_scale=scale))
                self.assertEqual(os.environ.get("QT_SCALE_FACTOR"), expected)
                self.assertEqual(common.SCALED_TEXT, expected is not None)
                common.SCALED_TEXT = False
        with patch.dict(os.environ, {"QT_SCALE_FACTOR": "1.5"}):
            apply_scale(FakeCfg(pc_scale=80))
            self.assertEqual(os.environ["QT_SCALE_FACTOR"], "1.5")

    def test_tile_and_list_choice_is_saved(self):
        from slimewrist.config import DEFAULTS

        self.assertEqual(DEFAULTS["desktop_layout"], "tiles")  # a fresh install opens on tiles
        win, _ = self.create_window(8)
        try:
            win.set_tracker_layout("list")
            self.assertEqual(win.panel.cfg["desktop_layout"], "list")
            win.set_tracker_layout("tiles")
            self.assertEqual(win.panel.cfg["desktop_layout"], "tiles")
        finally:
            win.close()
