"""Settings, move and notification pages of the wrist panel («Expand» design).

Every page keeps the panel's header on top and the alert line with the action bar at the
bottom; only the middle card changes. Every change is written to config.json at once.
"""

from __future__ import annotations

import time

from . import wrist_panel as wp
from .panel import COL, font, paste_ui, with_alpha
from .wrist_panel import GAP, HEADER_H, PAD, W, rgb

INK_DARK = (14, 22, 33, 255)
ACCENT = rgb("#71C8F2")
GROOVE = (0, 0, 0, 56)
ROUND_FILL, ROUND_EDGE = rgb("#2B3748"), rgb("#333E4E")
ROW_H = 66
MAX_ROWS = 4

# value steps: key -> (step, minimum, maximum)
STEPS = {
    "width_m": (0.01, 0.08, 0.20),
    "wrist_angle": (5, 30, 80),
    "low_battery": (5, 5, 50),
    "shift_cm": (1, -15, 15),
    "tilt_deg": (5, -60, 60),
    "ray_pitch": (5, -90, 90),
}


def _fmt(key, v):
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
    return str(v)


TABS = ("Место", "Наклоны", "Показ", "Вид")


def rows_for(cfg) -> list[tuple]:
    """Tabs: [(title, [(kind, key, title, sub, options)])] — four rows at most, as in the design."""
    place = [
        ("action", "move", "Переместить рукой", "Хват другим контроллером", "Переместить"),
        ("seg", "hand", "Рука", "", [("left", "Левая"), ("right", "Правая")]),
        ("seg", "side", "Где на руке", "", [("back", "Как часы"), ("palm", "Ладонь")]),
        ("step", "width_m", "Размер панели", "Ширина на руке", None),
    ]
    tilt = [
        ("step", "shift_cm", "Сдвиг вдоль руки", "К кисти или к локтю", None),
        ("step", "tilt_deg", "Наклон панели", "", None),
        ("step", "ray_pitch", "Наклон луча", "Если точка луча смещена", None),
    ]
    show = [
        (
            "seg",
            "show_mode",
            "Когда показывать",
            "",
            [("wrist", "Поворот"), ("always", "Всегда"), ("button", "Кнопка")],
        )
    ]
    if cfg.get("show_mode") == "button":
        show.append(
            (
                "seg",
                "button",
                "Кнопка",
                "Двойное нажатие",
                [("menu", "Меню"), ("grip", "Grip"), ("a", "A"), ("trigger", "Курок")],
            )
        )
    else:
        show.append(("step", "wrist_angle", "Угол появления", "Больше — легче", None))
    show += [
        ("toggle", "clock", "Часы и дата", "В шапке панели", None),
        (
            "seg",
            "vr_panel",
            "Панель",
            "Свёрнута — раскрывается стрелкой",
            [("collapsed", "Свёрнута"), ("expanded", "Всегда раскрыта")],
        ),
    ]
    view = [
        ("seg", "vr_background", "Фон в VR", "Оттенок сцены", [("solid", "Обычный"), ("soft", "Адаптивный")]),
        ("seg", "order", "Порядок", "Трекеров на панели", [("body", "По телу"), ("name", "По имени")]),
        ("step", "low_battery", "Заряд", "Предупреждать, когда меньше", None),
        ("action", "notify_page", "Уведомления", "Место и размер", "Разместить"),
    ]
    return list(zip(TABS, (place, tilt, show, view), strict=True))


# ---------------------------------------------------------------- page frame


def _state(state):
    """state = (rows, connected, paused, locked[, warns, reset, ui]); missing extras get defaults."""
    rows, connected, paused, locked, *extra = state
    warns, reset, ui = (list(extra) + [(), None, {}][len(extra) :])[:3]
    return list(rows), connected, paused, locked, warns or (), reset, dict(ui or {})


def _page(cfg, now, hover, flash, state, card_h, draw_card):
    """Header, the page's own card and the shared bottom; returns (image, regions)."""
    rows, connected, paused, locked, warns, reset, ui = _state(state)
    looks, live = wp.looks_for(rows, connected, cfg)
    link = "ok" if live else ("noserver" if not connected else "notrackers")
    ui = dict(ui, active="settings", picked=min(ui.get("picked", 0), max(0, len(rows) - 1)))
    bottom_h = wp.measure_bottom(looks, warns, live, cfg, ui, reset, now)
    height = PAD + HEADER_H + GAP + card_h + bottom_h + PAD
    cv = wp.panel_canvas(cfg, height)
    regions, head = [], []
    wp.draw_header(cv, looks, live, paused, cfg, ui, now, hover, flash, locked, head, False)
    regions += [r for r in head if not r[1].startswith("pick:") and r[1] != "expand"]
    top = PAD + HEADER_H + GAP
    draw_card(cv, top, regions, not locked)
    wp.bottom(
        cv, top + card_h, looks, warns, live, link, paused, reset, cfg, ui, now, hover, flash, locked, regions
    )
    if locked:
        regions = [r for r in regions if r[1] == "lock"]
    return cv.final(), regions


def _groove_pill(cv, box, text, f, on, hover, flash, light=False):
    r = (box[3] - box[1]) / 2
    if on:
        cv.rr(box, r, fill=(255, 255, 255, 31) if light else ACCENT)
    elif flash:
        cv.rr(box, r, fill=COL["pressed"])
    elif hover:
        cv.rr(box, r, fill=(255, 255, 255, 18))
    ink = ((255, 255, 255, 255) if light else INK_DARK) if on else (COL["muted"] if light else rgb("#C6D1E2"))
    cv.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, f, ink, anchor="mm")


def _round(cv, box, text, hover, flash, regions, rid, live):
    fill = COL["pressed"] if flash == rid else rgb("#39495E") if hover == rid else ROUND_FILL
    cv.rr(box, (box[3] - box[1]) / 2, fill=fill, outline=ROUND_EDGE)
    cv.text(
        ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2 - 1),
        text,
        font(24, "semibold"),
        COL["ink"],
        anchor="mm",
    )
    if live:
        regions.append((tuple(int(v) for v in box), rid))


def _big_button(cv, box, text, accent, hover, flash, regions, rid, live):
    r = (box[3] - box[1]) / 2
    if accent:
        fill = COL["pressed"] if flash == rid else rgb("#9BDBFA") if hover == rid else ACCENT
        cv.rr(box, r, fill=fill)
        ink, f = INK_DARK, font(16, "bold")
    else:
        fill = COL["pressed"] if flash == rid else rgb("#39495E") if hover == rid else ROUND_FILL
        cv.rr(box, r, fill=fill, outline=ROUND_EDGE)
        ink, f = COL["ink"], font(16, "semibold")
    cv.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, f, ink, anchor="mm")
    if live:
        regions.append((tuple(int(v) for v in box), rid))


def _row(cv, cfg, row, x0, x1, y, hover, flash, regions, live):
    kind, key, title, sub, opts = row
    mid = y + ROW_H / 2
    tx = x0 + 12
    if sub:
        cv.text((tx, mid - 10), title, font(17, "semibold"), COL["ink"], anchor="lm")
        cv.text((tx, mid + 13), sub, font(13), COL["muted"], anchor="lm")
    else:
        cv.text((tx, mid), title, font(17, "semibold"), COL["ink"], anchor="lm")
    value = cfg.get(key)
    right = x1 - 4
    if kind == "seg":
        f = font(15, "semibold")
        widths = [max(64, cv.tlen(text, f) + 32) for _, text in opts]
        g1 = right
        g0 = g1 - sum(widths) - 3 * (len(opts) - 1) - 6
        cv.rr((g0, mid - 27, g1, mid + 27), 27, fill=GROOVE)
        bx = g0 + 3
        for (v, text), w in zip(opts, widths):
            rid = f"set:{key}:{v}"
            box = (bx, mid - 24, bx + w, mid + 24)
            _groove_pill(cv, box, text, f, value == v, hover == rid, flash == rid)
            if live:
                regions.append((tuple(int(t) for t in box), rid))
            bx += w + 3
    elif kind == "step":
        d = 52
        plus = (right - d, mid - d / 2, right, mid + d / 2)
        minus = (plus[0] - 6 - 96 - 6 - d, plus[1], plus[0] - 6 - 96 - 6, plus[3])
        _round(cv, minus, "−", hover, flash, regions, f"step:{key}:-", live)
        _round(cv, plus, "+", hover, flash, regions, f"step:{key}:+", live)
        color = rgb("#F0C17A") if key == "low_battery" else COL["ink"]
        cv.text((plus[0] - 6 - 48, mid), _fmt(key, value), font(17, "numeric"), color, anchor="mm")
    elif kind == "toggle":
        on = bool(value)
        track = (right - 68, mid - 19, right, mid + 19)
        cv.rr(track, 19, fill=ACCENT if on else rgb("#3A4558"))
        knob_x = track[2] - 4 - 15 if on else track[0] + 4 + 15
        cv.circle(knob_x, mid, 15, fill=rgb("#F6F8FC"))
        if live:
            regions.append(((int(x0), int(y + 4), int(x1), int(y + ROW_H - 4)), f"tog:{key}"))
    elif kind == "action":
        f = font(16, "semibold")
        w = cv.tlen(opts, f) + 16 + 20 + 8 + 20
        box = (right - w, mid - 26, right, mid + 26)
        fill = COL["pressed"] if flash == key else with_alpha(ACCENT, 60 if hover == key else 41)
        cv.rr(box, 26, fill=fill, outline=with_alpha(ACCENT, 115))
        icon_x = box[0] + 16 + 10
        paste_ui(cv, "move" if key == "move" else "monitor", icon_x, mid, 20, ACCENT)
        cv.text((icon_x + 10 + 8, mid), opts, f, rgb("#BFE6FA"), anchor="lm")
        if live:
            regions.append((tuple(int(v) for v in box), key))


# ---------------------------------------------------------------- pages


def render_settings(cfg, hover=None, flash=None, now=None, tab=0, state=((), True, False, False)):
    """Tabs in a groove, up to four rows, «Готово» at the bottom right."""
    now = now or time.time()
    tabs = rows_for(cfg)
    tab = max(0, min(len(tabs) - 1, int(tab)))
    card_h = 12 + 56 + 4 + MAX_ROWS * ROW_H + 8 + 52 + 12

    def draw(cv, top, regions, live):
        x0, x1 = PAD, W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h))
        gx0, gx1 = x0 + 12, x1 - 12
        cv.rr((gx0, top + 12, gx1, top + 12 + 56), 28, fill=GROOVE)
        tw = (gx1 - gx0 - 8 - 4 * (len(tabs) - 1)) / len(tabs)
        for i, (name, _) in enumerate(tabs):
            rid = f"tab:{i}"
            bx = gx0 + 4 + i * (tw + 4)
            box = (bx, top + 16, bx + tw, top + 64)
            _groove_pill(
                cv, box, name, font(16, "semibold"), i == tab, hover == rid, flash == rid, light=True
            )
            if live:
                regions.append((tuple(int(t) for t in box), rid))
        y = top + 12 + 56 + 4
        for n, row in enumerate(tabs[tab][1]):
            if n:
                cv.line([(gx0, y), (gx1, y)], (255, 255, 255, 18), 1)
            _row(cv, cfg, row, gx0, gx1, y, hover, flash, regions, live)
            y += ROW_H
        foot = top + 12 + 56 + 4 + MAX_ROWS * ROW_H
        cv.line([(gx0, foot), (gx1, foot)], (255, 255, 255, 18), 1)
        w = cv.tlen("Готово", font(16, "bold")) + 56
        _big_button(
            cv, (gx1 - w, foot + 8, gx1, foot + 60), "Готово", True, hover, flash, regions, "back", live
        )

    return _page(cfg, now, hover, flash, state, card_h, draw)


def apply(cfg, rid: str) -> bool:
    """Apply a press on the settings page. Return True when the config changed."""
    if rid.count(":") < 1:
        return False
    kind, key, *rest = rid.split(":")
    d = cfg.data
    if kind == "set":
        if d.get(key) == rest[0]:
            return False
        d[key] = rest[0]
    elif kind == "tog":
        d[key] = not bool(d.get(key))
    elif kind == "step":
        step, lo, hi = STEPS[key]
        v = d.get(key) + (step if rest[0] == "+" else -step)
        v = max(lo, min(hi, v))
        v = round(v, 2) if isinstance(step, float) else int(v)
        if v == d.get(key):
            return False
        d[key] = v
    else:
        return False
    cfg.save()  # the overlay picks up config.json changes like a manual edit
    return True


def render_move(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """Move page: dashed card with three steps, «Готово» and «Стандартное место»."""
    now = now or time.time()
    steps = (
        "Наведите на панель другой контроллер",
        "Зажмите кнопку хвата (grip) и двигайте",
        "Отпустите — положение сохранится",
    )
    card_h = 18 + 28 + 12 + len(steps) * (32 + 12) + 56 + 16

    def draw(cv, top, regions, live):
        x0, x1 = PAD, W - PAD
        cv.rr((x0, top, x1, top + card_h), 28, fill=wp.SURFACE, outline=with_alpha(ACCENT, 140), width=1.5)
        hand = "Левая рука" if cfg.get("hand", "left") == "left" else "Правая рука"
        cv.text((x0 + 22, top + 18 + 14), "Перемещение панели", font(20, "bold"), COL["ink"], anchor="lm")
        cv.text((x1 - 18, top + 18 + 14), hand, font(14), COL["muted"], anchor="rm")
        y = top + 18 + 28 + 12
        for i, text in enumerate(steps):
            cy = y + 16
            cv.circle(
                x0 + 22 + 16, cy, 16, fill=with_alpha(ACCENT, 41), outline=with_alpha(ACCENT, 128), width=1
            )
            cv.text((x0 + 22 + 16, cy), str(i + 1), font(15, "bold"), ACCENT, anchor="mm")
            cv.text((x0 + 22 + 32 + 14, cy), text, font(16, "semibold"), COL["ink"], anchor="lm")
            y += 32 + 12
        half = (x1 - x0 - 22 - 18 - 10) / 2
        bx = x0 + 22
        _big_button(cv, (bx, y, bx + half, y + 56), "Готово", True, hover, flash, regions, "move_done", live)
        _big_button(
            cv,
            (bx + half + 10, y, x1 - 18, y + 56),
            "Стандартное место",
            False,
            hover,
            flash,
            regions,
            "move_reset",
            live,
        )

    return _page(cfg, now, hover, flash, state, card_h, draw)


NOTIFY_SLOTS = (
    ("top_left", 0.18, 0.2),
    ("top", 0.5, 0.2),
    ("top_right", 0.82, 0.2),
    ("bottom_left", 0.18, 0.8),
    ("bottom", 0.5, 0.8),
    ("bottom_right", 0.82, 0.8),
)
NOTIFY_SIZES = (("s", "Мелкий"), ("m", "Средний"), ("l", "Крупный"))


def render_notify(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """Where notices appear in front of the headset, their size, an example and «Готово»."""
    from . import notices

    now = now or time.time()
    card_h = 16 + 28 + 12 + 196 + 12 + 54 + 12 + 56 + 16

    def draw(cv, top, regions, live):
        x0, x1 = PAD, W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h))
        ix0, ix1 = x0 + 16, x1 - 16
        cv.text(
            (ix0 + 4, top + 16 + 14), "Где показывать уведомления", font(20, "bold"), COL["ink"], anchor="lm"
        )
        cv.text((ix1 - 4, top + 16 + 14), "выберите место", font(14), COL["muted"], anchor="rm")
        vy = top + 16 + 28 + 12
        cv.rr((ix0, vy, ix1, vy + 196), 20, fill=rgb("#121925"), bottom=rgb("#1A2435"), outline=wp.EDGE)
        cx, cy = (ix0 + ix1) / 2, vy + 98
        cv.circle(cx, cy, 24, outline=(255, 255, 255, 41), width=1.5)
        cv.text((cx, cy + 33), "центр взгляда", font(12), COL["faint"], anchor="mm")
        chosen = cfg.get("notify_pos", "bottom")
        preview = notices.render(notices.sample())
        scale = {"s": 0.30, "m": 0.36, "l": 0.42}.get(cfg.get("notify_size", "m"), 0.36)
        for pos, fx, fy in NOTIFY_SLOTS:
            sx = ix0 + (ix1 - ix0) * fx
            sy = vy + 196 * fy
            box = (sx - 98, sy - 28, sx + 98, sy + 28)
            rid = f"set:notify_pos:{pos}"
            if pos == chosen:
                cv.rr(box, 16, fill=with_alpha(ACCENT, 31), outline=with_alpha(ACCENT, 160), width=1.5)
                w, h = round(preview.width * scale), round(preview.height * scale)
                small = preview.resize((w * 2, h * 2))
                cv.img.alpha_composite(small, (round((sx - w / 2) * 2), round((sy - h / 2) * 2)))
            else:
                fill = (
                    COL["pressed"]
                    if flash == rid
                    else (255, 255, 255, 20)
                    if hover == rid
                    else (255, 255, 255, 8)
                )
                cv.rr(box, 16, fill=fill, outline=(255, 255, 255, 41), width=1.5)
            if live:
                regions.append((tuple(int(t) for t in box), rid))
        ry = vy + 196 + 12
        cv.text((ix0 + 8, ry + 27), "Размер", font(17, "semibold"), COL["ink"], anchor="lm")
        f = font(15, "semibold")
        widths = [max(72, cv.tlen(t, f) + 32) for _, t in NOTIFY_SIZES]
        g0 = ix1 - 4 - sum(widths) - 3 * 2 - 6
        cv.rr((g0, ry, ix1 - 4, ry + 54), 27, fill=GROOVE)
        bx = g0 + 3
        for (v, text), w in zip(NOTIFY_SIZES, widths):
            rid = f"set:notify_size:{v}"
            box = (bx, ry + 3, bx + w, ry + 51)
            _groove_pill(cv, box, text, f, cfg.get("notify_size", "m") == v, hover == rid, flash == rid)
            if live:
                regions.append((tuple(int(t) for t in box), rid))
            bx += w + 3
        by = ry + 54 + 12
        half = (ix1 - ix0 - 10) / 2
        _big_button(
            cv,
            (ix0, by, ix0 + half, by + 56),
            "Показать пример",
            False,
            hover,
            flash,
            regions,
            "notify_test",
            live,
        )
        _big_button(
            cv,
            (ix0 + half + 10, by, ix1, by + 56),
            "Готово",
            True,
            hover,
            flash,
            regions,
            "notify_done",
            live,
        )

    return _page(cfg, now, hover, flash, state, card_h, draw)


def reset_position(cfg) -> None:
    """Put the panel back to the default place for the current hand."""
    import copy

    from .config import DEFAULTS

    hand = "left" if cfg.get("hand", "left") == "left" else "right"
    from .config import offset_key

    key = offset_key(cfg)
    cfg.data[key][hand] = copy.deepcopy(DEFAULTS[key][hand])
    cfg.data["shift_cm"] = 0
    cfg.data["tilt_deg"] = 0
    cfg.save()
