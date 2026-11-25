"""Проверки регрессий состояния трекеров и нового окна."""
import copy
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

from test_all import FakeCfg, FakeClient, make_panel, tracker, PARTS
from slimewrist import solarxr as S
from slimewrist.config import Config, DEFAULTS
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
        # Два одинаковых значения через длинный разрыв не подтверждают пять минут покоя.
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
        item = types.SimpleNamespace(trackerId=None, info=None, status=S.TrackerStatus.OK,
                                     temp=types.SimpleNamespace(temp=0.0))
        device = types.SimpleNamespace(id=types.SimpleNamespace(id=1), hardwareStatus=None,
                                       trackers=[item])
        client._apply_update(types.SimpleNamespace(devices=[device]))
        self.assertEqual(client.trackers[(1, 0)].temp, 0.0)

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

    def test_failed_command_is_reported(self):
        client = FakeClient([tracker(1)])
        client.reset_full = lambda: False
        panel = make_panel(FakeCfg(), client)
        with self.assertRaises(RuntimeError):
            panel._do("full", None)

    def test_steamvr_quit_keeps_desktop_running(self):
        from slimewrist import app, desktop_qt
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
        with patch.dict("sys.modules", {"slimewrist.overlay": fake_module}), \
                patch.object(app, "Config", return_value=cfg), \
                patch.object(app, "Panel", return_value=panel), \
                patch.object(app, "_steamvr_has_headset", return_value=True), \
                patch.object(app, "ProcessMonitor", return_value=types.SimpleNamespace(ready=True, start=lambda:None, stop=lambda:None)), \
                patch.object(app, "lower_priority"), patch.object(app, "fine_timer"), \
                patch.object(desktop_qt, "run", side_effect=desktop_run), \
                patch("builtins.print", side_effect=lambda *args: logs.append(" ".join(map(str, args)))):
            app.run_vr()
        self.assertEqual(closed, [True])
        self.assertFalse(any("Ошибка" in text for text in logs), logs)


class DesktopClient(FakeClient):
    def reconnect(self):
        self.calls.append("reconnect")

    def configure(self, host, port):
        self.calls.append(("configure", host, port))


class TestDesktop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        from PySide6.QtGui import QFontDatabase, QFont
        cls.app = QApplication.instance() or QApplication([])
        if os.path.isfile("C:/Windows/Fonts/segoeui.ttf"):
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
            QFontDatabase.addApplicationFont("C:/Windows/Fonts/seguisb.ttf")
        cls.app.setFont(QFont("Segoe UI", 10))
        cls.app.setQuitOnLastWindowClosed(False)

    def create_window(self, count=0, connected=True):
        from slimewrist.desktop_qt import Window
        client = DesktopClient([tracker(i, PARTS[i % len(PARTS)]) for i in range(count)],
                               connected=connected)
        panel = make_panel(FakeCfg(), client)
        win = Window(panel, lambda: False)
        win.show()
        self.app.processEvents()
        return win, client

    def test_empty_and_disconnected_are_distinct(self):
        win, client = self.create_window(connected=False)
        try:
            self.assertTrue(win.empty.isVisible())
            self.assertTrue(win.retry.isVisible())
            self.assertFalse(win.buttons["full"].isEnabled())
            self.assertIn("недоступен", win.alert_title.text())
            client.connected = True
            win.refresh()
            self.assertFalse(win.retry.isVisible())
            self.assertIn("включать", win.alert_title.text())
            self.assertFalse(win.buttons["full"].isEnabled())
        finally:
            win.close()

    def test_commands_stay_at_bottom_with_equal_heights_and_stable_order(self):
        from PySide6.QtCore import QPoint
        win,_=self.create_window(19)
        try:
            for width,height in ((640,480),(900,580),(1100,740),(1280,900),(1920,1080),(900,580)):
                win.resize(width,height)
                for _ in range(3):self.app.processEvents();win.refresh()
                self.assertGreater(win.actions.y(),win.scroll.y()+win.scroll.height())
                self.assertLess(win.dashboard.height()-(win.actions.y()+win.actions.height()),20)
                self.assertGreater(win.actions.width(),width-70)
                buttons=win.buttons
                self.assertEqual(len({b.height() for b in buttons.values()}),1)
                self.assertTrue(all(b.height()>=44 for b in buttons.values()))
                for b in buttons.values():self.assertTrue(win.actions.rect().contains(b.geometry()))
                if width>=1100:
                    self.assertEqual(len({b.y() for b in buttons.values()}),1)
                    self.assertEqual(sorted(buttons,key=lambda k:buttons[k].x()),['full','yaw','mount','feet','pause'])
                else:
                    self.assertEqual(buttons['full'].y(),buttons['yaw'].y())
                    self.assertLess(buttons['full'].y(),buttons['mount'].y())
                    self.assertLess(buttons['mount'].x(),buttons['feet'].x())
                    self.assertLess(buttons['feet'].x(),buttons['pause'].x())
        finally:win.close()

    def test_cards_survive_refresh_and_pause_has_correct_label(self):
        win, client = self.create_window(8)
        try:
            original = dict(win.cards)
            client.paused = True
            win.refresh()
            self.assertTrue(win.buttons["pause"].isChecked())
            self.assertIn("Продолжить", win.buttons["pause"].text())
            self.assertTrue(all(win.cards[k] is card for k, card in original.items()))
            win.retry_connection()
            self.assertEqual(client.calls[-1], "reconnect")
        finally:
            win.close()

    def test_compact_summary_scroll_and_settings(self):
        win, _ = self.create_window(19)
        try:
            for width, height in ((760, 600), (1120, 820), (1920, 1080)):
                win.resize(width, height)
                self.app.processEvents()
                win.refresh()
                self.app.processEvents()
                self.assertTrue(all(s.height() <= 116 for s in win.stats))
                self.assertEqual(win.scroll.horizontalScrollBar().maximum(), 0)
                self.assertEqual(len(win.cards), 19)
            win.resize(760, 600)
            self.app.processEvents()
            self.assertGreater(win.scroll.verticalScrollBar().maximum(), 0)
            win.open_settings()
            self.app.processEvents()
            self.assertTrue(win.settings_dialog.isVisible())
        finally:
            win.close()

    def test_settings_mode_updates_controls_and_preserves_values(self):
        win, _ = self.create_window(8)
        try:
            win.open_settings()
            page = win.settings_dialog
            self.assertIn("wrist_angle", page.controls)
            page.controls["show_mode"].setCurrentIndex(2)
            self.app.processEvents()
            self.assertEqual(win.panel.cfg["show_mode"], "button")
            self.assertIn("button", page.controls)
            self.assertNotIn("wrist_angle", page.controls)
            page.controls["button"].setCurrentIndex(1)
            self.assertEqual(win.panel.cfg["button"], "grip")
            win.navigate("trackers")
            self.assertIs(win.stack.currentWidget(), win.dashboard)
            win.open_settings()
            self.assertIs(win.stack.currentWidget(), page)
            self.assertEqual(page.controls["button"].currentData(), "grip")
            win.navigate("trackers")
            win.panel.cfg.data["hand"] = "right"  # e.g. changed from the wrist panel
            win.open_settings()
            self.assertEqual(page.controls["hand"].currentData(), "right")
        finally:
            win.close()

    def test_failed_save_restores_control_and_value(self):
        win, _ = self.create_window()
        try:
            win.open_settings()
            page = win.settings_dialog
            def fail():
                raise OSError("Нет доступа")
            win.panel.cfg.save = fail
            original = win.panel.cfg["hand"]
            page.controls["hand"].setCurrentIndex(1)
            self.assertEqual(win.panel.cfg["hand"], original)
            self.assertEqual(page.controls["hand"].currentData(), original)
            self.assertIn("Не удалось", page.error.text())
        finally:
            win.close()

    def test_controls_ignore_wheel_but_remain_editable(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QWheelEvent
        win, _ = self.create_window()
        try:
            win.open_settings()
            page = win.settings_dialog
            for key in ("hand", "width_m"):
                original = win.panel.cfg[key]
                event = QWheelEvent(QPointF(5, 5), QPointF(5, 5), QPoint(), QPoint(0, 120),
                                    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                    Qt.ScrollPhase.NoScrollPhase, False)
                self.app.sendEvent(page.controls[key], event)
                self.assertEqual(win.panel.cfg[key], original)
            page.controls["width_m"].setValue(0.15)
            self.assertEqual(win.panel.cfg["width_m"], 0.15)
        finally:
            win.close()

    def test_compact_window_shows_trackers_and_reset_countdown(self):
        win, client = self.create_window(8)
        try:
            win.resize(900, 580)
            for _ in range(3):
                self.app.processEvents()
                win.refresh()
            # At least one entire tracker remains visible above fixed commands.
            top = next(iter(win.cards.values()))
            point = top.mapTo(win.scroll.viewport(), top.rect().bottomRight())
            self.assertLess(point.y(), win.scroll.viewport().height())
            client.reset = (1, time.time() + 5)
            win.refresh()
            self.app.processEvents()
            self.assertTrue(win.feedback.isVisible())
            self.assertIn("Сброс через", win.feedback.text())
        finally:
            win.close()

    def test_menu_and_window_restore_keep_working(self):
        win, _ = self.create_window(8)
        try:
            normal = win.size()
            win.toggle_maximized()
            self.app.processEvents()
            self.assertTrue(win.isMaximized())
            win.toggle_maximized()
            self.app.processEvents()
            self.assertFalse(win.isMaximized())
            self.assertEqual(win.size(), normal)
            self.assertEqual(len(win.cards), 8)
        finally:
            win.close()

    def test_top_navigation_works_with_mouse_keyboard_and_compact_mode(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        win, _ = self.create_window()
        try:
            buttons = {key:button for key, _title, button in win.nav_buttons}
            buttons['settings'].click()
            self.assertIs(win.stack.currentWidget(), win.settings_dialog)
            self.assertTrue(buttons['settings'].isChecked())
            self.assertEqual(sum(b.isChecked() for b in buttons.values()), 1)
            win.resize(640,480)
            self.app.processEvents()
            for button in buttons.values():
                self.assertTrue(win.titlebar.rect().contains(button.geometry()))
                self.assertTrue(button.accessibleName())
            buttons['help'].click()
            self.assertIs(win.stack.currentWidget(), win.help_page)
            self.assertEqual(sum(b.isChecked() for b in buttons.values()), 1)
            buttons['trackers'].setFocus(Qt.FocusReason.TabFocusReason)
            QTest.keyClick(buttons['trackers'], Qt.Key.Key_Space)
            self.app.processEvents()
            self.assertIs(win.stack.currentWidget(), win.dashboard)
            self.assertTrue(buttons['trackers'].isChecked())
            win.resize(1080,740)
            self.app.processEvents()
            self.assertTrue(win.brand.isVisible())
            self.assertEqual(buttons['settings'].text(), 'Настройки')
        finally:
            win.close()
