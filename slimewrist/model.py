"""Логика панели: порядок трекеров по телу, прогрев, «включён холодным», предупреждения."""
import math
import json
import os
import re
import time

from . import solarxr as S

B = S.BodyPart
BODY_ORDER = [
    B.HEAD, B.NECK, B.UPPER_CHEST, B.CHEST, B.WAIST, B.HIP,
    B.LEFT_HIP, B.RIGHT_HIP,
    B.LEFT_UPPER_LEG, B.RIGHT_UPPER_LEG, B.LEFT_LOWER_LEG, B.RIGHT_LOWER_LEG,
    B.LEFT_FOOT, B.RIGHT_FOOT,
    B.LEFT_SHOULDER, B.RIGHT_SHOULDER, B.LEFT_UPPER_ARM, B.RIGHT_UPPER_ARM,
    B.LEFT_LOWER_ARM, B.RIGHT_LOWER_ARM, B.LEFT_HAND, B.RIGHT_HAND,
]
BODY_NAMES = {
    B.HEAD: "Голова", B.NECK: "Шея", B.UPPER_CHEST: "Верх груди", B.CHEST: "Грудь",
    B.WAIST: "Талия", B.HIP: "Таз", B.LEFT_HIP: "Левый таз", B.RIGHT_HIP: "Правый таз",
    B.LEFT_UPPER_LEG: "Левое бедро", B.RIGHT_UPPER_LEG: "Правое бедро",
    B.LEFT_LOWER_LEG: "Левая голень", B.RIGHT_LOWER_LEG: "Правая голень",
    B.LEFT_FOOT: "Левая ступня", B.RIGHT_FOOT: "Правая ступня",
    B.LEFT_SHOULDER: "Левое плечо", B.RIGHT_SHOULDER: "Правое плечо",
    B.LEFT_UPPER_ARM: "Левое плечо (рука)", B.RIGHT_UPPER_ARM: "Правое плечо (рука)",
    B.LEFT_LOWER_ARM: "Левое предплечье", B.RIGHT_LOWER_ARM: "Правое предплечье",
    B.LEFT_HAND: "Левая кисть", B.RIGHT_HAND: "Правая кисть",
}

COLD_C = 15.0          # ниже этого BMI160 начинает новую температурную калибровку (прошивка v0.5.4)
STARTUP_STILL = 30.0   # напоминание о неподвижности, не подтверждение калибровки прошивки
MIN_WARMUP = 20 * 60.0 # минимальное время наблюдения, не гарантия готовности гироскопа
WARM_WINDOW = 300.0    # окно оценки стабильности температуры, с
WARM_RISE = 0.5        # диапазон температуры для входа в стабильное состояние
WARM_LEAVE = 0.8       # гистерезис: небольшое колебание у порога не меняет статус туда-сюда
MAX_TEMP_GAP = 15.0   # длинный пропуск данных не подтверждает стабильность
OFFLINE_RESET = 120.0 # краткий обрыв сети не должен запускать весь прогрев заново
RESTORE_MAX_AGE = 2 * 60 * 60
_GENERIC_TRACKER_NAME = re.compile(r"^[0-9a-f]{8,}$", re.IGNORECASE)
_GENERIC_DISPLAY_NAME = re.compile(r"^tracker\s+[0-9a-f]{4,}$", re.IGNORECASE)

def valid_battery(value):
    """Return a real percentage; SlimeVR uses 255 as an unknown sentinel."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0 or value > 100:
        return None
    return max(0, min(100, int(round(value))))


class Warmup:
    """История температуры с момента, как панель увидела включённый трекер."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.hist = []          # [(время, °C)]
        self.first_seen = None
        self.first_temp = None
        self.ready = False
        self.has_been_stable = False
        self.was_online = False
        self.offline_since = None
        self.last_upd = None
        self.last_temp_upd = None

    def feed(self, t, online, temp, now):
        if not online:
            if self.was_online and self.offline_since is None:
                self.offline_since = now
            self.was_online = False
            if self.offline_since is not None and now - self.offline_since > OFFLINE_RESET:
                self.reset()
            return
        self.offline_since = None
        self.was_online = True
        if self.first_seen is None:
            self.first_seen, self.first_temp = now, temp
        elif self.first_temp is None and temp is not None:
            self.first_temp = temp
        if temp is None or not math.isfinite(temp):
            self.ready = False
            return
        stamp = getattr(t, "temp_updated", getattr(t, "updated", now))
        if stamp == self.last_temp_upd:
            if self.hist and now - self.hist[-1][0] > MAX_TEMP_GAP:
                self.ready = False
            return
        self.last_temp_upd = stamp
        if self.hist and now - self.hist[-1][0] > MAX_TEMP_GAP:
            self.hist.clear()
        self.hist.append((now, temp))
        cut = now - WARM_WINDOW - 30
        while len(self.hist) > 2 and self.hist[0][0] < cut:
            self.hist.pop(0)
        was_ready = self.ready
        self.ready = False
        if now - self.first_seen >= MIN_WARMUP and temp >= COLD_C:
            old = [sample for sample in self.hist if sample[0] <= now - WARM_WINDOW]
            if old:
                start = old[-1][0]
                temperatures = [value for stamp, value in self.hist if stamp >= start]
                self.ready = max(temperatures) - min(temperatures) < (WARM_LEAVE if was_ready else WARM_RISE)
                self.has_been_stable |= self.ready

    def startup_left(self, now):
        if self.first_seen is None:
            return STARTUP_STILL
        return max(0.0, STARTUP_STILL - (now - self.first_seen))

    def minutes(self, now):
        return 0 if self.first_seen is None else int((now - self.first_seen) // 60)


def _chart_history(history):
    # Keep real samples at 5-second spacing, plus the latest point. The full
    # history remains in Warmup for readiness; plotting does not change it.
    selected=[]
    for sample in history:
        if not selected or sample[0]-selected[-1][0]>=5:
            selected.append(sample)
    if history and selected[-1]!=history[-1]:selected.append(history[-1])
    return tuple(selected)


class Row:
    def __init__(self, t, name, state, color, temp_txt, online_min=0, ready=False, history=(), observed_seconds=0., thermal_phase="initial"):
        self.t, self.name, self.state, self.color, self.temp_txt = t, name, state, color, temp_txt
        self.online_min, self.ready = online_min, ready
        self.history = _chart_history(history)
        self.observed_seconds = observed_seconds
        self.thermal_phase = thermal_phase


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        self.warm = {}
        self._session_last = None
        self._session_online = False
        self.total_online_seconds = 0.
        self._state_path = None
        self._state_last_save = 0.
        path = getattr(cfg, 'path', None)
        if path:
            self._state_path = os.path.join(os.path.dirname(path), 'slimewrist-warmup-state.json')
            self._load_state(time.time())

    @staticmethod
    def _state_key(key):
        return ':'.join(str(part) for part in key) if isinstance(key, (tuple, list)) else str(key)

    def _load_state(self, now):
        if not self._state_path:
            return
        try:
            with open(self._state_path, encoding='utf-8') as fh:
                data = json.load(fh)
            saved = float(data.get('saved_at', 0))
            if now - saved > RESTORE_MAX_AGE:
                return
            for key, value in (data.get('trackers') or {}).items():
                w = Warmup()
                w.first_seen = float(value.get('first_seen')) if value.get('first_seen') is not None else None
                w.first_temp = value.get('first_temp')
                w.has_been_stable = bool(value.get('has_been_stable'))
                w.ready = False
                w.was_online = False
                w.hist = [(float(stamp), float(temp)) for stamp, temp in value.get('history', [])][-80:]
                w.last_temp_upd = None
                self.warm[tuple(int(part) if str(part).lstrip('-').isdigit() else part for part in key.split(':'))] = w
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return

    def _save_state(self, now):
        if not self._state_path or now - self._state_last_save < 5:
            return
        data = {'version': 1, 'saved_at': now, 'trackers': {}}
        for key, w in self.warm.items():
            data['trackers'][self._state_key(key)] = {
                'first_seen': w.first_seen, 'first_temp': w.first_temp,
                'has_been_stable': w.has_been_stable,
                'history': w.hist[-80:],
            }
        try:
            tmp = self._state_path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(data, fh, ensure_ascii=False)
            os.replace(tmp, self._state_path)
            self._state_last_save = now
        except OSError:
            return

    def display_name(self, t):
        n = (t.name or "").strip()
        if (_GENERIC_TRACKER_NAME.fullmatch(n)
                or (_GENERIC_DISPLAY_NAME.fullmatch(n) and t.body_part in BODY_NAMES)):
            n = ""
        if n and not n.startswith("udp://") and not n.startswith("/dev"):
            return n
        if t.body_part in BODY_NAMES:
            return BODY_NAMES[t.body_part]
        return n.replace("udp://", "Трекер ") or "Трекер"

    def build(self, trackers, now=None):
        """Вернуть (строки для списка, предупреждения)."""
        now = time.time() if now is None else now
        low = self.cfg.get("low_battery", 20)
        items = [t for t in trackers if not t.is_hmd and t.is_imu]
        active={t.key for t in items if t.status in (S.TrackerStatus.OK,S.TrackerStatus.BUSY,S.TrackerStatus.OCCLUDED)}
        # Wall-clock session time: overlapping trackers count once, regardless
        # of tracker count. No time accrues across an all-offline observation.
        previous=self._session_last
        if previous is not None and self._session_online and active:
            self.total_online_seconds+=max(0.,now-previous)
        self._session_last=now if previous is None else max(previous,now)
        self._session_online=bool(active)
        if self.cfg.get("order", "body") == "body":
            def key(t):
                bp = t.body_part
                return (BODY_ORDER.index(bp) if bp in BODY_ORDER else 100, self.display_name(t))
        else:
            def key(t):
                return (self.display_name(t).lower(),)
        items.sort(key=key)

        rows, warns, offline = [], [], []
        for t in items:
            # Some firmware/server combinations expose unknown battery as 255.
            # Normalize once on the detached snapshot so every renderer agrees.
            t.battery = valid_battery(getattr(t, 'battery', None))
            name = self.display_name(t)
            online = t.status in (S.TrackerStatus.OK, S.TrackerStatus.BUSY, S.TrackerStatus.OCCLUDED)
            w = self.warm.setdefault(t.key, Warmup())
            upd = getattr(t, "updated", None)
            if not online or upd != w.last_upd:     # новые данные пришли — учесть (а не на каждую перерисовку)
                w.feed(t, online, t.temp, now)
                w.last_upd = upd
            bmi160 = t.imu_type == S.ImuType.BMI160
            temp_txt = "" if t.temp is None else f"{t.temp:.1f}°"
            if not online:
                rows.append(Row(t, name, "нет связи", "red", ""))
                offline.append(name)
                continue
            cold_start = bmi160 and w.first_temp is not None and w.first_temp < COLD_C
            if cold_start:
                warns.append(("red", f"{name}: включён холодным. Выключите и включите, когда согреется"))
            startup_left = w.startup_left(now)
            if startup_left > 0:
                seconds = max(1, math.ceil(startup_left))
                state, color = f"не трогать {seconds} с", "amber"
            elif cold_start:
                state, color = "вкл. холодным", "red"
            elif t.temp is not None and t.temp < COLD_C:
                state, color = "холодный", "blue"
            elif t.temp is None:
                state, color = "ждём температуру", "muted"
            elif not w.hist or now-w.hist[-1][0]>MAX_TEMP_GAP:
                state,color = "нет свежей температуры", "muted"
            elif w.ready:
                state, color = f"стабильно · {w.minutes(now)} мин", "green"
            else:
                minutes = w.minutes(now)
                state = (f"греется {minutes}/{int(MIN_WARMUP // 60)} мин"
                         if minutes < MIN_WARMUP // 60 else "температура меняется" if w.has_been_stable else "ждём стабильности")
                color = "amber"
            if t.battery is not None and t.battery <= low:
                warns.append(("amber", f"{name}: заряд {t.battery} %"))
            ready = w.ready and not cold_start and t.temp is not None and startup_left == 0 and bool(w.hist) and now-w.hist[-1][0]<=MAX_TEMP_GAP
            w.has_been_stable |= ready
            phase = "stable" if ready else "initial" if w.minutes(now)<MIN_WARMUP//60 else "adjusting" if w.has_been_stable else "settling"
            if color=="muted":phase="no_data"
            rows.append(Row(t, name, state, color, temp_txt, w.minutes(now), ready, w.hist,
                            max(0., now - w.first_seen) if w.first_seen is not None else 0., phase))
        if offline:
            if len(offline) <= 2:
                for n in offline:
                    warns.insert(0, ("red", f"{n}: нет связи"))
            elif len(offline) == len(items):
                warns.insert(0, ("red", "Ни один трекер не на связи. Включены ли трекеры и та же ли у них Wi‑Fi сеть?"))
            else:
                warns.insert(0, ("red", f"Нет связи: {len(offline)} трекеров — " + ", ".join(offline)))
        self._save_state(now)
        return rows, warns

def duration_text(seconds):
    minutes=max(0,int(seconds//60));hours,minutes=divmod(minutes,60)
    return f'{hours} ч {minutes:02d} мин' if hours else f'{minutes} мин'
