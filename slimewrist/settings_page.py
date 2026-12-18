# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Settings, move and notification pages of the wrist panel («Expand» design).

Every page keeps the panel's header on top and the alert line with the action bar at the
bottom; only the middle card changes. Every change is written to config.json at once.
"""

from __future__ import annotations

import re
import time

from . import motion, theme
from . import wrist_panel as wp
from .config import carry_to_hand
from .i18n import CJK, LANGS, lang, system_lang, tr
from .motion import MOTION
from .panel import COL, DryCanvas, font, paste_icon, paste_ui, with_alpha
from .settings_spec import fmt
from .settings_spec import row as spec_row
from .transition import EASE
from .wrist_panel import GAP, HEADER_H, PAD, rgb

# rows that come in as a wave when their page opens: (box, delay s, rise px, start scale)
WAVE: list = []

INK_DARK = (14, 22, 33, 255)
ACCENT = rgb(theme.ACCENT)
GROOVE = (0, 0, 0, 56)
ROUND_FILL, ROUND_EDGE = rgb(theme.CONTROL), rgb(theme.LINE)
ROW_H = 66
MAX_ROWS = 4

# value steps: key -> (step, minimum, maximum)
STEPS = {
    "width_m": (0.01, 0.08, 0.20),
    "wrist_angle": (5, 30, 80),
    "low_battery": (5, 5, 50),
    "break_h": (0.25, 0, 6),  # quarters of an hour: «своё время»
    "shift_cm": (1, -15, 15),
    "notify_dx_cm": (2, -40, 40),
    "notify_dy_cm": (2, -40, 40),
    "tilt_deg": (5, -60, 60),
    "ray_pitch": (5, -90, 90),
}


def typed(key: str, text: str):
    """A value typed into a stepper on the PC window, in the units it shows, as stored in the config.

    «20» for the panel size means 20 cm; «-3» for the shift means 3 cm towards the elbow.
    Words after the number («см», «°», «к кисти») are ignored, a comma works as a decimal point.
    Out-of-range numbers are clamped; text with no number gives None.
    """
    m = re.search(r"[-−+]?\d+(?:[.,]\d+)?", text or "")
    if not m:
        return None
    v = float(m.group().replace(",", ".").replace("−", "-"))
    words = text[m.end() :].lower()
    if key == "shift_cm" and ("локт" in words or tr("к локтю").lower() in words):
        v = -abs(v)
    if key == "ray_pitch" and (
        "вниз" in words or tr("{n}° вниз", n="").replace("°", "").strip().lower() in words
    ):
        v = -abs(v)
    step, lo, hi = STEPS[key]
    if key == "width_m":
        v /= 100
    if key == "break_h":  # «1 ч 30 мин», «90 мин», «1,5»: hours, in quarters
        low = text.lower()
        h = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:ч|h|時間|小时|год)", low)
        mins = re.search(r"(\d+)\s*(?:мин|min|分)", low)
        if h or mins:
            v = (float(h.group(1).replace(",", ".")) if h else 0) + (int(mins.group(1)) / 60 if mins else 0)
        v = round(v * 4) / 4
    v = max(lo, min(hi, v))
    return round(v, 2) if isinstance(step, float) else round(v)


_fmt = fmt  # one format for the PC window and the VR panel (settings_spec)


TABS = (tr("Место"), tr("Наклоны"), tr("Показ"), tr("Вид"), tr("Устройства"), tr("Сеанс"))


def rows_for(cfg) -> list[tuple]:
    """Tabs: [(title, [(kind, key, title, sub, options)])] — four rows at most, as in the design.

    Texts come from ``settings_spec``, shared with the PC window; the VR panel uses the short forms.
    """
    place = [
        spec_row("action", "move", "vr", tr("Переместить")),
        spec_row("seg", "hand", "vr"),
        spec_row("seg", "side", "vr"),
        spec_row("step", "width_m", "vr"),
    ]
    tilt = [spec_row("step", k, "vr") for k in ("shift_cm", "tilt_deg", "ray_pitch")]
    show: list[tuple] = [spec_row("seg", "show_mode", "vr")]
    if cfg.get("show_mode") == "button":
        show.append(spec_row("seg", "button", "vr"))
    else:
        show.append(spec_row("step", "wrist_angle", "vr"))
    show += [spec_row("toggle", "clock", "vr"), spec_row("seg", "vr_panel", "vr")]
    view = [
        spec_row("seg", "vr_background", "vr"),
        spec_row("seg", "order", "vr"),
        spec_row("step", "low_battery", "vr"),
        (
            "action",
            "notify_page",
            tr("Уведомления"),
            tr("Место и размер") if cfg.get("notify", True) else tr("Выключены"),
            tr("Разместить"),
        ),
    ]
    devices = [
        ("toggle", "dev_show", tr("Шлем и контроллеры"), tr("Заряд из SteamVR в раскрытой панели"), None),
        (
            "seg",
            "hmd_warn",
            tr("Шлем: предупреждать"),
            tr("Уведомление о заряде"),
            [("both", tr("20 и 10 %")), ("10", "10 %"), ("off", tr("Нет"))],
        ),
        (
            "toggle",
            "auto_steamvr",
            tr("Запуск вместе со SteamVR"),
            tr("Откроется сам при старте SteamVR"),
            None,
        ),
        (
            "toggle",
            "auto_slimevr",
            tr("Запуск вместе с SlimeVR"),
            tr("Помощник в трее ждёт SlimeVR Server"),
            None,
        ),
    ]
    session = [
        ("step", "break_h", tr("Перерыв через"), tr("Напомнит снять шлем"), None),
        (
            "action",
            "summary_page",
            tr("Итог сеанса"),
            tr("Время в VR, что зарядить, что сбоило"),
            tr("Показать"),
        ),
        ("action", "sleep_page", tr("Режим сна"), tr("Тусклая панель, будит по важному"), tr("Включить")),
        ("action", "history_page", tr("Уведомления"), tr("Всё, что было за сеанс"), tr("Открыть")),
    ]
    return list(zip(TABS, (place, tilt, show, view, devices, session), strict=True))


# ---------------------------------------------------------------- page frame


def _state(state):
    """state = (rows, connected, paused, locked[, warns, reset, ui]); missing extras get defaults."""
    rows, connected, paused, locked, *extra = state
    warns, reset, ui = (list(extra) + [(), None, {}][len(extra) :])[:3]
    return list(rows), connected, paused, locked, warns or (), reset, dict(ui or {})


def _page(cfg, now, hover, flash, state, card_h, draw_card, corner=False, min_h=0, active="settings"):
    """Header, the page's own card and the shared bottom; returns (image, regions)."""
    rows, connected, paused, locked, warns, reset, ui = _state(state)
    looks, live = wp.looks_for(rows, connected, cfg)
    link = "ok" if live else ("noserver" if not connected else "notrackers")
    ui = dict(ui, active=active, picked=min(ui.get("picked", 0), max(0, len(rows) - 1)))
    wp.set_layout(cfg)
    bottom_h = wp.measure_bottom(looks, warns, live, cfg, ui, reset, now)
    height = PAD + HEADER_H + GAP + card_h + bottom_h + PAD
    extra = max(wp.extra_height(cfg, height), min_h - height)  # a taller panel: the page's card grows
    height += extra
    card_h += extra
    cv = wp.panel_canvas(cfg, height)
    regions, head = [], []
    wp.draw_header(cv, looks, live, paused, cfg, ui, now, hover, flash, locked, head, False)
    regions += [r for r in head if not r[1].startswith("pick:") and r[1] != "expand"]
    top = PAD + HEADER_H + GAP
    draw_card(cv, top, regions, not locked, extra)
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
    ink = (
        ((255, 255, 255, 255) if light else INK_DARK)
        if on
        else (COL["muted"] if light else rgb(theme.SECONDARY))
    )
    cv.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, f, ink, anchor="mm")


def _round(cv, box, text, hover, flash, regions, rid, live):
    fill = COL["pressed"] if flash == rid else rgb(theme.CONTROL_HOVER) if hover == rid else ROUND_FILL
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


def _nudge_row(cv, cfg, x0, x1, y, hover, flash, regions, live):
    """«Сдвиг»: two small steppers with arrows — ↓ ↑ for height, ← → for the side."""
    mid = y + ROW_H / 2
    cv.text((x0 + 8, mid), tr("Сдвиг"), font(17, "semibold"), COL["ink"], anchor="lm")
    d, vw = 48, 70
    right = x1 - 4
    for key, minus, plus in (("notify_dx_cm", "←", "→"), ("notify_dy_cm", "↓", "↑")):
        p_box = (right - d, mid - d / 2, right, mid + d / 2)
        m_box = (p_box[0] - vw - d, p_box[1], p_box[0] - vw, p_box[3])
        _round(cv, m_box, minus, hover, flash, regions, f"step:{key}:-", live)
        _round(cv, p_box, plus, hover, flash, regions, f"step:{key}:+", live)
        v = int(cfg.get(key, 0) or 0)
        txt = fmt(key, v)  # «−10 см»: the arrows on the buttons say which way
        cv.text((p_box[0] - vw / 2, mid), txt, font(16, "semibold"), COL["ink"], anchor="mm")
        right = m_box[0] - 18


def _big_button(cv, box, text, accent, hover, flash, regions, rid, live):
    r = (box[3] - box[1]) / 2
    if accent:
        fill = COL["pressed"] if flash == rid else rgb(theme.ACCENT_HOVER) if hover == rid else ACCENT
        cv.rr(box, r, fill=fill)
        ink, f = INK_DARK, font(16, "bold")
    else:
        fill = COL["pressed"] if flash == rid else rgb(theme.CONTROL_HOVER) if hover == rid else ROUND_FILL
        cv.rr(box, r, fill=fill, outline=ROUND_EDGE)
        ink, f = COL["ink"], font(16, "semibold")
    cv.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), text, f, ink, anchor="mm")
    if live:
        regions.append((tuple(int(v) for v in box), rid))


BETA = ("sleep_page",)  # rows of features still being tested: a «бета» mark after the title


def beta_badge(cv, x, mid):
    """A small «бета» mark: the feature works, but is still being tested."""
    f = font(11, "bold")
    text = tr("бета")
    w = cv.tlen(text, f) + 14
    cv.rr((x, mid - 10, x + w, mid + 10), 10, fill=with_alpha(rgb(theme.PURPLE), 46))
    cv.text((x + w / 2, mid), text, f, rgb(theme.PURPLE), anchor="mm")
    return w


def _row(cv, cfg, row, x0, x1, y, hover, flash, regions, live):
    kind, key, title, sub, opts = row
    mid = y + ROW_H / 2
    tx = x0 + 12
    ty = mid - 10 if sub else mid
    cv.text((tx, ty), title, font(17, "semibold"), COL["ink"], anchor="lm")
    if sub:
        cv.text((tx, mid + 13), sub, font(13), COL["muted"], anchor="lm")
    if key in BETA:
        beta_badge(cv, tx + cv.tlen(title, font(17, "semibold")) + 10, ty)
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
        color = rgb(theme.AMBER) if key == "low_battery" else COL["ink"]
        txt = _fmt(key, value)
        cv.text((plus[0] - 6 - 48, mid), txt, font(17, "numeric"), color, anchor="mm")
    elif kind == "toggle":
        on = bool(value)
        track = (right - 68, mid - 19, right, mid + 19)
        # design: the track's colour in .25s ease, the knob slides in .25s on the main curve
        tc = MOTION.value(f"track:{key}", tuple(ACCENT if on else rgb("#3A4558")), 0.25, area=track[1::2])
        cv.rr(track, 19, fill=tuple(int(v) for v in tc))
        k = MOTION.value(f"knob:{key}", 1.0 if on else 0.0, 0.25, EASE, area=track[1::2])
        knob_x = track[0] + 4 + 15 + (track[2] - track[0] - 8 - 30) * k
        cv.circle(knob_x, mid, 15, fill=rgb(theme.WHITE))
        if live:
            regions.append(((int(x0), int(y + 4), int(x1), int(y + ROW_H - 4)), f"tog:{key}"))
    elif kind == "action":
        f = font(16, "semibold")
        w = cv.tlen(opts, f) + 16 + 20 + 8 + 20
        box = (right - w, mid - 26, right, mid + 26)
        fill = COL["pressed"] if flash == key else with_alpha(ACCENT, 60 if hover == key else 41)
        cv.rr(box, 26, fill=fill, outline=with_alpha(ACCENT, 115))
        icon_x = box[0] + 16 + 10
        paste_ui(
            cv,
            {
                "move": "move",
                "sleep_page": "help_clock",
                "history_page": "help_check",
                "summary_page": "help_up",
            }.get(key, "monitor"),
            icon_x,
            mid,
            20,
            ACCENT,
        )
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

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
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
        foot = top + 12 + 56 + 4 + MAX_ROWS * ROW_H + extra  # «Готово» stays at the bottom
        cv.line([(gx0, foot), (gx1, foot)], (255, 255, 255, 18), 1)
        _lang_button(cv, cfg, (gx0, foot + 8), hover, flash, regions, live)  # «← Назад» is below

    return _page(cfg, now, hover, flash, state, card_h, draw)


def chosen_lang(value) -> str:
    """The language a «lang» setting gives: «auto» is the language of Windows."""
    return system_lang() if value in (None, "auto") or value not in LANGS else value


def _lang_name(code):
    return tr("Как в Windows · {name}", name=LANGS[system_lang()]) if code == "auto" else LANGS[code]


def _lang_button(cv, cfg, xy, hover, flash, regions, live):
    """«Язык · English» at the bottom left of the settings: opens the language list."""
    code = cfg.get("lang", "auto")
    shown = chosen_lang(code)
    f, fn = font(16, "semibold"), font(16, "semibold", for_lang=shown)
    label, name = tr("Язык") + " · ", LANGS[shown]
    w = 20 + 22 + 8 + cv.tlen(label, f) + cv.tlen(name, fn) + 24
    box = (xy[0], xy[1], xy[0] + w, xy[1] + 52)
    fill = (
        COL["pressed"]
        if flash == "lang_page"
        else (rgb(theme.CONTROL_HOVER) if hover == "lang_page" else ROUND_FILL)
    )
    cv.rr(box, 26, fill=fill, outline=ROUND_EDGE)
    mid = xy[1] + 26
    _globe(cv, box[0] + 20 + 11, mid, rgb("#BFE6FA"))
    tx = box[0] + 20 + 22 + 8
    cv.text((tx, mid), label, f, COL["muted"], anchor="lm")
    cv.text((tx + cv.tlen(label, f), mid), name, fn, COL["ink"], anchor="lm")
    if live:
        regions.append((tuple(int(v) for v in box), "lang_page"))


def _globe(cv, cx, cy, color):
    """A small globe icon: a circle, the equator and one meridian."""
    r = 9
    cv.circle(cx, cy, r, outline=color, width=1.8)
    cv.line([(cx - r, cy), (cx + r, cy)], color, 1.6)
    K = 2
    b = (round((cx - 4) * K), round((cy - r) * K), round((cx + 4) * K), round((cy + r) * K))
    cv._draw(
        b, lambda d, ox, oy: d.ellipse((b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), outline=color, width=3)
    )


def render_lang(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """The language list in VR: «Как в Windows» and the ten languages, each in its own letters.
    A change applies after a restart (texts are taken at start) — «Перезапустить» appears."""
    now = now or time.time()
    codes = ["auto", *LANGS]
    cols, ph, gap = 3, 52, 8
    rows_n = (len(codes) + 1 + cols - 1) // cols  # the first one is twice as wide
    value = cfg.get("lang", "auto")
    value = value if value in codes else "auto"
    need = value != getattr(cfg, "_lang_started", value)
    card_h = 18 + 28 + 6 + 20 + 14 + rows_n * (ph + gap) - gap + 16 + ((8 + 52 + 12) if need else 0)
    need_restart = chosen_lang(value) != lang()

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
        gx0, gx1 = x0 + 18, x1 - 18
        cv.text((gx0 + 6, top + 18 + 14), tr("Язык"), font(20, "bold"), COL["ink"], anchor="lm")
        cv.text(
            (gx0 + 6, top + 18 + 28 + 6 + 10),
            tr("Для VR-панели и окна на ПК · меняется после перезапуска"),
            font(14),
            COL["muted"],
            anchor="lm",
        )
        y = top + 18 + 28 + 6 + 20 + 14
        pw = (gx1 - gx0 - gap * (cols - 1)) / cols
        for i, code in enumerate(codes):
            # «Как в Windows · …» takes two places of the first row, the languages follow
            slot = 0 if i == 0 else i + 1
            bx = gx0 + (slot % cols) * (pw + gap)
            by = y + (slot // cols) * (ph + gap)
            box = (bx, by, bx + (2 * pw + gap if i == 0 else pw), by + ph)
            rid = f"lang:{code}"
            on = code == value
            if on:
                cv.rr(box, ph / 2, fill=ACCENT)
            else:
                fill = (
                    COL["pressed"]
                    if flash == rid
                    else (rgb(theme.CONTROL_HOVER) if hover == rid else ROUND_FILL)
                )
                cv.rr(box, ph / 2, fill=fill, outline=ROUND_EDGE)
            if code == "auto":  # words of the interface and the name of Windows' language
                code_f = lang() if lang() in CJK else system_lang()
            else:
                code_f = code
            f = font(15, "semibold", for_lang=code_f)
            text = cv.fit(_lang_name(code), f, box[2] - box[0] - 24)
            cv.text(
                ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2),
                text,
                f,
                INK_DARK if on else COL["ink"],
                anchor="mm",
            )
            if live:
                regions.append((tuple(int(v) for v in box), rid))
        foot = top + card_h + extra - 12 - 52
        done = (gx1 + 10, foot, gx1, foot + 52)  # «Перезапустить» sits at the right edge
        if need_restart:
            w2 = cv.tlen(tr("Перезапустить"), font(16, "bold")) + 56
            _big_button(
                cv,
                (done[0] - 10 - w2, foot, done[0] - 10, foot + 52),
                tr("Перезапустить"),
                True,
                hover,
                flash,
                regions,
                "restart",
                live,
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
        if key == "hand":
            carry_to_hand(d, rest[0])
        d[key] = rest[0]
    elif kind == "tog":
        d[key] = not bool(d.get(key))
    elif kind == "lang":  # «lang:en»: the language, for the next start
        if key not in ("auto", *LANGS) or d.get("lang") == key:
            return False
        d["lang"] = key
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


def render_move(cfg, hover=None, flash=None, now=None, state=((), True, False, False), min_h=0):
    """Move page: steps, «Готово», «Сбросить» (place and size). It is drawn as tall as the
    fully open panel (``min_h``); the size handle is its own overlay outside the corner."""
    now = now or time.time()
    steps = (
        tr("Наведите на панель другой контроллер"),
        tr("Зажмите кнопку хвата (grip) и двигайте"),
        tr("За уголок справа внизу — ширина и высота"),
        tr("Отпустите — положение и размер сохранятся"),
    )
    # a tip under the steps: a panel that shakes while moved is the stream's frame synthesis
    tip = tr("Дёргается при перемещении? В Virtual Desktop выключите SSW.")
    tip_w = wp.W - 2 * PAD - 44
    tip_lines = DryCanvas(wp.W, 10).wrap(tip, font(14), tip_w)[:2]
    tip_h = len(tip_lines) * 20 + 14
    card_h = 18 + 28 + 12 + len(steps) * (32 + 12) + tip_h + 56 + 16

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        cv.rr(
            (x0, top, x1, top + card_h + extra),
            28,
            fill=wp.SURFACE,
            outline=with_alpha(ACCENT, 140),
            width=1.5,
        )
        hand = tr("Левая рука") if cfg.get("hand", "left") == "left" else tr("Правая рука")
        cv.text((x0 + 22, top + 18 + 14), tr("Перемещение панели"), font(20, "bold"), COL["ink"], anchor="lm")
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
        for i, line in enumerate(tip_lines):
            cv.text((x0 + 22, y + 10 + i * 20), line, font(14), COL["muted"], anchor="lm")
        y += tip_h
        y += extra  # the buttons stay at the bottom of a taller card
        bx = x0 + 22
        _big_button(
            cv,
            (bx, y, x1 - 18, y + 56),
            tr("Сбросить"),
            False,
            hover,
            flash,
            regions,
            "move_reset",
            live,
        )

    return _page(cfg, now, hover, flash, state, card_h, draw, corner=True, min_h=min_h)


NOTIFY_SLOTS = (
    ("top_left", 0.18, 0.2),
    ("top", 0.5, 0.2),
    ("top_right", 0.82, 0.2),
    ("bottom_left", 0.18, 0.8),
    ("bottom", 0.5, 0.8),
    ("bottom_right", 0.82, 0.8),
)
NOTIFY_SIZES = (("s", tr("Мелкий")), ("m", tr("Средний")), ("l", tr("Крупный")))
NOTIFY_NAMES = {
    "top_left": tr("Сверху слева"),
    "top": tr("Сверху"),
    "top_right": tr("Сверху справа"),
    "bottom_left": tr("Снизу слева"),
    "bottom": tr("Снизу"),
    "bottom_right": tr("Снизу справа"),
}


def render_notify(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """Where notices appear in front of the headset, their size, an example and «Готово»."""
    from . import notices

    now = now or time.time()
    card_h = 16 + 28 + 12 + 196 + 12 + 54 + 4 + ROW_H + 8 + 56 + 16

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
        ix0, ix1 = x0 + 16, x1 - 16
        cv.text(
            (ix0 + 4, top + 16 + 14),
            tr("Где показывать уведомления"),
            font(20, "bold"),
            COL["ink"],
            anchor="lm",
        )
        # on / off: the notices can be turned off altogether (also in the PC window)
        on = bool(cfg.get("notify", True))
        tmid = top + 16 + 14
        track = (ix1 - 4 - 60, tmid - 17, ix1 - 4, tmid + 17)
        # design: background .2s ease, knob left .2s ease
        tc = MOTION.value("track:notify", tuple(ACCENT if on else rgb("#3A4558")), 0.2, area=track[1::2])
        cv.rr(track, 17, fill=tuple(int(v) for v in tc))
        k = MOTION.value("knob:notify", 1.0 if on else 0.0, 0.2, area=track[1::2])
        cv.circle(track[0] + 4 + 13 + (track[2] - track[0] - 8 - 26) * k, tmid, 13, fill=rgb(theme.WHITE))
        cv.text(
            (track[0] - 12, tmid),
            tr("Показывать") if on else tr("Выключены"),
            font(15),
            COL["muted"],
            anchor="rm",
        )
        if live:
            label_w = cv.tlen(tr("Показывать"), font(15)) + 12
            regions.append(
                ((int(track[0] - label_w), int(tmid - 22), int(track[2]), int(tmid + 22)), "tog:notify")
            )
        vy = top + 16 + 28 + 12
        cv.rr((ix0, vy, ix1, vy + 196), 20, fill=rgb("#121925"), bottom=rgb("#1A2435"), outline=wp.EDGE)
        cx, cy = (ix0 + ix1) / 2, vy + 98
        # where you look: an eye in the middle with «взгляд» under it; the places sit around it
        paste_icon(cv, "ui_eye", cx, cy - 7, 22, COL["faint"])
        cv.text((cx, cy + 13), tr("взгляд"), font(12), COL["faint"], anchor="mm")
        chosen = cfg.get("notify_pos", "bottom")
        preview = notices.render(notices.sample())
        scale = {"s": 0.30, "m": 0.36, "l": 0.42}.get(cfg.get("notify_size", "m"), 0.36)
        slot_w = (ix1 - ix0 - 24 - 20) / 3  # three to a row, 10 px apart, 12 px from the edge
        for i, (pos, _fx, fy) in enumerate(NOTIFY_SLOTS):
            col = i % 3
            sx0 = ix0 + 12 + col * (slot_w + 10)
            sy0 = vy + 12 if fy < 0.5 else vy + 196 - 12 - 56
            box = (sx0, sy0, sx0 + slot_w, sy0 + 56)
            sx, sy = sx0 + slot_w / 2, sy0 + 28
            rid = f"set:notify_pos:{pos}"
            if pos == chosen:
                cv.rr(box, 14, fill=with_alpha(ACCENT, 20), outline=with_alpha(ACCENT, 140), width=1.5)
                w, h = round(notices.IMAGE_W * scale), round(notices.IMAGE_H * scale)  # the image is 2×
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
                cv.rr(box, 14, fill=fill, outline=(255, 255, 255, 22), width=1.5)
                cv.text((sx, sy), NOTIFY_NAMES.get(pos, ""), font(13), COL["faint"], anchor="mm")
            if live:
                regions.append((tuple(int(t) for t in box), rid))
        if not on:  # off: the places stay choosable, but greyed, so the state is clear
            cv.rr((ix0, vy, ix1, vy + 196), 20, fill=(10, 14, 21, 150))
            cv.text(
                (cx, vy + 22), tr("Уведомления выключены"), font(14, "semibold"), COL["muted"], anchor="mm"
            )
        ry = vy + 196 + 12
        cv.text((ix0 + 8, ry + 27), tr("Размер"), font(17, "semibold"), COL["ink"], anchor="lm")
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
        # fine-tuning: the six places are a start; arrows move the notices from there
        _nudge_row(cv, cfg, ix0, ix1, ry + 54 + 4, hover, flash, regions, live)
        by = ry + 54 + 4 + ROW_H + 8 + extra  # the buttons stay at the bottom of a taller card
        _big_button(
            cv,
            (ix0, by, ix1, by + 56),
            tr("Показать пример"),
            False,
            hover,
            flash,
            regions,
            "notify_test",
            live,
        )

    return _page(cfg, now, hover, flash, state, card_h, draw)


def reset_position(cfg) -> None:
    """Put the panel back to the default place (both hands, «как часы» or «на ладони»)."""
    import copy

    from .config import DEFAULTS, offset_key

    key = offset_key(cfg)
    defaults: dict = DEFAULTS[key]
    cfg.data[key] = copy.deepcopy(defaults)  # both hands: they stay mirror images
    cfg.data["layout_w"], cfg.data["layout_h"] = DEFAULTS["layout_w"], DEFAULTS["layout_h"]  # and the size
    cfg.data["shift_cm"] = 0
    cfg.data["tilt_deg"] = 0
    cfg.save()


# ---------------------------------------------------------------- 2.0 prototype pages


def render_sleep(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """Sleep mode: a dim panel, what may still wake you, the alarm and «Проснуться»."""
    now = now or time.time()
    rows_ = [
        (
            "seg",
            "wake_hmd",
            tr("Будить, если шлем ниже"),
            tr("Остальные уведомления молчат"),
            [("10", "10 %"), ("5", "5 %"), ("off", tr("Нет"))],
        ),
    ]
    card_h = 18 + 64 + 18 + len(rows_) * ROW_H + 6

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
        purple = rgb(theme.PURPLE)
        cy = top + 18 + 32
        motion.pulse((x0 + 24, cy - 32, x0 + 24 + 64, cy + 32), 3.0)  # design: slAnim, vrpulse 3s
        k = 0.45 if motion.DIM else 1.0
        cv.circle(x0 + 24 + 32, cy, 32, fill=with_alpha(purple, int(41 * k)))
        paste_ui(cv, "help_clock", x0 + 24 + 32, cy, 28, with_alpha(purple, int(255 * k)))
        tx = x0 + 24 + 64 + 20
        cv.text((tx, cy - 14), tr("Режим сна"), font(20, "bold"), COL["ink"], anchor="lm")
        beta_badge(cv, tx + cv.tlen(tr("Режим сна"), font(20, "bold")) + 10, cy - 14)
        cv.text(
            (tx, cy + 12), tr("Панель тусклая, будит только по важному"), font(15), COL["muted"], anchor="lm"
        )
        y = top + 18 + 64 + 18
        gx0, gx1 = x0 + 12, x1 - 12
        for row in rows_:
            cv.line([(gx0, y), (gx1, y)], (255, 255, 255, 18), 1)
            _row(cv, cfg, row, gx0, gx1, y, hover, flash, regions, live)
            y += ROW_H
        # «Проснуться» is in the bottom row, where «Назад» is on the other pages

    img, regions = _page(cfg, now, hover, flash, state, card_h, draw, active="sleep")
    return img, regions


def render_history(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """Notices of this session: time, colour, what happened; «Готово»."""
    now = now or time.time()
    ui = _state(state)[6]
    HISTORY = [
        (time.strftime("%H:%M", time.localtime(t)), tone, title, sub)
        for t, tone, title, sub in ui.get("history", [])
    ][-6:][::-1]
    if not HISTORY:
        HISTORY = [("", "ok", tr("Пока тихо"), tr("уведомлений за сеанс не было"))]
    card_h = 18 + 28 + 10 + len(HISTORY) * ROW_H + 12
    tones = {"warn": theme.AMBER, "bad": theme.RED, "info": theme.ACCENT, "off": "#B4BDCA", "ok": theme.GREEN}

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
        cv.text(
            (x0 + 24, top + 18 + 14), tr("Уведомления за сеанс"), font(20, "bold"), COL["ink"], anchor="lm"
        )
        cv.text((x1 - 24, top + 18 + 14), tr("{n} шт.", n=len(HISTORY)), font(14), COL["muted"], anchor="rm")
        y = top + 18 + 28 + 10
        gx0, gx1 = x0 + 12, x1 - 12
        for n, (t, tone, title, sub) in enumerate(HISTORY):
            # design: each row rises 10 px and fades in, 0.1 + n·0.05 s after the page opens
            WAVE.append(((int(gx0), int(y), int(gx1), int(y + ROW_H)), 0.1 + n * 0.05, 10, 1.0))
            if ui.get("_ghost"):
                y += ROW_H
                continue
            if n:
                cv.line([(gx0, y), (gx1, y)], (255, 255, 255, 18), 1)
            mid = y + ROW_H / 2
            cv.text((gx0 + 12, mid), t, font(15, "numeric"), COL["muted"], anchor="lm")
            cv.circle(gx0 + 80, mid, 4, fill=rgb(tones[tone]))
            cv.text((gx0 + 96, mid - 10), title, font(17, "semibold"), COL["ink"], anchor="lm")
            cv.text((gx0 + 96, mid + 13), sub, font(13), COL["muted"], anchor="lm")
            y += ROW_H

    return _page(cfg, now, hover, flash, state, card_h, draw)


def render_summary(cfg, hover=None, flash=None, now=None, state=((), True, False, False)):
    """«Итог сеанса», as in the design: time in VR, «Поставить на зарядку» as up to three
    tiles, «Что сбоило» as rows, «Готово»."""
    now = now or time.time()
    ui = _state(state)[6]
    minutes, charge, issues = ui.get("summary") or (0, [], [])
    charge = list(charge)[:3]
    issues = list(issues)[-3:] or [("ok", tr("Сбоев не было"))]
    tones = {"warn": theme.AMBER, "bad": theme.RED, "ok": theme.GREEN, "info": theme.ACCENT}
    LABEL, TILE = 30, 64
    card_h = 18 + 56 + 12 + LABEL + (TILE if charge else 30) + 8 + LABEL + len(issues) * 54 + 12

    def draw(cv, top, regions, live, extra=0):
        x0, x1 = PAD, wp.W - PAD
        wp.panel_card(cv, (x0, top, x1, top + card_h + extra))
        green = rgb(theme.GREEN)
        cy = top + 18 + 28
        cv.circle(x0 + 22 + 28, cy, 28, fill=with_alpha(green, 41), outline=with_alpha(green, 97), width=1)
        paste_ui(cv, "help_up", x0 + 22 + 28, cy, 26, green)
        tx = x0 + 22 + 56 + 16
        h_, m_ = divmod(int(minutes), 60)
        cv.text((tx, cy - 12), tr("Итог сеанса"), font(20, "bold"), COL["ink"], anchor="lm")
        cv.text(
            (tx, cy + 13),
            tr("{h} ч {m:02d} мин в VR", h=h_, m=m_) if h_ else tr("{m} мин в VR", m=m_),
            font(15),
            COL["muted"],
            anchor="lm",
        )
        y = top + 18 + 56 + 12
        gx0, gx1 = x0 + 18, x1 - 18
        cv.text(
            (gx0 + 4, y + LABEL / 2 + 2),
            tr("Поставить на зарядку"),
            font(13, "semibold"),
            COL["muted"],
            anchor="lm",
        )
        y += LABEL
        if charge:
            n = 3
            tw = (gx1 - gx0 - 8 * (n - 1)) / n
            for k, (name, pct) in enumerate(charge):
                bx = gx0 + k * (tw + 8)
                # design: translateY(10px) scale(.96) → none, 0.12 + n·0.06 s
                WAVE.append(
                    ((int(bx), int(y), int(bx + tw) + 1, int(y + TILE) + 1), 0.12 + k * 0.06, 10, 0.96)
                )
                if ui.get("_ghost"):
                    continue
                cv.rr((bx, y, bx + tw, y + TILE), 16, fill=(0, 0, 0, 56))
                cv.text(
                    (bx + 14, y + 20), cv.fit(name, font(13), tw - 28), font(13), COL["muted"], anchor="lm"
                )
                col = rgb(theme.RED if pct <= 15 else theme.AMBER)
                cv.text((bx + 14, y + 44), f"{int(pct)}%", font(18, "numeric"), col, anchor="lm")
            y += TILE
        else:
            cv.text((gx0 + 4, y + 15), tr("Всё заряжено"), font(15), COL["ink"], anchor="lm")
            y += 30
        y += 8
        cv.text(
            (gx0 + 4, y + LABEL / 2 + 2), tr("Что сбоило"), font(13, "semibold"), COL["muted"], anchor="lm"
        )
        y += LABEL
        for n, (tone, text) in enumerate(issues):
            WAVE.append(
                ((int(gx0), int(y), int(gx1) + 1, int(y + 48) + 1), 0.3 + n * 0.06, 10, 1.0)
            )  # rows: translateY(10px) only
            if ui.get("_ghost"):
                y += 54
                continue
            cv.rr((gx0, y, gx1, y + 48), 16, fill=(255, 255, 255, 8))
            cv.circle(gx0 + 18, y + 24, 4, fill=rgb(tones.get(tone, theme.RED)))
            cv.text(
                (gx0 + 34, y + 24),
                cv.fit(text, font(16, "semibold"), gx1 - gx0 - 50),
                font(16, "semibold"),
                COL["ink"],
                anchor="lm",
            )
            y += 54

    return _page(cfg, now, hover, flash, state, card_h, draw)
