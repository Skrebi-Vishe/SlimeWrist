"""Экран настроек на самой панели: крупные переключатели, всё сохраняется в config.json сразу."""
import time
from . import theme

from .panel import COL, PAD, W, CLOCK_SIZE, Canvas, _alpha, _background, _paste_icon, font, background_alpha

ACCENT_BG = COL["selected"]
ACCENT_EDGE = COL["selected"]

# что можно менять: (ключ, шаг, минимум, максимум)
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


TABS = ("Положение", "Показ", "Управление")


def rows_for(cfg):
    """Вкладки: [(название, [(тип, ключ, подпись, подсказка, варианты)])]."""
    place = [
        ("action", "move", "Переместить панель рукой", "", None),
        ("seg", "hand", "Рука", "", [("left", "Левая"), ("right", "Правая")]),
        ("seg", "side", "Где на руке", "", [("back", "Как часы"), ("palm", "На ладони")]),
        ("step", "width_m", "Размер панели", "ширина на руке", None),
        ("step", "shift_cm", "Сдвиг вдоль руки", "ближе к кисти или к локтю", None),
        ("step", "tilt_deg", "Наклон панели", "", None),
    ]
    show = [
        ("seg_wide", "show_mode", "Когда показывать", "",
         [("wrist", "Поворот руки"), ("always", "Всегда"), ("button", "По кнопке")]),
    ]
    if cfg.get("show_mode") == "button":
        show.append(("seg_wide", "button", "Кнопка (двойное нажатие)", "",
                     [("menu", "Меню"), ("grip", "Grip"), ("a", "A"), ("trigger", "Курок")]))
    else:
        show.append(("step", "wrist_angle", "Угол появления", "больше — появляется легче", None))
    show += [
        ("toggle", "clock", "Часы и дата", "", None),
        ("toggle", "vr_compact", "Компактный режим VR", "меньше высота карточек и графики", None),
        ("seg", "vr_background", "Фон в VR", "Непрозрачный градиент с мягким оттенком сцены", [("solid", "Обычный"), ("soft", "Адаптивный градиент")]),
        ("seg", "order", "Порядок трекеров", "", [("body", "По телу"), ("name", "По имени")]),
        ("step", "low_battery", "Предупреждать о заряде", "когда меньше", None),
    ]
    ctrl = [
        ("toggle", "poke", "Нажимать кончиком", "поднести контроллер и ткнуть", None),
        ("toggle", "ray", "Луч и курок", "навести контроллер и нажать курок", None),
        ("step", "ray_pitch", "Наклон луча", "если точка не там, куда смотрит контроллер", None),
    ]
    return list(zip(TABS, (place, show, ctrl), strict=True))


def _row_h(kind):
    return 104 if kind == "seg_wide" else (80 if kind == "action" else 80)


def _btn(cv, box, text, f, on, hover, flash, r=theme.RADIUS_CONTROL):
    x0, y0, x1, y1 = box
    fill = ACCENT_BG if on else COL["control"]
    edge = ACCENT_EDGE if on else COL["control"]
    ink = COL["ink"] if on else COL["muted"]
    if hover:
        fill = COL["hover"]
        ink = COL["ink"]
    if flash:
        fill, ink = COL["pressed"], COL["ink"]
    cv.rr(box,r,fill=fill)
    if on:
        cv.rr((x0+10,y1-3,x1-10,y1),1,fill=COL["accent"])
    cv.text(((x0 + x1) / 2, (y0 + y1) / 2), text, f, ink, anchor="mm")


def render_settings(cfg, hover=None, flash=None, now=None, tab=0):
    now = now or time.time()
    tabs = rows_for(cfg)
    tab = max(0, min(len(tabs) - 1, int(tab)))
    f_title, f_lbl, f_hint = font(28, "semibold"), font(17, "semibold"), font(13)
    f_seg, f_val = font(15, "semibold"), font(18, "numeric")
    inner = W - 2 * PAD

    # высота — по самой длинной вкладке, чтобы панель не прыгала при переключении
    TAB_Y, TAB_H = 80, 48
    body_h = max(sum(_row_h(r[0]) for r in rows) for _, rows in tabs)
    h = TAB_Y + TAB_H + 16 + body_h + 12 + 30 + PAD
    cv = Canvas(W, h)
    _background(cv,background_alpha(cfg))
    regions = []

    # --- шапка: «Назад», заголовок, время ---
    bb = (PAD, 16, PAD + 112, 64)
    hv = hover == "back"
    cv.rr(bb, theme.RADIUS_CONTROL, fill=COL["hover"] if hv else COL["control"])
    if not _paste_icon(cv, "arrow_left", PAD + 22, 42, 14, COL["ink"]):
        cv.text((PAD + 22, 42), "‹", f_val, COL["ink"], anchor="mm")
    cv.text((PAD + 40, 42), "Назад", font(16, "semibold"), COL["ink"], anchor="lm")
    regions.append((tuple(int(v) for v in bb), "back"))
    cv.text((PAD + 132, 42), "Настройки", f_title, COL["ink"], anchor="lm")
    cv.text((W - PAD - 128, 42), time.strftime("%H:%M", time.localtime(now)), font(CLOCK_SIZE, "numeric"), COL["ink"], anchor="rm")
    # --- вкладки ---
    tw = (inner - 2 * 6) / len(tabs)
    for i, (name, _) in enumerate(tabs):
        rid = f"tab:{i}"
        box = (PAD + i * (tw + 6), TAB_Y, PAD + i * (tw + 6) + tw, TAB_Y + TAB_H)
        _btn(cv, box, name, font(16, "semibold"), i == tab, hover == rid, flash == rid, r=theme.RADIUS_CONTROL)
        regions.append((tuple(int(t) for t in box), rid))
    y = TAB_Y + TAB_H + 16

    for _title, rows in tabs[tab:tab + 1]:
        gh = sum(_row_h(r[0]) for r in rows)
        cv.rr((PAD, y, W - PAD, y + gh), theme.RADIUS_CARD, fill=COL["tile"], bottom=COL["tile_bottom"], outline=COL["tile_edge"])
        for i, (kind, key, label, hint, opts) in enumerate(rows):
            rh = _row_h(kind)
            if i:
                cv.line([(PAD + 16, y), (W - PAD - 16, y)], (255, 255, 255, 16), 1)
            if kind == "action":
                box = (PAD + 14, y + 12, W - PAD - 14, y + rh - 12)
                _btn(cv, box, "", f_seg, True, hover == key, flash == key)
                _paste_icon(cv, "hand_r", PAD + 44, y + rh / 2, 22, COL["ink"])
                cv.text((PAD + 66, y + rh / 2), label, f_lbl, COL["ink"], anchor="lm")
                regions.append((tuple(int(t) for t in box), key))
                y += rh
                continue
            ly = y + (22 if kind == "seg_wide" else rh / 2)
            if hint and kind != "seg_wide":
                cv.text((PAD + 18, ly - 10), label, f_lbl, COL["ink"], anchor="lm")
                cv.text((PAD + 18, ly + 13), hint, f_hint, COL["muted"], anchor="lm")
            else:
                cv.text((PAD + 18, ly), label, f_lbl, COL["ink"], anchor="lm")
            val = cfg.get(key)

            if kind in ("seg", "seg_wide"):
                if kind == "seg":
                    sw = 108
                    x0 = W - PAD - 14 - sw * len(opts) - 6 * (len(opts) - 1)
                    sy0, sy1 = y + 13, y + rh - 13
                else:
                    sw = (inner - 28 - 6 * (len(opts) - 1)) / len(opts)
                    x0 = PAD + 14
                    sy0, sy1 = y + 44, y + rh - 12
                for j, (v, txt) in enumerate(opts):
                    bx = x0 + j * (sw + 6)
                    rid = f"set:{key}:{v}"
                    box = (bx, sy0, bx + sw, sy1)
                    _btn(cv, box, txt, f_seg, val == v, hover == rid, flash == rid)
                    regions.append((tuple(int(t) for t in box), rid))

            elif kind == "step":
                bw = 46
                vw = max(78, cv.tlen(_fmt(key, val), f_val) + 18)
                x1 = W - PAD - 14
                cy0, cy1 = y + 12, y + rh - 12
                minus = (x1 - bw * 2 - vw, cy0, x1 - bw - vw, cy1)
                plus = (x1 - bw, cy0, x1, cy1)
                for box, sign in ((minus, "-"), (plus, "+")):
                    rid = f"step:{key}:{sign}"
                    _btn(cv, box, "−" if sign == "-" else "+", font(22, "semibold"), False,
                         hover == rid, flash == rid, r=theme.RADIUS_CONTROL)
                    regions.append((tuple(int(t) for t in box), rid))
                cv.text((x1 - bw - vw / 2, (cy0 + cy1) / 2), _fmt(key, val), f_val, COL["ink"], anchor="mm")

            elif kind == "toggle":
                on = bool(val)
                tw_, th = 64, 34
                x1 = W - PAD - 16
                tb = (x1 - tw_, y + rh / 2 - th / 2, x1, y + rh / 2 + th / 2)
                rid = f"tog:{key}"
                fill = COL["accent"] if on else COL["control"]
                if hover == rid:
                    fill = COL["hover"]
                cv.rr(tb, th / 2, fill=fill, outline=(255, 255, 255, 40), width=1)
                kx = tb[2] - th / 2 if on else tb[0] + th / 2
                cv.circle(kx, y + rh / 2, th / 2 - 4, fill=(250, 250, 255, 255))
                # вся строка нажимается, а не только переключатель
                regions.append(((PAD, int(y), W - PAD, int(y + rh)), rid))
            y += rh
        y += 12

    cv.text((W / 2, h - PAD - 14), "Изменения сохраняются сразу", font(13), COL["faint"], anchor="mm")
    return cv.final(), regions


def apply(cfg, rid):
    """Применить нажатие на экране настроек. Вернуть True, если что-то поменялось."""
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
    cfg.save()          # файл изменился → панель и SteamVR подхватят настройку, как при правке вручную
    return True


def render_move(cfg, hover=None, flash=None, now=None):
    """Экран режима перемещения: подсказка и кнопки «Готово» / «Вернуть как было»."""
    h = 456
    cv = Canvas(W, h)
    _background(cv,background_alpha(cfg))
    regions = []
    cv.text((PAD + 4, 42), "Перемещение панели", font(26, "semibold"), COL["ink"], anchor="lm")
    steps = [
        ("1", "Наведите на панель другой контроллер"),
        ("2", "Зажмите кнопку хвата (grip) и двигайте"),
        ("3", "Отпустите — положение сохранится"),
    ]
    y = 86
    cv.rr((PAD, y, W - PAD, y + 3 * 52 + 12), theme.RADIUS_CARD, fill=COL["tile"], bottom=COL["tile_bottom"], outline=COL["tile_edge"])
    for i, (n, txt) in enumerate(steps):
        cy = y + 32 + i * 56
        cv.circle(PAD + 34, cy, 15, fill=ACCENT_BG, outline=ACCENT_EDGE, width=1.2)
        cv.text((PAD + 34, cy), n, font(16, "semibold"), COL["ink"], anchor="mm")
        cv.text((PAD + 62, cy), txt, font(17, "semibold"), COL["ink"], anchor="lm")
    y += 3 * 56 + 12 + 16
    cv.text((W / 2, y + 8), "Можно сколько угодно раз — пока не нажмёте «Готово».",
            font(14), COL["muted"], anchor="mm")
    y += 32
    half = (W - 2 * PAD - 10) / 2
    for i, (rid, txt, on) in enumerate((("move_done", "Готово", True), ("move_reset", "Стандартное место", False))):
        box = (PAD + i * (half + 10), y, PAD + i * (half + 10) + half, y + 60)
        _btn(cv, box, txt, font(18, "semibold"), on, hover == rid, flash == rid, r=theme.RADIUS_CONTROL)
        regions.append((tuple(int(t) for t in box), rid))
    return cv.final(), regions


def reset_position(cfg):
    """Вернуть стандартное положение панели для текущей руки."""
    import copy
    from .config import DEFAULTS
    hand = "left" if cfg.get("hand", "left") == "left" else "right"
    from .config import offset_key
    key = offset_key(cfg)
    cfg.data[key][hand] = copy.deepcopy(DEFAULTS[key][hand])
    cfg.data["shift_cm"] = 0
    cfg.data["tilt_deg"] = 0
    cfg.save()
