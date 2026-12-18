# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Head-locked VR notifications: which problems to announce and how a notice looks.

Kept apart from the OpenVR code so the rules can be tested without SteamVR.

Rules:
  * only a *new* problem is announced, never every telemetry tick;
  * low battery has a small hysteresis, so a charge hovering around the threshold
    does not announce itself again and again;
  * the same tracker and problem is not announced twice within ``COOLDOWN`` seconds
    (a flapping connection stays quiet);
  * problems that appear together are grouped into one notice instead of the
    later ones being lost.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .i18n import tr

if TYPE_CHECKING:
    from PIL import Image

COOLDOWN = 90.0  # seconds before the same problem may be announced again
BATTERY_MARGIN = 3  # % above the threshold before a low battery counts as fixed

LINK, BATTERY, THERMAL, BREAK, RESET = "link", "battery", "thermal", "break", "reset"
PRIORITY = {LINK: 0, BATTERY: 1, THERMAL: 2, BREAK: 3, RESET: 4}
TITLE = {
    LINK: tr("Нет связи"),
    BATTERY: tr("Низкий заряд"),
    THERMAL: tr("Температура меняется"),
    BREAK: tr("Перерыв"),
    RESET: tr("Сброс"),
}
HINT = {LINK: tr("проверьте питание"), BATTERY: "", THERMAL: tr("подождите")}
# the same colours as the PC window: not connected is grey, a low charge is a problem (red),
# a changing temperature means wait (amber); the colour sits on the icon and the status only
COLOR = {
    LINK: (180, 189, 202, 255),
    BATTERY: (244, 149, 152, 255),
    THERMAL: (240, 193, 122, 255),
    BREAK: (113, 200, 242, 255),
    RESET: (113, 200, 242, 255),
}
ICON = {
    LINK: "ui_help_wifi",
    BATTERY: None,
    THERMAL: "ui_help_thermo",
    BREAK: "ui_help_clock",
    RESET: "ui_refresh",
}  # None: a drawn battery

# placement: (x, y) in metres relative to the headset, about one metre ahead
POSITIONS = {
    "top_left": (-0.30, 0.20),
    "top": (0.0, 0.24),
    "top_right": (0.30, 0.20),
    "bottom_left": (-0.30, -0.30),
    "bottom": (0.0, -0.34),
    "bottom_right": (0.30, -0.30),
}
SIZES = {"s": 0.26, "m": 0.32, "l": 0.40}  # overlay width in metres
IMAGE_W, IMAGE_H = 440, 68
SHOW_S = 6.0  # the design's notice lives 6 s (``ntin``/``ntbar``)


def bar_left(t, total=SHOW_S):
    """``ntbar``: the time bar is full until 5 %, then shrinks linearly to nothing at 92 %."""
    a, b = 0.05 * total, 0.92 * total
    return 1.0 if t <= a else 0.0 if t >= b else 1 - (t - a) / (b - a)


def with_bar(card, color, left):
    """The notice with its time bar: 3 px at the bottom (6 px up, 14 px in), the notice's colour
    over a faint track, shrinking from the right as time runs out."""
    from PIL import ImageDraw

    s = card.width / IMAGE_W  # the card is supersampled
    from PIL import Image

    out = card.copy()
    layer = Image.new("RGBA", card.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, x1 = 14 * s, (IMAGE_W - 14) * s
    y1 = (IMAGE_H - 6) * s
    y0 = y1 - 3 * s
    d.rounded_rectangle((x0, y0, x1, y1), radius=1.5 * s, fill=(255, 255, 255, 15))
    if left > 0.002:
        d.rounded_rectangle(
            (x0, y0, x0 + max(3 * s, (x1 - x0) * left), y1), radius=1.5 * s, fill=tuple(color[:3]) + (255,)
        )
    out.alpha_composite(layer)
    return out


@dataclass(frozen=True)
class Notice:
    kind: str
    title: str
    detail: str
    color: tuple
    body_part: object = None
    value: str = ""
    parts: tuple = ()  # body parts of a grouped notice (their icons overlap at the left)


def _problems(rows, low, previous):
    """Current problems as {key: (kind, row)}."""
    found = {}
    for row in rows or ():
        name = row.name or tr("Трекер")
        battery = row.t.battery
        if row.state == "нет связи":
            found[f"{LINK}:{name}"] = (LINK, row)
        elif battery is not None and (
            battery <= low or (f"{BATTERY}:{name}" in previous and battery <= low + BATTERY_MARGIN)
        ):
            found[f"{BATTERY}:{name}"] = (BATTERY, row)
        elif getattr(row, "thermal_phase", "") == "adjusting":
            found[f"{THERMAL}:{name}"] = (THERMAL, row)
    return found


def _notice(kind, rows, others):
    """One tracker: its name, then «status · hint» (the charge for a low battery).
    Several: «2 трекера», then «status · their names»."""
    from .looks import trackers_count

    names = [r.name or tr("Трекер") for r in rows]
    more = tr(" · ещё {n}", n=others) if others else ""
    if len(rows) == 1:
        row = rows[0]
        value = f"{row.t.battery} %" if kind == BATTERY and row.t.battery is not None else ""
        detail = (value or HINT[kind]) + more
        return Notice(kind, names[0], detail, COLOR[kind], row.t.body_part, value)
    title = trackers_count(len(rows))
    parts = tuple(r.t.body_part for r in rows[:3])
    return Notice(kind, title, ", ".join(names) + more, COLOR[kind], None, "", parts)


class Notices:
    def __init__(self):
        self.active = set()  # problems present on the last update
        self.shown = {}  # key -> time it was last announced

    def update(self, rows, low, now):
        """Return a Notice for problems that just appeared, or None."""
        problems = _problems(rows, low, self.active)
        fresh = [
            k for k in problems if k not in self.active and now - self.shown.get(k, -COOLDOWN) >= COOLDOWN
        ]
        self.active = set(problems)
        if not fresh:
            return None
        for k in fresh:
            self.shown[k] = now
        kind = min((problems[k][0] for k in fresh), key=PRIORITY.get)
        main = [problems[k][1] for k in fresh if problems[k][0] == kind]
        return _notice(kind, main, len(fresh) - len(main))


def sample():
    """Notice used by the «Показать пример» button."""
    return Notice(BATTERY, tr("Голень П"), "16 %", COLOR[BATTERY], "lower_leg_r", "16 %")


SMOOTH = 4  # extra supersampling for the thin card and avatar rings: no stair-steps in VR


def _smooth(cv, box, draw) -> None:
    """Draw thin outlines at SMOOTH× the canvas size and scale down: PIL draws them without
    anti-aliasing, and a 1 px ring turns into visible steps on a texture seen up close."""
    from PIL import Image as _Image
    from PIL import ImageDraw

    from .panel import K

    x0, y0, x1, y1 = (round(v * K) for v in box)
    w, h = x1 - x0, y1 - y0
    big = _Image.new("RGBA", (w * SMOOTH, h * SMOOTH), (0, 0, 0, 0))
    draw(ImageDraw.Draw(big), K * SMOOTH)
    cv.img.alpha_composite(big.resize((w, h), _Image.Resampling.LANCZOS), (x0, y0))


def render(notice) -> Image.Image:
    """Draw a notice like the PC window's cards: a dark card with a thin neutral line, the
    tracker's body icon in a neutral circle, its name, then a coloured icon and status
    and a muted hint. Colour only on the icon and the status word."""
    from .panel import COL, Canvas, body_icon_name, font, paste_icon

    cv = Canvas(IMAGE_W, IMAGE_H)
    c = notice.color
    # the card: a clear margin round it, so the texture edge never cuts the outline
    _smooth(
        cv,
        (0, 0, IMAGE_W, IMAGE_H),
        lambda d, s: d.rounded_rectangle(
            (2 * s, 2 * s, (IMAGE_W - 2) * s, (IMAGE_H - 2) * s),
            radius=12 * s,
            fill=(25, 33, 45, 250),
            # a hairline only a little lighter than the card: a 30-alpha white line read as a
            # white frame in the headset, outside the panel's look
            outline=(255, 255, 255, 12),
            width=s,
        ),
    )
    cy = IMAGE_H / 2

    def avatar(cx, bp, r=20, ring=None):
        g = r + 3

        def disc(d, s):
            if ring:  # a gap where avatars overlap
                d.ellipse((s, s, (2 * g - 1) * s, (2 * g - 1) * s), fill=(25, 33, 45, 255))
            o = g - r
            d.ellipse(
                (o * s, o * s, (2 * g - o) * s, (2 * g - o) * s),
                fill=(34, 44, 58, 255),
                outline=(255, 255, 255, 30),
                width=s,
            )

        _smooth(cv, (cx - g, cy - g, cx + g, cy + g), disc)
        icon = bp if isinstance(bp, str) else body_icon_name(bp) if bp is not None else None
        if not (icon and paste_icon(cv, icon, cx, cy, r * 1.05, COL["muted"])):
            cv.circle(cx, cy, 4, fill=COL["muted"])

    parts = notice.parts or (notice.body_part,)
    if len(parts) > 1:  # several trackers: their icons overlap, the first in front
        r, step = 17, 22
        xs = [24 + 17 + i * step for i in range(len(parts))]
        for i in reversed(range(len(parts))):
            avatar(xs[i], parts[i], r, ring=True)
        x = xs[-1] + r + 14
    else:
        avatar(36, parts[0])
        x = 70
    room = IMAGE_W - x - 18
    f_title, f_status, f_hint = font(17, "semibold"), font(13, "semibold"), font(13)
    cv.text((x, cy - 11), cv.fit(notice.title, f_title, room), f_title, COL["ink"], anchor="lm")
    # status line: icon, the problem in its colour, then the hint in grey
    sy = cy + 13
    icon = ICON.get(notice.kind)
    if icon is None:  # a small battery with a sliver of charge
        bx, by = x - 1, sy - 7

        def battery(d, s):
            d.rounded_rectangle(
                (1 * s, 2 * s, 16 * s, 12 * s), radius=2.5 * s, outline=c, width=round(1.4 * s)
            )
            d.rounded_rectangle((16.8 * s, 5 * s, 18.4 * s, 9 * s), radius=0.8 * s, fill=c)
            d.rounded_rectangle((3.4 * s, 4.4 * s, 6 * s, 9.6 * s), radius=0.8 * s, fill=c)

        _smooth(cv, (bx, by, bx + 20, by + 14), battery)
        iw = 24
    else:
        paste_icon(cv, icon, x + 7, sy, 14, c)
        iw = 21
    status = TITLE.get(notice.kind, "")
    cv.text((x + iw, sy), status, f_status, c, anchor="lm")
    hx = x + iw + cv.tlen(status, f_status)
    if notice.detail:
        rest = cv.fit(" · " + notice.detail, f_hint, IMAGE_W - 18 - hx)
        cv.text((hx, sy), rest, f_hint, COL["muted"], anchor="lm")
    # the full supersampled image: twice the pixels on the same overlay width, sharper in VR
    return cv.img.copy()
