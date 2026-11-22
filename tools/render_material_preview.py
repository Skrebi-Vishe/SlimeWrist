"""Render real Qt/Pillow control states and a clearly labelled scene-alpha demo."""
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtGui import QFontDatabase
from PySide6.QtCore import QEvent,QPoint,QSize
from PySide6.QtTest import QTest
from slimewrist.desktop_style import stylesheet,FlatButton,icon
from slimewrist import panel as p,theme
from test_all import FakeCfg,FakeClient,make_panel,tracker,PARTS
out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'build/ui-preview'
out.mkdir(parents=True,exist_ok=True)
app=QApplication.instance() or QApplication([])
for filename in ('segoeui.ttf','seguisb.ttf','segoeuib.ttf'):
    QFontDatabase.addApplicationFont('C:/Windows/Fonts/'+filename)
def font(size,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('seguisb.ttf' if bold else 'segoeui.ttf'),size)
board=Image.new('RGBA',(1100,440),theme.BG)
draw=ImageDraw.Draw(board)
draw.text((32,24),'Плоские кнопки SlimeWrist',font=font(32,True),fill=theme.WHITE)
draw.text((32,70),'Градиент — на общей панели. На кнопках — ровная заливка.',font=font(17),fill=theme.SECONDARY)
labels=('Обычная','Наведение','Нажатие')
button=FlatButton('Горизонтальный сброс')
button.setIcon(icon('yaw',theme.WHITE,18));button.setIconSize(QSize(20,20))
button.setStyleSheet(stylesheet())
button.resize(300,56);button.show()
for index,(hover,pressed) in enumerate(((False,False),(True,False),(True,True))):
    QTest.mouseMove(button,QPoint(20,20) if hover else QPoint(-10,-10))
    app.sendEvent(button,QEvent(QEvent.Type.Enter if hover else QEvent.Type.Leave))
    button.setDown(pressed);app.processEvents()
    temporary=out/('control-qt-'+str(index)+'.png')
    button.grab().save(str(temporary))
    x=32+index*350
    draw.text((x,118),labels[index],font=font(18,True),fill=theme.WHITE)
    draw.text((x,152),'ПК',font=font(13),fill=theme.MUTED)
    board.alpha_composite(Image.open(temporary).convert('RGBA'),(x,178))
    canvas=p.Canvas(300,56)
    p._pill(canvas,'yaw','Горизонтальный сброс',0,0,300,56,False,'yaw' if hover and not pressed else None,'yaw' if pressed else None,False,None,0,p.font(16))
    draw.text((x,264),'VR-панель',font=font(13),fill=theme.MUTED)
    board.alpha_composite(canvas.final(),(x,290))
button.close()
draw.text((32,389),'Выбранный раздел дополнительно отмечается тонкой голубой полоской.',font=font(16),fill=theme.SECONDARY)
board.convert('RGB').save(out/'controls-states.png')
cfg=FakeCfg(vr_background='soft')
client=FakeClient([tracker(i,PARTS[i],temp=31+i*.1) for i in range(8)])
panel=make_panel(cfg,client).draw(force=True).resize((420,496),Image.Resampling.LANCZOS)
demo=Image.new('RGBA',(1460,720),theme.BG);d=ImageDraw.Draw(demo)
d.text((28,22),'Фон VR-панели и цвет окружения',font=font(30,True),fill=theme.WHITE)
d.text((28,66),'Модель смешивания цветов, не снимок из шлема. Карточки и кнопки остаются плотными.',font=font(17),fill=theme.SECONDARY)
for i,(title,color) in enumerate((('Зелёное окружение',(28,72,55)),('Фиолетовое окружение',(78,32,88)),('Тёплое окружение',(86,65,30)))):
    x=28+i*478
    d.rounded_rectangle((x,112,x+448,696),radius=12,fill=color)
    d.text((x+16,130),title,font=font(19,True),fill=theme.WHITE)
    demo.alpha_composite(panel,(x+14,178))
demo.convert('RGB').save(out/'vr-environment-preview.png')
print('Flat control states and labelled alpha demo rendered:',out)
