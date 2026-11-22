"""Check native Windows APIs using an OWN window kept off screen.

No mouse/keyboard injection, desktop capture, activation or system setting changes.
"""
import os
os.environ['QT_QPA_PLATFORM']='windows'
import sys
import ctypes as C
from unittest.mock import Mock
from ctypes import wintypes as W
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QPoint,Qt
from test_all import FakeCfg, make_panel
from test_regressions import DesktopClient
from slimewrist.desktop_qt import Window
from slimewrist.windows_frame import (NATIVE_STYLE,WS_POPUP,GWL_STYLE,MINMAXINFO,
                                      WM_GETMINMAXINFO,WM_NCCALCSIZE,MONITORINFO)

callback_errors=[]
original_hook=sys.excepthook
sys.excepthook=lambda kind,value,tb:callback_errors.append(str(value))
app=QApplication([])
window=Window(make_panel(FakeCfg(),DesktopClient([],connected=False)),lambda:False)
window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen,True)
try:
    window.show()
    app.processEvents()
    frame=window._chrome
    assert frame.enabled
    api=frame.api
    api.IsWindowVisible.argtypes=[W.HWND]
    api.IsWindowVisible.restype=W.BOOL
    assert not api.IsWindowVisible(frame.hwnd), 'Test window must remain hidden'
    style=frame.get_style(frame.hwnd,GWL_STYLE)&0xffffffff
    assert style&NATIVE_STYLE == NATIVE_STYLE
    assert not style&WS_POPUP
    # Fully opaque HWND; switching the tint must not recreate it or enable alpha.
    assert not frame.get_style(frame.hwnd,-20)&0x80000, 'unexpected WS_EX_LAYERED'
    hwnd=window.winId()
    for mode in ('solid','soft'):
        window.panel.cfg.data['desktop_background']=mode
        window.refresh()
        app.processEvents()
        assert window.winId()==hwnd
        assert not frame.get_style(frame.hwnd,-20)&0x80000
    api.ClientToScreen.argtypes=[W.HWND,C.POINTER(W.POINT)]
    api.ClientToScreen.restype=W.BOOL
    def pack(local):
        dpr=window.devicePixelRatioF()
        point=W.POINT(round(local.x()*dpr),round(local.y()*dpr))
        assert api.ClientToScreen(frame.hwnd,C.byref(point))
        return (point.y&0xffff)<<16 | (point.x&0xffff)
    assert frame.hit_test(pack(QPoint(820,20))) == 2, 'native title drag region'
    for name,expected in (('btn_min',8),('btn_max',9),('btn_close',20)):
        button=getattr(window,name)
        point=button.mapTo(window,button.rect().center())
        assert frame.hit_test(pack(point)) == expected, name
    for _,_,button in window.nav_buttons:
        assert frame.hit_test(pack(button.mapTo(window,button.rect().center()))) == 1, 'navigation must stay clickable'
    assert frame.hit_test(pack(QPoint(1,1))) == 13, 'native corner resize'
    limit=MINMAXINFO()
    msg=W.MSG()
    setattr(msg,W.MSG._fields_[0][0],frame.hwnd)
    msg.message=WM_GETMINMAXINFO
    msg.lParam=C.addressof(limit)
    assert frame.handle(C.addressof(msg)) == (True,0)
    assert limit.ptMaxSize.x>0 and limit.ptMaxSize.y>0
    assert limit.ptMinTrackSize.x == round(640*window.devicePixelRatioF())
    assert limit.ptMinTrackSize.y == round(480*window.devicePixelRatioF())
    msg.message=WM_NCCALCSIZE
    msg.wParam=1
    assert frame.handle(C.addressof(msg)) == (True,0)
    assert not api.IsWindowVisible(frame.hwnd)
    # Exercise native client calculation on the real hidden HWND. The invisible
    # resize frame may extend past the monitor; every CLIENT pixel must fit rcWork.
    monitor=api.MonitorFromWindow(frame.hwnd,2)
    info=MONITORINFO();info.cbSize=C.sizeof(info)
    assert api.GetMonitorInfoW(monitor,C.byref(info))
    work=info.rcWork;border=frame._border()
    original=W.RECT();assert api.GetWindowRect(frame.hwnd,C.byref(original))
    original_style=frame.get_style(frame.hwnd,GWL_STYLE)
    frame.set_style(frame.hwnd,GWL_STYLE,original_style|0x01000000) # WS_MAXIMIZE
    assert api.SetWindowPos(frame.hwnd,None,work.left-border,work.top-border,
                            work.right-work.left+2*border,work.bottom-work.top+2*border,0x34)
    api.GetClientRect.argtypes=[W.HWND,C.POINTER(W.RECT)];api.GetClientRect.restype=W.BOOL
    client=W.RECT();origin=W.POINT(0,0)
    assert api.GetClientRect(frame.hwnd,C.byref(client))
    assert api.ClientToScreen(frame.hwnd,C.byref(origin))
    actual=(origin.x,origin.y,origin.x+client.right,origin.y+client.bottom)
    expected=(work.left,work.top,work.right,work.bottom)
    assert actual==expected,('maximized client bounds',actual,expected)
    assert not api.IsWindowVisible(frame.hwnd)
    # Also cover wParam=FALSE, which previously leaked native frame offsets.
    proposed=W.RECT(work.left-border,work.top-border,work.right+border,work.bottom+border)
    msg.message=WM_NCCALCSIZE;msg.wParam=0;msg.lParam=C.addressof(proposed)
    assert frame.handle(C.addressof(msg))==(True,0)
    assert (proposed.left,proposed.top,proposed.right,proposed.bottom)==expected
    frame.set_style(frame.hwnd,GWL_STYLE,original_style)
    window.showNormal()
    assert api.SetWindowPos(frame.hwnd,None,original.left,original.top,
                            original.right-original.left,original.bottom-original.top,0x34)
    app.processEvents()
    # Send messages only to our hidden HWND. Do not capture the user's mouse.
    frame.api.SetCapture=Mock(return_value=None)
    frame.api.GetCapture=Mock(return_value=None)
    api.SendMessageW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM]
    api.SendMessageW.restype=C.c_ssize_t
    def click_caption(name, cancel=False, outside=False):
        button=getattr(window,name)
        point=button.mapTo(window,button.rect().center())
        screen=pack(point)
        hit=frame.hit_test(screen)
        api.SendMessageW(frame.hwnd,0xA0,hit,screen)
        assert not callback_errors, callback_errors
        api.SendMessageW(frame.hwnd,0xA1,hit,screen)
        assert frame._pressed_hit == hit, 'press must reach custom caption handler'
        assert button.native_pressed
        if cancel:
            api.SendMessageW(frame.hwnd,0x215,0,0)
        else:
            # After capture Windows sends release in CLIENT coordinates.
            local=QPoint(300,150) if outside else point
            dpr=window.devicePixelRatioF()
            release=(round(local.y()*dpr)&0xffff)<<16 | (round(local.x()*dpr)&0xffff)
            api.SendMessageW(frame.hwnd,0x202,0,release)
        app.processEvents()
        assert not frame._pressed_hit and not button.native_pressed
        assert not api.IsWindowVisible(frame.hwnd), 'test must not reveal the window'
    click_caption('btn_max',cancel=True)
    assert not window.isMaximized()
    click_caption('btn_max',outside=True)
    assert not window.isMaximized()
    click_caption('btn_max')
    assert window.isMaximized(), 'maximize click did not change window state'
    assert window.btn_max.toolTip() == 'Восстановить'
    click_caption('btn_max')
    assert not window.isMaximized(), 'restore click did not change window state'
    click_caption('btn_min')
    assert window.isMinimized(), 'minimize click did not change window state'
    window.showNormal()
    app.processEvents()
    click_caption('btn_close')
    assert window.isHidden(), 'close click did not hide the window'
    assert not callback_errors, callback_errors
    print('Native frame OK: opaque material, live tint switch, caption press/release, maximize/restore/minimize/close, cancellation, geometry.')
    print('Test window remained hidden throughout.')
finally:
    window.close()
    sys.excepthook=original_hook
