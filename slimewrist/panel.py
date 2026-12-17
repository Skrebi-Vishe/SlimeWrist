# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Shared drawing helpers for the wrist panel and VR notices (Pillow).

Everything is drawn at K× size and scaled down, so circles and rounded corners
stay smooth. Coordinates passed to ``Canvas`` are in final-image pixels.
"""

from __future__ import annotations

import os
import re
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import theme
from .i18n import lang

Color = tuple[int, ...]  # RGB or RGBA
Box = tuple[int, int, int, int]  # x0, y0, x1, y1

K = 2  # supersampling factor

COL = {
    "top": theme.rgba(theme.BG)[:3],
    "bottom": theme.rgba(theme.BG_BOTTOM)[:3],
    "edge": theme.rgba(theme.BORDER),
    "tile": theme.rgba(theme.SURFACE),
    "tile_bottom": theme.rgba(theme.SURFACE_BOTTOM),
    "tile_edge": (255, 255, 255, 20),
    "ink": theme.rgba(theme.WHITE),
    "muted": theme.rgba(theme.SECONDARY),
    "faint": theme.rgba(theme.MUTED),
    "accent": theme.rgba(theme.ACCENT),
    "green": theme.rgba(theme.GREEN),
    "amber": theme.rgba(theme.AMBER),
    "red": theme.rgba(theme.RED),
    "blue": theme.rgba(theme.BLUE),
    "control": theme.rgba(theme.CONTROL),
    "selected": theme.rgba(theme.NAV_ACTIVE),
    "hover": theme.rgba(theme.CONTROL_HOVER),
    "pressed": theme.rgba(theme.HOVER),
}

_FONT_CACHE: dict = {}
# The design's fonts, shipped with the app (assets/fonts, SIL OFL): Inter for text, JetBrains Mono
# for numbers; Windows fonts after them only in case the files are missing
_FONT_FILES = {
    "regular": [
        "Inter-Regular.otf",
        "segoeui.ttf",
        "arial.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ],
    "numeric": ["JetBrainsMono-Bold.ttf", "consola.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"],
    "semibold": ["Inter-SemiBold.otf", "seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "bold": ["Inter-Bold.otf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}
# Japanese and Chinese: Segoe UI has no such letters, so their Windows UI fonts are used whole
# (Noto CJK where there is no Windows, for checks)
_CJK_FILES = {
    "ja": {
        "regular": ["YuGothM.ttc", "meiryo.ttc", "msgothic.ttc", "NotoSansCJK-Regular.ttc"],
        "semibold": ["YuGothB.ttc", "meiryob.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc"],
        "bold": ["YuGothB.ttc", "meiryob.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc"],
    },
    "zh-Hans": {
        "regular": ["msyh.ttc", "simhei.ttf", "NotoSansCJK-Regular.ttc"],
        "semibold": ["msyhbd.ttc", "msyh.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc"],
        "bold": ["msyhbd.ttc", "msyh.ttc", "NotoSansCJK-Bold.ttc", "NotoSansCJK-Regular.ttc"],
    },
}
_FONT_DIRS = [
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts"),
    os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/truetype/liberation",
    "/usr/share/fonts/TTF",
    "/usr/share/fonts/opentype/noto",
    "/Library/Fonts",
]


def font(size: float, weight: str | bool = "regular", for_lang: str | None = None) -> ImageFont.FreeTypeFont:
    """size is in final-image points (multiplied by K inside). ``for_lang``: a font that has that
    language's letters (a language's own name in the language list), else the interface's."""
    if weight is True:
        weight = "semibold"
    elif weight is False:
        weight = "regular"
    code = for_lang or lang()
    k = (size, weight, code)
    if k in _FONT_CACHE:
        return _FONT_CACHE[k]
    f = None
    cjk = _CJK_FILES.get(code, {})
    # numbers are sometimes followed by words («5° вниз»): Consolas has no CJK letters
    files = cjk.get("regular" if weight == "numeric" else weight, []) + _FONT_FILES[weight]
    for name in files:
        for d in _FONT_DIRS:
            p = os.path.join(d, name)
            if os.path.exists(p):
                f = ImageFont.truetype(p, int(size * K))
                break
        if f:
            break
    _FONT_CACHE[k] = f or ImageFont.load_default()
    return _FONT_CACHE[k]


@lru_cache(maxsize=48)
def gradient_tile(w, h, r, top, bottom, outline, width):
    """Small immutable material masks, reused across cards/settings/VR frames."""
    gradient = Image.new("RGBA", (1, h))
    gradient.putdata(
        [tuple(round(a + (b - a) * y / max(1, h - 1)) for a, b in zip(top, bottom)) for y in range(h)]
    )
    gradient = gradient.resize((w, h))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, fill=255)
    layer = Image.new("RGBA", (w, h))
    layer.paste(gradient, (0, 0), mask)
    if outline:
        ImageDraw.Draw(layer).rounded_rectangle((0, 0, w - 1, h - 1), radius=r, outline=outline, width=width)
    return layer


class Canvas:
    """Drawing in «logical» pixels (as in the final image), with translucency."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))

    def _draw(self, box, fn):
        """Draw fn(d, ox, oy) on a small layer the size of box (×K pixels) and composite it.
        A full-panel layer per element is what used to be slow."""
        x0, y0, x1, y1 = (int(box[0]) - 4, int(box[1]) - 4, int(box[2]) + 5, int(box[3]) + 5)
        W_, H_ = self.img.size
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W_, x1), min(H_, y1)
        if x1 <= x0 or y1 <= y0:
            return
        lay = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        fn(ImageDraw.Draw(lay), x0, y0)
        self.img.alpha_composite(lay, (x0, y0))

    @staticmethod
    def _b(box):
        return tuple(v * K for v in box)

    def rr(self, box, r, fill=None, outline=None, width=1, bottom=None):
        if bottom is not None and fill is not None:
            x0, y0, x1, y1 = map(lambda v: round(v * K), box)
            if x1 > x0 and y1 > y0:
                layer = gradient_tile(
                    x1 - x0,
                    y1 - y0,
                    round(r * K),
                    tuple(fill),
                    tuple(bottom),
                    tuple(outline) if outline else None,
                    round(width * K),
                )
                self.img.alpha_composite(layer, (x0, y0))
            return
        b = self._b(box)
        self._draw(
            b,
            lambda d, ox, oy: d.rounded_rectangle(
                (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy),
                radius=r * K,
                fill=fill,
                outline=outline,
                width=int(width * K),
            ),
        )

    def glow(self, box, r, color, blur):
        """Soft light around a rounded box, like CSS «box-shadow: 0 0 <blur>px color».

        Drawn only outside the box, as in a browser; the colour's alpha sets the strength.
        """
        pad = blur * 1.5  # the blur fades out well within this margin
        x0, y0 = round((box[0] - pad) * K), round((box[1] - pad) * K)
        w, h = round((box[2] - box[0] + 2 * pad) * K), round((box[3] - box[1] + 2 * pad) * K)
        shape = (round(pad * K), round(pad * K), w - round(pad * K) - 1, h - round(pad * K) - 1)
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(shape, radius=r * K, fill=255)
        soft = mask.filter(ImageFilter.GaussianBlur(blur / 2 * K))  # CSS blur radius = 2 sigma
        soft = ImageChops.multiply(soft, ImageChops.invert(mask))  # nothing under the box itself
        alpha = soft.point(lambda v: v * color[3] // 255)
        layer = Image.new("RGBA", (w, h), tuple(color[:3]) + (0,))
        layer.putalpha(alpha)
        cx, cy = max(0, -x0), max(0, -y0)  # keep the layer inside the image
        self.img.alpha_composite(layer, (x0 + cx, y0 + cy), (cx, cy))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1):
        b = self._b((cx - r, cy - r, cx + r, cy + r))
        self._draw(
            b,
            lambda d, ox, oy: d.ellipse(
                (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), fill=fill, outline=outline, width=int(width * K)
            ),
        )

    def arc(self, cx, cy, r, a0, a1, fill, width):
        b = self._b((cx - r, cy - r, cx + r, cy + r))
        self._draw(
            b,
            lambda d, ox, oy: d.arc(
                (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), a0, a1, fill=fill, width=int(width * K)
            ),
        )

    def line(self, pts, fill, width):
        P = [(x * K, y * K) for x, y in pts]
        rr = width * K / 2
        box = (
            min(p[0] for p in P) - rr,
            min(p[1] for p in P) - rr,
            max(p[0] for p in P) + rr,
            max(p[1] for p in P) + rr,
        )

        def fn(d, ox, oy):
            Q = [(x - ox, y - oy) for x, y in P]
            d.line(Q, fill=fill, width=int(width * K), joint="curve")
            for x, y in (Q[0], Q[-1]):  # round line caps
                d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=fill)

        self._draw(box, fn)

    def poly(self, pts, fill):
        P = [(x * K, y * K) for x, y in pts]
        box = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
        self._draw(box, lambda d, ox, oy: d.polygon([(x - ox, y - oy) for x, y in P], fill=fill))

    def text(self, xy, s, f, fill, anchor="la"):
        x, y = xy[0] * K, xy[1] * K
        s = _safe(s, f)
        bb = ImageDraw.Draw(self.img).textbbox((x, y), s, font=f, anchor=anchor)
        self._draw(bb, lambda d, ox, oy: d.text((x - ox, y - oy), s, font=f, fill=fill, anchor=anchor))

    def tlen(self, s, f):
        return ImageDraw.Draw(self.img).textlength(_safe(s, f), font=f) / K

    def fit(self, s, f, maxw):
        if self.tlen(s, f) <= maxw:
            return s
        while s and self.tlen(s + "…", f) > maxw:
            s = s[:-1]
        return s + "…"

    def wrap(self, s, f, maxw):
        """Lines by words; a no-break space keeps a number with its word. A word wider than the
        line (Japanese and Chinese have no spaces) is broken between characters."""
        lines, cur = [], ""
        for w in (x for x in re.split(r"[ \t\r\n]+", s) if x):
            t = (cur + " " + w).strip()
            if self.tlen(t, f) <= maxw:
                cur = t
                continue
            if cur:
                lines.append(cur)
            cur = ""
            for ch in w if self.tlen(w, f) > maxw else [w]:
                if cur and self.tlen(cur + ch, f) > maxw:
                    lines.append(cur)
                    cur = ""
                cur += ch
        if cur:
            lines.append(cur)
        return lines

    def final(self):
        return self.img.resize((self.w, self.h), Image.Resampling.LANCZOS)


def _safe(s, f):
    """JetBrains Mono has no thin spaces (``\u2009``, ``\u202f``): a plain no-break space there."""
    if ("\u202f" in s or "\u2009" in s) and "JetBrainsMono" in str(getattr(f, "path", "")):
        return s.replace("\u202f", "\u00a0").replace("\u2009", "\u00a0")
    return s


class _BandImage:
    """The part of a page image that a ``BandCanvas`` really keeps (rows ``oy`` and below)."""

    def __init__(self, full_size, oy, img):
        self.size, self.oy, self.img = full_size, oy, img
        self.width, self.height = full_size

    def _clip(self, im, x, y):
        y -= self.oy
        left, top = max(0, -x), max(0, -y)
        right, bottom = min(im.width, self.img.width - x), min(im.height, self.img.height - y)
        if right <= left or bottom <= top:
            return None
        return (left, top, right, bottom), (x + left, y + top)

    def alpha_composite(self, im, dest=(0, 0), source=(0, 0)):
        if source != (0, 0):
            im = im.crop((source[0], source[1], im.width, im.height))
        c = self._clip(im, int(dest[0]), int(dest[1]))
        if c:
            self.img.alpha_composite(im.crop(c[0]), c[1])

    def paste(self, im, box=(0, 0), mask=None):
        c = self._clip(im, int(box[0]), int(box[1]))
        if c:
            self.img.paste(im.crop(c[0]), c[1], mask.crop(c[0]) if mask is not None else None)


class BandCanvas(Canvas):
    """A page drawn only between rows ``y0`` and ``y1`` (logical px): everything else is skipped.

    An animation that moves a bar or an arrow redraws just that strip — the rest of the page
    is the same — at a fraction of the cost. ``final()`` returns the strip."""

    _scratch = Image.new("RGBA", (1, 1))

    def __init__(self, w, h, y0, y1):
        self.w, self.h = w, h
        self.y0, self.y1 = max(0, int(y0)), min(h, int(y1))
        band = Image.new("RGBA", (w * K, (self.y1 - self.y0) * K), (0, 0, 0, 0))
        self.band = band
        self.img = _BandImage((w * K, h * K), self.y0 * K, band)  # type: ignore[assignment]

    def _draw(self, box, fn):
        x0, y0, x1, y1 = (int(box[0]) - 4, int(box[1]) - 4, int(box[2]) + 5, int(box[3]) + 5)
        top, bottom = self.y0 * K, self.y1 * K
        x0, y0, x1, y1 = max(0, x0), max(top, y0), min(self.w * K, x1), min(bottom, y1)
        if x1 <= x0 or y1 <= y0:
            return
        lay = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        fn(ImageDraw.Draw(lay), x0, y0)
        self.band.alpha_composite(lay, (x0, y0 - top))

    def text(self, xy, s, f, fill, anchor="la"):
        x, y = xy[0] * K, xy[1] * K
        if y < (self.y0 - 80) * K or y > (self.y1 + 80) * K:
            return  # far from the strip
        s = _safe(s, f)
        bb = ImageDraw.Draw(self._scratch).textbbox((x, y), s, font=f, anchor=anchor)
        self._draw(bb, lambda d, ox, oy: d.text((x - ox, y - oy), s, font=f, fill=fill, anchor=anchor))

    def tlen(self, s, f):
        return ImageDraw.Draw(self._scratch).textlength(_safe(s, f), font=f) / K

    def glow(self, box, r, color, blur):
        if box[3] + blur * 2 < self.y0 or box[1] - blur * 2 > self.y1:
            return
        super().glow(box, r, color, blur)

    def final(self):
        return self.band.resize((self.w, self.y1 - self.y0), Image.Resampling.LANCZOS)


class DryCanvas(Canvas):
    """Measures without drawing: text sizes and line breaks work, shapes and text are skipped
    (used to find a block's height before the page is drawn — it used to be drawn twice)."""

    dry = True

    def _draw(self, box, fn):
        pass

    def rr(self, *a, **k):
        pass

    def glow(self, *a, **k):
        pass

    def text(self, *a, **k):
        pass


_ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
_ICON_CACHE: dict = {}


def icon_img(name: str, size: float, color: Color) -> Image.Image | None:
    """A SlimeVR icon (white PNG) at the given size and colour; size is in final-image pixels."""
    key = (name, size, color)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    im = None
    # an absolute path: a device icon found at run time (SteamVR, PICO Connect); never shipped
    path = name if os.path.isabs(name) else os.path.join(_ICON_DIR, name + ".png")
    if os.path.exists(path):
        src = Image.open(path).convert("RGBA")
        bbox = src.getchannel("A").getbbox()
        if bbox:
            src = src.crop(bbox)
        px = int(size * K)
        sc = px / max(src.size)
        src = src.resize(
            (max(1, round(src.width * sc)), max(1, round(src.height * sc))), Image.Resampling.LANCZOS
        )
        a = src.getchannel("A")
        if len(color) == 4 and color[3] < 255:
            a = a.point(lambda v: v * color[3] // 255)
        im = Image.new("RGBA", src.size, color[:3] + (255,))
        im.putalpha(a)
    _ICON_CACHE[key] = im
    return im


def paste_ui(cv: Canvas, name: str, cx: float, cy: float, size: float, color: Color) -> bool:
    """Interface icon «icons/ui_<name>.png» drawn like the design's SVG: ``size`` is the
    whole 24-unit icon box, not the drawing inside it, so icons line up the same way."""
    key = ("ui", name, size, color)
    im = _ICON_CACHE.get(key)
    if im is None:
        path = os.path.join(_ICON_DIR, "ui_" + name + ".png")
        if not os.path.exists(path):
            return False
        src = (
            Image.open(path).convert("RGBA").resize((int(size * K), int(size * K)), Image.Resampling.LANCZOS)
        )
        a = src.getchannel("A")
        if len(color) == 4 and color[3] < 255:
            a = a.point(lambda v: v * color[3] // 255)
        im = Image.new("RGBA", src.size, tuple(color[:3]) + (255,))
        im.putalpha(a)
        _ICON_CACHE[key] = im
    cv.img.alpha_composite(im, (int(cx * K - im.width / 2), int(cy * K - im.height / 2)))
    return True


def paste_icon(cv: Canvas, name: str, cx: float, cy: float, size: float, color: Color) -> bool:
    im = icon_img(name, size, color)
    if im is None:
        return False
    cv.img.alpha_composite(im, (int(cx * K - im.width / 2), int(cy * K - im.height / 2)))
    return True


def body_icon_name(bp: int) -> str | None:
    from . import solarxr as S

    B = S.BodyPart
    m = {
        B.HEAD: "head",
        B.NECK: "neck",
        B.UPPER_CHEST: "upper_chest",
        B.CHEST: "chest",
        B.WAIST: "waist",
        B.HIP: "hip",
        B.LEFT_HIP: "hip",
        B.RIGHT_HIP: "hip",
        B.LEFT_UPPER_LEG: "upper_leg_l",
        B.RIGHT_UPPER_LEG: "upper_leg_r",
        B.LEFT_LOWER_LEG: "lower_leg_l",
        B.RIGHT_LOWER_LEG: "lower_leg_r",
        B.LEFT_FOOT: "foot_l",
        B.RIGHT_FOOT: "foot_r",
        B.LEFT_SHOULDER: "shoulder",
        B.RIGHT_SHOULDER: "shoulder",
        B.LEFT_UPPER_ARM: "upper_arm_l",
        B.RIGHT_UPPER_ARM: "upper_arm_r",
        B.LEFT_LOWER_ARM: "lower_arm_l",
        B.RIGHT_LOWER_ARM: "lower_arm_r",
        B.LEFT_HAND: "hand_l",
        B.RIGHT_HAND: "hand_r",
    }
    return m.get(bp)


def with_alpha(c: Color, a: int) -> Color:
    return (c[0], c[1], c[2], a)


_BG_CACHE: dict = {}


def background_alpha(cfg) -> int:
    return 0 if cfg.get("vr_background", "soft") == "soft" and getattr(cfg, "gpu_material", False) else 255


def draw_background(cv: Canvas, alpha: int = 218, tint=None, radius: float = 4) -> None:
    tint_key = tuple(getattr(tint, 'colors', ())) if tint is not None else None
    key = (cv.img.size, alpha, tint_key, radius)
    if key not in _BG_CACHE:
        tmp = Canvas(cv.w, cv.h)
        _background_draw(tmp, alpha, tint, radius)
        _BG_CACHE.clear()
        _BG_CACHE[key] = tmp.img
    cv.img.paste(_BG_CACHE[key])


def _background_draw(cv, alpha=218, tint=None, radius=4):
    """A vertical gradient clipped to a rounded rectangle, plus a light edge."""
    w, h = cv.img.size
    grad = Image.new("RGBA", (1, h))
    grad.putdata([theme.background_rgb(y / K) + (alpha,) for y in range(h)])
    grad = grad.resize((w, h))
    if tint is not None and getattr(tint, 'colors', None):
        light = Image.new('RGB', (6, 4))
        light.putdata([tuple(int(max(0, min(255, c))) for c in color) for color in tint.colors])
        light = light.resize((w, h), Image.Resampling.BICUBIC)
        # A restrained wash keeps the original material and text contrast while
        # carrying the scene hue directly in the panel texture.
        grad = Image.blend(grad.convert('RGB'), light, 0.12).convert('RGBA')
        if alpha != 255:
            grad.putalpha(alpha)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius * K, fill=255)
    cv.img.paste(grad, (0, 0), mask)
    cv.rr((0.5, 0.5, cv.w - 1, cv.h - 1), radius, outline=COL["edge"], width=1)


def highlight_image(w: int, h: int, kind: str) -> Image.Image:
    """Button highlight image of w×h (for the separate VR overlay), drawn at 2× for sharpness."""
    s = 2
    w, h = max(4, int(w)), max(4, int(h))
    lay = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r = min(w, h, 52) / 2 * s  # pills stay pills; square buttons get soft corners
    alpha = 48 if kind == "flash" else 28
    d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r, fill=(255, 255, 255, alpha))

    return lay


CORNER_IMG = 160  # px (panel px) of the size handle picture; the panel's corner circle is at (60, 60)


def corner_handle_image(lit: bool) -> Image.Image:
    """The size handle: a thin accent line that follows the panel's own bottom-right corner
    (radius 40) a few px outside it — round the corner and a little along both edges, fading
    out at its ends — with a soft blurred glow. Lit (brighter, wider glow) under the ray."""
    import math

    from PIL import ImageFilter

    s = 4
    n = CORNER_IMG * s
    c = 60 * s  # the panel's corner circle centre in the picture
    gap, tail = 6, 40  # px out from the panel's edge; px along each straight edge
    r = (40 + gap) * s
    acc = (113, 200, 242)
    # crisp, like the panel's own accent outlines; only the lit state gets a small tight glow
    line_w, line_a, glow_w, glow_a, blur = (4.0, 255, 6, 110, 2.5) if lit else (3.0, 175, 0, 0, 0)

    # the path: up the right edge, round the corner, along the bottom edge (points, 0..1 along)
    pts: list[tuple[float, float]] = []
    steps = 90
    for i in range(steps + 1):  # straight bit on the right edge, going down
        pts.append((c + r, c - tail * s * (1 - i / steps)))
    for i in range(1, steps + 1):  # the corner arc, 0° → 90°
        ang = math.radians(90 * i / steps)
        pts.append((c + r * math.cos(ang), c + r * math.sin(ang)))
    for i in range(1, steps + 1):  # straight bit on the bottom edge, going left
        pts.append((c - tail * s * i / steps, c + r))
    total = len(pts) - 1

    def stroke(width, alpha):
        lay = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        wpx = width * s
        for i in range(total):
            u = i / total
            fade = min(1.0, u / 0.18, (1 - u) / 0.18)  # the ends fade into the panel's edge
            a = int(alpha * fade * fade * (3 - 2 * fade) if fade < 1 else alpha)
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            d.line([(x0, y0), (x1, y1)], fill=acc + (a,), width=max(1, int(wpx)))
            d.ellipse((x1 - wpx / 2, y1 - wpx / 2, x1 + wpx / 2, y1 + wpx / 2), fill=acc + (a,))
        return lay

    if glow_w:
        img = stroke(glow_w, glow_a).filter(ImageFilter.GaussianBlur(blur * s))
        img.alpha_composite(stroke(line_w, line_a))
    else:
        img = stroke(line_w, line_a)
    return img.resize((CORNER_IMG * 2, CORNER_IMG * 2), Image.Resampling.LANCZOS)


def highlight(img: Image.Image, box: Box, kind: str) -> None:
    """Highlight a button over the finished image (hover or press); takes a fraction of a millisecond."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 2 or h <= 2:
        return
    lay = highlight_image(w, h, kind)
    img.alpha_composite(lay.resize((w, h), Image.Resampling.LANCZOS), (x0, y0))
