"""Панель на запястье в SteamVR (OpenVR Overlay).

Панель «приклеена» к контроллеру выбранной руки — на тыльной стороне запястья, как часы.
Режимы показа:
  wrist  — видна, когда повернул запястье к лицу (как смотрят на часы);
  always — видна всегда;
  button — показать/скрыть двойным нажатием кнопки контроллера.

Нажатия другим контроллером:
  палец — поднести кончик контроллера к кнопке и «ткнуть»;
  луч   — навести луч (как у SteamVR) и нажать курок.
Кончик и направление луча берём у самого SteamVR (компонент «tip» модели контроллера),
поэтому точка-курсор стоит там же, куда показывает луч SteamVR.

Подсветка кнопки и курсор — отдельные маленькие оверлеи: большая картинка панели при
наведении не перезагружается, поэтому панель не мерцает.
"""
import ctypes
import math
import os
import tempfile
import time

import openvr

from . import mathx as M
from .config import offset_key

BUTTONS = {  # старые (legacy) номера кнопок OpenVR
    "menu": openvr.k_EButton_ApplicationMenu,   # B / Y на Index и Quest, «меню» на Vive
    "grip": openvr.k_EButton_Grip,
    "a": openvr.k_EButton_A,
    "trigger": openvr.k_EButton_SteamVR_Trigger,
}
TRIGGER_BIT = openvr.k_EButton_SteamVR_Trigger
GRIP_BIT = openvr.k_EButton_Grip
PLANE = 0.010            # «поверхность» кнопки для пальца — 1 см перед панелью
POKE_NEAR = 0.05         # ближе этого к панели — режим пальца, дальше — луч
RAY_MAX = 1.5            # дальше этого луч не засчитываем


class WristOverlay:
    def __init__(self, cfg, log=print):
        self.cfg, self.log = cfg, log
        self.sys = openvr.init(openvr.VRApplication_Overlay)
        self.ov = openvr.VROverlay()
        # Runtime загрузка асинхронна: скрытый буфер становится активным только
        # по VREvent_ImageLoaded. Пока SteamVR занят, сохраняем прежнюю картинку.
        self.handles = [self.ov.createOverlay("slimewrist.panel", "SlimeWrist — панель на запястье"),
                        self.ov.createOverlay("slimewrist.panel.b", "SlimeWrist — панель (буфер)")]
        self.active = 0
        self.pending_image = self.queued_image = None
        self.presented_regions = ()
        self._raw_buffers = {}
        self._file_uploads = {}
        self._aux_queued = {}
        self._slow_images = 0
        self._image_wait_logged = False
        self._last_tracking_valid = float("-inf")
        self._facing_candidate = None
        self.has_image = [False, False]
        for h in self.handles:
            self.ov.setOverlaySortOrder(h, 10)
        self.poses = (openvr.TrackedDevicePose_t * openvr.k_unMaxTrackedDeviceCount)()
        self.tmpdir = tempfile.mkdtemp(prefix="slimewrist_")
        self.flip = 0
        self.raw_ok = True
        self.size = (600, 800)
        self.visible = False
        self.user_hidden = False      # нажали «Скрыть панель»
        self.toggled = False          # режим button: включена ли панель
        self.last_press = 0.0
        self.btn_prev = False
        self.trig_prev = False
        self.poke_prev_z = None
        self.poke_prev_xy = None
        self.poke_cool = 0.0
        self.hover_point = None
        self.mouse = None             # (x, y) от луча SteamVR (режим laser) в пикселях
        self.mouse_click = False
        self.attached_to = None
        self.hand = None
        self.tips = {}                # устройство -> матрица «кончика» в координатах контроллера
        self.cursor = self.beam = None
        self.cursor_on = self.beam_on = False
        self.hl_pool = {}             # (ширина, высота, вид) -> оверлей подсветки
        self.hl_placed = {}           # оверлей -> где он сейчас стоит
        self.hl_cur = None            # какая подсветка сейчас видна
        self.hl_enabled = True
        self.beam_tex = None
        self.notification = None
        self._notification_until = 0.0
        self._notification_seen = set()
        self._notification_active = set()
        self.hl_placed.clear()
        self._was_facing = True
        self.move_mode = False        # режим «переместить панель рукой»
        self.grab = None              # пока держим: где панель относительно хватающего контроллера
        self.grip_prev = False
        self.rel_override = None      # положение во время перетаскивания (до сохранения)
        self.material=None
        self.material_attempted=False
        try:
            self._make_cursor()
            self.beam = self.ov.createOverlay("slimewrist.beam", "SlimeWrist — луч")
            self.ov.setOverlaySortOrder(self.beam, 13)
        except Exception as e:          # без курсора и подсветки панель всё равно работает
            log(f"Курсор/подсветка недоступны: {e}")
        try:
            self._make_notification()
        except Exception as e:
            log(f"Уведомления VR недоступны: {e}")
        self.apply_config(cfg)

    @property
    def handle(self):
        return self.handles[self.active]

    # ---------- настройки ----------
    def apply_config(self, cfg):
        self.cfg = cfg
        # The optional material samples the scene into the panel texture itself;
        # it never creates a second visible background overlay.
        if cfg.get('vr_background','solid')=='soft' and not getattr(self,'material_attempted',False):
            self.material_attempted=True
            try:
                from .vr_material import VRAmbient
                self.material=VRAmbient(self)
            except Exception as exc:
                self.log(f'Адаптивный градиент VR недоступен: {exc}. Использую обычный фон.')
        material=getattr(self,'material',None)
        if material is not None:material.configure()
        cfg.gpu_material=False
        if cfg.get('vr_background','solid')!='soft':
            cfg._ambient_field=None
        cfg._ambient_revision=getattr(cfg,'_ambient_revision',0)+1
        laser = bool(cfg.get('laser', False))
        for h in self.handles:
            self.ov.setOverlayWidthInMeters(h, float(cfg["width_m"]))
            self.ov.setOverlayInputMethod(
                h, openvr.VROverlayInputMethod_Mouse if laser else openvr.VROverlayInputMethod_None)
            try:
                self.ov.setOverlayFlag(h, openvr.VROverlayFlags_MakeOverlaysInteractiveIfVisible, laser)
            except Exception:
                pass
        self.attached_to = None       # переприкрепить с новым смещением
        self.hl_placed.clear()
        if self.grab is None:
            self.rel_override = None

    def hand_role(self, other=False):
        left = self.cfg.get("hand", "left") == "left"
        if other:
            left = not left
        return openvr.TrackedControllerRole_LeftHand if left else openvr.TrackedControllerRole_RightHand

    def set_input_lock(self,locked,unlock_box):
        self.input_locked=bool(locked);self.unlock_box=unlock_box
        if locked:
            self.move_mode=False;self.grab=None;self.rel_override=None

    def _allowed_press(self,point):
        if not point:return False
        if not getattr(self,'input_locked',False):return True
        box=getattr(self,'unlock_box',None)
        return bool(box and box[0]<=point[0]<=box[2] and box[1]<=point[1]<=box[3])

    def rel_matrix(self):
        """Где панель относительно контроллера: смещение из config + сдвиг вдоль руки + наклон."""
        if self.rel_override is not None:
            return self.rel_override
        h = "left" if self.cfg.get("hand", "left") == "left" else "right"
        o = self.cfg[offset_key(self.cfg)][h]
        base = M.from_pose(o["pos"], o["rot"])
        shift = float(self.cfg.get("shift_cm", 0)) / 100.0
        # ось X панели у левой руки смотрит к пальцам, у правой — к локтю
        sx = shift if h == "left" else -shift
        tilt = float(self.cfg.get("tilt_deg", 0))
        return M.compose(base, M.from_pose([sx, 0, 0], [tilt, 0, 0]))

    # ---------- картинки ----------
    def set_image(self, img, regions=()):
        """Stage one frame; keep the currently displayed image until ImageLoaded.

        SetOverlayRaw/FromFile return before the runtime finishes loading. Never
        use a timer to assume readiness. Under load retain only one newer frame.
        """
        item = (img, tuple(regions))
        if self.pending_image is not None:
            self.queued_image = item
            return
        self._begin_image(*item)

    def _begin_image(self, img, regions):
        new = 1-self.active if self.has_image[self.active] else self.active
        self.pending_image = (new, img.size, regions, time.monotonic())
        self._image_wait_logged = False
        try:
            self._upload(self.handles[new], img)
        except Exception:
            self.pending_image = None
            raise

    def _image_event(self, handle, succeeded):
        self._raw_buffers.pop(handle, None)
        files=getattr(self,"_file_uploads",{}).get(handle,[])
        if files:
            path=files.pop(0)
            try:os.remove(path)
            except OSError:pass
        if handle not in self.handles:
            queued=getattr(self,"_aux_queued",{}).pop(handle,None)
            if queued is not None:self._upload(handle,queued)
            return
        pending = self.pending_image
        if pending is None or self.handles[pending[0]] != handle:
            return
        new, size, regions, started = pending
        self.pending_image = None
        if succeeded:
            old = self.active
            material = getattr(self, 'material', None)
            if material is not None:
                material.resize(size)
            self.size = size
            self.has_image[new] = True
            self.ov.setOverlaySortOrder(self.handles[new], 10)
            if old != new:
                self.ov.setOverlaySortOrder(self.handles[old], 9)
            ms = openvr.HmdVector2_t()
            ms.v[0], ms.v[1] = float(size[0]), float(size[1])
            self.ov.setOverlayMouseScale(self.handles[new], ms)
            self.active = new
            self.presented_regions = regions
            # Show a confirmed texture before retiring the old one; never stack
            # translucent panels for an arbitrary 100 ms while the scene stalls.
            if self.visible:
                self.ov.showOverlay(self.handles[new])
            if old != new:
                self.ov.hideOverlay(self.handles[old])
            self.hl_placed.clear()
            self.set_highlight(None,None)
            self.preload_highlights(regions)
            elapsed = time.monotonic()-started
            if elapsed > .25 and self._slow_images < 5:
                self._slow_images += 1
                self.log(f'VR: загрузка кадра заняла {elapsed:.2f} с; до подтверждения сохранён предыдущий кадр.')
        else:
            self.log('VR: SteamVR отклонил новый кадр; предыдущая картинка сохранена.')
        queued, self.queued_image = self.queued_image, None
        if queued is not None:
            self._begin_image(*queued)

    def _check_image_wait(self):
        if (self.pending_image is not None and not self._image_wait_logged
                and time.monotonic()-self.pending_image[3] > 2.):
            self._image_wait_logged = True
            self.log('VR: ожидаю подтверждения загрузки кадра от SteamVR; не скрываю предыдущий кадр.')

    def needs_frame(self):
        """Recover a panel whose first texture was rejected or lost by SteamVR."""
        return (not self.has_image[self.active]
                and self.pending_image is None
                and self.queued_image is None)

    def _tracking_missing(self):
        """Ignore a brief pose dropout visually, but never accept stale input."""
        self._cursor()
        self._beam()
        self.set_highlight(None,None)
        self.hover_point = self.mouse = None
        self.mouse_click = False
        self.trig_prev = True
        self.poke_prev_z = self.poke_prev_xy = None
        if time.monotonic()-getattr(self,'_last_tracking_valid',float('-inf')) > .20:
            self._show(False)

    def _wrist_visible(self, facing):
        """Debounce angle/distance threshold jitter, without delaying explicit hide."""
        now = time.monotonic()
        if facing == self.visible:
            self._facing_candidate = None
            return facing
        candidate = getattr(self,'_facing_candidate',None)
        if candidate is None or candidate[0] != facing:
            self._facing_candidate = (facing,now)
            return self.visible
        return facing if now-candidate[1] >= (.05 if facing else .12) else self.visible


    def _upload(self, handle, img):
        """Сначала напрямую из памяти (быстро, без диска); если SteamVR откажет — через PNG-файл."""
        if handle not in self.handles and (handle in self._raw_buffers or self._file_uploads.get(handle)):
            self._aux_queued[handle]=img
            return
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        if self.raw_ok:
            try:
                data = img.tobytes()          # RGBA, 4 байта на пиксель
                buf = (ctypes.c_char * len(data)).from_buffer_copy(data)
                self._raw_buffers[handle] = buf
                self.ov.setOverlayRaw(handle, buf, img.size[0], img.size[1], 4)
                return
            except Exception as e:
                self.raw_ok = False
                self.log(f"SteamVR не принял картинку напрямую ({e}), перехожу на файлы")
        self.flip += 1
        path = os.path.join(self.tmpdir, f"img-{handle}-{self.flip}.png")
        img.save(path, compress_level=1)
        self._file_uploads.setdefault(handle,[]).append(path)
        self.ov.setOverlayFromFile(handle, path)

    def _make_notification(self):
        """Create a small non-interactive head-relative notification layer.

        It is independent from the wrist panel, so a head turn or upside-down
        pose cannot move the notice out of view. The overlay is narrow and
        short-lived to keep the game view unobstructed.
        """
        self.notification = self.ov.createOverlay('slimewrist.notification', 'SlimeWrist — уведомления')
        self.ov.setOverlaySortOrder(self.notification, 20)
        self.ov.setOverlayInputMethod(self.notification, openvr.VROverlayInputMethod_None)
        self.ov.setOverlayWidthInMeters(self.notification, 0.46)
        self.ov.setOverlayAlpha(self.notification, 0.96)
        self._place_notification()

    def _place_notification(self):
        handle = getattr(self, 'notification', None)
        if handle is None:
            return
        mat = openvr.HmdMatrix34_t()
        # SteamVR/OpenVR coordinates: below the HMD and about one metre ahead.
        # The narrow width and low position keep the central game view clear.
        values = ((1., 0., 0., 0.), (0., 1., 0., -0.34), (0., 0., 1., -0.95))
        for i in range(3):
            for j in range(4):
                mat.m[i][j] = values[i][j]
        self.ov.setOverlayTransformTrackedDeviceRelative(
            handle, openvr.k_unTrackedDeviceIndex_Hmd, mat)

    def _notification_image(self, title, detail, color):
        from .panel import Canvas, COL, font
        cv = Canvas(640, 88)
        cv.rr((2, 2, 638, 86), 10, fill=(24, 31, 44, 245), outline=(255, 255, 255, 22))
        cv.circle(24, 44, 6, fill=color)
        cv.text((336, 31), cv.fit(title, font(16, 'semibold'), 560), font(16, 'semibold'), COL['ink'], anchor='mm')
        cv.text((336, 58), cv.fit(detail, font(13), 560), font(13), COL['muted'], anchor='mm')
        return cv.final()

    def update_notifications(self, rows):
        """Show only newly raised important conditions; never spam each telemetry tick."""
        now = time.monotonic()
        active = {}
        low = int(self.cfg.get('low_battery', 20))
        for row in rows or ():
            key_name = row.name or 'Трекер'
            if row.state == 'нет связи':
                active[f'link:{key_name}'] = ('Нет связи', key_name, (244, 149, 152, 255), 0)
            elif row.t.battery is not None and row.t.battery <= low:
                active[f'battery:{key_name}'] = ('Низкий заряд', f'{key_name} · {row.t.battery} %', (240, 193, 122, 255), 1)
            elif getattr(row, 'thermal_phase', '') == 'adjusting':
                active[f'thermal:{key_name}'] = ('Температура меняется', f'{key_name} · дайте датчику стабилизироваться', (240, 193, 122, 255), 2)
        keys = set(active)
        self._notification_seen.intersection_update(keys)
        new = [key for key in keys - self._notification_seen]
        self._notification_seen.update(keys)
        self._notification_active = keys
        if self.notification is None:
            return
        if self._notification_until and now >= self._notification_until:
            self.ov.hideOverlay(self.notification)
            self._notification_until = 0.0
        if new:
            key = min(new, key=lambda value: active[value][3])
            title, detail, color, _ = active[key]
            self._upload(self.notification, self._notification_image(title, detail, color))
            self._place_notification()
            self.ov.showOverlay(self.notification)
            self._notification_until = now + 6.0

    def _make_cursor(self):
        from PIL import Image, ImageDraw
        self.cursor = self.ov.createOverlay("slimewrist.cursor", "SlimeWrist — курсор")
        self.ov.setOverlaySortOrder(self.cursor, 12)
        n = 64
        im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # маленькая светлая точка с мягким краем — как у луча SteamVR
        d.ellipse((4, 4, n - 5, n - 5), fill=(170, 215, 255, 90))
        d.ellipse((14, 14, n - 15, n - 15), fill=(235, 245, 255, 255))
        self._upload(self.cursor, im)

    def _place(self, handle, x, y, z, width):
        """Поставить маленький оверлей в точку (x, y) панели (метры), чуть перед ней."""
        m = M.compose(self.rel_matrix(), M.from_pose([x, y, z], [0, 0, 0]))
        mat = openvr.HmdMatrix34_t()
        for i in range(3):
            for j in range(4):
                mat.m[i][j] = m[i][j]
        self.ov.setOverlayWidthInMeters(handle, width)
        self.ov.setOverlayTransformTrackedDeviceRelative(handle, self.hand, mat)

    def _px_to_m(self, px, py):
        w = float(self.cfg["width_m"])
        h = w * self.size[1] / self.size[0]
        return (px / self.size[0] - 0.5) * w, (0.5 - py / self.size[1]) * h

    def _hl_overlay(self, w, h, kind):
        """Готовый оверлей подсветки нужного размера: создаётся и загружается один раз,
        дальше при наведении его только двигают и показывают — без загрузки картинки."""
        key = (int(w), int(h), kind)
        hd = self.hl_pool.get(key)
        if hd is None:
            if len(self.hl_pool) >= 48:          # на всякий случай не плодим бесконечно
                return None
            from .panel import highlight_image
            hd = self.ov.createOverlay(f"slimewrist.hl.{key[0]}x{key[1]}.{kind}", "SlimeWrist — подсветка")
            self.ov.setOverlaySortOrder(hd, 11)
            self._upload(hd, highlight_image(key[0], key[1], kind))
            self.hl_pool[key] = hd
        return hd

    def preload_highlights(self, regions):
        """Заранее приготовить подсветку для всех кнопок текущего экрана (вызывается после смены картинки)."""
        if not self.hl_enabled:
            return
        for (x0, y0, x1, y1), _ in regions:
            for kind in ("hover", "flash"):
                try:
                    self._hl_overlay(x1 - x0, y1 - y0, kind)
                except Exception as e:
                    self.log(f"Подсветка недоступна: {e}")
                    self.hl_enabled = False
                    return

    def set_highlight(self, box, kind):
        """Подсветить кнопку (box в пикселях панели). kind: hover / flash / None."""
        if not self.hl_enabled or self.hand is None:
            return
        hd = None
        if box and kind and self.visible:
            x0, y0, x1, y1 = box
            hd = self._hl_overlay(x1 - x0, y1 - y0, kind)
        if hd is not None:
            key = (tuple(box), self.size, float(self.cfg["width_m"]))
            if self.hl_placed.get(hd) != key:
                x0, y0, x1, y1 = box
                cx, cy = self._px_to_m((x0 + x1) / 2, (y0 + y1) / 2)
                self._place(hd, cx, cy, 0.0015, (x1 - x0) / self.size[0] * float(self.cfg["width_m"]))
                self.hl_placed[hd] = key
        if hd != self.hl_cur:
            if hd is not None:
                self.ov.showOverlay(hd)
            if self.hl_cur is not None:
                self.ov.hideOverlay(self.hl_cur)
            self.hl_cur = hd

    def _cursor(self, x=None, y=None, dist=None, ray=None):
        """Точка там, куда показывает палец или луч.

        ray = (контроллер, его матрица, кончик в его координатах, матрица панели): тогда точка
        крепится к тому же контроллеру, что и луч, — SteamVR двигает их вместе, точка не отстаёт."""
        if self.cursor is None:
            return
        show = x is not None and self.visible
        if show:
            near = max(0.0, min(1.0, dist / 0.3))
            width = 0.006 + 0.002 * near
            if ray is None:
                self._place(self.cursor, x, y, 0.003, width)
            else:
                dev, dev_w, tip_local, panel = ray
                # конец луча в координатах контроллера; плоскость точки — как у панели
                o = M.origin(tip_local)
                d = M.norm([-tip_local[0][2], -tip_local[1][2], -tip_local[2][2]])
                local = M.compose(M.inverse(dev_w), panel)
                n = M.column(local, 2)
                p = [o[i] + d[i] * dist + n[i] * 0.003 for i in range(3)]
                mat = openvr.HmdMatrix34_t()
                for i in range(3):
                    for j in range(3):
                        mat.m[i][j] = local[i][j]
                    mat.m[i][3] = p[i]
                self.ov.setOverlayWidthInMeters(self.cursor, width)
                self.ov.setOverlayTransformTrackedDeviceRelative(self.cursor, dev, mat)
        if show != self.cursor_on:
            (self.ov.showOverlay if show else self.ov.hideOverlay)(self.cursor)
            self.cursor_on = show

    def _beam(self, dev=None, dev_w=None, tip_local=None, length=None):
        """Видимый луч от кончика контроллера до точки на панели (как у SteamVR)."""
        if self.beam is None:
            return
        show = dev is not None and self.visible and length and length > 0.04
        if show:
            L = round(length, 2)
            key = max(1, int(L / 0.05))               # текстура под длину, чтобы толщина была ~3 мм
            if key != self.beam_tex:
                from PIL import Image
                w = max(16, min(2048, int(key * 0.05 / 0.0015 * 4)))   # толщина ~1,5 мм
                im = Image.new("RGBA", (w, 4), (0, 0, 0, 0))
                px = im.load()
                for x in range(w):
                    a = int(200 * min(1.0, x / (w * 0.15)))   # у контроллера луч плавно появляется
                    for y, k in ((0, 0.35), (1, 1.0), (2, 1.0), (3, 0.35)):
                        px[x, y] = (150, 200, 255, int(a * k))
                self._upload(self.beam, im)
                self.beam_tex = key
            # в координатах контроллера: от кончика по лучу, плоскостью к глазам
            o = M.origin(tip_local)
            d = M.norm([-tip_local[0][2], -tip_local[1][2], -tip_local[2][2]])
            c = [o[i] + d[i] * L / 2 for i in range(3)]
            head = M.to_local(dev_w, M.origin(_mat(self.poses[openvr.k_unTrackedDeviceIndex_Hmd].mDeviceToAbsoluteTracking)))
            v = M.sub(head, c)
            v = M.norm([v[i] - M.dot(v, d) * d[i] for i in range(3)])
            y = [v[1] * d[2] - v[2] * d[1], v[2] * d[0] - v[0] * d[2], v[0] * d[1] - v[1] * d[0]]
            mat = openvr.HmdMatrix34_t()
            cols = (d, y, v, c)
            for i in range(3):
                for j in range(4):
                    mat.m[i][j] = cols[j][i]
            self.ov.setOverlayWidthInMeters(self.beam, L)
            self.ov.setOverlayTransformTrackedDeviceRelative(self.beam, dev, mat)
        if bool(show) != self.beam_on:
            (self.ov.showOverlay if show else self.ov.hideOverlay)(self.beam)
            self.beam_on = bool(show)

    # ---------- кадр ----------
    def _predict(self):
        """На сколько секунд вперёд предсказывать положения, чтобы курсор не отставал от рук."""
        try:
            ok, since, _ = self.sys.getTimeSinceLastVsync()
            hz = self.sys.getFloatTrackedDeviceProperty(openvr.k_unTrackedDeviceIndex_Hmd,
                                                        openvr.Prop_DisplayFrequency_Float) or 90.0
            v2p = self.sys.getFloatTrackedDeviceProperty(openvr.k_unTrackedDeviceIndex_Hmd,
                                                         openvr.Prop_SecondsFromVsyncToPhotons_Float)
            if ok:
                return max(0.0, min(0.06, 1.0 / hz - since + v2p))
        except Exception:
            pass
        return 0.02

    def update(self):
        """Обновить положение, видимость и нажатия. Вернуть (нажатая_точка_или_None, выход)."""
        quit_now = self._poll_events()
        self._check_image_wait()
        hand = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role())
        if hand == openvr.k_unTrackedDeviceIndexInvalid:
            self._tracking_missing()
            return None, quit_now
        self.hand = hand
        if self.attached_to != hand:
            m = self.rel_matrix()
            mat = openvr.HmdMatrix34_t()
            for i in range(3):
                for j in range(4):
                    mat.m[i][j] = m[i][j]
            for h in self.handles:
                self.ov.setOverlayTransformTrackedDeviceRelative(h, hand, mat)
            if self.material is not None:self.material.attach(hand,m)
            self.attached_to = hand
            self.hl_placed.clear()
        self.sys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseStanding, self._predict(), self.poses)
        hp, hm = self.poses[hand], self.poses[openvr.k_unTrackedDeviceIndex_Hmd]
        if not (hp.bPoseIsValid and hm.bPoseIsValid):
            self._tracking_missing()
            return None, quit_now
        self._last_tracking_valid = time.monotonic()
        panel = M.compose(_mat(hp.mDeviceToAbsoluteTracking), self.rel_matrix())
        head = M.origin(_mat(hm.mDeviceToAbsoluteTracking))
        if self.material is not None:
            # The material is separate from text/cards, so no full panel redraw.
            self.material.attach(hand,self.rel_matrix())
            self.material.update(panel,_mat(hm.mDeviceToAbsoluteTracking))

        mode = self.cfg.get("show_mode", "wrist")
        facing = self._facing(panel, head)
        if self.move_mode:
            self._show(True)                 # пока двигаем — панель видна всегда
            if self._move(hand, hp):
                return None, quit_now
            return self._pointer(panel) or self._laser_press(), quit_now
        if mode == "button":
            self._button(hand)
            want = self.toggled
        elif mode == "always":
            want = True
            if self.user_hidden and facing and not self._was_facing:
                self.user_hidden = False   # «скрыта» в режиме always: вернуть, когда снова повернул к себе
        else:
            want = self._wrist_visible(facing)
            if not want:
                self.user_hidden = False
        self._was_facing = facing
        self._show(want and not self.user_hidden)

        press = None
        if self.visible:
            press = self._pointer(panel) or self._laser_press()
        else:
            self.hover_point = None
            self.poke_prev_z = None
            other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
            self.trig_prev = other != openvr.k_unTrackedDeviceIndexInvalid and self._trigger(other)
        return press, quit_now

    def _facing(self, panel, head):
        n = M.norm(M.column(panel, 2))               # нормаль панели (+Z оверлея)
        to_head = M.sub(head, M.origin(panel))
        dist = (M.dot(to_head, to_head)) ** 0.5
        cos = M.dot(n, M.norm(to_head))
        thr = float(self.cfg.get("wrist_angle", 45))
        limit = math.cos(math.radians(thr + (12 if self.visible else 0)))  # гистерезис, чтобы не мигала
        return dist < (1.0 if self.visible else .9) and cos > limit

    def _button(self, hand):
        btn = BUTTONS.get(self.cfg.get("button", "menu"), BUTTONS["menu"])
        ok, st = self.sys.getControllerState(hand)
        down = bool(ok and (st.ulButtonPressed >> btn) & 1)
        if down and not self.btn_prev:
            now = time.time()
            if now - self.last_press < 0.45:
                self.toggled = not self.toggled
                self.user_hidden = False
                self._haptic(hand)
                self.last_press = 0
            else:
                self.last_press = now
        self.btn_prev = down

    def _move(self, hand, hp):
        """Перетаскивание хватом (grip) другого контроллера. Вернуть True, пока панель в руке."""
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if other == openvr.k_unTrackedDeviceIndexInvalid or not self.poses[other].bPoseIsValid:
            return False
        ok, st = self.sys.getControllerState(other)
        grip = bool(ok and (st.ulButtonPressed >> GRIP_BIT) & 1)
        hand_w = _mat(hp.mDeviceToAbsoluteTracking)
        other_w = _mat(self.poses[other].mDeviceToAbsoluteTracking)
        if grip and not self.grip_prev and self.grab is None and self.hover_point is not None:
            # взяли: запомнить, где панель относительно хватающей руки
            panel_w = M.compose(hand_w, self.rel_matrix())
            self.grab = M.compose(M.inverse(other_w), panel_w)
            self._haptic(other)
            self._cursor()
            self.set_highlight(None, None)
        if self.grab is not None and grip:
            # держим: панель едет за рукой; прикреплена по-прежнему к запястью
            rel = M.compose(M.inverse(hand_w), M.compose(other_w, self.grab))
            self.rel_override = rel
            mat = openvr.HmdMatrix34_t()
            for i in range(3):
                for j in range(4):
                    mat.m[i][j] = rel[i][j]
            for h in self.handles:
                self.ov.setOverlayTransformTrackedDeviceRelative(h, hand, mat)
            if self.material is not None:self.material.attach(hand,rel)
        elif self.grab is not None:
            # отпустили: сохранить новое положение в config.json
            self.grab = None
            self._save_offset(self.rel_override)
            self._haptic(other)
        self.grip_prev = grip
        return self.grab is not None

    def _save_offset(self, rel):
        h = "left" if self.cfg.get("hand", "left") == "left" else "right"
        pos, rot = M.to_pose(rel)
        self.cfg.data[offset_key(self.cfg)][h] = {"pos": [round(v, 4) for v in pos], "rot": [round(v, 2) for v in rot]}
        self.cfg.data["shift_cm"] = 0          # сдвиг и наклон уже учтены в новом положении
        self.cfg.data["tilt_deg"] = 0
        self.cfg.save()
        self.log("Новое положение панели сохранено")

    def _tip(self, dev):
        """Матрица «кончика» контроллера (откуда идёт луч SteamVR) в координатах контроллера.

        Берём у SteamVR компонент «tip» модели контроллера. Модель может грузиться не сразу,
        поэтому пробуем раз в секунду (не тормозя кадр), а пока — запасной вариант из config."""
        t = self.tips.get(dev)
        if t and t["final"]:
            return t["m"]
        now = time.time()
        if t is None:
            t = self.tips[dev] = {"final": False, "m": None, "tries": 0, "next": 0.0}
        if now >= t["next"] and t["tries"] < 20:
            t["tries"] += 1
            t["next"] = now + 1.0
            m = self._find_tip(dev, last=t["tries"] == 20)
            if m is not None:
                t["m"], t["final"] = m, True
        if t["m"] is None:
            return M.from_pose(self.cfg.get("poke_tip", [0.0, -0.015, -0.075]), [0, 0, 0])
        return t["m"]

    def _find_tip(self, dev, last=False):
        try:
            name = self.sys.getStringTrackedDeviceProperty(dev, openvr.Prop_RenderModelName_String)
            ok, st = self.sys.getControllerState(dev)
            if not name or not ok:
                return None
            rm = openvr.VRRenderModels()
            try:
                rm.loadRenderModel_Async(name)       # без загруженной модели компонентов может не быть
            except Exception:
                pass                                 # «ещё грузится» — попробуем через секунду
            for comp in ("tip", "handgrip"):
                found, cs = rm.getComponentState(name, comp, st, openvr.RenderModel_ControllerMode_State_t())
                if found:
                    if comp == "tip":
                        self.log(f"Луч: кончик контроллера взят из SteamVR ({name})")
                        return _mat(cs.mTrackingToComponentLocal)
            if last:
                comps = [rm.getComponentName(name, i) for i in range(min(40, rm.getComponentCount(name) or 0))]
                self.log(f"Луч: у модели {name} нет «tip», есть: {', '.join(c for c in comps if c) or 'ничего'}. "
                         "Направление луча можно подправить в настройках («Наклон луча»).")
        except Exception as e:
            if last:
                self.log(f"Луч: не удалось узнать кончик контроллера: {e}")
        return None

    def _pointer(self, panel):
        """Палец (кончик у панели) или луч (кончик дальше). Вернуть точку нажатия в пикселях или None."""
        use_poke, use_ray = self.cfg.get("poke", True), self.cfg.get("ray", True)
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if (not (use_poke or use_ray)) or other == openvr.k_unTrackedDeviceIndexInvalid \
                or not self.poses[other].bPoseIsValid:
            self.hover_point = None
            self.poke_prev_z = None
            self._cursor()
            self._beam()
            return None
        tip_local = M.compose(self._tip(other), M.from_pose([0, 0, 0], [float(self.cfg.get("ray_pitch", 0)), 0, 0]))
        other_w = _mat(self.poses[other].mDeviceToAbsoluteTracking)
        tipm = M.compose(other_w, tip_local)
        ox, oy, oz = M.to_local(panel, M.origin(tipm))
        w = float(self.cfg["width_m"])
        h = w * self.size[1] / self.size[0]

        def inside(x, y):
            return abs(x) <= w / 2 + 0.005 and abs(y) <= h / 2 + 0.005

        def to_px(x, y):
            return ((x / w + 0.5) * self.size[0], (0.5 - y / h) * self.size[1])

        press = None
        # --- палец: кончик у самой панели ---
        if use_poke and inside(ox, oy) and -0.10 < oz < POKE_NEAR:
            self._beam()
            self.hover_point = to_px(ox, oy)
            self._cursor(ox, oy, max(0.0, oz))
            pz = self.poke_prev_z
            if pz is not None and pz > PLANE >= oz and time.time() > self.poke_cool:
                # точка, где кончик пересёк поверхность (даже если за кадр он пролетел насквозь)
                k = (pz - PLANE) / max(1e-6, pz - oz)
                px0, py0 = self.poke_prev_xy
                press = to_px(px0 + (ox - px0) * k, py0 + (oy - py0) * k)
                self.poke_cool = time.time() + 0.35
                if self._allowed_press(press):self._haptic(other)
                else:press=None
            self.poke_prev_z, self.poke_prev_xy = oz, (ox, oy)
            self.trig_prev = self._trigger(other)
            return press
        self.poke_prev_z = oz if (use_poke and inside(ox, oy) and oz >= POKE_NEAR) else None
        self.poke_prev_xy = (ox, oy)
        # --- луч: куда показывает контроллер, нажатие — курком ---
        hit = None
        if use_ray:
            d = M.dir_local(panel, [-tipm[0][2], -tipm[1][2], -tipm[2][2]])   # луч идёт по −Z кончика
            if oz > 0 and d[2] < -1e-4:
                t = -oz / d[2]
                hx, hy = ox + d[0] * t, oy + d[1] * t
                if t < RAY_MAX and inside(hx, hy):
                    hit = (hx, hy, t)
        trig = self._trigger(other)
        if hit:
            self.hover_point = to_px(hit[0], hit[1])
            self._cursor(hit[0], hit[1], hit[2], ray=(other, other_w, tip_local, panel))
            self._beam(other, other_w, tip_local, hit[2])
            if trig and not self.trig_prev and time.time() > self.poke_cool:
                press = self.hover_point
                self.poke_cool = time.time() + 0.25
                if self._allowed_press(press):self._haptic(other)
                else:press=None
        else:
            self.hover_point = None
            self._cursor()
            self._beam()
        self.trig_prev = trig
        return press

    def _trigger(self, dev):
        try:
            ok, st = self.sys.getControllerState(dev)
            if not ok:
                return False
            return bool((st.ulButtonPressed >> TRIGGER_BIT) & 1) or st.rAxis[1].x > 0.75
        except Exception:
            return False

    def _laser_press(self):
        if self.mouse_click and self.mouse:
            self.mouse_click = False
            return self.mouse if self._allowed_press(self.mouse) else None
        return None

    def _poll_events(self):
        ev = openvr.VREvent_t()
        quit_now = False
        while self.sys.pollNextEvent(ev):
            if ev.eventType == openvr.VREvent_Quit:
                quit_now = True
            elif ev.eventType in (openvr.VREvent_TrackedDeviceActivated, openvr.VREvent_TrackedDeviceDeactivated):
                self.tips.clear()          # контроллер переподключился — заново узнать его кончик
        # Once cached auxiliary textures load, no polling of dozens of inactive
        # highlight overlays at 90 Hz. Only panels and outstanding uploads.
        handles=list(self.handles)+list(self._raw_buffers)
        if getattr(self, 'notification', None) is not None:
            handles.append(self.notification)
        handles += [h for h,files in getattr(self,'_file_uploads',{}).items() if files]
        for h in dict.fromkeys(handles):
            while self.ov.pollNextOverlayEvent(h, ev)[0]:
                if ev.eventType == openvr.VREvent_ImageLoaded:
                    self._image_event(h, True)
                elif ev.eventType == openvr.VREvent_ImageFailed:
                    self._image_event(h, False)
                elif h != self.handle:
                    continue
                elif ev.eventType == openvr.VREvent_MouseMove:
                    # у мыши OpenVR начало координат внизу слева
                    self.mouse = (ev.data.mouse.x, self.size[1] - ev.data.mouse.y)
                elif ev.eventType == openvr.VREvent_MouseButtonDown:
                    self.mouse = (ev.data.mouse.x, self.size[1] - ev.data.mouse.y)
                    self.mouse_click = True
        return quit_now

    def hover_xy(self):
        return self.hover_point or self.mouse

    def _show(self, on):
        on = bool(on and self.has_image[self.active])
        material=getattr(self,'material',None)
        if material is not None:material.visible(on)
        if on and not self.visible:
            self.ov.showOverlay(self.handle)
        elif not on and self.visible:
            for h in self.handles:
                self.ov.hideOverlay(h)
            self.mouse = None
            self.mouse_click = False
        self.visible = on
        if not on:
            self._cursor()
            self._beam()
            self.set_highlight(None, None)

    def _haptic(self, dev):
        try:
            self.sys.triggerHapticPulse(dev, 0, 1500)
        except Exception:
            pass

    def tick(self):
        """Едва заметная вибрация нажимающего контроллера при наведении на кнопку."""
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if other != openvr.k_unTrackedDeviceIndexInvalid:
            try:
                self.sys.triggerHapticPulse(other, 0, 350)
            except Exception:
                pass

    def hide_by_user(self):
        self.user_hidden = True
        if self.cfg.get("show_mode") == "button":
            self.toggled = False
            self.user_hidden = False

    def close(self):
        material=getattr(self,'material',None)
        if material is not None:material.close()
        self.cfg.gpu_material=False
        self.pending_image = self.queued_image = None
        self._raw_buffers.clear()
        self._aux_queued.clear()
        try:
            for h in (self.cursor, self.beam, self.notification, *self.hl_pool.values(), *self.handles):
                if h is not None:
                    try:
                        self.ov.destroyOverlay(h)
                    except Exception:
                        pass
        finally:
            openvr.shutdown()
            import shutil
            shutil.rmtree(self.tmpdir, ignore_errors=True)


def _mat(m):
    return [[m.m[i][j] for j in range(4)] for i in range(3)]
