# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Remember where the PC window was: monitor, position, size and whether it was maximized.

Saved to config.json as ``pc_window`` when the window closes. On the next start the window
opens in the same place on the same monitor. If that monitor is gone or the place is now
off-screen, it opens centred on the main monitor instead — never somewhere unreachable.
"""

from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtGui import QGuiApplication

DEFAULT_SIZE = (1440, 900)
MIN_VISIBLE = 120  # px of the window that must stay on a monitor to count as reachable


def snapshot(window, scale: int) -> dict:
    """What to save: the normal (not maximized) geometry plus the maximized flag."""
    g = window.normalGeometry()
    if not g.isValid() or g.isEmpty():
        g = window.geometry()
    screen = window.screen()
    return {
        "x": g.x(),
        "y": g.y(),
        "w": g.width(),
        "h": g.height(),
        "maximized": bool(window.isMaximized()),
        "screen": screen.name() if screen else "",
        "scale": scale,
    }


def _saved_rect(data, scale: int) -> QRect | None:
    try:
        x, y, w, h = (int(data[k]) for k in ("x", "y", "w", "h"))
        saved_scale = int(data.get("scale") or scale)
    except (KeyError, TypeError, ValueError):
        return None
    if w < 100 or h < 100 or not 50 <= saved_scale <= 200:
        return None
    # Qt works in logical pixels = physical / scale: convert if the window scale changed.
    k = saved_scale / scale
    return QRect(round(x * k), round(y * k), round(w * k), round(h * k))


def _best_screen(rect: QRect, name: str):
    """The monitor that shows most of the window (the saved one wins a tie)."""
    best, best_area = None, 0
    for screen in QGuiApplication.screens():
        part = screen.availableGeometry().intersected(rect)
        area = part.width() * part.height() + (1 if screen.name() == name else 0)
        if part.width() >= MIN_VISIBLE and part.height() >= MIN_VISIBLE and area > best_area:
            best, best_area = screen, area
    return best


def place(window, data, scale: int) -> bool:
    """Put the window where it was. Returns whether to show it maximized."""
    rect = _saved_rect(data, scale) if isinstance(data, dict) else None
    screen = _best_screen(rect, str(data.get("screen", ""))) if rect is not None else None
    if screen is None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return False
        area = screen.availableGeometry()
        w, h = min(DEFAULT_SIZE[0], area.width()), min(DEFAULT_SIZE[1], area.height())
        window.setGeometry(QRect(area.center().x() - w // 2, area.center().y() - h // 2, w, h))
        return False
    assert rect is not None  # a monitor was found for it
    area = screen.availableGeometry()
    w = max(window.minimumWidth(), min(rect.width(), area.width()))
    h = max(window.minimumHeight(), min(rect.height(), area.height()))
    x = min(max(rect.x(), area.left()), area.right() - w + 1)
    y = min(max(rect.y(), area.top()), area.bottom() - h + 1)  # the title strip stays on screen
    window.setGeometry(QRect(x, y, w, h))
    return bool(data.get("maximized"))
