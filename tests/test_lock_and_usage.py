import unittest

from test_all import FakeCfg, FakeClient, make_panel, tracker

from slimewrist import solarxr as S
from slimewrist.model import Model, duration_text
from slimewrist.overlay import WristOverlay


def center(box):
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


class TestUsage(unittest.TestCase):
    def test_eight_trackers_count_once_and_duplicate_reads_do_not_double_count(self):
        model = Model(FakeCfg())
        trackers = [tracker(i) for i in range(8)]
        model.build(trackers, 0)
        model.build(trackers, 3600)
        self.assertEqual(model.total_online_seconds, 3600)
        self.assertEqual(duration_text(model.total_online_seconds), '1 ч 00 мин')
        for _ in range(10):
            model.build(trackers, 3600)
        self.assertEqual(model.total_online_seconds, 3600)

    def test_offline_time_does_not_grow_and_reconnect_resumes_session(self):
        model = Model(FakeCfg())
        trackers = [tracker(i) for i in range(8)]
        model.build(trackers, 0)
        model.build(trackers, 59)
        self.assertEqual(duration_text(model.total_online_seconds), '0 мин')
        for t in trackers:
            t.status = S.TrackerStatus.DISCONNECTED
        model.build(trackers, 59)
        model.build(trackers, 10000)
        self.assertEqual(model.total_online_seconds, 59)
        for t in trackers:
            t.status = S.TrackerStatus.OK
        model.build(trackers, 10000)
        model.build(trackers, 10060)
        self.assertEqual(model.total_online_seconds, 59 + 60)

    def test_removed_and_virtual_trackers_do_not_corrupt_accumulated_total(self):
        model = Model(FakeCfg())
        physical = tracker(1)
        hmd = tracker(2)
        hmd.is_hmd = True
        virtual = tracker(3)
        virtual.is_imu = False
        model.build([physical, physical, hmd, virtual], 1000)
        model.build([physical, physical, hmd, virtual], 1060)
        self.assertEqual(model.total_online_seconds, 60)
        model.build([], 1060)
        model.build([], 2000)
        self.assertEqual(model.total_online_seconds, 60)

    def test_any_tracker_keeps_session_running_and_neither_count_nor_last_tracker_resets_it(self):
        for count in (1, 6, 8, 18):
            model = Model(FakeCfg())
            items = [tracker(i) for i in range(count)]
            model.build(items, 0)
            model.build(items, 60)
            self.assertEqual(model.total_online_seconds, 60)
            model.build(items[:1], 120)
            self.assertEqual(model.total_online_seconds, 120)
            model.build([], 120)
            model.build([], 9999)
            self.assertEqual(model.total_online_seconds, 120)
            model.build([tracker(999)], 10000)
            model.build([tracker(999)], 10060)
            self.assertEqual(model.total_online_seconds, 180)

    def test_backward_time_does_not_add_or_recount_elapsed_seconds_and_hours_do_not_wrap(self):
        model = Model(FakeCfg())
        items = [tracker(1)]
        model.build(items, 100)
        model.build(items, 160)
        model.build(items, 130)
        model.build(items, 160)
        self.assertEqual(model.total_online_seconds, 60)
        model.build(items, 160 + 26 * 3600)
        self.assertEqual(duration_text(model.total_online_seconds), '26 ч 01 мин')


class TestVRLock(unittest.TestCase):
    def test_lock_blocks_every_action_but_unlock_and_keeps_live_data(self):
        client = FakeClient([tracker(1)])
        panel = make_panel(FakeCfg(), client)
        panel.draw(force=True)
        controls = {bid: box for box, bid in panel.regions}
        self.assertIn('lock', controls)
        self.assertIn('full', controls)
        self.assertEqual(panel.press(center(controls['lock'])), 'lock')
        self.assertTrue(panel.vr_locked)
        image = panel.draw(force=True)
        self.assertEqual({bid for _, bid in panel.regions}, {'lock'})
        for bid, box in controls.items():
            if bid != 'lock':
                self.assertIsNone(panel.press(center(box)))
        self.assertEqual(client.calls, [])
        client.trackers[0].battery = 17
        new = panel.draw(force=True)
        self.assertNotEqual(image.tobytes(), new.tobytes())
        # a new alert line makes the page taller (in VR its bottom stays put): ask where the lock is now
        lock = next(box for box, bid in panel.regions if bid == 'lock')
        panel.press(center(lock))
        panel.draw(force=True)
        self.assertFalse(panel.vr_locked)
        box = next(box for box, bid in panel.regions if bid == 'full')
        panel.press(center(box))
        self.assertEqual(client.calls, ['full'])
        self.assertEqual(panel.cfg.saved, 0)

    def test_vr_lock_does_not_disable_desktop_commands(self):
        panel = make_panel(FakeCfg(), FakeClient([tracker(1)]))
        panel.vr_locked = True
        panel.do_command('yaw', None)
        self.assertEqual(panel.client.calls, ['yaw'])

    def test_all_vr_pages_have_an_accessible_lock(self):
        panel = make_panel(FakeCfg(), FakeClient([tracker(1)]))
        for page in ('settings', 'move'):
            panel.page = page
            panel.draw(force=True)
            box = next(box for box, bid in panel.regions if bid == 'lock')
            self.assertEqual(box[2] - box[0], 60)  # the bottom row's size for main controls
            panel.press(center(box))
            self.assertTrue(panel.vr_locked)
            self.assertEqual(panel.page, 'main')
            panel.draw(force=True)
            panel.press(center(next(b for b, bid in panel.regions if bid == 'lock')))

    def test_overlay_filters_mouse_and_grabs_but_preserves_unlock_target(self):
        ov = WristOverlay.__new__(WristOverlay)
        ov.grab = object()
        ov.rel_override = object()
        ov.move_mode = True
        ov.set_input_lock(True, (400, 8, 448, 56))
        self.assertFalse(ov.move_mode)
        self.assertIsNone(ov.grab)
        self.assertIsNone(ov.rel_override)
        self.assertFalse(ov._allowed_press((100, 200)))
        ov.mouse_click = True
        ov.mouse = (100, 200)
        self.assertIsNone(ov._laser_press())
        ov.mouse_click = True
        ov.mouse = (424, 30)
        self.assertEqual(ov._laser_press(), (424, 30))
        ov.set_input_lock(False, None)
        self.assertTrue(ov._allowed_press((100, 200)))
