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

if TYPE_CHECKING:
    from PIL import Image

COOLDOWN = 90.0  # seconds before the same problem may be announced again
BATTERY_MARGIN = 3  # % above the threshold before a low battery counts as fixed

LINK, BATTERY, THERMAL = "link", "battery", "thermal"
PRIORITY = {LINK: 0, BATTERY: 1, THERMAL: 2}
TITLE = {LINK: "Нет связи", BATTERY: "Низкий заряд", THERMAL: "Температура меняется"}
COLOR = {LINK: (244, 149, 152, 255), BATTERY: (240, 193, 122, 255), THERMAL: (240, 193, 122, 255)}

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


@dataclass(frozen=True)
class Notice:
    kind: str
    title: str
    detail: str
    color: tuple
    body_part: object = None
    value: str = ""


def _problems(rows, low, previous):
    """Current problems as {key: (kind, row)}."""
    found = {}
    for row in rows or ():
        name = row.name or "Трекер"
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
    names = [r.name or "Трекер" for r in rows]
    more = f" · ещё {others}" if others else ""
    if len(rows) == 1:
        row = rows[0]
        value = f"{row.t.battery} %" if kind == BATTERY and row.t.battery is not None else ""
        detail = TITLE[kind] + more
        return Notice(kind, names[0], detail, COLOR[kind], row.t.body_part, value)
    title = f"{TITLE[kind]} · {len(rows)}"
    return Notice(kind, title, ", ".join(names) + more, COLOR[kind])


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
    return Notice(BATTERY, "Голень П", TITLE[BATTERY], COLOR[BATTERY], "lower_leg_r", "16 %")


def render(notice) -> Image.Image:
    """Draw a compact notice: tinted body icon, tracker name, value and the problem."""
    from .panel import COL, Canvas, body_icon_name, font, paste_icon, with_alpha

    cv = Canvas(IMAGE_W, IMAGE_H)
    c = notice.color
    cv.rr(
        (1, 1, IMAGE_W - 1, IMAGE_H - 1),
        16,
        fill=(30, 39, 53, 248),
        bottom=(22, 29, 41, 248),
        outline=with_alpha(c, 90),
    )
    cx, cy = 36, IMAGE_H / 2
    cv.circle(cx, cy, 20, fill=with_alpha(c, 40), outline=with_alpha(c, 110), width=1)
    bp = notice.body_part
    icon = bp if isinstance(bp, str) else body_icon_name(bp) if bp is not None else None
    if not (icon and paste_icon(cv, icon, cx, cy, 22, (255, 235, 203, 255))):
        cv.circle(cx, cy, 5, fill=c)
    x = 70
    f_title, f_val = font(17, "semibold"), font(17, "numeric")
    room = IMAGE_W - x - 18
    vw = cv.tlen(notice.value, f_val) + 10 if notice.value else 0
    title = cv.fit(notice.title, f_title, room - vw)
    cv.text((x, cy - 11), title, f_title, COL["ink"], anchor="lm")
    if notice.value:
        cv.text((x + cv.tlen(title, f_title) + 10, cy - 11), notice.value, f_val, c, anchor="lm")
    cv.text((x, cy + 13), cv.fit(notice.detail, font(13), room), font(13), COL["muted"], anchor="lm")
    return cv.final()
