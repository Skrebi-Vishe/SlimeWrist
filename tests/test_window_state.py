"""The PC window opens where it was closed, or centred when that place is gone."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QWidget
except ImportError:  # the logic needs real Qt screens
    QApplication = None


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestWindowState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from slimewrist.pc import window_state

        cls.ws = window_state

    def window(self):
        w = QWidget()
        w.setMinimumSize(100, 100)
        return w

    def area(self):
        return self.app.primaryScreen().availableGeometry()

    def test_same_place_and_size(self):
        a = self.area()
        w = self.window()
        data = {"x": a.x() + 10, "y": a.y() + 20, "w": 300, "h": 200, "maximized": False, "scale": 100}
        maximized = self.ws.place(w, data, 100)
        self.assertFalse(maximized)
        self.assertEqual((w.x(), w.y(), w.width(), w.height()), (a.x() + 10, a.y() + 20, 300, 200))

    def test_maximized_is_remembered(self):
        a = self.area()
        data = {"x": a.x(), "y": a.y(), "w": 700, "h": 500, "maximized": True, "scale": 100}
        self.assertTrue(self.ws.place(self.window(), data, 100))

    def test_lost_monitor_opens_centred(self):
        w = self.window()
        data = {"x": 99999, "y": 99999, "w": 700, "h": 500, "maximized": True, "scale": 100}
        self.assertFalse(self.ws.place(w, data, 100))
        self.assertTrue(self.area().contains(w.geometry().center()))

    def test_bad_or_missing_data_opens_centred(self):
        for data in (None, {}, {"x": "a"}, {"x": 0, "y": 0, "w": 5, "h": 5}):
            w = self.window()
            self.assertFalse(self.ws.place(w, data, 100))
            self.assertTrue(self.area().contains(w.geometry().center()))

    def test_scale_change_keeps_the_physical_place(self):
        a = self.area()
        w = self.window()
        data = {"x": a.x() + 40, "y": a.y() + 40, "w": 200, "h": 120, "scale": 100}
        self.ws.place(w, data, 80)  # smaller scale: more logical pixels for the same spot
        self.assertEqual(
            (w.x(), w.y(), w.width()), (round((a.x() + 40) * 1.25), round((a.y() + 40) * 1.25), 250)
        )

    def test_too_big_window_is_trimmed_to_the_monitor(self):
        a = self.area()
        w = self.window()
        data = {"x": a.x(), "y": a.y(), "w": a.width() + 500, "h": a.height() + 500, "scale": 100}
        self.ws.place(w, data, 100)
        self.assertTrue(w.width() <= a.width() and w.height() <= a.height())


if __name__ == "__main__":
    unittest.main()
