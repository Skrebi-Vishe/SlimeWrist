# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Tracker tiles (the «Плитки» view) and the empty states of the overview page."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..i18n import tr
from .common import (
    BOLD,
    ICON_DIR,
    INK,
    MUTED,
    SEMI,
    SOFT,
    Size,
    css,
    draw_badge,
    draw_icon,
    draw_problem_icon,
    draw_ring,
    elide,
    font,
    qcolor,
    screen_ratio,
    text_label,
    tinted_pixmap,
    ui_pixmap,
)
from .style import RADIUS_CONTROL, Button, pct_text, temp_text

# ---------------------------------------------------------------- overview widgets


class TrackerGrid(QWidget):
    """All trackers as tiles or list rows, painted in one widget (no per-card layout churn)."""

    GAP = 12

    def __init__(self, on_pick):
        super().__init__()
        self.looks, self.picked, self.mode = [], 0, "tiles"
        self.size_ = Size(1440, 900)
        self.viewport_h = 400
        self.on_pick, self.hover = on_pick, -1
        self.setMouseTracking(True)

    def set_looks(self, looks, picked, mode, size, viewport_h):
        self.looks, self.picked, self.mode, self.size_, self.viewport_h = (
            looks,
            picked,
            mode,
            size,
            viewport_h,
        )
        self._fit()
        self.update()

    # 2.0: tile size S / M / L — the smallest side of a square tile and how far it may grow
    SIDES = {"s": (170, 205), "m": (196, 260), "l": (250, 340)}
    tile_size = "m"

    @property
    def TILE(self):  # noqa: N802 - kept as the old constant's name
        return self.SIDES.get(self.tile_size, self.SIDES["m"])[0]

    def columns(self):
        """As many square tiles in a row as fit at ``TILE`` px or more."""
        return max(1, int((self.width() + self.GAP) // (self.TILE + self.GAP)))

    def _boxes(self):
        n, w = len(self.looks), self.width()
        if self.mode == "list":
            h = (
                max(52.0, min(72.0, (self.viewport_h - 2 - 6 * (n - 1)) / n)) if n else 52.0
            )  # rows share the height
            return [QRectF(0, i * (h + 6), w, h) for i in range(n)]
        cols = self.columns()
        side = min(
            float(self.SIDES.get(self.tile_size, self.SIDES["m"])[1]), (w - self.GAP * (cols - 1)) / cols
        )
        return [
            QRectF((i % cols) * (side + self.GAP), (i // cols) * (side + self.GAP), side, side)
            for i in range(n)
        ]

    def _fit(self):
        boxes = self._boxes()
        need = int(boxes[-1].bottom()) + 1 if boxes else 0
        if self.minimumHeight() != need:
            self.setMinimumHeight(need)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def _index(self, pos):
        for i, b in enumerate(self._boxes()):
            if b.contains(pos):
                return i
        return -1

    def mouseMoveEvent(self, e):
        i = self._index(e.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.CursorShape.PointingHandCursor if i >= 0 else Qt.CursorShape.ArrowCursor)
            self.setToolTip(f"{self.looks[i].name}: {self.looks[i].state}" if i >= 0 else "")
            self.update()

    def leaveEvent(self, _e):
        self.hover = -1
        self.update()

    def mousePressEvent(self, e):
        i = self._index(e.position())
        if i >= 0:
            self.on_pick(i)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for i, (box, look) in enumerate(zip(self._boxes(), self.looks)):
            radius = RADIUS_CONTROL  # tiles sit inside a panel: 4 px, not rounder than it
            if i == self.picked:
                p.setPen(QPen(qcolor(look.color, 140), 1))
                p.setBrush(qcolor(look.color, 26))
            else:
                p.setPen(QPen(QColor("#46546A") if i == self.hover else qcolor("#FFFFFF", 15), 1))
                p.setBrush(qcolor("#000000", 36))
            p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            if self.mode == "list":
                self._row(p, box, look)
            else:
                self._tile_flat(p, box, look)
        p.end()

    def _battery(self, p, right, cy, look, with_icon):
        """«94%» with an optional small battery outline, right-aligned at ``right``."""
        f = font(15, SEMI, mono=True)
        p.setFont(f)
        p.setPen(QColor(look.bat_color()))
        text = pct_text(look.bat)
        w = QFontMetrics(f).horizontalAdvance(text)
        p.drawText(QRectF(right - w, cy - 10, w, 20), Qt.AlignmentFlag.AlignVCenter, text)
        if with_icon and look.bat is not None:
            body = QRectF(right - w - 8 - 24, cy - 6, 24, 12)
            p.setPen(QPen(QColor(look.bat_color()), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(0.75, 0.75, -0.75, -0.75), 3, 3)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(look.bat_color()))
            inner = body.adjusted(3, 3, -3, -3)
            p.drawRoundedRect(
                QRectF(inner.left(), inner.top(), inner.width() * max(8, look.bat) / 100, inner.height()),
                1,
                1,
            )

    def _tile_flat(self, p, box, look):
        """A square tile, read top to bottom: the body part with its warm-up ring, the name,
        the state in its colour, and at the foot the temperature and the charge."""
        pad = 16.0
        ring = 52.0
        c = QPointF(box.left() + pad + ring / 2, box.top() + pad + ring / 2)
        draw_ring(
            p, QRectF(c.x() - ring / 2 + 2, c.y() - ring / 2 + 2, ring - 4, ring - 4), look.p, look.color, 4
        )
        draw_badge(p, c, ring * 0.36, look, int(ring * 0.36))
        x0, x1 = box.left() + pad, box.right() - pad
        w = x1 - x0
        name_f, state_f = font(16, BOLD), font(13)
        y = box.top() + pad + ring + 14
        p.setFont(name_f)
        p.setPen(QColor(INK))
        p.drawText(QRectF(x0, y, w, 22), Qt.AlignmentFlag.AlignVCenter, elide(look.name, name_f, w))
        iw = draw_problem_icon(p, x0, y + 33, look)
        p.setFont(state_f)
        p.setPen(QColor(look.state_color))
        p.drawText(
            QRectF(x0 + iw, y + 24, w - iw, 18),
            Qt.AlignmentFlag.AlignVCenter,
            elide(look.short, state_f, w - iw),
        )
        foot = box.bottom() - pad - 20
        p.setPen(QPen(qcolor("#FFFFFF", 16), 1))
        p.drawLine(QPointF(x0, foot - 10.5), QPointF(x1, foot - 10.5))
        p.setFont(font(15, SEMI, mono=True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(x0, foot, w, 20), Qt.AlignmentFlag.AlignVCenter, temp_text(look.temp))
        self._battery(p, x1, foot + 10, look, box.width() >= 210)

    def _row(self, p, box, look):
        cy = box.center().y()
        draw_badge(p, QPointF(box.left() + 12 + 18, cy), 18, look, 20)
        name_w = 170 if self.size_.narrow else 120
        x = box.left() + 12 + 36 + 16
        name_f = font(15, BOLD)
        p.setFont(name_f)
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(x, box.top(), name_w, box.height()),
            Qt.AlignmentFlag.AlignVCenter,
            elide(look.name, name_f, name_w),
        )
        x += name_w + 16
        right = box.right() - 22
        p.setFont(font(15, SEMI, mono=True))
        p.setPen(QColor(look.bat_color()))
        p.drawText(
            QRectF(right - 56, box.top(), 56, box.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            pct_text(look.bat),
        )
        right -= 56 + 16
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(right - 72, box.top(), 72, box.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            temp_text(look.temp),
        )
        right -= 72 + 16
        if self.size_.roomy:
            bar = QRectF(right - 220, cy - 3, 220, 6)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 20))
            p.drawRoundedRect(bar, 3, 3)
            if look.p > 0:
                p.setBrush(QColor(look.color))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * look.p, 6), 3, 3)
            right = bar.left() - 16
        sf = font(13)
        p.setFont(sf)
        p.setPen(QColor(look.color))
        p.drawText(
            QRectF(x, box.top(), max(0, right - x), box.height()),
            Qt.AlignmentFlag.AlignVCenter,
            elide(look.state, sf, right - x),
        )


EMPTY = {
    "noserver": (
        tr("SlimeVR Server не запущен"),
        tr("Окно подключится само, как только сервер заработает."),
        [
            tr("1. Запустите SlimeVR Server"),
            tr("2. Дождитесь, пока он откроется"),
            tr("3. Или нажмите «Повторить»"),
        ],
        theme.RED,
        "warning",
        tr("Повторить"),
    ),
    "connecting": (tr("Подключение…"), tr("Ищу SlimeVR Server на {host}."), [], theme.ACCENT, "spinner", ""),
    "notrackers": (
        tr("Включите трекеры"),
        tr("SlimeVR подключён, но трекеров пока нет."),
        [
            tr("1. Включайте трекеры в тёплой комнате"),
            tr("2. Сразу положите неподвижно на 30 секунд"),
            tr("3. Дальше 20 минут прогрева"),
        ],
        theme.AMBER,
        "power",
        "",
    ),
}


class EmptyState(QFrame):
    """Shown instead of the trackers when SlimeVR is not running or no tracker is on."""

    def __init__(self, on_action):
        super().__init__()
        # the window's v3 look: a card with radius 10, a 20 px title, 14 px text, a 32 px button
        self.setObjectName("empty")
        self.setStyleSheet(
            f"#empty{{background:{theme.PC_CARD}; border:1px solid {css('#FFFFFF', 17)}; border-radius:8px;}}"
        )
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        holder = QWidget()
        holder.setMaximumWidth(460)
        box = QVBoxLayout(holder)
        box.setSpacing(12)
        self.icon = QLabel()
        self.icon.setFixedSize(56, 56)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = text_label("", 20, INK, SEMI)
        self.text = text_label("", 14, MUTED, wrap=True)
        self.steps = text_label("", 14, SOFT, wrap=True)
        for w in (self.title, self.text):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.steps.setStyleSheet(
            f"color:{SOFT}; background:{css('#000000', 56)}; border-radius:4px; padding:12px 16px;"
        )
        self.button = Button("", "refresh", "primary")
        self.button.clicked.connect(on_action)
        box.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.title)
        box.addWidget(self.text)
        box.addWidget(self.steps)
        box.addSpacing(8)
        box.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addWidget(holder, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)

    def show_state(self, kind, host):
        title, text, steps, color, glyph, button = EMPTY[kind]
        self.title.setText(title)
        self.text.setText(text.format(host=host))
        self.steps.setText("\n".join(steps))
        self.steps.setVisible(bool(steps))
        self.icon.setPixmap(ui_pixmap(glyph, color, 26))
        self.icon.setStyleSheet(f"background:{css(color, 36)}; border-radius:28px;")
        self.button.set_content(button, "refresh")
        self.button.setVisible(bool(button))


# ---------------------------------------------------------------- 2.0: SteamVR devices


class DevicesWidget(QWidget):
    """2.0: «Шлем и контроллеры» and a SteamVR kit's trackers as tiles under the trackers.

    Same tile as a tracker (ring = charge, icon, name, state, foot line with the forecast or
    the role on the left and the charge on the right), grouped under a small title with the
    «2.0 · из SteamVR» mark. The size follows «S | M | L» like the trackers' tiles."""

    GAP = 12
    HEAD = 44

    def __init__(self):
        super().__init__()
        self.groups = []  # [(title, [wrist_panel.Dev])]
        self.tile_size = "m"
        self.hide()

    def set_groups(self, groups, tile_size):
        self.groups, self.tile_size = [g for g in groups if g[1]], tile_size
        self.setVisible(bool(self.groups))
        self._fit()
        self.update()

    def _side(self):
        lo, hi = TrackerGrid.SIDES.get(self.tile_size, TrackerGrid.SIDES["m"])
        cols = max(1, int((self.width() + self.GAP) // (lo + self.GAP)))
        return cols, min(float(hi), (self.width() - self.GAP * (cols - 1)) / cols)

    def _layout(self):
        cols, side = self._side()
        y, out = 0.0, []
        for title, items in self.groups:
            out.append(("title", QRectF(0, y, self.width(), self.HEAD), title))
            y += self.HEAD
            for i, it in enumerate(items):
                out.append(
                    (
                        "tile",
                        QRectF(
                            (i % cols) * (side + self.GAP), y + (i // cols) * (side + self.GAP), side, side
                        ),
                        it,
                    )
                )
            rows = (len(items) + cols - 1) // cols
            y += rows * side + max(0, rows - 1) * self.GAP + 4
        return out, y

    def _fit(self):
        _out, h = self._layout()
        need = int(h) + 1 if self.groups else 0
        if self.minimumHeight() != need:
            self.setMinimumHeight(need)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        ratio = screen_ratio(self)
        out, _h = self._layout()
        for kind, box, obj in out:
            if kind == "title":
                p.setPen(QPen(qcolor("#FFFFFF", 17), 1))
                p.drawLine(QPointF(0, box.top() + 14.5), QPointF(box.right(), box.top() + 14.5))
                p.setFont(font(13, SEMI))
                p.setPen(QColor(SOFT))
                tw = QFontMetrics(p.font()).horizontalAdvance(obj)
                p.drawText(QRectF(0, box.top() + 20, tw + 2, 20), Qt.AlignmentFlag.AlignVCenter, obj)
                badge = QRectF(tw + 10, box.top() + 22, 30, 16)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(qcolor(theme.ACCENT, 41))
                p.drawRoundedRect(badge, 3, 3)
                p.setFont(font(10, BOLD))
                p.setPen(QColor(theme.ACCENT))
                p.drawText(badge, Qt.AlignmentFlag.AlignCenter, "2.0")
                continue
            it = obj
            p.setPen(QPen(qcolor("#FFFFFF", 15), 1))
            p.setBrush(qcolor("#000000", 36))
            p.drawRoundedRect(box, RADIUS_CONTROL, RADIUS_CONTROL)
            pad, ring = 16.0, 52.0
            c = QPointF(box.left() + pad + ring / 2, box.top() + pad + ring / 2)
            draw_ring(
                p, QRectF(c.x() - ring / 2 + 2, c.y() - ring / 2 + 2, ring - 4, ring - 4), it.p, it.color, 4
            )
            r = ring * 0.36
            p.setPen(QPen(qcolor(it.color, 97), 1))
            p.setBrush(qcolor(it.color, 41))
            p.drawEllipse(c, r, r)
            size = int(ring * 0.42)
            path = it.icon if os.path.isabs(str(it.icon)) else os.path.join(ICON_DIR, f"{it.icon}.png")
            draw_icon(p, c.x() - size / 2, c.y() - size / 2, tinted_pixmap(path, it.light, size, ratio))
            x0, x1 = box.left() + pad, box.right() - pad
            w = x1 - x0
            y = box.top() + pad + ring + 14
            name_f, state_f = font(16, BOLD), font(13)
            p.setFont(name_f)
            p.setPen(QColor(INK))
            p.drawText(QRectF(x0, y, w, 22), Qt.AlignmentFlag.AlignVCenter, elide(it.name, name_f, w))
            p.setFont(state_f)
            p.setPen(QColor(it.color if it.bat is not None and it.bat <= 35 else SOFT))
            p.drawText(QRectF(x0, y + 24, w, 18), Qt.AlignmentFlag.AlignVCenter, elide(it.state, state_f, w))
            foot = box.bottom() - pad - 20
            p.setPen(QPen(qcolor("#FFFFFF", 16), 1))
            p.drawLine(QPointF(x0, foot - 10.5), QPointF(x1, foot - 10.5))
            p.setFont(font(15, SEMI, mono=True))
            p.setPen(QColor(INK))
            left = it.a[1] if it.a and it.a[1] not in ("", "—") else ""
            p.drawText(
                QRectF(x0, foot, w * 0.6, 20), Qt.AlignmentFlag.AlignVCenter, elide(left, p.font(), w * 0.6)
            )
            p.setPen(QColor(theme.RED if it.bat is not None and it.bat <= 20 else INK))
            p.drawText(
                QRectF(x0, foot, w, 20), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, it.value
            )
