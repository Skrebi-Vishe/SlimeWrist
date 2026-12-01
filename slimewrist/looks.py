"""How a tracker is presented: one shared vocabulary for the wrist panel and the PC window.

The model describes trackers in its own terms (``row.state``, ``row.color``, ``row.ready``).
``Look`` turns that into the design's kinds, colours and short texts, so both screens
say the same thing in the same words.
"""

from __future__ import annotations

import math

from .model import MIN_WARMUP
from .panel import body_icon_name

HOLD = 30  # seconds a tracker must lie still after switching on
WARM_MIN = int(MIN_WARMUP // 60)

# kind -> (main colour, light colour for icons and the top of pillar fills)
KIND = {
    "ready": ("#71DDB4", "#D6F7EA"),
    "warm": ("#F0C17A", "#FFEBCB"),
    "hold": ("#B7A6FF", "#E8E1FF"),
    "cold": ("#82BBFF", "#DCEBFF"),
    "off": ("#F49598", "#FFDADB"),
    "none": ("#4A5568", "#6B778A"),
}
MUTED, SOFT, FAINT, RED = "#A1AFC2", "#C6D1E2", "#7F8DA2", "#F49598"

# alert line tones: background + alpha, border + alpha, text, dot
TONE = {
    "bad": ("#401E28", 230, "#F49598", 102, "#FBDADC", "#F49598"),
    "warn": ("#3C2E1A", 230, "#F0C17A", 107, "#FBE9CC", "#F0C17A"),
    "cold": ("#1A2840", 230, "#82BBFF", 102, "#DCEBFF", "#82BBFF"),
    "ok": ("#16342E", 230, "#71DDB4", 102, "#D6F7EA", "#71DDB4"),
    "info": ("#182C3E", 230, "#71C8F2", 107, "#D8EFFB", "#71C8F2"),
    "calm": ("#000000", 0, "#000000", 0, MUTED, "#71DDB4"),
}

ABBR = {
    "chest": "ГР",
    "upper_chest": "ГР",
    "hip": "ТЗ",
    "waist": "ТЗ",
    "head": "ГЛ",
    "neck": "ШЯ",
    "upper_leg_l": "БЛ",
    "upper_leg_r": "БП",
    "lower_leg_l": "ГЛ",
    "lower_leg_r": "ГП",
    "foot_l": "СЛ",
    "foot_r": "СП",
    "upper_arm_l": "ПЛ",
    "upper_arm_r": "ПП",
    "lower_arm_l": "ЛЛ",
    "lower_arm_r": "ЛП",
    "hand_l": "КЛ",
    "hand_r": "КП",
}
SHORT_NAME = {
    "chest": "Грудь",
    "upper_chest": "Грудь",
    "hip": "Таз",
    "waist": "Таз",
    "head": "Голова",
    "neck": "Шея",
    "upper_leg_l": "Бедро Л",
    "upper_leg_r": "Бедро П",
    "lower_leg_l": "Голень Л",
    "lower_leg_r": "Голень П",
    "foot_l": "Ступня Л",
    "foot_r": "Ступня П",
    "upper_arm_l": "Плечо Л",
    "upper_arm_r": "Плечо П",
    "lower_arm_l": "Предпл. Л",
    "lower_arm_r": "Предпл. П",
    "hand_l": "Кисть Л",
    "hand_r": "Кисть П",
}


def minutes_up(seconds: float) -> int:
    return max(1, math.ceil(seconds / 60))


class Look:
    """Kind, colours and the design's texts for one tracker row."""

    def __init__(self, row, live, low):
        self.row = row
        t = row.t
        self.name = row.name or "Трекер"
        self.icon = body_icon_name(t.body_part)
        self.short_name = SHORT_NAME.get(self.icon, self.name)
        words = self.name.split()
        self.abbr = ABBR.get(self.icon) or (
            (words[1][0] + words[0][0]).upper() if len(words) >= 2 else self.name[:2].upper()
        )
        self.bat = t.battery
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
        self.color, self.light = KIND[kind]
        seen = getattr(row, "observed_seconds", row.online_min * 60)
        self.seen = seen
        if kind == "ready":
            stable = max(0, int(row.online_min - WARM_MIN))
            self.state = "Готов · низкий заряд" if self.low_bat else f"Готов · стабилен {stable} мин"
            self.short = "Низкий заряд" if self.low_bat else "Готов"
            self.value = f"заряд {self.bat}%" if self.low_bat else self.temp_short()
            self.p, self.progress = 1.0, "готов"
        elif kind == "warm":
            adjusting = getattr(row, "thermal_phase", "") == "adjusting"
            left = max(0.0, MIN_WARMUP - seen)
            done = int(min(seen, MIN_WARMUP) // 60)
            self.state = "Температура меняется" if adjusting else f"Прогрев · осталось {minutes_up(left)} мин"
            self.short = "Стабилизация" if adjusting else f"Прогрев · {minutes_up(left)} мин"
            self.value = f"{done}/{WARM_MIN} мин"
            self.p = max(min(1.0, seen / MIN_WARMUP), 0.04)
            self.progress = f"{done} / {WARM_MIN} мин"
        elif kind == "hold":
            digits = "".join(ch for ch in state if ch.isdigit())
            left = int(digits) if digits else HOLD
            self.state, self.short, self.value = (
                f"Не трогать · ещё {left} с",
                f"Не трогать · {left} с",
                f"{left} с",
            )
            self.p, self.progress = 1 - left / HOLD, f"неподвижность {HOLD - left} / {HOLD} с"
        elif kind == "cold":
            self.state, self.short, self.value = (
                "Холодный · перезапустите в тепле",
                "Холодный",
                self.temp_short(),
            )
            self.p, self.progress = 0.08, "ниже 15 °C"
        elif kind == "off":
            self.bat = self.temp = None  # old values of a lost tracker would mislead
            self.state, self.short, self.value = "Нет связи · проверьте питание", "Нет связи", "нет связи"
            self.p, self.progress = 0.0, "нет данных"
        else:
            text = "нет данных" if not live else state[:1].upper() + state[1:]
            self.state, self.short, self.value = text, text, "—"
            self.p, self.progress = 0.0, "нет данных" if not live else "—"
        self.state_color = (
            FAINT if not live else MUTED if kind == "ready" and not self.low_bat else self.color
        )
        self.value_color = (
            RED
            if (self.low_bat and kind == "ready") or kind == "off"
            else SOFT
            if kind == "ready"
            else self.color
        )

    def temp_short(self):
        return "—" if self.temp is None else f"{self.temp:.1f}°"

    def temp_long(self):
        return "—" if self.temp is None else f"{self.temp:.1f} °C"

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
            out.append((f"{many} · {len(items)} {trackers_word(len(items))}", items[0][0], tone))

    indexed = list(enumerate(looks))
    group([x for x in indexed if x[1].kind == "off"], lambda t: f"{t.name} не на связи", "Нет связи", "bad")
    group(
        [x for x in indexed if x[1].low_bat], lambda t: f"{t.name} · заряд {t.bat}%", "Низкий заряд", "warn"
    )
    group(
        [x for x in indexed if x[1].kind == "cold"],
        lambda t: f"{t.name} включён холодным — перезапустите в тепле",
        "Включены холодными",
        "cold",
    )
    return out


def trackers_word(n: int) -> str:
    """«трекер» in the form that goes with ``n``: 1 трекер, 2 трекера, 5 трекеров."""
    if n % 10 == 1 and n % 100 != 11:
        return "трекер"
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return "трекера"
    return "трекеров"


def warnings_word(n: int) -> str:
    return "предупреждение" if n == 1 else "предупреждения" if 1 < n < 5 else "предупреждений"
