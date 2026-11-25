"""Главный цикл: данные SlimeVR → картинка панели → SteamVR (или окно на рабочем столе)."""
import os
import sys
import time

from .config import Config
from .model import Model
from .panel import highlight, render
from . import settings_page
from .runtime_probe import ProcessMonitor, process_running
from .slime import SlimeClient


class Panel:
    """Общая часть для VR и окна на рабочем столе: данные, рисование, нажатия."""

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
        self.urgent = False         # после нажатия перерисовать без задержки
        self.data_interval = 1.0    # как часто перерисовывать ради новых данных трекеров, с
        self.page = "main"          # "main", "settings" или "move"
        self.settings_tab = 0       # открытая вкладка настроек
        self.vr_locked = False
        self.event_history = []
        self._last_event = ""
        self.last_rows = ()
        self.last_warns = ()

    def draw(self, hover_xy=None, force=False, compose=True):
        """Нарисовать, если что-то изменилось. Вернуть картинку или None.

        Тяжёлая часть (вся панель) рисуется только когда меняются данные: трекеры, часы, сброс,
        настройки. Подсветка кнопки под пальцем и вспышка нажатия накладываются поверх готовой
        картинки — это почти бесплатно, поэтому наведение не нагружает компьютер.
        """
        now = time.time()
        if self.flash and now > self.flash_until:
            self.flash = None
        if self.page in ("settings", "move"):
            ckey = (self.page, self.settings_tab, time.strftime("%H:%M"), repr(sorted(self.cfg.data.items())))
        else:
            trackers, connected, paused, reset = self.client.snapshot()
            rows, warns = self.model.build(trackers, now)
            self.last_rows, self.last_warns = tuple(rows), tuple(warns)
            if self.cfg.error:
                warns.insert(0, ("red", self.cfg.error))
            left = round(max(0, reset[1] - now)) if reset else None
            ckey = ("main", time.strftime("%H:%M"), connected, paused, left, bool(self.cfg.get("clock", True)), bool(self.cfg.get("vr_compact", False)), self.cfg.get("vr_background","soft"),
                    tuple((r.name, r.state, r.color, r.temp_txt, r.t.battery, r.t.body_part, int(r.history[-1][0]//5) if r.history else None) for r in rows),
                    tuple(warns))
        ckey+=(bool(getattr(self.cfg,'gpu_material',False)),int(getattr(self.cfg,'_ambient_revision',0)),bool(getattr(self,'vr_locked',False)))
        if self.page=='main':ckey+=(int(self.model.total_online_seconds//60),tuple(r.online_min for r in rows))
        # новые данные трекеров перерисовываем не чаще раза в секунду (температура меняется постоянно);
        # после нажатия кнопки — сразу
        due = force or self.urgent or self.base is None or now - self.base_time >= self.data_interval
        if ckey != self.content_key and due:
            if self.page == "settings":
                self.base, self.regions = settings_page.render_settings(self.cfg, now=now, tab=self.settings_tab)
            elif self.page == "move":
                self.base, self.regions = settings_page.render_move(self.cfg, now=now)
            else:
                self.base, self.regions = render(rows, warns, connected, paused, reset, self.cfg, now=now,
                                                locked=getattr(self,'vr_locked',False),total_seconds=self.model.total_online_seconds)
            if self.page in ('settings','move'):
                from .panel import add_lock_control
                self.base,box=add_lock_control(self.base,False)
                self.regions.append((box,'lock'))
            self.content_key = ckey
            self.base_time, self.urgent = now, False
            self.last_key = None
        elif force and self.base is not None:
            self.last_key = None
        ckey = self.content_key
        if not compose:              # VR: подсветку рисует отдельный оверлей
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
        for (x0, y0, x1, y1), bid in (self.regions if regions is None else regions):
            if x0 <= x <= x1 and y0 <= y <= y1:
                return bid if not getattr(self,'vr_locked',False) or bid=='lock' else None
        return None

    def apply_config(self):
        self.client.configure(self.cfg["slimevr_host"], int(self.cfg["slimevr_port"]))
        self.content_key = self.last_key = None
        self.urgent = True

    def press(self, xy, hide_cb=None, regions=None):
        bid = self.hit(xy,regions)
        if not bid:
            return None
        self.urgent = True
        try:
            self._do(bid, hide_cb)
        except Exception as e:      # например, в config.json вручную вписали что-то не то
            self.log(f"Не удалось выполнить «{bid}»: {type(e).__name__}: {e}")
        self.flash, self.flash_until = bid, time.time() + 0.35
        self.log(f"Нажата кнопка: {bid}")
        return bid

    def _do(self, bid, hide_cb):
        c = self.client
        if bid == 'lock':
            self.vr_locked=not getattr(self,'vr_locked',False)
            self.page='main'
        elif bid == 'reconnect':
            c.reconnect()
            self._last_event = 'Переподключение к SlimeVR'
            setattr(self.cfg, '_last_event', self._last_event)
        elif bid == "settings":
            self.page = "settings"
        elif bid == "back":
            self.page = "main"
        elif bid.startswith("tab:"):
            self.settings_tab = int(bid.split(":")[1])
        elif bid == "move":
            self.page = "move"
        elif bid == "move_done":
            self.page = "settings"
        elif bid == "move_reset":
            settings_page.reset_position(self.cfg)
        elif bid.startswith(("set:", "tog:", "step:")):
            settings_page.apply(self.cfg, bid)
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
            labels = {"full": "полный сброс", "yaw": "горизонтальный сброс",
                      "mount": "Body", "feet": "Feet"}
            stamp = time.strftime("%H:%M:%S")
            self._last_event = f"{stamp} · {labels[bid]}"
            setattr(self.cfg, "_last_event", self._last_event)
            history = getattr(self, "event_history", [])
            self.event_history = history
            history.append((time.time(), labels[bid]))
            del history[:-24]


def base_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _steamvr_has_headset():
    """Не вызываем openvr.init до появления активного SteamVR-композитора.

    openvr.init может сам запустить SteamVR. Это неудобно: если PICO ещё не
    подключён, SteamVR открывает окно «шлем не обнаружен» и уходит в ошибку.
    Композитор запускается только после появления рабочего HMD-драйвера.
    """
    if sys.platform != "win32":
        return True
    try:
        return process_running("vrcompositor.exe")
    except OSError:
        # Do not start SteamVR automatically when presence cannot be checked.
        return False



def run_vr():
    from .overlay import WristOverlay
    from . import desktop_qt as desktop
    cfg = Config(os.path.join(base_dir(), "config.json"))
    log = print
    lower_priority()
    panel = Panel(cfg, log)
    panel.data_interval = 1.0       # видимая VR-панель: свежая телеметрия примерно раз в секунду
    state = {"ov": None, "attempts": 0, "next_try": 0.0, "errors": 0, "last_hover": None, "next_draw": 0.0, "fine": False}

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
        ov.set_image(img,regions=panel.regions)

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
            ov.move_mode = panel.page == "move" and not getattr(panel,'vr_locked',False)
            if hasattr(ov,'set_input_lock'):
                unlock=next((box for box,bid in getattr(ov,"presented_regions",panel.regions) if bid=='lock'),None)
                ov.set_input_lock(getattr(panel,'vr_locked',False),unlock)
            press, quit_now = ov.update()
            if quit_now:
                log("SteamVR закрыт. Окно SlimeWrist продолжает работу.")
                disconnect(root)
                return
            if press:
                panel.press(press, hide_cb=ov.hide_by_user,regions=getattr(ov,"presented_regions",None))
            recover_frame = bool(getattr(ov, 'needs_frame', lambda: False)())
            if panel.urgent or recover_frame or now >= state["next_draw"]:
                # Скрытая панель обновляется реже; при показе состояние и температура
                # остаются отзывчивыми. Очередь OpenVR хранит только последний кадр.
                panel.data_interval = 1.0 if ov.visible else 3.0
                image = panel.draw(force=recover_frame, compose=False)
                if image is not None:
                    upload(image)
                state["next_draw"] = now + (0.7 if ov.visible else 3.0)
            if hasattr(ov, 'update_notifications'):
                ov.update_notifications(getattr(panel, 'last_rows', ()))
            if panel.flash and time.time() > panel.flash_until:
                panel.flash = None
            hov = panel.hit(ov.hover_xy(),regions=getattr(ov,"presented_regions",None))
            if hov and hov != state["last_hover"]:
                ov.tick()
            state["last_hover"] = hov
            hl = panel.flash or hov
            box = next((b for b, bid in getattr(ov,"presented_regions",panel.regions) if bid == hl), None) if hl else None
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
    """На Windows обычный sleep() «шагает» по 15,6 мс — палец отслеживался бы рывками.
    Включаем точный таймер (1 мс) на время работы панели, при выходе выключаем."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        winmm = ctypes.windll.winmm
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
    except Exception:
        pass


def lower_priority():
    """Понизить приоритет панели на Windows, чтобы игра и SteamVR всегда были важнее."""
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
    """Окно на рабочем столе: проверить панель и связь со SlimeVR без шлема."""
    from . import desktop_qt as desktop
    cfg = Config(os.path.join(base_dir(), "config.json"))
    panel = Panel(cfg, print)
    try:
        desktop.run(panel, cfg.reload)
    finally:
        panel.client.stop()


def main():
    if "--desktop" in sys.argv:
        run_desktop()
    else:
        run_vr()
