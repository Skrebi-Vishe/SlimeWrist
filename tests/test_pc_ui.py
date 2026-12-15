"""The PC window's controls do what they show: clicks switch sections, typed numbers are saved.

These press real Qt widgets (offscreen). They catch the kind of mistake a picture cannot:
a button that looks right but does nothing.
"""

import os
import sys
import types
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

try:
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QLineEdit
except ImportError:  # needs real Qt
    QApplication = None


class FakeCfg:
    def __init__(self, **data):
        from slimewrist.config import DEFAULTS

        self.data = dict(DEFAULTS, **data)
        self.saved = 0

    def get(self, key, default=None):
        return self.data.get(key, default)

    def save(self):
        self.saved += 1


def fake_window(cfg):
    w = types.SimpleNamespace()
    w.panel = types.SimpleNamespace(cfg=cfg)
    w.link = "ok"
    w.overview = types.SimpleNamespace(looks=[])
    w.changes = 0

    def changed():
        w.changes += 1

    w.config_changed = changed
    return w


def click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(10, 10))


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestSettingsPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def page(self, w=1440, h=900, **cfg):
        from slimewrist.pc.common import Size
        from slimewrist.pc.settings import SettingsPage

        window = fake_window(FakeCfg(**cfg))
        page = SettingsPage(window)
        page.resize(w - 240, h - 48)
        page.apply_size(Size(w, h))
        page.show()
        QTest.qWaitForWindowExposed(page)
        QApplication.processEvents()  # lay out before clicking: a 0-px button takes no click
        self.addCleanup(page.close)
        return page, window

    def test_section_list_scrolls_to_every_section(self):
        page, _ = self.page(1920, 700)
        self.assertFalse(page.nav.isHidden())
        bar = page.scroll.verticalScrollBar()
        for n in (2, 1, 3, 0, 4, 5, 6):
            click(page.sections[n])
            self.assertEqual(page.tab, n)
            self.assertEqual([b.on for b in page.sections], [i == n for i in range(7)])
            # the card is at the top of the view, or the scroll is at its end
            self.assertEqual(bar.value(), min(page.cards[n].y(), bar.maximum()))

    def test_each_group_is_its_own_page(self):
        page, _ = self.page(1920, 700)
        shown = lambda: [not c.isHidden() for c in page.cards]  # noqa: E731
        self.assertEqual(shown(), [True, True, False, False, False, False, False])  # «VR-панель»
        click(page.sections[2])
        self.assertEqual(shown(), [False, False, True, True, False, False, False])  # «Это приложение»
        self.assertEqual(page.scroll.verticalScrollBar().value(), 0)  # its first card at the top
        click(page.sections[5])
        self.assertEqual(shown(), [False, False, False, False, True, True, True])  # 2.0: «SteamVR · 2.0»
        click(page.sections[1])
        self.assertEqual(shown(), [True, True, False, False, False, False, False])

    def test_version_row_updates_after_later(self):
        from slimewrist.updater import Release, Updater

        page, window = self.page(1920, 900)
        window.updater = Updater(log=lambda *_: None)
        window.updater.release = Release({"tag_name": "v9.9.9"})
        window.updater.state = "available"
        window._update_later = True  # «Позже» on the corner notice
        clicked = []
        window._update_clicked = lambda: clicked.append(True)
        click(page.sections[2])
        page.update_version()
        QApplication.processEvents()
        self.assertEqual(page.version_btn.kind, "primary")  # «Обновить», the main action
        self.assertIn("9.9.9", page.version_sub.text())
        self.assertFalse(page.version_sub.isHidden())  # the line is shown, not just filled
        click(page.version_btn)
        self.assertEqual(clicked, [True])
        window.updater.state = "latest"
        page.update_version()
        self.assertIn("последняя", page.version_sub.text())

    def test_language_is_saved_and_offers_a_restart(self):
        page, window = self.page(1920, 900, lang="ru")
        restarts = []
        window.restart_app = lambda: restarts.append(True)
        picker, menu, restart = page.lang_parts
        self.assertTrue(restart.isHidden())  # the running language: nothing to restart
        names = [a.text() for a in menu.actions() if not a.isSeparator()]
        self.assertEqual(len(names), 11)  # «as Windows» and ten languages
        german = next(a for a in menu.actions() if a.text() == "Deutsch")
        german.trigger()
        self.assertEqual(window.panel.cfg.data["lang"], "de")
        self.assertEqual(picker.text(), "Deutsch")
        self.assertFalse(restart.isHidden())
        click(restart)
        self.assertEqual(restarts, [True])

    def test_scrolling_marks_the_section_in_view(self):
        page, _ = self.page(1920, 700)
        bar = page.scroll.verticalScrollBar()
        bar.setValue(page.cards[1].y() + 10)
        self.assertEqual(page.tab, 1)
        bar.setValue(0)
        self.assertEqual(page.tab, 0)

    def test_narrow_window_hides_the_list(self):
        page, _ = self.page(900, 700)
        self.assertTrue(page.nav.isHidden())

    def test_typed_number_is_saved_in_its_units(self):
        page, window = self.page()
        size = page.fields["width_m"]
        self.assertIsInstance(size, QLineEdit)
        size.setText("18")
        size.editingFinished.emit()
        self.assertEqual(window.panel.cfg.data["width_m"], 0.18)
        self.assertEqual(size.text(), "18 см")
        size.setText("ерунда")
        size.editingFinished.emit()
        self.assertEqual(window.panel.cfg.data["width_m"], 0.18)  # nonsense keeps the old value
        self.assertEqual(size.text(), "18 см")

    def test_plus_button_steps_the_value(self):
        from PySide6.QtWidgets import QPushButton

        page, window = self.page(width_m=0.12)
        plus = next(b for b in page.findChildren(QPushButton) if b.accessibleName() == "Больше")
        click(plus)
        self.assertEqual(window.panel.cfg.data["width_m"], 0.13)

    def test_segment_choice_is_saved_by_mouse_and_keys(self):
        from slimewrist.pc.style import Segments

        page, window = self.page(hand="left")
        hand = next(g for g in page.findChildren(Segments) if [k for k, _ in g.options] == ["left", "right"])
        box = hand._boxes()[1]
        QTest.mouseClick(
            hand, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, box.center().toPoint()
        )
        self.assertEqual(window.panel.cfg.data["hand"], "right")
        self.assertGreater(window.changes, 0)
        QTest.keyClick(hand, Qt.Key.Key_Left)  # the keyboard reaches it too
        self.assertEqual(window.panel.cfg.data["hand"], "left")


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestFocusRing(unittest.TestCase):
    """The focus ring shows for the keyboard only, never after a mouse click."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_click_no_ring_tab_ring(self):
        from PySide6.QtWidgets import QWidget

        from slimewrist.pc.style import Button

        host = QWidget()
        b = Button("Пауза")
        b.setParent(host)
        host.show()
        self.addCleanup(host.close)
        b.setFocus(Qt.FocusReason.MouseFocusReason)
        self.assertFalse(b.key_ring())
        b.clearFocus()
        b.setFocus(Qt.FocusReason.TabFocusReason)
        self.assertEqual(b.key_ring(), b.hasFocus())


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestHelpPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def page(self):
        from slimewrist.pc.help import HelpPage

        page = HelpPage()
        page.resize(1600, 700)
        page.show()
        QTest.qWaitForWindowExposed(page)
        QApplication.processEvents()
        self.addCleanup(page.close)
        return page

    def test_topic_list_scrolls_to_the_topic(self):
        page = self.page()
        bar = page.scroll.verticalScrollBar()
        for n in (4, 1, len(page.cards) - 1, 0):
            click(page.topics[n])
            self.assertEqual(page.topic, n)
            self.assertEqual(bar.value(), min(page.cards[n].y(), bar.maximum()))

    def test_search_shows_only_matching_topics(self):
        page = self.page()
        page.search.setText("драйвер CH340")
        shown = [t for c, t in zip(page.cards, page.order, strict=True) if not c.isHidden()]
        self.assertEqual(shown, ["Подключение"])
        self.assertEqual([b.title for b in page.topics if not b.isHidden()], ["Подключение"])
        page.search.setText("ничего такого нет")
        self.assertFalse(page.empty.isHidden())
        page.search.setText("")
        # back to the open group's own page
        from slimewrist.pc.help import GROUPS

        shown = [t for c, t in zip(page.cards, page.order, strict=True) if not c.isHidden()]
        self.assertEqual(shown, list(GROUPS[0][1]))

    def test_each_group_is_its_own_page(self):
        from slimewrist.pc.help import GROUPS

        page = self.page()
        shown = lambda: [t for c, t in zip(page.cards, page.order, strict=True) if not c.isHidden()]  # noqa: E731
        for _name, titles in (GROUPS[2], GROUPS[1], GROUPS[0]):
            click(page.topics[page.order.index(titles[0])])
            self.assertEqual(shown(), list(titles))
            self.assertEqual(page.scroll.verticalScrollBar().value(), 0)


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestRail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_rail_is_narrow_and_its_pages_click(self):
        from slimewrist.pc.shell import Sidebar

        bar = Sidebar()
        bar.set_compact(False)  # the window asks for both; the rail stays narrow
        bar.resize(88, 700)
        bar.show()
        QTest.qWaitForWindowExposed(bar)
        QApplication.processEvents()
        self.addCleanup(bar.close)
        self.assertEqual(bar.width(), 88)
        got = []
        bar.navigate.connect(got.append)
        click(bar.items["help"])
        self.assertEqual(got, ["help"])


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestTiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_tiles_are_square_at_any_width(self):
        from slimewrist.pc.common import Size
        from slimewrist.pc.trackers import TrackerGrid

        grid = TrackerGrid(lambda _i: None)
        look = types.SimpleNamespace(name="Грудь", state="Готов")
        for width in (500, 900, 1300, 1700):
            grid.resize(width, 400)
            grid.set_looks([look] * 8, 0, "tiles", Size(1920, 1040), 400)
            for box in grid._boxes():
                self.assertAlmostEqual(box.width(), box.height())
                self.assertGreaterEqual(box.width(), grid.TILE - 0.5 if width >= grid.TILE else 0)
                self.assertLessEqual(box.right(), width + 0.5)


class TestSamePanels(unittest.TestCase):
    def test_settings_and_help_panels_are_one_width(self):
        try:
            from slimewrist.pc.help import HelpPage
            from slimewrist.pc.settings import SettingsPage
        except ImportError:
            self.skipTest("needs PySide6")
        self.assertEqual(SettingsPage.NAV_W, HelpPage.NAV_W)

    def test_pages_start_at_the_overview_edge(self):
        """«Обзор», «Настройки» and «Справка» begin at one left edge: no jump between pages."""
        try:
            from slimewrist.pc.help import HelpPage
            from slimewrist.pc.settings import SettingsPage
            from slimewrist.pc.style import S
        except ImportError:
            self.skipTest("needs PySide6")
        QApplication.instance() or QApplication([])
        settings = SettingsPage(fake_window(FakeCfg()))
        help_page = HelpPage()
        for page in (settings, help_page):
            self.assertEqual(page.layout().contentsMargins().left(), S)


class TestSharedTexts(unittest.TestCase):
    """The PC window and the VR panel take every setting's texts from one place."""

    def test_vr_rows_come_from_the_spec(self):
        from slimewrist.settings_page import rows_for
        from slimewrist.settings_spec import SPEC

        for _tab, rows in rows_for({"show_mode": "wrist"}):
            for _kind, key, title, _sub, _opts in rows:
                if key in SPEC:
                    self.assertEqual(title, SPEC[key].get("vr_title", SPEC[key]["title"]))


class TestNotices(unittest.TestCase):
    """Problems are named in one notice per kind; no notices leave no gap."""

    def test_names_are_joined_per_kind(self):
        try:
            from slimewrist.pc.overview import notice_alerts
        except ImportError:
            self.skipTest("needs PySide6")
        lk = types.SimpleNamespace
        looks = [
            lk(name="Грудь", kind="off", low_bat=False, bat=None),
            lk(name="Бедро", kind="off", low_bat=False, bat=None),
            lk(name="Кисть", kind="ok", low_bat=True, bat=9),
        ]
        out = notice_alerts(looks)
        self.assertEqual([a[1] for a in out], ["off", "warn"])
        self.assertEqual(out[0][2], "Не на связи: Грудь, Бедро")
        self.assertIn("Кисть 9 %", out[1][2])
        self.assertEqual(out[1][4], 2)  # click picks the tracker
        self.assertEqual(notice_alerts([lk(name="Грудь", kind="ok", low_bat=False, bat=80)]), [])

    @unittest.skipIf(QApplication is None, "needs PySide6")
    def test_close_hides_one_and_empty_hides_all(self):
        from slimewrist.pc.overview import Notices

        QApplication.instance() or QApplication([])
        closed = []
        box = Notices(closed.append, lambda i: None)
        box.resize(800, 200)
        box.show()
        self.addCleanup(box.close)
        box.show_messages(
            [("off:a", "bad", "Не на связи: a", "", True, 0), ("low:b", "warn", "b", "", True, 1)]
        )
        QApplication.processEvents()
        self.assertTrue(box.isVisible())
        self.assertEqual(sum(n.isVisible() for n in box.items), 2)
        self.assertEqual(box.lay.spacing(), 6)
        self.assertLessEqual(box.width(), 560)
        n = box.items[0]
        self.assertGreaterEqual(n.text.width(), n.text.sizeHint().width())  # the text is not cut
        box.items[0].close_btn.click()
        self.assertEqual(closed, ["off:a"])
        box.show_messages([])
        self.assertFalse(box.isVisible())


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestUpdateInRail(unittest.TestCase):
    """«Позже» hides the notice; the rail then keeps «Обновить», which starts the update."""

    def test_later_then_rail_starts_update(self):
        from slimewrist.pc.shell import Sidebar

        QApplication.instance() or QApplication([])
        bar = Sidebar()
        bar.resize(88, 700)
        bar.show()
        self.addCleanup(bar.close)
        started = []
        bar.update_item.clicked.connect(lambda: started.append(True))
        bar.update_item.show()
        QApplication.processEvents()
        bar.update_item.click()
        self.assertEqual(started, [True])
        self.assertFalse(bar.update_item.isCheckable())  # an action, not a page


@unittest.skipIf(QApplication is None, "needs PySide6")
class TestNoRingAfterClick(unittest.TestCase):
    """Hiding a clicked button must not move a keyboard ring to the next control."""

    def test_drop_focus(self):
        from PySide6.QtWidgets import QHBoxLayout, QWidget

        from slimewrist.pc.common import drop_focus
        from slimewrist.pc.style import Button

        QApplication.instance() or QApplication([])
        win = QWidget()
        lay = QHBoxLayout(win)
        box = QWidget()
        inner = QHBoxLayout(box)
        a = Button("Позже")
        inner.addWidget(a)
        b = Button("Дальше")
        lay.addWidget(box)
        lay.addWidget(b)
        win.show()
        self.addCleanup(win.close)
        QTest.qWaitForWindowExposed(win)
        a.setFocus(Qt.FocusReason.MouseFocusReason)
        drop_focus(box)
        box.hide()
        QApplication.processEvents()
        self.assertFalse(b.hasFocus())
        self.assertFalse(b.key_ring())


class TestSizeTiers(unittest.TestCase):
    """Two steps only, and no flicker back and forth near a step."""

    def test_steps_and_slack(self):
        try:
            from slimewrist.pc.overview import size_tier
        except ImportError:
            self.skipTest("needs PySide6")
        self.assertEqual(size_tier(1440), 0)
        self.assertEqual(size_tier(1099, 0), 1)
        self.assertEqual(size_tier(1110, 1), 1)  # growing: stays until 1100 + slack
        self.assertEqual(size_tier(1130, 1), 0)
        self.assertEqual(size_tier(859, 1), 2)
        self.assertEqual(size_tier(870, 2), 2)
        self.assertEqual(size_tier(900, 2), 1)
        self.assertEqual(size_tier(640, 0), 2)  # a jump straight down


class TestTraySetting(unittest.TestCase):
    """«Сворачивать в трей» is on by default and can be switched in «Окно на ПК»."""

    def test_on_by_default_and_in_settings(self):
        from slimewrist.config import BOOLS, DEFAULTS

        self.assertIs(DEFAULTS["tray"], True)
        self.assertIn("tray", BOOLS)
        try:
            from slimewrist.pc.settings import settings_rows
        except ImportError:
            self.skipTest("needs PySide6")
        keys = [row[1] for row in settings_rows(FakeCfg(), 2)]
        self.assertIn("tray", keys)


if __name__ == "__main__":
    unittest.main()
