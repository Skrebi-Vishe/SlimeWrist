# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Explicit --demo sandbox. Never connects to SlimeVR, OpenVR or config.json."""

import copy
import math
import sys
import time
from types import SimpleNamespace

from . import solarxr as S
from .config import DEFAULTS
from .i18n import tr
from .model import Model, Warmup


class DemoConfig:
    def __init__(self):
        self.data = copy.deepcopy(DEFAULTS)
        self.error = ''
        self.data['desktop_background'] = 'solid'
        self.data['vr_background'] = 'solid'

    def __getitem__(self, key):
        return self.data[key]

    def get(self, key, default=None):
        return self.data.get(key, default)

    def save(self):
        pass  # All changes stay in this demo instance.


class DemoClient:
    def __init__(self, trackers):
        self.trackers, self.connected, self.paused, self.reset = trackers, True, False, None

    def snapshot(self):
        now = time.time()
        for tracker in self.trackers:
            tracker.updated = now
        return self.trackers, self.connected, self.paused, self.reset

    def configure(self, *args):
        pass

    def reconnect(self):
        self.connected = True

    def reset_full(self):
        self.reset = (1, time.time() + 3)
        return True

    def reset_yaw(self):
        self.reset = (0, time.time() + 3)
        return True

    def reset_mounting(self, feet=False):
        self.reset = (2, time.time() + 3)
        return True

    def set_paused(self, value):
        self.paused = value
        return True


def build_panel():
    from .app import Panel

    now = time.time()
    B = S.BodyPart
    specs = [
        (B.CHEST, 32.6, 94, 28),
        (B.HIP, 31.4, 82, 26),
        (B.LEFT_UPPER_LEG, 29.2, 68, 12),
        (B.RIGHT_UPPER_LEG, 27.8, 76, 28),
        (B.LEFT_LOWER_LEG, 14.4, 52, 2),
        (B.RIGHT_LOWER_LEG, 31.1, 16, 24),
        (B.LEFT_FOOT, 22.4, 87, 0.2),
        (B.RIGHT_FOOT, 30.2, 64, 18),
    ]
    panel = Panel.__new__(Panel)
    panel.cfg = DemoConfig()
    panel.model = Model(panel.cfg)
    trackers = []
    for i, (body, temp, battery, minutes) in enumerate(specs):
        tracker = SimpleNamespace(
            key=(i, 0),
            name='',
            body_part=body,
            imu_type=S.ImuType.BMI160,
            status=S.TrackerStatus.DISCONNECTED if i == 7 else S.TrackerStatus.OK,
            temp=temp,
            battery=battery,
            battery_v=None,
            rssi=-50,
            ping=5,
            is_hmd=False,
            is_imu=True,
            updated=now,
        )
        trackers.append(tracker)
        if i == 7:
            continue
        warm = Warmup()
        warm.first_seen = now - minutes * 60
        warm.first_temp = max(20.0, temp - 0.8)
        warm.observed_start = True
        warm.was_online = True
        start = max(warm.first_seen, now - 330)
        for j in range(int((now - start) // 10) + 1):
            stamp = start + j * 10
            rising = i in (2, 3)
            sample = temp - (now - stamp) / 300 * 1.4 if rising else temp + 0.025 * math.sin(j * 0.4)
            warm.hist.append((stamp, sample))
        warm.hist.append((now, temp))
        warm.last_upd = now
        warm.last_temp_upd = now
        warm.ready = i in (0, 1, 5)
        warm.has_been_stable = warm.ready or i == 3
        panel.model.warm[tracker.key] = warm

    panel.model.total_online_seconds = 28 * 60
    panel.model._session_last = now
    panel.model._session_online = True
    panel.client = DemoClient(trackers)
    panel.regions, panel.flash, panel.flash_until = [], None, 0.0
    panel.last_key = panel.content_key = panel.base = None
    panel.base_time, panel.urgent, panel.data_interval = 0.0, False, 1.0
    panel.page, panel.settings_tab, panel.vr_locked = 'main', 0, False
    panel.ui = {'picked': 0, 'open': False, 'alert': 0}
    panel.event_history, panel._last_event = [], ''
    panel.last_rows = panel.last_warns = ()
    panel.test_notice = False
    panel.log = lambda *args: None
    # 2.0: a headset and two controllers, as SteamVR would report them
    from .steamvr_devices import Device
    from .v2 import V2

    panel.v2 = V2(panel.cfg)
    panel.v2.session_start = now - 72 * 60
    panel.v2.devices.devices = [
        Device(0, 'hmd', 'Pico 4', 'PICO', battery=64, minutes_left=110, rate=0.6),
        Device(1, 'left', 'Pico 4 Controller', 'PICO', battery=80, minutes_left=200, rate=0.4),
        Device(2, 'right', 'Pico 4 Controller', 'PICO', battery=18, minutes_left=35, rate=0.5),
    ]
    panel.anim, panel.base_split, panel._struct = None, 0, None
    return panel


def run():
    from .app import desktop_module

    Window = desktop_module().Window
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    app.setApplicationName('SlimeWrist Demo')
    from .pc.common import ui_qfont

    font = ui_qfont()
    font.setPixelSize(14)
    app.setFont(font)
    window = Window(build_panel(), lambda: False)
    window.setWindowTitle(tr('SlimeWrist · DEMO · тестовые данные'))
    window.sidebar.name.setText('SlimeWrist · DEMO')
    window.show()
    if '--fake-update' in sys.argv:  # temporary: see the update notice live (nothing installs)
        from PySide6.QtCore import QTimer

        QTimer.singleShot(1500, lambda: fake_update(window))
    app.exec()


def settle_card(window, app):
    """Finish the update card's slide at once: a snapshot must show where it ends, not mid-way."""
    for _ in range(3):
        app.processEvents()
    anim = window._card_anim
    if anim.state() == anim.State.Running:
        anim.setCurrentTime(anim.duration())
    for _ in range(3):
        app.processEvents()


def fake_update(window):
    """Pretend GitHub has 1.0.1: the notice, «Позже», the rail, «Обновить» and a pretend
    download, all live. Nothing is downloaded or replaced; at 100 % the notice just goes."""
    from PySide6.QtCore import QTimer

    from .updater import Release

    u = window.updater
    window.update_timer.stop()
    u.check = lambda: None  # no real check: it would say «latest» and hide the notice
    u.release, u.state = Release({'tag_name': 'v1.0.1'}), 'available'
    window._can_install = True
    timer = QTimer(window)

    def step():
        u.progress = min(1.0, u.progress + 0.04)
        if u.progress >= 1.0:
            timer.stop()
            u.state = 'idle'  # a real update would now close, swap the files and reopen
        window._show_update()

    def install():
        u.state, u.progress = 'downloading', 0.0
        timer.timeout.connect(step)
        timer.start(120)
        return True

    u.install = install
    window._show_update()


def shots(folder, sizes=((1440, 900), (1920, 1040), (1100, 700), (800, 600), (640, 480))):
    """Save each page of the PC window at several sizes as PNG (demo data, nothing shown)."""
    import os

    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from .app import desktop_module

    os.makedirs(folder, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    from .pc.common import ui_qfont

    font = ui_qfont()
    font.setPixelSize(14)
    app.setFont(font)
    panel = build_panel()
    panel.cfg.data['desktop_layout'] = 'list'
    window = desktop_module().Window(panel, lambda: False)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.show()
    window.overview.picked = 2
    for w, h in sizes:
        window.resize(w, h)
        for page in ('trackers', 'settings', 'help'):
            window.navigate(page)
            for _ in range(3):
                app.processEvents()
                window.refresh()
            path = os.path.join(folder, f'{page}_{w}x{h}.png')
            window.grab().save(path)
            print(path)
        # the overview again with tiles instead of the list
        window.navigate('trackers')
        panel.cfg.data['desktop_layout'] = 'tiles'
        for _ in range(3):
            app.processEvents()
            window.refresh()
        path = os.path.join(folder, f'tiles_{w}x{h}.png')
        window.grab().save(path)
        print(path)
        panel.cfg.data['desktop_layout'] = 'list'
    # the update notice, as a copy of the previous version sees a new release (no network)
    if hasattr(window, 'updater'):
        from .updater import Release

        window.update_timer.stop()
        window.resize(1440, 900)
        window.navigate('trackers')
        window._can_install, window._update_later = True, False
        window.updater.release = Release({'tag_name': 'v1.0.1'})
        for name, state, progress in (('update', 'available', 0.0), ('update_download', 'downloading', 0.42)):
            window.updater.state, window.updater.progress = state, progress
            window._show_update()
            settle_card(window, app)
            path = os.path.join(folder, f'{name}_1440x900.png')
            window.grab().save(path)
            print(path)
        # after «Позже» the update is still in Settings → «Окно на ПК»
        window.updater.state = 'available'
        window._update_later = True
        window._show_update()
        window.navigate('settings')
        window.settings.open_tab(2)
        window.settings.update_version()
        settle_card(window, app)
        path = os.path.join(folder, 'update_settings_1440x900.png')
        window.grab().save(path)
        print(path)
        window.updater.state = 'idle'
        window._show_update()
    window.close()
