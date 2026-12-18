# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Overview page: title and commands, the info bar, four summary cards, the trackers
table and the selected tracker's details. Every gap is ``S``."""

import math
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QBoxLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..i18n import tk, tr, trn
from ..looks import PC_KIND, Look, advice, minutes_up
from ..model import MIN_WARMUP
from ..steamvr_devices import fmt_left
from .common import (
    KeyFocus,
    draw_device_badge,
    draw_icon,
    drop_focus,
    elide,
    focus_ring,
    font,
    qcolor,
    screen_ratio,
    ui_pixmap,
)
from .style import (
    CARD,
    FAINT,
    INK,
    MEDIUM,
    MUTED,
    NBSP,
    RADIUS,
    RADIUS_CONTROL,
    SEMI,
    SOFT,
    Button,
    ButtonGroup,
    Panel,
    S,
    paint_avatar,
    paint_panel,
    pct_text,
    s,
    temp_text,
    text_width,
)
from .tracker_table import TrackersPanel
from .trackers import EmptyState

ACCENT, AMBER, RED = theme.ACCENT, theme.AMBER, theme.RED

JOB_BUTTON = {  # which command button counts the seconds of a running job
    tr("Полный сброс"): "full",
    tr("Сброс поворота"): "yaw",
    tr("Калибровка Body"): "mount",
    tr("Калибровка Feet"): "feet",
}


def label(text, size, color, weight=None):
    w = QLabel(text)
    w.setFont(font(size, weight) if weight is not None else font(size))
    w.setStyleSheet(f"color:{color}; background:transparent;")
    return w


# ---------------------------------------------------------------- notices

# the notice looks like the page's cards; only its icon carries the colour
NOTICE_ICON = {
    "bad": "#D96B6B",
    "cold": "#D96B6B",
    "warn": AMBER,
    "info": ACCENT,
    "calm": ACCENT,
    "ok": ACCENT,
}
NOTICE_INK, NOTICE_SOFT = "#E5E7EB", "#8B92A5"


class CloseButton(KeyFocus, QAbstractButton):
    """«×» without a frame; its background fades in on hover."""

    def __init__(self, tip):
        super().__init__()
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedSize(28, 28)
        self.level = 0.0
        self.anim = QVariantAnimation(self, duration=150)
        self.anim.valueChanged.connect(self._set_level)

    def _set_level(self, v):
        self.level = float(v)
        self.update()

    def _fade(self, to):
        self.anim.stop()
        self.anim.setStartValue(self.level)
        self.anim.setEndValue(to)
        self.anim.start()

    def enterEvent(self, e):
        self._fade(1.0)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._fade(0.0)
        super().leaveEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.level > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", int(20 * self.level)))
            p.drawRoundedRect(QRectF(self.rect()), RADIUS_CONTROL, RADIUS_CONTROL)
        ink = QColor(NOTICE_INK)
        ink.setAlphaF(0.6 + 0.4 * self.level)
        p.setPen(QPen(ink, 1.4))
        c = QPointF(self.width() / 2, self.height() / 2)
        p.drawLine(c + QPointF(-4.5, -4.5), c + QPointF(4.5, 4.5))
        p.drawLine(c + QPointF(4.5, -4.5), c + QPointF(-4.5, 4.5))
        if self.key_ring():
            focus_ring(p, QRectF(self.rect()), RADIUS_CONTROL)
        p.end()


class NoticeText(QWidget):
    """The message in one line: the main part in light text, then the hint in muted text.
    When room runs out the hint is shortened with «…», never cut mid-letter."""

    GAP = 8

    def __init__(self):
        super().__init__()
        self.bold, self.rest = "", ""
        self.f_bold, self.f_rest = font(13, MEDIUM), font(13)

    def set_text(self, bold, rest):
        if (bold, rest) != (self.bold, self.rest):
            self.bold, self.rest = bold, rest
            self.updateGeometry()
            self.update()

    def _widths(self):
        wb = text_width(self.bold, self.f_bold)
        wr = text_width(self.rest, self.f_rest) if self.rest else 0
        return wb, wr

    def sizeHint(self):
        wb, wr = self._widths()
        return QSize(wb + (self.GAP + wr if wr else 0) + 2, 20)

    def minimumSizeHint(self):
        wb = min(self._widths()[0], 240)
        return QSize(wb + 2, 20)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        h, w = self.height(), self.width()
        wb = text_width(self.bold, self.f_bold)
        p.setFont(self.f_bold)
        p.setPen(QColor(NOTICE_INK))
        p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignVCenter, elide(self.bold, self.f_bold, w))
        room = w - wb - self.GAP
        if self.rest and room > 24:
            p.setFont(self.f_rest)
            p.setPen(QColor(NOTICE_SOFT))
            p.drawText(
                QRectF(wb + self.GAP, 0, room, h),
                Qt.AlignmentFlag.AlignVCenter,
                elide(self.rest, self.f_rest, room),
            )
        p.end()


class Notice(QWidget):
    """One notice: warning icon, the message (and a muted hint), close.

    Dark like the cards, with a faint tint and line of the icon's colour; light text."""

    def __init__(self, on_close):
        super().__init__()
        self.tone, self.key, self.index = "bad", "", None
        self.on_pick = None
        self.compact, self.closable = False, True
        lay = QHBoxLayout(self)
        # 40 px like the page's buttons, so it sits in the commands' row as their equal
        self.setFixedHeight(40)
        lay.setContentsMargins(14, 0, 6, 0)
        lay.setSpacing(10)
        self.icon = QLabel()
        self.icon.setFixedSize(16, 16)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self.text = NoticeText()
        lay.addWidget(self.text, 1)
        self.close_btn = CloseButton(tr("Скрыть"))
        self.close_btn.clicked.connect(lambda: on_close(self.key))
        lay.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_compact(self, on):
        """A narrow window: the icon alone in a 40 px square; the message in the tooltip."""
        self.compact = on
        self.text.setVisible(not on)
        self.close_btn.setVisible(not on and self.closable)
        if on:
            self.layout().setContentsMargins(12, 0, 12, 0)
            self.setFixedWidth(40)
        else:
            self.layout().setContentsMargins(14, 0, 6, 0)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)

    def set_message(self, key, tone, bold, rest, closable, index=None):
        self.key, self.index, self.closable = key, index, closable
        if tone != self.tone or self.icon.pixmap().isNull():
            self.tone = tone
            pm = ui_pixmap(
                "help_wifi" if tone == "off" else "warning" if tone in ("bad", "warn", "cold") else "refresh",
                NOTICE_ICON.get(tone, ACCENT),
                16,
                screen_ratio(self),
            )
            self.icon.setPixmap(pm)
        self.text.set_text(bold, rest)
        self.setAccessibleName(f"{bold} {rest}".strip())
        self.setToolTip(f"{bold}. {rest}".strip(". ") if rest else bold)  # a long list may not fit
        self.close_btn.setVisible(closable and not self.compact)
        self.setCursor(Qt.CursorShape.PointingHandCursor if index is not None else Qt.CursorShape.ArrowCursor)
        self.update()

    def mousePressEvent(self, e):
        if self.index is not None and self.on_pick:
            self.on_pick(self.index)
        super().mousePressEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # the cards' dark fill with a faint tint of the icon's colour, and a soft line of it
        tint = QColor(NOTICE_ICON.get(self.tone, ACCENT))
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(CARD))
        p.drawRoundedRect(rect, RADIUS, RADIUS)
        tint.setAlpha(22)
        p.setBrush(tint)
        tint.setAlpha(80)
        p.setPen(QPen(tint, 1))
        p.drawRoundedRect(rect, RADIUS, RADIUS)
        p.end()


class Notices(QWidget):
    """The notices after the commands, at most 560 px wide, stacked 6 px apart.
    Hidden when there are none."""

    MAX_W = 560  # room for «Не на связи: <name>» and its hint on one line

    def __init__(self, on_close, on_pick):
        super().__init__()
        self.on_close, self.on_pick = on_close, on_pick
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)
        self.setMaximumWidth(self.MAX_W)
        self.items: list[Notice] = []
        self.shown = None
        self.compact = False

    def set_compact(self, on):
        if on != self.compact:
            self.compact = on
            for n in self.items:
                n.set_compact(on)
        self.hide()

    def show_messages(self, msgs):
        """msgs: list of (key, tone, bold, rest, closable, tracker index)."""
        msgs = list(msgs)
        if msgs == self.shown:
            return
        self.shown = msgs
        while len(self.items) < len(msgs):
            n = Notice(self.on_close)
            n.on_pick = self.on_pick
            n.set_compact(self.compact)
            self.items.append(n)
            self.lay.addWidget(n)
        for n, m in zip(self.items, msgs):
            n.set_message(*m)
        for i, n in enumerate(self.items):
            if i >= len(msgs):
                drop_focus(n)  # its «×» was just clicked: no keyboard ring on the next control
            n.setVisible(i < len(msgs))
        if not msgs:
            drop_focus(self)
        self.setVisible(bool(msgs))


def notice_alerts(looks):
    """Problems for the notices, one per kind, with the tracker names:
    (key, tone, text, hint, first tracker index)."""
    out = []
    kinds = (
        (
            "off",
            "off",
            lambda lk: lk.kind == "off",
            tr("Не на связи"),
            (tr("Проверьте питание трекера."), tr("Проверьте питание трекеров.")),
            None,
        ),
        (
            "low",
            "warn",
            lambda lk: lk.low_bat,
            tr("Низкий заряд"),
            (tr("Зарядите трекер."), tr("Зарядите трекеры.")),
            "bat",
        ),
        (
            "cold",
            "cold",
            lambda lk: lk.kind == "cold",
            tr("Включены холодными"),
            (tr("Перезапустите в тепле."), tr("Перезапустите в тепле.")),
            None,
        ),
    )
    for key, tone, test, title, hints, extra in kinds:
        hit = [(i, lk) for i, lk in enumerate(looks) if test(lk)]
        if not hit:
            continue
        names = ", ".join(lk.name + (f" {lk.bat} %" if extra else "") for _i, lk in hit)
        hint = hints[1] if len(hit) > 1 else hints[0]
        out.append((f"{key}:{names}", tone, f"{title}: {names}", hint, hit[0][0]))
    return out


# ---------------------------------------------------------------- summary


class StatCard(QWidget):
    def __init__(self, icon, color, title):
        super().__init__()
        self.icon_name, self.color, self.title = icon, color, title
        self.value, self.sub, self.value_color = "—", "", INK
        self.setFixedHeight(68)
        self.setMinimumWidth(0)

    def set_value(self, value, sub, value_color=INK):
        if (value, sub, value_color) != (self.value, self.sub, self.value_color):
            self.value, self.sub, self.value_color = value, sub, value_color
            self.setAccessibleName(f"{self.title}: {value} {sub}")
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_panel(p, self.rect())
        cy = self.height() / 2
        box = QRectF(S, cy - 18, 36, 36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(self.color, 26))
        p.drawRoundedRect(box, RADIUS_CONTROL, RADIUS_CONTROL)
        draw_icon(
            p, box.left() + 9, box.top() + 9, ui_pixmap(self.icon_name, self.color, 18, screen_ratio(self))
        )
        x = box.right() + 12
        room = self.width() - x - S
        f = font(12)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(x, cy - 19, room, 16), Qt.AlignmentFlag.AlignVCenter, elide(self.title, f, room))
        fv = font(20, SEMI)
        p.setFont(fv)
        p.setPen(QColor(self.value_color))
        vw = text_width(self.value, fv)
        p.drawText(QRectF(x, cy - 3, vw + 2, 24), Qt.AlignmentFlag.AlignVCenter, self.value)
        if self.sub and vw + 4 < room:
            fs = font(13)
            p.setFont(fs)
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(x + vw + 4, cy - 3, room - vw - 4, 24),
                Qt.AlignmentFlag.AlignVCenter,
                elide(self.sub, fs, room - vw - 4),
            )
        p.end()


# ---------------------------------------------------------------- details


COLD = 15.0  # °C: a tracker switched on colder than this runs without temperature calibration


def chart_range(values):
    """Axis limits that fit the data: steps of 5 °C, at least 10 °C tall.

    A fixed 15–35 °C axis drew 27–29 °C as a flat line; this one shows the trend. The 15 °C
    line appears only when the data comes near it.
    """
    if not values:
        return 15.0, 35.0
    lo = math.floor((min(values) - 1) / 5) * 5
    hi = math.ceil((max(values) + 1) / 5) * 5
    if hi - lo < 10:
        hi = lo + 10
    return float(lo), float(hi)


class Chart(QWidget):
    """Temperature of the selected tracker with an axis that fits the data and the 15 °C line."""

    AXIS = 28

    def __init__(self):
        super().__init__()
        self.samples, self.color = (), ACCENT
        self.percent = False  # 2.0: a device's charge, 0–100 %, instead of a temperature
        self.cold_visible = False
        self.setMinimumHeight(72)  # a 700 px tall window must still fit the whole page

    def sizeHint(self):
        return QSize(240, 220)  # the height it takes when there is room; shrinks to 72 when not

    def set_data(self, samples, color):
        self.samples, self.color = tuple(samples), color
        self.update()

    def minutes(self):
        return minutes_up(self.samples[-1][0] - self.samples[0][0]) if len(self.samples) > 1 else 0

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        axis = 38 if self.percent else self.AXIS  # «100 %» is wider than «35°»
        left = axis + s
        area = QRectF(left, 8, self.width() - left, self.height() - 8 - 4 - 18)
        lo, hi = (0.0, 100.0) if self.percent else chart_range([v for _t, v in self.samples])
        self.cold_visible = not self.percent and lo <= COLD <= hi
        p.setFont(font(12))
        for frac, val in ((0.0, hi), (0.5, (lo + hi) / 2), (1.0, lo)):
            y = area.top() + area.height() * frac
            p.setPen(QColor(FAINT))
            p.drawText(
                QRectF(0, y - 9, axis, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"{val:g}{NBSP}%" if self.percent else f"{val:g}°",
            )
            if frac < 1:
                p.setPen(QPen(qcolor("#FFFFFF", 15), 1))
                p.drawLine(QPointF(area.left(), y + 0.5), QPointF(area.right(), y + 0.5))
        if self.cold_visible:
            y = area.top() + area.height() * (hi - COLD) / (hi - lo)
            y = min(y, area.bottom() - 1.5)  # on the bottom edge it must not hide in the axis
            pen = QPen(qcolor(MUTED, 200), 1.5)  # a reference line: grey, not another colour
            pen.setDashPattern([3, 3])
            p.setPen(pen)
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
        minutes = self.minutes()
        if len(self.samples) > 1:
            t0, t1 = self.samples[0][0], self.samples[-1][0]
            span = max(1.0, t1 - t0)
            pts = [
                QPointF(
                    area.left() + area.width() * (t - t0) / span,
                    area.top() + area.height() * (hi - max(lo, min(hi, v))) / (hi - lo),
                )
                for t, v in self.samples
            ]
            fill = QPainterPath(QPointF(pts[0].x(), area.bottom()))
            for pt in pts:
                fill.lineTo(pt)
            fill.lineTo(QPointF(pts[-1].x(), area.bottom()))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(self.color, 20))
            p.drawPath(fill)
            line = QPainterPath(pts[0])
            for pt in pts[1:]:
                line.lineTo(pt)
            p.setPen(
                QPen(
                    QColor(self.color),
                    2,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(line)
        else:
            p.setPen(QColor(MUTED))
            p.setFont(font(12))
            p.drawText(area, Qt.AlignmentFlag.AlignCenter, tr("Данные появятся через минуту"))
        p.setFont(font(12))
        p.setPen(QColor(FAINT))
        y = area.bottom() + 4
        labels = (
            (tr("−{m} мин", m=minutes), tr("−{m} мин", m=minutes // 2), tr("сейчас"))
            if minutes >= 2
            else ("", "", tr("сейчас"))
        )
        p.drawText(
            QRectF(area.left(), y, 100, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            labels[0],
        )
        p.drawText(QRectF(area.center().x() - 50, y, 100, 18), Qt.AlignmentFlag.AlignCenter, labels[1])
        p.drawText(
            QRectF(area.right() - 100, y, 100, 18),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            labels[2],
        )
        p.end()


class Legend(QWidget):
    def __init__(self):
        super().__init__()
        self.color = ACCENT
        self.cold = False  # show the 15 °C entry only when the chart draws that line
        self.text = tr("температура, °C")
        self.setFixedHeight(18)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setFont(font(12))
        x = 0.0
        entries = [(self.color, self.text)]
        if self.cold:
            entries.append((MUTED, tr("15 °C — холодный старт")))
        for color, text in entries:
            p.fillRect(QRectF(x, 8, 14, 2), QColor(color))
            p.setPen(QColor(MUTED))
            w = text_width(text, font(12))
            p.drawText(QRectF(x + 20, 0, w + 2, 18), Qt.AlignmentFlag.AlignVCenter, text)
            x += 20 + w + 16
        p.end()


class Fact(QWidget):
    """One cell of the 2×2 grid: grey label over a value, on an inset tile."""

    def __init__(self, title):
        super().__init__()
        self.title, self.value, self.color = title, "—", INK
        self.setFixedHeight(58)

    def set_value(self, value, color=INK):
        if (value, color) != (self.value, self.color):
            self.value, self.color = value, color
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor("#000000", 56))
        p.drawRoundedRect(QRectF(self.rect()), RADIUS_CONTROL, RADIUS_CONTROL)
        p.setFont(font(12))
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(12, 10, self.width() - 24, 16), Qt.AlignmentFlag.AlignVCenter, self.title)
        p.setFont(font(15, SEMI))
        p.setPen(QColor(self.color))
        p.drawText(QRectF(12, 28, self.width() - 24, 20), Qt.AlignmentFlag.AlignVCenter, self.value)
        p.end()


class Head(QWidget):
    """Avatar, name and state of the selected tracker."""

    def __init__(self):
        super().__init__()
        self.look = self.dev = None
        self.setFixedHeight(44)

    def set_look(self, look):
        self.look, self.dev = look, None
        self.update()

    def set_dev(self, dev):
        self.look, self.dev = None, dev
        self.update()

    def paintEvent(self, _e):
        if self.dev is not None:
            self._paint_dev()
            return
        if self.look is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_avatar(p, QPointF(22, 22), 44, self.look, 22)
        room = self.width() - 56
        f = font(15, SEMI)
        p.setFont(f)
        p.setPen(QColor(INK))
        p.drawText(QRectF(56, 2, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(self.look.name, f, room))
        f2 = font(13)
        p.setFont(f2)
        p.setPen(QColor(self.look.color))
        p.drawText(QRectF(56, 22, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(self.look.state, f2, room))
        p.end()

    def _paint_dev(self):
        dev = self.dev
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_device_badge(p, QPointF(22, 22), 44, dev, screen_ratio(self), 3.5)
        room = self.width() - 56
        f = font(15, SEMI)
        p.setFont(f)
        p.setPen(QColor(INK))
        p.drawText(QRectF(56, 2, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(dev.name, f, room))
        f2 = font(13)
        p.setFont(f2)
        p.setPen(QColor(dev.color if dev.bat is not None and dev.bat <= 35 else SOFT))
        p.drawText(QRectF(56, 22, room, 20), Qt.AlignmentFlag.AlignVCenter, elide(dev.state, f2, room))
        p.end()


class DetailPanel(Panel):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 0, 1, 1)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setFixedHeight(56)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(S - 1, 0, S - 1, 0)
        bl.addWidget(label(tr("Подробно"), 14, INK, SEMI))
        lay.addWidget(bar)
        line = QWidget()
        line.setFixedHeight(1)
        line.setStyleSheet("background: rgba(255,255,255,17);")
        lay.addWidget(line)
        body = QVBoxLayout()
        body.setContentsMargins(S - 1, S, S - 1, S - 1)
        body.setSpacing(S)
        self.head = Head()
        body.addWidget(self.head)
        grid = QGridLayout()
        grid.setSpacing(s)
        self.titles = (tr("Температура"), tr("Заряд"), tr("На связи"), tr("Хватит ещё"))
        self.facts = [Fact(t) for t in self.titles]
        for i, f in enumerate(self.facts):
            grid.addWidget(f, i // 2, i % 2)
        body.addLayout(grid)
        # what to do now: the facts say what is, this says what next
        self.advice = label("", 13, SOFT)
        self.advice.setWordWrap(True)
        body.addWidget(self.advice)
        chart = QVBoxLayout()  # title, chart and legend sit closer together: s
        chart.setSpacing(s)
        self.chart_title = label(tr("Температура за сеанс"), 12, MUTED)
        chart.addWidget(self.chart_title)
        self.chart = Chart()
        self.chart.setMaximumHeight(240)  # one line of a few degrees: a tall chart is mostly empty
        chart.addWidget(self.chart)
        self.legend = Legend()
        chart.addWidget(self.legend)
        body.addLayout(chart)
        body.addStretch(1)  # below the chart: free space, not a stretched empty chart
        lay.addLayout(body, 1)

    def _titles(self, titles):
        for f, t in zip(self.facts, titles):
            if f.title != t:
                f.title = t
                f.update()

    def set_device(self, dev, history, since_s):
        """2.0: the headset or a controller picked in the rail, in the place of a tracker."""
        self.head.set_dev(dev)
        self._titles((tr("Заряд"), tr("Хватит ещё"), tr("На связи"), tr("Источник")))
        low = dev.bat is not None and dev.bat <= 20
        bat = None if dev.bat is None else int(round(dev.bat))
        self.facts[0].set_value(pct_text(bat), RED if low else INK)
        left = dev.a[1] if dev.a and dev.a[1] else "—"
        self.facts[1].set_value(left, RED if low and left != "—" else INK)
        self.facts[2].set_value(fmt_left(since_s / 60) if since_s else "—")
        self.facts[3].set_value("SteamVR")
        charging = dev.progress == tr("заряжается")
        self.advice.setText(
            tr("Заряжается.")
            if charging
            else tr("Поставьте на зарядку после игры.")
            if low
            else ""
        )
        self._fit_advice()
        self.chart_title.setText(tr("Заряд за сеанс"))
        self.chart.percent = True
        self.chart.set_data(history, dev.color)
        self.legend.color, self.legend.cold, self.legend.text = dev.color, False, tr("заряд, %")
        self.legend.update()

    def set_look(self, look, low):
        self.head.set_look(look)
        self._titles(self.titles)
        self.chart_title.setText(tr("Температура за сеанс"))
        self.chart.percent = False
        self.legend.text = tr("температура, °C")
        self.facts[0].set_value(temp_text(look.temp))
        self.facts[1].set_value(pct_text(look.bat), RED if look.low_bat else INK)
        seen = getattr(look.row, "observed_seconds", 0)
        self.facts[2].set_value("—" if look.kind == "off" else tr("{m} мин", m=max(1, int(seen // 60))))
        # 2.0: how long the charge lasts, from how fast it drops (needs a few minutes of data)
        left = getattr(look, "left", None)
        self.facts[3].set_value(fmt_left(left) if left else "—", RED if left and left < 30 else INK)
        self.advice.setText(advice(look))
        self._fit_advice()
        self.chart.set_data(getattr(look.row, "history", ()), look.color)
        self.legend.color = look.color
        self.legend.cold = chart_range([v for _t, v in self.chart.samples])[0] <= COLD
        self.legend.update()

    ADVICE_MIN_H = 560  # below this the advice would squeeze the facts and the chart together

    def _fit_advice(self):
        self.advice.setVisible(bool(self.advice.text()) and self.height() >= self.ADVICE_MIN_H)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit_advice()


# ---------------------------------------------------------------- page


TIERS = (1100, 860)  # window widths where the overview steps down: wide → compact → narrow
TIER_SLACK = 24  # growing back needs this much more, so a width near a step does not flicker


def size_tier(w, tier=0):
    """0 wide, 1 compact (icons, no detail panel), 2 narrow (cards two by two). Shrinking
    steps down at TIERS; growing steps up only TIER_SLACK px later (hysteresis)."""
    down = sum(w < t for t in TIERS)
    up = sum(w < t + TIER_SLACK for t in TIERS)
    if down > tier:
        return down
    if up < tier:
        return up
    return tier


HC_IDS = ("hmd", "left", "right")  # wrist_panel.Dev ids of the headset and controllers


class Overview(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        self.picked, self.alert_i = 0, 0
        self.dev_picked = None  # 2.0: id of the headset or controller shown on the right
        self.tier = 0
        self.looks, self.alerts = [], []
        self.toast = ("", "calm", 0.0)  # text, tone, until (monotonic)
        self.job = None  # (label, end time) of the running reset countdown
        self.dismissed = set()  # notices the user closed; a changed notice has a new key and shows again
        self.started = time.monotonic()
        self.detail_w = 300
        self._layout_key = None  # (detail shown, detail width): the grid is rebuilt only when it changes

        lay = self.lay = QVBoxLayout(self)
        lay.setContentsMargins(S, 0, S, S)
        lay.setSpacing(S)

        # title + commands (the commands move under the title in a narrow window)
        self.head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.head.setSpacing(S)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label(tr("Обзор"), 22, INK, SEMI))
        self.subtitle = label("", 13, MUTED)
        titles.addWidget(self.subtitle)
        self.head.addLayout(titles)
        self.head.addStretch(1)
        cmd = self.cmd = QHBoxLayout()
        cmd.setSpacing(s)
        # the page's main commands: 40 px, like the primary actions in SlimeVR and Windows
        # (32 px read as small print next to a 22 px title)
        H = 40
        self.b_full = Button(tr("Полный сброс"), "reset_full", "primary", height=H)
        self.b_full.setToolTip(tr("Полный сброс: встаньте ровно, стопы на ширине плеч, смотрите вперёд"))
        self.b_yaw = Button(tk("reset.yaw", "Поворот"), "reset_yaw", height=H)
        self.b_yaw.setToolTip(tr("Сброс поворота: если ноги или корпус постепенно уехали в сторону"))
        self.b_body = Button(tr("Тело"), "reset_mount", height=H)
        self.b_body.setToolTip(tr("Калибровка крепления тела (Body): поза лыжника, колени чуть согнуты"))
        self.b_feet = Button(tr("Ступни"), "feet", height=H)
        self.b_feet.setToolTip(tr("Калибровка крепления ступней (Feet): если есть трекеры на стопах"))
        self.b_pause = Button(tr("Пауза"), "pause", height=H)
        self.b_pause.setToolTip(tr("Пауза трекинга: SlimeVR перестаёт передавать движения"))
        self.group = ButtonGroup([self.b_yaw, self.b_body, self.b_feet], H)
        self.sep = QWidget()
        self.sep.setFixedSize(1, 24)
        self.sep.setStyleSheet("background: rgba(255,255,255,26);")
        cmd.addWidget(self.b_full)
        cmd.addWidget(self.group)
        cmd.addWidget(self.sep)
        cmd.addWidget(self.b_pause)
        # notices follow the commands on their line: that line is always there and the notice
        # is as tall as the buttons, so one coming or going moves nothing (as wide as its text)
        cmd.addSpacing(S)
        self.notices = Notices(self.dismiss, self.pick)
        cmd.addWidget(self.notices, 0, Qt.AlignmentFlag.AlignVCenter)
        cmd.addStretch(1)
        lay.addLayout(self.head)
        lay.addLayout(cmd)
        self.commands = {
            "full": self.b_full,
            "yaw": self.b_yaw,
            "mount": self.b_body,
            "feet": self.b_feet,
            "pause": self.b_pause,
        }
        for key, b in self.commands.items():
            b.setAccessibleName(b.toolTip().split(":")[0])
            b.clicked.connect(lambda _c=False, k=key: window.do_action(k))

        self.empty = EmptyState(window.retry_connection)
        lay.addWidget(self.empty, 1)

        # summary row and master–detail share one column grid, so their gaps line up
        self.body = QWidget()
        grid = self.grid = QGridLayout(self.body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(S)
        grid.setVerticalSpacing(S)
        self.cards = [
            # one colour for every icon: colour is kept for meaning (the red number of a problem)
            StatCard("help_check", ACCENT, tr("Готовы к игре")),
            StatCard("help_wifi", ACCENT, tr("На связи")),
            StatCard("help_thermo", ACCENT, tr("Прогрев")),
            StatCard("power", ACCENT, tr("Низкий заряд")),
        ]
        for i, c in enumerate(self.cards):
            grid.addWidget(c, 0, i)
        self.trackers = TrackersPanel(
            self.pick,
            window.set_tracker_layout,
            window.panel.cfg.get("desktop_layout", "tiles"),
            window.set_tile_size,
            window.panel.cfg.get("tile_size", "m"),
        )
        self.detail = DetailPanel()
        grid.addWidget(self.trackers, 1, 0, 1, 3)
        grid.addWidget(self.detail, 1, 3)
        grid.setRowStretch(1, 1)
        lay.addWidget(self.body, 1)

    # interactions
    def pick(self, i):
        self.picked, self.dev_picked = i, None
        self.window_.refresh(data=False)

    def pick_dev(self, dev_id):
        self.dev_picked = dev_id
        if self.window_.stack.currentWidget() is not self:  # picked from another page
            self.window_.navigate("trackers")
        self.window_.refresh(data=False)

    def say(self, text, tone, seconds=3.0):
        self.toast = (text, tone, time.monotonic() + seconds)

    def dismiss(self, key):
        self.dismissed.add(key)
        self.window_.refresh(data=False)

    # layout for the window size
    def _apply_size(self, w, with_detail):
        tier = self.tier
        narrow = tier == 2
        self.head.setDirection(
            QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight
        )
        # a narrow window keeps every command. Only two steps, so shrinking the window does
        # not jump again and again: below 1100 px the detail panel goes and the buttons keep
        # their icons (names in tooltips); below 860 px the notice keeps its icon and the
        # summary cards go two by two
        for b in self.commands.values():
            b.set_compact(tier >= 1)
        self.notices.set_compact(narrow)
        two_rows = narrow
        key = (with_detail, 340 if w >= 1700 else 300, two_rows)
        if key == self._layout_key:
            return
        self._layout_key = key
        grid = self.grid
        for c in self.cards:
            grid.removeWidget(c)
        for i, c in enumerate(self.cards):
            grid.addWidget(c, i // 2 if two_rows else 0, i % 2 if two_rows else i)
        row = 2 if two_rows else 1
        grid.setRowStretch(1, 0 if two_rows else 1)
        grid.setRowStretch(2, 1 if two_rows else 0)
        grid.removeWidget(self.trackers)
        grid.removeWidget(self.detail)
        if with_detail:
            self.detail_w = 340 if w >= 1700 else 300
            self.detail.setFixedWidth(self.detail_w)
            self.cards[3].setFixedWidth(self.detail_w)
            for c in range(3):
                grid.setColumnStretch(c, 1)
            grid.setColumnStretch(3, 0)
            grid.addWidget(self.trackers, row, 0, 1, 3)
            grid.addWidget(self.detail, row, 3)
        else:
            self.cards[3].setMinimumWidth(0)
            self.cards[3].setMaximumWidth(16777215)
            for c in range(4):
                grid.setColumnStretch(c, 1 if not two_rows or c < 2 else 0)
            grid.addWidget(self.trackers, row, 0, 1, 2 if two_rows else 4)
        self.detail.setVisible(with_detail)

    # data
    def update_view(self, rows, paused, reset, now, size, link):
        """One refresh: header, commands, info bar, then the empty state or the data."""
        cfg = self.window_.panel.cfg
        low = int(cfg.get("low_battery", 20))
        live = link == "ok"
        looks = self.looks = [Look(r, live, low, PC_KIND) for r in rows]
        # 2.0: headset and controllers; without SlimeVR trackers a SteamVR kit (never mixed)
        try:
            sections, kit, _extra = self.window_.panel.v2.view(live and bool(rows))
        except Exception:
            sections, kit, _extra = [], None, []
        kit_mode = bool(kit) and not (live and rows)
        # headset and controllers live in the sidebar (above the SlimeVR link), not in the grid
        hc = [it for _t, items in sections for it in items if it.id in HC_IDS]
        sections = [(t, [it for it in items if it.id not in HC_IDS]) for t, items in sections]
        sections = [sec for sec in sections if sec[1]]
        if self.dev_picked not in {it.id for it in hc}:
            self.dev_picked = None
        self.picked = min(self.picked, max(0, len(looks) - 1))
        w = size.w  # the window width decides the layout, like the design
        self.tier = size_tier(w, self.tier)
        with_detail = live and bool(looks) and self.tier == 0
        self._apply_size(w, with_detail)
        shown = with_detail and not kit_mode
        dev = next((it for it in hc if it.id == self.dev_picked), None) if shown else None
        rail = getattr(getattr(self.window_, "sidebar", None), "devices", None)
        if rail is not None:
            rail.set_devices(hc, dev.id if dev else None, shown)
        ready = sum(lk.kind == "ready" for lk in looks)
        self._subtitle(link, paused, ready, len(looks))
        self._commands(live, paused, reset, now)
        self._info(link, looks, live, now)

        # empty state or data
        self.subtitle.setToolTip("")
        for b in self.commands.values():  # SlimeVR's resets mean nothing to a SteamVR kit
            b.setVisible(not kit_mode)
        if kit_mode:
            n, ok = len(sections[0][1]), sum(1 for it in sections[0][1] if it.p > 0)
            text, _tone = kit["status"]
            self.subtitle.setText(
                trn(
                    n,
                    "{ok} из {n} трекера на связи · {kit} · {text}",
                    "{ok} из {n} трекеров на связи · {kit} · {text}",
                    "{ok} из {n} трекеров на связи · {kit} · {text}",
                    ok=ok,
                    kit=tr("{kit} · бета", kit=kit["label"]),
                    text=text,
                )
            )
            self.subtitle.setToolTip(kit.get("beta", ""))
            self._info("ok", [], True, now)
            self.empty.setVisible(False)
            self.body.setVisible(True)
            kit_items = sections[0][1]
            self.cards[0].set_value(str(ok), tr("из {n}", n=n), ACCENT if n and ok == n else INK)
            self.cards[1].set_value(str(ok), tr("из {n}", n=n), INK)
            self.cards[2].set_value("—", tr("прогрев не нужен"))
            low_n = sum(1 for it in kit_items if it.bat is not None and it.bat <= low)
            self.cards[3].set_value(
                str(low_n) if low_n else tr("нет"),
                tr("ниже {pct} %", pct=low) if low_n else tr("порог {pct} %", pct=low),
                RED if low_n else INK,
            )
            self._apply_size(w, False)
            self.trackers.update_view(
                [], 0, "tiles", size, False, sections, tr("{kit} · бета", kit=kit["label"])
            )
            return
        self.empty.setVisible(not live)
        self.body.setVisible(live)
        if not live:
            self.empty.show_state(
                link, f"{cfg.get('slimevr_host', '127.0.0.1')}:{cfg.get('slimevr_port', 21110)}"
            )
            return
        self._cards(looks, ready, low)
        mode = cfg.get("desktop_layout", "tiles")
        self.trackers.update_view(looks, -1 if dev else self.picked, mode, size, w >= 1600, sections)
        if with_detail and dev is not None:
            devs = self.window_.panel.v2.devices
            now_m = time.monotonic()
            since = devs.since.get(dev.id)
            self.detail.set_device(dev, devs.history.get(dev.id, ()), now_m - since if since else 0)
        elif with_detail:
            self.detail.set_look(looks[self.picked], low)

    def _subtitle(self, link, paused, ready, n):
        minutes = int((time.monotonic() - self.started) // 60)
        session = (
            tr("сеанс {h} ч {m:02d} мин", h=minutes // 60, m=minutes % 60)
            if minutes >= 60
            else tr("сеанс {m} мин", m=minutes)
        )
        if link != "ok":
            self.subtitle.setText(
                {
                    "connecting": tr("Подключение к SlimeVR…"),
                    "noserver": tr("Нет связи с SlimeVR Server"),
                    "notrackers": tr("SlimeVR подключён, трекеров нет"),
                }[link]
            )
        elif paused:
            self.subtitle.setText(tr("Трекинг на паузе · {session}", session=session))
        else:
            self.subtitle.setText(
                trn(
                    n,
                    "{ready} из {n} трекера готовы к игре · {session}",
                    "{ready} из {n} трекеров готовы к игре · {session}",
                    "{ready} из {n} трекеров готовы к игре · {session}",
                    ready=ready,
                    session=session,
                )
            )

    def _commands(self, live, paused, reset, now):
        """Reset buttons show the countdown; while it runs only «Пауза» stays enabled."""
        if not live:
            self.job = None
        self._update_job(reset if live else None, now, self.window_.panel)
        counting = self.job is not None
        left = max(1, round(self.job[1] - now)) if self.job else 0
        # the seconds show on the pressed button, as in VR, not as a notice
        which = JOB_BUTTON.get(self.job[0]) if counting else None
        for key, b in self.commands.items():
            b.set_count(left if key == which else None)
        self.b_pause.set_content(tr("Продолжить") if paused else tr("Пауза"), "play" if paused else "pause")
        for key, b in self.commands.items():
            on = bool(live and (not counting or key == "pause") and (key != "pause" or paused is not None))
            if not on:
                # Qt hands the focus of a disabled button to the next one as if by Tab,
                # and «Пауза» would light up its keyboard ring after a mouse click
                drop_focus(b)
            b.setEnabled(on)

    def _info(self, link, looks, live, now):
        """Notices: a short message, the link state, then problems (one per kind)."""
        alerts = self.alerts = notice_alerts(looks) if live else []
        toast_text, toast_tone, toast_until = self.toast
        msgs = []
        if time.monotonic() < toast_until:
            msgs.append(
                ("toast", toast_tone if toast_tone in NOTICE_ICON else "info", toast_text, "", False, None)
            )
        if link == "noserver":
            msgs.append(
                (
                    "noserver",
                    "bad",
                    tr("Нет связи с SlimeVR Server"),
                    tr("Проверьте, что SlimeVR запущен."),
                    False,
                    None,
                )
            )
        keys = {a[0] for a in alerts}
        self.dismissed &= keys  # a problem that went away and came back shows again
        for key, tone, text, hint, index in alerts:
            if key not in self.dismissed:
                msgs.append((key, tone, text, hint, True, index))
        tip = "\n".join(f"{m[2]}. {m[3]}".rstrip(". ") for m in msgs)  # every notice, in full
        if len(msgs) > 1:
            # one notice in the commands' row: a stack would make the row taller and push
            # the page down; the rest is counted in the hint and listed in the tooltip
            key, tone, text, hint, closable, index = msgs[0]
            n = len(msgs) - 1
            # the count matters more than the advice (that is in the tooltip and on the tile)
            hint = trn(
                n, "ещё {n}\u00a0предупреждение", "ещё {n}\u00a0предупреждения", "ещё {n}\u00a0предупреждений"
            )
            msgs = [(key, tone, text, hint, closable, index)]
        self.notices.show_messages(msgs)
        if msgs:
            self.notices.items[0].setToolTip(tip)
        self.window_.sidebar.items["trackers"].set_badge(len(alerts))

    def _cards(self, looks, ready, low):
        """The four numbers under the header."""
        n = len(looks)
        online = sum(lk.kind != "off" for lk in looks)
        low_n = sum(bool(lk.low_bat) for lk in looks)
        warm_left = 0.0
        for lk in looks:
            if lk.kind == "warm":
                warm_left = max(warm_left, MIN_WARMUP - getattr(lk.row, "observed_seconds", 0))
            elif lk.kind == "hold" and lk.warms:
                warm_left = max(warm_left, MIN_WARMUP)
        self.cards[0].set_value(str(ready), tr("из {n}", n=n), ACCENT if n and ready == n else INK)
        self.cards[1].set_value(str(online), tr("из {n}", n=n), PC_KIND["off"][0] if online < n else INK)
        if warm_left > 0:
            # number big, words small — like «3 из 8» in the next card
            self.cards[2].set_value(f"≈\u202f{minutes_up(warm_left)}", tr("мин"))
        elif n and not any(lk.warms for lk in looks):  # no BMI160/BMI270: nothing to warm up
            self.cards[2].set_value("—", tr("прогрев не нужен"))
        else:
            self.cards[2].set_value(tr("Готово"), tr("все прогреты") if n and ready == n else "")
        if low_n:
            self.cards[3].set_value(str(low_n), tr("ниже {pct} %", pct=low), RED)
        else:  # «0 ниже 5 %» read like a measurement: say there is none and what the limit is
            self.cards[3].set_value(tr("нет"), tr("порог {pct} %", pct=low))

    def _update_job(self, reset, now, panel):
        rtype, rend = reset or (None, 0)
        if reset and rend > now:
            if rtype == 2:
                name = tr("Калибровка Feet") if panel.ui.get("reset") == "feet" else tr("Калибровка Body")
            else:
                name = {1: tr("Полный сброс"), 0: tr("Сброс поворота")}.get(rtype, tr("Сброс"))
            self.job = (name, rend)
        else:  # done: the button gets its icon back, no message (as in VR)
            self.job = None
