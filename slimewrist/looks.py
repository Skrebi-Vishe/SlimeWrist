# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""How a tracker is presented: one shared vocabulary for the wrist panel and the PC window.

The model describes trackers in its own terms (``row.state``, ``row.color``, ``row.ready``).
``Look`` turns that into the design's kinds, colours and short texts, so both screens
say the same thing in the same words.
"""

from __future__ import annotations

import math

from . import theme
from .i18n import tk, tr, trn
from .model import MIN_WARMUP
from .panel import body_icon_name

HOLD = 30  # seconds a tracker must lie still after switching on
WARM_MIN = int(MIN_WARMUP // 60)

# kind -> (main colour, light colour for icons and the top of pillar fills)
KIND = {
    "ready": (theme.GREEN, "#D6F7EA"),
    "warm": (theme.AMBER, "#FFEBCB"),
    "hold": (theme.PURPLE, "#E8E1FF"),
    "cold": (theme.BLUE, "#DCEBFF"),
    "off": (theme.RED, "#FFDADB"),
    "none": ("#4A5568", "#6B778A"),
}
# The PC window keeps one palette: the app's blue for «ready», amber for «wait»,
# red for «problem» (a cold start needs a restart, so it is a problem), grey for «not connected».
# Colour says how serious; the problem icon (``problem_icon``) says what. The VR panel keeps KIND.
PC_KIND = {
    "ready": (theme.ACCENT, "#D8EFFB"),
    "warm": (theme.AMBER, "#FFEBCB"),
    "hold": (theme.AMBER, "#FFEBCB"),
    "cold": (theme.RED, "#FFDADB"),
    "off": ("#8B95A5", "#C3CBD6"),  # not connected: grey, as «offline» everywhere (Steam, Discord)
    "none": KIND["none"],
}
MUTED, SOFT, FAINT, RED = theme.MUTED, theme.SECONDARY, theme.PC_FAINT, theme.RED

# alert line tones: background + alpha, border + alpha, text, dot
TONE = {
    "bad": ("#401E28", 230, theme.RED, 102, "#FBDADC", theme.RED),
    "warn": ("#3C2E1A", 230, theme.AMBER, 107, "#FBE9CC", theme.AMBER),
    "cold": ("#1A2840", 230, theme.BLUE, 102, "#DCEBFF", theme.BLUE),
    "ok": ("#16342E", 230, theme.GREEN, 102, "#D6F7EA", theme.GREEN),
    "info": ("#182C3E", 230, theme.ACCENT, 107, "#D8EFFB", theme.ACCENT),
    "calm": ("#000000", 0, "#000000", 0, MUTED, theme.GREEN),
}

ABBR = {
    "chest": tk("abbr.chest", "ГР"),
    "upper_chest": tk("abbr.upper_chest", "ГР"),
    "hip": tk("abbr.hip", "ТЗ"),
    "waist": tk("abbr.waist", "ТЗ"),
    "head": tk("abbr.head", "ГЛ"),
    "neck": tk("abbr.neck", "ШЯ"),
    "upper_leg_l": tk("abbr.upper_leg_l", "БЛ"),
    "upper_leg_r": tk("abbr.upper_leg_r", "БП"),
    "lower_leg_l": tk("abbr.lower_leg_l", "ГЛ"),
    "lower_leg_r": tk("abbr.lower_leg_r", "ГП"),
    "foot_l": tk("abbr.foot_l", "СЛ"),
    "foot_r": tk("abbr.foot_r", "СП"),
    "upper_arm_l": tk("abbr.upper_arm_l", "ПЛ"),
    "upper_arm_r": tk("abbr.upper_arm_r", "ПП"),
    "lower_arm_l": tk("abbr.lower_arm_l", "ЛЛ"),
    "lower_arm_r": tk("abbr.lower_arm_r", "ЛП"),
    "hand_l": tk("abbr.hand_l", "КЛ"),
    "hand_r": tk("abbr.hand_r", "КП"),
}
SHORT_NAME = {
    "chest": tr("Грудь"),
    "upper_chest": tr("Грудь"),
    "hip": tr("Таз"),
    "waist": tr("Таз"),
    "head": tr("Голова"),
    "neck": tr("Шея"),
    "upper_leg_l": tr("Бедро Л"),
    "upper_leg_r": tr("Бедро П"),
    "lower_leg_l": tr("Голень Л"),
    "lower_leg_r": tr("Голень П"),
    "foot_l": tr("Ступня Л"),
    "foot_r": tr("Ступня П"),
    "upper_arm_l": tk("short.upper_arm_l", "Плечо Л"),
    "upper_arm_r": tk("short.upper_arm_r", "Плечо П"),
    "lower_arm_l": tr("Предпл. Л"),
    "lower_arm_r": tr("Предпл. П"),
    "hand_l": tr("Кисть Л"),
    "hand_r": tr("Кисть П"),
}


ADVICE = {
    "off": tr("Включите трекер и проверьте заряд. Он появится здесь сам, как только выйдет на связь."),
    "cold": tr("Включён холодным. Выключите, подержите 10–15 минут в тепле и включите снова."),
    "hold": tr("Не трогайте трекер, пока идёт отсчёт неподвижности."),
    "warm": tr("Пусть лежит неподвижно: прогрев закончится сам, приложение покажет, когда готов."),
    "ready": tr("Готов к игре. Перед входом в игру сделайте полный сброс."),
    "ready_low": tr("Готов, но заряд низкий. Поставьте трекер на зарядку после игры."),
}


def advice(look) -> str:
    """What to do with this tracker now, in one sentence (the «Подробно» panel)."""
    if look.kind == "ready" and look.low_bat:
        return ADVICE["ready_low"]
    return ADVICE.get(look.kind, "")


def minutes_up(seconds: float) -> int:
    return max(1, math.ceil(seconds / 60))


class Look:
    """Kind, colours and the design's texts for one tracker row."""

    def __init__(self, row, live, low, colors=KIND):
        self.row = row
        t = row.t
        self.name = row.name or tr("Трекер")
        self.icon = body_icon_name(t.body_part)
        self.short_name = SHORT_NAME.get(self.icon, self.name)
        words = self.name.split()
        self.abbr = ABBR.get(self.icon) or (
            (words[1][0] + words[0][0]).upper() if len(words) >= 2 else self.name[:2].upper()
        )
        self.bat = t.battery
        from .session_watch import FORECAST

        self.left = FORECAST.left_min(getattr(t, "key", None)) if live and self.bat is not None else None
        self.low_bat = live and self.bat is not None and self.bat <= low
        self.temp = None if not row.temp_txt else float(row.temp_txt.rstrip("°"))
        state = row.state or ""
        if not live:
            kind = "none"
        elif state == "нет связи":
            kind = "off"
        elif state.startswith("не трогать"):
            kind = "hold"
        elif row.color == "blue" or state == "вкл. холодным":
            kind = "cold"
        elif row.ready:
            kind = "ready"
        elif row.color == "muted":
            kind = "none"
        else:
            kind = "warm"
        self.kind = kind
        self.warms = getattr(row, "warmup", True)  # False: ready right after the stillness count
        self.color, self.light = colors[kind]
        seen = getattr(row, "observed_seconds", row.online_min * 60)
        self.seen = seen
        if kind == "ready":
            stable = max(0, int(row.online_min - WARM_MIN))
            self.state = (
                tr("Готов · низкий заряд")
                if self.low_bat
                else tr("Готов · стабилен {m} мин", m=stable)
                if self.warms
                else tr("Готов")
            )
            self.short = tr("Низкий заряд") if self.low_bat else tr("Готов")
            self.value = tr("заряд {pct}%", pct=self.bat) if self.low_bat else self.temp_short()
            self.p, self.progress = 1.0, tr("готов")
        elif kind == "warm":
            adjusting = getattr(row, "thermal_phase", "") == "adjusting"
            left = max(0.0, MIN_WARMUP - seen)
            done = int(min(seen, MIN_WARMUP) // 60)
            self.state = (
                tr("Температура меняется")
                if adjusting
                else tr("Прогрев · осталось {m} мин", m=minutes_up(left))
            )
            self.short = (
                tr("Прогрев · стабилизация") if adjusting else tr("Прогрев · {m} мин", m=minutes_up(left))
            )
            self.value = tr("{done}/{total} мин", done=done, total=WARM_MIN)
            self.p = max(min(1.0, seen / MIN_WARMUP), 0.04)
            self.progress = tr("{done} / {total} мин", done=done, total=WARM_MIN)
        elif kind == "hold":
            digits = "".join(ch for ch in state if ch.isdigit())
            left = int(digits) if digits else HOLD
            self.state, self.short, self.value = (
                tr("Не трогать · ещё {s} с", s=left),
                tr("Не трогать · {s} с", s=left),
                tr("{s} с", s=left),
            )
            self.p, self.progress = (
                1 - left / HOLD,
                tr("неподвижность {done} / {total} с", done=HOLD - left, total=HOLD),
            )
        elif kind == "cold":
            self.state, self.short, self.value = (
                tr("Холодный · перезапустите в тепле"),
                tr("Холодный"),
                self.temp_short(),
            )
            self.p, self.progress = 0.08, tr("ниже 15 °C")
        elif kind == "off":
            self.bat = self.temp = None  # old values of a lost tracker would mislead
            self.state, self.short, self.value = (
                tr("Нет связи · проверьте питание"),
                tr("Нет связи"),
                tr("нет связи"),
            )
            self.p, self.progress = 0.0, tr("нет данных")
        else:
            text = tr("нет данных") if not live else tr(state[:1].upper() + state[1:])
            self.state, self.short, self.value = text, text, "—"
            self.p, self.progress = 0.0, tr("нет данных") if not live else "—"
        self.state_color = (
            FAINT
            if not live
            else MUTED
            if kind == "ready" and not self.low_bat
            # the PC window: a low charge needs charging, a problem, so red like its percent
            else RED
            if kind == "ready" and colors is PC_KIND
            else self.color
        )
        # what the problem is, as an icon next to the state (PC window): shape, not only colour
        self.problem_icon = (
            "help_wifi"
            if kind == "off"
            else "help_thermo"
            if kind == "cold"
            else "battery"
            if kind == "ready" and self.low_bat
            else None
        )
        self.value_color = (
            RED
            if (self.low_bat and kind == "ready") or (kind == "off" and colors is not PC_KIND)
            else SOFT
            if kind == "ready"
            else self.color
        )

    def temp_short(self):
        return "—" if self.temp is None else f"{self.temp:.1f}°"

    def bat_short(self):
        return "—" if self.bat is None else f"{self.bat}%"

    def bat_color(self):
        return RED if self.low_bat else SOFT


def alerts_for(looks: list[Look]) -> list[tuple[str, int | None, str]]:
    """Problems as (text, tracker index, tone), most important first."""
    out = []

    def group(items, single, many, tone):
        if len(items) == 1:
            out.append((single(items[0][1]), items[0][0], tone))
        elif items:
            # names would not fit a one-line warning; the count is enough
            out.append((f"{many} · {trackers_count(len(items))}", items[0][0], tone))

    indexed = list(enumerate(looks))
    group(
        [x for x in indexed if x[1].kind == "off"],
        lambda t: tr("{name} не на связи", name=t.name),
        tr("Нет связи"),
        "bad",
    )
    group(
        [x for x in indexed if x[1].low_bat],
        lambda t: tr("{name} · заряд {pct}%", name=t.name, pct=t.bat),
        tr("Низкий заряд"),
        "warn",
    )
    group(
        [x for x in indexed if x[1].kind == "cold"],
        lambda t: tr("{name} включён холодным — перезапустите в тепле", name=t.name),
        tr("Включены холодными"),
        "cold",
    )
    return out


def trackers_count(n: int) -> str:
    """«5 трекеров»: the number with the word in the right form."""
    return trn(n, "{n}\u00a0трекер", "{n}\u00a0трекера", "{n}\u00a0трекеров")


def warnings_count(n: int) -> str:
    return trn(n, "{n}\u00a0предупреждение", "{n}\u00a0предупреждения", "{n}\u00a0предупреждений")
