"""SteamVR-inspired palette, shared by the desktop window and wrist panel.

Visual reference: the author's SteamVR dashboard/settings screenshots (21 Nov 2026).
"""
BG = '#161D26'
SIDEBAR = '#171F26'
NAV_ACTIVE = '#4A535E'
NAV_HOVER = '#303741'
NAV_LINE = '#333B45'
SURFACE = '#232A32'
TILE = '#343C46'
CONTROL = '#373E48'
CONTROL_HOVER = '#4B535F'
HOVER = '#555E69'
LINE = '#3B424C'
POPUP = '#272E37'
INPUT = '#181F27'
STATUSBAR = '#171E26'
BORDER = '#303842'
ACCENT = '#31A8D6'
ACCENT_HOVER = '#52BCE4'
TEXT = '#E2E7EE'
WHITE = '#FFFFFF'
MUTED = '#99A3AF'
SECONDARY = '#C3CBD4'
GREEN = '#7BC45C'
AMBER = '#E3BA63'
RED = '#F07C7C'
BLUE = '#3FC1E6'
DISABLED = '#2D343E'
DISABLED_TEXT = '#7D8793'

def rgba(color, alpha=255):
    return tuple(int(color[i:i+2], 16) for i in (1, 3, 5)) + (alpha,)

# Sampled from the author's SteamVR toolbar reference; restrained blue/grey/violet.
BG_MIDDLE = '#20242D'
BG_BOTTOM = '#1C2028'
SURFACE_BOTTOM = '#292C36'
NAV_BOTTOM = '#20242D'
STATUS_BOTTOM = '#1E222B'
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
