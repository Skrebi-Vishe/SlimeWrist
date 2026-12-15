# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The trackers panel: a table (default) or tiles, with the panel's own header row."""

import time

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from ..i18n import low, tr
from .common import KeyFocus, draw_problem_icon, elide, font, qcolor
from .style import (
    ACCENT,
    INK,
    LINE,
    MEDIUM,
    MUTED,
    RED,
    Panel,
    S,
    Segments,
    paint_avatar,
    paint_battery,
    paint_pill,
    s,
    temp_text,
)
from .trackers import DevicesWidget, TrackerGrid

ROW_H, HEAD_H, BAR_H = 48, 36, 56

# columns: (title, min width, share of the free room, alignment); fixed ones have share 0
COLUMNS = (
    (tr("Трекер"), 130, 1.2, "left"),
    (tr("Состояние"), 160, 1.7, "left"),
    (tr("Прогрев"), 80, 1.0, "left"),  # minimums fit a 1100 px window without cutting «Заряд»
    (tr("Температура"), 88, 0, "right"),
    (tr("Заряд"), 76, 0, "right"),
    (tr("Данные"), 92, 0, "right"),
)


def column_boxes(width, with_data):
    """x and width of every column, like a CSS grid with ``S`` gaps and ``S`` padding."""
    cols = COLUMNS if with_data else COLUMNS[:-1]
    room = width - 2 * S - S * (len(cols) - 1) - sum(c[1] for c in cols if not c[2])
    shares = sum(c[2] for c in cols)
    widths = [max(c[1], room * c[2] / shares) if c[2] else c[1] for c in cols]
    x, out = float(S), []
    for w in widths:
        out.append((x, w))
        x += w + S
    return out


def split_state(look):
    """«Готов · стабилен 79 мин» → («Готов», «стабилен 79 мин»)."""
    head, _sep, tail = look.state.partition(" · ")
    if look.kind == "warm" and not tail:  # «Температура меняется»
        return tr("Прогрев"), low(head)
    return head, tail


def problem(look):
    return look.kind in ("off", "cold") or look.low_bat


def left_text(look):
    """The small text after the warm-up bar: minutes or seconds still to wait."""
    if look.kind == "warm" and look.p < 1:
        done = look.progress.split("/")[0].strip()
        try:
            total = int(look.progress.split("/")[1].split()[0])
            return tr("{m} мин", m=max(0, total - int(done)))
        except (ValueError, IndexError):
            return ""
    if look.kind == "hold":
        return look.short.split("·")[-1].strip()
    return ""


def data_age(look, now):
    if look.kind != "off":
        return tr("сейчас")
    updated = getattr(getattr(look.row, "tracker", None), "updated", None)
    if not updated:
        return tr("нет данных")
    minutes = int((now - updated) // 60)
    return tr("только что") if minutes < 1 else tr("{m} мин назад", m=minutes)


class ColumnHeader(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(HEAD_H)
        self.with_data = True

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setFont(font(12))
        p.setPen(QColor(MUTED))
        cols = COLUMNS if self.with_data else COLUMNS[:-1]
        for (title, _m, _sh, align), (x, w) in zip(cols, column_boxes(self.width(), self.with_data)):
            flag = Qt.AlignmentFlag.AlignRight if align == "right" else Qt.AlignmentFlag.AlignLeft
            p.drawText(QRectF(x, 0, w, HEAD_H), flag | Qt.AlignmentFlag.AlignVCenter, title)
        p.setPen(QPen(qcolor(*LINE), 1))
        p.drawLine(QPointF(0, HEAD_H - 0.5), QPointF(self.width(), HEAD_H - 0.5))
        p.end()


class Rows(KeyFocus, QWidget):
    """The table body. Click or arrow keys pick a tracker."""

    picked = Signal(int)

    def __init__(self):
        super().__init__()
        self.looks, self.current, self.hover, self.with_data = [], 0, -1, True
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(tr("Список трекеров"))

    def set_looks(self, looks, current, with_data):
        self.looks, self.current, self.with_data = looks, current, with_data
        self.setFixedHeight(ROW_H * len(looks))
        self.update()

    def _index(self, pos):
        i = int(pos.y() // ROW_H)
        return i if 0 <= i < len(self.looks) else -1

    def mouseMoveEvent(self, e):
        i = self._index(e.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            if i >= 0:  # the full name and state: in a narrow window both are cut with «…»
                self.setToolTip(f"{self.looks[i].name} — {self.looks[i].state}")
            self.update()

    def leaveEvent(self, _e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._index(e.position())
        if i >= 0:
            self.picked.emit(i)

    def keyPressEvent(self, e):
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(e.key())
        if step and self.looks:
            self._key_focus = True
            self.picked.emit(max(0, min(len(self.looks) - 1, self.current + step)))
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        boxes = column_boxes(self.width(), self.with_data)
        now = time.time()
        for i, look in enumerate(self.looks):
            top = i * ROW_H
            row = QRectF(0, top, self.width(), ROW_H)
            cy = top + ROW_H / 2
            if i == self.current:
                p.fillRect(row, qcolor(ACCENT, 18))
            elif problem(look) and look.kind != "off":  # an offline row is grey, not alarmed
                p.fillRect(row, qcolor(RED, 15))
            if i == self.hover and i != self.current:
                p.fillRect(row, qcolor("#FFFFFF", 8))
            if i == self.current:
                p.fillRect(QRectF(0, top, 3, ROW_H), QColor(ACCENT))
                if self.key_ring():
                    p.setPen(QPen(QColor(ACCENT), 1))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawRect(row.adjusted(0.5, 0.5, -0.5, -1.5))
            if i < len(self.looks) - 1:
                p.setPen(QPen(qcolor(*LINE), 1))
                p.drawLine(QPointF(0, top + ROW_H - 0.5), QPointF(self.width(), top + ROW_H - 0.5))
            self._row(p, look, boxes, cy, now)
        p.end()

    def _row(self, p, look, boxes, cy, now):
        (nx, nw), (sx, sw), (gx, gw), (tx, tw), (bx, bw) = boxes[:5]
        # name
        paint_avatar(p, QPointF(nx + 15, cy), 30, look, 16)
        f = font(13, MEDIUM)
        p.setFont(f)
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(nx + 42, cy - 10, nw - 42, 20), Qt.AlignmentFlag.AlignVCenter, elide(look.name, f, nw - 42)
        )
        # state: coloured pill + grey detail
        label, detail = split_state(look)
        pw = paint_pill(p, sx, cy, label, look.color)
        if detail:
            iw = draw_problem_icon(p, sx + pw + s, cy, look)  # what the problem is, at a glance
            f = font(13)
            p.setFont(f)
            p.setPen(QColor(look.state_color if iw else MUTED))
            room = sw - pw - s - iw
            p.drawText(
                QRectF(sx + pw + s + iw, cy - 10, room, 20),
                Qt.AlignmentFlag.AlignVCenter,
                elide(detail, f, room),
            )
        # warm-up bar and what is left
        # (a bar only while it still says something: a ready tracker shows «готов», no full bar)
        small = left_text(look)
        bar_w = gw - (44 + 10)
        if look.kind in ("ready", "off"):
            p.setFont(font(13))
            p.setPen(QColor(look.color if look.kind == "ready" else MUTED))
            p.drawText(
                QRectF(gx, cy - 10, gw, 20),
                Qt.AlignmentFlag.AlignVCenter,
                tr("готов") if look.kind == "ready" else "—",
            )
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 20))
            p.drawRoundedRect(QRectF(gx, cy - 2, bar_w, 4), 2, 2)
            if look.p > 0:
                p.setBrush(QColor(look.color))
                p.drawRoundedRect(QRectF(gx, cy - 2, max(4.0, bar_w * min(1.0, look.p)), 4), 2, 2)
        if small:
            p.setFont(font(12))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(gx + bar_w + 10, cy - 10, 44, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                small,
            )
        # temperature
        p.setFont(font(13))
        p.setPen(QColor(INK if look.temp is not None else MUTED))
        p.drawText(
            QRectF(tx, cy - 10, tw, 20),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            temp_text(look.temp),
        )
        # battery
        color = MUTED if look.bat is None else RED if look.low_bat else INK
        paint_battery(p, bx + bw, cy, look.bat, color)
        # data age
        if self.with_data:
            dx, dw = boxes[5]
            p.setFont(font(13))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(dx, cy - 10, dw, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                data_age(look, now),
            )


def _scroll(widget):
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setStyleSheet(
        "QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}"
    )
    holder = QWidget()
    lay = QVBoxLayout(holder)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lay.addWidget(widget)
    lay.addStretch(1)
    area.setWidget(holder)
    return area, lay


class TrackersPanel(Panel):
    """«Трекеры 8» with the «Список | Плитки» switch; the table or the tiles below it."""

    def __init__(self, on_pick, on_mode, mode, on_tile_size=None, tile_size="m"):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(1, 0, 1, 1)
        lay.setSpacing(0)
        bar = QWidget()
        bar.setFixedHeight(BAR_H)
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(S - 1, 0, S - 1, 0)
        bl.setSpacing(s)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.RichText)
        bl.addWidget(self.title)
        bl.addStretch(1)
        # 2.0: tile size, right before «Список | Плитки» (only while tiles are shown)
        self.tsize = Segments([("s", "S"), ("m", "M"), ("l", "L")], tile_size, min_w=30.0)
        self.tsize.setToolTip(tr("Размер плиток"))
        self.tsize.setAccessibleName(tr("Размер плиток"))
        if on_tile_size:
            self.tsize.changed.connect(on_tile_size)
        bl.addWidget(self.tsize)
        self.mode = Segments([("list", tr("Список")), ("tiles", tr("Плитки"))], mode)
        self.mode.changed.connect(on_mode)
        bl.addWidget(self.mode)
        lay.addWidget(bar)
        self.divider = QFrame()
        self.divider.setFixedHeight(1)
        self.divider.setStyleSheet("background: rgba(255,255,255,17);")
        lay.addWidget(self.divider)
        self.stack = QStackedWidget()
        # table
        table = QWidget()
        tl = QVBoxLayout(table)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(0)
        self.header = ColumnHeader()
        tl.addWidget(self.header)
        self.rows = Rows()
        self.rows.picked.connect(on_pick)
        self.table_scroll, _ = _scroll(self.rows)
        tl.addWidget(self.table_scroll, 1)
        self.stack.addWidget(table)
        # tiles
        self.grid = TrackerGrid(on_pick)
        self.tiles_scroll, tiles_lay = _scroll(self.grid)
        tiles_lay.setContentsMargins(S - 1, S - 1, S - 1, S - 1)
        self.devices = DevicesWidget()  # 2.0: headset, controllers, a SteamVR kit — in the same scroll
        tiles_lay.insertWidget(1, self.devices)
        self.stack.addWidget(self.tiles_scroll)
        lay.addWidget(self.stack, 1)

    def update_view(self, looks, current, mode, size, with_data, groups=(), kit_label=None):
        self.title.setText(
            f"<span style='font-size:14px; font-weight:600; color:{INK}'>{tr('Трекеры')}</span>"
            f"&nbsp;&nbsp;<span style='font-size:13px; color:{MUTED}'>{len(groups[0][1]) if kit_label and groups else len(looks)}</span>"
            + (
                f"&nbsp;&nbsp;<span style='font-size:12px; color:{MUTED}'>· {kit_label} · {tr('из SteamVR')}</span>"
                if kit_label
                else ""
            )
        )
        self.mode.set_value(mode)
        self.tsize.setVisible(mode != "list")
        self.grid.tile_size = self.tsize.value
        self.devices.set_groups(list(groups) if mode != "list" else [], self.tsize.value)
        self.header.with_data = with_data
        self.header.update()
        if mode == "list":
            self.stack.setCurrentIndex(0)
            self.rows.set_looks(looks, current, with_data)
        else:
            self.stack.setCurrentIndex(1)
            self.grid.set_looks(looks, current, "tiles", size, self.tiles_scroll.viewport().height())
