"""Temperature phases must remain honest after putting trackers on the body."""
import unittest
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from test_all import FakeCfg, tracker
from slimewrist.model import Model, MIN_WARMUP
from slimewrist.presentation import warmup_progress
from slimewrist import solarxr as S


class TestThermalAdaptation(unittest.TestCase):
    def setUp(self):
        self.model = Model(FakeCfg())
        self.start = 1000000

    def sample(self, seconds, temp=30., **kwargs):
        now = self.start + seconds
        return self.model.build([tracker(1, temp=temp, updated=now, **kwargs)], now=now)[0][0]

    def stable(self):
        for seconds in range(0, int(MIN_WARMUP)+1, 10):
            row = self.sample(seconds)
        self.assertTrue(row.ready)
        return row

    def test_body_heating_is_adaptation_and_keeps_elapsed_time(self):
        self.stable()
        first = self.model.warm[(1, 0)].first_seen
        row = self.sample(1210, 31.)
        self.assertFalse(row.ready)
        self.assertEqual(row.thermal_phase, 'adjusting')
        self.assertEqual(row.state, 'температура меняется')
        self.assertEqual(warmup_progress(row), (1., 'Температура меняется'))
        self.assertEqual(self.model.warm[(1, 0)].first_seen, first)
        for seconds in range(1220, 1521, 10):
            row = self.sample(seconds, 31.)
        self.assertTrue(row.ready)
        self.assertEqual(row.thermal_phase, 'stable')
        self.assertLess(row.observed_seconds, 2*MIN_WARMUP)

    def test_initial_unstable_temperature_waits_without_restarting(self):
        for seconds in range(0, 1251, 10):
            row = self.sample(seconds, 25.+seconds/300.)
        self.assertFalse(row.ready)
        self.assertEqual(row.thermal_phase, 'settling')
        self.assertEqual(row.state, 'ждём стабильности')
        self.assertEqual(warmup_progress(row)[0], 1.)

    def test_threshold_noise_does_not_toggle_but_real_change_does(self):
        self.stable()
        self.assertTrue(self.sample(1210, 30.55).ready)
        self.assertEqual(self.sample(1220, 30.9).thermal_phase, 'adjusting')

    def test_no_data_never_keeps_green_and_does_not_restart_observation(self):
        self.stable()
        row = self.model.build([tracker(1, temp=30., updated=self.start+1200)], now=self.start+1220)[0][0]
        self.assertFalse(row.ready)
        self.assertEqual(row.thermal_phase, 'no_data')
        self.assertEqual(row.color, 'muted')
        self.assertEqual(self.model.warm[(1, 0)].first_seen, self.start)
        self.assertEqual(self.sample(1230, 31.).thermal_phase, 'adjusting')

    def test_disconnect_restarts_real_startup_not_body_adaptation(self):
        self.stable()
        self.sample(1210, status=S.TrackerStatus.DISCONNECTED)
        self.sample(1340, status=S.TrackerStatus.DISCONNECTED)
        row = self.sample(1350)
        self.assertEqual(row.thermal_phase, 'initial')
        self.assertIn('не трогать', row.state)
        self.assertEqual(row.observed_seconds, 0.)

    def test_cold_warning_has_priority_over_adaptation(self):
        self.stable()
        row = self.sample(1210, 14.)
        self.assertEqual(row.color, 'blue')
        self.assertEqual(warmup_progress(row), (0., 'Нет оценки'))

    def test_short_disconnect_keeps_warmup_state(self):
        self.stable()
        self.sample(1210, status=S.TrackerStatus.DISCONNECTED)
        row = self.sample(1220, 30.1)
        self.assertEqual(row.thermal_phase, 'adjusting')

    def test_warmup_state_restores_from_session_file(self):
        with tempfile.TemporaryDirectory() as folder:
            cfg = FakeCfg(); cfg.path = str(Path(folder) / 'config.json')
            now = time.time()
            first = Model(cfg)
            row = first.build([tracker(7, temp=30., updated=now)], now=now)[0][0]
            first.warm[(7, 0)].has_been_stable = True
            first._state_last_save = 0
            first._save_state(now + 10)
            second = Model(cfg)
            self.assertIn((7, 0), second.warm)
            self.assertTrue(second.warm[(7, 0)].has_been_stable)


if __name__ == '__main__':
    unittest.main()
