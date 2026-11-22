"""The PC material is entirely opaque; only its averaged chroma may change."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import ctypes as C
from ctypes import wintypes as W
from PySide6.QtCore import QPoint,Qt
import test_regressions as regressions
from slimewrist.config import Config


class TestDesktopMaterial(unittest.TestCase):
    def test_native_drag_updates_colour_without_rebuilding_tracker_cards(self):
        win,_=regressions.TestDesktop().create_window(8)
        try:
            cards=dict(win.cards)
            chrome=Mock(enabled=True,hwnd=123,in_size_move=True)
            def get_rect(hwnd,out):
                rect=C.cast(out,C.POINTER(W.RECT)).contents
                rect.left=30;rect.top=10;rect.right=1110;rect.bottom=750
                return True
            chrome.api.GetWindowRect.side_effect=get_rect
            sampler=Mock()
            sampler.take.return_value=((0,0,1080,740),(80,50,180))
            win._chrome=chrome;win._backdrop_sampler=sampler
            win.isVisible=lambda:True;win.isMinimized=lambda:False
            win.testAttribute=lambda *args:False
            win.refresh_backdrop()
            sampler.request.assert_called_once_with(123,(30,10,1110,750),'balanced')
            sampler.pause.assert_not_called()
            self.assertTrue(win.backdrop_timer.isActive())
            self.assertEqual(win.backdrop_timer.interval(),50)
            self.assertEqual(win._backdrop_rgb,(80,50,180))
            self.assertEqual(win.cards,cards)
        finally:win.close()

    @classmethod
    def setUpClass(cls):
        regressions.TestDesktop.setUpClass()
        cls.app=regressions.TestDesktop.app

    def test_opaque_tint_stays_stable_on_repaint_and_resize(self):
        win,_=regressions.TestDesktop().create_window(8)
        try:
            win._backdrop_rgb=(80,50,180)
            win.refresh()
            samples=[]
            for width in (1080,1920,1080):
                win.resize(width,740)
                for _ in range(4):
                    win.background_surface.update()
                    self.app.processEvents()
                    win.background_surface.wait_until_ready()
                    frame=win.grab().toImage()
                    value=frame.pixelColor(600,75)
                    self.assertEqual(value.alpha(),255)
                    samples.append(value.getRgb())
                    card=next(iter(win.cards.values()))
                    point=card.mapTo(win,QPoint(card.width()-10,card.height()-10))
                    self.assertEqual(frame.pixelColor(point).alpha(),255)
            self.assertEqual(len(set(samples)),1)
        finally:
            win.close()

    def test_setting_switches_without_recreating_window_and_rolls_back_failed_save(self):
        win,_=regressions.TestDesktop().create_window(8)
        try:
            win.open_settings()
            page=win.settings_dialog
            page.tabs.setCurrentIndex(1)
            control=page.controls['desktop_background']
            handle=win.winId()
            vr=win.panel.cfg['vr_background']
            for mode in ('solid','soft'):
                win._backdrop_rgb=(80,50,180)
                control.setCurrentIndex(control.findData(mode))
                self.app.processEvents()
                self.assertEqual(win.grab().toImage().pixelColor(600,75).alpha(),255)
                self.assertEqual(win.background_surface._tint==(0,0,0),mode=='solid')
                self.assertEqual(win.winId(),handle)
                self.assertFalse(win.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground))
                self.assertEqual(win.panel.cfg['vr_background'],vr)
            win.panel.cfg.save=Mock(side_effect=OSError('Нет доступа'))
            control.setCurrentIndex(control.findData('solid'))
            self.assertEqual(control.currentData(),'soft')
            self.assertNotEqual(win.background_surface._tint,(0,0,0))
            self.assertIn('Не удалось',page.error.text())
        finally:
            win.close()

    def test_saved_pc_mode_survives_restart_independently_of_vr(self):
        with tempfile.TemporaryDirectory() as directory:
            path=str(Path(directory)/'config.json')
            cfg=Config(path)
            cfg.data.update(desktop_background='solid',vr_background='soft')
            cfg.save()
            restored=Config(path)
            self.assertEqual(restored['desktop_background'],'solid')
            self.assertEqual(restored['vr_background'],'soft')

    def test_external_reload_applies_material_in_same_refresh(self):
        win,_=regressions.TestDesktop().create_window()
        try:
            def reload():
                win.panel.cfg.data['desktop_background']='solid'
                return True
            win.cfg_reload=reload
            win._backdrop_rgb=(80,50,180)
            win.refresh()
            self.assertEqual(win.background_surface._tint,(0,0,0))
            win.cfg_reload=lambda:False
            win.panel.cfg.data['desktop_background']='soft'
            win.refresh()
            self.assertNotEqual(win.background_surface._tint,(0,0,0))
            self.assertEqual(win.grab().toImage().pixelColor(600,75).alpha(),255)
        finally:
            win.close()
