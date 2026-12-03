# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Spatial dark palette, shared by the desktop window and wrist panel.

Visual reference: the author's SteamVR dashboard/settings screenshots (21 Nov 2026).
"""

BG = '#111722'
NAV_ACTIVE = '#303D50'
SURFACE = '#1D2633'
CONTROL = '#2B3748'
CONTROL_HOVER = '#39495E'
HOVER = '#465871'
LINE = '#333E4E'
POPUP = '#1F2A3A'
BORDER = '#303A4B'
ACCENT = '#71C8F2'
ACCENT_HOVER = '#9BDBFA'
TEXT = '#E3EAF4'
WHITE = '#F6F8FC'
MUTED = '#A1AFC2'
SECONDARY = '#C6D1E2'
GREEN = '#71DDB4'
AMBER = '#F0C17A'
RED = '#F49598'
BLUE = '#82BBFF'
DISABLED = '#222D3B'
PURPLE = '#B7A6FF'  # «не трогать»: the tracker is still after power-on

# ---- PC window surfaces (VR uses the ones above) -----------------------------------
PC_CARD = '#19212D'
PC_INK = '#E9EEF5'
PC_SOFT = '#C3CEDD'
PC_MUTED = '#8E9CB0'
PC_FAINT = '#93A1B5'  # the faintest text that still reads at 11–12 px (≈ 5:1 on PC_CARD)
ON_ACCENT = '#071722'

# One meaning — one colour, in VR and on the PC alike.
STATUS = {
    'ok': GREEN,
    'warn': AMBER,
    'cold': BLUE,
    'bad': RED,
    'info': ACCENT,
    'still': PURPLE,
}


def rgba(color, alpha=255):
    return tuple(int(color[i : i + 2], 16) for i in (1, 3, 5)) + (alpha,)


# Shared restrained blue/graphite material. Native GPU/CPU stops must match.
BG_MIDDLE = '#181D2A'
BG_BOTTOM = '#141B27'
SURFACE_BOTTOM = '#202A39'
BACKGROUND_HEIGHT = 900
BACKGROUND_STOPS = ((0.0, BG), (0.55, BG_MIDDLE), (1.0, BG_BOTTOM))


def background_rgb(y):
    """Fixed logical coordinates: resizing reveals more material, no rescaling."""
    position = min(1.0, max(0.0, y / BACKGROUND_HEIGHT))
    for (a, first), (b, last) in zip(BACKGROUND_STOPS, BACKGROUND_STOPS[1:]):
        if position <= b:
            t = (position - a) / (b - a)
            return tuple(round(x + (z - x) * t) for x, z in zip(rgba(first)[:3], rgba(last)[:3]))
    return rgba(BG_BOTTOM)[:3]
