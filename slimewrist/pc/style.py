"""Design tokens and small painted controls of the PC window.

One spacing step runs through the whole window: ``S`` = 16 px between panels, inside
panels and at the window edges; ``s`` = 8 px between controls inside one row.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QSizePolicy

from .common import draw_icon, font, qcolor, screen_ratio, ui_pixmap

S, s = 16, 8
TOP = 48  # height of the brand row and of the strip with the window buttons
RADIUS, RADIUS_CONTROL = 10, 6
CONTROL_H = 32

SIDE = "#0F151E"
CARD = "#19212D"
INK = "#E9EEF5"
SOFT = "#C3CEDD"
MUTED = "#8E9CB0"
FAINT = "#8391A6"
ACCENT = "#6CC6F0"
ON_ACCENT = "#071722"
RED = "#F39497"
LINE = ("#FFFFFF", 17)  # colour, alpha
LINE2 = ("#FFFFFF", 26)
INSET = ("#000000", 56)

MEDIUM = QFont.Weight.Medium
SEMI = QFont.Weight.DemiBold

TONE = {  # info bar: colour of the icon, the tint and the border
    "bad": "#F39497",
    "warn": "#F2C27C",
    "cold": "#86BCFF",
    "info": "#6CC6F0",
    "ok": "#6FDCB2",
}

NBSP = " "  # narrow no-break space: «30,9 °C», «94 %»


def temp_text(value):
    """Russian style: decimal comma and a narrow space before the unit."""
    return "—" if value is None else f"{value:.1f}".replace(".", ",") + f"{NBSP}°C"


def pct_text(value):
    return "—" if value is None else f"{value}{NBSP}%"


def text_width(text, f):
    return QFontMetrics(f).horizontalAdvance(text)


def paint_panel(p, rect, fill=CARD, line=LINE, radius=RADIUS):
    """The one panel look: same fill, 1 px border and radius everywhere."""
    p.setPen(QPen(qcolor(*line), 1))
    p.setBrush(QColor(fill) if isinstance(fill, str) else fill)
    p.drawRoundedRect(QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


class Panel(QFrame):
    """A plain panel; children are laid out inside with padding ``S``."""

    def __init__(self, fill=CARD):
        super().__init__()
        self.fill = fill
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_panel(p, self.rect(), self.fill)
        p.end()


class Button(QAbstractButton):
    """A 32 px command button: optional icon, text and a grey second word.

    ``kind``: "primary" (accent fill), "normal", "ghost" (no border) or "segment"
    (part of a ``ButtonGroup``: the group draws the frame).
    """

    def __init__(self, text="", icon=None, kind="normal", sub=""):
        super().__init__()
        self.icon_name, self.kind, self.sub = icon, kind, sub
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(CONTROL_H)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_content(self, text, icon=None, sub=""):
        if (text, icon, sub) != (self.text(), self.icon_name, self.sub):
            self.setText(text)
            self.icon_name, self.sub = icon, sub
            self.updateGeometry()
            self.update()

    def _font(self):
        return font(13, SEMI if self.kind == "primary" else MEDIUM)

    def sizeHint(self):
        w = 24 + text_width(self.text(), self._font())
        if self.icon_name:
            w += 15 + s
        if self.sub:
            w += s + text_width(self.sub, font(13))
        return QSize(w, CONTROL_H)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        hover = self.underMouse() and self.isEnabled()
        down = self.isDown()
        if self.kind == "primary":
            fill = QColor(ACCENT).lighter(112 if hover else 100) if not down else QColor(ACCENT).darker(110)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
            ink = ON_ACCENT
        else:
            alpha = 14 + (12 if hover else 0) + (10 if down else 0)
            if self.kind in ("normal", "ghost"):
                p.setPen(QPen(qcolor(*LINE2), 1) if self.kind == "normal" else Qt.PenStyle.NoPen)
                p.setBrush(qcolor("#FFFFFF", alpha))
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS_CONTROL, RADIUS_CONTROL)
            elif hover or down:  # segment: the group draws the frame and the base fill
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor("#FFFFFF", alpha - 14))
                p.drawRect(r)
            ink = INK
        if not self.isEnabled():
            p.setOpacity(0.4)
        if self.hasFocus() and self.focusPolicy() != Qt.FocusPolicy.NoFocus:
            p.setPen(QPen(QColor(ACCENT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), RADIUS_CONTROL - 1, RADIUS_CONTROL - 1)
        x = 12.0
        if self.icon_name:
            pm = ui_pixmap(self.icon_name, ink if self.kind == "primary" else SOFT, 15, screen_ratio(self))
            draw_icon(p, x, (self.height() - 15) / 2, pm)
            x += 15 + s
        f = self._font()
        p.setFont(f)
        p.setPen(QColor(ink))
        w = text_width(self.text(), f)
        p.drawText(QRectF(x, 0, w + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self.sub:
            p.setFont(font(13))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(x + w + s, 0, self.width(), self.height()), Qt.AlignmentFlag.AlignVCenter, self.sub
            )
        p.end()


class ButtonGroup(QFrame):
    """Buttons joined into one framed strip with 1 px dividers (the reset commands)."""

    def __init__(self, buttons):
        super().__init__()
        from PySide6.QtWidgets import QHBoxLayout

        self.buttons = buttons
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(1)
        for b in buttons:
            b.kind = "segment"
            b.setFixedHeight(CONTROL_H - 2)
            lay.addWidget(b)
        self.setFixedHeight(CONTROL_H)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(*LINE2), 1))
        p.setBrush(qcolor("#FFFFFF", 14))
        p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        p.setPen(QPen(qcolor(*LINE2), 1))
        for b in self.buttons[1:]:
            if b.isVisible():
                x = b.geometry().left() - 0.5
                p.drawLine(QPointF(x, 1), QPointF(x, self.height() - 1))
        p.end()


class IconButton(QAbstractButton):
    """A square 32 px button with one icon (the info bar's close button)."""

    def __init__(self, icon, tip):
        super().__init__()
        self.icon_name = icon
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(CONTROL_H, CONTROL_H)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 16))
            p.drawRoundedRect(QRectF(self.rect()), RADIUS_CONTROL, RADIUS_CONTROL)
        if self.icon_name == "close":
            p.setPen(QPen(QColor(MUTED), 1.2))
            c = QPointF(self.width() / 2, self.height() / 2)
            p.drawLine(c + QPointF(-4.5, -4.5), c + QPointF(4.5, 4.5))
            p.drawLine(c + QPointF(4.5, -4.5), c + QPointF(-4.5, 4.5))
        else:
            pm = ui_pixmap(self.icon_name, MUTED, 15, screen_ratio(self))
            draw_icon(p, (self.width() - 15) / 2, (self.height() - 15) / 2, pm)
        p.end()


class Segments(QFrame):
    """A small two-way switch: «Список | Плитки» (26 px inside a 2 px inset)."""

    changed = Signal(str)

    def __init__(self, options, value):
        super().__init__()
        self.options, self.value, self._hover = options, value, None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(32)
        f = font(12, MEDIUM)
        self._widths = [text_width(label, f) + 20 for _k, label in options]
        self.setFixedWidth(sum(self._widths) + 2 * (len(options) - 1) + 6)

    def set_value(self, value):
        if value != self.value:
            self.value = value
            self.update()

    def _boxes(self):
        x, out = 3.0, []
        for w in self._widths:
            out.append(QRectF(x, 3, w, self.height() - 6))
            x += w + 2
        return out

    def mouseMoveEvent(self, e):
        hit = next((i for i, b in enumerate(self._boxes()) if b.contains(e.position())), None)
        if hit != self._hover:
            self._hover = hit
            self.update()

    def leaveEvent(self, _e):
        self._hover = None
        self.update()

    def mousePressEvent(self, e):
        for (key, _label), box in zip(self.options, self._boxes()):
            if box.contains(e.position()) and key != self.value:
                self.value = key
                self.update()
                self.changed.emit(key)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(*LINE), 1))
        p.setBrush(qcolor(*INSET))
        p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        p.setFont(font(12, MEDIUM))
        for i, ((key, label), box) in enumerate(zip(self.options, self._boxes())):
            on = key == self.value
            if on or i == self._hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor("#FFFFFF", 23 if on else 10))
                p.drawRoundedRect(box, 4, 4)
            p.setPen(QColor(INK if on else MUTED))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        p.end()


def paint_pill(p, x, cy, text, color):
    """«● Готов»: 22 px tall, tinted background, coloured dot and text. Returns its width."""
    f = font(12, SEMI)
    w = 9 + 6 + 6 + text_width(text, f) + 9
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qcolor(color, 26))
    p.drawRoundedRect(QRectF(x, cy - 11, w, 22), 11, 11)
    p.setBrush(QColor(color))
    p.drawEllipse(QRectF(x + 9, cy - 3, 6, 6))
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRectF(x + 21, cy - 11, w - 21, 22), Qt.AlignmentFlag.AlignVCenter, text)
    return w


def paint_avatar(p, center, size, look, icon_size):
    """Body-part icon on a soft circle in the tracker's colour."""
    from .common import body_pixmap

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qcolor(look.color, 31))
    p.drawEllipse(center, size / 2, size / 2)
    if look.icon:
        pm = body_pixmap(look.icon, look.color, icon_size, screen_ratio(p.device()))
        draw_icon(p, center.x() - icon_size / 2, center.y() - icon_size / 2, pm)


def paint_battery(p, right, cy, value, color):
    """«▭ 94 %» right-aligned at ``right``."""
    f = font(13)
    text = pct_text(value)
    tw = text_width(text, f)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(QRectF(right - tw, cy - 10, tw + 1, 20), Qt.AlignmentFlag.AlignVCenter, text)
    if value is None:
        return
    x = right - tw - 7 - 19
    body = QRectF(x + 0.75, cy - 5 + 0.75, 19 - 1.5, 10 - 1.5)
    p.setPen(QPen(qcolor(color, 217), 1.5))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(body, 2.5, 2.5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(qcolor(color, 217))
    p.drawRoundedRect(QRectF(x + 2.25, cy - 2.75, max(2.0, 13 * value / 100), 5.5), 1, 1)
