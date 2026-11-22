"""Real Qt maximize/restore, on an invisible input-transparent OWN test window."""
import os,sys,time,ctypes as C,json
from ctypes import wintypes as W
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='windows'
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from test_all import FakeCfg,make_panel
from test_regressions import DesktopClient
from slimewrist.desktop_qt import Window
from slimewrist.windows_frame import MONITORINFO
app=QApplication([])
window=Window(make_panel(FakeCfg(desktop_background='solid'),DesktopClient([],connected=False)),lambda:False)
window.setWindowFlags(window.windowFlags()|Qt.WindowType.Tool|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus)
window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
window.setWindowOpacity(0.)
def pump():
    for _ in range(15):app.processEvents();time.sleep(.01)
try:
    window.show();pump()
    api=window._chrome.api;hwnd=window._chrome.hwnd
    api.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)];api.GetClientRect.restype=W.BOOL
    api.GetForegroundWindow.restype=W.HWND
    normal=window.size();window.showMaximized();pump()
    info=MONITORINFO();info.cbSize=C.sizeof(info)
    assert api.GetMonitorInfoW(api.MonitorFromWindow(hwnd,2),C.byref(info))
    work=info.rcWork;client=W.RECT();origin=W.POINT()
    assert api.GetClientRect(hwnd,C.byref(client));assert api.ClientToScreen(hwnd,C.byref(origin))
    actual=(origin.x,origin.y,origin.x+client.right,origin.y+client.bottom)
    expected=(work.left,work.top,work.right,work.bottom)
    assert actual==expected,('native client',actual,expected)
    dpr=window.devicePixelRatioF()
    assert abs(window.width()*dpr-client.right)<=1,('Qt/client width',window.width()*dpr,client.right)
    assert abs(window.height()*dpr-client.bottom)<=1,('Qt/client height',window.height()*dpr,client.bottom)
    for widget in (window.btn_close,window.actions,window.status):
        first=widget.mapTo(window,widget.rect().topLeft());last=widget.mapTo(window,widget.rect().bottomRight())
        assert origin.x+first.x()*dpr>=work.left-1 and origin.y+first.y()*dpr>=work.top-1
        assert origin.x+last.x()*dpr<=work.right+1 and origin.y+last.y()*dpr<=work.bottom+1,widget.objectName()
    assert api.GetForegroundWindow()!=hwnd,'Test must never take foreground'
    assert window.windowOpacity()==0.
    maximized_size=[window.width(),window.height()]
    window.showNormal();pump()
    assert window.size()==normal,('restore size',window.size(),normal)
    report={'client':actual,'work_area':expected,'dpr':dpr,'qt_maximized_size':maximized_size,'qt_restored_size':[window.width(),window.height()],
            'restore_ok':True,'user_input':False,'visible_pixels':False}
    (ROOT/'build/maximized-benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Real maximize, Qt content and restore OK:',report)
finally:window.close();app.processEvents()
