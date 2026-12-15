# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The design's CSS transitions and animations for the Pillow-drawn VR panel.

Three kinds, each as cheap as it can be:

* **Implicit transitions** (CSS ``transition``): the renderer asks ``MOTION.value(key, target,
  dur, curve)`` for every animated property — a pillar's fill, the selected glow, the arrow under
  the picked pillar, a switch knob. When the target changes, the value moves to it over ``dur``;
  while any value moves, the panel is drawn again every frame. A property that was not drawn
  last time appears at once (as a new element in CSS), and tiny changes (live data) snap.
* **Endless animations** (``vrpulse``, ``vrspin``): drawn once; each frame only blends a small
  patch (``PULSES``: the same spot drawn at 45 % opacity) or turns a disc (``SPINS``).
* **The press** (``.vr-btn:active{transform:scale(.97)}``, ``.12s ease``): the pressed button's
  patch shrinks and comes back.
"""

from __future__ import annotations

import math
import time

from PIL import Image, ImageDraw

from .transition import EASE, EASE_CSS

LINEAR = lambda x: max(0.0, min(1.0, x))  # noqa: E731
SNAP = 0.02  # a change smaller than this (in the value's own units) is live data: no animation


def _mix(a, b, k):
    if isinstance(a, tuple):
        return tuple(x + (y - x) * k for x, y in zip(a, b, strict=False))
    return a + (b - a) * k


def _far(a, b, snap):
    if isinstance(a, tuple):
        return any(abs(x - y) > 1.5 for x, y in zip(a, b, strict=False))
    return abs(a - b) > snap


class Motion:
    """Implicit transitions: the drawn value of each property, moving to its target."""

    def __init__(self):
        self.props = {}  # key -> [start value, target, start time, duration, curve, delay]
        self.areas = {}  # key -> (y0, y1): the page rows the property is drawn in
        self.seen = set()
        self.now = time.monotonic()
        self.enabled = True

    def begin(self, now=None):
        """A new drawing starts: properties not drawn in it are forgotten afterwards."""
        self.now = time.monotonic() if now is None else now
        self.seen = set()

    def end(self):
        for key in [k for k in self.props if k not in self.seen]:
            del self.props[key]
            self.areas.pop(key, None)

    def _current(self, p, now):
        start, target, t0, dur, curve, delay = p
        if dur <= 0:
            return target
        k = curve((now - t0 - delay) / dur)
        return _mix(start, target, k)

    def value(self, key, target, dur, curve=EASE_CSS, delay=0.0, snap=SNAP, area=None):
        """The value to draw for ``key`` now; starts a transition when ``target`` changed.
        ``area`` (y0, y1): the rows it is drawn in — only they are redrawn while it moves."""
        self.seen.add(key)
        if area is not None:
            self.areas[key] = area
        now = self.now
        p = self.props.get(key)
        if p is None or not self.enabled:
            self.props[key] = [target, target, now, 0.0, curve, 0.0]
            return target
        if p[1] != target:
            cur = self._current(p, now)
            if _far(cur, target, snap):
                self.props[key] = [cur, target, now, dur, curve, delay]
            else:
                self.props[key] = [target, target, now, 0.0, curve, 0.0]
            p = self.props[key]
        return self._current(p, now)

    def busy(self, now=None):
        """Whether any value is still moving."""
        now = time.monotonic() if now is None else now
        return any(p[3] > 0 and now < p[2] + p[5] + p[3] for p in self.props.values())

    def bands(self, now=None, margin=8, join=48):
        """Strips of rows to redraw for the moving properties, [(y0, y1), …] (close ones joined),
        or None when a moving property has no ``area`` (then the whole page is drawn)."""
        now = time.monotonic() if now is None else now
        ys = []
        for key, p in self.props.items():
            if p[3] > 0 and now < p[2] + p[5] + p[3] + 0.1:
                a = self.areas.get(key)
                if a is None:
                    return None
                ys.append((int(a[0]) - margin, int(a[1]) + margin))
        out: list = []
        for a in sorted(ys):
            if out and a[0] <= out[-1][1] + join:
                out[-1] = (out[-1][0], max(out[-1][1], a[1]))
            else:
                out.append(a)
        return out or None

    def reset(self):
        self.props.clear()


MOTION = Motion()

# Endless animations of the last drawing: (box, period s, low opacity) and (centre, radius, period s)
PULSES: list = []
DIM = False  # set while drawing the faded copy of the pulsing spots (see ``Endless``)
SPINS: list = []


def pulse(box, period, low=0.45):
    """``vrpulse``: opacity 1 → low → 1, ease-in-out over ``period``; drawn by the frame loop."""
    PULSES.append((tuple(int(round(v)) for v in box), period, low))


def spin(cx, cy, r, period=0.9, start=None):
    """``vrspin``: the disc around (cx, cy) turns once per ``period``, linearly, from ``start``."""
    SPINS.append((cx, cy, r, period, start))


def clear_endless():
    PULSES.clear()
    SPINS.clear()


def pulse_level(t, period, low):
    """CSS ``vrpulse`` with ``ease-in-out``: 1 at 0 % and 100 %, ``low`` at 50 %."""
    ph = (t % period) / period
    half = ph * 2 if ph < 0.5 else (1 - ph) * 2  # 0 → 1 → 0
    k = 0.5 - 0.5 * math.cos(math.pi * half)  # ease-in-out
    return 1 - (1 - low) * k


class Endless:
    """Frames of the endless animations over a finished picture (cheap: small patches)."""

    def __init__(self, base, faded_of, pulses, spins, start=None):
        """``faded_of(box)``: that spot of the picture drawn at its faintest (None: no pulse)."""
        self.base = base.convert("RGBA")
        self.pulses = []
        for box, period, low in pulses:
            x0, y0, x1, y1 = box
            if x1 <= x0 or y1 <= y0:
                continue
            full = self.base.crop(box)
            faded = faded_of(box)
            if faded is None or faded.size != full.size:
                continue
            self.pulses.append((box, period, low, full, faded))
        self.spins = []
        for cx, cy, r, period, t0 in spins:
            box = (int(cx - r), int(cy - r), int(cx + r) + 1, int(cy + r) + 1)
            disc = self.base.crop(box)
            mask = Image.new("L", disc.size, 0)
            ImageDraw.Draw(mask).ellipse((0, 0, disc.width - 1, disc.height - 1), fill=255)
            self.spins.append((box, period, disc, mask, t0))
        self.start = time.monotonic() if start is None else start

    def __bool__(self):
        return bool(self.pulses or self.spins)

    def frame(self, now=None):
        t = (time.monotonic() if now is None else now) - self.start
        out = self.base.copy()
        for box, period, low, full, faded in self.pulses:
            level = pulse_level(t, period, low)
            # the patch at opacity ``level`` = mix of the full drawing and the drawing at ``low``
            k = 0.0 if low >= 1 else (1 - level) / (1 - low)
            out.paste(Image.blend(full, faded, k), box[:2])
        for box, period, disc, mask, t0 in self.spins:
            ts = t if t0 is None else (t + self.start - t0)
            angle = -360.0 * ((ts % period) / period)  # clockwise, as CSS rotate()
            turned = disc.rotate(angle, resample=Image.Resampling.BICUBIC)
            out.paste(turned, box[:2], mask)
        return out


PRESS_IN, PRESS_OUT, PRESS_SCALE = 0.12, 0.12, 0.97


COLOR_S = 0.2  # .vr-btn background .2s ease


def press_frame(img, box, t, before=None):
    """``.vr-btn:active``: the button at ``box`` shrinks to 97 % and comes back (.12s ease);
    its new colour comes in over .2s from ``before`` (the button as it was)."""
    if t <= 0 or t >= max(PRESS_IN + PRESS_OUT, COLOR_S):
        return img
    k = EASE_CSS(t / PRESS_IN) if t < PRESS_IN else 1 - EASE_CSS((t - PRESS_IN) / PRESS_OUT)
    s = 1 - (1 - PRESS_SCALE) * k
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.width, x1), min(img.height, y1)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return img
    out = img.copy()
    patch = img.crop((x0, y0, x1, y1))
    if before is not None and before.size == patch.size and t < COLOR_S:
        patch = Image.blend(before.convert("RGBA"), patch, EASE_CSS(t / COLOR_S))
        if t >= PRESS_IN + PRESS_OUT:
            out.paste(patch, (x0, y0))
            return out
    # what lies around the button fills the ring the shrunk button leaves (cards are plain there)
    ring = [
        img.getpixel((min(img.width - 1, x1), (y0 + y1) // 2)),
        img.getpixel((max(0, x0 - 1), (y0 + y1) // 2)),
    ]
    back = tuple(sum(c[i] for c in ring) // len(ring) for i in range(4))
    out.paste(Image.new("RGBA", patch.size, back), (x0, y0))
    w, h = max(1, round(patch.width * s)), max(1, round(patch.height * s))
    small = patch.resize((w, h), Image.Resampling.BILINEAR)
    out.alpha_composite(small, (x0 + (patch.width - w) // 2, y0 + (patch.height - h) // 2))
    return out


__all__ = ["EASE", "EASE_CSS", "LINEAR", "MOTION", "Endless", "press_frame", "pulse", "spin"]
