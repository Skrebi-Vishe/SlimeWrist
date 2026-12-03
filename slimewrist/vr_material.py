# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Opaque, independently updated VR material. Samples a ring AROUND the panel.

The public mirror is already composited: pixels hidden by an opaque overlay
cannot be recovered. This is an ambient estimate, never an exact behind-panel
capture. Mask current AND previous panel positions to avoid colour feedback.
"""

import ctypes as C
import time

import openvr

from . import log
from . import mathx as M
from .ambient_field import COLS, ROWS, field_from_samples, smooth
from .gpu_material import GPU


def matrix(value):
    return [[value.m[i][j] for j in range(4)] for i in range(3)]


def project_panel(panel, head, eye, projection, width, aspect):
    inverse = M.inverse(M.compose(head, eye))
    left, right, top, bottom = projection
    points = []
    for x, y in (
        (-width / 2, -width * aspect / 2),
        (-width / 2, width * aspect / 2),
        (width / 2, -width * aspect / 2),
        (width / 2, width * aspect / 2),
    ):
        point = M.apply(inverse, M.apply(panel, [x, y, 0]))
        depth = -point[2]
        if depth < 0.03:
            return None
        points.append(
            ((point[0] / depth - left) / (right - left), (-point[1] / depth - top) / (bottom - top))
        )
    rect = (
        min(v[0] for v in points),
        min(v[1] for v in points),
        max(v[0] for v in points),
        max(v[1] for v in points),
    )
    if rect[2] <= 0 or rect[0] >= 1 or rect[3] <= 0 or rect[1] >= 1:
        return None
    return rect


def sample_bounds(rect, previous=None):
    if previous:
        rect = (
            min(rect[0], previous[0]),
            min(rect[1], previous[1]),
            max(rect[2], previous[2]),
            max(rect[3], previous[3]),
        )
    # Safety margin covers mirror/pose timing and anti-aliased edge pixels.
    mask = (rect[0] - 0.025, rect[1] - 0.025, rect[2] + 0.025, rect[3] + 0.025)
    crop = (max(0, mask[0] - 0.12), max(0, mask[1] - 0.12), min(1, mask[2] + 0.12), min(1, mask[3] + 0.12))
    return crop, mask


def mirror_functions(compositor):
    # python-openvr's generated wrapper passes void* as byref(void*). Correct the
    # ABI here: passing a stack address instead of ID3D11Device* can crash native VR.
    table = compositor.function_table
    get = C.WINFUNCTYPE(C.c_int, C.c_int, C.c_void_p, C.POINTER(C.c_void_p))(
        C.cast(table.getMirrorTextureD3D11, C.c_void_p).value
    )
    release = C.WINFUNCTYPE(None, C.c_void_p)(C.cast(table.releaseMirrorTextureD3D11, C.c_void_p).value)
    return get, release


def scene_field(values, crop, panel, head, eye, projection, width, aspect):
    """Project surrounding scene colours onto the panel's own axes/plane."""
    eye_to_panel = M.compose(M.inverse(panel), M.compose(head, eye))
    origin = M.apply(eye_to_panel, [0, 0, 0])
    samples = []
    left, right, top, bottom = projection
    for index, rgb in enumerate(values):
        if rgb is None:
            continue
        u = crop[0] + (index % COLS + 0.5) / COLS * (crop[2] - crop[0])
        v = crop[1] + (index // COLS + 0.5) / ROWS * (crop[3] - crop[1])
        target = M.apply(eye_to_panel, [left + u * (right - left), -(top + v * (bottom - top)), -1])
        direction = [b - a for a, b in zip(origin, target)]
        if abs(direction[2]) < 1e-6:
            continue
        t = -origin[2] / direction[2]
        if t <= 0:
            continue
        x = origin[0] + t * direction[0]
        y = origin[1] + t * direction[1]
        samples.append((max(0, min(1, 0.5 + x / width)), max(0, min(1, 0.5 - y / (width * aspect))), rgb))
    return field_from_samples(samples)


class VRAmbient:
    def __init__(self, owner):
        self.owner = owner
        self.ov = owner.ov
        self.log = owner.log
        self.gpu = None
        self.handle = None
        self.mirror = None
        self.failed = False
        self.next_sample = 0.0
        self.next_acquire = 0.0
        self.rgb = None
        self.previous = None
        self.last_tick = None
        self.pressure_pauses = 0
        self.size = owner.size
        self.enabled = True
        self.shown = False
        self._transform_key = None
        self.compositor = openvr.VRCompositor()
        self.get_mirror, self.release_mirror = mirror_functions(self.compositor)
        self.eye = matrix(owner.sys.getEyeToHeadTransform(openvr.Eye_Left))
        self.projection = owner.sys.getProjectionRaw(openvr.Eye_Left)
        try:
            self.gpu = GPU(owner.sys.getDXGIOutputInfo())
            # Scene colour is composited into the opaque panel texture. A
            # second OpenVR overlay used to cause a visible edge/flicker when
            # the compositor was late, especially through Virtual Desktop.
            self.handle = None
            self.configure()
        except Exception:
            self.close()
            raise

    def configure(self):
        self.enabled = self.owner.cfg.get('vr_background', 'soft') == 'soft'
        if self.handle is not None:
            self.ov.setOverlayWidthInMeters(self.handle, float(self.owner.cfg['width_m']))
            if not self.enabled:
                self.visible(False)

    def attach(self, hand, relative):
        if self.handle is None:
            return
        key = (hand, tuple(v for row in relative for v in row))
        if key == self._transform_key:
            return
        value = openvr.HmdMatrix34_t()
        for i in range(3):
            for j in range(4):
                value.m[i][j] = relative[i][j]
        self.ov.setOverlayTransformTrackedDeviceRelative(self.handle, hand, value)
        self._transform_key = key

    def visible(self, on):
        if self.handle is None:
            return
        want = bool(on and self.enabled)
        if want != self.shown:
            (self.ov.showOverlay if want else self.ov.hideOverlay)(self.handle)
            self.shown = want

    def present(self):
        if self.handle is None:
            return
        pointer = self.gpu.background(self.size, self.rgb)
        texture = openvr.Texture_t()
        texture.handle = C.c_void_p(pointer)
        texture.eType = openvr.TextureType_DirectX
        texture.eColorSpace = openvr.ColorSpace_Gamma
        self.ov.setOverlayTexture(self.handle, texture)

    def resize(self, size):
        if self.size != size:
            self.size = size
            if self.failed:
                self.fallback()
            else:
                try:
                    self.present()
                except Exception as exc:
                    self.fail(exc)

    def fallback(self):
        from .panel import Canvas, draw_background

        cv = Canvas(*self.size)
        draw_background(cv, 255)
        self.owner._upload(self.handle, cv.final())

    def fail(self, exc):
        if not self.failed:
            self.log(f'Фон VR: использую обычный фон ({exc})')
        self.failed = True
        self.fallback()

    def update(self, panel, head):
        now = time.monotonic()
        previous_tick = getattr(self, "last_tick", None)
        self.last_tick = now
        # When the UI/runtime is stalling, keep the finished material instead of
        # adding more ambient GPU work. Tracking and buttons stay independent.
        if previous_tick is not None and now - previous_tick > 0.075:
            self.next_sample = max(self.next_sample, now + 0.25)
            self.pressure_pauses = getattr(self, "pressure_pauses", 0) + 1
        if not self.enabled or not self.owner.visible or self.failed or now < self.next_sample:
            return
        self.next_sample = now + 0.05
        if self.mirror is None:
            if now < self.next_acquire:
                return
            self.next_acquire = now + 1.0
            pointer = C.c_void_p()
            code = self.get_mirror(openvr.Eye_Left, self.gpu.device, C.byref(pointer))
            if code or not pointer.value:
                return
            self.mirror = pointer.value
        rect = project_panel(
            panel,
            head,
            self.eye,
            self.projection,
            float(self.owner.cfg['width_m']),
            self.size[1] / self.size[0],
        )
        if rect is None:
            return
        crop, mask = sample_bounds(rect, self.previous)
        self.previous = rect
        try:
            values = self.gpu.field(self.mirror, crop, mask)
            color = (
                scene_field(
                    values,
                    crop,
                    panel,
                    head,
                    self.eye,
                    self.projection,
                    float(self.owner.cfg['width_m']),
                    self.size[1] / self.size[0],
                )
                if values
                else None
            )
            # Follow a moved panel over a short, calm transition instead of
            # snapping to every new scene sample. At 20 Hz this is roughly a
            # quarter-second visual response and avoids VR flicker.
            color = smooth(self.rgb, color, factor=0.18)
            if color is not None and color != self.rgb:
                self.rgb = color
                self.owner.cfg._ambient_field = color
                self.owner.cfg._ambient_revision = getattr(self.owner.cfg, '_ambient_revision', 0) + 1
        except Exception as exc:
            self.fail(exc)

    def close(self):
        if self.mirror is not None:
            try:
                self.release_mirror(self.mirror)
            except Exception as e:
                log.once("Освобождение зеркала SteamVR", e)
            self.mirror = None
        if self.handle is not None:
            try:
                self.ov.destroyOverlay(self.handle)
            except Exception as e:  # best effort while closing
                log.once("Закрытие фона панели", e)
            self.handle = None
        if self.gpu:
            self.gpu.close()
            self.gpu = None
