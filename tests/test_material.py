"""Visual material behavior: flat states, scene compositing and buffer swaps."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest
from unittest.mock import Mock
from PIL import Image
from PySide6.QtCore import Qt,QEvent,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton,QWidget,QVBoxLayout
import test_regressions as regressions
from test_all import FakeCfg,FakeClient,make_panel,tracker
from slimewrist import panel as p

class TestMaterial(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        regressions.TestDesktop.setUpClass()
        cls.app=regressions.TestDesktop.app

    def test_qt_control_states_are_flat_and_distinguishable(self):
        from slimewrist.desktop_style import stylesheet,FlatButton
        button=FlatButton("Горизонтальный сброс")
        button.setStyleSheet(stylesheet())
        button.resize(260,56)
        button.show()
        try:
            colors=[]
            for hover,pressed in ((False,False),(True,False),(True,True)):
                QTest.mouseMove(button,QPoint(20,20) if hover else QPoint(-10,-10))
                self.app.sendEvent(button,QEvent(QEvent.Type.Enter if hover else QEvent.Type.Leave))
                button.setDown(pressed)
                self.app.processEvents()
                image=button.grab().toImage()
                top=image.pixelColor(240,10).getRgb()
                self.assertEqual(top,image.pixelColor(240,46).getRgb())
                colors.append(top)
            self.assertEqual(len(set(colors)),3)
        finally:
            button.close()

    def test_keyboard_focus_remains_visible_without_a_mouse_outline(self):
        from slimewrist.desktop_style import FlatButton,stylesheet
        host=QWidget()
        host.setStyleSheet(stylesheet())
        box=QVBoxLayout(host)
        first,second=FlatButton("Первый"),FlatButton("Второй")
        box.addWidget(first);box.addWidget(second)
        host.show()
        host.activateWindow()
        try:
            self.app.processEvents()
            second.setFocus()
            first.setFocus(Qt.FocusReason.MouseFocusReason)
            self.app.processEvents()
            self.assertFalse(first.property("keyboardFocus"))
            second.setFocus()
            first.setFocus(Qt.FocusReason.TabFocusReason)
            self.app.processEvents()
            self.assertTrue(first.property("keyboardFocus"))
        finally:
            host.close()

    def test_wrist_buttons_and_hover_do_not_have_bevel_rims(self):
        colors=[]
        for hover,flash in ((None,None),("yaw",None),(None,"yaw")):
            canvas=p.Canvas(260,56)
            p._pill(canvas,"yaw","Горизонтальный сброс",0,0,260,56,False,hover,flash,False,None,0,p.font(16))
            top=canvas.img.getpixel((480,16))
            self.assertEqual(top,canvas.img.getpixel((480,96)))
            colors.append(top)
        self.assertEqual(len(set(colors)),3)
        for kind in ("hover","flash"):
            image=p.highlight_image(260,56,kind)
            self.assertEqual(image.getpixel((4,56)),image.getpixel((260,56)))

    def test_only_wrist_backdrop_responds_to_scene_color(self):
        client=FakeClient([tracker(1)])
        cfg=FakeCfg(vr_background="soft")
        cfg.gpu_material=True
        soft=make_panel(cfg,client).draw(force=True)
        solid=make_panel(FakeCfg(vr_background="solid"),client).draw(force=True)
        self.assertLess(soft.getpixel((300,100))[3],255)
        self.assertEqual(soft.getpixel((5,300))[3],0)
        self.assertEqual(solid.getpixel((300,100))[3],255)
        red=Image.new("RGBA",soft.size,(140,20,30,255))
        green=Image.new("RGBA",soft.size,(20,140,30,255))
        red=Image.alpha_composite(red,soft)
        green=Image.alpha_composite(green,soft)
        self.assertNotEqual(red.getpixel((300,100)),green.getpixel((300,100)))
        self.assertEqual(red.getpixel((80,220)),green.getpixel((80,220)))
        p._background(p.Canvas(600,700),218)
        dense=p.Canvas(600,700)
        p._background(dense,255)
        self.assertEqual(dense.img.getpixel((200,200))[3],255)

    def test_changing_background_rebuilds_cached_panel(self):
        cfg=FakeCfg(vr_background="soft")
        cfg.gpu_material=True
        panel=make_panel(cfg,FakeClient([tracker(1)]))
        first=panel.draw(force=True)
        cfg.data["vr_background"]="solid"
        second=panel.draw(force=True)
        self.assertIsNotNone(second)
        self.assertNotEqual(first.getpixel((300,100))[3],second.getpixel((300,100))[3])

    def test_translucent_buffers_are_not_left_stacked(self):
        from slimewrist.overlay import WristOverlay
        overlay=WristOverlay.__new__(WristOverlay)
        overlay.cfg=FakeCfg(vr_background="soft")
        overlay.handles=[101,102]
        overlay.active=0
        overlay.pending_hide=None
        overlay.has_image=[True,False]
        overlay.visible=True
        overlay.hl_placed={}
        overlay.ov=Mock()
        overlay._upload=Mock()
        overlay.set_image(Image.new("RGBA",(600,700)))
        calls=[(call[0],call[1]) for call in overlay.ov.method_calls if call[0] in ("showOverlay","hideOverlay")]
        self.assertEqual(calls,[("showOverlay",(102,)),("hideOverlay",(101,))])
        self.assertIsNone(overlay.pending_hide)
        overlay.ov.reset_mock()
        overlay.pending_hide=(101,0)
        overlay.set_image(Image.new("RGBA",(600,700)))
        calls=[(call[0],call[1]) for call in overlay.ov.method_calls if call[0] in ("showOverlay","hideOverlay")]
        self.assertEqual(calls,[("hideOverlay",(101,)),("showOverlay",(101,)),("hideOverlay",(102,))])
        self.assertEqual(overlay.handle,101)
        self.assertIsNone(overlay.pending_hide)
