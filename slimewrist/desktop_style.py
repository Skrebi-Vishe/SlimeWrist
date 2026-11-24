"""SteamVR-inspired controls and the official SlimeVR interface icon set."""
from pathlib import Path
from functools import lru_cache
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QSpinBox, QPushButton
from .theme import *

FIELD_HEIGHT = 36
FIELD_WIDTH = 240
FIELD_INSET = 12
FIELD_BUTTON_WIDTH = 28

ASSETS = Path(__file__).parent / 'assets'
ICONS = Path(__file__).parent / 'icons'
SLIME_ICONS = {
    'trackers':'home','settings':'gear','info':'question','menu':'home',
    'link':'router','full':'reset_full','yaw':'reset_yaw','mount':'reset_mount',
    'feet':'foot_l','pause':'pause','play':'play','hand':'hand_l','display':'headset',
    'controls':'controller','chevron':'arrow_down','back':'arrow_left',
    'expand':'arrow_right','check':'check',
}
_families = None
GLYPHS = {'trackers':'\uf2db', 'settings':'\uf013', 'info':'\uf05a',
          'menu':'\uf0c9', 'clock':'\uf017', 'warmup':'\uf2c9',
          'link':'\uf1e6', 'full':'\uf2f1', 'yaw':'\uf337',
          'mount':'\uf183', 'feet':'\uf54b', 'pause':'\uf04c',
          'hand':'\uf256', 'display':'\uf108', 'controls':'\uf1de',
          'chevron':'\uf078', 'back':'\uf104', 'expand':'\uf105', 'check':'\uf00c', 'play':'\uf04b'}

def load_fonts():
    global _families
    if _families is None:
        _families = []
        for name in ('fa-solid-900.ttf', 'outfit-semibold.ttf'):
            fid = QFontDatabase.addApplicationFont(str(ASSETS / name))
            families = QFontDatabase.applicationFontFamilies(fid)
            _families.append(families[0] if families else 'Segoe UI')
    return _families

def brand_family():
    """The display face is reserved for the product name, not telemetry values."""
    families = load_fonts()
    return families[1] if len(families) > 1 else 'Segoe UI'

@lru_cache(maxsize=128)
def icon(name, color=SECONDARY, size=18):
    pm = QPixmap(size * 2, size * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if name in SLIME_ICONS:
        path = ICONS / (SLIME_ICONS[name] + '.png')
        source = QPixmap(str(path))
        if source.isNull():
            raise RuntimeError('Отсутствует значок SlimeVR: ' + str(path))
        p.drawPixmap(pm.rect(), source)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(pm.rect(), QColor(color))
        p.end()
        pm.setDevicePixelRatio(2)
        return QIcon(pm)
    f = QFont(load_fonts()[0])
    f.setPixelSize(size * 2)
    p.setFont(f)
    p.setPen(QColor(color))
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, GLYPHS.get(name, GLYPHS['info']))
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)

def stylesheet():
    down = (ASSETS / 'chevron-down.svg').as_posix()
    up = (ASSETS / 'chevron-up.svg').as_posix()
    surface=qt_gradient(SURFACE,SURFACE_BOTTOM)
    navigation=qt_gradient(SIDEBAR,NAV_BOTTOM)
    status=qt_gradient(STATUSBAR,STATUS_BOTTOM)
    return f'''
    QWidget {{ color:{TEXT}; font-family:'Segoe UI'; font-size:14px; }}
    QMainWindow, QFrame#frame, QWidget#content, QWidget#scrollBody, QWidget#pageViewport {{ background:transparent; border:0; }}
    QDialog {{ background:{BG}; }}
    QLabel {{ background:transparent; border:0; }}
    QLabel#brand {{ color:{WHITE}; font-family:'{brand_family()}'; font-size:18px; font-weight:600; letter-spacing:.2px; }}
    QLabel#heading {{ color:{WHITE}; font-size:28px; font-weight:600; }}
    QLabel#section {{ color:{SECONDARY}; font-size:15px; font-weight:600; }}
    QLabel#muted, QLabel#settingHint {{ color:{MUTED}; font-size:12px; }}
    QLabel#value {{ color:{WHITE}; font-size:28px; font-weight:600; }}
    QLabel#metric {{ color:{WHITE}; font-size:26px; font-weight:600; }}
    QLabel[numeric="true"] {{ font-family:'{numeric_family()}'; }}
    QLabel#settingTitle {{ color:{TEXT}; font-size:14px; }}
    QLabel#fieldValue {{ color:{WHITE}; font-size:14px; }}
    QLabel#cardName {{ color:{WHITE}; font-size:15px; font-weight:600; }}
    QLabel#iconTile {{ background:rgba(255,255,255,0.05); border:1px solid {HAIRLINE}; border-radius:{RADIUS_CONTROL}px; }}
    QFrame#summaryPanel {{ background:rgba(255,255,255,0.025); border:1px solid {HAIRLINE}; border-radius:{RADIUS_CARD}px; }}
    QFrame#summary {{ background:transparent; border:0; }}
    QFrame#trackerTile, QFrame#tracker {{ background:{surface}; border:1px solid {HAIRLINE}; border-radius:{RADIUS_CARD}px; }}
    QFrame#actions {{ background:rgba(31,42,58,0.95); border:1px solid {HAIRLINE}; border-radius:{RADIUS_CARD}px; }}
    QFrame#empty, QFrame#notice {{ background:rgba(255,255,255,0.035); border:1px solid rgba(255,255,255,0.045); border-radius:{RADIUS_CONTROL}px; }}
    QFrame#settingRow {{ background:rgba(255,255,255,0.035); border:0; border-radius:{RADIUS_CONTROL}px; }}
    QFrame#toggleField {{ background:{CONTROL}; border:1px solid transparent; border-radius:{RADIUS_CONTROL}px; }}
    QWidget#appBar {{ background:rgba(17,23,34,0.7); border:0; border-bottom:1px solid rgba(255,255,255,0.04); }}
    QFrame#statusbar {{ background:rgba(17,23,34,0.7); border-top:1px solid rgba(255,255,255,0.04); }}
    QLabel#statusText {{ color:{MUTED}; font-size:11px; }}
    QPushButton {{ background:{CONTROL}; color:{TEXT}; border:1px solid {HAIRLINE}; border-radius:{RADIUS_CONTROL}px; padding:8px 16px; }}
    QPushButton:hover {{ background:{CONTROL_HOVER}; color:{WHITE}; }}
    QPushButton:pressed {{ background:{HOVER}; }}
    QPushButton:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; }}
    QPushButton[keyboardFocus="true"]:focus, QComboBox:focus, QAbstractSpinBox:focus {{ border:1px solid {ACCENT}; }}
    QPushButton#primary {{ background:#29485C; color:#E0F4FF; font-weight:600; border:1px solid rgba(113,200,242,0.24); }}
    QPushButton#primary:hover {{ background:#345F79; }}
    QPushButton#primary:pressed {{ background:#244357; }}
    QPushButton:disabled, QPushButton#primary:disabled {{ background:{DISABLED}; color:{DISABLED_TEXT}; border-color:transparent; }}
    QPushButton#topNav {{ background:transparent; color:{MUTED}; border:1px solid transparent; border-radius:{RADIUS_CONTROL}px; padding:8px 12px; }}
    QPushButton#topNav:checked {{ background:rgba(255,255,255,0.08); color:{WHITE}; border-color:{HAIRLINE}; }}
    QPushButton#topNav:hover {{ background:{NAV_HOVER}; color:{WHITE}; }}
    QPushButton#settingsNav {{ text-align:left; background:transparent; color:{MUTED}; border:1px solid transparent; border-radius:{RADIUS_CONTROL}px; padding:8px 14px; }}
    QPushButton#settingsNav:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; border-color:{HAIRLINE}; }}
    QPushButton#settingsNav:hover {{ background:{NAV_HOVER}; }}
    QPushButton#viewSwitch {{ padding:4px 12px; font-size:12px; min-height:20px; border-radius:{RADIUS_CONTROL}px; background:transparent; border-color:transparent; color:{MUTED}; }}
    QPushButton#viewSwitch:checked {{ background:{NAV_ACTIVE}; border-color:{HAIRLINE}; color:{WHITE}; }}
    QPushButton#viewSwitch:hover {{ background:{NAV_HOVER}; color:{WHITE}; }}
    QPushButton#winBtn, QPushButton#winClose {{ background:transparent; border:0; border-radius:0; padding:0; color:{SECONDARY}; }}
    QPushButton#winBtn:hover {{ background:{NAV_HOVER}; }}
    QPushButton#winClose:hover {{ background:#BD424D; color:{WHITE}; }}
    QProgressBar {{ background:rgba(255,255,255,0.08); border:0; border-radius:2px; min-height:4px; max-height:4px; }}
    QProgressBar::chunk {{ background:{ACCENT}; border-radius:2px; }}
    QScrollArea {{ border:0; background:transparent; }}
    QScrollBar:vertical {{ width:8px; background:transparent; margin:4px 0; }}
    QScrollBar::handle:vertical {{ background:{CONTROL_HOVER}; min-height:32px; border-radius:4px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
    QComboBox, QAbstractSpinBox {{ background:{CONTROL}; color:{WHITE}; border:1px solid {HAIRLINE}; border-radius:{RADIUS_CONTROL}px; min-width:0; padding:0; }}
    QComboBox {{ padding-left:{FIELD_INSET}px; padding-right:0; }}
    QComboBox:hover, QAbstractSpinBox:hover {{ background:{CONTROL_HOVER}; }}
    QComboBox::drop-down {{ border:0; width:{FIELD_BUTTON_WIDTH}px; }}
    QComboBox::down-arrow {{ image:url({down}); width:10px; height:10px; }}
    QAbstractSpinBox QLineEdit {{ background:transparent; border:0; margin:0; padding:0; }}
    QAbstractSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:{FIELD_BUTTON_WIDTH}px; height:{FIELD_HEIGHT//2}px; border:0; background:transparent; }}
    QAbstractSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:{FIELD_BUTTON_WIDTH}px; height:{FIELD_HEIGHT//2}px; border:0; background:transparent; }}
    QAbstractSpinBox::up-arrow {{ image:url({up}); width:10px; height:10px; }}
    QAbstractSpinBox::down-arrow {{ image:url({down}); width:10px; height:10px; }}
    QComboBox QAbstractItemView {{ background:{POPUP}; color:{TEXT}; padding:4px; selection-background-color:{CONTROL_HOVER}; selection-color:{WHITE}; border:1px solid {BORDER}; }}
    QComboBox QAbstractItemView::item {{ min-height:32px; padding:0 12px; }}
    QToolTip {{ background:{POPUP}; color:{TEXT}; border:1px solid {BORDER}; padding:8px; }}
    '''

@lru_cache(maxsize=1)
def numeric_family():
    # Qt's offscreen backend only knows explicitly registered fonts. Load the
    # actual fixed-width face, otherwise a proportional fallback may be used.
    import os
    path = Path(os.environ.get('WINDIR','C:/Windows')) / 'Fonts' / 'consola.ttf'
    if path.exists():
        fid = QFontDatabase.addApplicationFont(str(path))
        families = QFontDatabase.applicationFontFamilies(fid)
        if families:
            return families[0]
    return QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()


def numeric_font(widget):
    """Use OpenType tabular digits; do not rely on a platform font default."""
    f = widget.font()
    f.setFamily(numeric_family())
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setFixedPitch(True)
    widget.setProperty('numeric',True)
    f.setFeature(QFont.Tag("tnum"), 1)
    widget.setFont(f)
    return widget


class FlatButton(QPushButton):
    """Keep mouse states flat; expose an outline only for keyboard navigation."""
    def focusInEvent(self,event):
        self.setProperty("keyboardFocus",event.reason() in (
            Qt.FocusReason.TabFocusReason,Qt.FocusReason.BacktabFocusReason,Qt.FocusReason.ShortcutFocusReason))
        super().focusInEvent(event)
        self.style().unpolish(self)
        self.style().polish(self)

    def focusOutEvent(self,event):
        self.setProperty("keyboardFocus",False)
        super().focusOutEvent(event)
        self.style().unpolish(self)
        self.style().polish(self)


class SafeCombo(QComboBox):
    def wheelEvent(self, event):
        event.ignore()

class SafeSpin(QSpinBox):
    def __init__(self):
        super().__init__()
        self.lineEdit().setTextMargins(FIELD_INSET-1,0,0,0)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def wheelEvent(self, event):
        event.ignore()

class SafeDoubleSpin(QDoubleSpinBox):
    def __init__(self):
        super().__init__()
        self.lineEdit().setTextMargins(FIELD_INSET-1,0,0,0)
        self.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

    def wheelEvent(self, event):
        event.ignore()

class Switch(QCheckBox):
    def __init__(self):
        super().__init__()
        self.setFixedSize(48, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ACCENT if self.isChecked() else '#4A505A'))
        p.drawRoundedRect(QRectF(2, 2, 44, 24), 12, 12)
        p.setBrush(QColor(WHITE))
        p.drawEllipse(QRectF(25 if self.isChecked() else 5, 5, 18, 18))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(ACCENT_HOVER), 1))
            p.drawRoundedRect(QRectF(0.5, 0.5, 47, 27), 13, 13)
        p.end()
