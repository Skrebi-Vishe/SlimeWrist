"""Panel tests (no SteamVR or SlimeVR needed). Run: python -m unittest discover -s tests"""

import copy
import json
import os
import sys
import tempfile
import time
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from slimewrist import settings_page  # noqa: E402
from slimewrist import solarxr as S  # noqa: E402
from slimewrist.config import DEFAULTS, Config  # noqa: E402
from slimewrist.model import COLD_C, MIN_WARMUP, Model, valid_battery  # noqa: E402
from slimewrist.panel import highlight  # noqa: E402
from slimewrist.wrist_panel import W, render  # noqa: E402
from slimewrist.ws import _xor  # noqa: E402

B = S.BodyPart
PARTS = [
    B.CHEST,
    B.HIP,
    B.LEFT_UPPER_LEG,
    B.RIGHT_UPPER_LEG,
    B.LEFT_LOWER_LEG,
    B.RIGHT_LOWER_LEG,
    B.LEFT_FOOT,
    B.RIGHT_FOOT,
    B.HEAD,
    B.NECK,
    B.WAIST,
    B.UPPER_CHEST,
    B.LEFT_UPPER_ARM,
    B.RIGHT_UPPER_ARM,
    B.LEFT_LOWER_ARM,
    B.RIGHT_LOWER_ARM,
    B.LEFT_HAND,
    B.RIGHT_HAND,
    0,
]


class FakeCfg:
    def __init__(self, **kw):
        self.data = copy.deepcopy(DEFAULTS)
        self.data.update(kw)
        self.error = ""
        self.saved = 0

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, d=None):
        return self.data.get(k, d)

    def save(self):
        self.saved += 1


def tracker(
    i,
    bp=B.CHEST,
    temp=30.0,
    batt=80,
    status=S.TrackerStatus.OK,
    name=None,
    imu=S.ImuType.BMI160,
    updated=None,
):
    t = types.SimpleNamespace(
        key=(i, 0),
        name=name if name is not None else f"udp://192.168.1.{i}",
        body_part=bp,
        imu_type=imu,
        status=status,
        temp=temp,
        battery=batt,
        battery_v=None,
        rssi=-50,
        ping=5,
        is_hmd=False,
        is_imu=True,
        updated=updated if updated is not None else time.time(),
    )
    return t


class FakeClient:
    def __init__(self, trackers=(), connected=True, paused=False, reset=None):
        self.trackers, self.connected, self.paused, self.reset = list(trackers), connected, paused, reset
        self.calls = []

    def snapshot(self):
        return self.trackers, self.connected, self.paused, self.reset

    def reset_full(self):
        self.calls.append("full")

    def reset_yaw(self):
        self.calls.append("yaw")

    def reset_mounting(self, feet=False):
        self.calls.append("feet" if feet else "mount")

    def set_paused(self, p):
        self.calls.append(("pause", p))
        self.paused = p

    def start(self):
        pass

    def stop(self):
        pass


def make_panel(cfg, client):
    from slimewrist import app

    p = app.Panel.__new__(app.Panel)
    p.cfg, p.log = cfg, (lambda *a: None)
    p.model = Model(cfg)
    p.client = client
    p.regions, p.flash, p.flash_until = [], None, 0.0
    p.last_key = p.content_key = p.base = None
    p.base_time, p.urgent, p.data_interval = 0.0, False, 1.0
    p.page = "main"
    p.settings_tab = 0
    p.ui = {"picked": 0, "open": False, "alert": 0}
    return p


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "config.json")

    def test_creates_defaults(self):
        c = Config(self.path)
        self.assertTrue(os.path.exists(self.path))
        self.assertEqual(c["hand"], "left")
        self.assertEqual(c["slimevr_port"], 21110)

    def test_reload_and_broken_file(self):
        c = Config(self.path)
        d = json.load(open(self.path, encoding="utf-8"))
        d["hand"] = "right"
        time.sleep(0.02)
        json.dump(d, open(self.path, "w", encoding="utf-8"))
        os.utime(self.path, (time.time() + 1, time.time() + 1))
        self.assertTrue(c.reload())
        self.assertEqual(c["hand"], "right")
        open(self.path, "w", encoding="utf-8").write("{ это не json")
        os.utime(self.path, (time.time() + 2, time.time() + 2))
        self.assertFalse(c.reload())
        self.assertTrue(c.error)
        self.assertEqual(c["hand"], "right")  # old settings are kept

    def test_partial_file_gets_defaults(self):
        json.dump({"hand": "right"}, open(self.path, "w", encoding="utf-8"))
        c = Config(self.path)
        self.assertEqual(c["hand"], "right")
        self.assertIn("offset", c.data)
        self.assertIn("right", c["offset"])

    def test_bad_values_fixed_on_load(self):
        json.dump(
            {"width_m": "x", "wrist_angle": 500, "poke": 1, "port": 3}, open(self.path, "w", encoding="utf-8")
        )
        c = Config(self.path)
        self.assertEqual(c["width_m"], DEFAULTS["width_m"])
        self.assertEqual(c["wrist_angle"], DEFAULTS["wrist_angle"])
        self.assertIs(c["poke"], True)
        self.assertIn("width_m", c.error)
        open(self.path, "w", encoding="utf-8").write("[1, 2]")
        os.utime(self.path, (time.time() + 3, time.time() + 3))
        self.assertFalse(c.reload())
        self.assertTrue(c.error)

    def test_old_offset_migrated(self):
        from slimewrist.config import OLD_OFFSETS

        json.dump({"offset": OLD_OFFSETS, "hand": "right"}, open(self.path, "w", encoding="utf-8"))
        c = Config(self.path)
        self.assertEqual(c["offset"], DEFAULTS["offset"])
        self.assertEqual(json.load(open(self.path, encoding="utf-8"))["offset"], DEFAULTS["offset"])
        self.assertEqual(c["hand"], "right")
        # the user's own position is left alone
        mine = {"left": {"pos": [0.01, 0.02, 0.03], "rot": [1, 2, 3]}, "right": OLD_OFFSETS["right"]}
        json.dump({"offset": mine}, open(self.path, "w", encoding="utf-8"))
        c = Config(self.path)
        self.assertEqual(c["offset"]["left"], mine["left"])

    def test_watch_orientation(self):
        """Back of the wrist up, fingers right — the panel faces up and the text is level."""
        from slimewrist import mathx as M

        L = [[0, 0, -1, 0], [-1, 0, 0, 1.2], [0, 1, 0, -0.35]]
        P = M.compose(L, M.from_pose(DEFAULTS["offset"]["left"]["pos"], DEFAULTS["offset"]["left"]["rot"]))
        # 2.0: the default is a place set by hand in the headset, so not exactly axis-aligned:
        # the text still runs level, left to right
        self.assertTrue(all(abs(a - b) < 0.15 for a, b in zip(M.column(P, 0), [1, 0, 0], strict=True)))

    def test_palm_orientation(self):
        """Palm to the face, fingers up — the panel faces us and the text is level (both hands)."""
        from slimewrist import mathx as M

        # left: controller −Z up, thumb (+Y) left, palm (+X) towards us
        Lh = [[0, -1, 0, 0], [0, 0, -1, 1.4], [1, 0, 0, -0.3]]
        # right: −Z up, thumb right, palm (−X) towards us
        Rh = [[0, 1, 0, 0], [0, 0, -1, 1.4], [-1, 0, 0, -0.3]]
        for hand, H in (("left", Lh), ("right", Rh)):
            o = DEFAULTS["offset_palm"][hand]
            P = M.compose(H, M.from_pose(o["pos"], o["rot"]))
            for col, want in ((0, [1, 0, 0]), (1, [0, 1, 0]), (2, [0, 0, 1])):
                self.assertTrue(
                    all(abs(a - b) < 1e-6 for a, b in zip(M.column(P, col), want, strict=True)),
                    (hand, col, M.column(P, col)),
                )

    def test_save_is_atomic(self):
        c = Config(self.path)
        c.data["clock"] = False
        c.save()
        self.assertFalse(os.path.exists(self.path + ".tmp"))
        self.assertFalse(json.load(open(self.path, encoding="utf-8"))["clock"])


class TestModel(unittest.TestCase):
    def test_unknown_battery_sentinel_is_not_a_percentage(self):
        self.assertIsNone(valid_battery(255))
        self.assertIsNone(valid_battery(-1))
        self.assertEqual(valid_battery(99.4), 99)

    def test_body_order_and_names(self):
        m = Model(FakeCfg())
        ts = [tracker(1, B.RIGHT_FOOT), tracker(2, B.CHEST), tracker(3, B.HIP, name="Мой таз")]
        rows, _ = m.build(ts)
        self.assertEqual([r.name for r in rows], ["Грудь", "Мой таз", "Правая ступня"])
        m2 = Model(FakeCfg(order="name"))
        rows, _ = m2.build(ts)
        names = [r.name for r in rows]
        self.assertEqual(names, sorted(names, key=str.lower))

    def test_cold_start_bmi160(self):
        m = Model(FakeCfg())
        t0 = 1_000_000.0
        # The panel saw the tracker off, then switching on.
        m.build([tracker(1, temp=None, status=S.TrackerStatus.DISCONNECTED, updated=t0 - 1)], now=t0 - 1)
        rows, warns = m.build([tracker(1, temp=COLD_C - 3, updated=t0)], now=t0)
        self.assertIn("не трогать", rows[0].state)
        self.assertTrue(any("холодным" in w[1] for w in warns))
        rows, _ = m.build([tracker(1, temp=COLD_C - 3, updated=t0 + 31)], now=t0 + 31)
        self.assertEqual(rows[0].state, "вкл. холодным")
        # another sensor (not BMI160) — just «cold»
        m = Model(FakeCfg())
        m.build(
            [
                tracker(
                    1, temp=None, imu=S.ImuType.BMI270, status=S.TrackerStatus.DISCONNECTED, updated=t0 - 1
                )
            ],
            now=t0 - 1,
        )
        rows, warns = m.build([tracker(1, temp=COLD_C - 3, imu=S.ImuType.BMI270, updated=t0)], now=t0)
        self.assertIn("не трогать", rows[0].state)
        rows, _ = m.build([tracker(1, temp=COLD_C - 3, imu=S.ImuType.BMI270, updated=t0 + 31)], now=t0 + 31)
        self.assertEqual(rows[0].state, "холодный")

    def test_warmup_becomes_ready(self):
        m = Model(FakeCfg())
        t0 = 1_000_000.0
        m.build([tracker(1, temp=None, status=S.TrackerStatus.DISCONNECTED, updated=t0 - 1)], now=t0 - 1)
        state = None
        for i in range(0, int(MIN_WARMUP) + 300, 10):
            t = tracker(1, temp=25 + min(i, 200) / 100, updated=t0 + i)
            rows, _ = m.build([t], now=t0 + i)
            state = rows[0].state
            if i < 30:
                self.assertTrue(state.startswith("не трогать"), state)
            elif i < int(MIN_WARMUP):
                self.assertTrue(state.startswith("греется"), state)
        self.assertTrue(state.startswith("стабильно · "), state)

    def test_startup_hold_applies_to_bmi_and_lsm6dsv(self):
        t0 = 1_000_000.0
        for imu in (S.ImuType.BMI160, S.ImuType.LSM6DSV, S.ImuType.BMI270):
            m = Model(FakeCfg())
            m.build(
                [tracker(1, imu=imu, temp=None, status=S.TrackerStatus.DISCONNECTED, updated=t0 - 1)],
                now=t0 - 1,
            )
            rows, _ = m.build([tracker(1, imu=imu, updated=t0)], now=t0)
            self.assertIn("не трогать", rows[0].state)
            rows, _ = m.build([tracker(1, imu=imu, updated=t0 + 29)], now=t0 + 29)
            self.assertIn("не трогать", rows[0].state)
            rows, _ = m.build([tracker(1, imu=imu, updated=t0 + 31)], now=t0 + 31)
            if imu == S.ImuType.LSM6DSV:  # no warm-up: ready after the stillness count
                self.assertEqual(rows[0].state, "готов")
                self.assertTrue(rows[0].ready)
            else:
                self.assertTrue(rows[0].state.startswith("греется"), rows[0].state)

    def test_warmup_for_all_sensors_is_a_setting(self):
        t0 = 1_000_000.0
        m = Model(FakeCfg(warmup_all=True))
        m.build(
            [
                tracker(
                    1, imu=S.ImuType.ICM45686, temp=None, status=S.TrackerStatus.DISCONNECTED, updated=t0 - 1
                )
            ],
            now=t0 - 1,
        )
        m.build([tracker(1, imu=S.ImuType.ICM45686, updated=t0)], now=t0)
        rows, _ = m.build([tracker(1, imu=S.ImuType.ICM45686, updated=t0 + 31)], now=t0 + 31)
        self.assertTrue(rows[0].state.startswith("греется"), rows[0].state)
        self.assertFalse(rows[0].ready)

    def test_warmup_starts_when_tracker_appears(self):
        m = Model(FakeCfg())
        t0 = 1_000_000.0
        rows, _ = m.build([], now=t0)
        self.assertEqual(rows, [])
        rows, _ = m.build([tracker(1, updated=t0 + 5)], now=t0 + 5)
        self.assertIn("не трогать", rows[0].state)

    def test_warmup_not_fed_without_new_data(self):
        m = Model(FakeCfg())
        t = tracker(1, updated=123.0)
        for k in range(50):
            m.build([t], now=1000.0 + k)
        self.assertEqual(len(m.warm[(1, 0)].hist), 1)

    def test_offline_messages(self):
        off = S.TrackerStatus.DISCONNECTED
        m = Model(FakeCfg())
        _, warns = m.build([tracker(i, PARTS[i], status=off) for i in range(5)])
        self.assertEqual(len(warns), 1)
        self.assertIn("Ни один трекер", warns[0][1])
        m = Model(FakeCfg())
        _, warns = m.build([tracker(1, status=off), tracker(2, B.HIP)])
        self.assertEqual(warns[0][1], "Грудь: нет связи")
        m = Model(FakeCfg())
        ts = [tracker(i, PARTS[i], status=off) for i in range(4)] + [tracker(9, B.HEAD)]
        _, warns = m.build(ts)
        self.assertIn("Нет связи: 4", warns[0][1])

    def test_low_battery(self):
        m = Model(FakeCfg(low_battery=20))
        _, warns = m.build([tracker(1, batt=15), tracker(2, B.HIP, batt=21)])
        self.assertEqual([w[1] for w in warns], ["Грудь: заряд 15 %"])


class TestRender(unittest.TestCase):
    def check(self, img, regions):
        self.assertEqual(img.width, W)
        self.assertGreater(img.height, 100)
        # «reconnect» may appear twice: the header button and the empty-state button.
        ids = [r[1] for r in regions if r[1] != "reconnect"]
        self.assertEqual(len(ids), len(set(ids)), "повторяются кнопки")
        for (x0, y0, x1, y1), bid in regions:
            self.assertTrue(0 <= x0 < x1 <= img.width and 0 <= y0 < y1 <= img.height, (bid, x0, y0, x1, y1))

    def test_many_states(self):
        now = time.time()
        for n in (0, 1, 2, 3, 8, 12, 19):
            for connected in (True, False):
                for paused in (False, True):
                    for reset in (None, (S.ResetType.Full, now + 2.6), (S.ResetType.Mounting, now + 0.2)):
                        cfg = FakeCfg(clock=bool(n % 2))
                        ts = [
                            tracker(
                                i,
                                PARTS[i % len(PARTS)],
                                temp=None if i == 2 else 20 + i,
                                batt=None if i == 3 else (5 * i) % 101,
                                status=S.TrackerStatus.DISCONNECTED if i == 4 else S.TrackerStatus.OK,
                                name="Очень-очень длинное имя трекера номер " + str(i),
                            )
                            for i in range(n)
                        ]
                        rows, warns = Model(cfg).build(ts, now)
                        warns += [("red", "Длинное предупреждение " * 8)] * 5
                        img, regions = render(rows, warns, connected, paused, reset, cfg, now=now)
                        self.check(img, regions)
                        ids = {r[1] for r in regions}
                        self.assertIn("hide", ids)
                        self.assertIn("settings", ids)
                        if connected and any(row.state != "нет связи" for row in rows):
                            self.assertTrue({"full", "yaw", "mount", "feet", "pause"} <= ids)
                        else:
                            self.assertNotIn("full", ids)

    def test_highlight(self):
        cfg = FakeCfg()
        img, regions = render([], [], True, False, None, cfg)
        for box, _ in regions:
            im = img.copy()
            highlight(im, box, "hover")
            highlight(im, box, "flash")
            self.assertNotEqual(im.tobytes(), img.tobytes())
        highlight(img, (0, 0, 1, 1), "hover")  # a box that is too small — no error

    def test_render_speed(self):
        cfg = FakeCfg()
        rows, warns = Model(cfg).build([tracker(i, PARTS[i]) for i in range(10)])
        render(rows, warns, True, False, None, cfg)
        t = time.time()
        for _ in range(3):
            render(rows, warns, True, False, None, cfg)
        self.assertLess((time.time() - t) / 3, 0.25, "панель рисуется слишком медленно")


class TestSettings(unittest.TestCase):
    def test_render_all_modes(self):
        for mode in ("wrist", "always", "button"):
            cfg = FakeCfg(show_mode=mode)
            sizes = set()
            all_ids = []
            for tab in range(len(settings_page.TABS)):
                img, regions = settings_page.render_settings(cfg, tab=tab)
                sizes.add(img.size)
                ids = [r[1] for r in regions]
                self.assertEqual(len(ids), len(set(ids)))
                self.assertIn("nav_back", ids)
                self.assertIn(f"tab:{tab}", ids)
                all_ids += ids
            self.assertEqual(len(sizes), 1, "высота меняется между вкладками")
            self.assertEqual(any(i.startswith("set:button:") for i in all_ids), mode == "button")

    def test_every_control_applies(self):
        cfg = FakeCfg(show_mode="button")
        regions = []
        for tab in range(len(settings_page.TABS)):
            regions += settings_page.render_settings(cfg, tab=tab)[1]
        for _, rid in regions:
            if ":" not in rid:  # «Назад», «Переместить» are not settings
                continue
            before = copy.deepcopy(cfg.data)
            settings_page.apply(cfg, rid)
            kind, key, *rest = rid.split(":")
            if kind == "set":
                self.assertEqual(cfg.data[key], rest[0])
            elif kind == "tog":
                self.assertNotEqual(cfg.data[key], before[key])

    def test_steps_clamped(self):
        cfg = FakeCfg()
        for _ in range(50):
            settings_page.apply(cfg, "step:width_m:+")
            settings_page.apply(cfg, "step:wrist_angle:-")
            settings_page.apply(cfg, "step:low_battery:+")
        self.assertEqual(cfg.data["width_m"], 0.20)
        self.assertEqual(cfg.data["wrist_angle"], 30)
        self.assertEqual(cfg.data["low_battery"], 50)
        for _ in range(40):
            settings_page.apply(cfg, "step:shift_cm:-")
            settings_page.apply(cfg, "step:tilt_deg:+")
        self.assertEqual((cfg.data["shift_cm"], cfg.data["tilt_deg"]), (-15, 60))
        for _ in range(50):
            settings_page.apply(cfg, "step:width_m:-")
        self.assertEqual(cfg.data["width_m"], 0.08)
        self.assertNotIn("0.0800000", repr(cfg.data["width_m"]))

    def test_no_save_when_same(self):
        cfg = FakeCfg(hand="left")
        self.assertFalse(settings_page.apply(cfg, "set:hand:left"))
        self.assertEqual(cfg.saved, 0)
        self.assertTrue(settings_page.apply(cfg, "set:hand:right"))
        self.assertEqual(cfg.saved, 1)


class TestHandMirror(unittest.TestCase):
    """The panel sits in the same place on either hand: the right pose mirrors the left."""

    def test_defaults_are_mirror_images(self):
        from slimewrist.config import mirror_offset

        for key in ("offset", "offset_palm"):
            got = mirror_offset(DEFAULTS[key]["left"])
            want = DEFAULTS[key]["right"]
            from slimewrist import mathx as M

            a = M.from_pose(got["pos"], got["rot"])
            b = M.from_pose(want["pos"], want["rot"])
            for i in range(3):
                for j in range(4):
                    self.assertAlmostEqual(a[i][j], b[i][j], places=3)

    def test_switching_hand_carries_a_moved_panel(self):
        cfg = FakeCfg()
        cfg.data["offset"]["left"] = {"pos": [-0.05, 0.02, 0.12], "rot": [10, 80, 170]}
        self.assertTrue(settings_page.apply(cfg, "set:hand:right"))
        from slimewrist.config import mirror_offset

        self.assertEqual(cfg.data["offset"]["right"], mirror_offset(cfg.data["offset"]["left"]))

    def test_a_hand_keeps_its_own_place(self):
        """A place set on the right hand itself survives switching hands back and forth."""
        cfg = FakeCfg()
        own = {"pos": [0.06, -0.02, 0.1], "rot": [5, -80, 170], "own": True}
        cfg.data["offset"]["right"] = dict(own)
        self.assertTrue(settings_page.apply(cfg, "set:hand:right"))
        self.assertEqual(cfg.data["offset"]["right"], own)


class TestResizeByCorner(unittest.TestCase):
    """Pulling the corner makes the panel wider and taller while its top-left corner stays put."""

    def _overlay(self):
        from slimewrist import mathx as M
        from slimewrist.overlay import WristOverlay as Overlay

        ov = Overlay.__new__(Overlay)
        ov.cfg = FakeCfg()
        ov.size = (700, 423)
        ov.move_mode = True
        ov.hover_point = (690, 415)
        ov.corner_hover = True  # the ray is on the size handle outside the corner
        ov.rel_override = None
        ov.resize = None
        ov.layout_changed = False
        ov.material = None
        ov.handles = [1, 2]
        ov.hl_placed = {}
        ov.log = lambda *_: None
        ov.cfg.save = lambda: None

        class FakeOv:
            def setOverlayTransformTrackedDeviceRelative(self, *a):
                pass

        ov.ov = FakeOv()
        return ov, M

    def test_corner_pull_grows_and_keeps_the_top_left(self):
        ov, M = self._overlay()
        self.assertTrue(ov._at_corner())
        hand = M.from_pose([0, 0, 0], [0, 0, 0])
        anchor_before = ov._top_left()
        start = M.compose(hand, M.compose(anchor_before, M.from_pose([0.1, -0.07, 0.05], [0, 0, 0])))
        ov._start_resize(hand, start)
        # the hand moves 5 cm right and 3 cm down in the panel's plane
        moved = M.compose(hand, M.compose(anchor_before, M.from_pose([0.15, -0.10, 0.05], [0, 0, 0])))
        ov._resizing(hand, moved, 3)
        scale = float(ov.cfg.data["width_m"]) / 700
        self.assertAlmostEqual(ov.cfg.data["layout_w"], round(700 + 0.05 / scale), delta=1)
        self.assertAlmostEqual(ov.cfg.data["layout_h"], round(423 + 0.03 / scale), delta=1)
        self.assertTrue(ov.layout_changed)
        ov.size = (ov.cfg.data["layout_w"], ov.cfg.data["layout_h"])  # the new picture arrived
        ov._resizing(hand, moved, 3)
        after = ov._top_left()
        for i in range(3):
            self.assertAlmostEqual(after[i][3], anchor_before[i][3], places=5)

    def test_width_is_limited(self):
        ov, M = self._overlay()
        hand = M.from_pose([0, 0, 0], [0, 0, 0])
        a = ov._top_left()
        ov._start_resize(hand, M.compose(a, M.from_pose([0.1, -0.07, 0], [0, 0, 0])))
        ov._resizing(hand, M.compose(a, M.from_pose([-0.5, 0.5, 0], [0, 0, 0])), 3)  # pushed inwards
        self.assertEqual(ov.cfg.data["layout_w"], 700)
        ov._resizing(hand, M.compose(a, M.from_pose([2.0, -2.0, 0], [0, 0, 0])), 3)  # far out
        self.assertEqual(ov.cfg.data["layout_w"], 1100)
        self.assertEqual(ov.cfg.data["layout_h"], 1400)


class TestPanelLayoutSize(unittest.TestCase):
    """A wider or taller panel draws at that size on every page; the standard size is unchanged."""

    def test_sizes(self):
        from slimewrist import demo, wrist_panel

        for page in ("main", "settings", "move", "notify"):
            p = demo.build_panel()
            if page != "main":
                p.page = page
            base = p.draw(force=True)
            self.assertEqual(base.width, 700)
            p = demo.build_panel()
            if page != "main":
                p.page = page
            p.cfg.data["layout_w"], p.cfg.data["layout_h"] = 1000, 1200
            img = p.draw(force=True)
            # the height is that of the tallest page (the move page); the others grow by the same
            # amount, not up to it
            extra = 1200 - wrist_panel.FULL_NATURAL
            self.assertEqual(img.width, 1000, page)
            if page == "move":
                self.assertEqual(img.height, 1200)
            else:
                self.assertGreaterEqual(img.height, base.height + extra - 2, page)
                self.assertLess(img.height, 1200, page)
        self.assertEqual(wrist_panel.grid_cols(700), 4)
        self.assertEqual(wrist_panel.grid_cols(1100), 6)


class TestMath(unittest.TestCase):
    def test_pose_roundtrip_and_inverse(self):
        import random

        from slimewrist import mathx as M

        rnd = random.Random(5)
        cases = [[10, 90, 20], [10, -90, 20]] + [
            [rnd.uniform(-180, 180), rnd.uniform(-90, 90), rnd.uniform(-180, 180)] for _ in range(500)
        ]
        for r in cases:
            p = [rnd.uniform(-1, 1) for _ in range(3)]
            m = M.from_pose(p, r)
            m2 = M.from_pose(*M.to_pose(m))
            self.assertTrue(all(abs(m[i][j] - m2[i][j]) < 1e-6 for i in range(3) for j in range(4)), r)
            ident = M.compose(M.inverse(m), m)
            self.assertTrue(all(abs(ident[i][j] - (i == j)) < 1e-9 for i in range(3) for j in range(4)))


class TestMotion(unittest.TestCase):
    """The design's transitions and animations (``motion``)."""

    def test_value_moves_to_a_new_target_and_snaps_small_changes(self):
        from slimewrist.motion import Motion

        m = Motion()
        m.begin(0.0)
        self.assertEqual(m.value("x", 0.0, 0.5), 0.0)
        m.begin(1.0)
        self.assertEqual(m.value("x", 1.0, 0.5), 0.0)  # starts from where it was
        m.begin(1.25)
        mid = m.value("x", 1.0, 0.5)
        self.assertTrue(0.3 < mid < 1.0, mid)
        self.assertTrue(m.busy(1.25))
        m.begin(2.0)
        self.assertEqual(m.value("x", 1.0, 0.5), 1.0)
        self.assertFalse(m.busy(2.0))
        m.begin(3.0)
        self.assertEqual(m.value("x", 1.01, 0.5), 1.01)  # live data: no animation

    def test_pulse_and_notice_timing(self):
        from slimewrist import notices
        from slimewrist.motion import pulse_level

        self.assertAlmostEqual(pulse_level(0.0, 1.4, 0.45), 1.0)
        self.assertAlmostEqual(pulse_level(0.7, 1.4, 0.45), 0.45)
        self.assertEqual(notices.bar_left(0.2), 1.0)
        self.assertEqual(notices.bar_left(5.6), 0.0)
        self.assertAlmostEqual(notices.bar_left(0.3 + (5.52 - 0.3) / 2), 0.5)

    def test_picking_moves_the_arrow_instead_of_a_transition(self):
        p = make_panel(FakeCfg(), FakeClient([tracker(1), tracker(2)]))
        p.draw(force=True)
        p.press(TestPanel.center(None, p, "pick:1"))
        p.draw()
        self.assertIsNone(p.anim)
        self.assertTrue(p.tween)  # the arrow and the glow slide over


class TestStripsAndLanguage(unittest.TestCase):
    def test_a_redrawn_strip_matches_the_whole_page(self):
        """A moving bar redraws only its rows; the picture must be the same as a whole drawing."""
        import time as _t

        from PIL import ImageChops

        from slimewrist.demo import build_panel

        p = build_panel()
        p.draw(force=True)

        def press(bid):
            box = next(b for b, r in p.regions if r == bid)
            p.press(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2))
            for _ in range(200):
                p.draw()
                if not (p.anim or p.tween):
                    break
                _t.sleep(0.005)

        press("expand")
        press("pick:3")
        press("pick:0")
        a, regions = p.base.copy(), list(p.regions)
        p.content_key = None
        p.draw(force=True)
        self.assertIsNone(ImageChops.difference(a, p.base).getbbox())
        self.assertEqual(regions, p.regions)

    def test_language_page_saves_the_choice(self):
        cfg = FakeCfg()
        cfg.data["lang"] = "auto"
        self.assertTrue(settings_page.apply(cfg, "lang:pt-BR"))
        self.assertEqual(cfg.data["lang"], "pt-BR")
        self.assertFalse(settings_page.apply(cfg, "lang:xx"))
        img, regions = settings_page.render_lang(cfg)
        ids = [r for _b, r in regions]
        self.assertIn("lang:auto", ids)
        self.assertIn("lang:zh-Hans", ids)
        self.assertIn("restart", ids)  # pt-BR is not the running language


class TestPanel(unittest.TestCase):
    def center(self, p, bid):
        for (x0, y0, x1, y1), b in p.regions:
            if b == bid:
                return ((x0 + x1) / 2, (y0 + y1) / 2)
        raise AssertionError("нет кнопки " + bid)

    def test_caching_and_hover(self):
        p = make_panel(FakeCfg(), FakeClient([tracker(1)]))
        a = p.draw(force=True)
        self.assertIsNotNone(a)
        p.endless = None  # a tracker that must lie still pulses (its own frames); caching is about the rest
        self.assertIsNone(p.draw())  # nothing changed — no redraw
        xy = self.center(p, "yaw")
        h = p.draw(xy)
        self.assertIsNotNone(h)
        self.assertNotEqual(h.tobytes(), a.tobytes())
        base = p.base
        self.assertIsNone(p.draw(xy))
        self.assertIs(p.base, base)  # hover does not redraw the whole panel

    def test_buttons_route(self):
        cl = FakeClient([tracker(1)])
        p = make_panel(FakeCfg(), cl)
        p.draw(force=True)
        for bid in ("full", "yaw", "mount", "feet", "pause"):
            p.press(self.center(p, bid))
        self.assertEqual(cl.calls, ["full", "yaw", "mount", "feet", ("pause", True)])
        hidden = []
        p.press(self.center(p, "hide"), hide_cb=lambda: hidden.append(1))
        self.assertEqual(hidden, [])  # 2.0: wrist mode folds the panel into the pill
        self.assertEqual(p.page, "pill")
        p.draw()
        p.press(self.center(p, "show_panel"))
        self.assertEqual(p.page, "main")
        p.draw()
        p.cfg.data["show_mode"] = "button"
        p.press(self.center(p, "hide"), hide_cb=lambda: hidden.append(1))
        self.assertEqual(hidden, [1])  # «Кнопка»: hidden completely
        self.assertIsNone(p.press((-5, -5)))

    def test_settings_page_flow(self):
        cfg = FakeCfg()
        p = make_panel(cfg, FakeClient([tracker(1)]))
        p.draw(force=True)
        p.press(self.center(p, "settings"))
        self.assertEqual(p.page, "settings")
        s = p.draw()
        self.assertIsNotNone(s)
        p.press(self.center(p, "tab:2"))
        p.draw()
        self.assertEqual(p.settings_tab, 2)
        self.assertFalse(any(b in ("tog:ray", "tog:poke") for _, b in p.regions))  # ray only, no switches
        p.press(self.center(p, "set:vr_panel:expanded"))
        p.draw()
        self.assertEqual(cfg["vr_panel"], "expanded")
        from slimewrist.settings_page import rows_for

        self.assertTrue(all(len(rows) <= 4 for _, rows in rows_for(cfg)))  # every tab fits without scrolling
        p.press(self.center(p, "tab:0"))
        p.draw()
        p.press(self.center(p, "set:hand:right"))
        self.assertEqual(cfg["hand"], "right")
        p.draw()
        p.press(self.center(p, "nav_back"))  # «← Назад» in the bottom row
        self.assertEqual(p.page, "main")
        p.press(self.center(p, "settings"))
        p.draw()  # the gear opens the settings...
        self.assertEqual(p.page, "settings")
        p.press(self.center(p, "settings"))  # ...and closes them again
        self.assertEqual(p.page, "main")
        self.assertIsNotNone(p.draw())

    def test_back_returns_where_the_page_was_opened(self):
        cfg = FakeCfg()
        p = make_panel(cfg, FakeClient([tracker(1)]))
        p.draw(force=True)
        p.page = "settings"
        p.page = "summary"  # opened from the settings
        p.do_command("nav_back", None)
        self.assertEqual(p.page, "settings")
        p.page = "move"
        p.do_command("nav_back", None)
        self.assertEqual(p.page, "settings")
        p.do_command("nav_back", None)
        self.assertEqual(p.page, "main")

    def test_notify_page_flow(self):
        cfg = FakeCfg()
        p = make_panel(cfg, FakeClient([tracker(1)]))
        p.draw(force=True)
        p.press(self.center(p, "settings"))
        p.draw()
        p.press(self.center(p, "tab:3"))
        p.draw()
        p.press(self.center(p, "notify_page"))
        p.draw()
        self.assertEqual(p.page, "notify")
        p.press(self.center(p, "set:notify_pos:top_right"))
        p.draw()
        self.assertEqual(cfg["notify_pos"], "top_right")
        self.assertTrue(p.test_notice)  # moving it shows where it lands
        p.press(self.center(p, "set:notify_size:l"))
        p.draw()
        self.assertEqual(cfg["notify_size"], "l")
        p.press(self.center(p, "nav_back"))  # back one level: the settings
        p.draw()
        self.assertEqual(p.page, "settings")

    def test_move_page_flow(self):
        cfg = FakeCfg()
        cfg.data["offset"]["left"] = {"pos": [0.1, 0.1, 0.1], "rot": [1, 2, 3]}
        cfg.data["shift_cm"] = 4
        p = make_panel(cfg, FakeClient([tracker(1)]))
        p.draw(force=True)
        p.press(self.center(p, "settings"))
        p.draw()
        p.press(self.center(p, "move"))
        p.draw()
        self.assertEqual(p.page, "move")
        p.press(self.center(p, "move_reset"))
        p.draw()
        self.assertEqual(cfg["offset"]["left"], DEFAULTS["offset"]["left"])
        cfg.data["side"] = "palm"
        cfg.data["offset_palm"]["left"] = {"pos": [0.2, 0.2, 0.2], "rot": [0, 0, 0]}
        p.press(self.center(p, "move_reset"))
        p.draw()
        self.assertEqual(cfg["offset_palm"]["left"], DEFAULTS["offset_palm"]["left"])
        self.assertEqual(cfg["shift_cm"], 0)
        p.press(self.center(p, "nav_back"))
        p.draw()
        self.assertEqual(p.page, "settings")

    def test_bad_config_value_does_not_crash(self):
        from slimewrist.config import validate

        cfg = FakeCfg(width_m="большая", hand="середина", clock="да", offset={"left": 5})
        bad = validate(cfg.data)
        self.assertEqual(set(bad), {"width_m", "hand", "clock", "offset.left", "offset.right"})
        self.assertEqual(cfg.data["width_m"], DEFAULTS["width_m"])
        p = make_panel(cfg, FakeClient())
        p.page = "settings"
        p.draw(force=True)
        p.press(self.center(p, "step:width_m:+"))  # the error is logged and the program keeps running

    def test_flash_expires(self):
        p = make_panel(FakeCfg(), FakeClient([tracker(1)]))
        p.draw(force=True)
        p.press(self.center(p, "full"))
        self.assertIsNotNone(p.draw())
        p.flash_until = 0
        self.assertIsNotNone(p.draw())
        self.assertIsNone(p.flash)


class TestWs(unittest.TestCase):
    def test_xor(self):
        for n in (0, 1, 3, 4, 5, 127, 70000):
            d, m = os.urandom(n), os.urandom(4)
            self.assertEqual(_xor(d, m), bytes(c ^ m[i % 4] for i, c in enumerate(d)))


if __name__ == "__main__":
    unittest.main()
