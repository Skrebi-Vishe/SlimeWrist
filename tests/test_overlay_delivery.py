"""Delayed OpenVR image events and tracking dropouts, without a headset/server."""

import unittest
from unittest.mock import Mock, patch

import openvr
from PIL import Image
from test_all import FakeCfg, FakeClient, make_panel

from slimewrist.overlay import WristOverlay


def overlay(loaded=True, visible=True):
    ov = WristOverlay.__new__(WristOverlay)
    ov.cfg = FakeCfg(vr_background='soft')
    ov.handles = [101, 102]
    ov.active = 0
    ov.has_image = [loaded, False]
    ov.pending_image = ov.queued_image = None
    ov.presented_regions = ()
    ov._raw_buffers = {}
    ov._file_uploads = {}
    ov._image_wait_logged = False
    ov._slow_images = 0
    ov.size = (600, 700)
    ov.visible = visible
    ov.hl_placed = {}
    ov.ov = Mock()
    ov.sys = Mock()
    ov.log = Mock()
    ov.material = Mock()
    ov._upload = Mock()
    ov.preload_highlights = Mock()
    ov.set_highlight = Mock()
    ov._cursor = Mock()
    ov._beam = Mock()
    ov._last_tracking_valid = 10.0
    ov._facing_candidate = None
    return ov


class TestOverlayDelivery(unittest.TestCase):
    def test_head_notification_is_one_shot_with_cooldown(self):
        from types import SimpleNamespace

        from slimewrist.notices import COOLDOWN, Notices

        ov = overlay()
        ov.notification = 200
        ov._notification_until = 0.0
        ov.notices = Notices()
        ov._upload = Mock()
        ov._place_notification = Mock()
        row = SimpleNamespace(
            name='Правая голень',
            state='стабильно',
            thermal_phase='stable',
            t=SimpleNamespace(battery=19, body_part=None),
        )
        with patch('slimewrist.overlay.time.monotonic', return_value=100.0):
            ov.update_notifications([row])
            ov.update_notifications([row])
        self.assertEqual(ov._upload.call_count, 1)
        with patch('slimewrist.overlay.time.monotonic', return_value=110.0):
            ov.update_notifications([])
            ov.update_notifications([row])  # flapping: stays quiet
        self.assertEqual(ov._upload.call_count, 1)
        with patch('slimewrist.overlay.time.monotonic', return_value=120.0 + COOLDOWN):
            ov.update_notifications([])
            ov.update_notifications([row])
        self.assertEqual(ov._upload.call_count, 2)

    def test_delayed_runtime_keeps_old_image_and_geometry_even_after_timeout(self):
        ov = overlay()
        regions = (((20, 700, 200, 760), 'yaw'),)
        with patch('slimewrist.overlay.time.monotonic', return_value=10.0):
            ov.set_image(Image.new('RGBA', (600, 850)), regions)
        self.assertEqual(ov.active, 0)
        self.assertEqual(ov.size, (600, 700))
        ov.ov.showOverlay.assert_not_called()
        ov.ov.hideOverlay.assert_not_called()
        ov.material.resize.assert_not_called()
        with patch('slimewrist.overlay.time.monotonic', return_value=15.0):
            ov._check_image_wait()
            ov._check_image_wait()
        self.assertEqual(ov.log.call_count, 1)
        self.assertIsNotNone(ov.pending_image)
        ov.ov.hideOverlay.assert_not_called()
        ov._image_event(102, True)
        self.assertEqual(ov.active, 1)
        self.assertEqual(ov.size, (600, 850))
        self.assertEqual(ov.presented_regions, regions)
        calls = [(c[0], c[1]) for c in ov.ov.method_calls if c[0] in ('showOverlay', 'hideOverlay')]
        self.assertEqual(calls, [('showOverlay', (102,)), ('hideOverlay', (101,))])
        ov.material.resize.assert_called_once_with((600, 850))

    def test_rejected_initial_frame_requests_a_new_upload(self):
        ov = overlay(loaded=False, visible=False)
        self.assertTrue(ov.needs_frame())
        ov.pending_image = (101, (600, 800), (), 10.0)
        self.assertFalse(ov.needs_frame())

    def test_failed_or_unrelated_event_never_retires_valid_frame(self):
        ov = overlay()
        ov.set_image(Image.new('RGBA', (600, 800)))
        ov._image_event(101, True)
        self.assertIsNotNone(ov.pending_image)
        ov._image_event(102, False)
        self.assertEqual(ov.active, 0)
        self.assertIsNone(ov.pending_image)
        ov.ov.showOverlay.assert_not_called()
        ov.ov.hideOverlay.assert_not_called()

    def test_queue_is_bounded_and_preserves_latest_regions_with_latest_image(self):
        ov = overlay()
        ov.set_image(Image.new('RGBA', (600, 710)))
        for i in range(100):
            ov.set_image(Image.new('RGBA', (600, 720 + i)), (((i, 0, i + 48, 48), 'lock'),))
        self.assertEqual(ov._upload.call_count, 1)
        self.assertEqual(ov.queued_image[0].size, (600, 819))
        ov._image_event(102, True)
        self.assertEqual(ov._upload.call_count, 2)
        self.assertIsNone(ov.queued_image)
        self.assertEqual(ov.active, 1)
        self.assertEqual(ov.size, (600, 710))
        ov._image_event(101, True)
        self.assertEqual(ov.active, 0)
        self.assertEqual(ov.size, (600, 819))
        self.assertEqual(ov.presented_regions, (((99, 0, 147, 48), 'lock'),))

    def test_empty_and_hidden_panels_do_not_show_unloaded_texture(self):
        ov = overlay(loaded=False, visible=False)
        ov.set_image(Image.new('RGBA', (600, 800)))
        ov._show(True)
        self.assertFalse(ov.visible)
        ov.ov.showOverlay.assert_not_called()
        ov._image_event(101, True)
        ov.ov.showOverlay.assert_not_called()
        ov._show(True)
        ov.ov.showOverlay.assert_called_once_with(101)
        ov.set_image(Image.new('RGBA', (600, 850)))
        ov._show(False)
        ov.ov.reset_mock()
        ov._image_event(102, True)
        ov.ov.showOverlay.assert_not_called()
        ov._show(True)
        ov.ov.showOverlay.assert_called_once_with(102)

    def test_event_loop_handles_readiness_and_ignores_mouse_from_hidden_buffer(self):
        ov = overlay()
        ov.material = None
        ov.mouse = None
        ov.mouse_click = False
        ov.sys.pollNextEvent.return_value = False
        events = {
            101: [(openvr.VREvent_MouseMove, 30, 40)],
            102: [(openvr.VREvent_ImageLoaded, 0, 0), (openvr.VREvent_MouseButtonDown, 10, 20)],
        }

        def poll(handle, event):
            if not events[handle]:
                return False, event
            kind, x, y = events[handle].pop(0)
            event.eventType = kind
            event.data.mouse.x = x
            event.data.mouse.y = y
            return True, event

        ov.ov.pollNextOverlayEvent.side_effect = poll
        ov.set_image(Image.new('RGBA', (600, 850)))
        self.assertFalse(ov._poll_events())
        self.assertEqual(ov.active, 1)
        self.assertTrue(ov.mouse_click)
        self.assertEqual(ov.mouse, (10, 830))

    def test_previous_screen_regions_route_to_displayed_action_not_new_layout(self):
        panel = make_panel(FakeCfg(), FakeClient())
        panel.regions = [((0, 0, 100, 100), 'full')]
        old = (((0, 0, 100, 100), 'yaw'),)
        panel.press((50, 50), regions=old)
        self.assertEqual(panel.client.calls, ['yaw'])
        panel.vr_locked = True
        self.assertIsNone(panel.press((50, 50), regions=old))
        self.assertEqual(panel.client.calls, ['yaw'])

    def test_brief_tracking_loss_holds_image_but_clears_input_and_long_loss_hides(self):
        ov = overlay()
        ov.hover_point = (10, 20)
        ov.mouse_click = True
        with patch('slimewrist.overlay.time.monotonic', return_value=10.05):
            ov._tracking_missing()
        self.assertTrue(ov.visible)
        self.assertIsNone(ov.hover_point)
        self.assertFalse(ov.mouse_click)
        self.assertTrue(ov.trig_prev)
        ov.ov.hideOverlay.assert_not_called()
        with patch('slimewrist.overlay.time.monotonic', return_value=10.21):
            ov._tracking_missing()
        self.assertFalse(ov.visible)
        self.assertEqual(ov.ov.hideOverlay.call_count, 2)

    def test_wrist_threshold_jitter_does_not_flicker(self):
        ov = overlay()
        for now in (10.0, 10.03, 10.09):
            with patch('slimewrist.overlay.time.monotonic', return_value=now):
                self.assertTrue(ov._wrist_visible(False))
        with patch('slimewrist.overlay.time.monotonic', return_value=10.1):
            self.assertTrue(ov._wrist_visible(True))
        with patch('slimewrist.overlay.time.monotonic', return_value=10.2):
            self.assertTrue(ov._wrist_visible(False))
        with patch('slimewrist.overlay.time.monotonic', return_value=10.33):
            self.assertFalse(ov._wrist_visible(False))

    def test_ambient_work_pauses_on_stalled_ticks_without_hiding_material(self):
        from slimewrist.vr_material import VRAmbient

        layer = VRAmbient.__new__(VRAmbient)
        layer.enabled = True
        layer.failed = False
        layer.owner = Mock(visible=True)
        layer.next_sample = 0.0
        layer.last_tick = 10.0
        layer.pressure_pauses = 0
        layer.gpu = Mock()
        layer.ov = Mock()
        with patch('slimewrist.vr_material.time.monotonic', return_value=10.1):
            layer.update(None, None)
        self.assertAlmostEqual(layer.next_sample, 10.35)
        layer.gpu.field.assert_not_called()
        layer.ov.hideOverlay.assert_not_called()

    def test_auxiliary_uploads_are_latest_only_and_release_buffers_on_completion(self):
        ov = overlay()
        ov.raw_ok = True
        ov._aux_queued = {}
        ov._upload = WristOverlay._upload.__get__(ov, WristOverlay)
        ov._upload(200, Image.new('RGBA', (10, 10), 'red'))
        for i in range(100):
            ov._upload(200, Image.new('RGBA', (12, 12), (i, 0, 0, 255)))
        self.assertEqual(ov.ov.setOverlayRaw.call_count, 1)
        self.assertEqual(len(ov._raw_buffers), 1)
        self.assertEqual(len(ov._aux_queued), 1)
        ov._image_event(200, True)
        self.assertEqual(ov.ov.setOverlayRaw.call_count, 2)
        self.assertFalse(ov._aux_queued)
        ov._image_event(200, True)
        self.assertFalse(ov._raw_buffers)

    def test_fallback_png_is_not_overwritten_before_runtime_completion(self):
        import tempfile
        from pathlib import Path

        ov = overlay()
        ov.raw_ok = False
        ov._aux_queued = {}
        ov.flip = 0
        ov._upload = WristOverlay._upload.__get__(ov, WristOverlay)
        with tempfile.TemporaryDirectory() as directory:
            ov.tmpdir = directory
            for handle in (101, 200, 201, 202, 203, 204, 205, 206):
                ov._upload(handle, Image.new('RGBA', (10, 10), (handle % 255, 0, 0, 255)))
            paths = list(Path(directory).glob('*.png'))
            self.assertEqual(len(paths), 8)
            first = Path(ov._file_uploads[101][0])
            with Image.open(first) as source:
                self.assertEqual(source.getpixel((0, 0)), (101, 0, 0, 255))
            ov._image_event(101, True)
            self.assertFalse(first.exists())
            self.assertEqual(len(list(Path(directory).glob('*.png'))), 7)
