"""Opaque Qt UI with synthetic sampled RGB; no desktop capture or control."""
import os,sys
os.environ['QT_QPA_PLATFORM']='offscreen'
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtWidgets import QApplication
from test_all import FakeCfg,make_panel,tracker,PARTS
from test_regressions import DesktopClient
from slimewrist.desktop_qt import Window
from slimewrist import theme

app=QApplication.instance() or QApplication([])
for filename in ('segoeui.ttf','seguisb.ttf','segoeuib.ttf'):
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+filename)
ui_font=QFont('Segoe UI');ui_font.setPixelSize(14);app.setFont(ui_font)
out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'build/ui-preview'
out.mkdir(parents=True,exist_ok=True)
def font(size,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('seguisb.ttf' if bold else 'segoeui.ttf'),size)

client=DesktopClient([tracker(i,PARTS[i],temp=31.2+i*.2,batt=92-i*3) for i in range(8)])
panel=make_panel(FakeCfg(),client)
win=Window(panel,lambda:False)
win.resize(1080,740);win.show()
win.refresh()
for _ in range(3):app.processEvents()

def capture(name):
    win.background_surface.wait_until_ready()
    win.grab().save(str(out/(name+'.png')))
    return Image.open(out/(name+'.png')).convert('RGBA')

win._backdrop_rgb=(80,50,180);win.refresh();app.processEvents()
soft=capture('desktop-soft-rgba')
win.panel.cfg.data['desktop_background']='solid';win.refresh();app.processEvents()
solid=capture('desktop-solid-rgba')
win.panel.cfg.data['desktop_background']='soft';win.refresh();app.processEvents()
win.open_settings();win.settings_dialog.tabs.setCurrentIndex(1);app.processEvents()
capture('desktop-background-settings-rgba')
win.close()

board=Image.new('RGBA',(1180,890),theme.BG)
draw=ImageDraw.Draw(board)
draw.text((32,20),'SlimeWrist · фон окна на ПК',font=font(28,True),fill=theme.WHITE)
draw.text((32,60),'Плотный фон + цветовой оттенок. Подложка и трекеры — тестовые данные.',font=font(17),fill=theme.SECONDARY)
# Recognisable content behind the opaque window must never show through.
back=Image.new('RGBA',(1120,780),(20,33,44,255))
d=ImageDraw.Draw(back)
d.rounded_rectangle((0,0,560,779),radius=16,fill=(42,114,100,255))
d.rounded_rectangle((560,0,1119,779),radius=16,fill=(111,63,125,255))
for x in (0,560):
    d.rectangle((x+24,120,x+520,260),fill=(85,138,143,255) if x==0 else (147,98,151,255))
    d.rectangle((x+24,480,x+520,690),fill=(30,75,79,255) if x==0 else (70,37,86,255))
    d.text((x+40,170),'ТЕКСТ ЗА ОКНОМ',font=font(36,True),fill='white')
    d.text((x+40,540),'1234567890',font=font(50,True),fill='white')
board.alpha_composite(back,(30,100))
board.alpha_composite(soft,(50,120))
board.convert('RGB').save(out/'desktop-environment-preview.png')

# Retain two full-resolution comparable outputs for visual QA.
for name,window in (('soft',soft),('solid',solid)):
    canvas=back.copy()
    canvas.alpha_composite(window,(20,20))
    canvas.convert('RGB').save(out/('desktop-environment-'+name+'.png'))
print('Opaque Qt UI with synthetic tint preview:',out)
