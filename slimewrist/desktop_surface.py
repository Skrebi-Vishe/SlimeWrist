"""Opaque cached material: no scaled colour tiles or work in paintEvent."""

import time
import weakref

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QPointF, Qt, Signal, Slot
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame

from .ambient_field import ColorField, uniform
from .backdrop_color import tint_offset
from .material_raster import Rasterizer
from .theme import BACKGROUND_HEIGHT, BACKGROUND_STOPS, BORDER


class RasterBridge(QObject):
    ready = Signal(object)


class GradientFrame(QFrame):
    def __init__(self):
        super().__init__()
        self._tint = None
        self._field = uniform()
        self._raster = None
        self._image = None
        self._wanted = None
        self.gradient = QLinearGradient(0, 0, 0, BACKGROUND_HEIGHT)
        for position, color in BACKGROUND_STOPS:
            self.gradient.setColorAt(position, QColor(color))
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._bridge = RasterBridge(self)
        self._bridge.ready.connect(self._apply_raster, Qt.ConnectionType.QueuedConnection)
        bridge = weakref.ref(self._bridge)

        def notify(result):
            target = bridge()
            if target is not None:
                try:
                    target.ready.emit(result)
                except RuntimeError:
                    pass

        self._renderer = Rasterizer(notify)
        self.destroyed.connect(self._renderer.close)
        self.set_tint(None)

    def _request(self):
        dpr = self.devicePixelRatioF()
        size = (max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
        self._wanted = self._renderer.request(self._field, size, dpr)

    def set_tint(self, value):
        field = value if isinstance(value, ColorField) else uniform(value)
        changed = field != self._field or self._tint is None
        if not changed and self._image is not None:
            return False
        self._field = field
        self._tint = tint_offset(field.average)
        if changed or self._image is None:
            self._request()
        return changed

    @Slot(object)
    def _apply_raster(self, _payload=None):
        raster = self._renderer.take()
        if raster is None or self._renderer.closed:
            return
        dpr = self.devicePixelRatioF()
        if (
            raster.size != (round(self.width() * dpr), round(self.height() * dpr))
            or abs(raster.dpr - dpr) > 0.001
        ):
            return
        self._raster = raster  # Keep the native pixel storage alive with the QImage.
        self._image = QImage(raster.pixels, *raster.size, raster.size[0] * 4, QImage.Format.Format_RGB32)
        self._image.setDevicePixelRatio(raster.dpr)
        self.update()

    def wait_until_ready(self, timeout=2.0):
        """Screenshot/test barrier only; never called by live painting or moving."""
        self._request()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QCoreApplication.processEvents()
            if self._raster is not None and self._raster.key == self._wanted:
                return True
            if self._renderer.stats['error']:
                raise RuntimeError(self._renderer.stats['error'])
            time.sleep(0.001)
        raise TimeoutError('Material raster did not become ready')

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, '_renderer'):
            self._request()

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange and hasattr(self, '_renderer'):
            self._request()
        return result

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, '_renderer'):
            self._request()

    def hideEvent(self, event):
        if hasattr(self, '_renderer'):
            self._renderer.pause()
        super().hideEvent(event)

    def close_renderer(self):
        self._renderer.close()

    def closeEvent(self, event):
        self.close_renderer()
        super().closeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        have = self._image is not None and abs(self._raster.dpr - self.devicePixelRatioF()) < 0.001
        covers = (
            have
            and self._raster.size[0] >= round(self.width() * self.devicePixelRatioF())
            and self._raster.size[1] >= round(self.height() * self.devicePixelRatioF())
        )
        if not covers:
            painter.fillRect(event.rect(), self.gradient)
        if have:
            # Device-sized image at 1:1 pixels. During resize crop the previous
            # cache until its replacement arrives; never stretch coarse pixels.
            painter.drawImage(QPointF(0, 0), self._image)
        painter.setPen(QPen(QColor(BORDER), 1))
        painter.drawRect(0, 0, self.width() - 1, self.height() - 1)
        painter.end()
