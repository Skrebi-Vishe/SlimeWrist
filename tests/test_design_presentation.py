import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from slimewrist.demo import build_panel,DemoConfig
from slimewrist.presentation import warmup_progress,trace_segments
from slimewrist.model import _chart_history
from slimewrist.panel import render


class TestDesignPresentation(unittest.TestCase):
    def test_demo_is_isolated_and_has_realistic_mixed_states(self):
        from unittest.mock import patch
        with patch('builtins.open',side_effect=AssertionError('Demo must not open config')), patch('socket.socket',side_effect=AssertionError('Demo must not connect')):
            panel=build_panel()
            panel.cfg.data['width_m']=.18
            panel.cfg.save()
            rows,_=panel.model.build(panel.client.trackers)
        self.assertEqual(len(rows),8)
        self.assertEqual(sum(row.ready for row in rows),3)
        self.assertEqual({row.color for row in rows},{'green','amber','blue','red'})
        self.assertEqual(DemoConfig()['width_m'],.12)

    def test_progress_does_not_claim_readiness_at_twenty_minutes(self):
        panel=build_panel()
        rows,_=panel.model.build(panel.client.trackers)
        warming=next(row for row in rows if row.color=='amber' and row.online_min>1)
        warming.observed_seconds=1800
        value,caption=warmup_progress(warming)
        self.assertEqual(value,1.)
        self.assertIn('стабильность',caption)
        self.assertFalse(warming.ready)
        for row in rows:
            if row.color in ('blue','red'):
                self.assertEqual(warmup_progress(row)[0],0.)

    def test_plot_uses_only_real_bounded_samples_and_preserves_gaps(self):
        raw=[(n,30+n/1000) for n in range(331)]
        snapshot=_chart_history(raw)
        self.assertLessEqual(len(snapshot),68)
        self.assertEqual(snapshot[-1],raw[-1])
        self.assertTrue(set(snapshot)<=set(raw))
        self.assertEqual(len(trace_segments([(0,30),(10,31),(40,32),(45,33)])),2)
        self.assertEqual(len(raw),331)

    def test_metrics_use_tabular_digits_and_progress_respects_reduced_motion(self):
        from PySide6.QtWidgets import QApplication,QLabel
        from PySide6.QtGui import QFont,QFontMetricsF
        from slimewrist.desktop_style import numeric_font
        from slimewrist.telemetry_ui import SmoothProgress
        from slimewrist.panel import font
        app=QApplication.instance() or QApplication([])
        widget=numeric_font(QLabel('123'))
        self.assertEqual(widget.font().featureValue(QFont.Tag('tnum')),1)
        metrics=QFontMetricsF(widget.font())
        widths=[metrics.horizontalAdvance(str(i)*4) for i in range(10)]
        self.assertLess(max(widths)-min(widths),.1,(widget.font().toString(),widths))
        widths=[font(21,'numeric').getlength(str(i)*4) for i in range(10)]
        self.assertLess(max(widths)-min(widths),.1)
        app.setProperty('reduceMotion',True)
        bar=SmoothProgress();bar.show();bar.show_fraction(.3);bar.show_fraction(.7)
        self.assertEqual(bar.value(),700)
        self.assertEqual(bar.animation.state(),bar.animation.State.Stopped)
        bar.close();widget.close();app.setProperty('reduceMotion',False)

    def test_vr_hit_targets_never_overlap_or_clip_with_many_trackers(self):
        from slimewrist.panel import render
        panel=build_panel();rows,warnings=panel.model.build(panel.client.trackers)
        for count in (1,8,18):
            image,regions=render((rows*3)[:count],warnings,True,False,None,panel.cfg)
            for i,(box,_bid) in enumerate(regions):
                x0,y0,x1,y1=box
                self.assertGreaterEqual(x1-x0,48);self.assertGreaterEqual(y1-y0,48)
                self.assertGreaterEqual(x0,0);self.assertGreaterEqual(y0,0)
                self.assertLessEqual(x1,image.width);self.assertLessEqual(y1,image.height)
                for other,_ in regions[i+1:]:
                    self.assertFalse(max(x0,other[0])<min(x1,other[2]) and max(y0,other[1])<min(y1,other[3]))

    def test_compact_vr_mode_reduces_panel_height_without_changing_hit_targets(self):
        panel=build_panel(); rows,warnings=panel.model.build(panel.client.trackers)
        normal, normal_regions=render(rows,warnings,True,False,None,panel.cfg)
        panel.cfg.data['vr_compact']=True
        compact, compact_regions=render(rows,warnings,True,False,None,panel.cfg)
        self.assertLess(compact.height, normal.height)
        self.assertEqual(len(compact_regions), len(normal_regions))
        for box,_ in compact_regions:
            self.assertGreaterEqual(box[2]-box[0], 48)
            self.assertGreaterEqual(box[3]-box[1], 48)

    def test_vr_reconnect_control_is_available_without_tracker_rows(self):
        panel=build_panel(); panel.client.trackers=[]
        rows,warnings=panel.model.build([], now=0)
        _,regions=render(rows,warnings,False,False,None,panel.cfg)
        self.assertIn('reconnect',[bid for _,bid in regions])

    def test_smallest_desktop_shows_one_complete_card_above_commands(self):
        from PySide6.QtWidgets import QApplication
        from slimewrist.desktop_qt import Window
        app=QApplication.instance() or QApplication([])
        window=Window(build_panel(),lambda:False)
        try:
            window.resize(640,480);window.show()
            for _ in range(3):app.processEvents();window.refresh()
            first=next(iter(window.cards.values()))
            bottom=first.mapTo(window.scroll.viewport(),first.rect().bottomRight())
            self.assertLess(bottom.y(),window.scroll.viewport().height())
            self.assertGreater(window.actions.y(),window.scroll.y()+window.scroll.height())
            self.assertTrue(all(button.height()>=44 for button in window.buttons.values()))
        finally:window.close();app.processEvents()

    def test_caption_buttons_are_contiguous_at_the_top_right_and_clock_fits(self):
        from PySide6.QtWidgets import QApplication
        from slimewrist.desktop_qt import Window
        from slimewrist.panel import CLOCK_SIZE,font,PAD,W
        app=QApplication.instance() or QApplication([])
        window=Window(build_panel(),lambda:False)
        try:
            window.show()
            for width in (640,1200,1920):
                window.resize(width,880)
                for _ in range(3):app.processEvents()
                group=window.caption_controls
                self.assertEqual(group.y(),0)
                self.assertEqual(group.geometry().right(),window.titlebar.width()-1)
                buttons=(window.btn_min,window.btn_max,window.btn_close)
                self.assertEqual([button.x() for button in buttons],[0,46,92])
                self.assertEqual([button.y() for button in buttons],[0,0,0])
                self.assertTrue(all(button.height()==32 for button in buttons))
            # Wide digits and full title must both fit before the lock target.
            size=font(CLOCK_SIZE,'numeric')
            clock_width=size.getlength('23:59')/2
            title_width=font(24,'semibold').getlength('SlimeWrist')/2
            self.assertGreaterEqual(CLOCK_SIZE,30)
            self.assertGreater(W-PAD-176-clock_width,PAD+48+title_width+16)
        finally:window.close();app.processEvents()
