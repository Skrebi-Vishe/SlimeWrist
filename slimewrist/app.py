"""Main loop: SlimeVR data → wrist panel image → SteamVR overlay and the PC window."""

import os
import sys
import time

from . import settings_page, wrist_panel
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
        # new tracker data redraws at most once a second (temperature changes all the time);
        # after a button press — at once
        due = force or self.urgent or self.base is None or now - self.base_time >= self.data_interval
        if ckey != self.content_key and due:
            state = (rows, connected, paused, locked, warns, reset, self.ui)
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
            self.content_key = ckey
            self.base_time, self.urgent = now, False
            self.last_key = None
        elif force and self.base is not None:
            self.last_key = None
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


def run_vr():
    from .overlay import WristOverlay

    desktop = desktop_module()
    cfg = Config(os.path.join(base_dir(), "config.json"))
    log = print
    lower_priority()
    panel = Panel(cfg, log)
    panel.data_interval = 1.0  # visible VR panel: fresh telemetry about once a second
    state = {
        "ov": None,
        "attempts": 0,
        "next_try": 0.0,
        "errors": 0,
        "last_hover": None,
        "next_draw": 0.0,
        "fine": False,
    }

    monitor = ProcessMonitor(_steamvr_has_headset)
    monitor.start()

    def set_active(root, active):
        if state["fine"] != active:
            fine_timer(active)
            state["fine"] = active
        if hasattr(root, "set_vr_active"):
            root.set_vr_active(active)

    def disconnect(root, delay=2.0):
        old, state["ov"] = state["ov"], None
        if old is not None:
            try:
                old.close()
            except Exception as exc:
                log(f"Не удалось полностью закрыть оверлей: {exc}")
        state["last_hover"] = None
        state["next_try"] = time.monotonic() + delay
        set_active(root, False)

    def upload(img):
        ov = state["ov"]
        if ov is None:
            return
        ov.set_image(img, regions=panel.regions)

    def on_config():
        ov = state["ov"]
        if ov is not None:
            ov.apply_config(cfg)
        panel.last_key = panel.content_key = None
        panel.urgent = True
        log("Настройки обновлены")

    def on_vr_tick(root):
        now = time.monotonic()
        ov = state["ov"]
        if ov is None:
            set_active(root, False)
            if now < state["next_try"]:
                return
            if not monitor.ready:
                state["attempts"] += 1
                state["next_try"] = now + 1.0
                if state["attempts"] == 1 or state["attempts"] % 5 == 0:
                    log("Жду подключения PICO 4 и запуска SteamVR…")
                return
            try:
                ov = WristOverlay(cfg, log)
                state["ov"] = ov
                set_active(root, True)
                state["attempts"] = 0
                log("Панель подключена к SteamVR. Окно SlimeWrist остаётся доступным на компьютере.")
                upload(panel.draw(force=True, compose=False))
            except KeyboardInterrupt:
                raise
            except Exception as e:
                state["attempts"] += 1
                state["next_try"] = now + 1.0
                if state["attempts"] == 1 or state["attempts"] % 5 == 0:
                    log(f"SteamVR пока недоступен ({e}). Ожидаю запуск SteamVR…")
            return

        try:
            ov.move_mode = panel.page == "move" and not getattr(panel, 'vr_locked', False)
            if hasattr(ov, 'set_input_lock'):
                unlock = next(
                    (box for box, bid in getattr(ov, "presented_regions", panel.regions) if bid == 'lock'),
                    None,
                )
                ov.set_input_lock(getattr(panel, 'vr_locked', False), unlock)
            press, quit_now = ov.update()
            if quit_now:
                log("SteamVR закрыт. Окно SlimeWrist продолжает работу.")
                disconnect(root)
                return
            if press:
                panel.press(press, hide_cb=ov.hide_by_user, regions=getattr(ov, "presented_regions", None))
            recover_frame = bool(getattr(ov, 'needs_frame', lambda: False)())
            if panel.urgent or recover_frame or now >= state["next_draw"]:
                # A hidden panel updates less often; once shown, state and temperature
                # stay responsive. The OpenVR queue keeps only the latest frame.
                panel.data_interval = 1.0 if ov.visible else 3.0
                image = panel.draw(force=recover_frame, compose=False)
                if image is not None:
                    upload(image)
                state["next_draw"] = now + (0.7 if ov.visible else 3.0)
            if hasattr(ov, 'update_notifications'):
                ov.update_notifications(getattr(panel, 'last_rows', ()))
            if getattr(panel, 'test_notice', False) and hasattr(ov, 'show_notice'):
                from .notices import sample

                ov.show_notice(sample(), seconds=4.0)
                panel.test_notice = False
            if panel.flash and time.time() > panel.flash_until:
                panel.flash = None
            hov = panel.hit(ov.hover_xy(), regions=getattr(ov, "presented_regions", None))
            if hov and hov != state["last_hover"]:
                ov.tick()
            state["last_hover"] = hov
            hl = panel.flash or hov
            box = (
                next((b for b, bid in getattr(ov, "presented_regions", panel.regions) if bid == hl), None)
                if hl
                else None
            )
            ov.set_highlight(box, "flash" if panel.flash else ("hover" if hov else None))
            state["errors"] = 0
        except KeyboardInterrupt:
            raise
        except Exception as e:
            state["errors"] += 1
            if state["errors"] <= 3 or state["errors"] % 100 == 0:
                log(f"Ошибка в цикле SteamVR ({state['errors']}): {e}. Продолжаю работу.")
            if state["errors"] >= 10:
                log("Связь с оверлеем потеряна. Повторю подключение без остановки окна ПК.")
                disconnect(root)
                state["errors"] = 0

    try:
        desktop.run(panel, cfg.reload, on_image=upload, on_vr_tick=on_vr_tick, on_config=on_config)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop()
        fine_timer(False)
        panel.client.stop()
        ov = state["ov"]
        if ov is not None:
            ov.close()


def fine_timer(on):
    """On Windows a plain sleep() steps in 15.6 ms increments, which would make tracking jerky.
    Enable the 1 ms timer while the panel runs and turn it off on exit."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        winmm = ctypes.windll.winmm
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
    except Exception:
        pass


def lower_priority():
    """Lower the process priority on Windows so the game and SteamVR always come first."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        BELOW_NORMAL_PRIORITY_CLASS = 0x00004000
        k = ctypes.windll.kernel32
        k.SetPriorityClass(k.GetCurrentProcess(), BELOW_NORMAL_PRIORITY_CLASS)
    except Exception:
        pass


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
