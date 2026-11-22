"""Settings rhythm, field text alignment and toggle-save feedback."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import unittest
from unittest.mock import Mock
from PySide6.QtCore import Qt
from slimewrist.desktop_style import SafeCombo,SafeSpin,stylesheet
import test_regressions as regressions

class TestSettingsGrid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        regressions.TestDesktop.setUpClass()
        cls.app=regressions.TestDesktop.app

    def test_rows_share_one_grid_in_all_sections_and_window_sizes(self):
        win,_=regressions.TestDesktop().create_window(8)
        try:
            win.open_settings()
            page=win.settings_dialog
            for width,height in ((640,480),(900,600),(1080,740),(1920,1080)):
                win.resize(width,height)
                for tab in range(page.tabs.count()):
                    page.tabs.setCurrentIndex(tab)
                    for _ in range(3):self.app.processEvents()
                    viewport=page.tabs.widget(tab).viewport()
                    fields=[(key,slot) for key,slot in page.field_slots.items() if slot.isVisibleTo(page)]
                    self.assertTrue(fields)
                    positions=set()
                    heights=set()
                    row_heights={False:set(),True:set()}
                    for key,slot in fields:
                        row=page.setting_rows[key]
                        grid=row.layout()
                        title=grid.itemAtPosition(0,0).widget()
                        self.assertEqual(title.geometry().center().y(),slot.geometry().center().y())
                        self.assertEqual(slot.width(),fields[0][1].width())
                        self.assertEqual(slot.height(),fields[0][1].height())
                        self.assertEqual(slot.geometry().center().y(),row.rect().center().y())
                        self.assertLessEqual(row.height(),64)
                        row_heights[bool(row.property("hasHint"))].add(row.height())
                        position=slot.mapTo(viewport,slot.rect().topLeft())
                        positions.add(position.x())
                        heights.add(slot.height())
                        self.assertGreaterEqual(position.x(),0)
                        self.assertLessEqual(position.x()+slot.width(),viewport.width())
                    self.assertEqual(len(positions),1)
                    self.assertEqual(len(heights),1)
                    self.assertTrue(all(len(values)<=1 for values in row_heights.values()))
        finally:
            win.close()

    def test_form_fills_window_and_controls_follow_its_right_edge(self):
        win,_=regressions.TestDesktop().create_window(8)
        try:
            win.open_settings()
            page=win.settings_dialog
            for tab in range(page.tabs.count()):
                page.tabs.setCurrentIndex(tab)
                results=[]
                for width in (1080,1920,1440,1080):
                    win.resize(width,900)
                    for _ in range(3):self.app.processEvents()
                    scroll=page.tabs.widget(tab)
                    viewport=scroll.viewport()
                    keys=[key for key,slot in page.field_slots.items() if slot.isVisibleTo(page)]
                    key=keys[0]
                    row=page.setting_rows[key]
                    slot=page.field_slots[key]
                    self.assertLessEqual(abs(row.width()-viewport.width()),1)
                    self.assertEqual(row.width()-(slot.x()+slot.width()),16)
                    self.assertLessEqual(page.width()-page.tabs.geometry().right(),25)
                    self.assertEqual(scroll.horizontalScrollBar().maximum(),0)
                    position=slot.mapTo(page,slot.rect().topLeft())
                    results.append((width,position.x(),slot.width()))
                self.assertEqual(results[1][1]-results[0][1],1920-1080)
                self.assertEqual({r[2] for r in results},{240})
                self.assertEqual(results[0],results[-1])
        finally:
            win.close()

    def test_number_and_combo_text_start_at_the_same_pixel(self):
        combo,spin=SafeCombo(),SafeSpin()
        combo.addItem("123");spin.setRange(0,999);spin.setValue(123)
        controls=(combo,spin)
        try:
            bounds=[]
            for control in controls:
                control.setStyleSheet(stylesheet())
                control.setFixedSize(240,36)
                control.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                control.show()
                self.app.processEvents()
                image=control.grab().toImage()
                scale=image.devicePixelRatio()
                pixels=[(x,y) for x in range(round(10*scale),round(180*scale)) for y in range(round(4*scale),round(32*scale))
                        if min(image.pixelColor(x,y).getRgb()[:3])>190]
                self.assertTrue(pixels)
                bounds.append((min(x for x,y in pixels),min(y for x,y in pixels),max(y for x,y in pixels)))
            self.assertEqual(bounds[0][0],bounds[1][0])
            # Fractional DPI can rasterize the same logical baseline one physical
            # pixel apart in QStyle's combo painter and QLineEdit's text engine.
            tolerance=0 if combo.devicePixelRatioF().is_integer() else 1
            self.assertLessEqual(abs(bounds[0][1]-bounds[1][1]),tolerance)
            self.assertEqual(bounds[0][2]-bounds[0][1],bounds[1][2]-bounds[1][1])
        finally:
            for control in controls:control.close()

    def test_toggle_value_reverts_when_saving_fails(self):
        win,_=regressions.TestDesktop().create_window()
        try:
            win.open_settings()
            page=win.settings_dialog
            page.tabs.setCurrentIndex(1)
            self.app.processEvents()
            original=page.controls["clock"].isChecked()
            original_text=page.toggle_labels["clock"].text()
            page.panel.cfg.save=Mock(side_effect=OSError("read only"))
            page.controls["clock"].click()
            self.assertEqual(page.controls["clock"].isChecked(),original)
            self.assertEqual(page.toggle_labels["clock"].text(),original_text)
            self.assertIn("Не удалось",page.error.text())
        finally:
            win.close()
