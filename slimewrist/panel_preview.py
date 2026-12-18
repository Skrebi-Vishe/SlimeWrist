# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The wrist panel in an ordinary window: try every page and the notices without SteamVR.

The mouse plays the controller ray: pointing is hovering, a click is the trigger.
On the right is a sketch of the headset view where notices appear in the place and
size chosen in the settings.

Two sources of trackers:
  * «Мой SlimeVR» — the real connection and config.json, exactly like in VR;
  * «Пример трекеров» — eight made-up trackers; nothing is saved.
"""

import os
import time

from PIL import Image, ImageDraw
from PySide6 import QtCore, QtGui, QtWidgets

from . import notices
from .i18n import tr

VIEW_W, VIEW_H = 640, 420
PX_PER_M = 560  # headset view scale: one metre ahead ≈ this many pixels
BG = "#0B1018"


def _qpixmap(img):
    img = img.convert("RGBA")
    qimg = QtGui.QImage(img.tobytes(), img.width, img.height, img.width * 4, QtGui.QImage.Format_RGBA8888)
    return QtGui.QPixmap.fromImage(qimg.copy())


def _headset_view(cfg, notice):
    """Dark view from the headset with the gaze point and the notice, if one is up."""
    img = Image.new("RGBA", (VIEW_W, VIEW_H), (14, 20, 30, 255))
    d = ImageDraw.Draw(img)
    for y in range(VIEW_H):  # soft vertical gradient
        t = y / VIEW_H
        d.line([(0, y), (VIEW_W, y)], fill=(int(14 + 14 * t), int(20 + 18 * t), int(30 + 26 * t), 255))
    cx, cy = VIEW_W / 2, VIEW_H / 2
    d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=(255, 255, 255, 70))
    if notice is not None:
        x, y = notices.POSITIONS.get(cfg.get("notify_pos", "bottom"), notices.POSITIONS["bottom"])
        x += float(cfg.get("notify_dx_cm", 0) or 0) / 100
        y += float(cfg.get("notify_dy_cm", 0) or 0) / 100
        width = notices.SIZES.get(cfg.get("notify_size", "m"), notices.SIZES["m"]) * PX_PER_M
        card = notices.render(notice)
        card = card.resize((round(width), round(width * card.height / card.width)), Image.LANCZOS)
        img.alpha_composite(
            card, (round(cx + x * PX_PER_M - card.width / 2), round(cy - y * PX_PER_M - card.height / 2))
        )
    return img


class PanelView(QtWidgets.QLabel):
    """Shows the panel image and turns mouse moves and clicks into ray hover and trigger."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.setMouseTracking(True)
        self.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)
        self.mouse = None

    def mouseMoveEvent(self, e):
        self.mouse = (e.position().x(), e.position().y())

    def leaveEvent(self, _e):
        self.mouse = None

    def mousePressEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self.window.press((e.position().x(), e.position().y()))


class PreviewWindow(QtWidgets.QWidget):
    def __init__(self, real_panel, reload_cfg):
        super().__init__()
        from .demo import build_panel

        self.real, self.reload_cfg = real_panel, reload_cfg
        self.demo = build_panel()
        self.panel = real_panel
        self.notices = notices.Notices()
        self.notice, self.notice_until = None, 0.0
        self.image = None

        self.setWindowTitle(tr("SlimeWrist — панель без шлема"))
        self.setStyleSheet(f"background:{BG}; color:#C6D1E2; font-size:13px;")
        self.view = PanelView(self)
        self.headset = QtWidgets.QLabel()
        self.status = QtWidgets.QLabel(tr("Мышь — это луч, клик — курок."))
        self.source = QtWidgets.QPushButton()
        self.source.setCursor(QtCore.Qt.PointingHandCursor)
        self.source.setStyleSheet(
            "QPushButton{background:#2B3748;border:1px solid #333E4E;border-radius:14px;"
            "padding:6px 14px;color:#E3EAF4;font-weight:600}"
            "QPushButton:hover{background:#344257}"
        )
        self.source.clicked.connect(self.switch_source)

        right = QtWidgets.QVBoxLayout()
        right.addWidget(QtWidgets.QLabel(tr("Вид из шлема — здесь появляются уведомления")))
        right.addWidget(self.headset)
        right.addWidget(self.source, alignment=QtCore.Qt.AlignLeft)
        right.addWidget(self.status)
        right.addStretch(1)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(16, 16, 16, 16)
        row.setSpacing(20)
        row.addWidget(self.view, alignment=QtCore.Qt.AlignTop)
        row.addLayout(right)
        self._label_source()

        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        self.tick(force=True)

    def _label_source(self):
        demo = self.panel is self.demo
        self.source.setText(tr("Показать мой SlimeVR") if demo else tr("Показать пример трекеров"))
        self.status.setText(
            tr("Пример: восемь выдуманных трекеров, настройки не сохраняются.")
            if demo
            else tr("Мой SlimeVR: настройки сохраняются в config.json, как в VR.")
        )

    def switch_source(self):
        self.panel = self.real if self.panel is not self.demo else self.demo
        self.panel.content_key = self.panel.last_key = None
        self.notices = notices.Notices()
        self._label_source()
        self.tick(force=True)

    def hide_panel(self):
        self.status.setText(tr("В VR панель сейчас скрылась бы. Здесь она остаётся на месте."))

    def press(self, xy):
        bid = self.panel.press(xy, hide_cb=self.hide_panel)
        if bid:
            self.tick(force=True)

    def tick(self, force=False):
        p = self.panel
        if p is self.real and self.reload_cfg():
            p.apply_config()
        if p.flash and time.time() > p.flash_until:
            p.flash = None
        img = p.draw(hover_xy=self.view.mouse, force=force)
        if img is not None:
            self.image = img
            self.view.setPixmap(_qpixmap(img))
            if self.view.size() != QtCore.QSize(img.width, img.height):
                self.view.setFixedSize(img.width, img.height)
                self.adjustSize()  # the window follows the panel height

        now = time.monotonic()
        found = self.notices.update(getattr(p, "last_rows", ()), int(p.cfg.get("low_battery", 20)), now)
        if found and p.cfg.get("notify", True):
            self.notice, self.notice_until = found, now + 6
        if getattr(p, "test_notice", False):
            p.test_notice = False
            self.notice, self.notice_until = notices.sample(), now + 4
        if self.notice and now > self.notice_until:
            self.notice = None
        key = (self.notice, p.cfg.get("notify_pos"), p.cfg.get("notify_size"))
        if force or key != getattr(self, "_view_key", None):
            self._view_key = key
            self.headset.setPixmap(_qpixmap(_headset_view(p.cfg, self.notice)))


def run(panel, reload_cfg):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    icon = os.path.join(os.path.dirname(__file__), "assets", "logo.png")
    if os.path.exists(icon):
        app.setWindowIcon(QtGui.QIcon(icon))
    win = PreviewWindow(panel, reload_cfg)
    win.show()
    app.exec()
