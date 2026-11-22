"""60 Hz synthetic movement/colour changes, actual Qt painting, no desktop control."""
import os,sys,time,json,math,statistics
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from slimewrist.desktop_qt import Window
from slimewrist.ambient_field import uniform
from test_all import FakeCfg,make_panel,tracker,PARTS
from test_regressions import DesktopClient
app=QApplication([])
client=DesktopClient([tracker(i,PARTS[i]) for i in range(8)])
win=Window(make_panel(FakeCfg(),client),lambda:False);win.resize(1920,1080);win.show()
win.background_surface.wait_until_ready()
paint=[];events=[];started=time.perf_counter();next_color=0.;frames=0
try:
    while time.perf_counter()-started<3:
        frame_start=time.perf_counter();elapsed=frame_start-started
        win.move(round(math.sin(elapsed)*300),round(math.cos(elapsed)*100))
        if elapsed>=next_color:
            win._backdrop_rgb=uniform((80+int(60*math.sin(elapsed*3)),30,200))
            win.refresh_backdrop();next_color=elapsed+.05
        t=time.perf_counter();app.processEvents();events.append((time.perf_counter()-t)*1000)
        t=time.perf_counter();win.grab();paint.append((time.perf_counter()-t)*1000)
        frames+=1;time.sleep(max(0,1/60-(time.perf_counter()-frame_start)))
    report={'frames':frames,'seconds':round(time.perf_counter()-started,2),'paint_median_ms':round(statistics.median(paint),2),
            'paint_p95_ms':round(sorted(paint)[int(len(paint)*.95)],2),
            'events_p95_ms':round(sorted(events)[int(len(events)*.95)],2),
            'worker':win.background_surface._renderer.stats,
            'note':'synthetic offscreen movement; not an FPS guarantee for the user desktop'}
    assert report['paint_p95_ms']<16.7,report
    assert report['events_p95_ms']<16.7,report
    (ROOT/'build/material-motion-benchmark.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Qt movement/colour stress OK:',report)
finally:win.close();app.processEvents()
