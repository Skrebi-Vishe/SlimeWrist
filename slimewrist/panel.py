"""Рисование панели (Pillow) в стиле «матовое стекло», как у XSOverlay.

Рисуем в 2× и уменьшаем — так края кругов и скруглений гладкие.
Возвращает картинку шириной W и области кнопок (в пикселях этой картинки).
"""
import math
import os
import time

from PIL import Image, ImageDraw, ImageFont

W = 600          # ширина итоговой картинки
K = 2            # во сколько раз крупнее рисуем
PAD = 20
COLS = 3
TILE_H = 108
GAP = 10
BTN_D = 64
BTN_H = 56     # кнопки сброса
BTN_H2 = 46    # пауза и «скрыть»

COL = {
    "top": (30, 28, 44), "bottom": (15, 16, 23),
    "edge": (255, 255, 255, 34),
    "tile": (255, 255, 255, 13), "tile_edge": (255, 255, 255, 24),
    "ink": (244, 242, 250, 255), "muted": (150, 147, 168, 255), "faint": (95, 93, 110, 255),
    "accent": (176, 150, 255, 255),
    "green": (74, 222, 128, 255), "amber": (245, 176, 65, 255),
    "red": (248, 113, 113, 255), "blue": (96, 165, 250, 255),
}
DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]

_FONT_CACHE = {}
_FONT_FILES = {
    "light": ["segoeuil.ttf", "segoeuisl.ttf", "DejaVuSans-ExtraLight.ttf", "segoeui.ttf", "arial.ttf"],
    "regular": ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"],
    "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
}
_FONT_DIRS = [os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts"),
              "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation",
              "/usr/share/fonts/TTF", "/Library/Fonts"]


def font(size, weight="regular"):
    """size — в точках итоговой картинки (умножение на K внутри)."""
    if weight is True:
        weight = "semibold"
    elif weight is False:
        weight = "regular"
    k = (size, weight)
    if k in _FONT_CACHE:
        return _FONT_CACHE[k]
    f = None
    for name in _FONT_FILES[weight]:
        for d in _FONT_DIRS:
            p = os.path.join(d, name)
            if os.path.exists(p):
                f = ImageFont.truetype(p, int(size * K))
                break
        if f:
            break
    _FONT_CACHE[k] = f or ImageFont.load_default()
    return _FONT_CACHE[k]


class Canvas:
    """Рисование в «логических» пикселях (как в итоговой картинке) с полупрозрачностью."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.img = Image.new("RGBA", (w * K, h * K), (0, 0, 0, 0))

    def _draw(self, box, fn):
        """Нарисовать fn(d, ox, oy) на маленьком слое размером с box (в пикселях ×K) и наложить.
        Слой размером со всю панель на каждый элемент — это и было медленно."""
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

    def rr(self, box, r, fill=None, outline=None, width=1):
        b = self._b(box)
        self._draw(b, lambda d, ox, oy: d.rounded_rectangle(
            (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), radius=r * K, fill=fill, outline=outline,
            width=int(width * K)))

    def circle(self, cx, cy, r, fill=None, outline=None, width=1):
        b = self._b((cx - r, cy - r, cx + r, cy + r))
        self._draw(b, lambda d, ox, oy: d.ellipse(
            (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), fill=fill, outline=outline, width=int(width * K)))

    def arc(self, cx, cy, r, a0, a1, fill, width):
        b = self._b((cx - r, cy - r, cx + r, cy + r))
        self._draw(b, lambda d, ox, oy: d.arc(
            (b[0] - ox, b[1] - oy, b[2] - ox, b[3] - oy), a0, a1, fill=fill, width=int(width * K)))

    def line(self, pts, fill, width):
        P = [(x * K, y * K) for x, y in pts]
        rr = width * K / 2
        box = (min(p[0] for p in P) - rr, min(p[1] for p in P) - rr,
               max(p[0] for p in P) + rr, max(p[1] for p in P) + rr)

        def fn(d, ox, oy):
            Q = [(x - ox, y - oy) for x, y in P]
            d.line(Q, fill=fill, width=int(width * K), joint="curve")
            for x, y in (Q[0], Q[-1]):          # круглые концы линий
                d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=fill)
        self._draw(box, fn)

    def poly(self, pts, fill):
        P = [(x * K, y * K) for x, y in pts]
        box = (min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P))
        self._draw(box, lambda d, ox, oy: d.polygon([(x - ox, y - oy) for x, y in P], fill=fill))

    def text(self, xy, s, f, fill, anchor="la"):
        x, y = xy[0] * K, xy[1] * K
        bb = ImageDraw.Draw(self.img).textbbox((x, y), s, font=f, anchor=anchor)
        self._draw(bb, lambda d, ox, oy: d.text((x - ox, y - oy), s, font=f, fill=fill, anchor=anchor))

    def tlen(self, s, f):
        return ImageDraw.Draw(self.img).textlength(s, font=f) / K

    def fit(self, s, f, maxw):
        if self.tlen(s, f) <= maxw:
            return s
        while s and self.tlen(s + "…", f) > maxw:
            s = s[:-1]
        return s + "…"

    def wrap(self, s, f, maxw):
        lines, cur = [], ""
        for w in s.split():
            t = (cur + " " + w).strip()
            if self.tlen(t, f) <= maxw:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        return lines

    def final(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


_ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
_ICON_CACHE = {}


def icon_img(name, size, color):
    """Значок SlimeVR (белый PNG) нужного размера и цвета. size — в пикселях итоговой картинки."""
    key = (name, size, color)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    im = None
    path = os.path.join(_ICON_DIR, name + ".png")
    if os.path.exists(path):
        src = Image.open(path).convert("RGBA")
        bbox = src.getchannel("A").getbbox()
        if bbox:
            src = src.crop(bbox)
        px = int(size * K)
        sc = px / max(src.size)
        src = src.resize((max(1, round(src.width * sc)), max(1, round(src.height * sc))), Image.LANCZOS)
        a = src.getchannel("A")
        if len(color) == 4 and color[3] < 255:
            a = a.point(lambda v: v * color[3] // 255)
        im = Image.new("RGBA", src.size, color[:3] + (255,))
        im.putalpha(a)
    _ICON_CACHE[key] = im
    return im


def _paste_icon(cv, name, cx, cy, size, color):
    im = icon_img(name, size, color)
    if im is None:
        return False
    cv.img.alpha_composite(im, (int(cx * K - im.width / 2), int(cy * K - im.height / 2)))
    return True


def _body_icon(bp):
    from . import solarxr as S
    B = S.BodyPart
    m = {B.HEAD: "head", B.NECK: "neck", B.UPPER_CHEST: "upper_chest", B.CHEST: "chest",
         B.WAIST: "waist", B.HIP: "hip", B.LEFT_HIP: "hip", B.RIGHT_HIP: "hip",
         B.LEFT_UPPER_LEG: "upper_leg_l", B.RIGHT_UPPER_LEG: "upper_leg_r",
         B.LEFT_LOWER_LEG: "lower_leg_l", B.RIGHT_LOWER_LEG: "lower_leg_r",
         B.LEFT_FOOT: "foot_l", B.RIGHT_FOOT: "foot_r",
         B.LEFT_SHOULDER: "shoulder", B.RIGHT_SHOULDER: "shoulder",
         B.LEFT_UPPER_ARM: "upper_arm_l", B.RIGHT_UPPER_ARM: "upper_arm_r",
         B.LEFT_LOWER_ARM: "lower_arm_l", B.RIGHT_LOWER_ARM: "lower_arm_r",
         B.LEFT_HAND: "hand_l", B.RIGHT_HAND: "hand_r"}
    return m.get(bp)


def _alpha(c, a):
    return (c[0], c[1], c[2], a)


_BG_CACHE = {}


def _background(cv):
    key = cv.img.size
    if key not in _BG_CACHE:
        tmp = Canvas(cv.w, cv.h)
        _background_draw(tmp)
        _BG_CACHE.clear()
        _BG_CACHE[key] = tmp.img
    cv.img.paste(_BG_CACHE[key])


def _background_draw(cv):
    """Вертикальный градиент, обрезанный по скруглённому прямоугольнику, плюс светлая кромка."""
    w, h = cv.img.size
    grad = Image.new("RGBA", (1, h))
    t, b = COL["top"], COL["bottom"]
    grad.putdata([tuple(int(t[i] + (b[i] - t[i]) * min(1.0, y / (h * 0.55))) for i in range(3)) + (236,)
                  for y in range(h)])
    grad = grad.resize((w, h))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=30 * K, fill=255)
    cv.img.paste(grad, (0, 0), mask)
    # мягкий фиолетовый отсвет сверху слева
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(12, 0, -1):
        r = i * 22 * K
        gd.ellipse((-r // 2, -r // 2 - 60 * K, r, r - 60 * K), fill=(150, 120, 255, 3))
    glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", (w, h), 0), mask))
    cv.img.alpha_composite(glow)
    cv.rr((0.5, 0.5, cv.w - 1, cv.h - 1), 30, outline=COL["edge"], width=1.2)


# ---------- значки кнопок (рисуются линиями вокруг центра cx, cy) ----------

def _icon(cv, bid, cx, cy, c, paused, small=False):
    # «Полный» — стрелка сброса из SlimeVR, «Горизонт» — двойная стрелка
    if bid == "full" and _paste_icon(cv, "reset_full", cx, cy, 24, c):
        return
    # остальные — без значков внутри стрелки: так чище
    if bid == "mount" and _paste_icon(cv, "chest", cx, cy, 24, c):
        return
    if bid == "feet" and _paste_icon(cv, "foot_l", cx, cy, 24, c):
        return
    if bid == "pause" and _paste_icon(cv, "play" if paused else "pause", cx + (2 if paused else 0), cy, 16 if small else 20, c):
        return
    if bid == "hide" and _paste_icon(cv, "eye", cx, cy, 20 if small else 24, c):
        return
    lw = 2.6
    if bid == "full":                      # круговая стрелка
        r = 12
        cv.arc(cx, cy, r, 40, 330, c, lw)
        a = math.radians(330)
        ex, ey = cx + r * math.cos(a), cy + r * math.sin(a)
        cv.poly([(ex + 5, ey - 1), (ex - 4, ey - 6), (ex - 2, ey + 5)], c)
    elif bid == "yaw":                     # двойная горизонтальная стрелка
        cv.line([(cx - 14, cy), (cx + 14, cy)], c, lw)
        cv.poly([(cx - 17, cy), (cx - 9, cy - 6), (cx - 9, cy + 6)], c)
        cv.poly([(cx + 17, cy), (cx + 9, cy - 6), (cx + 9, cy + 6)], c)
    elif bid == "mount":                   # человечек
        cv.circle(cx, cy - 11, 4.5, fill=c)
        cv.line([(cx, cy - 4), (cx, cy + 6)], c, lw)
        cv.line([(cx - 10, cy - 2), (cx + 10, cy - 2)], c, lw)
        cv.line([(cx, cy + 6), (cx - 7, cy + 15)], c, lw)
        cv.line([(cx, cy + 6), (cx + 7, cy + 15)], c, lw)
    elif bid == "feet":                    # след ноги
        cv.rr((cx - 6, cy - 6, cx + 6, cy + 15), 6, fill=c)
        for dx, dy, r in [(-6, -11, 2.4), (-1.5, -13, 2.4), (3, -12.5, 2.2), (6.5, -10, 2)]:
            cv.circle(cx + dx, cy + dy, r, fill=c)
    elif bid == "pause":
        if paused:                         # треугольник «продолжить»
            cv.poly([(cx - 6, cy - 11), (cx - 6, cy + 11), (cx + 12, cy)], c)
        else:
            cv.rr((cx - 9, cy - 11, cx - 3, cy + 11), 2, fill=c)
            cv.rr((cx + 3, cy - 11, cx + 9, cy + 11), 2, fill=c)
    elif bid == "hide":                    # стрелка вниз
        cv.line([(cx - 11, cy - 5), (cx, cy + 6), (cx + 11, cy - 5)], c, lw)


def highlight_image(w, h, kind):
    """Картинка подсветки кнопки размером w×h (для отдельного оверлея в VR), в 2× для чёткости."""
    s = 2
    w, h = max(4, int(w)), max(4, int(h))
    lay = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r = min(18, h / 2) * s
    if kind == "flash":
        d.rounded_rectangle((1, 1, w * s - 2, h * s - 2), radius=r, fill=(176, 150, 255, 120),
                            outline=(210, 195, 255, 255), width=3 * s)
    else:
        d.rounded_rectangle((1, 1, w * s - 2, h * s - 2), radius=r, fill=(255, 255, 255, 34),
                            outline=(255, 255, 255, 150), width=2 * s)
    return lay


def highlight(img, box, kind):
    """Подсветить кнопку поверх готовой картинки (наведение или нажатие). Работает за доли миллисекунды."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 2 or h <= 2:
        return
    s = 3                                     # маленький слой в 3×, чтобы края были гладкими
    lay = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    r = min(18, h / 2) * s
    if kind == "flash":
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r, fill=(176, 150, 255, 120),
                            outline=(210, 195, 255, 255), width=2 * s)
    else:
        d.rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r, fill=(255, 255, 255, 30),
                            outline=(255, 255, 255, 110), width=int(1.5 * s))
    img.alpha_composite(lay.resize((w, h), Image.LANCZOS), (x0, y0))


def _pill(cv, bid, label, x, y, w, h, accent, hover, flash, paused, counting, left, f):
    """Кнопка-«таблетка»: значок слева, подпись целиком. Возвращает (область, id)."""
    fill = (176, 150, 255, 40) if accent else (255, 255, 255, 14)
    edge = (176, 150, 255, 100) if accent else (255, 255, 255, 34)
    ink = COL["ink"]
    if bid == "pause" and paused:
        fill, edge = _alpha(COL["amber"], 60), _alpha(COL["amber"], 190)
    if hover == bid:
        fill = (176, 150, 255, 90) if accent else (255, 255, 255, 44)
    if flash == bid:
        fill, ink = COL["accent"], (20, 18, 30, 255)
    cv.rr((x, y, x + w, y + h), h / 2 if h < 50 else 18, fill=fill, outline=edge, width=1.2)
    is_count = counting and (bid == counting or (bid == "feet" and counting == "mount"))
    ic_x = x + 30
    if is_count:
        cv.circle(ic_x, y + h / 2, 14, outline=COL["accent"], width=2.5)
        cv.text((ic_x, y + h / 2), f"{left:.0f}" if left >= 0.5 else "…", font(15, "semibold"), ink, anchor="mm")
        label = "Сброс через " + (f"{left:.0f} с" if left >= 0.5 else "…")
    else:
        _icon(cv, bid, ic_x, y + h / 2, ink, paused, small=h < 50)
    cv.text((x + 54, y + h / 2), cv.fit(label, f, w - 66), f, ink, anchor="lm")
    return ((int(x), int(y), int(x + w), int(y + h)), bid)


def render(rows, warns, connected, paused, reset, cfg, hover=None, flash=None, now=None):
    """rows/warns — из Model.build. hover — id кнопки под пальцем/лучом, flash — id только что нажатой."""
    now = now or time.time()
    lt = time.localtime(now)
    f_clock = font(64, "light")
    f_date, f_chip = font(18), font(16, "semibold")
    f_name, f_state, f_small = font(17, "semibold"), font(14), font(14)
    f_warn, f_btn = font(16), font(16, "semibold")

    probe = Canvas(1, 1)
    inner = W - 2 * PAD

    # --- считаем высоту ---
    warn_lines = []
    for color, text in warns[:3]:
        warn_lines.append((color, probe.wrap(text, f_warn, inner - 44)))
    if len(warns) > 3:
        warn_lines.append(("muted", [f"и ещё {len(warns) - 3}…"]))
    h_head = 112
    h_warn = sum(18 + 22 * len(l) + 8 for _, l in warn_lines) + (6 if warn_lines else 0)
    n_rows = (len(rows) + COLS - 1) // COLS
    h_tiles = (n_rows * TILE_H + (n_rows - 1) * GAP + 14) if rows else 70
    h_btn = 24 + 2 * (BTN_H + GAP) + 6 + BTN_H2
    H = h_head + h_warn + h_tiles + h_btn + PAD

    cv = Canvas(W, H)
    _background(cv)
    regions = []

    # --- шапка: часы, дата, связь ---
    if cfg.get("clock", True):
        cv.text((PAD + 2, 8), time.strftime("%H:%M", lt), f_clock, COL["ink"])
        cv.text((PAD + 5, 82), f"{DAYS[lt.tm_wday]}, {lt.tm_mday} {MONTHS[lt.tm_mon - 1]}", f_date, COL["muted"])
    else:
        cv.text((PAD + 2, 30), "SlimeVR", font(38, "semibold"), COL["ink"])
    if not connected:
        chip, ccol = "нет связи с SlimeVR", COL["red"]
    else:
        online = sum(1 for r in rows if r.state != "нет связи")
        ready = sum(1 for r in rows if getattr(r, "ready", False))
        online_min = min((r.online_min for r in rows if r.state != "нет связи"), default=0)
        if paused:
            chip = f"пауза · готовы {ready}/{len(rows)}"
            ccol = COL["amber"]
        elif rows:
            chip = f"онлайн {online}/{len(rows)} · готовы {ready}/{len(rows)}"
            ccol = COL["green"] if ready == len(rows) else COL["amber"]
        else:
            chip, ccol = "ждём трекеры", COL["muted"]
    # шестерёнка настроек
    gx, gy, gr = W - PAD - 20, 40, 20
    gh = hover == "settings"
    cv.circle(gx, gy, gr, fill=(255, 255, 255, 46 if gh else 18), outline=(255, 255, 255, 44), width=1.2)
    if flash == "settings":
        cv.circle(gx, gy, gr, fill=COL["accent"])
    if not _paste_icon(cv, "gear", gx, gy, 22, COL["ink"]):
        cv.text((gx, gy), "⚙", f_chip, COL["ink"], anchor="mm")
    regions.append(((int(gx - gr - 4), int(gy - gr - 4), int(gx + gr + 4), int(gy + gr + 4)), "settings"))
    tw = cv.tlen(chip, f_chip)
    x1 = W - PAD - 2 * gr - 10
    x0 = x1 - tw - 40
    cv.rr((x0, 24, x1, 56), 16, fill=_alpha(ccol, 30), outline=_alpha(ccol, 90), width=1)
    cv.circle(x0 + 17, 40, 5, fill=ccol)
    cv.text((x0 + 29, 40), chip, f_chip, COL["ink"], anchor="lm")
    if connected and rows:
        cv.text((x1, 70), f"в сети {online_min} мин", f_small, COL["muted"], anchor="ra")
    y = h_head

    # --- предупреждения ---
    for color, lines in warn_lines:
        c = COL.get(color, COL["muted"])
        hh = 18 + 22 * len(lines)
        cv.rr((PAD, y, W - PAD, y + hh), 14, fill=_alpha(c, 26), outline=_alpha(c, 80), width=1)
        cv.circle(PAD + 20, y + 20, 5, fill=c)
        for i, ln in enumerate(lines):
            cv.text((PAD + 36, y + 9 + 22 * i), ln, f_warn, COL["ink"])
        y += hh + 8
    if warn_lines:
        y += 6

    # --- плитки трекеров ---
    if not rows:
        cv.rr((PAD, y, W - PAD, y + 56), 18, fill=COL["tile"], outline=COL["tile_edge"])
        cv.text((PAD + 20, y + 28),
                "Включите трекеры — начнём отсчёт" if connected else "Запустите SlimeVR",
                f_state, COL["muted"], anchor="lm")
    tw_ = (inner - (COLS - 1) * GAP) / COLS
    low = cfg.get("low_battery", 20)
    for i, r in enumerate(rows):
        cx = PAD + (i % COLS) * (tw_ + GAP)
        cy = y + (i // COLS) * (TILE_H + GAP)
        off = r.state == "нет связи"
        c = COL.get(r.color, COL["muted"])
        cv.rr((cx, cy, cx + tw_, cy + TILE_H), 18, fill=COL["tile"], outline=COL["tile_edge"])
        # значок части тела, как в SlimeVR: фиолетовый квадрат, точка состояния в углу
        ic = _body_icon(getattr(r.t, "body_part", None))
        sq = (86, 64, 123, 255) if not off else (60, 56, 72, 255)
        cv.rr((cx + 12, cy + 10, cx + 40, cy + 38), 8, fill=sq)
        if not (ic and _paste_icon(cv, ic, cx + 26, cy + 24, 20, (255, 255, 255, 120 if off else 255))):
            cv.circle(cx + 26, cy + 24, 5, fill=COL["ink"])
        cv.circle(cx + 40, cy + 38, 6.5, fill=(22, 21, 31, 255))
        cv.circle(cx + 40, cy + 38, 4.5, fill=c)
        if r.temp_txt:
            cv.text((cx + tw_ - 14, cy + 24), r.temp_txt, f_small, COL["muted"], anchor="rm")
        name_c = COL["faint"] if off else COL["ink"]
        cv.text((cx + 14, cy + 44), cv.fit(r.name, f_name, tw_ - 28), f_name, name_c)
        cv.text((cx + 14, cy + 66), cv.fit(r.state or " ", f_state, tw_ - 28), f_state, c)
        # заряд: тонкая полоска + проценты
        b = r.t.battery
        bx0, bx1, by = cx + 14, cx + tw_ - 52, cy + TILE_H - 14
        cv.rr((bx0, by - 3, bx1, by + 3), 3, fill=(255, 255, 255, 22))
        if b is not None:
            bc = COL["red"] if b <= low else (COL["amber"] if b <= 40 else COL["green"])
            if off:
                bc = COL["faint"]
            fw = max(6, (bx1 - bx0) * min(b, 100) / 100)
            cv.rr((bx0, by - 3, bx0 + fw, by + 3), 3, fill=bc)
            cv.text((cx + tw_ - 14, by), f"{b}%", f_small, COL["muted"] if off else COL["ink"], anchor="rm")
    y += h_tiles

    # --- кнопки: сверху группа «Сброс», снизу пауза и «скрыть» ---
    rtype, rend = (reset or (None, 0))
    left = max(0, rend - now) if reset else 0
    names = {1: "full", 0: "yaw", 2: "mount"}
    counting = names.get(rtype) if reset and left > 0 else None
    cv.text((PAD + 4, y + 2), "СБРОС", font(13, "semibold"), COL["faint"])
    cv.line([(PAD + 62, y + 10), (W - PAD, y + 10)], (255, 255, 255, 18), 1)
    y0 = y + 24
    half = (inner - GAP) / 2
    layout = [
        ("full", "Полный сброс", 0, 0, True), ("yaw", "Сброс поворота", 1, 0, True),
        ("mount", "Крепление тела", 0, 1, True), ("feet", "Крепление ступней", 1, 1, True),
    ]
    for bid, label, col_i, row_i, accent in layout:
        bx = PAD + col_i * (half + GAP)
        by = y0 + row_i * (BTN_H + GAP)
        regions.append(_pill(cv, bid, label, bx, by, half, BTN_H, accent, hover, flash, paused,
                             counting, left, f_btn))
    y_low = y0 + 2 * (BTN_H + GAP) + 6
    regions.append(_pill(cv, "pause", "Продолжить трекинг" if paused else "Пауза трекинга",
                         PAD, y_low, half, BTN_H2, False, hover, flash, paused, counting, left, f_btn))
    regions.append(_pill(cv, "hide", "Скрыть панель", PAD + half + GAP, y_low, half, BTN_H2,
                         False, hover, flash, paused, counting, left, f_btn))
    btn_top = y

    img = cv.final()
    if not connected:
        # без связи кнопки бесполезны: приглушаем, оставляя только «Скрыть»
        veil = Image.new("RGBA", (W - 2, int(y_low - btn_top - 2)), (15, 16, 23, 170))
        img.alpha_composite(veil, (1, int(btn_top)))
        veil2 = Image.new("RGBA", (int(PAD + half), BTN_H2 + 4), (15, 16, 23, 170))
        img.alpha_composite(veil2, (1, int(y_low - 2)))
        regions = [r for r in regions if r[1] in ("hide", "settings")]
    return img, regions
