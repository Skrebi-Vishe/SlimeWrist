"""Compact, accessible desktop navigation with inset selection."""
from PySide6.QtCore import Qt, QRect, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QImage
from PySide6.QtWidgets import QPushButton, QWidget
from .desktop_style import icon
from .branding import ASSETS, logo_image
from .theme import ACCENT, ACCENT_HOVER, SECONDARY, WHITE, NAV_ACTIVE, NAV_HOVER


class WatchMark(QWidget):
    """Owner's cloud logo; original alpha/colors, rendered from a 512 px master."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(48,48)
        self.setAccessibleName('Логотип SlimeWrist')
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._logo=QPixmap(str(ASSETS/'logo.png'))
        self._logo_dpr=None
        if self._logo.isNull():
            raise RuntimeError('Missing SlimeWrist logo asset')

    def paintEvent(self,event):
        dpr=self.devicePixelRatioF()
        if self._logo_dpr!=dpr:
            pixels=max(1,round(48*dpr))
            prepared=logo_image(pixels)
            raw=prepared.tobytes()
            image=QImage(raw,pixels,pixels,pixels*4,QImage.Format.Format_RGBA8888)
            self._logo=QPixmap.fromImage(image.copy())
            self._logo.setDevicePixelRatio(dpr)
            self._logo_dpr=dpr
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not self.isEnabled():painter.setOpacity(.45)
        painter.drawPixmap(0,0,self._logo)
        painter.end()


class NavButton(QPushButton):
    """A real Qt button with stable icon alignment in both menu widths."""
    def __init__(self, caption, glyph):
        super().__init__(caption)
        self.caption = caption
        self.compact = False
        self._keyboard_focus = False
        self.setFixedHeight(44)
        self.setMinimumWidth(0)
        self.setAccessibleName(caption)
        self.setToolTip(caption)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.set_glyph(glyph)

    def set_glyph(self, glyph):
        self._normal_icon = icon(glyph, SECONDARY, 18)
        self._active_icon = icon(glyph, WHITE, 18)
        self.setIcon(self._normal_icon)
        self.update()

    def set_compact(self, compact):
        self.compact = compact
        self.setText('' if compact else self.caption)
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update()

    def focusInEvent(self, event):
        self._keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason,
                                                  Qt.FocusReason.BacktabFocusReason,
                                                  Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if not self.isEnabled():
            p.setOpacity(.45)
        if self.isChecked() or self.underMouse() or self.isDown():
            p.setBrush(QColor(NAV_ACTIVE if self.isChecked() else NAV_HOVER))
            p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 4, 4)
        if self.isChecked():
            p.setBrush(QColor(ACCENT))
            p.drawRoundedRect(QRectF(0, 12, 3, 20), 1.5, 1.5)
        x = (self.width() - 18) // 2 if self.compact else 14
        chosen = self._active_icon if self.isChecked() else self._normal_icon
        chosen.paint(p, QRect(x, 13, 18, 18))
        if not self.compact:
            font = QFont('Segoe UI')
            font.setPixelSize(14)
            font.setWeight(QFont.Weight.DemiBold if self.isChecked() else QFont.Weight.Normal)
            p.setFont(font)
            p.setPen(QColor(WHITE if self.isChecked() else SECONDARY))
            p.drawText(QRect(44, 0, self.width()-50, self.height()),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.caption)
        if self.hasFocus() and self._keyboard_focus:
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ACCENT_HOVER), 1))
            p.drawRoundedRect(QRectF(.5, .5, self.width()-1, self.height()-1), 7, 7)
        p.end()
