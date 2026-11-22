"""Static world-coordinate background, adapted from the author's Penvue.

The cached pattern never scales or rearranges its artwork. A separate soft
light follows the current viewport, matching the approved design preview.
The cache covers the monitor and grows only when necessary, without a timer.
"""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

PATTERNS = [
    ("doodles", "Рисунки"), ("dots", "Точки"), ("grid", "Клетка"),
    ("diagonal", "Диагональные линии"), ("waves", "Волны"), ("strokes", "Мазки кистью"),
    ("circles", "Круги"), ("triangles", "Треугольники"), ("plus", "Плюсики"), ("confetti", "Конфетти"),
    ("bubbles", "Пузыри"), ("stars", "Звёздное небо"), ("gradient", "Только свечение"), ("plain", "Однотонный"),
]
THEMES = [
    ("graphite", "Графит (как программа)"), ("dark", "Тёмная синяя"),
    ("purple", "Тёмная фиолетовая"), ("black", "Чёрная"),
]
INKS = [
    ("theme", "Как в цветах фона"), ("blue", "Голубой"), ("violet", "Фиолетовый"), ("pink", "Розовый"),
    ("red", "Красный"), ("orange", "Оранжевый"), ("yellow", "Жёлтый"), ("green", "Зелёный"),
    ("mint", "Бирюзовый"), ("white", "Белый"),
]
LEVELS = [("soft", "Едва заметный"), ("mid", "Обычный"), ("bright", "Яркий")]
GLOWS = [("on", "Со свечением"), ("soft", "Слабое свечение"), ("off", "Без свечения")]
REFERENCE_W, REFERENCE_H = 1920, 1080

DEFAULT = {"pattern": "doodles", "theme": "graphite", "ink": "theme", "level": "mid", "glow": "on"}

# цвета: начало и конец перехода, узор (ARGB), свечение (ARGB)
_THEME = {
    "steamvr": ("#10151C", "#10151C", "#00FFFFFF", "#001A9FFF"),
    "graphite": ("#23262C", "#16181C", "#16FFFFFF", "#2A1A9FFF"),
    "dark": ("#1C2636", "#0B0F15", "#18FFFFFF", "#381A9FFF"),
    "purple": ("#211A3D", "#0E0B1C", "#1AFFFFFF", "#387A5CFF"),
    "black": ("#0A0A0B", "#000000", "#16FFFFFF", "#221A9FFF"),
    "forest": ("#17271F", "#09110D", "#18FFFFFF", "#353FD08A"),
    "coral": ("#2C1E1A", "#120C0A", "#18FFFFFF", "#38FF7A59"),
    "rose": ("#2B1A25", "#110A0F", "#18FFFFFF", "#38FF5CA8"),
}
_INK = {"blue": "#1A9FFF", "violet": "#7A5CFF", "pink": "#FF5CA8", "red": "#FF5B5B", "orange": "#FF9A3C",
        "yellow": "#FFD23C", "green": "#4CD07D", "mint": "#3FE0C5", "white": "#FFFFFF"}
_DOODLES = [0xf304, 0xf1fc, 0xf303, 0xf53f, 0xf005, 0xf004, 0xf0c2, 0xf186, 0xf0d0, 0xf12d, 0xf1fb,
            0xf55d, 0xf52d, 0xf61f, 0xf545, 0xf0eb, 0xf03e, 0xf001, 0xf06c, 0xf0e7, 0xf185, 0xf7b6,
            0xf5bd, 0xf576, 0xf5cb, 0xf5ee, 0xf55b, 0xf042, 0xf11b, 0xf030, 0xf118]


def _argb(s):
    s = s.lstrip("#")
    if len(s) == 8:
        return QColor(int(s[2:4], 16), int(s[4:6], 16), int(s[6:8], 16), int(s[0:2], 16))
    return QColor("#" + s)


def colors(opts):
    a, b, ink, glow = _THEME.get(opts.get("theme"), _THEME["graphite"])
    k = {"soft": 0.55, "bright": 2.0}.get(opts.get("level"), 1.0)
    ink_c = _argb(ink)
    glow_c = _argb(glow)
    rgb = _INK.get(opts.get("ink"))
    if rgb:
        c = QColor(rgb)
        ink_c = QColor(c.red(), c.green(), c.blue(), 0x30)
        if opts.get("ink") != "white":
            glow_c = QColor(c.red(), c.green(), c.blue(), 0x40)
    ink_c.setAlpha(max(0, min(255, round(ink_c.alpha() * k * .68))))
    g = {"off": 0.0, "soft": 0.45}.get(opts.get("glow"), 1.0)   # свечение можно ослабить или убрать
    glow_c.setAlpha(int(glow_c.alpha() * g))
    return QColor(a), QColor(b), ink_c, glow_c


def render(w, h, opts, fa_family=None, dpr=1.0):
    """Кэш неподвижного узора w×h; адаптивный свет рисуется отдельно."""
    pm = QPixmap(max(1, int(w * dpr)), max(1, int(h * dpr)))
    pm.setDevicePixelRatio(dpr)
    a, b, ink, glow = colors(opts)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    g = QLinearGradient(0, 0, REFERENCE_W, REFERENCE_H)
    g.setColorAt(0, a)
    g.setColorAt(1, b)
    p.fillRect(QRectF(0, 0, w, h), g)
    pattern = opts.get("pattern", "doodles")
    rnd = random.Random(20261022)
    pen = QPen(ink)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(ink))

    def grid(step):
        y = step / 2
        while y < h:
            x = step / 2
            while x < w:
                yield x, y
                x += step
            y += step

    def scatter(cell):
        row, y = 0, cell / 2
        while y < h + cell:
            col = 0
            x = cell / 2 + (cell / 2 if row % 2 else 0)
            while x < w + cell:
                # Each cell owns its random sequence: extending a row cannot
                # change the artwork in any of the following rows.
                rnd.seed(20261022 + row * 1000003 + col * 9176)
                yield x + (rnd.random() - .5) * cell * .5, y + (rnd.random() - .5) * cell * .5
                x += cell
                col += 1
            y += cell * .9
            row += 1

    def stroke(width):
        pen.setWidthF(width)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

    if pattern == "dots":
        for x, y in grid(22):
            p.drawEllipse(QPointF(x, y), 1.4, 1.4)
    elif pattern == "plus":
        stroke(1.3)
        for x, y in grid(40):
            p.drawLine(QPointF(x - 4, y), QPointF(x + 4, y))
            p.drawLine(QPointF(x, y - 4), QPointF(x, y + 4))
    elif pattern == "grid":
        stroke(1)
        x = 0.0
        while x < w:
            p.drawLine(QPointF(x, 0), QPointF(x, h)); x += 32
        y = 0.0
        while y < h:
            p.drawLine(QPointF(0, y), QPointF(w, y)); y += 32
    elif pattern == "diagonal":
        stroke(1.1)
        k = 0
        while k < w + h:
            p.drawLine(QPointF(k, 0), QPointF(k - h, h)); k += 18
    elif pattern == "waves":
        stroke(1.4)
        y = 14.0
        while y < h + 5:
            path = QPainterPath(QPointF(0, y))
            x = 0.0
            while x <= w:
                path.lineTo(x, y + 5 * math.sin(2 * math.pi * x / 60)); x += 4
            p.drawPath(path)
            y += 28
    elif pattern == "circles":
        stroke(1.1)
        r = 40.0
        cx, cy = REFERENCE_W * .85, REFERENCE_H * .1
        extent = max(math.hypot(x-cx, y-cy) for x in (0, w) for y in (0, h))
        while r < extent + 36:
            p.drawEllipse(QPointF(cx, cy), r, r); r += 36
    elif pattern == "triangles":
        stroke(1)
        s, th = 46.0, 46.0 * .866
        row, y = 0, 0.0
        while y < h + th:
            x = -s + (0 if row % 2 == 0 else s / 2)
            while x < w + s:
                path = QPainterPath(QPointF(x, y + th))
                path.lineTo(x + s / 2, y); path.lineTo(x + s, y + th); path.closeSubpath()
                p.drawPath(path); x += s
            y += th; row += 1
    elif pattern == "doodles" and fa_family:
        p.setPen(QPen(ink))
        for x, y in scatter(84):
            f = QFont(fa_family)
            f.setPixelSize(18 + rnd.randint(0, 8))
            p.setFont(f)
            p.save()
            p.translate(x, y)
            p.rotate(rnd.randint(-30, 30))
            p.drawText(QRectF(-20, -20, 40, 40), Qt.AlignmentFlag.AlignCenter, chr(rnd.choice(_DOODLES)))
            p.restore()
    elif pattern == "strokes":
        for x, y in scatter(96):
            L = 26 + rnd.randint(0, 13)
            ang = math.radians(rnd.randint(-40, 40))
            for i in range(25):
                t = i / 24
                px, py = -L / 2 + L * t, .22 * L * math.sin(2 * math.pi * t)
                r = .6 + 2.4 * math.sin(math.pi * t)
                p.drawEllipse(QPointF(x + px * math.cos(ang) - py * math.sin(ang),
                                      y + px * math.sin(ang) + py * math.cos(ang)), r, r)
    elif pattern == "confetti":
        for x, y in scatter(56):
            s = 4 + rnd.randint(0, 3)
            kind = rnd.randint(0, 3)
            p.save(); p.translate(x, y); p.rotate(rnd.randint(0, 359))
            if kind == 0:
                p.drawEllipse(QPointF(0, 0), s / 1.6, s / 1.6)
            elif kind == 1:
                p.drawRect(QRectF(-s / 2, -s / 2, s, s))
            elif kind == 2:
                path = QPainterPath(QPointF(0, -s / 1.4)); path.lineTo(s / 1.6, s / 2); path.lineTo(-s / 1.6, s / 2)
                path.closeSubpath(); p.drawPath(path)
            else:
                stroke(1.5); p.drawLine(QPointF(-s, 0), QPointF(s, 0))
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QBrush(ink))
            p.restore()
    elif pattern in ("bubbles", "stars"):
        cell = 110 if pattern == "bubbles" else 24
        for x, y in scatter(cell):
            c = QColor(ink)
            c.setAlpha(min(255, int(ink.alpha() * ((.4 + rnd.random()) if pattern == "bubbles" else (1 + rnd.random() * 2.5)))))
            p.setBrush(QBrush(c))
            r = (6 + rnd.randint(0, 33)) if pattern == "bubbles" else (.5 + rnd.random() * 1.3)
            p.drawEllipse(QPointF(x, y), r, r)
    p.end()
    return pm


def paint_glow(painter, w, h, opts):
    """Adaptive light only; the pattern underneath remains stationary.

    These dimensions, opacity and stops match the approved visual preview.
    Drawn immediately at native resolution, with no delayed image replacement.
    """
    if opts.get("pattern", "doodles") == "plain":
        return
    _a, _b, _ink, glow = colors(opts)
    if not glow.alpha():
        return
    radius = max(480.0, min(1180.0, w * .83))
    alpha = min(255, round(glow.alpha() * 44 / 42))
    gradient = QRadialGradient(QPointF(w * .88, max(40, h * .08)), radius)
    gradient.setColorAt(0, QColor(glow.red(), glow.green(), glow.blue(), alpha))
    gradient.setColorAt(.55, QColor(glow.red(), glow.green(), glow.blue(), round(alpha * 17 / 44)))
    gradient.setColorAt(1, QColor(glow.red(), glow.green(), glow.blue(), 0))
    painter.fillRect(QRectF(0, 0, w, h), gradient)


class Backdrop(QWidget):
    """Stationary cached artwork with a separate, responsive ambient light."""

    def __init__(self, opts, fa_family=None):
        super().__init__()
        self.opts = dict(DEFAULT, **(opts or {}))
        self.fa_family = fa_family
        self._pm = None
        self._cache_size = (0, 0)
        self._frame = None
        self._frame_key = None
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    def set_options(self, opts):
        new = dict(DEFAULT, **(opts or {}))
        if new != self.opts:
            self.opts = new
            self._pm = None
            self._ensure_cache()
            self.update()

    def _ensure_cache(self):
        dpr = self.devicePixelRatioF()
        if (self._pm is not None and self._pm.devicePixelRatio() == dpr
                and self.width() <= self._cache_size[0]
                and self.height() <= self._cache_size[1]):
            return
        screen = self.screen()
        area = screen.size() if screen else None
        # Reserve a monitor-sized canvas so ordinary resizing needs no rebuild.
        # Extra space grows in blocks, without shrinking or moving existing art.
        w = max(REFERENCE_W, area.width() if area else 0, self.width(), self._cache_size[0])
        h = max(REFERENCE_H, area.height() if area else 0, self.height(), self._cache_size[1])
        w, h = math.ceil(w / 512) * 512, math.ceil(h / 512) * 512
        self._pm = render(w, h, self.opts, self.fa_family, dpr)
        self._cache_size = (w, h)

    def resizeEvent(self, event):
        self._ensure_cache()
        super().resizeEvent(event)

    def paintEvent(self, event):
        self._ensure_cache()  # Also rebuilds once when monitor DPI changes.
        key = (self.width(), self.height(), self._pm.cacheKey(), self.devicePixelRatioF())
        if self._frame_key != key:
            dpr = self.devicePixelRatioF()
            frame = QPixmap(max(1, round(self.width()*dpr)), max(1, round(self.height()*dpr)))
            frame.setDevicePixelRatio(dpr)
            painter = QPainter(frame)
            painter.drawPixmap(QPointF(0, 0), self._pm)
            paint_glow(painter, self.width(), self.height(), self.opts)
            painter.end()
            self._frame, self._frame_key = frame, key
        p = QPainter(self)
        p.drawPixmap(QPointF(0, 0), self._frame)
        p.end()
