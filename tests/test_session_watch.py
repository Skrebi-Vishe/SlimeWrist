# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""2.0: charge forecast, link drops, the reset reminder, charge before playing, own break time."""

import unittest
from types import SimpleNamespace

from slimewrist import session_watch as W
from slimewrist.settings_page import typed
from slimewrist.settings_spec import fmt


def tracker(key, battery):
    return SimpleNamespace(key=key, battery=battery)


def row(name, state="готов", battery=50, key=None):
    return SimpleNamespace(
        name=name, state=state, t=SimpleNamespace(key=key or name, battery=battery, body_part=0)
    )


class TestSessionWatch(unittest.TestCase):
    def test_forecast_needs_time_and_a_drop(self):
        f = W.BatteryForecast()
        f.update([tracker("a", 80)], now=0)
        f.update([tracker("a", 79)], now=120)
        self.assertIsNone(f.left_min("a", now=120))  # too soon
        f.update([tracker("a", 76)], now=600)
        left = f.left_min("a", now=600)  # 4 % in 10 min -> 0.4 %/min -> 76 / 0.4 = 190 min
        self.assertAlmostEqual(left, 190, delta=1)
        f.update([tracker("a", 90)], now=660)  # charged: start again
        self.assertIsNone(f.left_min("a", now=660))

    def test_link_drops_counted(self):
        d = W.LinkDrops()
        for s in ("готов", "нет связи", "готов", "нет связи", "нет связи", "готов"):
            d.update([row("Левая ступня", s)])
        self.assertEqual(d.worst(), [("Левая ступня", 2)])

    def test_reset_reminder(self):
        r = W.ResetReminder()
        self.assertFalse(r.check(20, 0, True, now=1000))
        self.assertFalse(r.check(20, 0, True, now=1000 + 19 * 60))
        self.assertTrue(r.check(20, 0, True, now=1000 + 20 * 60))
        self.assertFalse(r.check(20, 0, True, now=1000 + 25 * 60))
        self.assertFalse(r.check(20, 1000 + 30 * 60, True, now=1000 + 41 * 60))  # a reset restarts it
        self.assertFalse(r.check(0, 0, True, now=10**6))  # off

    def test_charge_before_playing(self):
        rows = [row("Грудь", battery=90), row("Бедро Л", battery=30), row("Голень П", battery=12)]
        self.assertEqual(W.pre_game(rows, 20), [("Голень П", 12), ("Бедро Л", 30)])

    def test_own_break_time(self):
        self.assertEqual(typed("break_h", "1 ч 30 мин"), 1.5)
        self.assertEqual(typed("break_h", "45 мин"), 0.75)
        self.assertEqual(fmt("break_h", 1.5), "1 ч 30 мин")
        self.assertEqual(fmt("break_h", 2), "2 ч")
        self.assertEqual(fmt("break_h", 0.75), "45 мин")


if __name__ == "__main__":
    unittest.main()


class TestDeviceHistory(unittest.TestCase):
    """2.0: the PC window's charge chart and «На связи» for the headset and controllers."""

    def test_history_steps_and_since_resets_when_switched_off(self):
        from slimewrist.steamvr_devices import HIST_STEP, Device, SteamVRDevices

        devs = SteamVRDevices()
        devs.devices = [Device(0, "hmd", battery=80.0), Device(1, "left", battery=50.0)]
        devs._remember(100.0)
        devs._remember(100.0 + HIST_STEP / 2)  # too soon: no new point
        devs._remember(100.0 + HIST_STEP)
        self.assertEqual(len(devs.history["hmd"]), 2)
        self.assertEqual(devs.since["left"], 100.0)
        devs.devices = [Device(0, "hmd", battery=79.0)]  # the left controller switched off
        devs._remember(200.0)
        self.assertNotIn("left", devs.since)
        devs.devices.append(Device(1, "left", battery=49.0))
        devs._remember(300.0)
        self.assertEqual(devs.since["left"], 300.0)
