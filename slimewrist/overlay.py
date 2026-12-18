# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The wrist panel in SteamVR (an OpenVR overlay).

The panel is attached to the chosen hand's controller, on the back of the wrist like
a watch. Show modes:
  wrist  — visible when the wrist is turned towards the face;
  always — always visible;
  button — a double press of a controller button shows or hides it.

The other controller presses buttons with its laser (aim and pull the trigger). The
laser's origin and direction come from SteamVR itself (the controller model's «tip»
component), so the cursor sits exactly where the SteamVR laser points.

Hover highlights and the cursor are separate small overlays, so the large panel image
is not re-uploaded on hover and the panel never flickers.
"""

import ctypes
import math
import os
import tempfile
import time

import openvr

from . import log, notices
from . import mathx as M
from .config import mirror_offset, offset_key
from .notices import Notices
from .wrist_panel import W_BASE, W_MAX

BUTTONS = {  # legacy OpenVR button ids
    "menu": openvr.k_EButton_ApplicationMenu,  # B / Y on Index and Quest, «menu» on Vive
    "grip": openvr.k_EButton_Grip,
    "a": openvr.k_EButton_A,
    "trigger": openvr.k_EButton_SteamVR_Trigger,
}
TRIGGER_BIT = openvr.k_EButton_SteamVR_Trigger
GRIP_BIT = openvr.k_EButton_Grip
PLANE = 0.010  # button «surface» for the finger — 1 cm in front of the panel
POKE_NEAR = 0.05  # closer than this — finger mode, farther — laser
RAY_MAX = 1.5  # laser hits beyond this are ignored


class WristOverlay:
    # defaults for state added in 2.0 (tests build the overlay without __init__)
    override_h = None
    corner_hover = False
    corner_h = None
    corner_on = None
    corner_placed = None

    def __init__(self, cfg, log=print):
        self.cfg, self.log = cfg, log
        self.sys = openvr.init(openvr.VRApplication_Overlay)
        self.ov = openvr.VROverlay()
        # Runtime upload is asynchronous: the hidden buffer becomes active only
        # on VREvent_ImageLoaded. While SteamVR is busy, the previous image stays.
        self.handles = [
            self.ov.createOverlay("slimewrist.panel", "SlimeWrist — панель на запястье"),
            self.ov.createOverlay("slimewrist.panel.b", "SlimeWrist — панель (буфер)"),
        ]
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
        self.user_hidden = False  # «Hide panel» was pressed
        self.toggled = False  # button mode: whether the panel is on
        self.last_press = 0.0
        self.btn_prev = False
        self.trig_prev = False
        self.poke_prev_z = None
        self.poke_prev_xy = None
        self.poke_cool = 0.0
        self.hover_point = None
        self.mouse = None  # (x, y) from the SteamVR laser (laser mode), in pixels
        self.mouse_click = False
        self.attached_to = None
        self.hand = None
        self.tips = {}  # device -> «tip» matrix in controller space
        self.cursor = self.beam = None
        self.cursor_on = self.beam_on = False
        self.hl_pool = {}  # (width, height, kind) -> highlight overlay
        self.hl_placed = {}  # overlay -> where it currently is
        self.hl_cur = None  # which highlight is visible now
        self.hl_enabled = True
        self.beam_tex = None
        self.notification = None
        self._notification_until = 0.0
        self._notice_at = 0.0
        self.notices = Notices()
        self.hl_placed.clear()
        self._was_facing = True
        self.move_mode = False  # «move the panel by hand» mode
        self.grab = None  # while held: panel pose relative to the grabbing controller
        self.grip_prev = False
        self.rel_override = None  # pose while dragging (before saving)
        self.override_h = None  # the picture height (px) ``rel_override`` is the centre of
        self.img_h = [None, None]  # the height of each buffer's picture, px
        self.corner_hover = False  # the ray is on the size handle outside the corner
        self.corner_h = None  # the size handle overlays (normal, lit) and where they were put
        self.corner_on = None
        self.corner_placed = None
        self.resize = None  # the corner is being pulled: anchor, start point, start size
        self.layout_changed = False  # the size changed while pulling: the app redraws
        self.material = None
        self.material_attempted = False
        try:
            self._make_cursor()
            self.beam = self.ov.createOverlay("slimewrist.beam", "SlimeWrist — луч")
            self.ov.setOverlaySortOrder(self.beam, 13)
        except Exception as e:  # the panel still works without the cursor and highlight
            log(f"Курсор/подсветка недоступны: {e}")
        try:
            self._make_notification()
        except Exception as e:
            log(f"Уведомления VR недоступны: {e}")
        self.apply_config(cfg)

    @property
    def handle(self):
        return self.handles[self.active]

    # ---------- settings ----------
    def apply_config(self, cfg):
        self.cfg = cfg
        # The optional material samples the scene into the panel texture itself;
        # it never creates a second visible background overlay.
        if cfg.get('vr_background', 'solid') == 'soft' and not getattr(self, 'material_attempted', False):
            self.material_attempted = True
            try:
                from .vr_material import VRAmbient

                self.material = VRAmbient(self)
            except Exception as exc:
                self.log(f'Адаптивный градиент VR недоступен: {exc}. Использую обычный фон.')
        material = getattr(self, 'material', None)
        if material is not None:
            material.configure()
        cfg.gpu_material = False
        if cfg.get('vr_background', 'solid') != 'soft':
            cfg._ambient_field = None
        cfg._ambient_revision = getattr(cfg, '_ambient_revision', 0) + 1
        laser = bool(cfg.get('laser', False))
        for h in self.handles:
            self.ov.setOverlayWidthInMeters(h, self.panel_w())
            self.ov.setOverlayInputMethod(
                h, openvr.VROverlayInputMethod_Mouse if laser else openvr.VROverlayInputMethod_None
            )
            try:
                self.ov.setOverlayFlag(h, openvr.VROverlayFlags_MakeOverlaysInteractiveIfVisible, laser)
            except Exception as e:
                log.once("Флаг интерактивного оверлея", e)
        self.attached_to = None  # re-attach with the new offset
        self.hl_placed.clear()
        if self.grab is None:
            self.rel_override = None

    def hand_role(self, other=False):
        left = self.cfg.get("hand", "left") == "left"
        if other:
            left = not left
        return openvr.TrackedControllerRole_LeftHand if left else openvr.TrackedControllerRole_RightHand

    def set_input_lock(self, locked, unlock_box):
        self.input_locked = bool(locked)
        self.unlock_box = unlock_box
        if locked:
            self.move_mode = False
            self.grab = None
            self.resize = None
            self.rel_override = None
            self.attached_to = None  # back on the wrist if it was held

    def _allowed_press(self, point):
        if not point:
            return False
        if not getattr(self, 'input_locked', False):
            return True
        box = getattr(self, 'unlock_box', None)
        return bool(box and box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3])

    def rel_matrix(self):
        """Panel pose relative to the controller: config offset + shift along the arm + tilt."""
        if self.rel_override is not None:
            return self.rel_override
        h = "left" if self.cfg.get("hand", "left") == "left" else "right"
        o = self.cfg[offset_key(self.cfg)][h]
        base = M.from_pose(o["pos"], o["rot"])
        shift = float(self.cfg.get("shift_cm", 0)) / 100.0
        # the panel's X axis points to the fingers on the left hand, to the elbow on the right
        sx = shift if h == "left" else -shift
        tilt = float(self.cfg.get("tilt_deg", 0))
        return M.compose(base, M.from_pose([sx, 0, 0], [tilt, 0, 0]))

    REF_H = 450  # px: the picture height an old saved place (without «ref_h») was set for

    def _ref_h(self):
        if self.rel_override is not None:
            return getattr(self, "override_h", None) or self.size[1]
        h = "left" if self.cfg.get("hand", "left") == "left" else "right"
        o = self.cfg[offset_key(self.cfg)].get(h) or {}
        try:
            return float(o.get("ref_h") or self.REF_H)
        except (TypeError, ValueError):
            return self.REF_H

    def centre(self, h_px=None):
        """Where the middle of a picture ``h_px`` tall goes (hand space). The panel keeps its
        bottom edge: a taller page (all trackers open) grows upwards, away from the controller."""
        h_px = self.size[1] if h_px is None else h_px
        mpp = self.panel_w() / self.size[0]
        dy = (h_px - self._ref_h()) / 2 * mpp
        return M.compose(self.rel_matrix(), M.from_pose([0, dy, 0], [0, 0, 0]))

    def _attach_buffers(self, hand):
        for i, h in enumerate(self.handles):
            m = self.centre(self.__dict__.get("img_h", [None, None])[i] or self.size[1])
            mat = openvr.HmdMatrix34_t()
            for r in range(3):
                for c in range(4):
                    mat.m[r][c] = m[r][c]
            self.ov.setOverlayTransformTrackedDeviceRelative(h, hand, mat)

    # ---------- images ----------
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

    FADE = 0.3  # seconds: a press crossfades the two panel buffers (the design's «.35s ease»)

    def fade_next_image(self):
        """The next confirmed frame fades in over the old one instead of replacing it at once."""
        self._fade_next = True

    def _fade_step(self, now=None):
        """Lower the old buffer's alpha; at the end hide it. SteamVR draws both buffers every frame,
        so the blend is smooth however slowly this loop runs — only the alpha changes here."""
        fade = getattr(self, "_fade", None)
        if fade is None:
            return
        handle, start = fade
        t = ((now or time.monotonic()) - start) / self.FADE
        if t >= 1.0 or not self.visible:
            self.ov.hideOverlay(handle)
            self.ov.setOverlayAlpha(handle, 1.0)
            self.ov.setOverlaySortOrder(handle, 9)
            self._fade = None
            return
        self.ov.setOverlayAlpha(handle, (1 - t) ** 2)  # ease-out: the new picture comes quickly

    def _begin_image(self, img, regions):
        if getattr(self, "_fade", None) is not None:
            self._fade_step(float("inf"))  # the fading buffer takes the next frame: finish first
        new = 1 - self.active if self.has_image[self.active] else self.active
        self.pending_image = (new, img.size, regions, time.monotonic())
        self._image_wait_logged = False
        try:
            self._upload(self.handles[new], img)
        except Exception:
            self.pending_image = None
            raise

    def _image_event(self, handle, succeeded):
        self._raw_buffers.pop(handle, None)
        files = getattr(self, "_file_uploads", {}).get(handle, [])
        if files:
            path = files.pop(0)
            try:
                os.remove(path)
            except OSError:
                pass
        if handle not in self.handles:
            queued = getattr(self, "_aux_queued", {}).pop(handle, None)
            if queued is not None:
                self._upload(handle, queued)
            else:
                self._notice_loaded(handle, succeeded)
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
            heights = self.__dict__.setdefault("img_h", [None, None])
            # two buffers of different heights are placed by their own bottoms: faded over each
            # other they would show a double picture, so a change of height never crossfades
            same_h = heights[old] == size[1]
            heights[new] = size[1]
            self.ov.setOverlayWidthInMeters(
                self.handles[new], self.panel_w()
            )  # a wider panel is wider on the arm
            hand = getattr(self, "hand", None)
            if hand is not None and self.grab is None and getattr(self, "resize", None) is None:
                if self.attached_to == hand:
                    self._attach_buffers(hand)  # the new height keeps the bottom edge in place
                if self.material is not None:
                    self.material.attach(hand, self.centre())
                self.hl_placed.clear()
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
            if old != new and self.visible and getattr(self, "_fade_next", False) and same_h:
                # a press: the old picture stays on top and fades out (see _fade_step)
                self.ov.setOverlaySortOrder(self.handles[old], 11)
                self._fade = (self.handles[old], time.monotonic())
            elif old != new:
                self.ov.hideOverlay(self.handles[old])
            self._fade_next = False
            # an animation frame of the same page keeps the hover highlight (it used to blink)
            same = regions == getattr(self, "_hl_regions", None) and size == getattr(self, "_hl_size", None)
            if not same:
                self._hl_regions, self._hl_size = regions, size
                self.hl_placed.clear()
                self.set_highlight(None, None)
                self.preload_highlights(regions)
            elapsed = time.monotonic() - started
            if elapsed > 0.25 and self._slow_images < 5:
                self._slow_images += 1
                self.log(
                    f'VR: загрузка кадра заняла {elapsed:.2f} с; до подтверждения сохранён предыдущий кадр.'
                )
        else:
            self.log('VR: SteamVR отклонил новый кадр; предыдущая картинка сохранена.')
        queued, self.queued_image = self.queued_image, None
        if queued is not None:
            self._begin_image(*queued)

    def _check_image_wait(self):
        if (
            self.pending_image is not None
            and not self._image_wait_logged
            and time.monotonic() - self.pending_image[3] > 2.0
        ):
            self._image_wait_logged = True
            self.log('VR: ожидаю подтверждения загрузки кадра от SteamVR; не скрываю предыдущий кадр.')

    def needs_frame(self):
        """Recover a panel whose first texture was rejected or lost by SteamVR."""
        return not self.has_image[self.active] and self.pending_image is None and self.queued_image is None

    def _tracking_missing(self):
        """Ignore a brief pose dropout visually, but never accept stale input."""
        self._cursor()
        self._beam()
        self.set_highlight(None, None)
        self.hover_point = self.mouse = None
        self.mouse_click = False
        self.trig_prev = True
        self.poke_prev_z = self.poke_prev_xy = None
        if time.monotonic() - getattr(self, '_last_tracking_valid', float('-inf')) > 0.20:
            self._show(False)

    def _wrist_visible(self, facing):
        """Debounce angle/distance threshold jitter, without delaying explicit hide."""
        now = time.monotonic()
        if facing == self.visible:
            self._facing_candidate = None
            return facing
        candidate = getattr(self, '_facing_candidate', None)
        if candidate is None or candidate[0] != facing:
            self._facing_candidate = (facing, now)
            return self.visible
        return facing if now - candidate[1] >= (0.05 if facing else 0.12) else self.visible

    def _upload(self, handle, img):
        """Upload straight from memory (fast, no disk); fall back to a PNG file if SteamVR refuses."""
        if handle not in self.handles and (handle in self._raw_buffers or self._file_uploads.get(handle)):
            self._aux_queued[handle] = img
            return
        if img.mode != "RGBA":
            img = img.convert("RGBA")
        if self.raw_ok:
            try:
                data = img.tobytes()  # RGBA, 4 bytes per pixel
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
        self._file_uploads.setdefault(handle, []).append(path)
        self.ov.setOverlayFromFile(handle, path)

    def _make_notification(self):
        """Create the small head-locked notice layer.

        It does not depend on the wrist panel, so turning the head or the hand never
        moves a notice out of view. Position and size come from the settings.
        """
        # two layers, like the panel: a new picture (the time bar moves) is loaded into the
        # hidden one and shown only when SteamVR has it — re-uploading a visible layer flickers
        self.notice_h = []
        for key in ("slimewrist.notification", "slimewrist.notification2"):
            h = self.ov.createOverlay(key, "SlimeWrist — уведомления")
            self.ov.setOverlaySortOrder(h, 20)
            self.ov.setOverlayInputMethod(h, openvr.VROverlayInputMethod_None)
            self.ov.setOverlayAlpha(h, 0.96)
            self.notice_h.append(h)
        self.notification = self.notice_h[0]
        self._notice_loading = None  # the layer being loaded, and the picture waiting for it
        self._notice_queued = None
        self._place_notification()

    def _notice_handles(self):
        return list(getattr(self, "notice_h", None) or [self.notification])

    def _notice_push(self, img):
        """Show ``img`` as the notice without flicker (see ``_make_notification``)."""
        handles = getattr(self, "notice_h", None)
        if not handles:  # a single layer (tests, old state)
            self._upload(self.notification, img)
            return
        if self._notice_loading is not None:
            self._notice_queued = img  # only the newest picture matters
            return
        idx = 1 - handles.index(self.notification)
        self._notice_loading = idx
        self._upload(handles[idx], img)

    def _notice_loaded(self, handle, ok=True):
        handles = getattr(self, "notice_h", None)
        if not handles or self._notice_loading is None or handles[self._notice_loading] != handle:
            return
        self._notice_loading = None
        if not ok:  # SteamVR refused it: keep the old picture, try the next one
            queued, self._notice_queued = self._notice_queued, None
            if queued is not None:
                self._notice_push(queued)
            return
        old, self.notification = self.notification, handle
        if self._notification_until:
            self.ov.showOverlay(handle)
        self.ov.setOverlaySortOrder(handle, 20)
        if old != handle:
            self.ov.hideOverlay(old)
        queued, self._notice_queued = self._notice_queued, None
        if queued is not None:
            self._notice_push(queued)

    def _place_notification(self, dy=0.0):
        if getattr(self, "notification", None) is None:
            return
        for handle in self._notice_handles():
            self._place_one_notice(handle, dy)

    def _place_one_notice(self, handle, dy):
        x, y = notices.POSITIONS.get(self.cfg.get('notify_pos', 'bottom'), notices.POSITIONS['bottom'])
        x += float(self.cfg.get('notify_dx_cm', 0) or 0) / 100  # the user's own fine-tuning
        y += dy + float(self.cfg.get('notify_dy_cm', 0) or 0) / 100
        width = notices.SIZES.get(self.cfg.get('notify_size', 'm'), notices.SIZES['m'])
        self.ov.setOverlayWidthInMeters(handle, width)
        mat = openvr.HmdMatrix34_t()
        values = ((1.0, 0.0, 0.0, x), (0.0, 1.0, 0.0, y), (0.0, 0.0, 1.0, -0.95))  # about one metre ahead
        for i in range(3):
            for j in range(4):
                mat.m[i][j] = values[i][j]
        self.ov.setOverlayTransformTrackedDeviceRelative(handle, openvr.k_unTrackedDeviceIndex_Hmd, mat)

    def show_notice(self, notice, seconds=notices.SHOW_S):
        if self.notification is None:
            return
        self._notice_card = notices.render(notice)
        self._notice_color = notice.color
        self._notice_len = seconds
        self._notice_at = time.monotonic()  # it rises in, waits and sinks away, as in the design
        self._notice_bar = None
        self._notification_until = self._notice_at + seconds
        self._notice_anim(0.0)  # shown when its picture has loaded (``_notice_loaded``)
        if not getattr(self, "notice_h", None):
            self.ov.showOverlay(self.notification)

    def _notice_anim(self, t, left=None):
        """The design's ``ntin`` over the notice's life (6 s, cubic-bezier(.2,.8,.2,1) per step):
        0–5 % — fades in rising 18 px; to 92 % — still; to 100 % — fades out sinking 10 px.
        The time bar (``ntbar``) shrinks linearly from 5 % to 92 %."""
        from .transition import EASE

        total = getattr(self, "_notice_len", notices.SHOW_S)
        a, b = 0.05 * total, 0.92 * total
        if t < a:
            e = EASE(t / a)
            alpha, dy = e, 18 * (1 - e)
        elif t < b:
            alpha, dy = 1.0, 0.0
        else:
            e = EASE(min(1.0, (t - b) / (total - b)))
            alpha, dy = 1 - e, -10 * e
        for handle in self._notice_handles():
            self.ov.setOverlayAlpha(handle, 0.97 * alpha)
        width = notices.SIZES.get(self.cfg.get("notify_size", "m"), notices.SIZES["m"])
        self._place_notification(-dy * width / notices.IMAGE_W)  # px of the card → metres, up is +y
        left_bar = round(notices.bar_left(t, total), 3)
        card = getattr(self, "_notice_card", None)
        if card is not None and left_bar != getattr(self, "_notice_bar", None):
            self._notice_bar = left_bar
            self._notice_push(notices.with_bar(card, self._notice_color, left_bar))

    def frame_stats(self):
        """SteamVR's running totals (frames presented, dropped + reprojected), or None if unknown."""
        try:
            comp = openvr.VRCompositor()
            try:
                st = comp.getCumulativeStats()
            except TypeError:
                import ctypes

                st = comp.getCumulativeStats(ctypes.sizeof(openvr.Compositor_CumulativeStats))
            return int(st.m_nNumFramePresents), int(st.m_nNumDroppedFrames) + int(st.m_nNumReprojectedFrames)
        except Exception:
            return None

    def update_notifications(self, rows):
        """Announce problems that just appeared; hide the notice when its time is up."""
        now = time.monotonic()
        notice = self.notices.update(rows, int(self.cfg.get('low_battery', 20)), now)
        if self.notification is None:
            return
        if self._notification_until and now >= self._notification_until:
            for handle in self._notice_handles():
                self.ov.hideOverlay(handle)
            self._notification_until = 0.0
        elif self._notification_until:
            if now >= getattr(self, "_notice_next", 0.0):  # 30 frames a second is plenty
                self._notice_next = now + 1 / 30
                self._notice_anim(now - self._notice_at)
        if notice and self.cfg.get('notify', True):
            self.show_notice(notice)
            hook = getattr(self, 'on_notice', None)  # 2.0: the session's notice history
            if hook:
                hook(notice)

    def _make_cursor(self):
        from PIL import Image, ImageDraw

        self.cursor = self.ov.createOverlay("slimewrist.cursor", "SlimeWrist — курсор")
        self.ov.setOverlaySortOrder(self.cursor, 12)
        n = 64
        im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        # a small light dot with a soft edge — like the SteamVR laser's
        d.ellipse((4, 4, n - 5, n - 5), fill=(170, 215, 255, 90))
        d.ellipse((14, 14, n - 15, n - 15), fill=(235, 245, 255, 255))
        self._upload(self.cursor, im)

    def _place(self, handle, x, y, z, width):
        """Place a small overlay at panel point (x, y) in metres, slightly in front of it."""
        m = M.compose(self.centre(), M.from_pose([x, y, z], [0, 0, 0]))
        mat = openvr.HmdMatrix34_t()
        for i in range(3):
            for j in range(4):
                mat.m[i][j] = m[i][j]
        self.ov.setOverlayWidthInMeters(handle, width)
        self.ov.setOverlayTransformTrackedDeviceRelative(handle, self.hand, mat)

    def panel_w(self):
        """The panel width on the arm, m: «Размер панели» is the standard (700 px) width; a panel
        made wider by its corner is wider in the same proportion, so text keeps its size."""
        return float(self.cfg["width_m"]) * self.size[0] / W_BASE

    def _px_to_m(self, px, py):
        w = self.panel_w()
        h = w * self.size[1] / self.size[0]
        return (px / self.size[0] - 0.5) * w, (0.5 - py / self.size[1]) * h

    def _hl_overlay(self, w, h, kind):
        """A ready highlight overlay of the given size: created and uploaded once,
        then hover only moves and shows it — no image upload."""
        key = (int(w), int(h), kind)
        hd = self.hl_pool.pop(key, None)
        if hd is not None:
            self.hl_pool[key] = hd  # most recently used last
        else:
            if len(self.hl_pool) >= 64:
                # the cache is bounded: drop the longest unused size. It used to refuse new
                # sizes instead, so after a few pages the tracker tiles had no hover at all
                old = next((k for k, v in self.hl_pool.items() if v != self.hl_cur), None)
                if old is None:
                    return None
                gone = self.hl_pool.pop(old)
                self.hl_placed.pop(gone, None)
                try:
                    self.ov.destroyOverlay(gone)
                except Exception:
                    pass
            from .panel import highlight_image

            hd = self.ov.createOverlay(f"slimewrist.hl.{key[0]}x{key[1]}.{kind}", "SlimeWrist — подсветка")
            self.ov.setOverlaySortOrder(hd, 11)
            self._upload(hd, highlight_image(key[0], key[1], kind))
            self.hl_pool[key] = hd
        return hd

    def preload_highlights(self, regions):
        """Prepare highlights for every button on the current page (called after the image changes)."""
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
        """Highlight a button (box in panel pixels). kind: hover / flash / None."""
        if not self.hl_enabled or self.hand is None:
            return
        hd = None
        if box and kind and self.visible:
            x0, y0, x1, y1 = box
            hd = self._hl_overlay(x1 - x0, y1 - y0, kind)
        if hd is not None:
            key = (tuple(box), self.size, self.panel_w())
            if self.hl_placed.get(hd) != key:
                x0, y0, x1, y1 = box
                cx, cy = self._px_to_m((x0 + x1) / 2, (y0 + y1) / 2)
                self._place(hd, cx, cy, 0.0005, (x1 - x0) / self.size[0] * self.panel_w())
                self.hl_placed[hd] = key
        if hd != self.hl_cur:
            if hd is not None:
                self.ov.showOverlay(hd)
            if self.hl_cur is not None:
                self.ov.hideOverlay(self.hl_cur)
            self.hl_cur = hd

    def _cursor(self, x=None, y=None, dist=None, ray=None):
        """The dot where the finger or laser points.

        ray = (controller, its matrix, tip in its space, panel matrix): the dot is then attached
        to the same controller as the laser, so SteamVR moves both together and the dot never lags."""
        if self.cursor is None:
            return
        show = x is not None and self.visible
        if show:
            near = max(0.0, min(1.0, dist / 0.3))
            width = 0.006 + 0.002 * near
            if ray is None:
                self._place(self.cursor, x, y, 0.001, width)
            else:
                dev, dev_w, tip_local, panel = ray
                # laser end in controller space; the dot lies in the panel's plane
                o = M.origin(tip_local)
                d = M.norm([-tip_local[0][2], -tip_local[1][2], -tip_local[2][2]])
                local = M.compose(M.inverse(dev_w), panel)
                n = M.column(local, 2)
                p = [o[i] + d[i] * dist + n[i] * 0.001 for i in range(3)]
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
        """The visible beam from the controller tip to the dot on the panel (like SteamVR's)."""
        if self.beam is None:
            return
        show = dev is not None and self.visible and length and length > 0.04
        if show:
            L = round(length, 2)
            key = max(1, int(L / 0.05))  # texture sized to the length so the beam is ~3 mm thick
            if key != self.beam_tex:
                from PIL import Image

                w = max(16, min(2048, int(key * 0.05 / 0.0015 * 4)))  # thickness ~1.5 mm
                im = Image.new("RGBA", (w, 4), (0, 0, 0, 0))
                px = im.load()
                for x in range(w):
                    a = int(200 * min(1.0, x / (w * 0.15)))  # the beam fades in near the controller
                    for y, k in ((0, 0.35), (1, 1.0), (2, 1.0), (3, 0.35)):
                        px[x, y] = (150, 200, 255, int(a * k))
                self._upload(self.beam, im)
                self.beam_tex = key
            # in controller space: from the tip along the laser, facing the eyes
            o = M.origin(tip_local)
            d = M.norm([-tip_local[0][2], -tip_local[1][2], -tip_local[2][2]])
            c = [o[i] + d[i] * L / 2 for i in range(3)]
            head = M.to_local(
                dev_w, M.origin(_mat(self.poses[openvr.k_unTrackedDeviceIndex_Hmd].mDeviceToAbsoluteTracking))
            )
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

    # ---------- frame ----------
    def _predict(self):
        """How far ahead (s) to predict poses so the cursor does not lag behind the hands."""
        try:
            ok, since, _ = self.sys.getTimeSinceLastVsync()
            hz = (
                self.sys.getFloatTrackedDeviceProperty(
                    openvr.k_unTrackedDeviceIndex_Hmd, openvr.Prop_DisplayFrequency_Float
                )
                or 90.0
            )
            v2p = self.sys.getFloatTrackedDeviceProperty(
                openvr.k_unTrackedDeviceIndex_Hmd, openvr.Prop_SecondsFromVsyncToPhotons_Float
            )
            if ok:
                return max(0.0, min(0.06, 1.0 / hz - since + v2p))
        except Exception as e:
            log.once("Время кадра SteamVR", e)
        return 0.02

    def update(self):
        """Update pose, visibility and presses; return (pressed_point_or_None, quit)."""
        quit_now = self._poll_events()
        self._check_image_wait()
        self._fade_step()
        hand = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role())
        if hand == openvr.k_unTrackedDeviceIndexInvalid:
            self._tracking_missing()
            return None, quit_now
        self.hand = hand
        if getattr(self, "resize", None) is not None and not self.move_mode:
            self._end_resize()
        if self.grab is not None and not self.move_mode:
            # the move page closed while the panel was held: keep where it was let go
            self.grab = None
            self._save_offset(self.rel_override)
            self.attached_to = None
        if self.grab is None and getattr(self, "resize", None) is None and self.attached_to != hand:
            # while held it rides the other hand; while resized its corner is placed by _resizing
            self._attach_buffers(hand)
            if self.material is not None:
                self.material.attach(hand, self.centre())
            self.attached_to = hand
            self.hl_placed.clear()
        self.sys.getDeviceToAbsoluteTrackingPose(openvr.TrackingUniverseStanding, self._predict(), self.poses)
        hp, hm = self.poses[hand], self.poses[openvr.k_unTrackedDeviceIndex_Hmd]
        if not (hp.bPoseIsValid and hm.bPoseIsValid):
            self._tracking_missing()
            return None, quit_now
        self._last_tracking_valid = time.monotonic()
        panel = M.compose(_mat(hp.mDeviceToAbsoluteTracking), self.centre())
        head = M.origin(_mat(hm.mDeviceToAbsoluteTracking))
        if self.material is not None:
            # The material is separate from text/cards, so no full panel redraw.
            self.material.attach(hand, self.centre())
            self.material.update(panel, _mat(hm.mDeviceToAbsoluteTracking))

        mode = self.cfg.get("show_mode", "wrist")
        facing = self._facing(panel, head)
        if self.move_mode:
            self._show(True)  # while moving, the panel is always visible
            if self._move(hand, hp):
                self._corner_show()
                return None, quit_now
            press = self._pointer(panel) or self._laser_press()
            self._corner_show()
            return press, quit_now
        if self.corner_on is not None:
            self.corner_hover = False
            self._corner_show()  # left the move page: hide the handle
        if mode == "button":
            self._button(hand)
            want = self.toggled
        elif mode == "always":
            want = True
            if self.user_hidden and facing and not self._was_facing:
                self.user_hidden = (
                    False  # «hidden» in always mode: bring back when the wrist turns towards you again
                )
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
        n = M.norm(M.column(panel, 2))  # panel normal (+Z of the overlay)
        to_head = M.sub(head, M.origin(panel))
        dist = (M.dot(to_head, to_head)) ** 0.5
        cos = M.dot(n, M.norm(to_head))
        thr = float(self.cfg.get("wrist_angle", 45))
        limit = math.cos(math.radians(thr + (12 if self.visible else 0)))  # hysteresis so it does not flicker
        return dist < (1.0 if self.visible else 0.9) and cos > limit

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
        """Drag with the other controller's grip; return True while the panel is held."""
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if other == openvr.k_unTrackedDeviceIndexInvalid or not self.poses[other].bPoseIsValid:
            return False
        ok, st = self.sys.getControllerState(other)
        grip = bool(ok and (st.ulButtonPressed >> GRIP_BIT) & 1)
        hand_w = _mat(hp.mDeviceToAbsoluteTracking)
        other_w = _mat(self.poses[other].mDeviceToAbsoluteTracking)
        resize = getattr(self, "resize", None)
        if grip and not self.grip_prev and self.grab is None and resize is None and self._at_corner():
            self._start_resize(hand_w, other_w)
            self._haptic(other)
            self._cursor()
            self.set_highlight(None, None)
        elif resize is not None:
            if grip:
                self._resizing(hand_w, other_w, hand)
            else:
                self._end_resize()
                self._haptic(other)
            self.grip_prev = grip
            return True
        elif grip and not self.grip_prev and self.grab is None and self.hover_point is not None:
            # grabbed: the panel rides on the grabbing controller. SteamVR moves it there every
            # frame by itself, so it stays smooth even when a heavy game (VRChat) slows this loop
            panel_w = M.compose(hand_w, self.centre())
            self.grab = M.compose(M.inverse(other_w), panel_w)
            mat = openvr.HmdMatrix34_t()
            for i in range(3):
                for j in range(4):
                    mat.m[i][j] = self.grab[i][j]
            for h in self.handles:
                self.ov.setOverlayTransformTrackedDeviceRelative(h, other, mat)
            if self.material is not None:
                self.material.attach(other, self.grab)
            self.attached_to = other
            self._haptic(other)
            self._cursor()
            self.set_highlight(None, None)
        if self.grab is not None and grip:
            # held: only remember where it is on the wrist; the transform is SteamVR's job
            self.rel_override = M.compose(M.inverse(hand_w), M.compose(other_w, self.grab))
            self.override_h = self.size[1]
        elif self.grab is not None:
            # released: save the new pose to config.json and hang it back on the wrist
            self.grab = None
            self._save_offset(self.rel_override)
            self.attached_to = None  # update() re-attaches to the wrist hand with the new pose
            self._haptic(other)
        self.grip_prev = grip
        return self.grab is not None

    # ---- resize by the corner: the top-left corner stays, the panel follows the hand ----

    CORNER_OUT = 56  # px the size handle reaches outside the panel's bottom-right corner
    CORNER_IN = 26  # px of the panel's own edge that still counts as the handle
    CORNER_LEN = 96  # px along each edge from the corner

    def _at_corner(self):
        return bool(self.move_mode and getattr(self, "corner_hover", False))

    def _in_corner(self, px, py):
        """Whether a point (panel px, may be outside the picture) is on the size handle:
        an L along the bottom-right corner, mostly outside the panel."""
        w, h = self.size
        if px > w + self.CORNER_OUT or py > h + self.CORNER_OUT:
            return False
        if px < w - self.CORNER_LEN or py < h - self.CORNER_LEN:
            return False
        return px > w - self.CORNER_IN or py > h - self.CORNER_IN

    def _corner_overlays(self):
        if self.corner_h is None:
            from .panel import corner_handle_image

            self.corner_h = []
            for lit in (False, True):
                hd = self.ov.createOverlay(f"slimewrist.corner.{int(lit)}", "SlimeWrist — уголок размера")
                self.ov.setOverlaySortOrder(hd, 12)
                self.ov.setOverlayInputMethod(hd, openvr.VROverlayInputMethod_None)
                self._upload(hd, corner_handle_image(lit))
                self.corner_h.append(hd)
        return self.corner_h

    def _corner_show(self):
        """The size handle outside the corner: shown on the move page, lit when the ray is on it."""
        want = None
        if self.move_mode and self.visible and self.grab is None and self.hand is not None:
            want = 1 if (self.corner_hover or getattr(self, "resize", None) is not None) else 0
        try:
            hds = self._corner_overlays() if want is not None else self.corner_h
        except Exception as e:
            self.log(f"Уголок размера недоступен: {e}")
            self.corner_h = []
            return
        if want is not None and hds:
            from .panel import CORNER_IMG

            # the picture's box in panel px: its corner circle is the panel's (radius 40)
            w, h = self.size
            side = CORNER_IMG
            cx_px, cy_px = w - 40 + side / 2 - 60, h - 40 + side / 2 - 60
            key = (
                want,
                self.size,
                round(self.panel_w(), 4),
                id(self.rel_override),
                self.override_h,
                self.attached_to,
            )
            if key != self.corner_placed:
                x, y = self._px_to_m(cx_px, cy_px)
                width = side / self.size[0] * self.panel_w()
                for hd in hds:
                    self._place(hd, x, y, 0.0008, width)
                self.corner_placed = key
        if want != self.corner_on:
            for i, hd in enumerate(hds or []):
                (self.ov.showOverlay if i == want else self.ov.hideOverlay)(hd)
            self.corner_on = want

    def _top_left(self):
        """The panel's top-left corner in hand space (the anchor while resizing)."""
        w = self.panel_w()
        h = w * self.size[1] / self.size[0]
        return M.compose(self.centre(), M.from_pose([-w / 2, h / 2, 0], [0, 0, 0]))

    def _start_resize(self, hand_w, other_w):
        anchor = self._top_left()
        x, y, _ = M.to_local(M.compose(hand_w, anchor), M.origin(other_w))
        scale = float(self.cfg["width_m"]) / W_BASE  # metres per px
        self.resize = {
            "anchor": anchor,
            "start": (x, -y),
            "size": (self.size[0], self.size[1]),
            "scale": scale,
            "placed": None,
        }
        self.rel_override, self.override_h = self.centre(), self.size[1]

    def _resizing(self, hand_w, other_w, hand):
        r = self.resize
        x, y, _ = M.to_local(M.compose(hand_w, r["anchor"]), M.origin(other_w))
        dx, dy = (x - r["start"][0]) / r["scale"], (-y - r["start"][1]) / r["scale"]
        lw = max(W_BASE, min(W_MAX, round(r["size"][0] + dx)))
        lh = max(0, min(1400, round(r["size"][1] + dy)))
        d = self.cfg.data
        if abs(lw - int(d.get("layout_w", W_BASE))) >= 6 or abs(lh - int(d.get("layout_h", 0))) >= 6:
            d["layout_w"], d["layout_h"] = lw, lh
            self.layout_changed = True  # the app redraws the panel at the new size
        # keep the top-left corner where it was, whatever size the newest picture has
        w = self.panel_w()
        h = w * self.size[1] / self.size[0]
        rel = M.compose(r["anchor"], M.from_pose([w / 2, -h / 2, 0], [0, 0, 0]))
        key = (round(w, 4), round(h, 4))
        if key != r["placed"]:
            r["placed"] = key
            self.rel_override, self.override_h = rel, self.size[1]
            mat = openvr.HmdMatrix34_t()
            for i in range(3):
                for j in range(4):
                    mat.m[i][j] = rel[i][j]
            for handle in self.handles:
                self.ov.setOverlayTransformTrackedDeviceRelative(handle, hand, mat)
            if self.material is not None:
                self.material.attach(hand, rel)
            self.hl_placed.clear()

    def _end_resize(self):
        self.resize = None
        self._save_offset(self.rel_override)  # also writes layout_w / layout_h
        self.attached_to = None
        self.log(f"Новый размер панели: {self.cfg.get('layout_w')} × {self.cfg.get('layout_h') or 'авто'}")

    def _save_offset(self, rel):
        h = "left" if self.cfg.get("hand", "left") == "left" else "right"
        pos, rot = M.to_pose(rel)
        places = self.cfg.data[offset_key(self.cfg)]
        ref = int(
            round(getattr(self, "override_h", None) or self.size[1])
        )  # the bottom edge stays where it was let go
        places[h] = {
            "pos": [round(v, 4) for v in pos],
            "rot": [round(v, 2) for v in rot],
            "own": True,
            "ref_h": ref,
        }
        other = "right" if h == "left" else "left"
        if not (isinstance(places.get(other), dict) and places[other].get("own")):
            places[other] = dict(mirror_offset(places[h]), ref_h=ref)  # the same place, until set there
        self.cfg.data["shift_cm"] = 0  # shift and tilt are already part of the new pose
        self.cfg.data["tilt_deg"] = 0
        self.cfg.save()
        self.log("Новое положение панели сохранено")

    def _tip(self, dev):
        """The controller «tip» matrix (where the SteamVR laser starts) in controller space.

        Taken from the «tip» component of the SteamVR controller model. The model may load late,
        so retry once a second (without stalling the frame) and use the config fallback meanwhile."""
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
                rm.loadRenderModel_Async(name)  # components may be missing until the model is loaded
            except Exception as e:
                log.once("Загрузка модели контроллера", e)  # «still loading» — try again in a second
            for comp in ("tip", "handgrip"):
                found, cs = rm.getComponentState(name, comp, st, openvr.RenderModel_ControllerMode_State_t())
                if found:
                    if comp == "tip":
                        self.log(f"Луч: кончик контроллера взят из SteamVR ({name})")
                        return _mat(cs.mTrackingToComponentLocal)
            if last:
                comps = [
                    rm.getComponentName(name, i) for i in range(min(40, rm.getComponentCount(name) or 0))
                ]
                self.log(
                    f"Луч: у модели {name} нет «tip», есть: {', '.join(c for c in comps if c) or 'ничего'}. "
                    "Направление луча можно подправить в настройках («Наклон луча»)."
                )
        except Exception as e:
            if last:
                self.log(f"Луч: не удалось узнать кончик контроллера: {e}")
        return None

    def _pointer(self, panel):
        """Finger (tip at the panel) or laser (tip farther away); return the press point in pixels or None."""
        use_poke, use_ray = False, True  # the panel is pressed only with the ray and the trigger
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if (
            (not (use_poke or use_ray))
            or other == openvr.k_unTrackedDeviceIndexInvalid
            or not self.poses[other].bPoseIsValid
        ):
            self.hover_point = None
            self.poke_prev_z = None
            self._cursor()
            self._beam()
            return None
        tip_local = M.compose(
            self._tip(other), M.from_pose([0, 0, 0], [float(self.cfg.get("ray_pitch", 0)), 0, 0])
        )
        other_w = _mat(self.poses[other].mDeviceToAbsoluteTracking)
        tipm = M.compose(other_w, tip_local)
        ox, oy, oz = M.to_local(panel, M.origin(tipm))
        w = self.panel_w()
        h = w * self.size[1] / self.size[0]

        def inside(x, y):
            return abs(x) <= w / 2 + 0.005 and abs(y) <= h / 2 + 0.005

        def to_px(x, y):
            return ((x / w + 0.5) * self.size[0], (0.5 - y / h) * self.size[1])

        press = None
        # --- finger: the tip is right at the panel ---
        if use_poke and inside(ox, oy) and -0.10 < oz < POKE_NEAR:
            self._beam()
            self.hover_point = to_px(ox, oy)
            self._cursor(ox, oy, max(0.0, oz))
            pz = self.poke_prev_z
            if pz is not None and pz > PLANE >= oz and time.time() > self.poke_cool:
                # where the tip crossed the surface (even if it passed through within one frame)
                k = (pz - PLANE) / max(1e-6, pz - oz)
                px0, py0 = self.poke_prev_xy
                press = to_px(px0 + (ox - px0) * k, py0 + (oy - py0) * k)
                self.poke_cool = time.time() + 0.35
                if self._allowed_press(press):
                    self._haptic(other)
                else:
                    press = None
            self.poke_prev_z, self.poke_prev_xy = oz, (ox, oy)
            self.trig_prev = self._trigger(other)
            return press
        self.poke_prev_z = oz if (use_poke and inside(ox, oy) and oz >= POKE_NEAR) else None
        self.poke_prev_xy = (ox, oy)
        # --- laser: where the controller points; the trigger presses ---
        hit = None
        if use_ray:
            d = M.dir_local(
                panel, [-tipm[0][2], -tipm[1][2], -tipm[2][2]]
            )  # the laser runs along the tip's −Z
            if oz > 0 and d[2] < -1e-4:
                t = -oz / d[2]
                hx, hy = ox + d[0] * t, oy + d[1] * t
                if t < RAY_MAX and (inside(hx, hy) or (self.move_mode and self._in_corner(*to_px(hx, hy)))):
                    hit = (hx, hy, t)
        trig = self._trigger(other)
        self.corner_hover = bool(hit and self.move_mode and self._in_corner(*to_px(hit[0], hit[1])))
        if hit:
            self.hover_point = to_px(hit[0], hit[1])
            self._cursor(hit[0], hit[1], hit[2], ray=(other, other_w, tip_local, panel))
            self._beam(other, other_w, tip_local, hit[2])
            outside = not (
                0 <= self.hover_point[0] <= self.size[0] and 0 <= self.hover_point[1] <= self.size[1]
            )
            if trig and not self.trig_prev and time.time() > self.poke_cool and not outside:
                press = self.hover_point
                self.poke_cool = time.time() + 0.25
                if self._allowed_press(press):
                    self._haptic(other)
                else:
                    press = None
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
        except Exception as e:  # a controller turning off mid-read: no press, logged once
            log.once("Состояние курка контроллера", e)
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
            elif ev.eventType in (
                openvr.VREvent_TrackedDeviceActivated,
                openvr.VREvent_TrackedDeviceDeactivated,
            ):
                self.tips.clear()  # the controller reconnected — look up its tip again
        # Once cached auxiliary textures load, no polling of dozens of inactive
        # highlight overlays at 90 Hz. Only panels and outstanding uploads.
        handles = list(self.handles) + list(self._raw_buffers)
        if getattr(self, 'notification', None) is not None:
            handles += self._notice_handles()
        handles += [h for h, files in getattr(self, '_file_uploads', {}).items() if files]
        for h in dict.fromkeys(handles):
            while self.ov.pollNextOverlayEvent(h, ev)[0]:
                if ev.eventType == openvr.VREvent_ImageLoaded:
                    self._image_event(h, True)
                elif ev.eventType == openvr.VREvent_ImageFailed:
                    self._image_event(h, False)
                elif h != self.handle:
                    continue
                elif ev.eventType == openvr.VREvent_MouseMove:
                    # OpenVR mouse coordinates start at the bottom left
                    self.mouse = (ev.data.mouse.x, self.size[1] - ev.data.mouse.y)
                elif ev.eventType == openvr.VREvent_MouseButtonDown:
                    self.mouse = (ev.data.mouse.x, self.size[1] - ev.data.mouse.y)
                    self.mouse_click = True
        return quit_now

    def hover_xy(self):
        return self.hover_point or self.mouse

    def _show(self, on):
        on = bool(on and self.has_image[self.active])
        material = getattr(self, 'material', None)
        if material is not None:
            material.visible(on)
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
        except Exception as e:
            log.once("Вибрация контроллера", e)

    def tick(self):
        """A faint vibration of the pointing controller when hovering a button."""
        other = self.sys.getTrackedDeviceIndexForControllerRole(self.hand_role(other=True))
        if other != openvr.k_unTrackedDeviceIndexInvalid:
            try:
                self.sys.triggerHapticPulse(other, 0, 350)
            except Exception as e:
                log.once("Вибрация контроллера", e)

    def hide_by_user(self):
        self.user_hidden = True
        if self.cfg.get("show_mode") == "button":
            self.toggled = False
            self.user_hidden = False

    def close(self):
        material = getattr(self, 'material', None)
        if material is not None:
            material.close()
        self.cfg.gpu_material = False
        self.pending_image = self.queued_image = None
        self._raw_buffers.clear()
        self._aux_queued.clear()
        try:
            notes = getattr(self, "notice_h", None) or [self.notification]
            for h in (self.cursor, self.beam, *notes, *self.hl_pool.values(), *self.handles):
                if h is not None:
                    try:
                        self.ov.destroyOverlay(h)
                    except Exception as e:  # closing: keep going with the rest
                        log.once("Закрытие оверлея", e)
        finally:
            openvr.shutdown()
            import shutil

            shutil.rmtree(self.tmpdir, ignore_errors=True)


def _mat(m):
    return [[m.m[i][j] for j in range(4)] for i in range(3)]
