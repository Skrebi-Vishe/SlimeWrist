"""Projection, feedback avoidance, opaque fallback and native OpenVR pointer ABI."""

import ctypes as C
import unittest
from unittest.mock import Mock

from test_all import FakeCfg

from slimewrist import mathx as M
from slimewrist.panel import background_alpha
from slimewrist.vr_material import VRAmbient, mirror_functions, project_panel, sample_bounds


class TestVRMaterial(unittest.TestCase):
    def test_projected_panel_tracks_its_actual_position(self):
        identity = M.from_pose([0, 0, 0], [0, 0, 0])
        panel = M.from_pose([0, 0, -1], [0, 0, 0])
        first = project_panel(panel, identity, identity, (-1, 1, -1, 1), 0.4, 1)
        for actual, expected in zip(first, (0.4, 0.4, 0.6, 0.6)):
            self.assertAlmostEqual(actual, expected)
        shifted = project_panel(
            M.from_pose([0.2, 0, -1], [0, 0, 0]), identity, identity, (-1, 1, -1, 1), 0.4, 1
        )
        self.assertAlmostEqual(shifted[0] - first[0], 0.1)
        self.assertIsNone(
            project_panel(M.from_pose([0, 0, 1], [0, 0, 0]), identity, identity, (-1, 1, -1, 1), 0.4, 1)
        )

    def test_sampling_excludes_both_current_and_previous_panel(self):
        crop, mask = sample_bounds((0.4, 0.4, 0.6, 0.6), (0.3, 0.3, 0.5, 0.5))
        self.assertLess(mask[0], 0.3)
        self.assertGreater(mask[2], 0.6)
        self.assertLess(crop[0], mask[0])
        self.assertGreater(crop[2], mask[2])

    def test_background_is_only_clear_when_an_opaque_material_exists(self):
        cfg = FakeCfg(vr_background='soft')
        self.assertEqual(background_alpha(cfg), 255)
        cfg.gpu_material = True
        self.assertEqual(background_alpha(cfg), 0)
        cfg.data['vr_background'] = 'solid'
        self.assertEqual(background_alpha(cfg), 255)

    def test_native_mirror_receives_device_pointer_not_address_of_pointer(self):
        seen = []

        @C.WINFUNCTYPE(C.c_int, C.c_int, C.c_void_p, C.POINTER(C.c_void_p))
        def get(eye, device, out):
            seen.append(device)
            out[0] = 0x4567
            return 0

        @C.WINFUNCTYPE(None, C.c_void_p)
        def release(view):
            seen.append(view)

        table = Mock(getMirrorTextureD3D11=get, releaseMirrorTextureD3D11=release)
        acquire, free = mirror_functions(Mock(function_table=table))
        value = C.c_void_p()
        self.assertEqual(acquire(0, 0x1234, C.byref(value)), 0)
        free(value.value)
        self.assertEqual(seen, [0x1234, 0x4567])

    def test_unchanged_attachment_and_visibility_do_not_repeat_native_calls(self):
        layer = VRAmbient.__new__(VRAmbient)
        layer._transform_key = None
        layer.handle = 5
        layer.ov = Mock()
        layer.enabled = True
        layer.shown = False
        relative = M.from_pose([0, 0, 0], [0, 0, 0])
        for _ in range(100):
            layer.attach(1, relative)
            layer.visible(True)
        self.assertEqual(layer.ov.showOverlay.call_count, 1)
        self.assertEqual(layer.ov.setOverlayTransformTrackedDeviceRelative.call_count, 1)
