"""Wrist panel material: scene-tinted backdrop, cache rebuilds and buffer swaps."""

import unittest

from PIL import Image
from test_all import FakeCfg, FakeClient, make_panel, tracker

from slimewrist import panel as p


class TestMaterial(unittest.TestCase):
    def test_only_wrist_backdrop_responds_to_scene_color(self):
        client = FakeClient([tracker(1)])
        cfg = FakeCfg(vr_background="soft")
        cfg.gpu_material = True
        soft = make_panel(cfg, client).draw(force=True)
        solid = make_panel(FakeCfg(vr_background="solid"), client).draw(force=True)
        self.assertLess(soft.getpixel((300, 88))[3], 255)
        self.assertEqual(soft.getpixel((1, 1))[3], 0)  # rounded corner stays clear
        self.assertEqual(solid.getpixel((300, 88))[3], 255)
        red = Image.new("RGBA", soft.size, (140, 20, 30, 255))
        green = Image.new("RGBA", soft.size, (20, 140, 30, 255))
        red = Image.alpha_composite(red, soft)
        green = Image.alpha_composite(green, soft)
        self.assertNotEqual(red.getpixel((300, 88)), green.getpixel((300, 88)))
        p.draw_background(p.Canvas(600, 700), 218)
        dense = p.Canvas(600, 700)
        p.draw_background(dense, 255)
        self.assertEqual(dense.img.getpixel((200, 200))[3], 255)

    def test_changing_background_rebuilds_cached_panel(self):
        cfg = FakeCfg(vr_background="soft")
        cfg.gpu_material = True
        panel = make_panel(cfg, FakeClient([tracker(1)]))
        first = panel.draw(force=True)
        cfg.data["vr_background"] = "solid"
        second = panel.draw(force=True)
        self.assertIsNotNone(second)
        self.assertNotEqual(first.getpixel((300, 88))[3], second.getpixel((300, 88))[3])

    def test_translucent_buffers_are_not_left_stacked(self):
        from test_overlay_delivery import overlay

        layer = overlay()
        layer.set_image(Image.new("RGBA", (600, 700)))
        layer.ov.showOverlay.assert_not_called()
        layer.ov.hideOverlay.assert_not_called()
        layer._image_event(102, True)
        calls = [
            (call[0], call[1]) for call in layer.ov.method_calls if call[0] in ("showOverlay", "hideOverlay")
        ]
        self.assertEqual(calls, [("showOverlay", (102,)), ("hideOverlay", (101,))])
        self.assertIsNone(layer.pending_image)
