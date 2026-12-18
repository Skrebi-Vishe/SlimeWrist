# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""SlimeWrist 2.0: the headset, controllers and other trackers as SteamVR sees them.

Read-only: charge, charging, tracking and role of every device, plus the base stations.
Device icons are the ones SteamVR itself shows (``Prop_NamedIconPathDeviceReady_String``),
resolved on the user's PC at run time — no headset or tracker icons ship with the app.

The FBT kit (Vive, Tundra, PICO Motion) is told by the trackers' driver; kits are never
mixed on the panel: with SlimeVR trackers online the SlimeVR kit wins.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

from .i18n import tk, tr

KITS = {"vive": "Vive Tracker", "tundra": "Tundra", "pico": "PICO Motion"}
HIST_STEP = 30.0  # s between points of the charge chart
HIST_KEEP = 6 * 3600.0  # s of charge history kept for the chart
POLL = 2.0  # seconds between property reads (poses come every frame anyway)
WINDOW = 600.0  # seconds of charge history for the «хватит ещё» forecast

# SteamVR tracker roles («Управление трекерами») → short label, abbreviation
ROLES = {
    "waist": (tr("Пояс"), tk("abbr.role.waist", "ПС")),
    "chest": (tr("Грудь"), tk("abbr.role.chest", "ГР")),
    "left_foot": (tr("Нога Л"), tk("abbr.role.left_foot", "НЛ")),
    "right_foot": (tr("Нога П"), tk("abbr.role.right_foot", "НП")),
    "left_knee": (tr("Колено Л"), tk("abbr.role.left_knee", "КЛ")),
    "right_knee": (tr("Колено П"), tk("abbr.role.right_knee", "КП")),
    "left_elbow": (tr("Локоть Л"), tk("abbr.role.left_elbow", "ЛЛ")),
    "right_elbow": (tr("Локоть П"), tk("abbr.role.right_elbow", "ЛП")),
    "left_shoulder": (tr("Плечо Л"), tk("abbr.role.left_shoulder", "ПЛ")),
    "right_shoulder": (tr("Плечо П"), tk("abbr.role.right_shoulder", "ПП")),
    "left_wrist": (tr("Запястье Л"), tk("abbr.role.left_wrist", "ЗЛ")),
    "right_wrist": (tr("Запястье П"), tk("abbr.role.right_wrist", "ЗП")),
    "left_ankle": (tr("Лодыжка Л"), tk("abbr.role.left_ankle", "ЛдЛ")),
    "right_ankle": (tr("Лодыжка П"), tk("abbr.role.right_ankle", "ЛдП")),
    "left_thigh": (tr("Бедро Л"), tk("abbr.role.left_thigh", "БЛ")),
    "right_thigh": (tr("Бедро П"), tk("abbr.role.right_thigh", "БП")),
}


@dataclass
class Device:
    index: int
    kind: str  # hmd, left, right, tracker, base
    model: str = ""
    driver: str = ""
    serial: str = ""
    battery: float | None = None  # 0..100
    charging: bool = False
    valid: bool = True  # pose valid / tracking ok
    connected: bool = True
    role: str = ""
    icon: str | None = None  # absolute path of SteamVR's own icon
    minutes_left: float | None = None
    rate: float | None = None  # % per minute

    @property
    def name(self) -> str:
        if self.kind == "hmd":
            return tr("Шлем")
        if self.kind == "left":
            return tr("Левый контроллер")
        if self.kind == "right":
            return tr("Правый контроллер")
        if self.kind == "base":
            return tr("Базовая станция")
        return ROLES.get(self.role, (self.role or tr("Трекер"), ""))[0]

    @property
    def short(self) -> str:
        return {"hmd": tr("Шлем"), "left": tr("Контр. Л"), "right": tr("Контр. П")}.get(self.kind, self.name)

    @property
    def abbr(self) -> str:
        return ROLES.get(self.role, ("", tk("abbr.tracker", "ТР")))[1]


@dataclass
class Forecast:
    """Charge history per device → % per minute and minutes left (only while discharging)."""

    hist: dict = field(default_factory=dict)

    def add(self, key, pct, charging, now):
        h = self.hist.setdefault(key, [])
        if charging:
            h.clear()
            return None, None
        h.append((now, pct))
        while h and now - h[0][0] > WINDOW:
            h.pop(0)
        if len(h) < 2 or h[-1][0] - h[0][0] < 120:
            return None, None
        drop = h[0][1] - h[-1][1]
        minutes = (h[-1][0] - h[0][0]) / 60
        if drop <= 0 or minutes <= 0:
            return None, None
        rate = drop / minutes
        return pct / rate, rate


def fmt_left(minutes):
    if minutes is None:
        return "—"
    m = int(minutes)
    return tr("{h} ч {m:02d} мин", h=m // 60, m=m % 60) if m >= 60 else tr("{m} мин", m=m)


def kit_of(devices) -> str | None:
    """«vive» / «tundra» / «pico» by the trackers' driver or model; None without trackers."""
    for d in devices:
        if d.kind != "tracker":
            continue
        s = f"{d.driver} {d.model}".lower()
        if "tundra" in s:
            return "tundra"
        if "pico" in s or "swift" in s:
            return "pico"
        if "htc" in s or "vive" in s or "lighthouse" in s:
            return "vive"
    return None


def is_slimevr(d) -> bool:
    return "slime" in f"{d.driver} {d.model}".lower()


class SteamVRDevices:
    """Polls the OpenVR system (``openvr.IVRSystem``) a few times a second at most."""

    def __init__(self):
        self.devices: list[Device] = []
        self.forecast = Forecast()
        self.next_poll = 0.0
        self._icons: dict = {}
        self._described: set = set()  # devices already written to the journal
        # 2.0, PC window: the charge of the headset and controllers over the session (one point
        # every HIST_STEP s, at most HIST_KEEP s) and since when each one has been connected
        self.history: dict = {}
        self.since: dict = {}

    def poll(self, system, poses=None, now=None):
        now = now if now is not None else time.monotonic()
        if now < self.next_poll or system is None:
            return self.devices
        self.next_poll = now + POLL
        try:
            self.devices = self._read(system, poses, now)
        except Exception:  # SteamVR going down mid-read: keep the last list
            pass
        self._remember(now)
        return self.devices

    def _remember(self, now):
        here = set()
        for d in self.devices:
            if d.kind not in ("hmd", "left", "right") or not d.connected:
                continue
            here.add(d.kind)
            self.since.setdefault(d.kind, now)
            if d.battery is None:
                continue
            h = self.history.setdefault(d.kind, [])
            if not h or now - h[-1][0] >= HIST_STEP:
                h.append((now, d.battery))
                while now - h[0][0] > HIST_KEEP:
                    h.pop(0)
        for kind in list(self.since):
            if kind not in here:  # switched off: its time on the link starts again
                self.since.pop(kind)

    def _read(self, system, poses, now):
        import openvr as V

        out = []
        for i in range(V.k_unMaxTrackedDeviceCount):
            cls = system.getTrackedDeviceClass(i)
            if cls == V.TrackedDeviceClass_Invalid:
                continue

            def sprop(p, i=i):
                try:
                    return system.getStringTrackedDeviceProperty(i, p)
                except Exception:
                    return ""

            def fprop(p, i=i):
                try:
                    return system.getFloatTrackedDeviceProperty(i, p)
                except Exception:
                    return None

            def bprop(p, i=i):
                try:
                    return bool(system.getBoolTrackedDeviceProperty(i, p))
                except Exception:
                    return False

            if cls == V.TrackedDeviceClass_HMD:
                kind = "hmd"
            elif cls == V.TrackedDeviceClass_Controller:
                role = system.getControllerRoleForTrackedDeviceIndex(i)
                kind = (
                    "left"
                    if role == V.TrackedControllerRole_LeftHand
                    else "right"
                    if role == V.TrackedControllerRole_RightHand
                    else "tracker"
                )
            elif cls == V.TrackedDeviceClass_GenericTracker:
                kind = "tracker"
            elif cls == V.TrackedDeviceClass_TrackingReference:
                kind = "base"
            else:
                continue
            d = Device(
                i,
                kind,
                sprop(V.Prop_ModelNumber_String),
                sprop(V.Prop_TrackingSystemName_String),
                sprop(V.Prop_SerialNumber_String),
            )
            if kind != "base" and bprop(V.Prop_DeviceProvidesBatteryStatus_Bool):
                b = fprop(V.Prop_DeviceBatteryPercentage_Float)
                d.battery = None if b is None else max(0.0, min(100.0, b * 100))
                d.charging = bprop(V.Prop_DeviceIsCharging_Bool)
                if d.battery is not None:
                    d.minutes_left, d.rate = self.forecast.add(d.serial or i, d.battery, d.charging, now)
            d.connected = system.isTrackedDeviceConnected(i)
            if poses is not None:
                d.valid = bool(poses[i].bPoseIsValid) and d.connected
            if kind == "tracker":
                d.role = self._role(sprop(V.Prop_ControllerType_String))
            d.icon = self._icon(sprop(V.Prop_NamedIconPathDeviceReady_String))
            key = (kind, d.serial or i)
            if kind != "base" and key not in self._described:
                # once per device: what SteamVR says it is (a stream like Virtual Desktop may present
                # one headset's controllers as another's — this shows what we can tell them by)
                self._described.add(key)
                props = {
                    "модель": d.model,
                    "производитель": sprop(V.Prop_ManufacturerName_String),
                    "система": d.driver,
                    "3D-модель": sprop(V.Prop_RenderModelName_String),
                    "тип": sprop(V.Prop_ControllerType_String),
                    "профиль": sprop(V.Prop_InputProfilePath_String),
                    "значок": sprop(V.Prop_NamedIconPathDeviceReady_String),
                }
                print(f"SteamVR: {kind} · " + " · ".join(f"{k}: {v}" for k, v in props.items() if v))
            out.append(d)
        return out

    @staticmethod
    def _role(text):
        t = (text or "").lower().replace("vive_tracker_", "").replace("tracker_", "")
        for key in ROLES:
            if key.replace("_", "") in t.replace("_", ""):
                return key
        return t

    def _icon(self, path):
        """``{driver}/icons/x.png`` → an absolute file on this PC (cached), or None."""
        if not path:
            return None
        if path in self._icons:
            return self._icons[path]
        full = None
        try:
            import openvr as V

            full = V.VRResources().getResourceFullPath(path, "") or None
        except Exception:
            full = None
        if full and not os.path.exists(full):
            full = None
        self._icons[path] = full
        return full

    # ------------------------------------------------------------ views

    def kit(self) -> str | None:
        return kit_of([d for d in self.devices if not is_slimevr(d)])

    def headset_and_controllers(self):
        order = {"hmd": 0, "left": 1, "right": 2}
        return sorted((d for d in self.devices if d.kind in order), key=lambda d: order[d.kind])

    def kit_trackers(self):
        return [d for d in self.devices if d.kind == "tracker" and not is_slimevr(d)]

    def bases(self):
        return [d for d in self.devices if d.kind == "base"]
