import threading
import time
import unittest
from unittest.mock import patch

from slimewrist.ambient_field import field_from_samples, uniform
from slimewrist.material_raster import Raster, Rasterizer, job_key, render


class TestMaterialRaster(unittest.TestCase):
    def test_raster_is_device_sized_opaque_and_cubic_not_an_enlarged_tile(self):
        field = field_from_samples([(0, 0.5, (255, 0, 0)), (1, 0.5, (0, 0, 255))])
        raster = render(field, (1920, 1080), 1)
        self.assertEqual(len(raster.pixels), 1920 * 1080 * 4)
        self.assertTrue(all(v == 255 for v in raster.pixels[3::4]))

        def pixel(x, y):
            return tuple(raster.pixels[(y * 1920 + x) * 4 : (y * 1920 + x) * 4 + 3])

        self.assertGreater(pixel(100, 500)[2], pixel(1800, 500)[2] + 15)
        # Dither is applied before final quantisation: adjacent values are at
        # most one level apart, without a separate ±1 contrast texture.
        row = [pixel(x, 500)[2] for x in range(10, 1910)]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(row, row[1:])), 1)

    def test_blocked_renderer_never_blocks_request_or_queues_images(self):
        entered = threading.Event()
        release = threading.Event()
        notifications = []
        calls = []

        def fake(field, size, dpr):
            calls.append((field, size, dpr))
            entered.set()
            release.wait(1)
            return Raster(job_key(field, size, dpr), size, dpr, bytearray(16))

        worker = Rasterizer(lambda value: notifications.append(value))
        with patch('slimewrist.material_raster.render', side_effect=fake):
            try:
                worker.request(uniform((255, 0, 0)), (2, 2), 1)
                self.assertTrue(entered.wait(0.5))
                start = time.monotonic()
                for i in range(100):
                    worker.request(uniform((0, i, 255)), (2, 2), 1)
                self.assertLess(time.monotonic() - start, 0.1)
                self.assertEqual(len(calls), 1)
                release.set()
                time.sleep(0.2)
                self.assertLessEqual(len(notifications), 1)
                self.assertIsNotNone(worker.take())
            finally:
                worker.close()
                release.set()

    def test_static_field_and_subvisible_jitter_do_not_schedule_new_renders(self):
        worker = Rasterizer(lambda value: None)
        try:
            first = worker.request(uniform((120, 30, 200)), (640, 480), 1)
            for _ in range(30):
                self.assertEqual(worker.request(uniform((120.01, 30, 200)), (640, 480), 1), first)
            self.assertEqual(worker.last_key, first)
        finally:
            worker.close()
