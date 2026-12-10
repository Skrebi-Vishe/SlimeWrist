import os
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from slimewrist import notices
from slimewrist.notices import BATTERY, COOLDOWN, LINK, Notices


def row(name, battery=80, state="стабильно", phase="stable"):
    return SimpleNamespace(
        name=name, state=state, thermal_phase=phase, t=SimpleNamespace(battery=battery, body_part=None)
    )


class TestNotices(unittest.TestCase):
    def test_new_problem_is_announced_once(self):
        n = Notices()
        first = n.update([row("Грудь", 15)], 20, 0)
        self.assertEqual(first.kind, BATTERY)
        self.assertEqual(first.value, "15 %")
        self.assertIsNone(n.update([row("Грудь", 15)], 20, 1))

    def test_battery_near_threshold_does_not_repeat(self):
        n = Notices()
        n.update([row("Грудь", 20)], 20, 0)
        for t, level in enumerate((21, 20, 22, 19, 23), start=1):  # wobbles around the threshold
            self.assertIsNone(n.update([row("Грудь", level)], 20, t * 200))

    def test_simultaneous_problems_are_grouped(self):
        n = Notices()
        notice = n.update([row("Грудь", 10), row("Бедро Л", 12), row("Голень П", state="нет связи")], 20, 0)
        self.assertEqual(notice.kind, LINK)  # most important first
        self.assertIn("ещё 2", notice.detail)  # the others are not lost
        n2 = Notices()
        grouped = n2.update([row("Грудь", 10), row("Бедро Л", 12)], 20, 0)
        self.assertIn("Грудь", grouped.detail)
        self.assertIn("Бедро Л", grouped.detail)

    def test_flapping_link_waits_for_cooldown(self):
        n = Notices()
        lost = [row("Грудь", state="нет связи")]
        self.assertIsNotNone(n.update(lost, 20, 0))
        n.update([row("Грудь")], 20, 5)
        self.assertIsNone(n.update(lost, 20, 10))
        n.update([row("Грудь")], 20, 20)
        self.assertIsNotNone(n.update(lost, 20, 20 + COOLDOWN))

    def test_render_size(self):
        img = notices.render(notices.sample())
        self.assertEqual(img.size, (notices.IMAGE_W * 2, notices.IMAGE_H * 2))
        long = notices.Notice(BATTERY, "Очень длинное имя трекера " * 3, "деталь " * 20, (240, 193, 122, 255))
        self.assertEqual(notices.render(long).size, (notices.IMAGE_W * 2, notices.IMAGE_H * 2))


if __name__ == "__main__":
    unittest.main()
