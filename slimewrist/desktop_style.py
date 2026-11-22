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
    QMainWindow {{ background:transparent; }}
    QDialog {{ background:{BG}; }}
    QFrame#frame {{ background:transparent; border:0; }}
    QWidget#content, QWidget#scrollBody, QWidget#pageViewport {{ background:transparent; }}
    QFrame#sidebar {{ background:{navigation}; border:0; border-right:1px solid {NAV_LINE}; }}
    QLabel {{ background:transparent; border:0; }}
    QLabel#brand {{ color:{WHITE}; font-family:'{load_fonts()[1]}'; font-size:18px; letter-spacing:.3px; }}
    QLabel#brandSub {{ color:{MUTED}; font-size:11px; }}
    QLabel#heading {{ color:{WHITE}; font-size:25px; font-weight:600; }}
    QLabel#section {{ color:#E8EAEC; font-size:17px; font-weight:400; }}
    QLabel#muted {{ color:{MUTED}; font-size:13px; }}
    QLabel#value, QLabel#metric {{ color:{WHITE}; font-size:18px; font-weight:700; }}
    QLabel#settingTitle {{ color:{TEXT}; font-size:14px; }}
    QLabel#settingHint {{ color:{MUTED}; font-size:12px; }}
    QLabel#fieldValue {{ color:{WHITE}; font-size:14px; }}
    QFrame#toggleField {{ background:{CONTROL}; border:1px solid transparent; border-radius:4px; }}
    QLabel#cardName {{ color:#E8EAEC; font-size:15px; }}
    QLabel#badge {{ color:{SECONDARY}; font-size:13px; }}
    QLabel#iconTile {{ background:{TILE}; border-radius:3px; }}
    QFrame#summary, QFrame#tracker, QFrame#trackerTile, QFrame#actions, QFrame#empty, QFrame#notice, QFrame#settingRow {{ background:{SURFACE}; border:0; border-radius:2px; }}
    QFrame#statusbar {{ background:{status}; border-top:1px solid {BORDER}; }}
    QWidget#appBar {{ background:{navigation}; border-bottom:1px solid {NAV_LINE}; }}
    QPushButton#settingsNav {{ text-align:left; background:transparent; color:{SECONDARY}; border-radius:4px; border-left:3px solid transparent; padding:9px 16px 9px 14px; }}
    QPushButton#settingsNav:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; border-left:3px solid {ACCENT}; }}
    QPushButton#settingsNav:hover {{ background:{NAV_HOVER}; }}
    QPushButton#topNav {{ background:transparent; color:{SECONDARY}; border-radius:4px; border-bottom:2px solid transparent; padding:7px 12px; }}
    QPushButton#topNav:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; border-bottom:2px solid {ACCENT}; }}
    QPushButton#topNav:hover {{ background:{NAV_HOVER}; color:{WHITE}; }}
    QFrame#summaryPanel {{ background:{SURFACE}; border-radius:6px; }}
    QFrame#summary {{ background:transparent; }}
    QFrame#actions {{ background:{surface}; border:1px solid {NAV_LINE}; border-radius:6px; }}
    QFrame#trackerTile {{ border:1px solid {NAV_LINE}; border-radius:6px; }}
    QPushButton#viewSwitch {{ padding:5px 12px; font-size:13px; min-height:20px; border-radius:4px; background:{SIDEBAR}; color:{SECONDARY}; }}
    QPushButton#viewSwitch:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; }}
    QPushButton#viewSwitch:hover {{ background:{CONTROL_HOVER}; color:{WHITE}; }}
    QLabel#statusText {{ color:{SECONDARY}; font-size:13px; }}
    QPushButton {{ background:{CONTROL}; color:{WHITE}; border:1px solid transparent; border-radius:4px; padding:8px 16px; }}
    QPushButton:hover {{ background:{CONTROL_HOVER}; }}
    QPushButton:pressed {{ background:{HOVER}; }}
    QPushButton[keyboardFocus="true"]:focus, QComboBox:focus, QAbstractSpinBox:focus {{ border:1px solid {ACCENT}; }}
    QPushButton#primary {{ background:{ACCENT}; font-weight:600; }}
    QPushButton#primary:hover {{ background:{ACCENT_HOVER}; }}
    QPushButton:checked {{ background:{NAV_ACTIVE}; color:{WHITE}; }}
    QPushButton#settingsNav:checked:hover, QPushButton#topNav:checked:hover, QPushButton#viewSwitch:checked:hover {{ background:{CONTROL_HOVER}; }}
    QPushButton#settingsNav:pressed, QPushButton#topNav:pressed, QPushButton#viewSwitch:pressed {{ background:{HOVER}; }}
    QPushButton#primary:pressed {{ background:#238BB3; }}
    QPushButton:disabled, QPushButton#primary:disabled {{ background:{DISABLED}; color:{DISABLED_TEXT}; }}
    QPushButton#winBtn, QPushButton#winClose {{ background:transparent; border:0; border-radius:0; padding:0; color:{SECONDARY}; }}
    QPushButton#winBtn:hover {{ background:{HOVER}; }}
    QPushButton#winClose:hover {{ background:#E81123; color:{WHITE}; }}
    QFrame#navSep {{ background:{LINE}; max-height:1px; min-height:1px; margin:8px 16px; }}
    QProgressBar {{ background:{CONTROL}; border:0; border-radius:2px; min-height:4px; max-height:4px; }}
    QProgressBar::chunk {{ background:{GREEN}; border-radius:2px; }}
    QScrollArea {{ border:0; background:transparent; }}
    QScrollBar:vertical {{ width:10px; background:transparent; margin:2px; }}
    QScrollBar::handle:vertical {{ background:{CONTROL_HOVER}; min-height:30px; border-radius:3px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
    QComboBox, QAbstractSpinBox {{ background:{CONTROL}; color:{WHITE}; border:1px solid transparent; border-radius:4px; min-width:0; padding:0; }}
    QComboBox {{ padding-left:{FIELD_INSET}px; padding-right:0; }}
    QComboBox:hover, QAbstractSpinBox:hover {{ background:{CONTROL_HOVER}; }}
    QComboBox:focus, QAbstractSpinBox:focus {{ border:1px solid {ACCENT}; }}
    QComboBox::drop-down {{ border:0; width:{FIELD_BUTTON_WIDTH}px; }}
    QComboBox::down-arrow {{ image:url({down}); width:10px; height:10px; }}
    QAbstractSpinBox QLineEdit {{ background:transparent; border:0; margin:0; padding:0; }}
    QAbstractSpinBox::up-button {{ subcontrol-origin:border; subcontrol-position:top right; width:{FIELD_BUTTON_WIDTH}px; height:{FIELD_HEIGHT//2}px; border:0; background:transparent; }}
    QAbstractSpinBox::down-button {{ subcontrol-origin:border; subcontrol-position:bottom right; width:{FIELD_BUTTON_WIDTH}px; height:{FIELD_HEIGHT//2}px; border:0; background:transparent; }}
    QAbstractSpinBox::up-arrow {{ image:url({up}); width:10px; height:10px; }}
    QAbstractSpinBox::down-arrow {{ image:url({down}); width:10px; height:10px; }}
    QComboBox QAbstractItemView {{ background:{POPUP}; color:{TEXT}; padding:4px; selection-background-color:{CONTROL_HOVER}; selection-color:{WHITE}; border:1px solid {BORDER}; }}
    QComboBox QAbstractItemView::item {{ min-height:30px; padding:0 12px; }}
    QToolTip {{ background:{POPUP}; color:{TEXT}; border:1px solid {BORDER}; padding:6px; }}
    '''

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
