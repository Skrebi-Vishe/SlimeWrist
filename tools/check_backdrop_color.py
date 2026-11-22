"""Own nonactivating HWND outside all monitors; no desktop/other-app capture."""
import ctypes as C
from ctypes import wintypes as W
import sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from slimewrist.backdrop_color import NativeBackdrop

source=NativeBackdrop();api=source.api;gdi=source.gdi
PROC=C.WINFUNCTYPE(C.c_ssize_t,W.HWND,W.UINT,W.WPARAM,W.LPARAM)
class WNDCLASS(C.Structure):
    _fields_=[('style',W.UINT),('lpfnWndProc',PROC),('cbClsExtra',C.c_int),('cbWndExtra',C.c_int),
              ('hInstance',W.HINSTANCE),('hIcon',W.HICON),('hCursor',W.HANDLE),
              ('hbrBackground',W.HBRUSH),('lpszMenuName',W.LPCWSTR),('lpszClassName',W.LPCWSTR)]
class PAINTSTRUCT(C.Structure):
    _fields_=[('hdc',W.HDC),('fErase',W.BOOL),('rcPaint',W.RECT),('fRestore',W.BOOL),('fIncUpdate',W.BOOL),('rgbReserved',C.c_byte*32)]
api.BeginPaint.argtypes=[W.HWND,C.POINTER(PAINTSTRUCT)];api.BeginPaint.restype=W.HDC
api.EndPaint.argtypes=[W.HWND,C.POINTER(PAINTSTRUCT)];api.EndPaint.restype=W.BOOL
api.UpdateWindow.argtypes=[W.HWND];api.UpdateWindow.restype=W.BOOL
api.DefWindowProcW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM];api.DefWindowProcW.restype=C.c_ssize_t
api.RegisterClassW.argtypes=[C.POINTER(WNDCLASS)];api.RegisterClassW.restype=W.WORD
api.CreateWindowExW.argtypes=[W.DWORD,W.LPCWSTR,W.LPCWSTR,W.DWORD,C.c_int,C.c_int,C.c_int,C.c_int,W.HWND,W.HMENU,W.HINSTANCE,C.c_void_p]
api.CreateWindowExW.restype=W.HWND
api.DestroyWindow.argtypes=[W.HWND];api.DestroyWindow.restype=W.BOOL
api.ShowWindow.argtypes=[W.HWND,C.c_int];api.ShowWindow.restype=W.BOOL
api.UnregisterClassW.argtypes=[W.LPCWSTR,W.HINSTANCE];api.UnregisterClassW.restype=W.BOOL
api.FillRect.argtypes=[W.HDC,C.POINTER(W.RECT),W.HBRUSH];api.FillRect.restype=C.c_int
gdi.CreateSolidBrush.argtypes=[W.DWORD];gdi.CreateSolidBrush.restype=W.HBRUSH
api.GetGuiResources.argtypes=[W.HANDLE,W.DWORD];api.GetGuiResources.restype=W.DWORD
kernel=C.WinDLL('kernel32');kernel.GetCurrentProcess.restype=W.HANDLE
kernel.GetModuleHandleW.argtypes=[W.LPCWSTR];kernel.GetModuleHandleW.restype=W.HMODULE
instance=kernel.GetModuleHandleW(None)
errors=[]
prints=[]
paint_colors=[80,50,180]
paint_pattern=[False]
@PROC
def procedure(hwnd,message,wp,lp):
    try:
        if message in (0x317,0xf):  # WM_PRINT / WM_PAINT
            prints.append(message)
            paint=PAINTSTRUCT()
            dc=api.BeginPaint(hwnd,C.byref(paint)) if message==0xf else wp
            brush=gdi.CreateSolidBrush(paint_colors[0]|(paint_colors[1]<<8)|(paint_colors[2]<<16))
            rect=W.RECT(0,0,960,640)
            api.FillRect(dc,C.byref(rect),brush);gdi.DeleteObject(brush)
            if paint_pattern[0]:
                for left,right,color in ((0,480,255),(480,960,255<<8)):
                    brush=gdi.CreateSolidBrush(color)
                    rect=W.RECT(left,0,right,640)
                    api.FillRect(dc,C.byref(rect),brush);gdi.DeleteObject(brush)
            if message==0xf:api.EndPaint(hwnd,C.byref(paint))
            return 0
        return api.DefWindowProcW(hwnd,message,wp,lp)
    except Exception as exc:errors.append(str(exc));return 0
name='SlimeWristColourFixture'
cls=WNDCLASS();cls.lpfnWndProc=procedure;cls.hInstance=instance;cls.lpszClassName=name
assert api.RegisterClassW(C.byref(cls))
hwnd=api.CreateWindowExW(0x08000080,name,name,0x80000000,-32000,-32000,960,640,None,None,instance,None)
assert hwnd
try:
    rect=(0,0,960,640)
    assert source.rect(hwnd)[2]<api.GetSystemMetrics(76)
    api.ShowWindow(hwnd,4)  # Nonactivating tool window, wholly outside all monitors.
    api.UpdateWindow(hwnd)
    # Exercise actual GDI reads on our private memory DC, never a foreign render.
    with source._bitmap(64,32) as (memory,pixels):
        brush=gdi.CreateSolidBrush(80|(50<<8)|(180<<16))
        area=W.RECT(0,0,64,32);api.FillRect(memory,C.byref(area),brush);gdi.DeleteObject(brush)
        regions=[(0,0,8,8),(32,16,8,8)]
        assert source.read_regions(memory,regions)==(80,50,180)
        before=api.GetGuiResources(kernel.GetCurrentProcess(),0)
        started=time.perf_counter()
        for _ in range(100):assert source.read_regions(memory,regions)==(80,50,180)
        elapsed=(time.perf_counter()-started)/100*1000
        after=api.GetGuiResources(kernel.GetCurrentProcess(),0)
        assert after==before,(before,after)
        assert 0x317 not in prints,prints
        assert not errors,errors
        print(f'Read-only GDI fixture OK: {elapsed:.2f} ms/sample, 100 samples, GDI handles {before} -> {after}; no window render messages.')
finally:
    source.close()
    api.DestroyWindow(hwnd);api.UnregisterClassW(name,instance)
