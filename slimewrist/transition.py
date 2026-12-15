# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Smooth VR-panel transitions, as in the design (the «VR панель · полоса → модули» board).

The panel is a Pillow picture, so motion is made of in-between frames, composed from the
finished old and new pictures (cheap: crops, pastes and one blend per frame):

* the height follows ``cubic-bezier(.2,.8,.2,1)`` over 0.55 s — the header stays, the middle
  opens or closes like the design's ``max-height``, the bottom block (alert line and buttons)
  rides on the panel's lower edge;
* the old picture fades out under the new one (opacity 0.35 s);
* opening the grid: tiles come in as a wave — each one rises 14 px, grows from 85 % and
  fades in, starting ``0.12 + n·0.04`` s after the press (the design's per-tile delay).
"""

from __future__ import annotations

import time

from PIL import Image

HEIGHT_S = 0.55  # max-height .55s cubic-bezier(.2,.8,.2,1)
FADE_S = 0.35  # opacity .35s ease
TILE_S = 0.5  # tile transform .5s
TILE_DELAY, TILE_STEP = 0.12, 0.04
RING_S = 0.6  # stroke-dasharray .6s ease: the ring fills up
RING_R, RING_W, SS = 31, 5, 3  # radius and width (px), supersampling for a smooth arc


def _ring(tile, centre, color, p):
    """``tile`` with its progress ring drawn up to ``p`` (0..1), antialiased."""
    from PIL import ImageDraw

    if p <= 0.002:
        return tile
    cx, cy = centre
    r = RING_R
    box = (int(cx - r - RING_W), int(cy - r - RING_W), int(cx + r + RING_W) + 1, int(cy + r + RING_W) + 1)
    w, h = box[2] - box[0], box[3] - box[1]
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    ox, oy = (cx - box[0]) * SS, (cy - box[1]) * SS
    R = r * SS
    # as ``Canvas.arc``: the box is the ring's outer edge, the width goes inwards
    d.arc(
        (ox - R, oy - R, ox + R, oy + R),
        -90,
        -90 + 360 * p,
        fill=tuple(color[:3]) + (255,),
        width=RING_W * SS,
    )
    out = tile.copy()
    out.alpha_composite(big.resize((w, h), Image.Resampling.LANCZOS), (box[0], box[1]))
    return out


def _bezier(x1, y1, x2, y2):
    def sample(a1, a2, t):
        return ((1 - 3 * a2 + 3 * a1) * t + (3 * a2 - 6 * a1)) * t * t + 3 * a1 * t

    def solve(x):
        lo, hi = 0.0, 1.0
        for _ in range(24):
            mid = (lo + hi) / 2
            if sample(x1, x2, mid) < x:
                lo = mid
            else:
                hi = mid
        return sample(y1, y2, (lo + hi) / 2)

    return lambda x: 0.0 if x <= 0 else 1.0 if x >= 1 else solve(x)


EASE = _bezier(0.2, 0.8, 0.2, 1.0)  # the design's main curve
EASE_CSS = _bezier(0.25, 0.1, 0.25, 1.0)  # CSS «ease», for opacity


def _layer(img, head, split, height):
    """``img`` laid out at ``height``: header on top, the bottom block at the lower edge, the
    middle clipped (closing) or continued with its last background row (opening)."""
    w = img.width
    hb = img.height - split
    out = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    head = min(head, split)
    out.paste(img.crop((0, 0, w, head)), (0, 0))
    avail = max(0, height - hb - head)
    mid_h = split - head
    if mid_h > 0 and avail > 0:
        out.paste(img.crop((0, head, w, head + min(mid_h, avail))), (0, head))
        if avail > mid_h:  # opening: continue the plain background between the blocks
            row = img.crop((0, max(head, split - 3), w, max(head, split - 3) + 1))
            out.paste(row.resize((w, avail - mid_h)), (0, head + mid_h))
    out.paste(img.crop((0, split, w, img.height)), (0, height - hb))
    return out


class Transition:
    """Frames between two finished panel pictures; ``frame(now)`` until ``done``."""

    def __init__(
        self, old, old_split, new, new_split, head, ghost=None, tiles=(), start=None, plain=None, rings=()
    ):
        self.old, self.new = old.convert("RGBA"), new.convert("RGBA")
        self.old_split, self.new_split, self.head = old_split, new_split, head
        self.ghost = ghost.convert("RGBA") if ghost is not None else None
        self.tiles = []  # (box, crop, ring) of the new picture, in wave order
        src = plain.convert("RGBA") if plain is not None else self.new
        ring_of = {tuple(b): (c, col, p) for b, c, col, p in rings}
        for box in tiles:
            x0, y0, x1, y1 = box
            ring = ring_of.get(tuple(box)) if plain is not None else None
            if ring:  # centre relative to the tile
                ring = ((ring[0][0] - x0, ring[0][1] - y0), ring[1], ring[2])
            self.tiles.append(
                (box, src.crop((x0, y0, x1, y1)) if ring else self.new.crop((x0, y0, x1, y1)), ring)
            )
        self.start = time.monotonic() if start is None else start
        last = TILE_DELAY + TILE_STEP * max(0, len(self.tiles) - 1) + max(TILE_S, RING_S) if self.tiles else 0
        self.duration = max(HEIGHT_S, FADE_S, last)
        self.done = False

    def frame(self, now=None):
        t = (time.monotonic() if now is None else now) - self.start
        if t >= self.duration or self.old.width != self.new.width:
            self.done = True
            return self.new
        e = EASE(min(1.0, t / HEIGHT_S))
        h = round(self.old.height + (self.new.height - self.old.height) * e)
        a = EASE_CSS(min(1.0, t / FADE_S))
        old = _layer(self.old, self.head, self.old_split, h)
        new = _layer(self.ghost if self.ghost is not None else self.new, self.head, self.new_split, h)
        out = Image.blend(old, new, a)
        if self.tiles:
            limit = h - (self.new.height - self.new_split)  # tiles stay inside the opening middle
            for n, ((x0, y0, x1, y1), tile, ring) in enumerate(self.tiles):
                p = (t - TILE_DELAY - TILE_STEP * n) / TILE_S
                if p <= 0:
                    continue
                if ring:
                    q = EASE_CSS(min(1.0, (t - TILE_DELAY - TILE_STEP * n) / RING_S))
                    tile = _ring(tile, ring[0], ring[1], ring[2] * q)
                if p >= 1 and y1 <= limit:
                    out.alpha_composite(tile, (x0, y0))
                    continue
                k = EASE(min(1.0, p))
                op = EASE_CSS(min(1.0, (t - TILE_DELAY - TILE_STEP * n) / FADE_S))
                s = 0.85 + 0.15 * k
                tw, th = max(1, round(tile.width * s)), max(1, round(tile.height * s))
                im = tile.resize((tw, th), Image.Resampling.BILINEAR)
                if op < 1:
                    alpha = im.getchannel("A").point(lambda v, op=op: int(v * op))
                    im.putalpha(alpha)
                px = round((x0 + x1) / 2 - tw / 2)
                py = round((y0 + y1) / 2 - th / 2 + 14 * (1 - k))
                if py + th > limit:  # clip at the moving lower edge
                    keep = limit - py
                    if keep <= 0:
                        continue
                    im = im.crop((0, 0, tw, keep))
                out.alpha_composite(im, (px, py))
        return out
