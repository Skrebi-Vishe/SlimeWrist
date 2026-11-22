"""Render actual Qt colour fields from synthetic lights, without screen capture."""
import os,sys,time,json,statistics
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
from slimewrist.ambient_field import field_from_samples
from slimewrist.desktop_surface import GradientFrame
from slimewrist.desktop_qt import Window
from test_all import FakeCfg,make_panel,tracker,PARTS
from test_regressions import DesktopClient
app=QApplication.instance() or QApplication([])
for name in ('segoeui.ttf','seguisb.ttf','segoeuib.ttf'):
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
f=QFont('Segoe UI');f.setPixelSize(14);app.setFont(f)
out=ROOT/'build/spatial-preview';out.mkdir(parents=True,exist_ok=True)
lights=[(0,0,(255,40,15)),(0,.5,(255,15,0)),(0,1,(180,20,80)),
        (.5,0,(120,30,220)),(1,0,(20,60,255)),(1,.5,(0,100,255)),(1,1,(0,200,130)),(.5,1,(0,190,110))]
field=field_from_samples(lights)
frame=GradientFrame();frame.set_tint(field);frame.show();samples=[]
for w,h in ((640,480),(1920,1080)):
    frame.resize(w,h);app.processEvents();frame.wait_until_ready()
    frame.grab().save(str(out/f'field-{w}.png'))
    if w==1920:
        for _ in range(30):
            start=time.perf_counter();frame.grab();samples.append((time.perf_counter()-start)*1000)
frame.close()
client=DesktopClient([tracker(i,PARTS[i],temp=31.2+i*.2,batt=92-i*3) for i in range(8)])
win=Window(make_panel(FakeCfg(),client),lambda:False);win._backdrop_rgb=field;win.show()
for w,h in ((900,580),(1920,1080)):
    win.resize(w,h);win.refresh();app.processEvents();win.background_surface.wait_until_ready()
    win.grab().save(str(out/f'app-{w}.png'))
win.close()
report={'qt_full_1920x1080_grab_median_ms':round(statistics.median(samples),2),'qt_full_grab_p95_ms':round(sorted(samples)[28],2),
        'note':'offscreen full-frame grab, not normal partial desktop repaint'}
(ROOT/'build/spatial-paint-benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('Spatial real Qt previews:',out,report)
