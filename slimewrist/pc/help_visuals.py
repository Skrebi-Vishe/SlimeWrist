# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Small drawings for the help page: the height row and the foot tracker floor check.

They repeat the pictures from the setup guide, so the help and the guide show the same thing.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from .. import theme
from ..i18n import tr
from .common import BOLD, INK, MUTED, font, qcolor

RADIUS = 4  # pictures inside a card: the control radius (see style.py)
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
    """The «User Real Height» row as SlimeVR shows it: both values almost the same.

    One line per value, so it fits a narrow help card.
    """

    VALUES = ((tr("Рекомендуемое"), tr("1,88\u202fм")), (tr("Текущее"), tr("1,89\u202fм")))

    def __init__(self):
        super().__init__()
        self.setFixedHeight(96)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(260, 96)

    def minimumSizeHint(self):
        return QSize(200, 96)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        _panel(p, box)
        top = 22.0  # centre of the first line
        tick = QPainterPath(QPointF(14, top))
        tick.lineTo(18, top + 4)
        tick.lineTo(26, top - 4)
        p.setPen(_pen(theme.ACCENT))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(tick)
        _text(
            p, QRectF(34, top - 10, box.width() - 46, 20), "User Real Height", INK, 14, align=LEFT | VCENTER
        )
        for i, (label, value) in enumerate(self.VALUES):
            line = QRectF(34, 42 + i * 22, box.width() - 46, 20)
            _text(p, line, label, MUTED, 13, QFont.Weight.Normal, LEFT | VCENTER)
            _text(p, line, value, INK, 14, align=RIGHT | VCENTER)
        p.end()


class FloorCheck(QWidget):
    """Three foot tracker axes against the floor: too high, right, too low."""

    CASES = ((tr("Слишком высоко"), -1), (tr("Правильно"), 0), (tr("Слишком низко"), 1))
    GAP = 8
    LABEL = 34

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(128)

    def sizeHint(self):
        return QSize(260, 128)

    def minimumSizeHint(self):
        return QSize(210, 128)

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
        color = theme.ACCENT if good else theme.RED
        _panel(p, box, theme.ACCENT if good else theme.BORDER)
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
