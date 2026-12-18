# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Main page of the wrist panel, drawn after the «Expand» design in Claude Design.

Layout (top to bottom), inside one rounded panel:
  * header  — clock and status, eight tracker pillars (or «Все трекеры» when expanded),
              the expand arrow and four small controls;
  * body    — the selected tracker card, the grid of all trackers, or an empty state;
  * alert   — one problem at a time (a click shows the next); a calm line otherwise;
  * actions — full reset, yaw reset, Body, Feet and pause.

``render`` returns the image and the hit regions ``[(box, id)]``. The pieces are also
used by the settings pages, so every page keeps the same header and bottom bar.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from . import motion, theme
from .i18n import core, forms, tk, tr
from .looks import TONE, Look, alerts_for, minutes_up, warnings_count
from .motion import MOTION
from .panel import (
    COL,
    BandCanvas,
    Canvas,
    DryCanvas,
    background_alpha,
    draw_background,
    font,
    paste_icon,
    paste_ui,
    with_alpha,
)
from .transition import EASE

if TYPE_CHECKING:
    from PIL import Image

Regions = list[tuple[tuple[int, int, int, int], str]]  # [(box, button id)]

W_BASE = 700  # the standard panel width, px: «width_m» is the size of this width on the arm
W_MAX = 1100
W = W_BASE  # the current layout width, px (set_layout before every render)
PAD = 12  # panel edge to cards
HEADER_H = 124
CARD_R = 28  # radius of large cards
GAP = 10  # gap between blocks
ACTION_H = 60
ICON_BTN = 52
PILL_W, PILL_H = 28, 60
CLOCK_MIN, CLOCK_MAX = 148, 230  # width of the clock column: fits the status line, within limits
INK_DARK = (14, 22, 33, 255)

SURFACE = (29, 38, 51, 219)
EDGE = (48, 58, 75, 255)


def rgb(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def set_layout(cfg) -> None:
    """Use the panel width the user set (by the corner in VR). Text and buttons keep their size:
    a wider panel spreads them out and shows more in a line."""
    global W
    try:
        W = max(W_BASE, min(W_MAX, int(cfg.get("layout_w", W_BASE))))
    except (TypeError, ValueError):
        W = W_BASE


FULL_NATURAL: int | None = None  # px: the tallest the main page gets (all open + a card), set by the app


def extra_height(cfg, natural: int) -> int:
    """How much taller than its content the user made the panel, px.

    The height is set on the move page, which is as tall as the fully open panel: «layout_h» is
    that tallest height. Only what goes beyond it is added — every page gets the same extra, so a
    short page is not padded out to the tall one's size."""
    try:
        h = int(cfg.get("layout_h", 0))
    except (TypeError, ValueError):
        return 0
    base = FULL_NATURAL if FULL_NATURAL else natural
    return max(0, h - base)


def panel_card(cv, box, radius=CARD_R, outline=EDGE, width=1):
    cv.rr(box, radius, fill=SURFACE, outline=outline, width=width)
    cv.line([(box[0] + radius, box[1] + 1.5), (box[2] - radius, box[1] + 1.5)], (255, 255, 255, 20), 1)


def collect_alerts(rows, warns, low: int, live: bool = True) -> list[tuple[str, str, int | None]]:
    """Problems as (tone, text, tracker index), most important first; then other model messages."""
    out = (
        [(tone, text, index) for text, index, tone in alerts_for([Look(r, live, low) for r in rows])]
        if live
        else []
    )
    covered = [core(tr("{name}: нет связи")), core(tr("{name}: заряд {pct} %"))] + [
        core(f)
        for f in forms(
            "Нет связи: {n} трекер — {names}",
            "Нет связи: {n} трекера — {names}",
            "Нет связи: {n} трекеров — {names}",
        )
    ]
    for color, text in warns:  # model messages not covered above (cold start, config errors)
        if any(c in text for c in covered) or any(text == a[1] for a in out):
            continue
        out.append(("bad" if color == "red" else "warn", text, None))
    return out


def short_left(minutes) -> str:
    """«2 ч» or «40 мин»: how long a charge lasts, short enough for a label."""
    m = int(minutes)
    return tr("{n} ч", n=round(m / 60)) if m >= 90 else tr("{m} мин", m=m)


def off_strip(cv, y0, y1) -> bool:
    """True when ``cv`` draws only a strip (``BandCanvas``) and rows y0..y1 are outside it."""
    return isinstance(cv, BandCanvas) and (y1 < cv.y0 or y0 > cv.y1)


# ---------------------------------------------------------------- header


def draw_header(cv, looks, live, paused, cfg, ui, now, hover, flash, locked, regions, open_):
    """Clock, pillars or title, expand arrow and the 2×2 controls. ``ui["active"]`` lights the gear."""
    x0, y0, x1 = PAD, PAD, W - PAD
    global LAST_STRIP, LAST_HEAD
    LAST_HEAD = HEAD_SPLIT
    if off_strip(cv, y0 - 24, y0 + HEADER_H + 24):
        return LAST_STRIP[0], LAST_STRIP[2]
    panel_card(cv, (x0, y0, x1, y0 + HEADER_H))
    mid = y0 + HEADER_H / 2
    n = len(looks)
    ready = sum(lk.kind == "ready" for lk in looks)
    online = sum(lk.kind != "off" for lk in looks) if live else 0
    col = _clock_column(cv, x0, mid, looks, live, paused, cfg, ui, now, ready, online)

    # The header only shows: the buttons (open, reconnect, lock, hide, settings) live in the row at
    # the panel's bottom, which never moves — the panel keeps its bottom edge as it grows or shrinks.
    global LAST_EXPAND
    expandable = n and live and cfg.get("vr_panel", "collapsed") != "expanded" and not ui.get("active")
    LAST_EXPAND = (bool(expandable), bool(open_))
    strip_x0 = x0 + col + 13
    strip_x1 = x1 - 14
    LAST_STRIP = (int(strip_x0), int(y0 + 2), int(strip_x1), int(y0 + HEADER_H - 2))
    if not ui.get("_nostrip"):  # a transition draws the pillars and the title itself
        _tracker_strip(
            cv, looks, live, ui, locked, regions, open_, strip_x0, strip_x1, y0, mid, ready, online
        )
    return strip_x0, strip_x1


HEADER_SLIM = 72  # the header while the grid is open: one line, the grid says the rest


def draw_header_slim(cv, looks, live, paused, cfg, ui, now):
    """Clock and «3/8 готовы · 20 мин» in one line — no title, no counts said twice."""
    global LAST_EXPAND, LAST_STRIP, LAST_HEAD
    x0, y0, x1 = PAD, PAD, W - PAD
    LAST_EXPAND = (cfg.get("vr_panel", "collapsed") != "expanded", True)  # «always open»: nothing to close
    LAST_HEAD = PAD + HEADER_SLIM + GAP // 2
    if off_strip(cv, y0 - 24, y0 + HEADER_SLIM + 24):
        return
    panel_card(cv, (x0, y0, x1, y0 + HEADER_SLIM))
    mid = y0 + HEADER_SLIM / 2
    n = len(looks)
    ready = sum(lk.kind == "ready" for lk in looks)
    online = sum(lk.kind != "off" for lk in looks) if live else 0
    warm_left = max([_warm_left(lk) for lk in looks] or [0])
    clock = time.strftime("%H:%M", time.localtime(now))
    fc = font(28, "bold")
    cv.text((x0 + 20, mid), clock, fc, rgb(theme.AMBER) if paused else COL["ink"], anchor="lm")
    tx = x0 + 20 + cv.tlen(clock, fc) + 18
    dot = rgb(theme.GREEN) if ready == n else rgb(theme.RED) if online < n else rgb(theme.AMBER)
    cv.circle(tx + 4, mid, 4, fill=dot)
    line = tr("{ready}/{n} готовы", ready=ready, n=n)
    if warm_left:
        line += tr(" · {m} мин", m=minutes_up(warm_left))
    if ui.get("alerts", 0):
        line += " · " + warnings_count(ui.get("alerts", 0))
    cv.text((tx + 16, mid), cv.fit(line, font(16), x1 - 20 - tx - 16), font(16), COL["muted"], anchor="lm")
    LAST_STRIP = (int(tx), int(y0 + 2), int(x1 - 14), int(y0 + HEADER_SLIM - 2))


def _clock_column(cv, x0, mid, looks, live, paused, cfg, ui, now, ready, online):
    """Clock and status line; returns the column width (the line is never cut)."""
    n = len(looks)
    warm_left = max([_warm_left(lk) for lk in looks] or [0])
    # clock and status line
    show_clock = cfg.get("clock", True)
    clock = time.strftime("%H:%M", time.localtime(now)) if show_clock else (f"{ready}/{n}" if live else "—")
    cv.text(
        (x0 + 20, mid - 12), clock, font(36, "bold"), rgb(theme.AMBER) if paused else COL["ink"], anchor="lm"
    )
    if ui.get("hint"):
        line = "› " + ui["hint"]
    elif not live and ui.get("kit"):  # 2.0: a SteamVR kit instead of SlimeVR trackers
        line = ui["kit"].get("line", ui["kit"]["label"])
    elif not live:
        line = tr("нет связи с SlimeVR")
    elif paused:
        line = tr("пауза трекинга")
    else:
        line = (tr("{ready}/{n} готовы", ready=ready, n=n) if show_clock else tr("готовы")) + (
            tr(" · {m} мин", m=minutes_up(warm_left)) if warm_left else ""
        )
    dot = (
        rgb(theme.RED)
        if not live
        else rgb(theme.AMBER)
        if paused
        else rgb(theme.GREEN)
        if ready == n
        else rgb(theme.RED)
        if online < n
        else rgb(theme.AMBER)
    )
    # The clock column grows to fit its status line: the line is never cut («3/8 готовы · 20 мин»).
    f_line = font(15)
    need = max(cv.tlen(clock, font(36, "bold")), 13 + cv.tlen(line, f_line)) + 20 + 14
    col = min(max(need, CLOCK_MIN), CLOCK_MAX)
    connecting = bool(ui.get("_spin")) and not live
    if connecting:  # design: dotAnim — the dot pulses while SlimeVR is being reached
        motion.pulse((x0 + 19, mid + 19, x0 + 29, mid + 29), 1.0)
    cv.circle(x0 + 23.5, mid + 24, 3.5, fill=with_alpha(dot, 115) if connecting and motion.DIM else dot)
    cv.text((x0 + 33, mid + 24), cv.fit(line, f_line, col - 47), f_line, COL["muted"], anchor="lm")
    cv.line([(x0 + col, mid - 32), (x0 + col, mid + 32)], (255, 255, 255, 31), 1)
    return col


def _tracker_strip(cv, looks, live, ui, locked, regions, open_, strip_x0, strip_x1, y0, mid, ready, online):
    """Eight pillars, or the «Все трекеры» title when the grid below is open."""
    n = len(looks)
    if open_:
        cv.text((strip_x0 + 8, mid - 14), tr("Все трекеры"), font(21, "bold"), COL["ink"], anchor="lm")
        sub = (
            tr("{online} на связи · {ready} готовы", online=online, ready=ready)
            + " · "
            + warnings_count(ui.get("alerts", 0))
        )
        lines = cv.wrap(sub, font(15), strip_x1 - strip_x0 - 12)[:2]
        for i, ln in enumerate(lines):
            cv.text((strip_x0 + 8, mid + 12 + i * 20), ln, font(15), COL["muted"], anchor="lm")
    elif n:
        step = (strip_x1 - strip_x0) / n
        picked = ui.get("picked", 0)
        for i, lk in enumerate(looks):
            _pillar(cv, strip_x0 + step * (i + 0.5), mid - 12, lk, i == picked and live, live, key=str(i))
            if not locked and live:
                regions.append(
                    (
                        (
                            int(strip_x0 + step * i),
                            int(y0 + 8),
                            int(strip_x0 + step * (i + 1)),
                            int(y0 + HEADER_H - 8),
                        ),
                        f"pick:{i}",
                    )
                )


LAST_EXPAND = (False, False)  # (the grid can open, it is open) — set by the header, used by the bottom row
CTRL_BTN = 60  # the bottom row's buttons: the size Meta and Apple give for main controls in VR
CTRL_GAP = 10  # between them, so a shaky ray does not catch the neighbour
CONTROL_H = 8 + CTRL_BTN + 8  # the row of controls at the bottom
CONTROL_SEP = 16  # a wider gap above it: a slip upwards does not land on «Полный сброс»


def _back_button(cv, x, y, w, hover, flash, locked, regions):
    """«← Назад»: the way back from any page, always in the same place."""
    box = (x, y, x + w, y + CTRL_BTN)
    bg = (255, 255, 255, 30) if hover == "nav_back" and not locked else (255, 255, 255, 15)
    if flash == "nav_back" and not locked:
        bg = COL["pressed"]
    cv.rr(box, CTRL_BTN / 2, fill=bg, outline=(255, 255, 255, 36))
    ink = COL["faint"] if locked else COL["ink"]
    f = font(16, "semibold")
    label = tr("Назад")
    tw = cv.tlen(label, f)
    gx = x + (w - (tw + 8 + 22)) / 2
    paste_ui(cv, "chevron_left", gx + 11, y + CTRL_BTN / 2, 22, ink)
    cv.text((gx + 22 + 8, y + CTRL_BTN / 2), label, f, ink, anchor="lm")
    if not locked:
        regions.append((tuple(int(v) for v in box), "nav_back"))


def _wake_button(cv, x, y, w, hover, flash, locked, regions):
    """«Проснуться»: the sleep mode's one way out, where «Назад» is on the other pages."""
    box = (x, y, x + w, y + CTRL_BTN)
    fill = rgb(theme.ACCENT_HOVER) if hover == "wake" and not locked else rgb(theme.ACCENT)
    if flash == "wake" and not locked:
        fill = COL["pressed"]
    cv.rr(box, CTRL_BTN / 2, fill=fill)
    f = font(16, "bold")
    cv.text((x + w / 2, y + CTRL_BTN / 2), tr("Проснуться"), f, (14, 22, 33, 255), anchor="mm")
    if not locked:
        regions.append((tuple(int(v) for v in box), "wake"))


def _expand_button(cv, x, y, w, open_, hover, flash, locked, regions):
    """«Все трекеры ⌃» / «Свернуть ⌄»: opens and closes the grid of all trackers."""
    ICON_BTN = CTRL_BTN
    box = (x, y, x + w, y + ICON_BTN)
    bg = with_alpha(rgb(theme.ACCENT), 51) if open_ else (255, 255, 255, 15)
    if hover == "expand" and not locked:
        bg = with_alpha(rgb(theme.ACCENT), 70) if open_ else (255, 255, 255, 30)
    if flash == "expand" and not locked:
        bg = COL["pressed"]
    cv.rr(box, ICON_BTN / 2, fill=bg, outline=(255, 255, 255, 36))
    ink = COL["faint"] if locked else (rgb(theme.ACCENT) if open_ else COL["ink"])
    f = font(16, "semibold")
    label = tr("Свернуть") if open_ else tr("Все трекеры")
    tw = cv.tlen(label, f)
    gx = x + (w - (tw + 8 + 22)) / 2
    cv.text((gx, y + ICON_BTN / 2), label, f, ink, anchor="lm")
    # the arrow shows where the panel goes: it opens upwards (its bottom stays), closes downwards
    paste_ui(cv, "chevron_down" if open_ else "chevron_up", gx + tw + 8 + 11, y + ICON_BTN / 2, 22, ink)
    if not locked:
        regions.append((tuple(int(v) for v in box), "expand"))


def _pause_button(cv, x, y, w, paused, enabled, hover, flash, regions):
    """«Пауза трекинга» / «Продолжить трекинг» on the free left of the bottom row."""
    box = (x, y, x + w, y + CTRL_BTN)
    if paused:
        fill, edge, ink = rgb(theme.AMBER, 56), rgb(theme.AMBER, 140), rgb(theme.AMBER)
    else:
        fill, edge, ink = (255, 255, 255, 15), (255, 255, 255, 36), COL["ink"]
        if enabled and hover == "pause":
            fill = (255, 255, 255, 30)
    if enabled and flash == "pause":
        fill = COL["pressed"]
    if not enabled:
        ink = COL["faint"]
    cv.rr(box, CTRL_BTN / 2, fill=fill, outline=edge)
    f = font(16, "semibold")
    label = tr("Продолжить трекинг") if paused else tr("Пауза трекинга")
    tw = cv.tlen(label, f)
    gx = x + (w - (tw + 8 + 20)) / 2
    paste_ui(cv, "play" if paused else "pause", gx + 10, y + CTRL_BTN / 2, 20, ink)
    cv.text((gx + 28, y + CTRL_BTN / 2), label, f, ink, anchor="lm")
    if enabled:
        regions.append((tuple(int(v) for v in box), "pause"))


def control_row(cv, y, ui, hover, flash, locked, regions, pause=None):
    """The panel's controls in one row at its very bottom: open/close the grid on the left;
    reconnect, lock, hide and settings on the right. The bottom edge stays in place in VR, so
    a button pressed here is still under the ray when the panel changes size."""
    x0, x1 = PAD, W - PAD
    panel_card(cv, (x0, y, x1, y + CONTROL_H), radius=24)
    by = y + 8
    icons_w = 4 * CTRL_BTN + 3 * CTRL_GAP
    icons_x = x1 - 8 - icons_w
    expandable, open_ = LAST_EXPAND
    left_w = icons_x - 16 - (x0 + 8)
    if ui.get("active") == "sleep":  # sleep is a mode, not a page: its only way out is here
        _wake_button(cv, x0 + 8, by, left_w, hover, flash, locked, regions)
    elif ui.get("active"):  # any page but the main one: the way back, in the same place
        _back_button(cv, x0 + 8, by, left_w, hover, flash, locked, regions)
    elif pause is not None:  # always open: nothing to open or close — the pause lives here
        _pause_button(cv, x0 + 8, by, left_w, pause[0], pause[1], hover, flash, regions)
    elif expandable:
        _expand_button(cv, x0 + 8, by, left_w, open_, hover, flash, locked, regions)
    _header_controls(cv, icons_x, by, ui, hover, flash, locked, regions)


def _header_controls(cv, icons_x, top, ui, hover, flash, locked, regions):
    """Reconnect, lock, hide and settings in a row."""
    ICON_BTN = CTRL_BTN
    for col, bid in enumerate(("reconnect", "lock", "hide", "settings")):
        bx = icons_x + col * (ICON_BTN + CTRL_GAP)
        by = top
        box = (bx, by, bx + ICON_BTN, by + ICON_BTN)
        cx, cy = bx + ICON_BTN / 2, by + ICON_BTN / 2
        # asleep, the settings are out of reach: only «Проснуться» leaves the sleep mode
        dim = (locked and bid != "lock") or (bid == "settings" and ui.get("active") == "sleep")
        active = (bid == "settings" and ui.get("active") == "settings") or (bid == "lock" and locked)
        tint = rgb(theme.AMBER) if bid == "lock" else rgb(theme.ACCENT)
        bg = with_alpha(tint, 51) if active else (0, 0, 0, 0)
        if not dim and hover == bid:
            bg = with_alpha(tint, 70) if active else (255, 255, 255, 20)
        if not dim and flash == bid:
            bg = COL["pressed"]
        cv.rr(box, ICON_BTN / 2, fill=bg)
        ink = with_alpha(COL["ink"], 102) if dim else tint if active else COL["ink"]
        name = {
            "reconnect": "refresh",
            "lock": "lock" if locked else "lock_open",
            "hide": ui.get("hide_icon", "eye_off"),  # 2.0: «minimize» folds into the pill
            "settings": "sliders",
        }[bid]
        if bid == "reconnect" and ui.get("_spin") and not dim:  # design: vrspin, accent colour
            ink = rgb(theme.ACCENT)
            motion.spin(cx, cy, 14, 0.9, ui.get("_spin"))
        paste_ui(cv, name, cx, cy, 21, ink)
        if not dim:
            regions.append((tuple(int(v) for v in box), bid))


def _warm_left(lk):
    """Seconds of warm-up left for one tracker (a tracker that must lie still has all of it)."""
    from .model import MIN_WARMUP

    if lk.kind == "warm":
        return max(0.0, MIN_WARMUP - lk.seen)
    if lk.kind == "hold":
        return MIN_WARMUP if lk.warms else 0.0
    return 0.0


def _pillar(cv, cx, cy, lk, on, live, key="0"):
    """28 × 60 pill: fill = progress with a light top, label under it; the picked one has a ring.

    As the design: the fill's height moves in .5s ease, the ring and glow come and go in .3s,
    a tracker that must lie still pulses its fill (vrpulse 1.4s)."""
    x0, y0, x1, y1 = cx - PILL_W / 2, cy - PILL_H / 2, cx + PILL_W / 2, cy + PILL_H / 2
    color, light = rgb(lk.color), rgb(lk.light)
    area = (y0 - 22, y1 + 22)  # with the glow
    g = MOTION.value(f"pill:{key}:on", 1.0 if on else 0.0, 0.3, area=area)
    if g > 0.01:  # design: box-shadow 0 0 14px colour at 45 %
        cv.glow((x0, y0, x1, y1), PILL_W / 2, with_alpha(color, int(115 * g)), 14)
    cv.rr((x0, y0, x1, y1), PILL_W / 2, fill=(255, 255, 255, 18 if live else 12))
    filled = lk.kind not in ("off", "none")
    p = MOTION.value(f"pill:{key}:p", max(lk.p, 0.12) if filled else 0.0, 0.5, area=area)
    hold = lk.kind == "hold"
    if p > 0.005:
        h = (PILL_H - 6) * p
        top = y1 - 3 - h
        if hold:
            motion.pulse((x0 + 3, top, x1 - 3, y1 - 3), 1.4)
            if motion.DIM:
                color, light = with_alpha(color, 115), with_alpha(light, 115)
        cv.rr((x0 + 3, top, x1 - 3, y1 - 3), min(11, h / 2), fill=color)
        # light top: the design's gradient from the light colour to the main one over the top
        # 40 % of the fill, clipped to the fill's rounded top so it never sticks out at the corners
        radius = min(11, h / 2)  # the fill's top corners
        band = max(h * 0.4, 2 * radius)  # never shorter than its corners, or they would stick out
        cv.rr((x0 + 3, top, x1 - 3, top + band), radius, fill=light, bottom=color)
    if g > 0.01:
        cv.rr((x0, y0, x1, y1), PILL_W / 2, outline=with_alpha(rgb(lk.color), int(255 * g)), width=2)
    elif lk.kind == "off":
        cv.rr((x0, y0, x1, y1), PILL_W / 2, outline=with_alpha(color, 153), width=1)
    color = rgb(lk.color)
    if on:
        ink = (255, 255, 255, 255)
    elif lk.kind == "none":
        ink = rgb("#4A5568")
    elif lk.kind == "ready":
        ink = rgb(theme.RED) if lk.low_bat else rgb("#8C9AAE")
    else:
        ink = color
    cv.text((cx, y1 + 7 + 9), lk.abbr, font(15, "bold"), ink, anchor="mm")


# ---------------------------------------------------------------- body


def _badge(cv, cx, cy, r, lk, icon_size):
    color = rgb(lk.color)
    cv.circle(cx, cy, r, fill=with_alpha(color, 41), outline=with_alpha(color, 97), width=1)
    if lk.icon:
        paste_icon(cv, lk.icon, cx, cy, icon_size, rgb(lk.light))


def _detail(cv, lk, y, notch_x, extra=0):
    """Selected tracker: badge, name and state, temperature and charge, warm-up bar.
    ``extra``: the panel was made taller — the card grows, its content stays in the middle."""
    h = 18 + 46 + 14 + 8 + 18
    if off_strip(cv, y - 12, y + h + extra):
        return h
    x0, x1 = PAD, W - PAD
    color = rgb(lk.color)
    panel_card(cv, (x0, y, x1, y + h + extra), radius=24)
    if notch_x is not None:  # design: left .4s main curve, colour .3s
        nx = MOTION.value("notch:x", notch_x, 0.4, EASE, snap=1.0, area=(y - 10, y + 2))
        nc = tuple(int(v) for v in MOTION.value("notch:c", tuple(color), 0.3, area=(y - 10, y + 2)))
        cv.poly([(nx - 9, y + 1), (nx + 9, y + 1), (nx, y - 9)], nc)
    y += extra // 2
    cy = y + 18 + 23
    _badge(cv, x0 + 24 + 23, cy, 23, lk, 24)
    tx = x0 + 24 + 46 + 14
    values_w = 230
    cv.text(
        (tx, cy - 11),
        cv.fit(lk.name, font(20, "bold"), x1 - 24 - values_w - tx),
        font(20, "bold"),
        COL["ink"],
        anchor="lm",
    )
    cv.text((tx, cy + 13), cv.fit(lk.state, font(15), x1 - 24 - values_w - tx), font(15), color, anchor="lm")
    bat_x = x1 - 24
    left = getattr(lk, "left", None)  # 2.0: how long the charge lasts, once its rate is known
    bat_title = tr("Заряд · ~{left}", left=short_left(left)) if left else tr("Заряд")
    temp_x = bat_x - 24 - max(cv.tlen(bat_title, font(13)), cv.tlen(lk.bat_short(), font(21, "numeric")))
    for x, title, value, ink in (
        (temp_x, tr("Температура"), lk.temp_short(), COL["ink"]),
        (bat_x, bat_title, lk.bat_short(), rgb(lk.bat_color())),
    ):
        cv.text((x, cy - 12), title, font(13), COL["muted"], anchor="rm")
        cv.text((x, cy + 12), value, font(21, "numeric"), ink, anchor="rm")
    by = y + 18 + 46 + 14
    text_w = cv.tlen(lk.progress, font(14, "numeric"))
    bar_x1 = x1 - 24 - text_w - 12
    cv.rr((x0 + 24, by, bar_x1, by + 8), 4, fill=(255, 255, 255, 20))
    bar = (by - 2, by + 10)
    bp = MOTION.value("detail:p", lk.p, 0.5, area=bar)  # design: width .5s ease, background .4s
    bc = tuple(int(v) for v in MOTION.value("detail:c", tuple(color), 0.4, area=bar))
    if bp > 0.002:
        cv.rr((x0 + 24, by, x0 + 24 + max(8, (bar_x1 - x0 - 24) * bp), by + 8), 4, fill=bc)
    cv.text((x1 - 24, by + 4), lk.progress, font(14, "numeric"), COL["muted"], anchor="rm")
    return h + extra


def grid_cols(width=None) -> int:
    """Four trackers in a line on the standard panel, up to six on a wide one."""
    return max(4, min(6, int(((width or W) - 2 * PAD - 24) // 160)))


def _grid(cv, looks, y, picked, locked, regions, extra=0):
    """All trackers in lines (4–6 per line by width), ring of progress around the body icon, name and value.
    ``extra``: the panel was made taller — the lines spread out evenly."""
    cols = grid_cols()
    lines = max(1, (len(looks) + cols - 1) // cols)
    cell_h = 12 + 68 + 6 + 20 + 6 + 18 + 10
    h = 12 + lines * cell_h + (lines - 1) * 4 + 12
    x0, x1 = PAD, W - PAD
    panel_card(cv, (x0, y, x1, y + h + extra))
    gap = 4 + extra / (lines + 1)
    cell_w = (x1 - x0 - 24 - (cols - 1) * 4) / cols
    for i, lk in enumerate(looks):
        cx0 = x0 + 12 + (i % cols) * (cell_w + 4)
        cy0 = y + 12 + (gap - 4) + (i // cols) * (cell_h + gap)
        if i == picked:
            cv.rr((cx0, cy0, cx0 + cell_w, cy0 + cell_h), 20, fill=(255, 255, 255, 15))
        cx, cy = cx0 + cell_w / 2, cy0 + 12 + 34
        color = rgb(lk.color)
        cv.circle(cx, cy, 31, outline=(255, 255, 255, 26), width=5)
        if lk.p > 0:
            cv.arc(cx, cy, 31, -90, -90 + 360 * min(1.0, lk.p), color, 5)
        _badge(cv, cx, cy, 24, lk, 26)
        cv.text(
            (cx, cy0 + 12 + 68 + 6 + 10),
            cv.fit(lk.short_name, font(16, "semibold"), cell_w - 8),
            font(16, "semibold"),
            COL["ink"],
            anchor="mm",
        )
        cv.text(
            (cx, cy0 + 12 + 68 + 6 + 20 + 6 + 9),
            lk.value,
            font(15, "numeric"),
            rgb(lk.value_color),
            anchor="mm",
        )
        if not locked:
            regions.append(((int(cx0), int(cy0), int(cx0 + cell_w), int(cy0 + cell_h)), f"pick:{i}"))
    return h + extra


EMPTY = {
    "noserver": (
        tr("Запустите SlimeVR Server"),
        tr("Панель подключится сама, как только сервер заработает на компьютере."),
        theme.RED,
        tr("Повторить"),
    ),
    "notrackers": (
        tr("Включите трекеры"),
        tr("Включайте в тепле и сразу положите неподвижно на 30 секунд."),
        theme.AMBER,
        "",
    ),
}


def _empty(cv, y, kind, hover, regions, locked, extra=0):
    h = 22 + 64 + 22
    x0, x1 = PAD, W - PAD
    title, text, color, button = EMPTY[kind]
    panel_card(cv, (x0, y, x1, y + h + extra), radius=24)
    c = rgb(color)
    cy = y + (h + extra) / 2
    cv.circle(x0 + 24 + 32, cy, 32, fill=with_alpha(c, 41))
    paste_ui(cv, "warning" if kind == "noserver" else "power", x0 + 24 + 32, cy, 28, c)
    tx = x0 + 24 + 64 + 20
    bw = (cv.tlen(button, font(16, "bold")) + 48) if button else 0
    text_w = x1 - 24 - tx - (bw + 20 if button else 0)
    cv.text((tx, cy - 16), title, font(20, "bold"), COL["ink"], anchor="lm")
    for i, ln in enumerate(cv.wrap(text, font(15), text_w)[:2]):
        cv.text((tx, cy + 10 + i * 21), ln, font(15), COL["muted"], anchor="lm")
    if button:
        box = (x1 - 24 - bw, cy - 28, x1 - 24, cy + 28)
        cv.rr(box, 28, fill=rgb(theme.ACCENT_HOVER) if hover == "reconnect" else rgb(theme.ACCENT))
        cv.text(((box[0] + box[2]) / 2, cy), button, font(16, "bold"), INK_DARK, anchor="mm")
        if not locked:
            regions.append((tuple(int(v) for v in box), "reconnect"))
    return h + extra


# ---------------------------------------------------------------- alert and actions


def _alert(cv, y, text, tone, more, locked, regions, hover, pulsing=False):
    """One line; calm lines are lower and quieter."""
    bg, bg_a, edge, edge_a, ink, dot = TONE[tone]
    calm = tone == "calm"
    h = 40 if calm else 56
    x0, x1 = PAD, W - PAD
    if not calm:
        cv.rr((x0, y, x1, y + h), 16, fill=rgb(bg, bg_a), outline=rgb(edge, edge_a))
    cy = y + h / 2
    if pulsing and not getattr(
        cv, "dry", False
    ):  # design: alertAnim — the dot pulses during a reset countdown (vrpulse 1s)
        motion.pulse((x0 + 19, cy - 5, x0 + 29, cy + 5), 1.0)
    cv.circle(x0 + 24, cy, 4, fill=rgb(dot, 115) if pulsing and motion.DIM else rgb(dot))
    right = x1 - 8
    if more:
        f = font(14)
        w = cv.tlen(more, f) + 28
        chip = (right - w, cy - 18, right, cy + 18)
        cv.rr(chip, 10, fill=(255, 255, 255, 36 if hover == "alert" else 23))
        cv.text(((chip[0] + chip[2]) / 2, cy), more, f, rgb(ink), anchor="mm")
        right = chip[0] - 12
    f = font(14) if calm else font(16, "semibold")
    cv.text((x0 + 40, cy), cv.fit(text, f, right - x0 - 40), f, rgb(ink), anchor="lm")
    if not calm and not locked:
        regions.append(((x0, int(y), x1, int(y + h)), "alert"))
    return h


PAUSE_IN_ROW = True  # False when the bottom row has room for «Пауза трекинга» (always-open mode)


def pause_below(cfg, ui) -> bool:
    """Always-open main page: the left of the bottom row is free, the pause goes there."""
    return cfg.get("vr_panel", "collapsed") == "expanded" and not ui.get("active")


def _actions(cv, y, enabled, paused, counting, left, hover, flash, regions):
    """Full reset (accent), Поворот, Тело (Body), Ступни (Feet) and a square pause button."""
    x0, x1 = PAD, W - PAD
    h = 8 + ACTION_H + 8
    panel_card(cv, (x0, y, x1, y + h), radius=24)
    buttons = (("full", 1.8), ("yaw", 1.3), ("mount", 1.0), ("feet", 1.0))
    # without the pause the four resets share the whole row: the same group, wider targets
    total = (x1 - x0) - 16 - 4 * 8 - ACTION_H if PAUSE_IN_ROW else (x1 - x0) - 16 - 3 * 8
    x = x0 + 8
    labels = {
        "full": tr("Полный сброс"),
        "yaw": tk("reset.yaw", "Поворот"),
        "mount": tr("Тело"),
        "feet": tr("Ступни"),
    }  # as on the PC
    for bid, weight in buttons + ((("pause", 0),) if PAUSE_IN_ROW else ()):
        w = ACTION_H if bid == "pause" else total * weight / 5.1
        box = (x, y + 8, x + w, y + 8 + ACTION_H)
        on = bid == counting
        if bid == "full":
            fill, edge, ink, f = (
                (rgb("#9FDBF7") if on else rgb(theme.ACCENT)),
                None,
                INK_DARK,
                font(17, "bold"),
            )
            if enabled and hover == bid and not on:
                fill = rgb(theme.ACCENT_HOVER)
        elif bid == "pause" and paused:
            fill, edge, ink, f = rgb(theme.AMBER, 56), rgb(theme.AMBER, 140), rgb(theme.AMBER), None
        else:
            fill = rgb("#3B5168") if on else rgb(theme.CONTROL)
            edge, ink, f = rgb(theme.LINE), COL["ink"], font(17, "semibold")
            if enabled and hover == bid and not on:
                fill = rgb(theme.CONTROL_HOVER)
        if enabled and flash == bid:
            fill = COL["pressed"]
        cv.rr(box, 16, fill=fill, outline=edge)
        cx, cy = x + w / 2, y + 8 + ACTION_H / 2
        if bid == "pause":
            paste_ui(cv, "play" if paused else "pause", cx, cy, 20, ink)
        else:
            text = labels[bid]
            if on:
                text = (
                    tr("Сброс · {s}", s=left)
                    if bid == "full"
                    else str(left)
                    if bid in ("mount", "feet")
                    else f"{text} · {left}"
                )
            cv.text((cx, cy), cv.fit(text, f, w - 12), f, ink, anchor="mm")
        if enabled:
            regions.append((tuple(int(v) for v in box), bid))
        x += w + 8
    if not enabled:  # the design dims the bar to 40 %
        cv.rr((x0, y, x1, y + h), 24, fill=(14, 19, 28, 150))
    return h


def countdown(reset, now: float, pressed: str | None) -> tuple[str | None, int]:
    """Which button counts down, and how many seconds are left (SlimeVR reports Body and Feet alike)."""
    rtype, rend = reset or (None, 0)
    left = rend - now if reset else 0
    if left <= 0:
        return None, 0
    counting = {1: "full", 0: "yaw", 2: "mount"}.get(rtype) if rtype is not None else None
    if counting == "mount" and pressed == "feet":
        counting = "feet"
    return counting, max(1, round(left))


def bottom(cv, y, looks, warns, live, link, paused, reset, cfg, ui, now, hover, flash, locked, regions):
    """Alert line and the action bar, shared by every page. Returns the new ``y``."""
    global LAST_BOTTOM
    LAST_BOTTOM = y  # where the bottom block starts: transitions slide it with the lower edge
    if isinstance(cv, BandCanvas) and y > cv.y1:
        return y  # drawing only a strip above it
    low = int(cfg.get("low_battery", 25))
    kit = ui.get("kit")
    if kit and not live:  # 2.0: a SteamVR kit — a status line instead of SlimeVR's reset buttons
        alerts = list(ui.get("extra_alerts", []))
        if alerts:
            tone, text, _ = alerts[ui.get("alert", 0) % len(alerts)]
            more = tr("ещё {n} ›", n=len(alerts) - 1) if len(alerts) > 1 else ""
            y += GAP + _alert(cv, y + GAP, text, tone, more, locked, regions, hover)
        text, tone = kit["status"]
        y += GAP + _alert(cv, y + GAP, text, tone, "", True, [], hover)
        if kit.get("beta"):  # Vive, Tundra, PICO: untested on real hardware, said plainly
            y += GAP + _alert(cv, y + GAP, kit["beta"], "calm", "", True, [], hover)
        control_row(cv, y + CONTROL_SEP, ui, hover, flash, locked, regions)
        return y + CONTROL_SEP + CONTROL_H
    alerts = list(ui.get("extra_alerts", [])) + collect_alerts([lk.row for lk in looks], warns, low, live)
    counting, left = countdown(reset, now, ui.get("reset"))
    jobs = {
        "full": tr("Полный сброс"),
        "yaw": tr("Сброс поворота"),
        "mount": tr("Калибровка Body"),
        "feet": tr("Калибровка Feet"),
    }
    if counting:
        text, tone, more = tr("{job} через {s} с · держите позу", job=jobs[counting], s=left), "info", ""
    elif not live:
        text, tone, more = (
            (tr("Нет связи с SlimeVR Server"), "bad", "")
            if link == "noserver"
            else (tr("SlimeVR подключён · трекеров нет"), "info", "")
        )
    elif alerts:
        tone, text, _ = alerts[ui.get("alert", 0) % len(alerts)]
        more = tr("ещё {n} ›", n=len(alerts) - 1) if len(alerts) > 1 else ""
    else:
        text, tone, more = tr("Все трекеры в порядке"), "calm", ""
    global LAST_ALERT
    LAST_ALERT = (tone, "".join(ch for ch in text if not ch.isdigit()))
    if tone != "calm":  # «всё в порядке» is said by the green colours: the line shows only with news
        y += GAP + _alert(
            cv, y + GAP, text, tone, more, locked or not live, regions, hover, pulsing=bool(counting)
        )
    online = sum(lk.kind != "off" for lk in looks) if live else 0
    global PAUSE_IN_ROW
    enabled = bool(live and online and not locked)
    PAUSE_IN_ROW = not pause_below(cfg, ui)
    y += GAP + _actions(cv, y + GAP, enabled, paused, counting, left, hover, flash, regions)
    PAUSE_IN_ROW = True
    control_row(
        cv,
        y + CONTROL_SEP,
        ui,
        hover,
        flash,
        locked,
        regions,
        pause=(paused, enabled) if pause_below(cfg, ui) else None,
    )
    return y + CONTROL_SEP + CONTROL_H


LAST_BOTTOM = 0  # set by bottom(): top of the alert line and buttons of the last drawn page
LAST_STRIP = (0, 0, 0, 0)  # the pillars / «Все трекеры» area of the last header (transitions)
HEAD_SPLIT = PAD + HEADER_H + GAP // 2  # transitions keep everything above this line in place
LAST_HEAD = HEAD_SPLIT  # the same line of the last drawn page (lower with the slim header)


LAST_ALERT: tuple | None = None  # (tone, text without digits) of the alert line last drawn
BAND: tuple | None = None  # (y0, y1): draw only this strip of the page (``panel.BandCanvas``)


def panel_canvas(cfg, height: int) -> Canvas:
    """Canvas with the panel's rounded background (transparent corners)."""
    cv = BandCanvas(W, height, *BAND) if BAND else Canvas(W, height)
    draw_background(cv, background_alpha(cfg), getattr(cfg, "_ambient_field", None), radius=40)
    return cv


def looks_for(rows, connected: bool, cfg) -> tuple[list[Look], bool]:
    live = bool(connected and rows)
    low = int(cfg.get("low_battery", 25))
    return [Look(r, live, low) for r in rows], live


def measure_bottom(looks, warns, live, cfg, ui, reset, now):
    """Height of the alert line and the action bar (they depend on the state)."""
    probe = DryCanvas(W, 400)
    return bottom(probe, 0, looks, warns, live, "ok", False, reset, cfg, ui, now, None, None, True, [])


# ---------------------------------------------------------------- page


def render(
    rows,
    warns,
    connected: bool,
    paused: bool,
    reset,
    cfg,
    ui: dict | None = None,
    hover: str | None = None,
    flash: str | None = None,
    now: float | None = None,
    locked: bool = False,
) -> tuple[Image.Image, Regions]:
    """Draw the main page. ``ui``: picked, open, alert, hint, reset (the last pressed reset button)."""
    ui = dict(ui or {})
    now = now or time.time()
    set_layout(cfg)
    rows = list(rows)
    looks, live = looks_for(rows, connected, cfg)
    link = "ok" if live else ("noserver" if not connected else "notrackers")
    ui["picked"] = min(ui.get("picked", 0), max(0, len(rows) - 1))
    ui["alerts"] = len(collect_alerts(rows, warns, int(cfg.get("low_battery", 25)), live)) + len(
        ui.get("extra_alerts", [])
    )
    open_ = live and (ui.get("open") or cfg.get("vr_panel", "collapsed") == "expanded")
    kit = ui.get("kit") if not live else None  # 2.0: no SlimeVR trackers, a SteamVR kit instead
    kit_items: list = []
    kit_open, kit_pick = False, None
    if kit:
        secs = ui.get("sections") or []
        kit_items = secs[0][1] if secs else []
        kit_open = bool(ui.get("open")) or cfg.get("vr_panel", "collapsed") == "expanded"
        kit_pick = ui.get("dev_picked") or (kit_items[0].id if kit_items else None)

    probe = DryCanvas(W, 10)
    if kit:
        dh = GAP + 18 + 46 + 14 + 8 + 18
        if kit_open:
            body_h = grid_sections_height(0, ui.get("sections") or []) + (dh if ui.get("dev_picked") else 0)
        else:
            body_h = dh - GAP + 9
    elif not live:
        body_h = _empty(probe, 0, link, None, [], True)
    elif open_:
        secs = ui.get("sections") or []
        body_h = grid_sections_height(len(looks), secs)
        dp = ui.get("dev_picked")
        if dp:
            body_h += GAP + 18 + 46 + 14 + 8 + 18
        elif ui.get("tr_detail") and looks:  # a tracker's card under the grid
            body_h += GAP + _detail(probe, looks[ui["picked"]], 0, None)
    else:
        body_h = _detail(probe, looks[ui["picked"]], 0, None) + 9
    bottom_h = measure_bottom(looks, warns, live, cfg, ui, reset, now)
    head_h = HEADER_SLIM if (open_ and not kit) else HEADER_H
    H = PAD + head_h + GAP + body_h + bottom_h + PAD
    extra = extra_height(cfg, H)  # a panel made taller by its corner: the middle card grows
    H += extra

    cv = panel_canvas(cfg, H)
    regions: list = []
    if kit:  # the kit's trackers as the header's pillars, like SlimeVR trackers
        hlooks = [_KitLook(it) for it in kit_items]
        kui = dict(ui, picked=next((i for i, it in enumerate(kit_items) if it.id == kit_pick), -1))
        strip = draw_header(cv, hlooks, True, False, cfg, kui, now, hover, flash, locked, regions, kit_open)
    elif open_:
        draw_header_slim(cv, looks, live, paused, cfg, ui, now)
        strip = (0, 0)
    else:
        strip = draw_header(cv, looks, live, paused, cfg, ui, now, hover, flash, locked, regions, open_)
    y = PAD + head_h + GAP
    if kit:
        secs = ui.get("sections") or []
        dp = ui.get("dev_picked")
        if kit_open:
            y += _grid2(cv, [], y, 0, dp, secs, locked, regions, ghost=ui.get("_ghost"))
            if dp:
                it = next((i for _l, items in secs for i in items if i.id == dp), None)
                if it:
                    y += GAP + _dev_detail(cv, it, y + GAP)
        else:
            it = next((i for _l, items in secs for i in items if i.id == kit_pick), None)
            if it:
                y += 9 + _dev_detail(cv, it, y + 9)
        y += extra
    elif not live:
        y += _empty(cv, y, link, hover, regions, locked, extra)
    elif open_:
        secs = ui.get("sections") or []
        dp = ui.get("dev_picked")
        y += _grid2(cv, looks, y, ui["picked"], dp, secs, locked, regions, ghost=ui.get("_ghost"))
        if dp:
            it = next((i for _l, items in secs for i in items if i.id == dp), None)
            if it:
                y += GAP + _dev_detail(cv, it, y + GAP)
        elif ui.get("tr_detail") and looks:
            y += GAP + _detail(cv, looks[ui["picked"]], y + GAP, None)
        y += extra
    else:
        step = (strip[1] - strip[0]) / len(looks)
        y += 9
        y += _detail(cv, looks[ui["picked"]], y, strip[0] + step * (ui["picked"] + 0.5), extra)
    bottom(cv, y, looks, warns, live, link, paused, reset, cfg, ui, now, hover, flash, locked, regions)
    if locked:  # only the lock answers while the panel is locked
        regions = [r for r in regions if r[1] == "lock"]
    return cv.final(), regions


def full_height(rows, warns, connected, reset, cfg, ui=None, now=None) -> int:
    """The tallest the main page gets: all trackers open with a card under the grid.
    The move page is drawn this tall, so the panel is placed knowing where its bottom will be."""
    ui = dict(ui or {})
    now = now or time.time()
    set_layout(cfg)
    rows = list(rows)
    looks, live = looks_for(rows, connected, cfg)
    ui["picked"] = min(ui.get("picked", 0), max(0, len(rows) - 1))
    ui["alerts"] = len(collect_alerts(rows, warns, int(cfg.get("low_battery", 25)), live)) + len(
        ui.get("extra_alerts", [])
    )
    secs = ui.get("sections") or []
    card = GAP + 18 + 46 + 14 + 8 + 18  # a device's card under the grid
    probe = DryCanvas(W, 10)
    if ui.get("kit") and not live:
        body_h = grid_sections_height(0, secs) + card
    elif not live:
        body_h = _empty(probe, 0, "noserver" if not connected else "notrackers", None, [], True)
    else:
        tracker = GAP + _detail(probe, looks[ui["picked"]], 0, None) if looks else 0
        body_h = grid_sections_height(len(looks), secs) + max(card, tracker)
    for key in ("open", "tr_detail", "dev_picked"):
        ui.pop(key, None)
    ui["open"] = True
    bottom_h = measure_bottom(looks, warns, live, cfg, ui, reset, now)
    natural = PAD + HEADER_H + GAP + body_h + bottom_h + PAD
    global FULL_NATURAL
    FULL_NATURAL = natural
    return natural + extra_height(cfg, natural)


# ---------------------------------------------------------------- 2.0 prototype: SteamVR devices


class Dev:
    """A SteamVR device (headset, controller, other tracker) drawn like a tracker cell."""

    def __init__(
        self,
        id_,
        name,
        short,
        icon,
        bat=None,
        value="",
        state="",
        a=("", ""),
        b=("", ""),
        progress="",
        p=None,
        tone=None,
    ):
        self.id, self.name, self.short_name, self.icon = id_, name, short, icon
        self.bat = bat
        self.p = p if p is not None else (bat / 100 if bat is not None else 1.0)
        tone = tone or (
            "bad" if bat is not None and bat <= 20 else "warn" if bat is not None and bat <= 35 else "ready"
        )
        color = {"bad": theme.RED, "warn": theme.AMBER, "ready": theme.GREEN, "info": theme.ACCENT}[tone]
        light = {"bad": "#FFDADB", "warn": "#FFEBCB", "ready": "#D6F7EA", "info": "#D8EFFB"}[tone]
        self.color, self.light = color, light
        self.value = value
        self.value_color = theme.RED if tone == "bad" else theme.SECONDARY
        self.state, self.a, self.b, self.progress = state, a, b, progress


SECTION_H = 30


class _KitLook:
    """A SteamVR kit tracker dressed as a tracker look, for the header's pillars."""

    def __init__(self, item):
        self.kind = "off" if item.p == 0 else "ready"
        self.color, self.light = item.color, item.light
        self.p = item.p
        self.abbr = getattr(item, "abbr", "") or item.short_name[:2].upper()
        self.low_bat = item.bat is not None and item.bat <= 20


RINGS: list = []  # (cell box, ring centre, colour, progress) of the last «noarc» render


def _cell(cv, item, cx0, cy0, cell_w, cell_h, on, regions, rid, locked, ghost=False):
    if off_strip(cv, cy0, cy0 + cell_h):
        return
    if ghost is True:  # a transition draws this tile itself (it flies in)
        if not locked:
            regions.append(((int(cx0), int(cy0), int(cx0 + cell_w), int(cy0 + cell_h)), rid))
        return
    if on:
        cv.rr((cx0, cy0, cx0 + cell_w, cy0 + cell_h), 20, fill=(255, 255, 255, 15))
    R = 25  # compact: a 56 px ring (was 68) — reads the same, takes less height
    cx, cy = cx0 + cell_w / 2, cy0 + 10 + R + 3
    color = rgb(item.color)
    cv.circle(cx, cy, R, outline=(255, 255, 255, 26), width=4)
    if ghost == "noarc":  # the transition draws the ring itself, filling up
        RINGS.append(
            ((int(cx0), int(cy0), int(cx0 + cell_w), int(cy0 + cell_h)), (cx, cy), color, min(1.0, item.p))
        )
    else:  # design: stroke-dasharray .6s ease
        arc = MOTION.value(f"ring:{rid}", min(1.0, item.p), 0.6, area=(cy - 30, cy + 30))
        if arc > 0.002:
            cv.arc(cx, cy, R, -90, -90 + 360 * arc, color, 4)
    _badge(cv, cx, cy, 20, item, 22)
    cv.text(
        (cx, cy0 + 10 + 56 + 6 + 10),
        cv.fit(item.short_name, font(16, "semibold"), cell_w - 8),
        font(16, "semibold"),
        COL["ink"],
        anchor="mm",
    )
    cv.text(
        (cx, cy0 + 10 + 56 + 6 + 20 + 4 + 9),
        item.value,
        font(15, "numeric"),
        rgb(item.value_color),
        anchor="mm",
    )
    if not locked:
        regions.append(((int(cx0), int(cy0), int(cx0 + cell_w), int(cy0 + cell_h)), rid))


CELL_H = 10 + 56 + 6 + 20 + 4 + 18 + 8  # a tracker's tile (compact)
PILL_H = 56  # a SteamVR device in one line, in the trackers' columns: ring and icon, name over value


def grid_sections_height(n_looks, sections):
    cols = grid_cols()
    cell_h = CELL_H
    lines = (n_looks + cols - 1) // cols
    h = 12 + lines * cell_h + max(0, lines - 1) * 4 + 12 if n_looks else 6
    for _label, items in sections:
        if items:
            n = (len(items) + cols - 1) // cols
            h += SECTION_H + n * PILL_H + (n - 1) * 4 + 8
    return h


def _grid2(cv, looks, y, picked, dev_picked, sections, locked, regions, ghost=False):
    """All trackers, then the SteamVR sections («Шлем и контроллеры», «Другие трекеры»)."""
    cols = grid_cols()
    cell_h = CELL_H
    h = grid_sections_height(len(looks), sections)
    x0, x1 = PAD, W - PAD
    panel_card(cv, (x0, y, x1, y + h))
    cell_w = (x1 - x0 - 24 - (cols - 1) * 4) / cols
    for i, lk in enumerate(looks):
        cx0 = x0 + 12 + (i % cols) * (cell_w + 4)
        cy0 = y + 12 + (i // cols) * (cell_h + 4)
        _cell(
            cv,
            lk,
            cx0,
            cy0,
            cell_w,
            cell_h,
            dev_picked is None and i == picked,
            regions,
            f"pick:{i}",
            locked,
            ghost,
        )
    lines = (len(looks) + cols - 1) // cols
    yy = y + 12 + lines * cell_h + max(0, lines - 1) * 4
    if not looks:
        yy = y + 2
    for label, items in sections:
        if not items:
            continue
        if looks or yy > y + 2:
            cv.line([(x0 + 24, yy + 8), (x1 - 24, yy + 8)], (255, 255, 255, 18), 1)
        cv.text((x0 + 24, yy + 8 + 14), label, font(13, "semibold"), COL["muted"], anchor="lm")
        yy += SECTION_H
        for i, it in enumerate(items):  # in the same columns as the trackers above
            px0 = x0 + 12 + (i % cols) * (cell_w + 4)
            py0 = yy + (i // cols) * (PILL_H + 4)
            if ghost is True:  # a transition flies it in with the tiles
                if not locked:
                    regions.append(
                        ((int(px0), int(py0), int(px0 + cell_w), int(py0 + PILL_H)), f"dev:{it.id}")
                    )
                continue
            _dev_pill(cv, it, px0, py0, cell_w, dev_picked == it.id, regions, f"dev:{it.id}", locked)
        n = (len(items) + cols - 1) // cols
        yy += n * PILL_H + (n - 1) * 4 + 8
    return h


def _dev_pill(cv, it, x, y, w, on, regions, rid, locked):
    """A headset or controller in one tracker column: a small charge ring with its icon, and next
    to it the name over the value — the same parts and colours as a tracker tile, laid out flat."""
    if off_strip(cv, y, y + PILL_H):
        return
    box = (x, y, x + w, y + PILL_H)
    if on:
        cv.rr(box, 16, fill=(255, 255, 255, 15))  # as a picked tile
    r = 19
    fn, fv = font(15, "semibold"), font(14, "numeric")
    text_w = min(w - 2 * r - 22, max(cv.tlen(it.short_name, fn), cv.tlen(it.value, fv)))
    gx = x + (w - (2 * r + 10 + text_w)) / 2  # centred in its column, as the tracker tiles above
    cx, cy = gx + r, y + PILL_H / 2
    color = rgb(it.color)
    cv.circle(cx, cy, r, outline=(255, 255, 255, 26), width=3)
    if it.p:
        cv.arc(cx, cy, r, -90, -90 + 360 * min(1.0, it.p), color, 3)
    _badge(cv, cx, cy, 15, it, 18)
    tx = cx + r + 10
    tw = x + w - 6 - tx
    cv.text(
        (tx, cy - 10),
        cv.fit(it.short_name, font(15, "semibold"), tw),
        font(15, "semibold"),
        COL["ink"],
        anchor="lm",
    )
    cv.text(
        (tx, cy + 11),
        cv.fit(it.value, font(14, "numeric"), tw),
        font(14, "numeric"),
        rgb(it.value_color),
        anchor="lm",
    )
    if not locked:
        regions.append(((int(x), int(y), int(x + w), int(y + PILL_H)), rid))


def _dev_detail(cv, it, y):
    """The picked device under the grid: badge, name and state, two values, the bar."""
    h = 18 + 46 + 14 + 8 + 18
    if off_strip(cv, y, y + h):
        return h
    x0, x1 = PAD, W - PAD
    color = rgb(it.color)
    panel_card(cv, (x0, y, x1, y + h), radius=24)
    cy = y + 18 + 23
    _badge(cv, x0 + 24 + 23, cy, 23, it, 24)
    tx = x0 + 24 + 46 + 14
    values_w = 230
    cv.text(
        (tx, cy - 11),
        cv.fit(it.name, font(20, "bold"), x1 - 24 - values_w - tx),
        font(20, "bold"),
        COL["ink"],
        anchor="lm",
    )
    cv.text((tx, cy + 13), cv.fit(it.state, font(15), x1 - 24 - values_w - tx), font(15), color, anchor="lm")
    bx = x1 - 24
    ax = bx - 24 - max(cv.tlen(it.b[0], font(13)), cv.tlen(it.b[1], font(21, "numeric")))
    for x, (title, value), ink in (
        (ax, it.a, COL["ink"]),
        (bx, it.b, rgb(it.value_color) if it.bat is not None and it.bat <= 20 else COL["ink"]),
    ):
        cv.text((x, cy - 12), title, font(13), COL["muted"], anchor="rm")
        cv.text((x, cy + 12), value, font(21, "numeric"), ink, anchor="rm")
    by = y + 18 + 46 + 14
    text_w = cv.tlen(it.progress, font(14, "numeric"))
    bar_x1 = x1 - 24 - text_w - 12
    cv.rr((x0 + 24, by, bar_x1, by + 8), 4, fill=(255, 255, 255, 20))
    if it.p > 0:
        cv.rr((x0 + 24, by, x0 + 24 + max(8, (bar_x1 - x0 - 24) * it.p), by + 8), 4, fill=color)
    cv.text((x1 - 24, by + 4), it.progress, font(14, "numeric"), COL["muted"], anchor="rm")
    return h


# ---------------------------------------------------------------- 2.0: the compact pill


PILL_H = 64


def render_pill(cfg, text, tone=None, hover=None, flash=None):
    """The folded panel: logo dot, one line (status or the first problem) and «Показать».

    Wrist and «always» modes fold the panel into this instead of hiding it; a problem
    tints it in its colour so it is not missed."""
    from .looks import TONE

    set_layout(cfg)
    h = PILL_H + 2 * PAD
    cv = Canvas(W, h)
    f, fb = font(17, "semibold"), font(16, "bold")
    btn_w = cv.tlen(tr("Показать"), fb) + 44
    text_w = min(cv.tlen(text, f), 360)
    pw = 16 + 28 + 10 + 18 + text_w + 14 + btn_w + 8  # logo, dot, text, button
    x0 = (W - pw) / 2
    box = (x0, PAD, x0 + pw, PAD + PILL_H)
    if tone and tone != "calm":
        bg, bg_a, edge, edge_a, ink, dot = TONE[tone]
        cv.rr(box, PILL_H / 2, fill=rgb(bg, 245), outline=rgb(edge, 140))
    else:
        ink, dot = COL["ink"], theme.GREEN
        cv.rr(box, PILL_H / 2, fill=(25, 33, 45, 245), outline=(48, 58, 75, 255))
    cy = PAD + PILL_H / 2
    _pill_logo(cv, x0 + 16, cy)
    cv.circle(x0 + 16 + 28 + 10 + 4, cy, 4, fill=rgb(dot))
    cv.text(
        (x0 + 16 + 28 + 10 + 18, cy),
        cv.fit(text, f, text_w),
        f,
        rgb(ink) if isinstance(ink, str) else ink,
        anchor="lm",
    )
    bx1 = box[2] - 8
    bbox = (bx1 - btn_w, cy - 24, bx1, cy + 24)
    fill = rgb(theme.ACCENT_HOVER) if hover == "show_panel" else rgb(theme.ACCENT)
    if flash == "show_panel":
        fill = rgb("#9FDBF7")
    cv.rr(bbox, 24, fill=fill)
    cv.text(((bbox[0] + bbox[2]) / 2, cy), tr("Показать"), fb, rgb(theme.ON_ACCENT), anchor="mm")
    global LAST_BOTTOM
    LAST_BOTTOM = h
    return cv.final(), [(tuple(int(v) for v in box), "show_panel")]


def _pill_logo(cv, x, cy, size=28):
    """The app's logo at the pill's start (as in the design)."""
    import os

    from PIL import Image

    from .panel import K

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "logo.png")
    try:
        logo = Image.open(path).convert("RGBA")
    except OSError:
        return
    logo.thumbnail((size * K, size * K), Image.Resampling.LANCZOS)
    cv.img.alpha_composite(logo, (int(x * K), int(cy * K - logo.height / 2)))
