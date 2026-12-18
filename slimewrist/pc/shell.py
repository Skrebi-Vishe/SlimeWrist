# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The window frame: the sidebar (brand, pages, SlimeVR link) and the strip with the
window buttons. Both the brand row and the strip drag the window."""

import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractButton,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..i18n import tk, tr
from .common import (
    HERE,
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
    ACCENT,
    CARD,
    INK,
    MEDIUM,
    MUTED,
    ON_ACCENT,
    RADIUS,
    RED,
    SEMI,
    SOFT,
    TOP,
    pct_text,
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
        name = {"min": tr("Свернуть окно"), "max": tr("Развернуть окно"), "close": tr("Закрыть окно")}[kind]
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


RAIL_ITEM = 80  # a rail block: a 72 × 72 square with 4 px above and below


def rail_box(r):
    """The square of a rail block, centred in the 88 px rail."""
    side = 72.0
    return QRectF((r.width() - side) / 2, (r.height() - side) / 2, side, side)


def rail_label(p, box, text, ink, bold):
    f = font(12, SEMI if bold else MEDIUM)
    p.setFont(f)
    p.setPen(QColor(ink))
    w = box.width() - 4
    # icon 22 + gap 8 + text 16 = 46 px, centred in the 72 px square: 13 px above and below
    p.drawText(QRectF(box.left() + 2, box.top() + 43, w, 16), Qt.AlignmentFlag.AlignCenter, elide(text, f, w))


class NavItem(KeyFocus, QAbstractButton):
    """One page in the sidebar, in Steam's form: icon and name in a 40 px row.

    The open page is a lighter band across the whole sidebar, edge to edge and square, with
    white text; hovering shows a fainter band. No accent bar, no rounded pill.
    """

    def __init__(self, key, icon, text):
        super().__init__()
        self.key, self.icon_name, self.badge = key, icon, 0
        self.accent = False  # an action rather than a page («Обновить»): drawn in the accent colour
        self.setText(text)
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)  # a click must not leave a focus ring
        self.setFixedHeight(RAIL_ITEM)
        self.compact = True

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
        """Rail form, as in SlimeVR: the icon above, the name under it, both centred; the open
        page is a light rounded square behind them."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        on = self.isChecked()
        box = rail_box(r)
        if on or self.underMouse():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 24 if on else 10))
            p.drawRoundedRect(box, 8, 8)
        if self.key_ring():
            focus_ring(p, box, 8)
        ink = ACCENT if self.accent else INK if on else SOFT
        icon_x = (r.width() - 22) / 2
        draw_icon(p, icon_x, box.top() + 13, ui_pixmap(self.icon_name, ink, 22, screen_ratio(self)))
        rail_label(p, box, self.text(), ink, on)
        if self.badge:  # problems on this page: a red count on the icon's corner
            text = str(self.badge)
            bf = font(11, SEMI)
            bw = max(16.0, text_width(text, bf) + 8.0)
            badge = QRectF(icon_x + 22 - bw / 2 + 2, box.top() + 5, bw, 16)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(RED))
            p.drawRoundedRect(badge, 8, 8)
            p.setFont(bf)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, text)
        p.end()


class StatusCard(QAbstractButton):
    """The SlimeVR link at the foot of the sidebar; a click retries when there is no link."""

    def __init__(self):
        super().__init__()
        self.title, self.detail, self.color = "SlimeVR", "", MUTED
        self.setFixedHeight(RAIL_ITEM)
        self.setCursor(Qt.CursorShape.ArrowCursor)

    def set_state(self, title, detail, color, clickable):
        if (title, detail, color) != (self.title, self.detail, self.color):
            self.title, self.detail, self.color = title, detail, color
            self.setToolTip(f"{title}. {detail}")
            self.setAccessibleName(f"{title}. {detail}")
            self.update()
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)

    def paintEvent(self, _e):
        """The same square block as a page in the rail: the dot where an icon would be,
        «SlimeVR» where a name would be; the full state is the tooltip."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        box = rail_box(r)
        if self.underMouse() and self.cursor().shape() == Qt.CursorShape.PointingHandCursor:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 10))
            p.drawRoundedRect(box, 8, 8)
        centre = QPointF(r.width() / 2, box.top() + 24)  # where an icon's middle is
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(self.color, 50))
        p.drawEllipse(centre, 9, 9)
        p.setBrush(QColor(self.color))
        p.drawEllipse(centre, 5, 5)
        rail_label(p, box, "SlimeVR", SOFT, False)
        p.end()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class DeviceItem(KeyFocus, QAbstractButton):
    """2.0: the headset or a controller in the rail: charge ring, charge, short name.

    Hover: a tooltip with the charge and how long it lasts; click: its details on the right
    (the same rounded square as an open page shows which one is picked)."""

    H = 70  # three fit with the update reminder in a 700 px tall window
    RING = 30.0

    def __init__(self):
        super().__init__()
        self.dev, self.pickable, self.on = None, True, False
        self.setFixedHeight(self.H)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def set_dev(self, dev, picked, pickable):
        self.dev, self.pickable, self.on = dev, pickable, picked
        self.setCursor(Qt.CursorShape.PointingHandCursor if pickable else Qt.CursorShape.ArrowCursor)
        left = dev.a[1] if dev.a and dev.a[1] not in ("", "—") else ""
        tone = RED if dev.bat is not None and dev.bat <= 20 else INK
        pct = pct_text(_round(dev.bat))
        more = tr("хватит ~{left}", left=left) if left else dev.state
        lines = [f"<b>{dev.name}</b>", f"<span style='color:{tone}'>{pct}</span> · {more}"]
        if pickable:
            hint = tr("Нажмите — подробности")
            lines.append(f"<span style='color:{ACCENT}'>{hint}</span>")
        tip = "<br>".join(lines)
        if tip != self.toolTip():
            self.setToolTip(tip)
            self.setAccessibleName(f"{dev.name}. {pct_text(_round(dev.bat))}")
        self.update()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def paintEvent(self, _e):
        if self.dev is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        box = QRectF((r.width() - 72) / 2, 1, 72, r.height() - 2)
        on = self.on
        if on or (self.underMouse() and self.pickable):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 24 if on else 10))
            p.drawRoundedRect(box, 8, 8)
        if self.key_ring():
            focus_ring(p, box, 8)
        dev = self.dev
        centre = QPointF(r.width() / 2, box.top() + 19)
        draw_device_badge(p, centre, self.RING, dev, screen_ratio(self), 3.0)
        f = font(13, SEMI)
        p.setFont(f)
        p.setPen(QColor(RED if dev.bat is not None and dev.bat <= 20 else INK))
        value = QRectF(box.left(), box.top() + 35, 72, 17)
        p.drawText(value, Qt.AlignmentFlag.AlignCenter, pct_text(_round(dev.bat)))
        f2 = font(11, MEDIUM)
        p.setFont(f2)
        p.setPen(QColor(SOFT))
        p.drawText(
            QRectF(box.left() + 2, box.top() + 51, 68, 15),
            Qt.AlignmentFlag.AlignCenter,
            elide(dev.short_name, f2, 68),
        )
        p.end()


def _round(b):
    return None if b is None else int(round(b))


class DeviceRail(QWidget):
    """2.0: headset and controllers above the SlimeVR link, under a thin line.

    Shrinks with the window: in a short window only the devices that fit are shown (the
    headset first), so the rail never makes the window's minimum height larger."""

    picked = Signal(str)
    TOP, BOTTOM = 9, 4

    def __init__(self):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.items: list[DeviceItem] = []
        self.count = 0
        self.hide()

    def sizeHint(self):
        return QSize(88, self.TOP + DeviceItem.H * self.count + self.BOTTOM if self.count else 0)

    def minimumSizeHint(self):
        return QSize(0, 0)

    def set_devices(self, devs, picked_id, pickable):
        while len(self.items) < len(devs):
            item = DeviceItem()
            item.setParent(self)
            item.clicked.connect(lambda _c=False, it=item: self._click(it))
            self.items.append(item)
        for i, item in enumerate(self.items[: len(devs)]):
            item.set_dev(devs[i], devs[i].id == picked_id, pickable)
        if len(devs) != self.count:
            self.count = len(devs)
            self.updateGeometry()
            self._place()
        self.setVisible(bool(devs))

    def _place(self):
        fit = max(0, int((self.height() - self.TOP - self.BOTTOM) // DeviceItem.H))
        for i, item in enumerate(self.items):
            shown = i < min(self.count, fit)
            if shown:
                item.setGeometry(0, self.TOP + i * DeviceItem.H, self.width(), DeviceItem.H)
            item.setVisible(shown)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def _click(self, item):
        if item.pickable and item.dev is not None:
            self.picked.emit(item.dev.id)

    def paintEvent(self, _e):
        if not any(it.isVisible() for it in self.items):
            return
        p = QPainter(self)
        p.setPen(QPen(qcolor("#FFFFFF", 17), 1))
        p.drawLine(QPointF(18, 0.5), QPointF(self.width() - 18, 0.5))
        p.end()


class UpdateCard(QWidget):
    """«Доступна версия 1.1.0» with «Обновить» and «Позже», floating in the window's corner.

    Laid out like the app's other cards: a round accent badge with the update icon, the title
    and a line under it, the buttons below; the download shows as a bar in the same place.
    Nothing installs by itself: «Обновить» downloads the release, then SlimeWrist closes,
    swaps its files and opens again. «Позже» hides the card; the update stays in Settings.
    """

    def __init__(self, on_update, on_later):
        super().__init__()
        from PySide6.QtWidgets import QGraphicsDropShadowEffect

        from .style import Button

        self.progress = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(14)
        self.badge = QLabel()
        self.badge.setFixedSize(36, 36)
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge.setPixmap(ui_pixmap("download", ON_ACCENT, 18))
        self.badge.setStyleSheet(f"background:{ACCENT}; border-radius:18px;")
        lay.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignTop)
        body = QVBoxLayout()
        body.setSpacing(2)
        self.title = QLabel()
        self.title.setFont(font(14, SEMI))
        self.title.setStyleSheet(f"color:{INK}; background:transparent;")
        self.detail = QLabel()
        self.detail.setFont(font(13))
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet(f"color:{MUTED}; background:transparent;")
        body.addWidget(self.title)
        body.addWidget(self.detail)
        body.addSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(s)
        self.update_btn = Button(tr("Обновить"), None, "primary")
        self.update_btn.clicked.connect(on_update)
        self.later_btn = Button(tr("Позже"), None, "ghost")
        self.later_btn.clicked.connect(on_later)
        row.addWidget(self.update_btn)
        row.addWidget(self.later_btn)
        row.addStretch(1)
        body.addLayout(row)
        lay.addLayout(body, 1)
        # it floats over the page: a soft shadow lifts it off, as Windows notifications do
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(qcolor("#000000", 110))
        self.setGraphicsEffect(shadow)
        self.hide()

    def set_state(self, title, detail, buttons, progress=None):
        self.title.setText(title)
        self.detail.setText(detail)
        self.progress = progress
        if not buttons:
            drop_focus(self)  # the clicked button goes: no keyboard ring on the next control
        self.update_btn.setVisible(buttons)
        self.later_btn.setVisible(buttons)
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(qcolor("#FFFFFF", 22), 1))
        p.setBrush(QColor(CARD))  # opaque, like the page's cards
        p.drawRoundedRect(r, RADIUS, RADIUS)
        if self.progress is not None:
            x = self.detail.mapTo(self, self.detail.rect().bottomLeft()).x()
            track = QRectF(x, self.height() - 16 - 4, self.width() - 16 - x, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor("#FFFFFF", 20))
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(
                QRectF(track.left(), track.top(), max(4.0, track.width() * self.progress), 4), 2, 2
            )
        p.end()


class Sidebar(QWidget):
    """A narrow rail, as in SlimeVR: the logo on top, the pages as icon-over-name buttons,
    the SlimeVR link at the foot. The update notice floats over the page (see the window)."""

    navigate = Signal(str)
    WIDE = NARROW = 88

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.brand = QWidget()
        self.brand.setFixedHeight(72)  # room for the logo at a size that reads
        self.brand.setProperty("systemTitleBar", True)  # WindowsFrame: drag the window from here
        bl = QHBoxLayout(self.brand)
        bl.setContentsMargins(22, 0, 0, 0)
        bl.setSpacing(10)
        bl.addStretch(0)  # grows only in the compact sidebar, to centre the logo
        self.logo = QLabel()
        self.logo.setFixedSize(44, 36)  # the app's mark, readable at a glance
        # scaled once, smoothly, for the screen's pixel ratio (setScaledContents is jagged)
        # logo.png has wide transparent margins: crop to the mark itself, then fit 44 × 36
        ratio = screen_ratio()
        path = os.path.join(HERE, "assets", "logo.png")
        pm = QPixmap(path)
        try:
            from PIL import Image

            with Image.open(path) as im:
                box = im.getchannel("A").getbbox() if "A" in im.getbands() else None
            if box:
                pm = pm.copy(box[0], box[1], box[2] - box[0], box[3] - box[1])
        except (OSError, ValueError):
            pass  # the whole picture, margins and all
        pm = pm.scaled(
            round(44 * ratio),
            round(36 * ratio),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        pm.setDevicePixelRatio(ratio)
        self.logo.setPixmap(pm)
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(self.logo)
        self.name = QLabel("SlimeWrist")
        self.name.setFont(font(14, SEMI))
        self.name.setStyleSheet(f"color:{INK}; background:transparent;")
        bl.addWidget(self.name)
        bl.addStretch(1)
        lay.addWidget(self.brand)
        self.items = {}
        for key, icon, text in (
            ("trackers", "monitor", tr("Обзор")),
            ("settings", "sliders", tk("nav.settings", "Настройки")),  # the 88 px menu: a short word
            ("help", "help_check", tr("Справка")),
        ):
            item = NavItem(key, icon, text)
            item.clicked.connect(lambda _c=False, k=key: self.navigate.emit(k))
            lay.addWidget(item)
            self.items[key] = item
        lay.addStretch(1)
        self.devices = DeviceRail()  # 2.0: headset and controllers, over the SlimeVR link
        lay.addWidget(self.devices)
        # after «Позже» on the update notice: a standing reminder above the SlimeVR link;
        # clicking it starts the update (it never starts on its own)
        self.update_item = NavItem("update", "download", tr("Обновить"))
        self.update_item.setCheckable(False)
        self.update_item.accent = True
        self.update_item.setToolTip(tr("Доступна новая версия SlimeWrist — нажмите, чтобы обновить"))
        self.update_item.hide()
        lay.addWidget(self.update_item)
        self.update_card = None  # set by the window when update checks are on
        self.status = StatusCard()
        lay.addWidget(self.status)
        self.set_compact(False)

    def set_current(self, key):
        for k, item in self.items.items():
            item.setChecked(k == key)

    def set_compact(self, _compact=True):
        """Always the rail: the logo alone, centred; pages and the link in rail form."""
        self.setFixedWidth(self.WIDE)
        self.compact = True
        self.name.setVisible(False)
        brand = self.brand.layout()
        brand.setContentsMargins(0, 0, 0, 0)
        brand.setStretch(0, 1)
        brand.setStretch(brand.count() - 1, 1)
        for item in self.items.values():
            item.compact = True
            item.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(CARD))  # a lighter column than the page, like Steam's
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
