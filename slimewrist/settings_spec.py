# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Every setting described once, for both places that show it.

The PC window and the VR panel lay settings out differently (the VR panel is small, so it uses
shorter hints and labels), but the names, hints, choices and value formats come from here.
Change a text in one place and both stay in step.
"""

from __future__ import annotations

# key -> title, PC hint, VR hint (None: same as PC), choices [(value, PC label, VR label or None)]
# A VR title may differ: "vr_title".
SPEC: dict[str, dict] = {
    "move": {
        "title": "Переместить панель рукой",
        "vr_title": "Переместить рукой",
        "pc": "В VR: Настройки → Переместить, затем хват другим контроллером",
        "vr": "Хват другим контроллером",
    },
    "hand": {"title": "Рука", "pc": "", "opts": [("left", "Левая", None), ("right", "Правая", None)]},
    "side": {
        "title": "Где на руке",
        "pc": "",
        "opts": [("back", "Как часы", None), ("palm", "На ладони", "Ладонь")],
    },
    "width_m": {
        "title": "Размер панели",
        "pc": "Ширина на руке; шире и выше — за уголок в VR: Настройки → Переместить",
        "vr": "Ширина на руке",
    },
    "shift_cm": {"title": "Сдвиг вдоль руки", "pc": "Ближе к кисти или к локтю", "vr": "К кисти или к локтю"},
    "tilt_deg": {"title": "Наклон панели", "pc": ""},
    "ray_pitch": {
        "title": "Наклон луча",
        "pc": "Если точка не там, куда смотрит контроллер",
        "vr": "Если точка луча смещена",
    },
    "show_mode": {
        "title": "Когда показывать",
        "pc": "Панель на руке в VR",
        "vr": "",
        "opts": [
            ("wrist", "Поворот руки", "Поворот"),
            ("always", "Всегда", None),
            ("button", "По кнопке", "Кнопка"),
        ],
    },
    "button": {
        "title": "Кнопка",
        "pc": "Двойное нажатие",
        "opts": [
            ("menu", "Меню", None),
            ("grip", "Grip", None),
            ("a", "A", None),
            ("trigger", "Курок", None),
        ],
    },
    "wrist_angle": {"title": "Угол появления", "pc": "Больше — появляется легче", "vr": "Больше — легче"},
    "clock": {"title": "Часы и дата", "pc": "В шапке VR-панели", "vr": "В шапке панели"},
    "vr_panel": {
        "title": "VR-панель",
        "vr_title": "Панель",
        "pc": "Свёрнута — раскрывается стрелкой · Всегда раскрыта — все трекеры сразу",
        "vr": "Свёрнута — раскрывается стрелкой",
        "opts": [("collapsed", "Свёрнута", None), ("expanded", "Всегда раскрыта", None)],
    },
    "vr_background": {
        "title": "Фон в VR",
        "pc": "Непрозрачный, с мягким оттенком сцены",
        "vr": "Оттенок сцены",
        "opts": [("solid", "Обычный", None), ("soft", "Адаптивный", None)],
    },
    "order": {
        "title": "Порядок трекеров",
        "vr_title": "Порядок",
        "pc": "И в этом окне, и в VR",
        "vr": "Трекеров на панели",
        "opts": [("body", "По телу", None), ("name", "По имени", None)],
    },
    "low_battery": {
        "title": "Предупреждать о заряде",
        "vr_title": "Заряд",
        "pc": "Уведомление в VR, когда заряд ниже",
        "vr": "Предупреждать, когда меньше",
    },
}


def row(kind: str, key: str, where: str = "pc", extra=None) -> tuple:
    """(kind, key, title, hint, choices or ``extra``) for the PC window (``pc``) or the VR panel."""
    item = SPEC[key]
    vr = where == "vr"
    title = item.get("vr_title", item["title"]) if vr else item["title"]
    hint = item.get("vr", item["pc"]) if vr else item["pc"]
    if hint is None:
        hint = item["pc"]
    if "opts" in item and extra is None:
        extra = [(v, (short or label) if vr else label) for v, label, short in item["opts"]]
    return (kind, key, title, hint, extra)


def fmt(key: str, v) -> str:
    """A stepper's value the way both the PC window and the VR panel write it."""
    if key == "width_m":
        return f"{round(v * 100)} см"
    if key == "wrist_angle":
        return f"{int(v)}°"
    if key == "low_battery":
        return f"{int(v)} %"
    if key == "shift_cm":
        return "0 см" if v == 0 else f"{abs(int(v))} см {'к кисти' if v > 0 else 'к локтю'}"
    if key == "ray_pitch":
        return "0°" if not v else (f"{abs(int(v))}° вниз" if v < 0 else f"{int(v)}° вверх")
    if key == "tilt_deg":
        return f"{int(v):+d}°" if v else "0°"
    if key == "break_h":
        return f"{int(v)} ч" if v else "нет"
    return str(v)
