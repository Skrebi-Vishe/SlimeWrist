"""Small drawings for the help page: the height row and the foot tracker floor check.

They repeat the pictures from the setup guide, so the help and the guide show the same thing.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from .common import BOLD, INK, MUTED, font, qcolor

RADIUS = 10
INSET = theme.BG  # a step darker than the card
LEFT = Qt.AlignmentFlag.AlignLeft
RIGHT = Qt.AlignmentFlag.AlignRight
CENTER = Qt.AlignmentFlag.AlignCenter
VCENTER = Qt.AlignmentFlag.AlignVCenter


def _pen(color, width=2.2):
    return QPen(
        qcolor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin
    )


def _panel(p, box, border=theme.BORDER):
    p.setPen(QPen(qcolor(border), 1))
    p.setBrush(qcolor(INSET))
    p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)


def _text(p, box, text, color, size=13, weight=BOLD, align=CENTER):
    p.setPen(qcolor(color))
    p.setFont(font(size, weight))
    p.drawText(box, align, text)


class HeightRow(QWidget):
    """The «User Real Height» row as SlimeVR shows it: both values almost the same."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(300, 52)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        _panel(p, box)
        mid = box.center().y()
        tick = QPainterPath(QPointF(14, mid))
        tick.lineTo(18, mid + 4)
        tick.lineTo(26, mid - 4)
        p.setPen(_pen(theme.GREEN))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(tick)
        col = 84  # one value column
        name = QRectF(34, box.top(), box.width() - 46 - 2 * col, box.height())
        _text(p, name, "User Real Height", INK, 14, align=LEFT | VCENTER)
        values = (("Рекомендуемое", "1,88 м"), ("Текущее", "1,89 м"))
        for i, (label, value) in enumerate(values):
            x = box.right() - 12 - (2 - i) * col
            _text(p, QRectF(x, mid - 19, col, 17), label, MUTED, 11, QFont.Weight.Normal, RIGHT | VCENTER)
            _text(p, QRectF(x, mid, col, 19), value, INK, 14, align=RIGHT | VCENTER)
        p.end()


class FloorCheck(QWidget):
    """Three foot tracker axes against the floor: too high, right, too low."""

    CASES = (("Слишком высоко", -1), ("Правильно", 0), ("Слишком низко", 1))
    GAP = 8
    LABEL = 34

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(128)

    def sizeHint(self):
        return QSize(300, 128)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = (self.width() - 2 * self.GAP) / 3
        for i, (label, where) in enumerate(self.CASES):
            box = QRectF(i * (w + self.GAP), 0, w, self.height())
            self._case(p, box, label, where)
        p.end()

    def _case(self, p, box, label, where):
        good = where == 0
        color = theme.GREEN if good else theme.RED
        _panel(p, box, theme.GREEN if good else theme.BORDER)
        art = QRectF(box.left() + 8, box.top() + 8, box.width() - 16, box.height() - 16 - self.LABEL)
        floor_y = art.top() + art.height() * 0.62
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(MUTED, 30))
        p.drawRect(QRectF(art.left(), floor_y, art.width(), art.bottom() - floor_y))
        p.setPen(QPen(qcolor(MUTED, 170), 2))
        p.drawLine(QPointF(art.left(), floor_y), QPointF(art.right(), floor_y))
        size = min(art.width() * 0.32, 30.0)  # half width of the axis lines
        cx = art.center().x() - size * 0.15
        cy = {-1: art.top() + art.height() * 0.24, 0: floor_y - 6, 1: floor_y + art.height() * 0.2}[where]
        p.setPen(_pen(color))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(cx, cy), size * 0.75, size * 0.2)
        p.drawLine(QPointF(cx - size, cy), QPointF(cx + size, cy))
        p.drawLine(QPointF(cx, cy - size * 0.6), QPointF(cx, cy + size * 0.6))
        if where:
            ax = cx + size + 10
            tip, tail = (
                (cy - size * 0.5, cy + size * 0.5) if where < 0 else (cy + size * 0.5, cy - size * 0.5)
            )
            head = 5 if where > 0 else -5
            p.drawLine(QPointF(ax, tail), QPointF(ax, tip))
            p.drawLine(QPointF(ax - 5, tip - head), QPointF(ax, tip))
            p.drawLine(QPointF(ax + 5, tip - head), QPointF(ax, tip))
        cap = QRectF(box.left() + 4, box.bottom() - 8 - self.LABEL, box.width() - 8, self.LABEL)
        p.setPen(qcolor(color))
        p.setFont(font(13, BOLD))
        p.drawText(cap, CENTER.value | Qt.TextFlag.TextWordWrap.value, label)  # int flags: two enum types
