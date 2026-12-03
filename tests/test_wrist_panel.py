"""Main page of the wrist panel: layout, hit regions and view state."""

import os
import sys
import unittest
from types import SimpleNamespace as N

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slimewrist import solarxr as S  # noqa: E402
from slimewrist import wrist_panel  # noqa: E402

B = S.BodyPart


def row(name, part, state, color, temp="30.0", battery=80, ready=False):
    return N(
        name=name,
        state=state,
        color=color,
        temp_txt=temp,
        ready=ready,
        online_min=10,
        observed_seconds=600,
        thermal_phase="initial",
        history=(),
        t=N(battery=battery, body_part=part),
    )


ROWS = [
    row("Грудь", B.CHEST, "Готов", "green", ready=True),
    row("Левое бедро", B.LEFT_UPPER_LEG, "Прогрев", "amber"),
    row("Правая голень", B.RIGHT_LOWER_LEG, "Готов", "green", battery=16, ready=True),
    row("Правая ступня", B.RIGHT_FOOT, "нет связи", "red", temp="", battery=None),
]


def ids(regions):
    return [bid for _, bid in regions]


class TestWristPanel(unittest.TestCase):
    def test_collapsed_has_pillars_card_and_actions(self):
        img, regions = wrist_panel.render(ROWS, [], True, False, None, {}, ui={"picked": 1}, now=0)
        found = ids(regions)
        self.assertEqual(img.width, 700)
        self.assertEqual(
            [b for b in found if b.startswith("pick:")], ["pick:0", "pick:1", "pick:2", "pick:3"]
        )
        for bid in ("expand", "alert", "full", "yaw", "mount", "feet", "pause", "lock", "settings"):
            self.assertIn(bid, found)

    def test_expanded_is_taller_and_keeps_picks(self):
        rows = ROWS * 2  # eight trackers: two lines in the grid
        small, _ = wrist_panel.render(rows, [], True, False, None, {}, ui={}, now=0)
        big, regions = wrist_panel.render(rows, [], True, False, None, {}, ui={"open": True}, now=0)
        self.assertGreater(big.height, small.height)
        self.assertEqual(sum(b.startswith("pick:") for b in ids(regions)), 8)

    def test_always_expanded_hides_the_arrow(self):
        _, regions = wrist_panel.render(ROWS, [], True, False, None, {"vr_panel": "expanded"}, ui={}, now=0)
        self.assertNotIn("expand", ids(regions))

    def test_alerts_are_grouped_by_kind(self):
        alerts = wrist_panel.collect_alerts(ROWS, [], 25)
        self.assertEqual([a[0] for a in alerts], ["bad", "warn"])
        self.assertIn("Правая ступня", alerts[0][1])

    def test_lock_leaves_only_the_lock(self):
        _, regions = wrist_panel.render(ROWS, [], True, False, None, {}, ui={}, now=0, locked=True)
        self.assertEqual(ids(regions), ["lock"])

    def test_empty_states(self):
        for connected in (False, True):
            _, regions = wrist_panel.render([], [], connected, False, None, {}, ui={}, now=0)
            self.assertNotIn("expand", ids(regions))
            self.assertNotIn("full", ids(regions))


class TestTypedSettings(unittest.TestCase):
    """Numbers typed into the PC window's steppers, in the units the window shows."""

    def test_units_words_and_limits(self):
        from slimewrist.settings_page import typed

        self.assertEqual(typed("width_m", "15 см"), 0.15)
        self.assertEqual(typed("width_m", "99"), 0.20)  # clamped to the largest panel
        self.assertEqual(typed("shift_cm", "3 к локтю"), -3)
        self.assertEqual(typed("ray_pitch", "10° вниз"), -10)
        self.assertEqual(typed("low_battery", "12,6 %"), 13)
        self.assertIsNone(typed("tilt_deg", "много"))


if __name__ == "__main__":
    unittest.main()
