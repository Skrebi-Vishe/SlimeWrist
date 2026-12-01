"""Tracker tiles (the «Плитки» view) and the empty states of the overview page."""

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
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from .common import (
    BOLD,
    INK,
    MUTED,
    ON_ACCENT,
    SEMI,
    SOFT,
    Size,
    css,
    draw_badge,
    draw_ring,
    elide,
    font,
    qcolor,
    text_label,
    ui_pixmap,
)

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

    def columns(self):
        """Up to four columns, at least two from 820 px wide (as the design's grid)."""
        s = self.size_
        cell = 236 + self.GAP
        fit = int((self.width() + self.GAP) // cell)
        return max(2 if s.narrow else 1, min(4, fit))

    def _boxes(self):
        n, w = len(self.looks), self.width()
        if self.mode == "list":
            h = (
                max(52.0, min(72.0, (self.viewport_h - 2 - 6 * (n - 1)) / n)) if n else 52.0
            )  # rows share the height
            return [QRectF(0, i * (h + 6), w, h) for i in range(n)]
        cols = self.columns()
        tw = (w - self.GAP * (cols - 1)) / cols
        th = 112.0  # compact tiles at every size: a desktop window, not a wall display
        return [QRectF((i % cols) * (tw + self.GAP), (i // cols) * (th + self.GAP), tw, th) for i in range(n)]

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
            radius = 16 if self.mode == "list" else 20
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
        text = look.bat_short()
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
        ring = 56
        c = QPointF(box.left() + 14 + ring / 2, box.center().y())
        draw_ring(p, QRectF(c.x() - 25, c.y() - 25, 50, 50), look.p, look.color, 4)
        draw_badge(p, c, ring * 0.36, look, int(ring * 0.36))
        x0, x1 = box.left() + 14 + ring + 14, box.right() - 14
        name_f, state_f = font(15, BOLD), font(13)
        cy = box.center().y()
        p.setFont(name_f)
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(x0, cy - 34, x1 - x0, 20), Qt.AlignmentFlag.AlignVCenter, elide(look.name, name_f, x1 - x0)
        )
        p.setFont(state_f)
        p.setPen(QColor(look.state_color))
        p.drawText(
            QRectF(x0, cy - 11, x1 - x0, 18),
            Qt.AlignmentFlag.AlignVCenter,
            elide(look.short, state_f, x1 - x0),
        )
        p.setFont(font(15, SEMI, mono=True))
        p.setPen(QColor(INK))
        p.drawText(QRectF(x0, cy + 10, x1 - x0, 20), Qt.AlignmentFlag.AlignVCenter, look.temp_short())
        self._battery(p, x1, cy + 20, look, self.size_.w >= 1700)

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
            look.bat_short(),
        )
        right -= 56 + 16
        p.setPen(QColor(INK))
        p.drawText(
            QRectF(right - 72, box.top(), 72, box.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
            look.temp_short(),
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
        "SlimeVR Server не запущен",
        "Окно подключится само, как только сервер заработает.",
        ["1. Запустите SlimeVR Server", "2. Дождитесь, пока он откроется", "3. Или нажмите «Повторить»"],
        "#F49598",
        "warning",
        "Повторить",
    ),
    "connecting": ("Подключение…", "Ищу SlimeVR Server на {host}.", [], "#71C8F2", "spinner", ""),
    "notrackers": (
        "Включите трекеры",
        "SlimeVR подключён, но трекеров пока нет.",
        [
            "1. Включайте трекеры в тёплой комнате",
            "2. Сразу положите неподвижно на 30 секунд",
            "3. Дальше 20 минут прогрева",
        ],
        "#F0C17A",
        "power",
        "",
    ),
}


class EmptyState(QFrame):
    """Shown instead of the trackers when SlimeVR is not running or no tracker is on."""

    def __init__(self, on_action):
        super().__init__()
        self.setObjectName("empty")
        self.setStyleSheet(
            f"#empty{{background:{css(theme.SURFACE, 158)}; border:1px solid {theme.BORDER};"
            f" border-radius:28px;}}"
        )
        outer = QVBoxLayout(self)
        outer.addStretch(1)
        holder = QWidget()
        holder.setMaximumWidth(520)
        box = QVBoxLayout(holder)
        box.setSpacing(16)
        self.icon = QLabel()
        self.icon.setFixedSize(88, 88)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = text_label("", 28, INK, BOLD)
        self.text = text_label("", 17, MUTED, wrap=True)
        self.steps = text_label("", 15, SOFT, wrap=True)
        for w in (self.title, self.text, self.steps):
            w.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.button = QPushButton()
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.button.setFixedHeight(56)
        self.button.setStyleSheet(
            f"QPushButton{{background:{theme.ACCENT}; color:{ON_ACCENT}; border:none;"
            f" border-radius:28px; padding:0 32px; font-size:17px; font-weight:700;}}"
            f"QPushButton:hover{{background:{theme.ACCENT_HOVER};}}"
        )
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
        self.icon.setPixmap(ui_pixmap(glyph, color, 38))
        self.icon.setStyleSheet(f"background:{css(color, 36)}; border-radius:44px;")
        self.button.setText(button)
        self.button.setVisible(bool(button))
