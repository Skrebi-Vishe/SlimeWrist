"""Capture only an OWN nonactivating test window outside all monitors."""
import ctypes as C
from ctypes import wintypes as W
import runpy,time,sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from slimewrist.gpu_material import GPU,Capture,api as gpu_api
fixture=runpy.run_path(str(ROOT/'tools/check_backdrop_color.py'))
api=fixture['api'];name=fixture['name'];instance=fixture['instance']
assert api.RegisterClassW(C.byref(fixture['cls']))
visible='--visible' in sys.argv
position=(24,24,96,64) if visible else (-32000,-32000,960,640)
hwnd=api.CreateWindowExW(0x08040000,name,name,0x80000000,*position,None,None,instance,None)
assert hwnd
api.ShowWindow(hwnd,4);api.UpdateWindow(hwnd)
api.PeekMessageW.argtypes=[C.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT]
api.PeekMessageW.restype=W.BOOL
api.TranslateMessage.argtypes=[C.POINTER(W.MSG)]
api.DispatchMessageW.argtypes=[C.POINTER(W.MSG)];api.DispatchMessageW.restype=C.c_ssize_t
api.InvalidateRect.argtypes=[W.HWND,C.c_void_p,W.BOOL]
dll=gpu_api();com=bool(dll.sw_thread_init());gpu=capture=None
try:
    gpu=GPU();capture=Capture(gpu,hwnd)
    start=time.perf_counter();color=None;calls=0
    while time.perf_counter()-start<3:
        message=W.MSG()
        while api.PeekMessageW(C.byref(message),None,0,0,1):
            api.TranslateMessage(C.byref(message));api.DispatchMessageW(C.byref(message))
        api.InvalidateRect(hwnd,None,False);api.UpdateWindow(hwnd)
        sample=capture.sample((0,0,1,1));calls+=1
        if sample is not None and max(abs(a-b) for a,b in zip(sample,(80,50,180)))<=2:
            color=sample;break
        time.sleep(.01)
    assert color is not None,'No correct WGC frame from the offscreen fixture'
    result={'rgb':color,'first_color_ms':round((time.perf_counter()-start)*1000,2),'polls':calls}
    fixture['paint_colors'][:]=[20,180,70]
    changed=time.perf_counter();new_color=None
    while time.perf_counter()-changed<2:
        message=W.MSG()
        while api.PeekMessageW(C.byref(message),None,0,0,1):
            api.TranslateMessage(C.byref(message));api.DispatchMessageW(C.byref(message))
        api.InvalidateRect(hwnd,None,False);api.UpdateWindow(hwnd)
        sample=capture.sample((0,0,1,1))
        if sample is not None and max(abs(a-b) for a,b in zip(sample,(20,180,70)))<=2:
            new_color=sample;break
        time.sleep(.01)
    assert new_color is not None,'WGC did not return the changed colour'
    result['changed_rgb']=new_color
    result['change_ms']=round((time.perf_counter()-changed)*1000,2)
    (ROOT/'build/wgc-benchmark.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Own WGC capture -> GPU colour OK:',result)
finally:
    if capture:capture.close()
    if gpu:gpu.close()
    if com:dll.sw_thread_uninit()
    api.DestroyWindow(hwnd);api.UnregisterClassW(name,instance)
