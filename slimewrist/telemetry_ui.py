"""Small cached-data painters, without blur effects or continuous idle timers."""
from functools import lru_cache
from PySide6.QtCore import Qt, QPointF, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QLinearGradient, QRadialGradient
from PySide6.QtWidgets import QWidget, QProgressBar, QApplication, QLabel
from .theme import MUTED, CONTROL
from .presentation import trace_segments


class StatusLabel(QLabel):
    def __init__(self):
        super().__init__()
        self.color = MUTED
        self.setContentsMargins(14,0,0,0)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def set_color(self, color):
        if self.color != color:
            self.color = color
            self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        center=QPointF(4,self.height()/2)
        fade=QRadialGradient(center,5)
        bright=QColor(self.color);bright.setAlpha(60)
        clear=QColor(self.color);clear.setAlpha(0)
        fade.setColorAt(0,bright);fade.setColorAt(1,clear)
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(fade);p.drawEllipse(center,5,5)
        p.setBrush(QColor(self.color));p.drawEllipse(center,2,2)
        p.end()


@lru_cache(maxsize=1)
def motion_allowed():
    import os
    if os.environ.get('SLIMEWRIST_REDUCED_MOTION') == '1':
        return False
    try:
        import ctypes
        enabled = ctypes.c_int(1)
        return bool(ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0) and enabled.value)
    except (AttributeError, OSError):
        return False


class SmoothProgress(QProgressBar):
    def __init__(self):
        super().__init__()
        self.setRange(0, 1000)
        self.setValue(0)
        self.setTextVisible(False)
        self._target = None
        self.animation = QVariantAnimation(self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(lambda value: self.setValue(round(value)))

    def show_fraction(self, fraction):
        target = round(min(1., max(0., fraction)) * 1000)
        if target == self._target:
            return
        previous = self._target
        self._target = target
        self.animation.stop()
        app = QApplication.instance()
        if previous is not None and self.isVisible() and motion_allowed() and not app.property('reduceMotion'):
            self.animation.setStartValue(float(self.value()))
            self.animation.setEndValue(float(target))
            self.animation.start()
        else:
            self.setValue(target)


class TemperatureTrace(QWidget):
    """Real 5-minute samples; time on X, stable >=1 °C range on Y, gaps stay gaps."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(24)
        self.samples, self.color = (), MUTED
        self.setToolTip('История температуры за последние 5 минут. Разрывы — нет свежих данных. Шкала по высоте не меньше 1 °C.')
        self.setAccessibleName('История температуры')

    def set_samples(self, samples, color):
        value = tuple(samples)
        if (value, color) != (self.samples, self.color):
            self.samples, self.color = value, color
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(CONTROL), 1))
        p.drawLine(0, self.height()-1, self.width(), self.height()-1)
        if len(self.samples) < 2:
            p.setPen(QColor(MUTED))
            f = p.font(); f.setPixelSize(11); p.setFont(f)
            text=p.fontMetrics().elidedText('История появится с новыми данными',Qt.TextElideMode.ElideRight,self.width())
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter, text)
            return
        end = self.samples[-1][0]
        values = [v for t,v in self.samples if t >= end-300]
        low, high = min(values), max(values)
        middle = (low+high)/2
        span = max(1., high-low)
        low = middle-span/2
        color = QColor(self.color)
        for segment in trace_segments(self.samples):
            points = [QPointF(max(1., (t-(end-300))/300*(self.width()-2)),
                             3+(1-(v-low)/span)*(self.height()-7)) for t,v in segment if t >= end-300]
            if len(points) < 2:
                continue
            path = QPainterPath(points[0])
            for point in points[1:]:
                path.lineTo(point)
            area = QPainterPath(path)
            area.lineTo(points[-1].x(), self.height()); area.lineTo(points[0].x(), self.height()); area.closeSubpath()
            fade = QLinearGradient(0, 0, 0, self.height())
            top = QColor(color); top.setAlpha(36)
            bottom = QColor(color); bottom.setAlpha(0)
            fade.setColorAt(0, top); fade.setColorAt(1, bottom)
            p.fillPath(area, fade)
            p.setPen(QPen(color, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawPath(path)
        p.end()
