"""Real native source, autonomous worker and moving crop; private memory DC."""
import ctypes as C
from ctypes import wintypes as W
import runpy,time,sys,json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from slimewrist.backdrop_color import BackdropSampler,NativeBackdrop
from contextlib import ExitStack
class Source:
    def __init__(self):
        self.native=NativeBackdrop();self.stack=ExitStack()
        self.dc,_=self.stack.enter_context(self.native._bitmap(64,8))
        api=self.native.api;gdi=self.native.gdi
        api.FillRect.argtypes=[W.HDC,C.POINTER(W.RECT),W.HBRUSH];api.FillRect.restype=C.c_int
        gdi.CreateSolidBrush.argtypes=[W.DWORD];gdi.CreateSolidBrush.restype=W.HBRUSH
        for left,right,color in ((0,32,255),(32,64,255<<8)):
            brush=gdi.CreateSolidBrush(color)
            api.FillRect(self.dc,C.byref(W.RECT(left,0,right,8)),brush);gdi.DeleteObject(brush)
    def sample(self,owner,rect):
        return self.native.read_regions(self.dc,[(0 if rect[0]==0 else 32,0,8,8)])
    def close(self):self.native.close();self.stack.close()
sampler=BackdropSampler(Source)
rect=(0,0,480,640);sampler.request(1,rect)
started=time.perf_counter();cpu=time.process_time();colors=[];switched=None;delay=None
try:
    while time.perf_counter()-started<3:
        value=sampler.take(rect)
        if value is not None:
            colors.append(value[1])
            if len(colors)>=3 and switched is None:
                rect=(480,0,960,640);switched=time.perf_counter();sampler.request(1,rect)
            elif switched is not None and value[1][1]>200 and delay is None:
                delay=(time.perf_counter()-switched)*1000
        time.sleep(.005)
    elapsed=time.perf_counter()-started
    report={**sampler.stats,'results':len(colors),'change_ms':None if delay is None else round(delay,2),
            'cpu_one_core_percent':round((time.process_time()-cpu)/elapsed*100,2),'source':'private memory DC'}
    assert colors and colors[0][0]>200,colors[:3]
    assert delay is not None and delay<250,report
    assert len(colors)>=25,report
    (ROOT/'build/live-benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Read-only worker + moving crop OK:',report)
finally:
    sampler.close()
    sampler._thread.join(1)
    assert not sampler._thread.is_alive()
