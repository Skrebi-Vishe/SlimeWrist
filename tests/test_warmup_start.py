"""Cold start, tracker restarts and restoring the warm-up state.

The panel draws no conclusions about a power-on it did not see; a short network
dropout or closing SlimeWrist does not reset warm-up, while a real tracker
restart starts observation over.
"""

import tempfile
import unittest
from pathlib import Path

from test_all import FakeCfg, tracker

from slimewrist import solarxr as S
from slimewrist.model import COLD_C, MIN_WARMUP, REBOOT_GAP, Model

OFF = S.TrackerStatus.DISCONNECTED
T0 = 1_000_000.0


def build(model, now, *trackers, connected=True):
    return model.build(list(trackers), now=now, connected=connected)


def cold_warned(warns):
    return any('холодным' in text for _, text in warns)


class TestUnobservedStart(unittest.TestCase):
    def test_already_on_cold_tracker_gets_no_cold_start_conclusion(self):
        model = Model(FakeCfg())
        rows, warns = build(model, T0, tracker(1, temp=COLD_C - 3, updated=T0))
        self.assertFalse(cold_warned(warns))
        self.assertEqual(rows[0].state, 'холодный')
        rows, warns = build(model, T0 + 40, tracker(1, temp=COLD_C - 2, updated=T0 + 40))
        self.assertFalse(cold_warned(warns))
        self.assertNotEqual(rows[0].state, 'вкл. холодным')

    def test_already_on_tracker_gets_no_startup_countdown(self):
        model = Model(FakeCfg())
        rows, _ = build(model, T0, tracker(1, temp=None, updated=T0))
        self.assertEqual(rows[0].state, 'ждём температуру')
        rows, _ = build(model, T0 + 1, tracker(1, temp=25.0, updated=T0 + 1))
        self.assertNotIn('не трогать', rows[0].state)
        self.assertTrue(rows[0].state.startswith('греется'), rows[0].state)

    def test_tracker_in_first_list_after_connecting_is_not_observed(self):
        model = Model(FakeCfg())
        build(model, T0)  # connected, no data yet
        rows, warns = build(model, T0 + 1, tracker(1, temp=COLD_C - 3, updated=T0 + 1))
        self.assertFalse(cold_warned(warns))
        self.assertNotIn('не трогать', rows[0].state)

    def test_tracker_appearing_later_is_observed(self):
        model = Model(FakeCfg())
        build(model, T0, tracker(2, temp=30.0, updated=T0))
        rows, warns = build(
            model, T0 + 5, tracker(2, temp=30.0, updated=T0 + 5), tracker(1, temp=COLD_C - 3, updated=T0 + 5)
        )
        row = next(r for r in rows if r.t.key == (1, 0))
        self.assertIn('не трогать', row.state)
        self.assertTrue(cold_warned(warns))

    def test_late_first_temperature_is_not_used_as_start_temperature(self):
        model = Model(FakeCfg())
        build(model, T0 - 1, tracker(1, temp=None, status=OFF, updated=T0 - 1))
        build(model, T0, tracker(1, temp=None, updated=T0))
        rows, warns = build(model, T0 + 60, tracker(1, temp=COLD_C - 3, updated=T0 + 60))
        self.assertFalse(cold_warned(warns))
        self.assertEqual(rows[0].state, 'холодный')

    def test_new_tracker_in_first_list_after_server_reconnect_is_not_observed(self):
        model = Model(FakeCfg())
        build(model, T0, tracker(2, updated=T0))
        build(model, T0 + 5, tracker(2, status=OFF, updated=T0 + 5), connected=False)
        rows, warns = build(
            model, T0 + 60, tracker(2, updated=T0 + 60), tracker(1, temp=COLD_C - 3, updated=T0 + 60)
        )
        self.assertFalse(cold_warned(warns))


class TestRestart(unittest.TestCase):
    def setUp(self):
        self.model = Model(FakeCfg())
        build(self.model, T0 - 1, tracker(1, temp=None, status=OFF, updated=T0 - 1))

    def sample(self, now, temp=30.0, status=S.TrackerStatus.OK, connected=True):
        return build(self.model, now, tracker(1, temp=temp, status=status, updated=now), connected=connected)

    def test_short_network_drop_keeps_warmup(self):
        self.sample(T0, 30.0)
        first = self.model.warm[(1, 0)].first_seen
        self.sample(T0 + 100, status=OFF)
        rows, _ = self.sample(T0 + 100 + REBOOT_GAP - 5)
        self.assertEqual(self.model.warm[(1, 0)].first_seen, first)
        self.assertNotIn('не трогать', rows[0].state)

    def test_lost_connection_to_slimevr_keeps_warmup(self):
        self.sample(T0, 30.0)
        first = self.model.warm[(1, 0)].first_seen
        for k in range(0, 600, 10):
            self.sample(T0 + 100 + k, status=OFF, connected=False)
        rows, _ = self.sample(T0 + 720)
        self.assertEqual(self.model.warm[(1, 0)].first_seen, first)
        self.assertNotIn('не трогать', rows[0].state)

    def test_stale_feed_before_lost_connection_is_not_a_restart(self):
        self.sample(T0, 30.0)
        first = self.model.warm[(1, 0)].first_seen
        self.sample(T0 + 100, status=OFF)  # data stopped arriving
        self.sample(T0 + 112, status=OFF, connected=False)  # SlimeWrist reconnects
        rows, _ = self.sample(T0 + 140)
        self.assertEqual(self.model.warm[(1, 0)].first_seen, first)
        self.assertNotIn('не трогать', rows[0].state)

    def test_tracker_off_long_before_lost_connection_is_a_restart(self):
        self.sample(T0, 30.0)
        self.sample(T0 + 100, status=OFF)
        self.sample(T0 + 200, status=OFF, connected=False)
        rows, _ = self.sample(T0 + 210)
        self.assertIn('не трогать', rows[0].state)

    def test_real_restart_starts_observation_again(self):
        for seconds in range(0, int(MIN_WARMUP) + 10, 10):
            rows, _ = self.sample(T0 + seconds)
        self.assertTrue(rows[0].ready)
        end = T0 + MIN_WARMUP + 20
        self.sample(end, status=OFF)
        rows, _ = self.sample(end + REBOOT_GAP + 5)
        self.assertIn('не трогать', rows[0].state)
        self.assertFalse(rows[0].ready)
        self.assertEqual(rows[0].observed_seconds, 0.0)

    def test_restart_after_warming_clears_cold_start_warning(self):
        _, warns = self.sample(T0, COLD_C - 3)
        self.assertTrue(cold_warned(warns))
        self.sample(T0 + 600, 22.0)
        self.sample(T0 + 610, status=OFF)
        _, warns = self.sample(T0 + 610 + REBOOT_GAP + 5, 22.0)
        self.assertFalse(cold_warned(warns))

    def test_restart_while_still_cold_warns_again(self):
        self.sample(T0, 25.0)
        self.sample(T0 + 60, status=OFF)
        _, warns = self.sample(T0 + 60 + REBOOT_GAP + 5, COLD_C - 2)
        self.assertTrue(cold_warned(warns))


class TestRestoreAfterAppRestart(unittest.TestCase):
    def make(self, folder):
        cfg = FakeCfg()
        cfg.path = str(Path(folder) / 'config.json')
        return Model(cfg)

    def stable_and_save(self, folder, start, temp=30.0, cold_start=False):
        model = self.make(folder)
        build(model, start - 1, tracker(1, temp=None, status=OFF, updated=start - 1))
        for seconds in range(0, int(MIN_WARMUP) + 10, 10):
            t = COLD_C - 3 if cold_start and seconds == 0 else temp
            rows, _ = build(model, start + seconds, tracker(1, temp=t, updated=start + seconds))
        model._state_last_save = 0
        model._save_state(start + MIN_WARMUP + 10)
        return model, rows

    def test_no_green_before_fresh_sample_then_no_repeat_wait(self):
        with tempfile.TemporaryDirectory() as folder:
            import time

            start = time.time() - MIN_WARMUP - 60
            _, rows = self.stable_and_save(folder, start)
            self.assertTrue(rows[0].ready)
            model = self.make(folder)
            reopened = start + MIN_WARMUP + 40
            # Stale SlimeVR data has not refreshed yet — no green status.
            stale = tracker(1, temp=30.0, updated=start + MIN_WARMUP)
            model.warm[(1, 0)].last_upd = stale.updated
            rows, _ = build(model, reopened, stale)
            self.assertFalse(rows[0].ready)
            # The first fresh measurement confirms the earlier stability without a new wait.
            rows, _ = build(model, reopened + 1, tracker(1, temp=30.1, updated=reopened + 1))
            self.assertTrue(rows[0].ready)
            self.assertNotIn('не трогать', rows[0].state)
            self.assertGreaterEqual(rows[0].observed_seconds, MIN_WARMUP)

    def test_changed_temperature_after_restore_is_not_green(self):
        with tempfile.TemporaryDirectory() as folder:
            import time

            start = time.time() - MIN_WARMUP - 60
            self.stable_and_save(folder, start)
            model = self.make(folder)
            now = start + MIN_WARMUP + 40
            rows, _ = build(model, now, tracker(1, temp=32.0, updated=now))
            self.assertFalse(rows[0].ready)

    def test_restored_cold_start_warning_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            import time

            start = time.time() - MIN_WARMUP - 60
            self.stable_and_save(folder, start, cold_start=True)
            model = self.make(folder)
            now = start + MIN_WARMUP + 40
            _, warns = build(model, now, tracker(1, temp=30.0, updated=now))
            self.assertTrue(cold_warned(warns))

    def test_old_state_file_without_start_flag_makes_no_cold_conclusion(self):
        with tempfile.TemporaryDirectory() as folder:
            import json
            import time

            now = time.time()
            path = Path(folder) / 'slimewrist-warmup-state.json'
            path.write_text(
                json.dumps(
                    {
                        'version': 1,
                        'saved_at': now - 30,
                        'trackers': {
                            '1:0': {
                                'first_seen': now - 600,
                                'first_temp': 10.0,
                                'has_been_stable': False,
                                'history': [[now - 40, 25.0]],
                            }
                        },
                    }
                ),
                encoding='utf-8',
            )
            model = self.make(folder)
            _, warns = build(model, now, tracker(1, temp=25.0, updated=now))
            self.assertFalse(cold_warned(warns))


if __name__ == '__main__':
    unittest.main()
