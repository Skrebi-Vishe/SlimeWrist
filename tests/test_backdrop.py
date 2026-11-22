"""Resizing must reveal stationary art, not scale or reshuffle it."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from slimewrist.desktop_backdrop import Backdrop, render, PATTERNS, paint_glow
from slimewrist.desktop_style import load_fonts

class TestBackdrop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        cls.family = load_fonts()[0]

    def test_all_patterns_keep_the_same_visible_coordinates(self):
        for name, _ in PATTERNS:
            with self.subTest(pattern=name):
                opts = {'pattern':name}
                small = render(700, 500, opts, self.family).toImage().copy(0, 0, 600, 400)
                large = render(1200, 900, opts, self.family).toImage().copy(0, 0, 600, 400)
                self.assertEqual(small, large)

    def test_normal_resize_reuses_cache_and_pixels(self):
        bg = Backdrop({'glow':'off'}, self.family)
        try:
            bg.resize(800, 600)
            bg.show()
            self.app.processEvents()
            original = bg.grab().toImage().copy(0, 0, 600, 400)
            cache = bg._pm.cacheKey()
            for w, h in ((1200, 800), (1800, 1000), (900, 650)):
                bg.resize(w, h)
                self.app.processEvents()
                self.assertEqual(cache, bg._pm.cacheKey())
                self.assertEqual(original, bg.grab().toImage().copy(0, 0, 600, 400))
        finally:
            bg.close()

    def test_extending_canvas_preserves_old_pixels(self):
        bg = Backdrop({'glow':'off'}, self.family)
        try:
            bg.resize(800, 600)
            bg.show()
            self.app.processEvents()
            original = bg.grab().toImage().copy(0, 0, 600, 400)
            cache = bg._pm.cacheKey()
            bg.resize(bg._cache_size[0] + 200, bg._cache_size[1] + 200)
            self.app.processEvents()
            self.assertNotEqual(cache, bg._pm.cacheKey())
            self.assertEqual(original, bg.grab().toImage().copy(0, 0, 600, 400))
        finally:
            bg.close()

    def test_high_dpi_preserves_pattern_and_logical_scale(self):
        for dpr in (1.25, 1.5, 2.0):
            with self.subTest(dpr=dpr):
                a = render(700, 500, {}, self.family, dpr)
                b = render(1200, 900, {}, self.family, dpr)
                self.assertEqual(a.devicePixelRatio(), dpr)
                self.assertEqual(a.toImage().copy(0, 0, int(600*dpr), int(400*dpr)),
                                 b.toImage().copy(0, 0, int(600*dpr), int(400*dpr)))

    def test_light_remains_visible_at_small_and_large_sizes(self):
        for w, h in ((684, 542), (864, 702), (1704, 1002), (3600, 2000)):
            with self.subTest(size=(w, h)):
                pm = QPixmap(w, h)
                pm.fill(Qt.GlobalColor.transparent)
                painter = QPainter(pm)
                paint_glow(painter, w, h, {})
                painter.end()
                image = pm.toImage()
                # The upper-right region must be lit, even in the compact window.
                self.assertGreaterEqual(image.pixelColor(w - 64, 64).alpha(), 24)
                self.assertGreaterEqual(image.pixelColor(round(w * .88), 64).alpha(), 32)
                self.assertLessEqual(image.pixelColor(round(w * .88), 64).alpha(), 44)
                self.assertLess(image.pixelColor(0, h-1).alpha(), 10)

    def test_disabled_light_is_fully_transparent(self):
        for opts in ({'glow':'off'}, {'pattern':'plain'}):
            pm = QPixmap(900, 580)
            pm.fill(Qt.GlobalColor.transparent)
            original = pm.toImage()
            painter = QPainter(pm)
            paint_glow(painter, 900, 580, opts)
            painter.end()
            self.assertEqual(original, pm.toImage())

    def test_no_delayed_jump_after_resizing(self):
        from PySide6.QtTest import QTest
        bg = Backdrop({}, self.family)
        try:
            bg.resize(900, 580)
            bg.show()
            self.app.processEvents()
            cache = bg._pm.cacheKey()
            for w, h in ((1400, 900), (700, 500)):
                bg.resize(w, h)
                self.app.processEvents()
                immediate = bg.grab().toImage()
                QTest.qWait(170)
                self.assertEqual(immediate, bg.grab().toImage())
                self.assertEqual(cache, bg._pm.cacheKey())
        finally:
            bg.close()
