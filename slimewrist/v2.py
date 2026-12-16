# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""SlimeWrist 2.0: what the panel shows from SteamVR and what it announces.

* sections of the open panel: «Шлем и контроллеры», and — when no SlimeVR trackers are
  online — the connected SteamVR kit (Vive, Tundra or PICO Motion; kits are never mixed);
* the status line that replaces SlimeVR's reset buttons for a SteamVR kit;
* notices: headset charge (20 % and 10 %), low controllers, a break reminder;
* the session: start, notice history and a summary for «Итог сеанса».
"""

from __future__ import annotations

import time

from . import theme
from .i18n import low, number, tr
from .steamvr_devices import KITS, ROLES, SteamVRDevices, fmt_left

LOW_DEVICE = 20  # % for controllers and kit trackers


def _pct(b):
    return f"{int(round(b))}%" if b is not None else "—"


FALLBACK = {
    "hmd": "headset",
    "left": "controller",
    "right": "controller",
    "waist": "waist",
    "chest": "chest",
    "left_foot": "foot_l",
    "right_foot": "foot_r",
    "left_knee": "lower_leg_l",
    "right_knee": "lower_leg_r",
    "left_elbow": "lower_arm_l",
    "right_elbow": "lower_arm_r",
    "left_thigh": "upper_leg_l",
    "right_thigh": "upper_leg_r",
    "left_ankle": "foot_l",
    "right_ankle": "foot_r",
}


def _icon(d):
    """SteamVR's own icon for this device; without it the matching SlimeVR body icon."""
    return d.icon or FALLBACK.get(d.kind if d.kind != "tracker" else d.role, "waist")


def _dev_item(d, kit_label=None):
    item = _make_item(d, kit_label)
    item.abbr = d.abbr if kit_label else ""
    return item


def _make_item(d, kit_label=None):
    from .wrist_panel import Dev

    b = d.battery
    if kit_label:  # a tracker of a SteamVR kit
        role = ROLES.get(d.role, (d.role or tr("Трекер"), ""))[0]
        if not d.valid:
            return Dev(
                f"t{d.index}",
                f"{kit_label} · {low(role)}",
                role,
                _icon(d),
                b,
                tr("нет трекинга"),
                tr("Нет трекинга · проверьте, видит ли его шлем или станции"),
                (tr("Роль"), role),
                (tr("Заряд"), _pct(b)),
                tr("из SteamVR"),
                p=0.0,
                tone="bad",
            )
        state = (
            tr("Низкий заряд · {role}", role=low(role))
            if b is not None and b <= LOW_DEVICE
            else tr("Отслеживается · {role}", role=low(role))
        )
        return Dev(
            f"t{d.index}",
            f"{kit_label} · {low(role)}",
            role,
            _icon(d),
            b,
            _pct(b),
            state,
            (tr("Роль"), role),
            (tr("Заряд"), _pct(b)),
            tr("из SteamVR"),
        )
    if d.charging:
        state, prog = tr("Заряжается"), tr("заряжается")
    elif d.minutes_left is not None:
        state, prog = (
            tr("Хватит на {left}", left=fmt_left(d.minutes_left)),
            tr("расход {rate} %/мин", rate=number(d.rate)),
        )
    else:
        state, prog = (tr("На связи") if d.valid else tr("Нет трекинга")), tr("из SteamVR")
    if b is not None and b <= LOW_DEVICE and not d.charging:
        state = tr("Скоро сядет · {state}", state=low(state))
    return Dev(
        d.kind,
        d.name,
        d.short,
        _icon(d),
        b,
        _pct(b),
        state,
        (tr("Хватит ещё"), fmt_left(d.minutes_left)),
        (tr("Заряд"), _pct(b)),
        prog,
    )


class V2:
    """Owned by the Panel; ``poll`` is fed by the SteamVR loop."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.devices = SteamVRDevices()
        self.session_start = None
        self.history: list[tuple[float, str, str, str]] = []  # (time, tone, title, sub)
        self._warned: dict = {}
        self._break_at = None
        self.last_summary = None

    # ------------------------------------------------------------ data

    def poll(self, system, poses):
        self.devices.poll(system, poses)
        if self.session_start is None:
            self.session_start = time.time()

    def digest(self):
        return tuple(
            (d.kind, d.index, None if d.battery is None else int(d.battery), d.charging, d.valid)
            for d in self.devices.devices
        )

    def view(self, slime_live: bool):
        """(sections, kit, extra_alerts) for the wrist panel's ``ui``."""
        sections, alerts = [], []
        kit = None
        if not slime_live:
            name = self.devices.kit()
            trackers = self.devices.kit_trackers()
            if name and trackers:
                label = KITS[name]
                beta = tr("{kit} · бета", kit=label)  # no hardware to test them on: a beta
                order = list(ROLES)
                trackers = sorted(trackers, key=lambda d: order.index(d.role) if d.role in order else 99)
                items = [_dev_item(d, label) for d in trackers]
                sections.append((tr("Трекеры · {kit} · из SteamVR", kit=beta), items))
                ok = sum(1 for d in trackers if d.valid)
                kit = {
                    "name": name,
                    "label": label,
                    "status": self._kit_status(name),
                    "line": f"{ok}/{len(trackers)} · {beta}",
                    "beta": tr("Бета: поддержка {kit} пока тестовая и может работать неточно", kit=label),
                }
                for d, it in zip(trackers, items, strict=True):
                    if not d.valid:
                        alerts.append(("bad", tr("{name} — нет трекинга", name=it.name), None))
                    elif d.battery is not None and d.battery <= LOW_DEVICE:
                        alerts.append(
                            ("warn", tr("{name} · заряд {pct}", name=it.name, pct=_pct(d.battery)), None)
                        )
        if self.cfg.get("dev_show", True):
            hc = self.devices.headset_and_controllers()
            if hc:
                sections.append((tr("Шлем и контроллеры · из SteamVR"), [_dev_item(d) for d in hc]))
                for d in hc:
                    if d.battery is not None and not d.charging and d.battery <= LOW_DEVICE:
                        alerts.append(
                            (
                                "bad" if d.battery <= 10 else "warn",
                                tr("{name} · заряд {pct}", name=d.name, pct=_pct(d.battery)),
                                None,
                            )
                        )
        return sections, kit, alerts

    def _kit_status(self, name):
        if name == "pico":
            return tr("Калибровка PICO Motion — в шлеме, приложение Motion Tracker"), "info"
        bases = self.devices.bases()
        if not bases:
            return tr("Базовые станции не найдены"), "warn"
        seen = sum(1 for b in bases if b.valid)
        if seen < len(bases):
            return tr("Базовые станции {seen}/{n} · трекинг может сбиться", seen=seen, n=len(bases)), "bad"
        return tr("Базовые станции {seen}/{n} · трекинг в норме", seen=seen, n=len(bases)), "ok"

    # ------------------------------------------------------------ notices

    def notices(self, now=None):
        """New notices (as ``notices.Notice``) for this moment; each is also kept in the history."""
        from .notices import BATTERY, BREAK, COLOR, Notice

        now = now or time.time()
        out = []
        warn = self.cfg.get("hmd_warn", "both")
        for d in self.devices.headset_and_controllers():
            if d.battery is None or d.charging:
                self._warned.pop(d.kind, None)
                continue
            levels = (20, 10) if d.kind == "hmd" else (LOW_DEVICE,)
            if d.kind == "hmd":
                levels = {"both": (20, 10), "10": (10,), "off": ()}.get(warn, (20, 10))
            hit = [lv for lv in levels if d.battery <= lv]
            if not hit:
                if d.battery > max(levels or (0,)) + 3:
                    self._warned.pop(d.kind, None)
                continue
            lv = min(hit)
            if self._warned.get(d.kind, 999) <= lv:
                continue
            self._warned[d.kind] = lv
            left = tr("хватит ~{left}", left=fmt_left(d.minutes_left)) if d.minutes_left else ""
            out.append(
                Notice(
                    BATTERY,
                    d.name,
                    f"{_pct(d.battery)}" + (f" · {left}" if left else ""),
                    COLOR[BATTERY],
                    _icon(d),
                    _pct(d.battery),
                )
            )
            self._log(
                "bad" if lv <= 10 else "warn",
                tr("{name} · заряд {pct}", name=d.name, pct=_pct(d.battery)),
                left or tr("низкий заряд"),
                now,
            )
        hours = float(self.cfg.get("break_h", 2) or 0)
        if hours and self.session_start:
            if self._break_at is None:
                self._break_at = self.session_start + hours * 3600
            if now >= self._break_at:
                self._break_at = now + hours * 3600
                spent = int((now - self.session_start) // 3600)
                out.append(
                    Notice(
                        BREAK,
                        tr("Вы в VR уже {h} ч", h=spent),
                        tr("самое время сделать перерыв"),
                        COLOR[BREAK],
                        "ui_help_clock",
                    )
                )
                self._log("info", tr("Вы в VR уже {h} ч", h=spent), tr("перерыв?"), now)
        return out

    def _log(self, tone, title, sub, now):
        self.history.append((now, tone, title, sub))
        del self.history[:-30]

    def log_tracker_notice(self, notice):
        self._log("bad", f"{notice.title} · {notice.detail}".strip(" ·"), "", time.time())

    # ------------------------------------------------------------ session

    def summary(self):
        """(minutes, [(name, pct)], [(tone, text)]) for «Итог сеанса»."""
        start = self.session_start or time.time()
        minutes = int((time.time() - start) // 60)
        charge = [
            (d.name, d.battery)
            for d in self.devices.headset_and_controllers()
            if d.battery is not None and d.battery <= 35
        ]
        drops = getattr(self, "drops", None)
        lost = [
            ("bad", tr("{name} · обрывов связи: {n}", name=n, n=c))
            for n, c in (drops.worst() if drops else [])
        ]
        issues = (lost + [(tone, title) for _t, tone, title, _s in self.history if tone == "bad"][-3:])[:3]
        return minutes, charge, issues

    def end_session(self):
        if self.session_start:
            self.last_summary = self.summary()
        self.session_start = None
        self._break_at = None


TONE_COLOR = {
    "warn": theme.AMBER,
    "bad": theme.RED,
    "info": theme.ACCENT,
    "ok": theme.GREEN,
    "off": "#B4BDCA",
}
