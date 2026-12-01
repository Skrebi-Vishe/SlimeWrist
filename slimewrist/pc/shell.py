"""The window frame: the sidebar (brand, pages, SlimeVR link) and the strip with the
window buttons. Both the brand row and the strip drag the window."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .common import HERE, draw_icon, elide, font, qcolor, screen_ratio, ui_pixmap
from .style import (
    ACCENT,
    INK,
    LINE,
    MEDIUM,
    MUTED,
    RADIUS,
    RADIUS_CONTROL,
    RED,
    SEMI,
    SIDE,
    SOFT,
    TOP,
    S,
    s,
    text_width,
)


class CaptionButton(QPushButton):
    """Minimise / maximise / close, drawn as thin lines like Windows 11."""

    def __init__(self, kind, callback):
        super().__init__()
        self.kind = kind
        self.native_hover = self.native_pressed = False  # set by WindowsFrame (snap layouts)
        self.setFixedSize(46, TOP)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        name = {"min": "Свернуть окно", "max": "Развернуть окно", "close": "Закрыть окно"}[kind]
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.clicked.connect(callback)
        self.setStyleSheet("QPushButton{background:transparent; border:none;}")

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.native_hover or self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#C42B1C") if self.kind == "close" else qcolor("#FFFFFF", 20))
            p.drawRect(QRectF(self.rect()))  # Windows 11: a flat full-height highlight
        self._draw_glyph(p)
        p.end()

    def _draw_glyph(self, p):
        """The glyph in whole device pixels, so its thin lines stay sharp at any scale."""
        ratio = self.devicePixelRatioF() or 1.0
        p.save()
        p.scale(1 / ratio, 1 / ratio)  # from here on, one unit is one device pixel
        line = max(1, round(ratio))
        size = round(10 * ratio)
        x0 = round(self.width() * ratio / 2 - size / 2)
        y0 = round(self.height() * ratio / 2 - size / 2)
        half = line / 2  # pen centred on the pixel row/column it fills
        pen = QPen(QColor(SOFT), line)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        # Antialiasing stays on: with the pen centred on whole pixels it fills them exactly.
        if self.kind == "close":
            p.drawLine(QPointF(x0, y0), QPointF(x0 + size, y0 + size))
            p.drawLine(QPointF(x0 + size, y0), QPointF(x0, y0 + size))
        elif self.kind == "min":
            y = y0 + size // 2 + half
            p.drawLine(QPointF(x0, y), QPointF(x0 + size, y))
        elif self.window().isMaximized():
            gap = max(2, round(2 * ratio))
            front = size - gap
            # front window at the bottom left
            p.drawRect(QRectF(x0 + half, y0 + gap + half, front - line, front - line))
            # the window behind it: only the edges that are not covered show
            p.drawPolyline(
                [
                    QPointF(x0 + gap + half, y0 + gap),
                    QPointF(x0 + gap + half, y0 + half),
                    QPointF(x0 + size - half, y0 + half),
                    QPointF(x0 + size - half, y0 + front - line + half),
                    QPointF(x0 + front, y0 + front - line + half),
                ]
            )
        else:
            p.drawRect(QRectF(x0 + half, y0 + half, size - line, size - line))
        p.restore()


class NavItem(QAbstractButton):
    """One page in the sidebar: icon, name and an optional red counter."""

    def __init__(self, key, icon, text):
        super().__init__()
        self.key, self.icon_name, self.badge = key, icon, 0
        self.setText(text)
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(36)
        self.compact = False

    def set_badge(self, n):
        if n != self.badge:
            self.badge = n
            self.update()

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
        on = self.isChecked()
        if on or self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 15 if on else 8))
            p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        if on:
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(QRectF(0, 11, 3, r.height() - 22), 1.5, 1.5)
        if self.hasFocus():
            p.setPen(QPen(QColor(ACCENT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), RADIUS_CONTROL - 1, RADIUS_CONTROL - 1)
        icon_x = (r.width() - 16) / 2 if self.compact else 12
        pm = ui_pixmap(self.icon_name, INK if on else MUTED, 16, screen_ratio(self))
        draw_icon(p, icon_x, (r.height() - 16) / 2, pm)
        if self.badge and self.compact:  # a dot in the corner when there is no room for the number
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RED))
            p.drawEllipse(QPointF(icon_x + 16, 10), 3.5, 3.5)
        if self.compact:
            p.end()
            return
        f = font(14, MEDIUM if on else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(INK if on else SOFT))
        right = r.width() - 12
        if self.badge:
            text = str(self.badge)
            bf = font(12, SEMI)
            p.setFont(bf)
            bw = max(20.0, text_width(text, bf) + 12.0)
            box = QRectF(right - bw, (r.height() - 18) / 2, bw, 18)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(RED, 41))
            p.drawRoundedRect(box, 9, 9)
            p.setPen(QColor(RED))
            p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
            right = box.left() - s
            p.setFont(f)
            p.setPen(QColor(INK if on else SOFT))
        x = icon_x + 16 + 12
        p.drawText(
            QRectF(x, 0, right - x, r.height()),
            Qt.AlignmentFlag.AlignVCenter,
            elide(self.text(), f, right - x),
        )
        p.end()


class StatusCard(QAbstractButton):
    """The SlimeVR link at the foot of the sidebar; a click retries when there is no link."""

    def __init__(self):
        super().__init__()
        self.title, self.detail, self.color = "SlimeVR", "", MUTED
        self.setFixedHeight(64)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def set_state(self, title, detail, color, clickable):
        if (title, detail, color) != (self.title, self.detail, self.color):
            self.title, self.detail, self.color = title, detail, color
            self.setToolTip(f"{title}. {detail}")
            self.setAccessibleName(f"{title}. {detail}")
            self.update()
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(*LINE), 1))
        p.setBrush(qcolor("#FFFFFF", 9))
        p.drawRoundedRect(r, RADIUS, RADIUS)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(self.color, 38))
        p.drawEllipse(QPointF(16, 24), 7, 7)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QPointF(16, 24), 4, 4)
        x, w = 30, r.width() - 30 - 12
        f = font(13, SEMI)
        p.setFont(f)
        p.setPen(QColor(INK))
        p.drawText(QRectF(x, 13, w, 20), Qt.AlignmentFlag.AlignVCenter, elide(self.title, f, w))
        f2 = font(12)
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(x, 32, w, 18), Qt.AlignmentFlag.AlignVCenter, elide(self.detail, f2, w))
        p.end()


class UpdateCard(QWidget):
    """«Доступна версия 1.1.0» with «Обновить» and «Позже» — above the SlimeVR card.

    Nothing installs by itself: «Обновить» downloads the release, then SlimeWrist
    closes, swaps its files and opens again. «Позже» hides the card until next start.
    """

    def __init__(self, on_update, on_later):
        super().__init__()
        from .style import Button

        self.title, self.detail, self.progress = "", "", None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(s)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setStyleSheet("background:transparent;")
        lay.addWidget(self.text)
        row = QHBoxLayout()
        row.setSpacing(s)
        self.update_btn = Button("Обновить", None, "primary")
        self.update_btn.clicked.connect(on_update)
        self.later_btn = Button("Позже", None, "ghost")
        self.later_btn.clicked.connect(on_later)
        row.addWidget(self.update_btn)
        row.addWidget(self.later_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.hide()

    def set_state(self, title, detail, buttons, progress=None):
        self.text.setText(
            f"<div style='color:{INK}; font-size:13px; font-weight:600'>{title}</div>"
            f"<div style='color:{MUTED}; font-size:12px'>{detail}</div>"
        )
        self.progress = progress
        self.update_btn.setVisible(buttons)
        self.later_btn.setVisible(buttons)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor(ACCENT, 70), 1))
        p.setBrush(qcolor(ACCENT, 18))
        p.drawRoundedRect(r, RADIUS, RADIUS)
        if self.progress is not None:
            track = QRectF(12, self.height() - 12 - 4, self.width() - 24, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 20))
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(
                QRectF(track.left(), track.top(), max(4.0, track.width() * self.progress), 4), 2, 2
            )
        p.end()


class Sidebar(QWidget):
    """One continuous column from the top edge to the bottom, inset ``S`` on all sides."""

    navigate = Signal(str)
    WIDE, NARROW = 240, 72

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(S, 0, S, S)
        lay.setSpacing(0)
        self.brand = QWidget()
        self.brand.setFixedHeight(TOP)
        self.brand.setProperty("systemTitleBar", True)  # WindowsFrame: drag the window from here
        bl = QHBoxLayout(self.brand)
        bl.setContentsMargins(12, 0, 0, 0)
        bl.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(20, 20)
        self.logo.setPixmap(QPixmap(os.path.join(HERE, "assets", "logo.png")))
        self.logo.setScaledContents(True)
        bl.addWidget(self.logo)
        self.name = QLabel("SlimeWrist")
        self.name.setFont(font(14, SEMI))
        self.name.setStyleSheet(f"color:{INK}; background:transparent;")
        bl.addWidget(self.name)
        bl.addStretch(1)
        lay.addWidget(self.brand)
        self.items = {}
        for key, icon, text in (
            ("trackers", "monitor", "Обзор"),
            ("settings", "sliders", "Настройки"),
            ("help", "help_check", "Справка"),
        ):
            item = NavItem(key, icon, text)
            item.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
            lay.addWidget(item)
            lay.addSpacing(4)
            self.items[key] = item
        lay.addStretch(1)
        self.update_card = None  # set by the window when update checks are on
        self.update_slot = QVBoxLayout()
        self.update_slot.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self.update_slot)
        self.status = StatusCard()
        lay.addWidget(self.status)
        self.set_compact(False)

    def set_current(self, key):
        for k, item in self.items.items():
            item.setChecked(k == key)

    def set_compact(self, compact):
        self.setFixedWidth(self.NARROW if compact else self.WIDE)
        self.compact = compact
        self.name.setVisible(not compact)
        self.status.setVisible(not compact)
        self.brand.layout().setContentsMargins(0 if compact else 12, 0, 0, 0)
        self.brand.layout().setAlignment(
            Qt.AlignmentFlag.AlignCenter if compact else Qt.AlignmentFlag.AlignLeft
        )
        for item in self.items.values():
            item.compact = compact
            item.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), qcolor(SIDE, 200))
        p.setPen(QPen(qcolor(*LINE), 1))
        p.drawLine(QPointF(self.width() - 0.5, 0), QPointF(self.width() - 0.5, self.height()))
        p.end()


class TopStrip(QWidget):
    """The 48 px strip above the page: empty (it drags the window) and the window buttons."""

    def __init__(self, window):
        super().__init__()
        self.setFixedHeight(TOP)
        self.setProperty("systemTitleBar", True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addStretch(1)
        window.btn_min = CaptionButton("min", window.showMinimized)
        window.btn_max = CaptionButton("max", window.toggle_maximized)
        window.btn_close = CaptionButton("close", window.close)
        for b in (window.btn_min, window.btn_max, window.btn_close):
            lay.addWidget(b)
