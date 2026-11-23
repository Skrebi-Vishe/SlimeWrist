"""Spatial dark palette, shared by the desktop window and wrist panel.

Visual reference: the author's SteamVR dashboard/settings screenshots (21 Nov 2026).
"""
BG = '#111722'
SIDEBAR = '#151C28'
NAV_ACTIVE = '#303D50'
NAV_HOVER = '#252F40'
NAV_LINE = '#303947'
SURFACE = '#1D2633'
TILE = '#2B3748'
CONTROL = '#2B3748'
CONTROL_HOVER = '#39495E'
HOVER = '#465871'
LINE = '#333E4E'
POPUP = '#1F2A3A'
INPUT = '#121B28'
STATUSBAR = '#111823'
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
DISABLED_TEXT = '#7C8B9F'

def rgba(color, alpha=255):
    return tuple(int(color[i:i+2], 16) for i in (1, 3, 5)) + (alpha,)

# Shared restrained blue/graphite material. Native GPU/CPU stops must match.
BG_MIDDLE = '#181D2A'
BG_BOTTOM = '#141B27'
SURFACE_BOTTOM = '#202A39'
NAV_BOTTOM = '#18202D'
STATUS_BOTTOM = '#151D29'
BACKGROUND_HEIGHT = 900
BACKGROUND_STOPS = ((0.0,BG),(.55,BG_MIDDLE),(1.0,BG_BOTTOM))

def background_rgb(y):
    """Fixed logical coordinates: resizing reveals more material, no rescaling."""
    position = min(1.0,max(0.0,y/BACKGROUND_HEIGHT))
    for (a,first),(b,last) in zip(BACKGROUND_STOPS,BACKGROUND_STOPS[1:]):
        if position <= b:
            t=(position-a)/(b-a)
            return tuple(round(x+(z-x)*t) for x,z in zip(rgba(first)[:3],rgba(last)[:3]))
    return rgba(BG_BOTTOM)[:3]

def qt_gradient(top,bottom):
    return f'qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 {top},stop:1 {bottom})'

# Geometry tokens: 4/8 px rhythm, quiet translucent surfaces, no live blur.
RADIUS_CARD = 16
RADIUS_CONTROL = 12
HAIRLINE = "rgba(255,255,255,0.08)"
