"""Demo data and the wrist panel's hit targets."""

import unittest
from unittest.mock import patch

from slimewrist.demo import DemoConfig, build_panel
from slimewrist.model import _chart_history
from slimewrist.wrist_panel import render


class TestDemo(unittest.TestCase):
    def test_demo_is_isolated_and_has_realistic_mixed_states(self):
        with (
            patch('builtins.open', side_effect=AssertionError('Demo must not open config')),
            patch('socket.socket', side_effect=AssertionError('Demo must not connect')),
        ):
            panel = build_panel()
            panel.cfg.data['width_m'] = 0.18
            panel.cfg.save()
            rows, _ = panel.model.build(panel.client.trackers)
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(row.ready for row in rows), 3)
        self.assertEqual({row.color for row in rows}, {'green', 'amber', 'blue', 'red'})
        self.assertEqual(DemoConfig()['width_m'], 0.12)

    def test_chart_uses_only_real_bounded_samples(self):
        raw = [(n, 30 + n / 1000) for n in range(331)]
        snapshot = _chart_history(raw)
        self.assertLessEqual(len(snapshot), 68)
        self.assertEqual(snapshot[-1], raw[-1])
        self.assertTrue(set(snapshot) <= set(raw))


class TestWristTargets(unittest.TestCase):
    def test_hit_targets_never_overlap_or_clip_with_many_trackers(self):
        panel = build_panel()
        rows, warnings = panel.model.build(panel.client.trackers)
        for count in (1, 8, 18):
            for ui in ({}, {'open': True}):
                image, regions = render((rows * 3)[:count], warnings, True, False, None, panel.cfg, ui=ui)
                for i, (box, bid) in enumerate(regions):
                    x0, y0, x1, y1 = box
                    self.assertTrue(0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height, bid)
                    for other, other_id in regions[i + 1 :]:
                        overlap = max(x0, other[0]) < min(x1, other[2]) and max(y0, other[1]) < min(
                            y1, other[3]
                        )
                        self.assertFalse(overlap, (bid, other_id))

    def test_reconnect_is_available_without_trackers(self):
        panel = build_panel()
        rows, warnings = panel.model.build([], now=0)
        _, regions = render(rows, warnings, False, False, None, panel.cfg, ui={})
        self.assertIn('reconnect', [bid for _, bid in regions])


if __name__ == '__main__':
    unittest.main()
