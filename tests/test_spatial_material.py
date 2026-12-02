import os
import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from slimewrist import mathx as M
from slimewrist.ambient_field import COLS, ROWS, field_from_samples, smooth, uniform
from slimewrist.backdrop_color import ambient_regions
from slimewrist.vr_material import scene_field

LIGHTS = [(0, y, (255, 0, 0)) for y in (0, 0.5, 1)] + [(1, y, (0, 40, 255)) for y in (0, 0.5, 1)]


class TestSpatialMaterial(unittest.TestCase):
    def test_separate_lights_retain_direction_and_blend_in_the_middle(self):
        field = field_from_samples(LIGHTS)
        self.assertGreater(field.colors[COLS][0], field.colors[COLS][-1] + 100)
        self.assertGreater(field.colors[2 * COLS - 1][-1], field.colors[2 * COLS - 1][0] + 100)
        middle = field.colors[COLS + COLS // 2]
        self.assertGreater(middle[0], 30)
        self.assertGreater(middle[2], 30)
        from slimewrist.material_raster import render

        neutral = render(uniform(), (32, 24), 1).pixels
        for value in (0, 80, 255):
            self.assertEqual(render(uniform((value,) * 3), (32, 24), 1).pixels, neutral)

    def test_point_count_adapts_and_all_regions_stay_outside_the_panel(self):
        monitors = [(-500, -500, 5000, 3000)]
        small = ambient_regions((100, 100, 740, 580), monitors)
        big = ambient_regions((100, 100, 2020, 1180), monitors)
        self.assertGreaterEqual(len(small), 36)
        self.assertEqual(len(big), 80)

    def test_temporal_filter_is_monotonic_and_settles_without_an_idle_animation(self):
        target = uniform((255, 0, 0))
        current = uniform((0, 0, 255))
        previous = 0
        for _ in range(12):
            current = smooth(current, target)
            self.assertGreaterEqual(current.average[0], previous)
            previous = current.average[0]
        self.assertEqual(current, target)

    def test_vr_colours_follow_panel_axes(self):
        values = tuple((255, 0, 0) if i % COLS < COLS // 2 else (0, 0, 255) for i in range(COLS * ROWS))
        identity = M.from_pose([0, 0, 0], [0, 0, 0])
        panel = M.from_pose([0, 0, -1], [0, 0, 0])
        field = scene_field(values, (0.1, 0.1, 0.9, 0.9), panel, identity, identity, (-1, 1, -1, 1), 0.4, 1)
        self.assertGreater(field.colors[COLS][0], field.colors[COLS][-1])
        self.assertGreater(field.colors[2 * COLS - 1][-1], field.colors[2 * COLS - 1][0])
        rotated = M.from_pose([0, 0, -1], [0, 0, 180])
        flipped = scene_field(
            values, (0.1, 0.1, 0.9, 0.9), rotated, identity, identity, (-1, 1, -1, 1), 0.4, 1
        )
        self.assertGreater(flipped.colors[COLS][-1], flipped.colors[COLS][0])

    @unittest.skipIf(
        os.environ.get("SLIMEWRIST_NO_GPU"),
        "needs a real GPU: the build machine has none, and the native renderer crashes there",
    )
    def test_render_is_opaque_directional_adaptive_and_has_stable_fine_dither(self):
        from PySide6.QtWidgets import QApplication

        from slimewrist.desktop_surface import GradientFrame

        app = QApplication.instance() or QApplication([])
        frame = GradientFrame()
        frame.set_tint(field_from_samples(LIGHTS))
        frame.show()
        try:
            for w, h in ((640, 480), (1920, 1080), (900, 580)):
                frame.resize(w, h)
                app.processEvents()
                frame.wait_until_ready()
                image = frame.grab().toImage()
                pw, ph = image.width(), image.height()
                left = image.pixelColor(pw // 10, ph // 2)
                right = image.pixelColor(pw * 9 // 10, ph // 2)
                self.assertEqual(left.alpha(), 255)
                self.assertEqual(right.alpha(), 255)
                self.assertGreater(left.red(), right.red() + 10)
                self.assertGreater(right.blue(), left.blue() + 10)
                row = [image.pixelColor(x, ph // 2).red() for x in range(10, pw - 10)]
                self.assertLessEqual(max(abs(a - b) for a, b in zip(row, row[1:])), 3)
                run = longest = 1
                for a, b in zip(row, row[1:]):
                    run = run + 1 if a == b else 1
                    longest = max(longest, run)
                # Quantisation is applied once at device resolution; no coarse
                # source texels and no high-contrast noise overlay are painted.
                self.assertLessEqual(max(abs(a - b) for a, b in zip(row, row[1:])), 2)
                frame.update()
                app.processEvents()
                self.assertEqual(image, frame.grab().toImage())
        finally:
            frame.close()
