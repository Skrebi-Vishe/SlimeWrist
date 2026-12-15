# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Tracker model: body order, warm-up, «switched on cold» and the warnings."""

from __future__ import annotations

import json
import math
import os
import re
import time

from . import solarxr as S
from .i18n import tr, trn

B = S.BodyPart
BODY_ORDER = [
    B.HEAD,
    B.NECK,
    B.UPPER_CHEST,
    B.CHEST,
    B.WAIST,
    B.HIP,
    B.LEFT_HIP,
    B.RIGHT_HIP,
    B.LEFT_UPPER_LEG,
    B.RIGHT_UPPER_LEG,
    B.LEFT_LOWER_LEG,
    B.RIGHT_LOWER_LEG,
    B.LEFT_FOOT,
    B.RIGHT_FOOT,
    B.LEFT_SHOULDER,
    B.RIGHT_SHOULDER,
    B.LEFT_UPPER_ARM,
    B.RIGHT_UPPER_ARM,
    B.LEFT_LOWER_ARM,
    B.RIGHT_LOWER_ARM,
    B.LEFT_HAND,
    B.RIGHT_HAND,
]
BODY_NAMES = {
    B.HEAD: tr("Голова"),
    B.NECK: tr("Шея"),
    B.UPPER_CHEST: tr("Верх груди"),
    B.CHEST: tr("Грудь"),
    B.WAIST: tr("Талия"),
    B.HIP: tr("Таз"),
    B.LEFT_HIP: tr("Левый таз"),
    B.RIGHT_HIP: tr("Правый таз"),
    B.LEFT_UPPER_LEG: tr("Левое бедро"),
    B.RIGHT_UPPER_LEG: tr("Правое бедро"),
    B.LEFT_LOWER_LEG: tr("Левая голень"),
    B.RIGHT_LOWER_LEG: tr("Правая голень"),
    B.LEFT_FOOT: tr("Левая ступня"),
    B.RIGHT_FOOT: tr("Правая ступня"),
    B.LEFT_SHOULDER: tr("Левое плечо"),
    B.RIGHT_SHOULDER: tr("Правое плечо"),
    B.LEFT_UPPER_ARM: tr("Левое плечо (рука)"),
    B.RIGHT_UPPER_ARM: tr("Правое плечо (рука)"),
    B.LEFT_LOWER_ARM: tr("Левое предплечье"),
    B.RIGHT_LOWER_ARM: tr("Правое предплечье"),
    B.LEFT_HAND: tr("Левая кисть"),
    B.RIGHT_HAND: tr("Правая кисть"),
}

# Bosch BMI160 / BMI270 drift with temperature until they reach working warmth, so they get the
# warm-up; LSM6DSV/DSR, ICM-45686/42688, BNO085 are ready after the stillness count. An unknown
# type (an old server sends 0) keeps the warm-up, as before. The «warmup_all» setting gives the
# warm-up to every tracker.
WARMUP_IMUS = (S.ImuType.BMI160, S.ImuType.BMI270, 0)
COLD_C = 15.0  # below this a BMI160 starts a new temperature calibration (firmware v0.5.4)
STARTUP_STILL = 30.0  # a reminder to keep still, not a confirmation of firmware calibration
MIN_WARMUP = 20 * 60.0  # minimum observation time, not a guarantee that the gyro is ready
WARM_WINDOW = 300.0  # window for judging temperature stability, s
WARM_RISE = 0.5  # temperature range to enter the stable state
WARM_LEAVE = 0.8  # hysteresis: small jitter at the threshold does not flip the state
MAX_TEMP_GAP = 15.0  # a long data gap does not confirm stability
REBOOT_GAP = 15.0  # tracker offline longer than this (per SlimeVR) — treated as a restart
BASELINE_WAIT = 3.0  # empty tracker list longer than this — SlimeVR really has no trackers
RESTORE_MAX_AGE = 2 * 60 * 60
_GENERIC_TRACKER_NAME = re.compile(r"^[0-9a-f]{8,}$", re.IGNORECASE)
_GENERIC_DISPLAY_NAME = re.compile(r"^tracker\s+[0-9a-f]{4,}$", re.IGNORECASE)


def valid_battery(value) -> float | None:
    """Return a real percentage; SlimeVR uses 255 as an unknown sentinel."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value < 0 or value > 100:
        return None
    return max(0, min(100, round(value)))


class Warmup:
    """Temperature history since the panel first saw the tracker switched on."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.hist = []  # [(time, °C)]
        self.first_seen = None
        self.first_temp = None
        self.ready = False
        self.has_been_stable = False
        self.was_online = False
        self.offline_since = None
        self.last_upd = None
        self.last_temp_upd = None
        # Whether the panel saw the tracker switch on. Without it «switched on cold» is not shown:
        # the first temperature seen is not the temperature at power-on.
        self.observed_start = False
        self.saw_absent = False  # the panel saw the tracker off or missing
        self.carry_temp = None  # temperature was stable before SlimeWrist closed

    def feed(self, t, online, temp, now):
        if not online:
            if self.offline_since is None:
                self.offline_since = now
            self.was_online = False
            self.saw_absent = True
            return
        if self.offline_since is not None:
            gap = now - self.offline_since
            self.offline_since = None
            if self.first_seen is not None and gap >= REBOOT_GAP:
                # SlimeVR reported the tracker offline for longer than a short dropout:
                # it may have restarted, so observation starts over.
                self.reset()
                self.saw_absent = True
        self.was_online = True
        if self.first_seen is None:
            self.first_seen = now
            self.observed_start = self.saw_absent
        finite = temp is not None and math.isfinite(temp)
        if (
            self.first_temp is None
            and finite
            and self.observed_start
            and now - self.first_seen <= STARTUP_STILL
        ):
            self.first_temp = temp
        if not finite:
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
        if self.carry_temp is not None:
            # After SlimeWrist restarts, earlier stability counts only
            # with fresh measurements and only while the temperature has not drifted.
            if any(stamp <= now - WARM_WINDOW for stamp, _ in self.hist):
                self.carry_temp = None
            elif not self.ready:
                temperatures = [self.carry_temp] + [value for _, value in self.hist]
                if (
                    now - self.first_seen >= MIN_WARMUP
                    and temp >= COLD_C
                    and max(temperatures) - min(temperatures) < WARM_LEAVE
                ):
                    self.ready = True
                else:
                    self.carry_temp = None

    def startup_left(self, now):
        if self.first_seen is None:
            return STARTUP_STILL
        return max(0.0, STARTUP_STILL - (now - self.first_seen))

    def minutes(self, now):
        return 0 if self.first_seen is None else int((now - self.first_seen) // 60)


def _chart_history(history):
    # Keep real samples at 5-second spacing, plus the latest point. The full
    # history remains in Warmup for readiness; plotting does not change it.
    selected = []
    for sample in history:
        if not selected or sample[0] - selected[-1][0] >= 5:
            selected.append(sample)
    if history and selected[-1] != history[-1]:
        selected.append(history[-1])
    return tuple(selected)


class Row:
    def __init__(
        self,
        t,
        name,
        state,
        color,
        temp_txt,
        online_min=0,
        ready=False,
        history=(),
        observed_seconds=0.0,
        thermal_phase="initial",
        warmup=True,
    ):
        self.t, self.name, self.state, self.color, self.temp_txt = t, name, state, color, temp_txt
        self.online_min, self.ready = online_min, ready
        self.history = _chart_history(history)
        self.observed_seconds = observed_seconds
        self.thermal_phase = thermal_phase
        self.warmup = warmup  # False: this sensor needs no warm-up, ready after the stillness count


class Model:
    def __init__(self, cfg):
        self.cfg = cfg
        self.warm = {}
        self._session_last = None
        self._session_online = False
        self.total_online_seconds = 0.0
        self._state_path = None
        self._state_last_save = 0.0
        self._link_up = False
        self._link_since = None
        self._link_down_at = None
        self._link_empty = False
        self._baseline_pending = True  # first tracker list after connecting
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
                w.observed_start = bool(value.get('observed_start', False))
                if not w.observed_start:
                    w.first_temp = None
                last_temp = value.get('last_temp')
                if value.get('ready') and last_temp is not None and math.isfinite(float(last_temp)):
                    w.carry_temp = float(last_temp)
                w.ready = False
                w.was_online = False
                w.hist = [(float(stamp), float(temp)) for stamp, temp in value.get('history', [])][-80:]
                w.last_temp_upd = None
                self.warm[
                    tuple(int(part) if str(part).lstrip('-').isdigit() else part for part in key.split(':'))
                ] = w
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return

    def _save_state(self, now):
        if not self._state_path or now - self._state_last_save < 5:
            return
        data = {'version': 1, 'saved_at': now, 'trackers': {}}
        for key, w in self.warm.items():
            data['trackers'][self._state_key(key)] = {
                'first_seen': w.first_seen,
                'first_temp': w.first_temp,
                'has_been_stable': w.has_been_stable,
                'observed_start': w.observed_start,
                'ready': bool(w.ready),
                'last_temp': w.hist[-1][1] if w.hist else None,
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
        if _GENERIC_TRACKER_NAME.fullmatch(n) or (
            _GENERIC_DISPLAY_NAME.fullmatch(n) and t.body_part in BODY_NAMES
        ):
            n = ""
        if n and not n.startswith("udp://") and not n.startswith("/dev"):
            return n
        if t.body_part in BODY_NAMES:
            return BODY_NAMES[t.body_part]
        return n.replace("udp://", tr("Трекер") + " ") or tr("Трекер")

    def build(self, trackers, now=None, connected=True):
        """Return (rows for the list, warnings).

        connected=False means SlimeWrist has no link to SlimeVR. Tracker state is then
        unknown: warm-up is neither reset nor advanced from this data.
        """
        now = time.time() if now is None else now
        link_up = connected is not False
        self._follow_link(link_up, trackers, now)
        low = self.cfg.get("low_battery", 20)
        items = [t for t in trackers if not t.is_hmd and t.is_imu]
        self._count_session(any(t.status in ONLINE for t in items), now)
        items.sort(key=self._sort_key())

        rows, warns, offline = [], [], []
        for t in items:
            # Some firmware/server combinations expose unknown battery as 255.
            # Normalize once on the detached snapshot so every renderer agrees.
            t.battery = valid_battery(getattr(t, 'battery', None))
            name = self.display_name(t)
            online = t.status in ONLINE
            w = self.warm.get(t.key)
            if w is None:
                w = self.warm[t.key] = Warmup()
                # Appeared after the first tracker list — the panel saw it missing.
                w.saw_absent = link_up and not self._baseline_pending
            upd = getattr(t, "updated", None)
            if link_up and (not online or upd != w.last_upd):  # new data arrived — take it into account
                w.feed(t, online, t.temp, now)
                w.last_upd = upd
            if not online:
                rows.append(Row(t, name, "нет связи", "red", ""))
                offline.append(name)
                continue
            rows.append(self._online_row(t, name, w, now, low, warns))
        warns[:0] = offline_warnings(offline, len(items))
        if link_up and trackers:
            self._baseline_pending = False
        self._save_state(now)
        return rows, warns

    def _follow_link(self, link_up, trackers, now):
        """Track the SlimeVR link: a dropout must not look like trackers restarting."""
        if not link_up and self._link_up:
            self._link_down_at = now
        if link_up and not self._link_up:
            self._link_since, self._link_empty = now, False
            self._baseline_pending = True
            if self._link_down_at is not None:
                # A disconnect seen right before losing the SlimeVR link is
                # part of the same dropout, not a confirmed tracker restart.
                for w in self.warm.values():
                    if w.offline_since is not None and w.offline_since >= self._link_down_at - REBOOT_GAP:
                        w.offline_since = None
        self._link_up = link_up
        if link_up and self._baseline_pending:
            if not trackers:
                self._link_empty = True
            elif self._link_empty and now - self._link_since >= BASELINE_WAIT:
                self._baseline_pending = False

    def _count_session(self, any_online, now):
        """Wall-clock session time: overlapping trackers count once, regardless of
        tracker count. No time accrues across an all-offline observation."""
        previous = self._session_last
        if previous is not None and self._session_online and any_online:
            self.total_online_seconds += max(0.0, now - previous)
        self._session_last = now if previous is None else max(previous, now)
        self._session_online = any_online

    def _sort_key(self):
        if self.cfg.get("order", "body") == "body":
            return lambda t: (
                BODY_ORDER.index(t.body_part) if t.body_part in BODY_ORDER else 100,
                self.display_name(t),
            )
        return lambda t: (self.display_name(t).lower(),)

    def _online_row(self, t, name, w, now, low, warns):
        """The row of a tracker on the link: state text, colour, readiness and warnings."""
        bmi160 = t.imu_type == S.ImuType.BMI160
        temp_txt = "" if t.temp is None else f"{t.temp:.1f}°"
        # Report a cold start only if the panel saw the tracker switch on.
        cold_start = bmi160 and w.observed_start and w.first_temp is not None and w.first_temp < COLD_C
        if cold_start:
            warns.append(
                ("red", tr("{name}: включён холодным. Выключите и включите, когда согреется", name=name))
            )
        startup_left = w.startup_left(now) if w.observed_start else 0.0
        if not needs_warmup(t, self.cfg):
            if t.battery is not None and t.battery <= low:
                warns.append(("amber", tr("{name}: заряд {pct} %", name=name, pct=t.battery)))
            ready = startup_left == 0
            w.has_been_stable |= ready
            state, color = (
                (f"не трогать {max(1, math.ceil(startup_left))} с", "amber")
                if not ready
                else ("готов", "green")
            )
            observed = max(0.0, now - w.first_seen) if w.first_seen is not None else 0.0
            return Row(
                t,
                name,
                state,
                color,
                temp_txt,
                w.minutes(now),
                ready,
                w.hist,
                observed,
                "stable" if ready else "initial",
                warmup=False,
            )
        state, color = tracker_state(t, w, now, startup_left, cold_start)
        if t.battery is not None and t.battery <= low:
            warns.append(("amber", tr("{name}: заряд {pct} %", name=name, pct=t.battery)))
        ready = (
            w.ready
            and not cold_start
            and t.temp is not None
            and startup_left == 0
            and bool(w.hist)
            and now - w.hist[-1][0] <= MAX_TEMP_GAP
        )
        w.has_been_stable |= ready
        phase = (
            "stable"
            if ready
            else "initial"
            if w.minutes(now) < MIN_WARMUP // 60
            else "adjusting"
            if w.has_been_stable
            else "settling"
        )
        if color == "muted":
            phase = "no_data"
        observed = max(0.0, now - w.first_seen) if w.first_seen is not None else 0.0
        return Row(t, name, state, color, temp_txt, w.minutes(now), ready, w.hist, observed, phase)


ONLINE = (S.TrackerStatus.OK, S.TrackerStatus.BUSY, S.TrackerStatus.OCCLUDED)


def needs_warmup(t, cfg) -> bool:
    """Whether this tracker gets the warm-up count (BMI160/BMI270, or every one by the setting)."""
    return bool(cfg.get("warmup_all", False)) or getattr(t, "imu_type", 0) in WARMUP_IMUS


def tracker_state(t, w, now, startup_left, cold_start):
    """(state text, colour name) of a tracker on the link."""
    if startup_left > 0:
        return f"не трогать {max(1, math.ceil(startup_left))} с", "amber"
    if cold_start:
        return "вкл. холодным", "red"
    if t.temp is not None and t.temp < COLD_C:
        return "холодный", "blue"
    if t.temp is None:
        return "ждём температуру", "muted"
    if not w.hist or now - w.hist[-1][0] > MAX_TEMP_GAP:
        return "нет свежей температуры", "muted"
    if w.ready:
        return f"стабильно · {w.minutes(now)} мин", "green"
    minutes = w.minutes(now)
    if minutes < MIN_WARMUP // 60:
        return f"греется {minutes}/{int(MIN_WARMUP // 60)} мин", "amber"
    return ("температура меняется" if w.has_been_stable else "ждём стабильности"), "amber"


def offline_warnings(offline, total):
    """Warnings for trackers without a link: by name for one or two, grouped for more."""
    if not offline:
        return []
    if len(offline) <= 2:
        return [("red", tr("{name}: нет связи", name=n)) for n in reversed(offline)]
    if len(offline) == total:
        return [("red", tr("Ни один трекер не на связи. Включены ли трекеры и та же ли у них Wi‑Fi сеть?"))]
    return [
        (
            "red",
            trn(
                len(offline),
                "Нет связи: {n} трекер — {names}",
                "Нет связи: {n} трекера — {names}",
                "Нет связи: {n} трекеров — {names}",
                names=", ".join(offline),
            ),
        )
    ]


def duration_text(seconds: float) -> str:
    minutes = max(0, int(seconds // 60))
    hours, minutes = divmod(minutes, 60)
    return tr("{h} ч {m:02d} мин", h=hours, m=minutes) if hours else tr("{m} мин", m=minutes)
