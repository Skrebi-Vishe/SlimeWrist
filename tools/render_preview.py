"""Render UI fixtures without taking over the desktop or connecting to a server.

python tools/render_preview.py [output-directory]
"""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication
from test_all import FakeCfg, make_panel, tracker, PARTS
from test_regressions import DesktopClient
from slimewrist.desktop_qt import Window
from slimewrist import settings_page

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
for name in ('segoeui.ttf', 'seguisb.ttf', 'segoeuib.ttf'):
    path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / name
    if path.exists():
        QFontDatabase.addApplicationFont(str(path))
f = QFont('Segoe UI')
f.setPixelSize(14)
app.setFont(f)
out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'build' / 'ui-preview'
out.mkdir(parents=True, exist_ok=True)

def capture(window, name):
    for _ in range(3):
        app.processEvents()
        window.refresh()
    window.background_surface.wait_until_ready()
    window.grab().save(str(out / (name + '.png')))
    assert window.scroll.horizontalScrollBar().maximum() == 0

client = DesktopClient([], connected=False)
panel = make_panel(FakeCfg(), client)
win = Window(panel, lambda:False)
win.show()
capture(win, 'desktop-disconnected')
client.connected = True
client.trackers = [tracker(i, PARTS[i], temp=32 + i/10, batt=94-i*9) for i in range(8)]
capture(win, 'desktop-trackers')
win.open_settings()
capture(win, 'settings-position')
for i, name in ((1, 'settings-display'), (2, 'settings-controls')):
    win.settings_dialog.tabs.setCurrentIndex(i)
    capture(win, name)
win.settings_dialog.controls['show_mode'].setCurrentIndex(2)
app.processEvents()
win.settings_dialog.tabs.setCurrentIndex(1)
capture(win, 'settings-button-mode')
assert 'button' in win.settings_dialog.controls
win.navigate('trackers')
win.resize(900, 580)
capture(win, 'desktop-compact')
win.resize(1280,900)
capture(win, 'desktop-controls-wide')
win.layout_buttons['list'].click()
capture(win, 'desktop-list')
win.layout_buttons['tiles'].click()
win.resize(1920, 1080)
capture(win, 'desktop-wide')
win.open_settings()
for i,name in ((0,'settings-position-wide'),(1,'settings-display-wide'),(2,'settings-controls-wide')):
    win.settings_dialog.tabs.setCurrentIndex(i)
    capture(win,name)
win.navigate('trackers')
win.resize(640, 480)
capture(win, 'desktop-snapped')
win.open_settings()
for i,name in ((0,'settings-position-snapped'),(1,'settings-display-snapped'),(2,'settings-controls-snapped')):
    win.settings_dialog.tabs.setCurrentIndex(i)
    capture(win,name)
win.settings_dialog.tabs.setCurrentIndex(1)
capture(win, 'settings-snapped')
win.navigate('help')
capture(win, 'help-snapped')
win.navigate('trackers')
win.showMaximized()
app.processEvents()
assert win.isMaximized()
win.toggle_maximized()
app.processEvents()
assert not win.isMaximized()
win.close()
panel.page = 'main'
panel.draw(compose=False).save(out / 'vr-panel.png')
settings_page.render_settings(panel.cfg)[0].save(out / 'vr-settings.png')
print('UI snapshots OK:', out)
