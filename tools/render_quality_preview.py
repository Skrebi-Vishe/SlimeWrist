"""Actual desktop and wrist renderers with synthetic colours and one elapsed session hour."""
import os,sys,time
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
from PIL import Image
from test_all import FakeCfg,make_panel,tracker,PARTS
from test_regressions import DesktopClient
from slimewrist.desktop_qt import Window
from slimewrist.ambient_field import field_from_samples
from slimewrist.material_raster import render
app=QApplication([])
for name in ('segoeui.ttf','seguisb.ttf','segoeuib.ttf'):QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
font=QFont('Segoe UI');font.setPixelSize(14);app.setFont(font)
out=ROOT/'build/quality-preview';out.mkdir(parents=True,exist_ok=True)
field=field_from_samples([(0,0,(220,50,25)),(0,.6,(255,20,0)),(1,0,(30,50,255)),(1,.6,(0,80,255)),(.5,1,(0,180,100))])
client=DesktopClient([tracker(i,PARTS[i],temp=31+i*.2,batt=90-i*3) for i in range(8)])
panel=make_panel(FakeCfg(),client);panel.model.build(client.trackers,time.time()-3600)
window=Window(panel,lambda:False);window._backdrop_rgb=field;window.resize(1080,740);window.show();window.refresh()
window.background_surface.wait_until_ready();window.grab().save(str(out/'desktop-quality.png'))
for locked in (False,True):
    panel.vr_locked=locked;panel.cfg.gpu_material=True
    image=panel.draw(force=True)
    raster=render(field,image.size,1)
    background=Image.frombytes('RGBA',image.size,bytes(raster.pixels),'raw','BGRA')
    background.alpha_composite(image)
    background.save(out/('vr-locked.png' if locked else 'vr-unlocked.png'))
window.close();app.processEvents()
print('Quality, usage and VR lock previews:',out)
