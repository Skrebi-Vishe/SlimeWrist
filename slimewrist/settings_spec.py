# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Every setting described once, for both places that show it.

The PC window and the VR panel lay settings out differently (the VR panel is small, so it uses
shorter hints and labels), but the names, hints, choices and value formats come from here.
Change a text in one place and both stay in step.
"""

from __future__ import annotations

from .i18n import tk, tr

# key -> title, PC hint, VR hint (None: same as PC), choices [(value, PC label, VR label or None)]
# A VR title may differ: "vr_title".
SPEC: dict[str, dict] = {
    "move": {
        "title": tr("Переместить панель рукой"),
        "vr_title": tr("Переместить рукой"),
        "pc": tr("В VR: Настройки → Переместить, затем хват другим контроллером"),
        "vr": tr("Хват другим контроллером"),
    },
    "hand": {
        "title": tr("Рука"),
        "pc": "",
        "opts": [("left", tr("Левая"), None), ("right", tr("Правая"), None)],
    },
    "side": {
        "title": tr("Где на руке"),
        "pc": "",
        "opts": [("back", tr("Как часы"), None), ("palm", tr("На ладони"), tr("Ладонь"))],
    },
    "width_m": {
        "title": tr("Размер панели"),
        "pc": tr("Ширина на руке; шире и выше — за уголок в VR: Настройки → Переместить"),
        "vr": tr("Ширина на руке"),
    },
    "shift_cm": {
        "title": tr("Сдвиг вдоль руки"),
        "pc": tr("Ближе к кисти или к локтю"),
        "vr": tr("К кисти или к локтю"),
    },
    "tilt_deg": {"title": tr("Наклон панели"), "pc": ""},
    "ray_pitch": {
        "title": tr("Наклон луча"),
        "pc": tr("Если точка не там, куда смотрит контроллер"),
        "vr": tr("Если точка луча смещена"),
    },
    "show_mode": {
        "title": tr("Когда показывать"),
        "pc": tr("Панель на руке в VR"),
        "vr": "",
        "opts": [
            ("wrist", tr("Поворот руки"), tk("show.turn", "Поворот")),
            ("always", tr("Всегда"), None),
            ("button", tr("По кнопке"), tr("Кнопка")),
        ],
    },
    "button": {
        "title": tr("Кнопка"),
        "pc": tr("Двойное нажатие"),
        "opts": [
            ("menu", tr("Меню"), None),
            ("grip", "Grip", None),
            ("a", "A", None),
            ("trigger", tr("Курок"), None),
        ],
    },
    "wrist_angle": {
        "title": tr("Угол появления"),
        "pc": tr("Больше — появляется легче"),
        "vr": tr("Больше — легче"),
    },
    "clock": {"title": tr("Часы и дата"), "pc": tr("В шапке VR-панели"), "vr": tr("В шапке панели")},
    "vr_panel": {
        "title": tr("VR-панель"),
        "vr_title": tr("Панель"),
        "pc": tr("Свёрнута — раскрывается стрелкой · Всегда раскрыта — все трекеры сразу"),
        "vr": tr("Свёрнута — раскрывается стрелкой"),
        "opts": [("collapsed", tr("Свёрнута"), None), ("expanded", tr("Всегда раскрыта"), None)],
    },
    "vr_background": {
        "title": tr("Фон в VR"),
        "pc": tr("Непрозрачный, с мягким оттенком сцены"),
        "vr": tr("Оттенок сцены"),
        "opts": [("solid", tr("Обычный"), None), ("soft", tr("Адаптивный"), None)],
    },
    "order": {
        "title": tr("Порядок трекеров"),
        "vr_title": tr("Порядок"),
        "pc": tr("И в этом окне, и в VR"),
        "vr": tr("Трекеров на панели"),
        "opts": [("body", tr("По телу"), None), ("name", tr("По имени"), None)],
    },
    "warmup_all": {
        "title": tr("Прогрев для всех трекеров"),
        "pc": tr("Отсчёт 20 минут прогрева и для LSM6DSV, ICM и других. Нужен он только BMI160 и BMI270"),
    },
    "economy": {
        "title": tr("Экономия при малом числе кадров"),
        "pc": tr("Если SteamVR пропускает кадры, панель отключает анимации, пока кадров снова не хватит"),
    },
    "low_battery": {
        "title": tr("Предупреждать о заряде"),
        "vr_title": tr("Заряд"),
        "pc": tr("Уведомление в VR, когда заряд ниже"),
        "vr": tr("Предупреждать, когда меньше"),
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
        return tr("{n} см", n=round(v * 100))
    if key == "wrist_angle":
        return f"{int(v)}°"
    if key == "low_battery":
        return f"{int(v)} %"
    if key == "shift_cm":
        if v == 0:
            return tr("{n} см", n=0)
        return tr("{n} см к кисти" if v > 0 else "{n} см к локтю", n=abs(int(v)))
    if key == "ray_pitch":
        return "0°" if not v else (tr("{n}° вниз", n=abs(int(v))) if v < 0 else tr("{n}° вверх", n=int(v)))
    if key in ("notify_dx_cm", "notify_dy_cm"):
        n = int(v)  # + higher / to the right, − lower / to the left; the row's title says which
        return tr("{n} см", n=f"{n:+d}".replace("-", "\u2212") if n else "0")
    if key == "tilt_deg":
        return f"{int(v):+d}°" if v else "0°"
    if key == "break_h":
        if not v:
            return tr("нет")
        m = int(round(float(v) * 60))
        if m % 60 == 0:
            return tr("{n} ч", n=m // 60)
        return tr("{h} ч {m} мин", h=m // 60, m=m % 60) if m >= 60 else tr("{m} мин", m=m)
    return str(v)
