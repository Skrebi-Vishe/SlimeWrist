# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Main loop: SlimeVR data → wrist panel image → SteamVR overlay and the PC window."""

import os
import sys
import time

from . import log, settings_page, wrist_panel
from .config import Config
from .model import Model
from .panel import highlight
from .runtime_probe import ProcessMonitor, process_running
from .slime import SlimeClient

SUBPAGES = ("settings", "move", "notify")  # pages that replace the main one


class Panel:
    """Shared by VR and the PC window: data, drawing and presses."""

    def __init__(self, cfg, log):
        self.cfg, self.log = cfg, log
        self.model = Model(cfg)
        self.client = SlimeClient(cfg["slimevr_host"], int(cfg["slimevr_port"]), log=log)
        self.client.start()
        self.regions = []
        self.flash = None
        self.flash_until = 0.0
        self.last_key = None
        self.content_key = None
        self.base = None
        self.base_time = 0.0
        self.urgent = False  # redraw at once after a press
        self.data_interval = 1.0  # how often new tracker data triggers a redraw, s
        self.page = "main"  # "main" or one of SUBPAGES
        self.ui = {"picked": 0, "open": False, "alert": 0}  # view state of the wrist panel
        self.settings_tab = 0  # open settings tab
        self.vr_locked = False
        self.event_history = []
        self._last_event = ""
        self.last_rows = ()
        self.last_warns = ()

    def draw(self, hover_xy=None, force=False, compose=True):
        """Draw if anything changed; return the image or None.

        The heavy part (the whole panel) is redrawn only when data changes: trackers, clock, reset,
        settings. The hover highlight and the press flash are laid over the finished image —
        almost free, so hovering does not load the computer.
        """
        now = time.time()
        if self.flash and now > self.flash_until:
            self.flash = None
        trackers, connected, paused, reset = self.client.snapshot()
        rows, warns = self.model.build(trackers, now, connected=connected)
        self.last_rows, self.last_warns = tuple(rows), tuple(warns)
        locked = bool(getattr(self, "vr_locked", False))
        ckey = self._content_key(rows, warns, connected, paused, reset, now, locked)
        # new tracker data redraws at most once a second (temperature changes all the time);
        # after a button press — at once
        due = force or self.urgent or self.base is None or now - self.base_time >= self.data_interval
        if ckey != self.content_key and due:
            self._render((rows, connected, paused, locked, warns, reset, self.ui), now)
            self.content_key = ckey
            self.base_time, self.urgent = now, False
            self.last_key = None
        elif force and self.base is not None:
            self.last_key = None
        return self._compose(hover_xy, force, compose)

    def _content_key(self, rows, warns, connected, paused, reset, now, locked):
        """Everything the picture depends on, except hover and flash (laid over it later).

        On the main page a config error is added to ``warns`` here, before drawing.
        """
        if self.page in SUBPAGES:
            ckey = (
                self.page,
                self.settings_tab,
                time.strftime("%H:%M"),
                repr(sorted(self.cfg.data.items())),
                connected,
                paused,
                reset,
                tuple(sorted(self.ui.items())),
                locked,
                tuple((r.name, r.state, r.color, r.t.battery, r.temp_txt) for r in rows),
            )
        else:
            if self.cfg.error:
                warns.insert(0, ("red", self.cfg.error))
            left = round(max(0, reset[1] - now)) if reset else None
            ckey = (
                "main",
                time.strftime("%H:%M"),
                connected,
                paused,
                left,
                bool(self.cfg.get("clock", True)),
                bool(self.cfg.get("vr_compact", False)),
                self.cfg.get("vr_background", "soft"),
                tuple(
                    (
                        r.name,
                        r.state,
                        r.color,
                        r.temp_txt,
                        r.t.battery,
                        r.t.body_part,
                        int(r.history[-1][0] // 5) if r.history else None,
                    )
                    for r in rows
                ),
                tuple(warns),
                tuple(sorted(self.ui.items())),
                self.cfg.get("vr_panel", "collapsed"),
            )
        ckey += (
            bool(getattr(self.cfg, 'gpu_material', False)),
            int(getattr(self.cfg, '_ambient_revision', 0)),
            bool(getattr(self, 'vr_locked', False)),
        )
        if self.page == 'main':
            ckey += (int(self.model.total_online_seconds // 60), tuple(r.online_min for r in rows))
        return ckey

    def _render(self, state, now):
        """Draw the current page into ``self.base`` and its button ``self.regions``."""
        rows, connected, paused, locked, warns, reset, _ui = state
        if self.page == "settings":
            self.base, self.regions = settings_page.render_settings(
                self.cfg, now=now, tab=self.settings_tab, state=state
            )
        elif self.page == "move":
            self.base, self.regions = settings_page.render_move(self.cfg, now=now, state=state)
        elif self.page == "notify":
            self.base, self.regions = settings_page.render_notify(self.cfg, now=now, state=state)
        else:
            self.base, self.regions = wrist_panel.render(
                rows, warns, connected, paused, reset, self.cfg, ui=self.ui, now=now, locked=locked
            )

    def _compose(self, hover_xy, force, compose):
        """The finished picture, or None when nothing changed since the last one."""
        ckey = self.content_key
        if not compose:  # VR: a separate overlay draws the highlight
            if ckey == self.last_key and not force:
                return None
            self.last_key = ckey
            return self.base
        hover = self.hit(hover_xy)
        key = (ckey, hover, self.flash)
        if key == self.last_key and not force:
            return None
        self.last_key = key
        if not hover and not self.flash:
            return self.base
        img = self.base.copy()
        for box, bid in self.regions:
            if bid == self.flash:
                highlight(img, box, "flash")
            elif bid == hover:
                highlight(img, box, "hover")
        return img

    def hit(self, xy, regions=None):
        if not xy:
            return None
        x, y = xy
        for (x0, y0, x1, y1), bid in self.regions if regions is None else regions:
            if x0 <= x <= x1 and y0 <= y <= y1:
                return bid if not getattr(self, 'vr_locked', False) or bid == 'lock' else None
        return None

    def apply_config(self):
        self.client.configure(self.cfg["slimevr_host"], int(self.cfg["slimevr_port"]))
        self.content_key = self.last_key = None
        self.urgent = True

    def press(self, xy, hide_cb=None, regions=None):
        bid = self.hit(xy, regions)
        if not bid:
            return None
        self.urgent = True
        try:
            self.do_command(bid, hide_cb)
        except Exception as e:  # e.g. config.json was edited by hand with a bad value
            self.log(f"Не удалось выполнить «{bid}»: {type(e).__name__}: {e}")
        self.flash, self.flash_until = bid, time.time() + 0.35
        self.log(f"Нажата кнопка: {bid}")
        return bid

    def _pick_alert(self):
        """Select the tracker named by the alert that is now shown."""
        rows = list(self.last_rows)
        alerts = wrist_panel.collect_alerts(rows, list(self.last_warns), int(self.cfg.get("low_battery", 25)))
        if alerts:
            index = alerts[self.ui["alert"] % len(alerts)][2]
            if index is not None:
                self.ui["picked"] = index

    def do_command(self, bid, hide_cb):
        c = self.client
        if bid == 'lock':
            self.vr_locked = not getattr(self, 'vr_locked', False)
            self.page = 'main'
        elif bid == 'reconnect':
            c.reconnect()
            self._last_event = 'Переподключение к SlimeVR'
            self.cfg._last_event = self._last_event
        elif bid == "settings":  # the gear opens the settings and closes them again
            self.page = "main" if self.page in SUBPAGES else "settings"
        elif bid == "back":
            self.page = "main"
        elif bid.startswith("tab:"):
            self.settings_tab = int(bid.split(":")[1])
        elif bid == "move":
            self.page = "move"
        elif bid in ("move_done", "notify_done"):
            self.page = "settings"
        elif bid == "notify_page":
            self.page = "notify"
        elif bid == "notify_test":
            self.test_notice = True  # the SteamVR loop shows a sample notice
        elif bid == "move_reset":
            settings_page.reset_position(self.cfg)
        elif bid.startswith(("set:", "tog:", "step:")):
            settings_page.apply(self.cfg, bid)
            if bid.startswith(("set:notify_pos:", "set:notify_size:")):
                self.test_notice = True  # show the notice where it will now appear
        elif bid == "expand":
            self.ui["open"] = not self.ui.get("open")
        elif bid.startswith("pick:"):
            self.ui["picked"] = int(bid[5:])
            if self.cfg.get("vr_panel", "collapsed") != "expanded":
                self.ui["open"] = False
        elif bid == "alert":
            self.ui["alert"] = self.ui.get("alert", 0) + 1
            self._pick_alert()
        elif bid == "full":
            result = c.reset_full()
        elif bid == "yaw":
            result = c.reset_yaw()
        elif bid == "mount":
            result = c.reset_mounting()
        elif bid == "feet":
            result = c.reset_mounting(feet=True)
        elif bid == "pause":
            _, _, paused, _ = c.snapshot()
            result = c.set_paused(not paused)
        elif bid == "hide" and hide_cb:
            hide_cb()
        if bid in ("full", "yaw", "mount", "feet", "pause") and result is False:
            raise RuntimeError("Нет связи со SlimeVR. Дождитесь подключения.")
        if bid in ("full", "yaw", "mount", "feet"):
            self.ui["reset"] = bid  # the countdown is shown on this button
            labels = {"full": "полный сброс", "yaw": "горизонтальный сброс", "mount": "Body", "feet": "Feet"}
            stamp = time.strftime("%H:%M:%S")
            self._last_event = f"{stamp} · {labels[bid]}"
            self.cfg._last_event = self._last_event
            history = getattr(self, "event_history", [])
            self.event_history = history
            history.append((time.time(), labels[bid]))
            del history[:-24]


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _steamvr_has_headset():
    """Do not call openvr.init until an active SteamVR compositor exists.

    openvr.init may start SteamVR by itself. That is unwelcome: if the headset is not
    connected yet, SteamVR shows «headset not found» and ends up in an error state.
    The compositor only starts once a working HMD driver is present.
    """
    if sys.platform != "win32":
        return True
    try:
        return process_running("vrcompositor.exe")
    except OSError:
        # Do not start SteamVR automatically when presence cannot be checked.
        return False


def desktop_module():
    """The PC window module (imported lazily so VR-only checks stay light)."""
    from .pc import window

    return window


class VrLoop:
    """The SteamVR side of the app, ticked by the PC window's timer.

    Connects the wrist overlay when SteamVR is up, passes presses to the panel, redraws it
    when due and keeps hover and flash highlights; a broken overlay is closed and retried
    without stopping the PC window.
    """

    def __init__(self, panel, cfg, log, monitor):
        self.panel, self.cfg, self.log, self.monitor = panel, cfg, log, monitor
        self.ov = None
        self.attempts = 0
        self.next_try = 0.0
        self.errors = 0
        self.last_hover = None
        self.next_draw = 0.0
        self.fine = False

    # ------------------------------------------------------------ connection

    def set_active(self, root, active):
        if self.fine != active:
            fine_timer(active)
            self.fine = active
        if hasattr(root, "set_vr_active"):
            root.set_vr_active(active)

    def disconnect(self, root, delay=2.0):
        old, self.ov = self.ov, None
        if old is not None:
            try:
                old.close()
            except Exception as exc:
                self.log(f"Не удалось полностью закрыть оверлей: {exc}")
        self.last_hover = None
        self.next_try = time.monotonic() + delay
        self.set_active(root, False)

    def upload(self, img):
        if self.ov is not None:
            self.ov.set_image(img, regions=self.panel.regions)

    def on_config(self):
        if self.ov is not None:
            self.ov.apply_config(self.cfg)
        self.panel.last_key = self.panel.content_key = None
        self.panel.urgent = True
        self.log("Настройки обновлены")

    def _wait(self, now, text):
        self.attempts += 1
        self.next_try = now + 1.0
        if self.attempts == 1 or self.attempts % 5 == 0:
            self.log(text)

    def _connect(self, root, now):
        from .overlay import WristOverlay

        self.set_active(root, False)
        if now < self.next_try:
            return
        if not self.monitor.ready:
            self._wait(now, "Жду подключения шлема и запуска SteamVR…")
            return
        try:
            self.ov = WristOverlay(self.cfg, self.log)
            self.set_active(root, True)
            self.attempts = 0
            self.log("Панель подключена к SteamVR. Окно SlimeWrist остаётся доступным на компьютере.")
            self.upload(self.panel.draw(force=True, compose=False))
        except KeyboardInterrupt:
            raise
        except Exception as e:
            self._wait(now, f"SteamVR пока недоступен ({e}). Ожидаю запуск SteamVR…")

    # ------------------------------------------------------------ one tick

    def tick(self, root):
        now = time.monotonic()
        if self.ov is None:
            self._connect(root, now)
            return
        try:
            self._step(root, now, self.ov)
            self.errors = 0
        except KeyboardInterrupt:
            raise
        except Exception as e:
            self.errors += 1
            if self.errors <= 3 or self.errors % 100 == 0:
                self.log(f"Ошибка в цикле SteamVR ({self.errors}): {e}. Продолжаю работу.")
            if self.errors >= 10:
                self.log("Связь с оверлеем потеряна. Повторю подключение без остановки окна ПК.")
                self.disconnect(root)
                self.errors = 0

    def _regions(self, ov):
        return getattr(ov, "presented_regions", self.panel.regions)

    def _step(self, root, now, ov):
        panel = self.panel
        self._sync_lock(ov)
        press, quit_now = ov.update()
        if quit_now:
            self.log("SteamVR закрыт. Окно SlimeWrist продолжает работу.")
            self.disconnect(root)
            return
        if press:
            bid = panel.press(press, hide_cb=ov.hide_by_user, regions=getattr(ov, "presented_regions", None))
            if bid and (bid.startswith(("set:", "tog:", "step:")) or bid == "move_reset"):
                # config.save() marks its own write as seen, so the reload never fires for a VR
                # press: apply here, or size, shift, tilt and hand change only after a restart
                self.on_config()
        self._draw_if_due(now, ov)
        if hasattr(ov, "update_notifications"):
            ov.update_notifications(getattr(panel, "last_rows", ()))
        if getattr(panel, "test_notice", False) and hasattr(ov, "show_notice"):
            from .notices import sample

            ov.show_notice(sample(), seconds=4.0)
            panel.test_notice = False
        self._highlight(ov)

    def _sync_lock(self, ov):
        """Move mode and the input lock follow the panel; the lock keeps its own unlock button live."""
        locked = getattr(self.panel, "vr_locked", False)
        ov.move_mode = self.panel.page == "move" and not locked
        if hasattr(ov, "set_input_lock"):
            unlock = next((box for box, bid in self._regions(ov) if bid == "lock"), None)
            ov.set_input_lock(locked, unlock)

    def _draw_if_due(self, now, ov):
        panel = self.panel
        if getattr(ov, "layout_changed", False):  # the corner was pulled: draw at the new size
            ov.layout_changed = False
            panel.content_key = None
            panel.urgent = True
        recover_frame = bool(getattr(ov, "needs_frame", lambda: False)())
        if panel.urgent or recover_frame or now >= self.next_draw:
            # A hidden panel updates less often; once shown, state and temperature
            # stay responsive. The OpenVR queue keeps only the latest frame.
            panel.data_interval = 1.0 if ov.visible else 3.0
            pressed = panel.urgent and not recover_frame
            image = panel.draw(force=recover_frame, compose=False)
            if image is not None:
                if pressed and ov.visible and hasattr(ov, "fade_next_image"):
                    ov.fade_next_image()  # a press: the new picture fades in, as in the design
                self.upload(image)
            self.next_draw = now + (0.7 if ov.visible else 3.0)

    def _highlight(self, ov):
        """Hover under the ray (with a haptic tick on a new target) and the press flash."""
        panel = self.panel
        if panel.flash and time.time() > panel.flash_until:
            panel.flash = None
        hov = panel.hit(ov.hover_xy(), regions=getattr(ov, "presented_regions", None))
        if hov and hov != self.last_hover:
            ov.tick()
        self.last_hover = hov
        hl = panel.flash or hov
        box = next((b for b, bid in self._regions(ov) if bid == hl), None) if hl else None
        ov.set_highlight(box, "flash" if panel.flash else ("hover" if hov else None))


def run_vr():
    desktop = desktop_module()
    cfg = Config(os.path.join(base_dir(), "config.json"))
    say = print  # the journal line printer (the module ``log`` holds the journal helpers)
    lower_priority()
    panel = Panel(cfg, say)
    panel.data_interval = 1.0  # visible VR panel: fresh telemetry about once a second
    monitor = ProcessMonitor(_steamvr_has_headset)
    monitor.start()
    vr = VrLoop(panel, cfg, say, monitor)
    try:
        desktop.run(panel, cfg.reload, on_image=vr.upload, on_vr_tick=vr.tick, on_config=vr.on_config)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop()
        fine_timer(False)
        panel.client.stop()
        if vr.ov is not None:
            vr.ov.close()


def fine_timer(on):
    """On Windows a plain sleep() steps in 15.6 ms increments, which would make tracking jerky.
    Enable the 1 ms timer while the panel runs and turn it off on exit."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        winmm = ctypes.WinDLL("winmm")
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(ctypes.c_uint(1))
    except Exception as e:
        log.once("Точный таймер Windows", e)


def lower_priority():
    """Lower the process priority on Windows so the game and SteamVR always come first."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes as W

        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        # Typed: GetCurrentProcess returns a 64-bit pseudo-handle that a plain int would truncate.
        k.GetCurrentProcess.restype = W.HANDLE
        k.SetPriorityClass.argtypes = [W.HANDLE, W.DWORD]
        k.SetPriorityClass.restype = W.BOOL
        if not k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS):
            raise ctypes.WinError(ctypes.get_last_error())
    except Exception as e:
        log.once("Пониженный приоритет процесса", e)


def run_desktop():
    """The PC window only: check the panel and the SlimeVR link without a headset."""
    desktop = desktop_module()
    cfg = Config(os.path.join(base_dir(), "config.json"))
    panel = Panel(cfg, print)
    try:
        desktop.run(panel, cfg.reload)
    finally:
        panel.client.stop()


def run_panel_preview():
    """The wrist panel in a window, driven by the mouse: check it without the headset."""
    from . import panel_preview

    cfg = Config(os.path.join(base_dir(), "config.json"))
    panel = Panel(cfg, print)
    try:
        panel_preview.run(panel, cfg.reload)
    finally:
        panel.client.stop()


def main():
    if "--panel" in sys.argv:
        run_panel_preview()
    elif "--desktop" in sys.argv:
        run_desktop()
    else:
        run_vr()
