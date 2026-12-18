# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Shared pieces of the PC window: colours, fonts, sizes and basic controls."""

import os

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from .. import theme
from ..i18n import lang, tr

GUIDE_URL = "https://skrebi-vishe.github.io/Skrebi-Vishe/Slime-VR-setup/"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the slimewrist folder
ICON_DIR = os.path.join(HERE, "icons")

INK, MUTED, SOFT, FAINT = theme.TEXT, theme.MUTED, theme.SECONDARY, theme.PC_FAINT
ON_ACCENT = "#0E1621"
BOLD, SEMI, MEDIUM = QFont.Weight.Bold, QFont.Weight.DemiBold, QFont.Weight.Medium


class SafeSpin(QSpinBox):
    """Number field that ignores the mouse wheel, so scrolling the page never changes a value."""

    def __init__(self):
        super().__init__()
        self.lineEdit().setTextMargins(11, 0, 0, 0)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def wheelEvent(self, event):
        event.ignore()


# ---------------------------------------------------------------- helpers


def css(color, alpha=255):
    """Stylesheet colour with an integer alpha (Qt reads 0–255, not 0–1)."""
    c = QColor(color)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(alpha)})"


def qcolor(color, alpha=255):
    c = QColor(color)
    c.setAlpha(int(alpha))
    return c


# Set by ``window.apply_scale``: at a scale other than 100 % glyphs are placed by
# their exact widths instead of being snapped to whole pixels, which otherwise
# leaves uneven gaps between letters.
SCALED_TEXT = False


def text_font(f: QFont) -> QFont:
    """Apply the window-wide text settings to a font."""
    if SCALED_TEXT:
        f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


# Japanese and Chinese: Segoe UI has no such letters, Windows' own UI font for them comes next
CJK_FAMILY = {"ja": "Yu Gothic UI", "zh-Hans": "Microsoft YaHei UI"}


def ui_qfont() -> QFont:
    """Segoe UI, with the Windows UI font of the interface language behind it."""
    f = QFont("Segoe UI")
    extra = CJK_FAMILY.get(lang())
    if extra:
        f.setFamilies(["Segoe UI", extra])
    return f


def font(size, weight=QFont.Weight.Normal, mono=False):
    """Segoe UI; ``mono`` makes digits equally wide so values do not jump."""
    f = text_font(ui_qfont())
    f.setPixelSize(int(size))
    f.setWeight(weight)
    if mono:
        try:
            f.setFeature(QFont.Tag("tnum"), 1)
        except (AttributeError, TypeError):  # Qt older than 6.7
            pass
    return f


def text_label(text="", size=15, color=INK, weight=QFont.Weight.Normal, wrap=False):
    w = QLabel(text)
    w.setFont(font(size, weight))
    w.setStyleSheet(f"color:{color}; background:transparent;")
    w.setWordWrap(wrap)
    return w


def card(name, alpha=220, radius=28):
    """Rounded translucent surface; the object name keeps the style off its children."""
    f = QFrame()
    f.setObjectName(name)
    f.setStyleSheet(
        f"#{name}{{background:{css(theme.SURFACE, alpha)}; border:1px solid {theme.BORDER};"
        f" border-radius:{radius}px;}}"
    )
    return f


def elide(text, f, width):
    return QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, int(max(0, width)))


_icon_cache: dict = {}


def screen_ratio(device=None) -> float:
    """Device pixels per logical pixel: of the painted widget if given, else of the main screen."""
    if device is not None:
        try:
            return float(device.devicePixelRatioF())
        except (AttributeError, RuntimeError):
            pass
    screen = QGuiApplication.primaryScreen()
    return float(screen.devicePixelRatio()) if screen is not None else 1.0


def tinted_pixmap(path, color, size, ratio=None) -> QPixmap:
    """A one-colour icon made for the exact device pixels it will cover.

    The source PNG is shrunk once with Qt's smooth (area-averaging) filter to
    ``size × ratio`` pixels and then tinted, so drawing it is a 1:1 copy with no
    further resampling — that is what keeps the edges smooth instead of stepped.
    """
    ratio = ratio or screen_ratio()
    key = (path, color, size, round(ratio, 3))
    if key not in _icon_cache:
        px = max(1, round(size * ratio))
        src = QImage(path)
        img = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        if not src.isNull():
            src = src.scaled(
                px, px, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            p = QPainter(img)
            p.drawImage(0, 0, src)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            p.fillRect(img.rect(), QColor(color))
            p.end()
        pm = QPixmap.fromImage(img)
        pm.setDevicePixelRatio(ratio)
        _icon_cache[key] = pm
    return _icon_cache[key]


def body_pixmap(name, color, size, ratio=None) -> QPixmap:
    """Body-part icon from ``icons/`` tinted with one colour (cached)."""
    return tinted_pixmap(os.path.join(ICON_DIR, f"{name}.png"), color, size, ratio)


def draw_icon(p, x, y, pm) -> None:
    """Draw a pixmap from ``tinted_pixmap`` on whole device pixels, so it is copied 1:1."""
    ratio = pm.devicePixelRatio() or 1.0
    p.drawPixmap(QPointF(round(x * ratio) / ratio, round(y * ratio) / ratio), pm)


def draw_ring(p, rect, value, color, width):
    """Grey track and a coloured arc from 12 o'clock, clockwise."""
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(qcolor("#FFFFFF", 26), width))
    p.drawEllipse(rect)
    if value > 0:
        pen = QPen(QColor(color), width)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 90 * 16, -int(360 * 16 * min(1.0, value)))



def draw_device_badge(p, center, ring, it, ratio, width=4.0):
    """A SteamVR device (``wrist_panel.Dev``): charge ring, tinted disc and icon, all painted,
    so nothing square shows behind it on any background."""
    half = ring / 2
    inset = half - width / 2
    rect = QRectF(center.x() - inset, center.y() - inset, ring - width, ring - width)
    draw_ring(p, rect, it.p, it.color, width)
    r = ring * 0.36
    p.setPen(QPen(qcolor(it.color, 97), 1))
    p.setBrush(qcolor(it.color, 41))
    p.drawEllipse(center, r, r)
    size = max(8, int(ring * 0.42))
    path = it.icon if os.path.isabs(str(it.icon)) else os.path.join(ICON_DIR, f"{it.icon}.png")
    draw_icon(p, center.x() - size / 2, center.y() - size / 2, tinted_pixmap(path, it.light, size, ratio))

def drop_focus(widget):
    """Before hiding ``widget``: if the keyboard focus is inside it, give it to the window.

    Otherwise Qt moves the focus on to the next control as if Tab had been pressed, and that
    control shows its keyboard ring after a plain mouse click («Позже», «×»)."""
    from PySide6.QtWidgets import QApplication

    focused = QApplication.focusWidget()
    if focused is not None and (focused is widget or widget.isAncestorOf(focused)):
        widget.window().setFocus(Qt.FocusReason.OtherFocusReason)


def draw_problem_icon(p, x, cy, look, size=14):
    """The small icon saying what the problem is (no connection, cold, low charge), drawn
    from ``x`` and centred on ``cy`` in the state's colour. Returns the width used (0 if none)."""
    name = getattr(look, "problem_icon", None)
    if not name:
        return 0
    color = look.state_color
    if name == "battery":  # a small battery outline with a sliver of charge
        body = QRectF(x + 0.75, cy - size * 0.32 + 0.75, size - 2.5, size * 0.64 - 1.5)
        p.setPen(QPen(QColor(color), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body, 2, 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRect(QRectF(body.right() + 0.7, cy - size * 0.13, 1.4, size * 0.26))
        p.drawRoundedRect(QRectF(body.left() + 2, body.top() + 2, 2.5, body.height() - 4), 0.8, 0.8)
    else:
        draw_icon(p, x, cy - size / 2, ui_pixmap(name, color, size, screen_ratio(p.device())))
    return size + 6


def draw_badge(p, center, radius, look, icon_size):
    """Tinted circle with the light body icon inside."""
    p.setPen(QPen(qcolor(look.color, 97), 1))
    p.setBrush(qcolor(look.color, 41))
    p.drawEllipse(center, radius, radius)
    pm = body_pixmap(look.icon, look.light, icon_size, screen_ratio(p.device()))
    draw_icon(p, center.x() - icon_size / 2, center.y() - icon_size / 2, pm)


class Size:
    """The design's breakpoints for a window of ``w`` × ``h``."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.wide = w >= 1500
        self.mid = w >= 1100
        self.narrow = w >= 820  # in the design «narrow» means «at least 820 px»
        self.roomy = w >= 1300
        self.short = h < 660
        self.pad_x = 32 if self.mid else 24 if self.narrow else 16
        self.pad_y = 24 if self.mid else 20 if self.narrow else 14
        self.pad_b = 32 if self.mid else 24 if self.narrow else 16
        self.gap = 16 if self.mid else 12 if self.narrow else 10


# ---------------------------------------------------------------- basic controls


KEY_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)


class KeyFocus:
    """Mixin: the focus ring shows only when focus came from the keyboard (Tab), as in Windows 11.

    A window gets focus on its first control when it opens; a ring there after a mouse click
    looks like a selection, not like keyboard focus.
    """

    _key_focus = False

    def focusInEvent(self, e):
        self._key_focus = e.reason() in KEY_REASONS
        super().focusInEvent(e)  # type: ignore[misc]

    def focusOutEvent(self, e):
        self._key_focus = False
        super().focusOutEvent(e)  # type: ignore[misc]

    def key_ring(self):
        return self._key_focus and self.hasFocus()  # type: ignore[attr-defined]


def focus_ring(p, rect, radius):
    p.setPen(QPen(QColor(theme.ACCENT), 2))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), max(0, radius - 1), max(0, radius - 1))


class Clickable(KeyFocus, QAbstractButton):
    """Painted button: subclasses draw themselves; hover repaints."""

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMouseTracking(True)

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)


class Segmented(QFrame):
    """Options in a dark groove; exactly one is selected.

    ``look``: "accent" — settings (selected in accent blue); "nav" and "small" — quiet white
    selection for the navigation and the trackers header.
    """

    def __init__(self, options, value, on_change, height=40, size=15, pad=18, look="accent"):
        super().__init__()
        self.setObjectName("groove")
        radius = height // 2 + (3 if look == "small" else 4)
        edge = f" border:1px solid {css('#FFFFFF', 15)};" if look == "nav" else ""
        self.setStyleSheet(f"#groove{{background:{css('#000000', 61)}; border-radius:{radius}px;{edge}}}")
        lay = QHBoxLayout(self)
        m = 3 if look == "small" else 4
        lay.setContentsMargins(m, m, m, m)
        lay.setSpacing(4 if look == "nav" else 3)
        self.buttons, self.value, self.on_change = {}, value, on_change
        self.height_, self.size, self.pad, self.look = height, size, pad, look
        for key, label in options:
            b = QPushButton(label)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setFixedHeight(height)
            b.clicked.connect(lambda _c=False, k=key: self.choose(k))
            lay.addWidget(b)
            self.buttons[key] = b
        self.restyle()

    def _style(self, on):
        if self.look == "accent":
            bg, ink, hover = (
                (theme.ACCENT, ON_ACCENT, theme.ACCENT_HOVER)
                if on
                else ("transparent", SOFT, css("#FFFFFF", 15))
            )
        else:
            bg, ink, hover = (
                (css("#FFFFFF", 31), "#FFFFFF", css("#FFFFFF", 36))
                if on
                else ("transparent", MUTED, css("#FFFFFF", 15))
            )
        return (
            f"QPushButton{{background:{bg}; color:{ink}; border:none; border-radius:{self.height_ // 2}px;"
            f" padding:0 {self.pad}px; font-size:{self.size}px; font-weight:600;}}"
            f"QPushButton:hover{{background:{hover};}}"
        )

    def restyle(self):
        for key, b in self.buttons.items():
            style = self._style(key == self.value)
            if b.styleSheet() != style:
                b.setStyleSheet(style)

    def set_value(self, value):
        if value != self.value:
            self.value = value
            self.restyle()

    def choose(self, key):
        if key != self.value:
            self.set_value(key)
            self.on_change(key)


class Toggle(Clickable):
    """A 40 × 22 switch, the size of the other 32 px controls' content (Windows 11 proportions)."""

    W, H = 40, 22

    def __init__(self, on, on_change):
        super().__init__()
        self.on, self.on_change = bool(on), on_change
        self.setFixedSize(self.W, self.H)
        self.setAccessibleName(tr("Переключатель"))
        self.clicked.connect(self.flip)

    def flip(self):
        self.on = not self.on
        self.update()
        self.on_change(self.on)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT if self.on else "#3A4558"))
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), self.H / 2, self.H / 2)
        p.setBrush(QColor(theme.ON_ACCENT if self.on else theme.WHITE))
        knob = self.H - 8
        p.drawEllipse(QRectF(self.W - knob - 4 if self.on else 4, 4, knob, knob))
        if self.key_ring():
            focus_ring(p, QRectF(self.rect()), self.H / 2)
        p.end()


class RoundButton(KeyFocus, QPushButton):
    def paintEvent(self, e):
        super().paintEvent(e)
        if self.key_ring():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            focus_ring(p, QRectF(self.rect()), 6)
            p.end()


def text_field(text, width=200, height=36):
    """A text field in the settings' control well: the same height, fill and corners as the
    switches and the steppers next to it."""
    w = QLineEdit(str(text))
    w.setFixedSize(width, height)
    w.setFont(font(14, mono=True))
    w.setStyleSheet(
        f"QLineEdit{{background:#222C3A; color:{INK};"
        f" border:1px solid {css('#FFFFFF', 18)}; border-radius:4px; padding:0 12px; font-size:14px;}}"
        f"QLineEdit:hover{{border-color:{css('#FFFFFF', 34)};}}"
        f"QLineEdit:focus{{border-color:{theme.ACCENT};}}"
    )
    return w


def info_pill(text="", color=INK):
    """A read-only value in the control well (the connection state)."""
    w = QLabel(text)
    w.setFixedHeight(36)  # the height of the controls in the rows next to it
    w.setFont(font(14, QFont.Weight.Medium))
    w.setStyleSheet(
        f"background:#222C3A; color:{color}; border:1px solid {css('#FFFFFF', 18)};"
        f" border-radius:4px; padding:0 14px;"
    )
    return w


def ui_pixmap(name, color, size, ratio=None) -> QPixmap:
    """Interface icon «icons/ui_<name>.png» (the design's own Lucide icons) in one colour.

    ``size`` is the whole 24-unit icon box in pixels, exactly like the SVG size in the design.
    """
    return tinted_pixmap(os.path.join(ICON_DIR, f"ui_{name}.png"), color, size, ratio)


GUIDE_FOLDER = {"ru": "", "pt-BR": "pt-br/", "zh-Hans": "zh/"}  # others: the language code


def guide_url() -> str:
    """The guide in the interface language (the Russian guide is the site root)."""
    code = lang()
    return GUIDE_URL + GUIDE_FOLDER.get(code, code + "/")


def open_guide():
    QDesktopServices.openUrl(QUrl(guide_url()))
