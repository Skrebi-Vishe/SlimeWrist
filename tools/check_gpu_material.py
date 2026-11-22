"""Synthetic GPU input only; no screen capture or SteamVR startup."""
import os,sys,time,statistics,json
import ctypes as C
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from PIL import Image,ImageDraw
from slimewrist.gpu_material import GPU

gpu=GPU()
try:
    image=Image.new('RGBA',(960,600),(80,50,180,255))
    view=gpu.fixture(image)
    samples=[];colors=[]
    cpu_start=time.process_time()
    for _ in range(150):
        start=time.perf_counter();color=gpu.sample(view)
        samples.append((time.perf_counter()-start)*1000)
        if color is not None:colors.append(color)
        time.sleep(.002)
    cpu_ms=(time.process_time()-cpu_start)*1000
    assert colors and all(max(abs(a-b) for a,b in zip(c,(80,50,180)))<=1 for c in colors),colors[:3]
    # Mask the bright 'panel' rectangle. Only the surrounding green should contribute.
    ImageDraw.Draw(image).rectangle((240,150,719,449),fill='white')
    # First replace all pixels outside it with green.
    image=Image.new('RGBA',(960,600),(20,180,70,255))
    ImageDraw.Draw(image).rectangle((240,150,719,449),fill='white')
    view=gpu.fixture(image)
    masked=None
    for _ in range(20):
        masked=gpu.sample(view,exclude=(.24,.24,.76,.76)) or masked
        time.sleep(.002)
    assert masked and max(abs(a-b) for a,b in zip(masked,(20,180,70)))<=1,masked
    pointer=gpu.background((600,800),(80,50,180))
    assert pointer and pointer==gpu.background((600,800),(20,180,70))
    pixel=(C.c_ubyte*4)()
    assert gpu.api.sw_gpu_test_pixel(gpu.handle,300,100,pixel)==1
    assert pixel[3]==255,tuple(pixel)
    assert gpu.api.sw_gpu_test_pixel(gpu.handle,0,0,pixel)==1
    assert pixel[3]<255,tuple(pixel)
    # Preserve separate left/right lights instead of averaging the whole scene.
    from slimewrist.ambient_field import field_from_samples,COLS,ROWS
    split=Image.new('RGBA',(960,600),(255,0,0,255))
    ImageDraw.Draw(split).rectangle((480,0,959,599),fill=(0,30,255,255))
    view=gpu.fixture(split);zones=None
    for _ in range(20):
        zones=gpu.field(view) or zones;time.sleep(.002)
    assert zones and len(zones)==24
    assert zones[0][0]>240 and zones[5][2]>240,zones
    field=field_from_samples([((i%COLS+.5)/COLS,(i//COLS+.5)/ROWS,rgb) for i,rgb in enumerate(zones) if rgb])
    gpu.background((600,800),field)
    left=(C.c_ubyte*4)();right=(C.c_ubyte*4)()
    assert gpu.api.sw_gpu_test_pixel(gpu.handle,40,300,left)==1
    assert gpu.api.sw_gpu_test_pixel(gpu.handle,560,300,right)==1
    assert left[0]>right[0]+15 and right[2]>left[2]+15,(tuple(left),tuple(right))
    report={'calls':len(samples),'ready':len(colors),'cpu_ms':round(cpu_ms,3),
            'call_median_ms':round(statistics.median(samples),4),
            'call_p95_ms':round(sorted(samples)[int(len(samples)*.95)],4),
            'masked_rgb':masked}
    output=ROOT/'build'/'gpu-benchmark.json';output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('GPU synthetic colour/mask/reuse OK:',json.dumps(report))
finally:gpu.close()
