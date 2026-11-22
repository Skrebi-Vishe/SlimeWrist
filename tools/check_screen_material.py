"""Read ONLY our own visible, nonactivating fixture. No user-window control."""
import sys,ctypes as C,runpy,time,json
from ctypes import wintypes as W
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
if '--visible' not in sys.argv:raise SystemExit('Use --visible to allow a temporary own 320x240 test window.')
from slimewrist.backdrop_color import NativeBackdrop
fixture=runpy.run_path(str(ROOT/'tools/check_backdrop_color.py'))
api=fixture['api'];name=fixture['name'];instance=fixture['instance']
assert api.RegisterClassW(C.byref(fixture['cls']))
hwnd=api.CreateWindowExW(0x08000088,name,name,0x80000000,24,24,320,240,None,None,instance,None)
assert hwnd
api.PeekMessageW.argtypes=[C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT];api.PeekMessageW.restype=W.BOOL
api.TranslateMessage.argtypes=[C.POINTER(W.MSG)]
api.DispatchMessageW.argtypes=[C.POINTER(W.MSG)];api.DispatchMessageW.restype=C.c_ssize_t
api.InvalidateRect.argtypes=[W.HWND,C.c_void_p,W.BOOL]
def pump():
    message=W.MSG()
    while api.PeekMessageW(C.byref(message),None,0,0,1):
        api.TranslateMessage(C.byref(message));api.DispatchMessageW(C.byref(message))
source=NativeBackdrop()
try:
    api.ShowWindow(hwnd,4);api.UpdateWindow(hwnd);pump()
    # All perimeter patches fall inside our OWN fixture; not the user's desktop.
    rect=(96,80,256,180)
    first=None;start=time.perf_counter()
    while time.perf_counter()-start<2:
        pump();first=source.sample(hwnd,rect)
        first=first.average if first else None
        if first and max(abs(a-b) for a,b in zip(first,(80,50,180)))<=3:break
        time.sleep(.01)
    assert first and max(abs(a-b) for a,b in zip(first,(80,50,180)))<=3,first
    gdi_before=api.GetGuiResources(fixture['kernel'].GetCurrentProcess(),0)
    samples=[]
    for _ in range(30):
        start=time.perf_counter();source.sample(hwnd,rect);samples.append((time.perf_counter()-start)*1000)
    fixture['paint_colors'][:]=[20,180,70]
    api.InvalidateRect(hwnd,None,False);api.UpdateWindow(hwnd);pump()
    start=time.perf_counter();changed=None
    while time.perf_counter()-start<2:
        pump();changed=source.sample(hwnd,rect)
        changed=changed.average if changed else None
        if changed and max(abs(a-b) for a,b in zip(changed,(20,180,70)))<=3:break
        time.sleep(.01)
    assert changed and max(abs(a-b) for a,b in zip(changed,(20,180,70)))<=3,changed
    gdi_after=api.GetGuiResources(fixture['kernel'].GetCurrentProcess(),0)
    assert gdi_after==gdi_before,(gdi_before,gdi_after)
    assert 0x317 not in fixture['prints'],fixture['prints']
    result={'rgb':first,'changed_rgb':changed,'mean_read_ms':round(sum(samples)/len(samples),3),
            'render_requests':0,'gdi_before':gdi_before,'gdi_after':gdi_after}
    (ROOT/'build/screen-material-benchmark.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Actual composed-screen source OK (OWN fixture only):',result)
finally:
    source.close();api.DestroyWindow(hwnd);api.UnregisterClassW(name,instance)
