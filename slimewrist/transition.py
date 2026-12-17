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
  fades in, starting ``0.12 + n·0.04`` s after the press (the design's per-tile delay);
  history and summary rows do the same with their own delays (``wave``);
* opening and closing the grid: the header's pillars leave upwards (−10 px, 96 %, fading)
  while «Все трекеры» rises 10 px into place, and back (``header``).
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


CAPS_UP, CAPS_SCALE, TITLE_DOWN = -10, 0.96, 10  # hidden states of the pillars and of the title


def _feather(size, edge=6):
    """A mask that fades the last ``edge`` px of a crop, so a moved crop has no visible seam."""
    from PIL import ImageDraw, ImageFilter

    w, h = size
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).rectangle((edge, edge, w - 1 - edge, h - 1 - edge), fill=255)
    return m.filter(ImageFilter.GaussianBlur(edge / 2))


def _put(out, crop, mask, xy, op, dy, s):
    """``crop`` at ``xy`` with opacity ``op``, moved ``dy`` px and scaled ``s`` about its centre."""
    if op <= 0.004:
        return
    w, h = crop.size
    im, mk = crop, mask
    if abs(s - 1) > 0.002:
        tw, th = max(1, round(w * s)), max(1, round(h * s))
        im, mk = (
            crop.resize((tw, th), Image.Resampling.BILINEAR),
            mask.resize((tw, th), Image.Resampling.BILINEAR),
        )
    if op < 1:
        mk = mk.point(lambda v, op=op: int(v * op))
    x = round(xy[0] + (w - im.width) / 2)
    y = round(xy[1] + (h - im.height) / 2 + dy)
    out.paste(im, (x, y), mk)


def _layer2(img, img_head, head, split, height):
    """As ``_layer``, for a header that changes height: the picture's own header (``img_head``
    tall) is cut at the moving line ``head``, and the rest hangs below that line."""
    w = img.width
    hb = img.height - split
    out = Image.new("RGBA", (w, height), (0, 0, 0, 0))
    img_head = min(img_head, split)
    top = max(0, min(img_head, head))
    if top:
        out.paste(img.crop((0, 0, w, top)), (0, 0))
    avail = max(0, height - hb - head)
    mid_h = split - img_head
    if mid_h > 0 and avail > 0:
        out.paste(img.crop((0, img_head, w, img_head + min(mid_h, avail))), (0, head))
        if avail > mid_h:
            row = img.crop((0, max(img_head, split - 3), w, max(img_head, split - 3) + 1))
            out.paste(row.resize((w, avail - mid_h)), (0, head + mid_h))
    out.paste(img.crop((0, split, w, img.height)), (0, height - hb))
    return out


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


QUICK_S = 0.16  # s: texts that change in place cross-fade this fast
QUICK_BOTTOM = 12 + 76  # px: the bottom row of controls (its pad and height) from the lower edge


class Transition:
    """Frames between two finished panel pictures; ``frame(now)`` until ``done``."""

    def __init__(
        self,
        old,
        old_split,
        new,
        new_split,
        head,
        ghost=None,
        tiles=(),
        start=None,
        plain=None,
        rings=(),
        header=None,
        wave=(),
        swap=None,
    ):
        self.old, self.new = old.convert("RGBA"), new.convert("RGBA")
        self.old_split, self.new_split = old_split, new_split
        # the header's lower line in the old and the new picture (they differ when the grid opens
        # under the slim header): it moves with the same curve as the height
        self.old_head, self.new_head = head if isinstance(head, tuple) else (head, head)
        self.head = self.new_head
        self.ghost = ghost.convert("RGBA") if ghost is not None else None
        self.tiles = []  # (box, crop, ring) of the new picture, in wave order
        src = plain.convert("RGBA") if plain is not None else self.new
        ring_of = {tuple(b): (c, col, p) for b, c, col, p in rings}
        for box in tiles:
            x0, y0, x1, y1 = box
            ring = ring_of.get(tuple(box)) if plain is not None else None
            if ring:  # centre relative to the tile
                ring = ((ring[0][0] - x0, ring[0][1] - y0), ring[1], ring[2])
            n = len(self.tiles)
            self.tiles.append(
                (
                    box,
                    src.crop((x0, y0, x1, y1)) if ring else self.new.crop((x0, y0, x1, y1)),
                    ring,
                    TILE_DELAY + TILE_STEP * n,
                    14,
                    0.85,
                )
            )
        for box, delay, dy, s0 in wave:  # rows of a page that come in one after another
            x0, y0, x1, y1 = box
            self.tiles.append(((x0, y0, x1, y1), self.new.crop((x0, y0, x1, y1)), None, delay, dy, s0))
        self.header = None
        if header is not None:  # (picture without the pillars/title, their box, opening?)
            bg, box, opening = header
            box = tuple(int(v) for v in box)
            if box[2] > box[0] and box[3] > box[1]:
                old_c, new_c = self.old.crop(box), self.new.crop(box)
                caps, title = (old_c, new_c) if opening else (new_c, old_c)
                self.header = (bg.convert("RGBA").crop(box), box, caps, title, opening, _feather(old_c.size))
        # «Свернуть»: the panel gives way to the pill (or back) — the design's panel hide
        # (opacity, scale .92, 12 px up) and pill show (opacity, scale .9 → 1); ``swap`` = "to_pill"
        # or "from_pill". Both sit centred: the overlay is placed by its centre.
        self.swap = swap
        self.start = time.monotonic() if start is None else start
        last = max((d + max(TILE_S, RING_S) for _b, _c, _r, d, _dy, _s in self.tiles), default=0)
        self.duration = max(HEIGHT_S, FADE_S, last)
        self.done = False

    def frame(self, now=None):
        t = (time.monotonic() if now is None else now) - self.start
        if t >= self.duration or self.old.width != self.new.width:
            self.done = True
            return self.new
        if self.swap:
            return self._swap(t)
        e = EASE(min(1.0, t / HEIGHT_S))
        h = round(self.old.height + (self.new.height - self.old.height) * e)
        a = EASE_CSS(min(1.0, t / FADE_S))
        if self.old_head == self.new_head:
            old = _layer(self.old, self.head, self.old_split, h)
            new = _layer(self.ghost if self.ghost is not None else self.new, self.head, self.new_split, h)
            shift = 0
        else:
            hl = round(self.old_head + (self.new_head - self.old_head) * e)
            old = _layer2(self.old, self.old_head, hl, self.old_split, h)
            src = self.ghost if self.ghost is not None else self.new
            new = _layer2(src, self.new_head, hl, self.new_split, h)
            shift = hl - self.new_head  # the new page's body sits this much lower for now
        out = Image.blend(old, new, a)
        if self.old_head != self.new_head:
            # Text that changes in place (the header, «Все трекеры» ↔ «Свернуть») swaps quickly:
            # a slow cross-fade would show both texts over each other for a third of a second.
            q = EASE_CSS(max(0.0, min(1.0, (t - 0.03) / QUICK_S)))
            if 0 < q < 1:
                for y0, y1 in ((0, hl), (h - QUICK_BOTTOM, h)):
                    if y1 > y0:
                        box = (0, y0, out.width, y1)
                        out.paste(Image.blend(old.crop(box), new.crop(box), q), box[:2])
            elif q >= 1:
                for y0, y1 in ((0, hl), (h - QUICK_BOTTOM, h)):
                    if y1 > y0:
                        box = (0, y0, out.width, y1)
                        out.paste(new.crop(box), box[:2])
        if self.header is not None:
            self._header(out, t)
        if self.tiles:
            limit = h - (self.new.height - self.new_split)  # tiles stay inside the opening middle
            for (x0, y0, x1, y1), tile, ring, delay, dy, s0 in self.tiles:
                p = (t - delay) / TILE_S
                if p <= 0:
                    continue
                if ring:
                    q = EASE_CSS(min(1.0, (t - delay) / RING_S))
                    tile = _ring(tile, ring[0], ring[1], ring[2] * q)
                if p >= 1 and y1 + shift <= limit:
                    out.alpha_composite(tile, (x0, y0 + shift))
                    continue
                k = EASE(min(1.0, p))
                op = EASE_CSS(min(1.0, (t - delay) / FADE_S))
                s = s0 + (1 - s0) * k
                tw, th = max(1, round(tile.width * s)), max(1, round(tile.height * s))
                im = tile.resize((tw, th), Image.Resampling.BILINEAR)
                if op < 1:
                    alpha = im.getchannel("A").point(lambda v, op=op: int(v * op))
                    im.putalpha(alpha)
                px = round((x0 + x1) / 2 - tw / 2)
                py = round((y0 + y1) / 2 - th / 2 + dy * (1 - k)) + shift
                if py + th > limit:  # clip at the moving lower edge
                    keep = limit - py
                    if keep <= 0:
                        continue
                    im = im.crop((0, 0, tw, keep))
                out.alpha_composite(im, (px, py))
        return out

    def _header(self, out, t):
        """The pillars and «Все трекеры» trade places, each with the design's own transition:
        pillars — opacity .35s ease, transform .45s; title — opacity .35s ease after .1s,
        transform .45s after .05s (the same delays in both directions, as CSS does)."""
        bg, box, caps, title, opening, mask = self.header
        out.paste(bg, box[:2])

        def go(delay, dur, curve):
            return curve(max(0.0, min(1.0, (t - delay) / dur)))

        # how far each one is towards hidden (1) — opening hides the pillars, closing the title
        cap_o, cap_m = go(0, 0.35, EASE_CSS), go(0, 0.45, EASE)
        tit_o, tit_m = go(0.1, 0.35, EASE_CSS), go(0.05, 0.45, EASE)
        if not opening:
            cap_o, cap_m = 1 - cap_o, 1 - cap_m
        else:
            tit_o, tit_m = 1 - tit_o, 1 - tit_m
        _put(out, caps, mask, box[:2], 1 - cap_o, CAPS_UP * cap_m, 1 - (1 - CAPS_SCALE) * cap_m)
        _put(out, title, mask, box[:2], 1 - tit_o, TITLE_DOWN * tit_m, 1)

    def _swap(self, t):
        w, h = self.new.width, max(self.old.height, self.new.height)
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        fade, move = EASE_CSS(min(1.0, t / FADE_S)), EASE(min(1.0, t / 0.45))
        panel, pill = (self.old, self.new) if self.swap == "to_pill" else (self.new, self.old)
        gone = (fade, move) if self.swap == "to_pill" else (1 - fade, 1 - move)  # how hidden the panel is
        for img, op, s, dy in (
            (panel, 1 - gone[0], 1 - 0.08 * gone[1], -12 * gone[1]),
            (pill, gone[0], 0.9 + 0.1 * gone[1], 0.0),
        ):
            if op <= 0.004:
                continue
            tw, th = max(1, round(img.width * s)), max(1, round(img.height * s))
            im = img.resize((tw, th), Image.Resampling.BILINEAR) if (tw, th) != img.size else img.copy()
            if op < 1:
                im.putalpha(im.getchannel("A").point(lambda v, op=op: int(v * op)))
            # bottom-aligned: the panel keeps its bottom edge in VR, so the pill is born where it
            # will stay (centred, it showed up mid-panel and then jumped down to the bottom)
            out.alpha_composite(im, ((w - tw) // 2, round(h - th - (img.height - th) / 2 + dy)))
        return out
