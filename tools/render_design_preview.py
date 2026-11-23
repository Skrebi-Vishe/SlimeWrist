"""Capture real Qt/Pillow screens using the explicit in-memory demo sandbox.

No desktop input, server, HMD connection or personal config is used.
python tools/render_design_preview.py [output-directory]
"""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['SLIMEWRIST_REDUCED_MOTION'] = '1'
import sys
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
from PIL import Image,ImageDraw,ImageFont
from slimewrist.demo import build_panel
from slimewrist.desktop_qt import Window
from slimewrist.ambient_field import field_from_samples
from slimewrist.material_raster import render


def main():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    app.setProperty('reduceMotion',True)
    for name in ('segoeui.ttf','seguisb.ttf','segoeuib.ttf'):
        QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+name)
    f=QFont('Segoe UI');f.setPixelSize(14);app.setFont(f)
    out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'.design-preview'/'after'
    out.mkdir(parents=True,exist_ok=True)
    panel=build_panel()
    panel.cfg.data['desktop_background']='soft'
    field=field_from_samples([(0,0,(40,95,190)),(0,.7,(35,70,180)),(1,0,(125,75,170)),
                              (1,.7,(150,75,120)),(.5,1,(30,105,100))])
    win=Window(panel,lambda:False)
    win._backdrop_rgb=field
    win.show()
    captured=[]
    def capture(name,w=1440,h=1000):
        win.resize(w,h)
        win.brand.setText('SW · DEMO' if w<820 else 'SlimeWrist · DEMO')
        for _ in range(4):app.processEvents();win.refresh()
        win.background_surface.wait_until_ready()
        assert win.scroll.horizontalScrollBar().maximum()==0
        assert win.width()==w and win.height()==h,(name,win.size())
        assert win.grab().save(str(out/(name+'.png')))
        captured.append(name+'.png')
    capture('pc-overview')
    capture('pc-overview-compact',900,640)
    capture('pc-overview-minimum',640,480)
    win.set_tracker_layout('list')
    capture('pc-list')
    win.set_tracker_layout('tiles')
    win.open_settings()
    for tab,name in enumerate(('position','display','controls')):
        win.settings_dialog.tabs.setCurrentIndex(tab)
        capture('pc-settings-'+name)
        capture('pc-settings-'+name+'-compact',640,480)
    win.settings_dialog.controls['show_mode'].setCurrentIndex(2)
    app.processEvents()
    win.settings_dialog.tabs.setCurrentIndex(1)
    capture('pc-settings-button')
    win.navigate('help')
    capture('pc-help')
    win.navigate('trackers')
    saved=panel.client.trackers
    panel.client.connected=False;panel.client.trackers=[]
    capture('pc-disconnected',1200,880)
    panel.client.connected=True;panel.client.trackers=saved
    win.refresh()
    panel.cfg.data['vr_background']='soft';panel.cfg.gpu_material=True
    def wrist(name):
        img=panel.draw(force=True)
        raster=render(field,img.size,1.)
        bg=Image.frombytes('RGBA',img.size,bytes(raster.pixels),'raw','BGRA')
        bg.alpha_composite(img)
        bg.save(out/(name+'.png'))
        captured.append(name+'.png')
    panel.page='main';wrist('vr-overview')
    panel.vr_locked=True;wrist('vr-locked')
    panel.vr_locked=False;panel.page='settings'
    for tab,name in enumerate(('position','display','controls')):
        panel.settings_tab=tab;wrist('vr-settings-'+name)
    panel.page='move';wrist('vr-move')
    win.close();app.processEvents()
    (out/'manifest.json').write_text(json.dumps({'renderer':'Qt/Pillow actual application','data':'Explicit --demo; synthetic ambient colours',
        'headset_capture':False,'screens':captured},ensure_ascii=False,indent=2),encoding='utf-8')
    # Compact contact sheet for review. Full-resolution originals remain alongside.
    names=['pc-overview','pc-settings-position','pc-help','pc-list']
    sheet=Image.new('RGB',(1488,1120),'#0D121B')
    d=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/seguisb.ttf',18)
    for i,name in enumerate(names):
        x=16+(i%2)*736;y=16+(i//2)*552
        d.text((x,y),name,font=font,fill='#A1AFC2')
        im=Image.open(out/(name+'.png')).convert('RGB');im.thumbnail((720,500),Image.Resampling.LANCZOS)
        sheet.paste(im,(x,y+32))
    sheet.save(out/'pc-contact-sheet.jpg',quality=94)
    print('Captured',len(captured),'actual UI screens:',out)


if __name__=='__main__':
    main()
