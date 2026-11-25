"""Рисование панели (Pillow) в стиле SteamVR.

Рисуем в 2× и уменьшаем — так края кругов и скруглений гладкие.
Возвращает картинку шириной W и области кнопок (в пикселях этой картинки).
"""
import math
import os
import time
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont
from . import theme

W = 600          # ширина итоговой картинки
K = 2            # во сколько раз крупнее рисуем
PAD = 24
COLS = 3
TILE_H = 108
GAP = 12
CLOCK_SIZE = 32
BTN_D = 64
BTN_H = 56     # кнопки сброса
BTN_H2 = 48    # пауза и «скрыть»

COL = {
    "top": theme.rgba(theme.BG)[:3], "bottom": theme.rgba(theme.BG_BOTTOM)[:3],
    "edge": theme.rgba(theme.BORDER),
    "tile": theme.rgba(theme.SURFACE), "tile_bottom": theme.rgba(theme.SURFACE_BOTTOM), "tile_edge": (255,255,255,20),
    "ink": theme.rgba(theme.WHITE), "muted": theme.rgba(theme.SECONDARY), "faint": theme.rgba(theme.MUTED),
    "accent": theme.rgba(theme.ACCENT),
    "green": theme.rgba(theme.GREEN), "amber": theme.rgba(theme.AMBER),
    "red": theme.rgba(theme.RED), "blue": theme.rgba(theme.BLUE),
    "control": theme.rgba(theme.CONTROL), "selected": theme.rgba(theme.NAV_ACTIVE), "hover": theme.rgba(theme.CONTROL_HOVER), "pressed": theme.rgba(theme.HOVER),
}

DAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря"]

_FONT_CACHE = {}
_FONT_FILES = {
    "light": ["segoeuil.ttf", "segoeuisl.ttf", "DejaVuSans-ExtraLight.ttf", "segoeui.ttf", "arial.ttf"],
    "regular": ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"],
    "numeric": ["consola.ttf", "DejaVuSansMono.ttf", "LiberationMono-Regular.ttf"],
    "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"],
    "brand": ["outfit-semibold.ttf", "seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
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


@lru_cache(maxsize=48)
def gradient_tile(w,h,r,top,bottom,outline,width):
    """Small immutable material masks, reused across cards/settings/VR frames."""
    gradient=Image.new("RGBA",(1,h))
    gradient.putdata([tuple(round(a+(b-a)*y/max(1,h-1)) for a,b in zip(top,bottom)) for y in range(h)])
    gradient=gradient.resize((w,h))
    mask=Image.new("L",(w,h),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius=r,fill=255)
    layer=Image.new("RGBA",(w,h))
    layer.paste(gradient,(0,0),mask)
    if outline:
        ImageDraw.Draw(layer).rounded_rectangle((0,0,w-1,h-1),radius=r,outline=outline,width=width)
    return layer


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

    def rr(self, box, r, fill=None, outline=None, width=1, bottom=None):
        if bottom is not None and fill is not None:
            x0,y0,x1,y1=map(lambda v:round(v*K),box)
            if x1>x0 and y1>y0:
                layer=gradient_tile(x1-x0,y1-y0,round(r*K),tuple(fill),tuple(bottom),tuple(outline) if outline else None,round(width*K))
                self.img.alpha_composite(layer,(x0,y0))
            return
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


def background_alpha(cfg):
    return 0 if cfg.get("vr_background","soft")=="soft" and getattr(cfg,"gpu_material",False) else 255


def _background(cv,alpha=218,tint=None):
    tint_key = tuple(getattr(tint, 'colors', ())) if tint is not None else None
    key = (cv.img.size,alpha,tint_key)
    if key not in _BG_CACHE:
        tmp = Canvas(cv.w, cv.h)
        _background_draw(tmp,alpha,tint)
        _BG_CACHE.clear()
        _BG_CACHE[key] = tmp.img
    cv.img.paste(_BG_CACHE[key])


def _background_draw(cv,alpha=218,tint=None):
    """Вертикальный градиент, обрезанный по скруглённому прямоугольнику, плюс светлая кромка."""
    w, h = cv.img.size
    grad = Image.new("RGBA",(1,h))
    grad.putdata([theme.background_rgb(y/K)+(alpha,) for y in range(h)])
    grad = grad.resize((w, h))
    if tint is not None and getattr(tint, 'colors', None):
        light = Image.new('RGB',(6,4))
        light.putdata([tuple(int(max(0,min(255,c))) for c in color) for color in tint.colors])
        light = light.resize((w,h),Image.Resampling.BICUBIC)
        # A restrained wash keeps the original material and text contrast while
        # carrying the scene hue directly in the panel texture.
        grad = Image.blend(grad.convert('RGB'), light, .12).convert('RGBA')
        if alpha != 255:
            grad.putalpha(alpha)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=4 * K, fill=255)
    cv.img.paste(grad, (0, 0), mask)
    cv.rr((0.5, 0.5, cv.w - 1, cv.h - 1), 4, outline=COL["edge"], width=1)



# ---------- значки кнопок (рисуются линиями вокруг центра cx, cy) ----------

def _icon(cv, bid, cx, cy, c, paused, small=False):
    # Оригинальные значки команд SlimeVR, общие с окном ПК.
    if bid == "full" and _paste_icon(cv, "reset_full", cx, cy, 24, c):
        return
    if bid == "yaw" and _paste_icon(cv, "reset_yaw", cx, cy, 24, c):
        return
    if bid == "mount" and _paste_icon(cv, "reset_mount", cx, cy, 24, c):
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
    r = theme.RADIUS_CONTROL * s
    alpha = 48 if kind == "flash" else 28
    d.rounded_rectangle((0,0,w*s-1,h*s-1),radius=r,fill=(255,255,255,alpha))

    return lay


def highlight(img, box, kind):
    """Подсветить кнопку поверх готовой картинки (наведение или нажатие). Работает за доли миллисекунды."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 2 or h <= 2:
        return
    lay=highlight_image(w,h,kind)
    img.alpha_composite(lay.resize((w,h),Image.LANCZOS),(x0,y0))



def _pill(cv, bid, label, x, y, w, h, accent, hover, flash, paused, counting, left, f):
    """Кнопка-«таблетка»: значок слева, подпись целиком. Возвращает (область, id)."""
    fill = (41,72,92,255) if accent else COL["control"]
    edge = fill
    ink = COL["ink"]
    if bid == "pause" and paused:
        fill, edge = COL["selected"], COL["selected"]
    if hover == bid:
        fill = theme.rgba(theme.ACCENT_HOVER) if accent else COL["hover"]
    if flash == bid:
        fill, ink = (COL["accent"] if accent else COL["pressed"]), COL["ink"]
    cv.rr((x,y,x+w,y+h),theme.RADIUS_CONTROL,fill=fill,outline=COL["tile_edge"])
    if bid == "pause" and paused:
        cv.rr((x+10,y+h-3,x+w-10,y+h),1,fill=COL["accent"])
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


@lru_cache(maxsize=8)
def _lock_image(locked,hover=False,flash=False):
    cv=Canvas(48,48)
    fill=COL['pressed'] if flash else COL['hover'] if hover else COL['selected'] if locked else COL['tile']
    cv.rr((0,0,48,48),theme.RADIUS_CONTROL,fill=fill,outline=COL['tile_edge'])
    ink=COL['accent'] if locked else COL['ink']
    # Original Lucide lock/lock-open, rendered from pinned upstream SVGs.
    _paste_icon(cv,'lucide_lock' if locked else 'lucide_lock_open',24,24,22,ink)
    return cv.img

def add_lock_control(image,locked=False):
    box=(W-PAD-116,18,W-PAD-68,66)
    result=image.copy()
    icon=_lock_image(locked).resize((48,48),Image.Resampling.LANCZOS)
    result.alpha_composite(icon,(box[0],box[1]))
    return result,box

def _trace(cv, box, samples, color):
    from .presentation import trace_segments
    if len(samples) < 2:
        return
    x0,y0,x1,y1 = box
    end = samples[-1][0]
    values = [v for t,v in samples if t >= end-300]
    lo,hi = min(values),max(values)
    span = max(1.,hi-lo)
    low = (lo+hi-span)/2
    for segment in trace_segments(samples):
        points = [(max(x0,x0+(t-end+300)/300*(x1-x0)),y1-(v-low)/span*(y1-y0))
                  for t,v in segment if t >= end-300]
        if len(points) >= 2:
            cv.line(points, _alpha(color,150), 1.2)


def render(rows, warns, connected, paused, reset, cfg, hover=None, flash=None, now=None,locked=False,total_seconds=None):
    """Spatial dashboard: glanceable telemetry, honest progress, stable bottom actions."""
    from .model import duration_text
    from .presentation import warmup_progress
    now = now or time.time()
    inner = W-2*PAD
    probe = Canvas(1,1)
    warning_lines = probe.wrap(warns[0][1],font(14),inner-40) if warns else []
    if len(warns)>1:
        warning_lines.append(f'Ещё {len(warns)-1} · смотрите карточки трекеров')
    adapting = [row for row in rows if getattr(row, 'thermal_phase', '') == 'adjusting']
    if adapting and not any(color == 'red' for color, _ in warns):
        notice = 'Температура изменилась после надевания · дождитесь стабилизации'
        warning_lines = probe.wrap(notice, font(14), inner-40) + warning_lines
    elif adapting:
        notice = 'Температура изменилась после надевания · дождитесь стабилизации'
        warning_lines += probe.wrap(notice, font(14), inner-40)
    wh = 24+20*len(warning_lines)+12 if warning_lines else 0
    compact = bool(cfg.get('vr_compact', False))
    tile_h = 124 if compact else 160
    count = (len(rows)+COLS-1)//COLS
    tiles_h = count*tile_h+max(0,count-1)*GAP if rows else 88
    top = 168
    H = top+wh+tiles_h+184+PAD
    cv = Canvas(W,H)
    _background(cv,background_alpha(cfg),getattr(cfg,'_ambient_field',None))
    regions = []
    from .branding import logo_image
    cv.img.alpha_composite(logo_image(48*K),(PAD*K,8*K))
    cv.text((PAD+58,32),'SlimeWrist',font(24,'brand'),COL['ink'],anchor='lm')
    if cfg.get('clock',True):
        cv.text((W-PAD-232,32),time.strftime('%H:%M',time.localtime(now)),font(CLOCK_SIZE,'numeric'),COL['ink'],anchor='rm')
    for bid,name,x in (('reconnect','router',W-PAD-222),('lock','lock',W-PAD-164),('hide','eye',W-PAD-106),('settings','gear',W-PAD-48)):
        box=(x,8,x+48,56)
        if bid=='lock':
            cv.img.alpha_composite(_lock_image(locked,hover=='lock',flash=='lock'),(round(x*K),8*K))
            regions.append((box,bid));continue
        fill=COL['pressed'] if flash==bid else COL['hover'] if hover==bid else COL['control']
        cv.rr(box,theme.RADIUS_CONTROL,fill=fill,outline=COL['tile_edge'])
        _paste_icon(cv,name,x+24,32,20,COL['faint'] if locked else COL['ink'])
        if not locked:regions.append((box,bid))
    online=sum(row.state!='нет связи' for row in rows)
    ready=sum(bool(row.ready) for row in rows)
    state_color=COL['red'] if not connected else COL['amber'] if paused else COL['green']
    state='Нет связи со SlimeVR' if not connected else 'Трекинг на паузе' if paused else 'SlimeVR подключён'
    if locked:state='Заблокировано · нажмите замок для управления'
    event_text = getattr(cfg, '_last_event', '')
    if event_text and not locked:
        state += ' · ' + event_text
    cv.circle(PAD+4,76,6,fill=_alpha(state_color,24))
    cv.circle(PAD+4,76,3,fill=state_color)
    cv.text((PAD+18,76),state,font(14),COL['muted'],anchor='lm')
    total_seconds=max((row.online_min for row in rows if row.state!="нет связи"),default=0)*60 if total_seconds is None else total_seconds
    cv.rr((PAD,96,W-PAD,152),theme.RADIUS_CARD,fill=COL['tile'],outline=COL['tile_edge'])
    for x,title,value in ((PAD+16,'На связи',f'{online}/{len(rows)}'),(PAD+172,'Стабильно',f'{ready}/{len(rows)}'),(PAD+328,'Время сеанса',duration_text(total_seconds))):
        cv.text((x,111),title,font(11),COL['faint'],anchor='lm')
        cv.text((x,135),value,font(19,'numeric'),COL['ink'],anchor='lm')
    y=top
    if warning_lines:
        c=COL.get(warns[0][0],COL['amber'])
        hh=24+20*len(warning_lines)
        cv.rr((PAD,y,W-PAD,y+hh),theme.RADIUS_CARD,fill=_alpha(c,16),outline=_alpha(c,36))
        cv.circle(PAD+16,y+22,3,fill=c)
        for i,line in enumerate(warning_lines):
            cv.text((PAD+30,y+12+i*20),line,font(14),COL['ink'])
        y+=wh
    tw=(inner-(COLS-1)*GAP)/COLS
    low=cfg.get('low_battery',20)
    if not rows:
        cv.rr((PAD,y,W-PAD,y+88),theme.RADIUS_CARD,fill=COL['tile'],outline=COL['tile_edge'])
        cv.text((PAD+16,y+28),'Включите трекеры' if connected else 'Запустите SlimeVR Server',font(19,'semibold'),COL['ink'])
        cv.text((PAD+16,y+58),'Состояние появится автоматически.',font(14),COL['muted'])
    for i,row in enumerate(rows):
        x=PAD+(i%COLS)*(tw+GAP);cy=y+(i//COLS)*(tile_h+GAP)
        offline=row.state=='нет связи'
        c=COL.get(row.color,COL['faint'])
        cv.rr((x,cy,x+tw,cy+tile_h),theme.RADIUS_CARD,fill=COL['tile'],bottom=COL['tile_bottom'],outline=COL['tile_edge'])
        head_y = 20 if compact else 23
        state_y = 42 if compact else 47
        temp_y = 70 if compact else 76
        caption_y = 93 if compact else 103
        bar_y = 106 if compact else 116
        _paste_icon(cv,_body_icon(row.t.body_part) or 'warning',x+20,cy+head_y,18,COL['faint'] if offline else COL['ink'])
        cv.text((x+36,cy+head_y),cv.fit(row.name,font(14,'semibold'),tw-46),font(14,'semibold'),COL['ink'],anchor='lm')
        cv.circle(x+14,cy+state_y,6,fill=_alpha(c,24));cv.circle(x+14,cy+state_y,2.5,fill=c)
        state='Стабильно' if row.ready else row.state or 'Нет данных'
        cv.text((x+25,cy+state_y),cv.fit(state,font(12),tw-35),font(12),c,anchor='lm')
        temperature='—' if offline or not row.temp_txt else row.temp_txt.replace('.',',')+'C'
        cv.text((x+12,cy+temp_y),temperature,font(20 if compact else 21,'numeric'),COL['ink'],anchor='lm')
        battery=None if offline else row.t.battery
        bc=COL['faint'] if battery is None else COL['red'] if battery<=low else COL['amber'] if battery<=40 else COL['green']
        cv.text((x+tw-12,cy+temp_y),'—' if battery is None else f'{battery}%',font(16 if compact else 17,'numeric'),bc,anchor='rm')
        fraction,caption=warmup_progress(row)
        caption='Стабильно' if row.ready else 'Адаптация' if getattr(row,'thermal_phase','')=='adjusting' else 'Стабильность…' if fraction==1 else f'Прогрев {round(fraction*100)}%' if fraction else 'Нет оценки'
        cv.text((x+12,cy+caption_y),caption,font(10 if compact else 11),COL['faint'],anchor='lm')
        cv.text((x+tw-12,cy+caption_y),'—' if offline else f'{row.online_min} мин',font(10 if compact else 11,'numeric'),COL['faint'],anchor='rm')
        cv.rr((x+12,cy+bar_y,x+tw-12,cy+bar_y+4),2,fill=COL['control'])
        if fraction>0:cv.rr((x+12,cy+bar_y,x+12+(tw-24)*fraction,cy+bar_y+4),2,fill=c)
        if not compact:
            _trace(cv,(x+12,cy+132,x+tw-12,cy+148),getattr(row,'history',()),c)
    y+=tiles_h+(16 if compact else 24)
    cv.text((PAD,y),'УПРАВЛЕНИЕ',font(11,'semibold'),COL['faint'])
    y+=24
    half=(inner-GAP)/2
    rtype,rend=reset or (None,0)
    left=max(0,rend-now) if reset else 0
    counting={1:'full',0:'yaw',2:'mount'}.get(rtype) if left>0 else None
    enabled=bool(connected and online and not locked)
    def action(bid,text,x,by,width,height,accent=False):
        region=_pill(cv,bid,text,x,by,width,height,accent,hover if enabled else None,
                     flash if enabled else None,paused,counting,left,font(16,'semibold'))
        if enabled and (bid!='pause' or paused is not None):
            regions.append(region)
        else:
            cv.rr((x,by,x+width,by+height),theme.RADIUS_CONTROL,fill=(17,23,34,140))
    action('full','Полный сброс',PAD,y,half,56,True)
    action('yaw','Горизонтальный сброс',PAD+half+GAP,y,half,56)
    y+=68
    third=(inner-2*GAP)/3
    for i,(bid,text) in enumerate((('mount','Body'),('feet','Feet'),('pause','Продолжить' if paused else 'Пауза'))):
        action(bid,text,PAD+i*(third+GAP),y,third,56)
    return cv.final(),regions

