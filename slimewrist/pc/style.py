# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Design tokens and small painted controls of the PC window.

One spacing step runs through the whole window: ``S`` = 16 px between panels, inside
panels and at the window edges; ``s`` = 8 px between controls inside one row.
"""

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QSizePolicy, QWidget

from .. import theme
from .common import KeyFocus, draw_icon, focus_ring, font, qcolor, screen_ratio, ui_pixmap

S, s = 16, 8
TOP = 48  # height of the brand row and of the strip with the window buttons
# Corner radii, after Windows 11 (8 px for surfaces, 4 px for controls) and the nesting rule
# «inner radius = outer radius − the gap between them», never less than 2 px:
#   RADIUS 8 — panels, cards, the update notice; RADIUS_CONTROL 4 — buttons, fields, rows and
#   tiles inside a card; RADIUS_INNER 2 — a part inside a control (the chosen segment).
# Pills (state, toggles, counters) and circles stay fully round.
RADIUS, RADIUS_CONTROL, RADIUS_INNER = 8, 4, 2
CONTROL_H = 32

# Colours come from theme.py, the one palette of the app (VR and PC).
CARD = theme.PC_CARD
INK = theme.PC_INK
SOFT = theme.PC_SOFT
MUTED = theme.PC_MUTED
FAINT = theme.PC_FAINT
ACCENT = theme.ACCENT
ON_ACCENT = theme.ON_ACCENT
# the left panel of «Настройки» and «Справка»: one width, so the pages do not jump
SECTION_PANEL_W = 300
WELL = "#222C3A"  # a setting control: a step lighter than the card, like a field, not a hole
RED = theme.RED
LINE = ("#FFFFFF", 17)  # colour, alpha
LINE2 = ("#FFFFFF", 26)
INSET = ("#000000", 56)

MEDIUM = QFont.Weight.Medium
SEMI = QFont.Weight.DemiBold

# info bar: colour of the icon, the tint and the border — the PC palette: blue, amber, red
TONE = dict(theme.STATUS, ok=theme.ACCENT, cold=theme.RED, still=theme.AMBER)

NBSP = " "  # narrow no-break space: «30,9 °C», «94 %»


def temp_text(value):
    """Russian style: decimal comma and a narrow space before the unit."""
    return "—" if value is None else f"{value:.1f}".replace(".", ",") + f"{NBSP}°C"


def pct_text(value):
    return "—" if value is None else f"{value}{NBSP}%"


def of_trackers(n):
    """«из 1 трекера», «из 5 трекеров», «из 21 трекера» (genitive after «из»)."""
    return f"из {n} трекера" if n % 10 == 1 and n % 100 != 11 else f"из {n} трекеров"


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


class Button(KeyFocus, QAbstractButton):
    """A 32 px command button: optional icon, text and a grey second word.

    ``kind``: "primary" (accent fill), "normal", "ghost" (no border) or "segment"
    (part of a ``ButtonGroup``: the group draws the frame).
    """

    def __init__(self, text="", icon=None, kind="normal", sub="", height=CONTROL_H):
        super().__init__()
        self.icon_name, self.kind, self.sub = icon, kind, sub
        self.compact = False  # a narrow window: the icon alone, the name in the tooltip
        self.count = None  # seconds of a running countdown: drawn in the icon's place
        self.big = height >= 40  # the page's main commands: larger text, icon and padding
        self.setText(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_content(self, text, icon=None, sub=""):
        if (text, icon, sub) != (self.text(), self.icon_name, self.sub):
            self.setText(text)
            self.icon_name, self.sub = icon, sub
            self.updateGeometry()
            self.update()

    def _font(self):
        return font(14 if self.big else 13, SEMI if self.kind == "primary" else MEDIUM)

    def _pad(self):
        return 18 if self.big else 12

    def _icon(self):
        return 16 if self.big else 15

    def set_compact(self, on):
        on = bool(on and self.icon_name)
        if on != self.compact:
            self.compact = on
            self.updateGeometry()
            self.update()

    def set_count(self, n):
        if n != self.count:
            self.count = n
            self.update()

    def sizeHint(self):
        if self.compact:
            return QSize(self.height(), self.height())  # a square with the icon in the middle
        w = 2 * self._pad() + text_width(self.text(), self._font())
        if self.icon_name:
            w += self._icon() + s
        if self.sub:
            w += s + text_width(self.sub, font(13))
        return QSize(w, self.height())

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
            if self.count is not None:  # the running command: lit, like the pressed key in VR
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor(ACCENT, 46))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), RADIUS_CONTROL, RADIUS_CONTROL)
        if not self.isEnabled() and self.count is None:
            p.setOpacity(0.4)
        if self.key_ring() and self.focusPolicy() != Qt.FocusPolicy.NoFocus:
            focus_ring(p, r, RADIUS_CONTROL)
        x = float(self._pad())
        if self.icon_name and self.count is not None:
            # the seconds take the icon's place: the button keeps its size, nothing jumps
            size = self._icon() + (2 if self.compact else 0)
            cf = font(15 if self.big else 14, SEMI)
            p.setFont(cf)
            p.setPen(QColor(ink if self.kind == "primary" else ACCENT))
            num = str(self.count)
            nw = max(size, text_width(num, cf))
            cx = self.width() / 2 if self.compact else x + size / 2
            p.drawText(QRectF(cx - nw / 2 - 2, 0, nw + 4, self.height()), Qt.AlignmentFlag.AlignCenter, num)
            if self.compact:
                p.end()
                return
            x += size + s
        elif self.icon_name:
            size = self._icon() + (2 if self.compact else 0)
            color = ink if self.kind == "primary" or self.compact else SOFT
            pm = ui_pixmap(self.icon_name, color, size, screen_ratio(self))
            if self.compact:
                draw_icon(p, (self.width() - size) / 2, (self.height() - size) / 2, pm)
                p.end()
                return
            draw_icon(p, x, (self.height() - size) / 2, pm)
            x += size + s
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

    def __init__(self, buttons, height=CONTROL_H):
        super().__init__()
        from PySide6.QtWidgets import QHBoxLayout

        self.buttons = buttons
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(1)
        for b in buttons:
            b.kind = "segment"
            b.setFixedHeight(height - 2)
            lay.addWidget(b)
        self.setFixedHeight(height)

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


class IconButton(KeyFocus, QAbstractButton):
    """A square 32 px button with one icon (the info bar's close button)."""

    def __init__(self, icon, tip):
        super().__init__()
        self.icon_name = icon
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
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
        if self.key_ring():
            focus_ring(p, QRectF(self.rect()), RADIUS_CONTROL)
        p.end()


class Segments(KeyFocus, QFrame):
    """A small two-way switch: «Список | Плитки» (26 px inside a 2 px inset).

    Keyboard: Tab reaches it, ← and → move the choice (like Windows' segmented control).
    """

    changed = Signal(object)  # the option key: str or int

    def __init__(self, options, value, height=32, min_w=64.0):
        super().__init__()
        self.options, self.value, self._hover = options, value, None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(" / ".join(label for _k, label in options))
        self.setFixedHeight(height)
        self.size_ = 13 if height >= 36 else 12
        f = font(self.size_, SEMI)
        pad = 28 if height >= 36 else 20
        self._widths = [max(min_w, text_width(label, f) + pad) for _k, label in options]
        self.setFixedWidth(round(sum(self._widths) + 2 * (len(options) - 1) + 8))

    def set_value(self, value):
        if value != self.value:
            self.value = value
            self.update()

    def _boxes(self):
        x, out = 4.0, []
        for w in self._widths:
            out.append(QRectF(x, 4, w, self.height() - 8))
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

    def _choose(self, key):
        if key != self.value:
            self.value = key
            self.update()
            self.changed.emit(key)

    def mousePressEvent(self, e):
        for (key, _label), box in zip(self.options, self._boxes()):
            if box.contains(e.position()):
                self._choose(key)

    def keyPressEvent(self, e):
        step = {Qt.Key.Key_Left: -1, Qt.Key.Key_Right: 1}.get(e.key())
        keys = [k for k, _label in self.options]
        if step and self.value in keys:
            self._key_focus = True
            self._choose(keys[max(0, min(len(keys) - 1, keys.index(self.value) + step))])
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        # the same dark well as every setting control; the chosen part filled with the app's
        # colour, like the toggles, so «what is on» reads the same everywhere
        p.setPen(QPen(qcolor("#FFFFFF", 18), 1))
        p.setBrush(QColor(WELL))
        p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        for i, ((key, label), box) in enumerate(zip(self.options, self._boxes())):
            on = key == self.value
            p.setPen(Qt.PenStyle.NoPen)
            if on:
                p.setBrush(QColor(ACCENT))
                p.drawRoundedRect(box, RADIUS_INNER, RADIUS_INNER)
            elif i == self._hover:
                p.setBrush(qcolor("#FFFFFF", 12))
                p.drawRoundedRect(box, RADIUS_INNER, RADIUS_INNER)
            p.setFont(font(self.size_, SEMI if on else MEDIUM))
            p.setPen(QColor(ON_ACCENT if on else SOFT))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, label)
        if self.key_ring():
            focus_ring(p, QRectF(self.rect()), RADIUS_CONTROL)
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


class TabBar(QWidget):
    """Section tabs across the whole width (Windows 11 / Steam): 44 px tall, 14 px text,
    the open tab in white with an accent bar underneath, the others grey; a line under all.

    Big targets that read as navigation, not as a small option switch like ``Segments``.
    """

    changed = Signal(object)
    H = 44

    def __init__(self, titles, current=0):
        super().__init__()
        self.setFixedHeight(self.H)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.tabs = []
        for i, title in enumerate(titles):
            t = _Tab(title, lambda _c=False, n=i: self.choose(n))  # clicked() passes «checked» first
            self.tabs.append(t)
            lay.addWidget(t, 1)
        self.set_value(current)

    def choose(self, n):
        if n != self.value:
            self.set_value(n)
            self.changed.emit(n)

    def set_value(self, n):
        self.value = n
        for i, t in enumerate(self.tabs):
            t.on = i == n
            t.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), qcolor(*LINE))
        p.end()


class _Tab(KeyFocus, QAbstractButton):
    def __init__(self, title, on_click):
        super().__init__()
        self.setText(title)
        self.setAccessibleName(title)
        self.on = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumWidth(120)
        # a QAbstractButton has no size hint of its own and a fixed vertical policy:
        # without this height the tabs were 0 px tall — invisible and impossible to click
        self.setFixedHeight(TabBar.H)
        self.clicked.connect(on_click)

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
        if self.underMouse() and not self.on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 10))
            p.drawRoundedRect(r.adjusted(2, 2, -2, -4), RADIUS_CONTROL, RADIUS_CONTROL)
        p.setFont(font(14, SEMI if self.on else MEDIUM))
        p.setPen(QColor(INK if self.on else MUTED))
        p.drawText(r.adjusted(0, 0, 0, -2), Qt.AlignmentFlag.AlignCenter, self.text())
        if self.on:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(QRectF(16, r.height() - 3, r.width() - 32, 3), 1.5, 1.5)
        if self.key_ring():
            focus_ring(p, r.adjusted(0, 0, 0, -4), RADIUS_CONTROL)
        p.end()
