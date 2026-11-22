"""Native geometry, asynchronous presence, compact layouts and redraw regressions."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import ctypes
import threading
import types
import unittest
from unittest.mock import Mock, patch
from PySide6.QtWidgets import QApplication
from test_all import FakeCfg, FakeClient, make_panel, tracker, PARTS
from test_regressions import DesktopClient
import test_regressions as regressions
from slimewrist.windows_frame import signed_point, edge_hit,maximized_geometry
from slimewrist.runtime_probe import ProcessMonitor

class TestNativeGeometry(unittest.TestCase):
    def test_maximized_outer_frame_covers_work_area_for_all_taskbar_edges_and_dpis(self):
        monitor=(-1920,-1080,0,0)
        for work in ((-1920,-1080,0,-40),(-1880,-1080,0,0),(-1920,-1040,0,0),(-1920,-1080,-40,0)):
            for border in (8,10,12,16):
                x,y,w,h=maximized_geometry(work,monitor,border)
                left=monitor[0]+x;top=monitor[1]+y
                self.assertEqual((left+border,top+border,left+w-border,top+h-border),work)

    def test_monitor_coordinates_preserve_negative_values(self):
        for x,y in ((-1920,-1080),(-1,40),(30,-500),(1920,1080)):
            packed=(y & 0xffff)<<16 | (x & 0xffff)
            self.assertEqual(signed_point(packed),(x,y))

    def test_edges_corners_and_client_are_distinct(self):
        for (x,y),expected in (((1,1),13),((999,1),14),((1,699),16),((999,699),17),
                                ((500,1),12),((500,699),15),((1,350),10),((999,350),11),((500,350),0)):
            self.assertEqual(edge_hit(x,y,1000,700,8),expected)

class TestPresenceWorker(unittest.TestCase):
    def test_slow_probe_does_not_block_reading_state_and_stops_cleanly(self):
        entered,release=threading.Event(),threading.Event()
        def query():
            entered.set()
            release.wait(2)
            return True
        monitor=ProcessMonitor(query,interval=60)
        monitor.start()
        try:
            self.assertTrue(entered.wait(1))
            self.assertFalse(monitor.ready)
            release.set()
            self.assertTrue(monitor.present.wait(1))
            self.assertTrue(monitor.ready)
        finally:
            release.set()
            monitor.stop()
        self.assertFalse(monitor._thread.is_alive())

    def test_probe_failure_does_not_claim_steamvr_is_ready(self):
        called=threading.Event()
        def query():
            called.set()
            raise OSError('snapshot unavailable')
        monitor=ProcessMonitor(query,interval=60)
        monitor.start()
        try:
            self.assertTrue(called.wait(1))
            self.assertFalse(monitor.ready)
        finally:
            monitor.stop()

    def run_vr_fixture(self,ready,overlay,ticks):
        from slimewrist import app,desktop_qt
        cfg=FakeCfg()
        cfg.reload=lambda:False
        panel=make_panel(cfg,FakeClient())
        panel.draw=Mock(return_value=None)
        monitor=types.SimpleNamespace(ready=ready,start=Mock(),stop=Mock())
        root=types.SimpleNamespace(set_vr_active=Mock())
        factory=Mock(return_value=overlay)
        def desktop_run(*args,**callbacks):
            for _ in range(ticks): callbacks['on_vr_tick'](root)
        module=types.SimpleNamespace(WristOverlay=factory)
        with patch.dict('sys.modules',{'slimewrist.overlay':module}), \
             patch.object(app,'Config',return_value=cfg), \
             patch.object(app,'Panel',return_value=panel), \
             patch.object(app,'ProcessMonitor',return_value=monitor), \
             patch.object(app,'lower_priority'), patch.object(app,'fine_timer') as timer, \
             patch.object(desktop_qt,'run',side_effect=desktop_run), patch('builtins.print'):
            app.run_vr()
        monitor.start.assert_called_once()
        monitor.stop.assert_called_once()
        return panel,root,factory,timer

    def test_waiting_for_headset_does_not_draw_or_start_precision_timer(self):
        panel,root,factory,timer=self.run_vr_fixture(False,None,5)
        panel.draw.assert_not_called()
        factory.assert_not_called()
        self.assertFalse(any(call.args==(True,) for call in timer.call_args_list))

    def test_broken_vr_overlay_returns_to_slow_retry_instead_of_busy_errors(self):
        overlay=types.SimpleNamespace(set_image=Mock(),preload_highlights=Mock(),
                                     update=Mock(side_effect=RuntimeError('bridge lost')),close=Mock())
        panel,root,factory,timer=self.run_vr_fixture(True,overlay,12)
        factory.assert_called_once()
        overlay.close.assert_called_once()
        self.assertEqual(overlay.update.call_count,10)
        self.assertEqual(root.set_vr_active.call_args.args,(False,))
        self.assertIn((True,),[call.args for call in timer.call_args_list])

class TestDesktopRuntime(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        regressions.TestDesktop.setUpClass()
        cls.app=QApplication.instance()

    def make(self,count=8,**kwargs):
        from slimewrist.desktop_qt import Window
        panel=make_panel(FakeCfg(),DesktopClient([tracker(i,PARTS[i%len(PARTS)]) for i in range(count)]))
        window=Window(panel,lambda:False,**kwargs)
        window.show()
        self.app.processEvents()
        return window

    def test_slimevr_named_buttons_keep_their_calibration_commands(self):
        win=self.make()
        try:
            with patch.object(win.panel,'_do') as command:
                for key,title in (("yaw","Горизонтальный сброс"),("mount","Body"),("feet","Feet")):
                    self.assertEqual(win.buttons[key].text(),title)
                    self.assertFalse(win.buttons[key].icon().isNull())
                    win.buttons[key].click()
                    self.assertEqual(command.call_args.args,(key,))
        finally:
            win.close()

    def test_unchanged_refresh_does_not_reapply_styles_or_create_icons(self):
        from slimewrist import desktop_qt
        win=self.make()
        try:
            card=next(iter(win.cards.values()))
            with patch.object(card.bar,'setStyleSheet',wraps=card.bar.setStyleSheet) as bar, \
                 patch.object(win.status,'setStyleSheet',wraps=win.status.setStyleSheet) as status, \
                 patch.object(desktop_qt,'icon',wraps=desktop_qt.icon) as icons:
                win.refresh()
                win.refresh()
                self.assertEqual(bar.call_count,0)
                self.assertEqual(status.call_count,0)
                self.assertEqual(icons.call_count,0)
            win.panel.client.trackers[0].battery=5
            win.refresh()
            self.assertEqual(card.battery.text(),'5 %')
        finally:
            win.close()

    def test_vr_rendering_is_not_duplicated_by_the_desktop_timer(self):
        upload=Mock()
        win=self.make(on_image=upload,on_vr_tick=lambda root:None)
        try:
            win.panel.draw=Mock(side_effect=AssertionError('VR draw on desktop refresh'))
            win.refresh()
            self.assertEqual(upload.call_count,0)
            self.assertEqual(win.vr_timer.interval(),1000)
            win.set_vr_active(True)
            self.assertEqual(win.vr_timer.interval(),11)
            win.set_vr_active(False)
            self.assertEqual(win.vr_timer.interval(),1000)
        finally:
            win.close()

    def test_snapped_sizes_fit_without_horizontal_overflow(self):
        win=self.make(19)
        try:
            for w,h in ((640,480),(683,520),(760,600),(900,580),(1920,1040)):
                win.resize(w,h)
                for _ in range(3):
                    self.app.processEvents()
                    win.refresh()
                self.assertEqual(win.width(),w)
                self.assertEqual(win.height(),h)
                self.assertEqual(win.scroll.horizontalScrollBar().maximum(),0)
                for button in win.buttons.values():
                    self.assertGreaterEqual(button.width(),button.minimumSizeHint().width())
            self.assertTrue(win.action_columns)
            self.assertGreater(win.actions.y(),win.scroll.y()+win.scroll.height())
        finally:
            win.close()

    def test_tile_list_switch_preserves_values_and_saves_preference(self):
        win=self.make(8)
        try:
            self.assertTrue(all(card.tiles for card in win.cards.values()))
            original={key:(card.name.text(),card.temp.text(),card.battery.text(),card.state.text())
                      for key,card in win.cards.items()}
            win.layout_buttons['list'].click()
            self.app.processEvents()
            self.assertEqual(win.panel.cfg['desktop_layout'],'list')
            self.assertTrue(all(not card.tiles for card in win.cards.values()))
            for key,card in win.cards.items():
                self.assertEqual((card.name.text(),card.temp.text(),card.battery.text(),card.state.text()),original[key])
            win.layout_buttons['tiles'].click()
            self.app.processEvents()
            self.assertTrue(all(card.tiles for card in win.cards.values()))
            self.assertEqual(win.panel.cfg['desktop_layout'],'tiles')
            self.assertEqual(win.panel.cfg.saved,2)
            win.panel.client.trackers[0].battery=3
            win.refresh()
            self.assertEqual(next(iter(win.cards.values())).battery.text(),'3 %')
        finally:
            win.close()

    def test_layout_save_failure_keeps_previous_view(self):
        win=self.make()
        try:
            original=dict(win.cards)
            win.panel.cfg.save=Mock(side_effect=OSError('read only'))
            win.layout_buttons['list'].click()
            self.assertEqual(win.tracker_layout,'tiles')
            self.assertEqual(win.panel.cfg['desktop_layout'],'tiles')
            self.assertTrue(win.layout_buttons['tiles'].isChecked())
            self.assertEqual(win.cards,original)
        finally:
            win.close()

    def test_steamvr_background_keeps_its_shade_when_resized(self):
        from slimewrist.desktop_surface import GradientFrame
        from slimewrist.panel import Canvas,_background
        surface=GradientFrame()
        try:
            surface.resize(800,720)
            surface.show()
            self.app.processEvents()
            first=surface.grab().toImage()
            points=((100,60),(100,300),(100,600))
            shades=[first.pixelColor(x,y).getRgb() for x,y in points]
            self.assertNotEqual(shades[0],shades[-1])
            self.assertLess(max(abs(a-b) for a,b in zip(shades[0][:3],shades[-1][:3])),20)
            surface.resize(1200,1000)
            surface.move(50,50)
            self.app.processEvents()
            second=surface.grab().toImage()
            self.assertEqual(shades,[second.pixelColor(x,y).getRgb() for x,y in points])
            short,tall=Canvas(600,700),Canvas(600,1000)
            _background(short)
            _background(tall)
            for x,y in points:
                self.assertEqual(short.img.getpixel((x*2,y*2)),tall.img.getpixel((x*2,y*2)))
        finally:
            surface.close()

    def test_moving_repainting_keeps_the_composited_background_cached(self):
        from slimewrist import desktop_backdrop as b
        bg=b.Backdrop({})
        try:
            bg.resize(800,600)
            bg.show()
            self.app.processEvents()
            bg.grab()
            original=bg._frame.cacheKey()
            with patch.object(b,'paint_glow',wraps=b.paint_glow) as glow:
                for i in range(5):
                    bg.move(i*10,i*5)
                    bg.update()
                    self.app.processEvents()
                    bg.grab()
                self.assertEqual(glow.call_count,0)
                self.assertEqual(bg._frame.cacheKey(),original)
        finally:
            bg.close()

    def test_resize_reflows_existing_cards_without_waiting_for_data_refresh(self):
        win=self.make(8)
        try:
            original=dict(win.cards)
            with patch.object(win,'refresh',side_effect=AssertionError('No data refresh on resize')):
                for width,columns in ((1920,4),(900,3),(1920,4)):
                    win.resize(width,900)
                    self.app.processEvents()
                    self.assertEqual(win.cards_key[0],columns)
                    self.assertTrue(all(win.cards[key] is card for key,card in original.items()))
        finally:
            win.close()
