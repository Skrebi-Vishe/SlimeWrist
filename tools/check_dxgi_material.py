"""Nonblocking DXGI sampling of an OWN fixture, with no foreign-window control."""
import sys,runpy,time,ctypes as C,json,statistics
from ctypes import wintypes as W
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
if '--visible' not in sys.argv:raise SystemExit('Use --visible for a temporary nonactivating 640x480 own fixture.')
from slimewrist.backdrop_color import DXGIBackdrop
fixture=runpy.run_path(str(ROOT/'tools/check_backdrop_color.py'))
api=fixture['api'];name=fixture['name'];instance=fixture['instance']
assert api.RegisterClassW(C.byref(fixture['cls']))
hwnd=api.CreateWindowExW(0x08000088,name,name,0x80000000,24,24,640,480,None,None,instance,None)
assert hwnd
api.PeekMessageW.argtypes=[C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT];api.PeekMessageW.restype=W.BOOL
api.TranslateMessage.argtypes=[C.POINTER(W.MSG)]
api.DispatchMessageW.argtypes=[C.POINTER(W.MSG)];api.DispatchMessageW.restype=C.c_ssize_t
api.InvalidateRect.argtypes=[W.HWND,C.c_void_p,W.BOOL]
def pump():
    message=W.MSG()
    while api.PeekMessageW(C.byref(message),None,0,0,1):
        api.TranslateMessage(C.byref(message));api.DispatchMessageW(C.byref(message))
source=None
try:
    api.ShowWindow(hwnd,4);api.UpdateWindow(hwnd);pump()
    source=DXGIBackdrop();rect=(192,160,448,368)
    samples=[];color=None;deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        pump();start=time.perf_counter();field=source.sample(hwnd,rect)
        samples.append((time.perf_counter()-start)*1000)
        color=field.average if field else None
        if color and max(abs(a-b) for a,b in zip(color,(80,50,180)))<=3:break
        time.sleep(.01)
    assert source.captures,'DXGI capture must be active; do not pass using fallback'
    assert color and max(abs(a-b) for a,b in zip(color,(80,50,180)))<=3,color
    samples=[]
    for _ in range(50):
        pump();start=time.perf_counter();source.sample(hwnd,rect)
        samples.append((time.perf_counter()-start)*1000);time.sleep(.005)
    fixture['paint_colors'][:]=[20,180,70]
    api.InvalidateRect(hwnd,None,False);api.UpdateWindow(hwnd);pump()
    changed=None;start=time.perf_counter()
    while time.perf_counter()-start<2:
        pump();field=source.sample(hwnd,rect);changed=field.average if field else None
        if changed and max(abs(a-b) for a,b in zip(changed,(20,180,70)))<=3:break
        time.sleep(.005)
    assert changed and max(abs(a-b) for a,b in zip(changed,(20,180,70)))<=3,changed
    assert 0x317 not in fixture['prints']
    report={'mean_sample_ms':round(statistics.mean(samples),3),'p95_ms':round(sorted(samples)[47],3),
            'change_ms':round((time.perf_counter()-start)*1000,2),'rgb':color,'changed_rgb':changed,
            'foreign_render_requests':0,'fallback_used':source.fallback_color is not None}
    (ROOT/'build/dxgi-benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('GPU desktop duplication (OWN fixture only) OK:',report)
finally:
    if source:source.close()
    api.DestroyWindow(hwnd);api.UnregisterClassW(name,instance)
