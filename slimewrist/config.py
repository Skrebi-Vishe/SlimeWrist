# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Settings stored in config.json next to the program; edits are picked up on the fly."""

from __future__ import annotations

import copy
import json
import math
import os
from typing import Any

from .i18n import LANGS, tr

DEFAULTS: dict[str, Any] = {
    "_help": tr(
        "Эти настройки удобнее менять в SlimeWrist: окно на ПК → «Настройки» или кнопка на VR-панели."
    ),
    "lang": "auto",  # interface language: auto = the Windows language; applies after a restart
    "hand": "left",
    "show_mode": "wrist",
    "button": "menu",
    "wrist_angle": 55,
    "width_m": 0.15,
    "layout_w": 700,  # panel layout width, px: 700 is the standard panel, wider gives more room
    "layout_h": 0,  # minimum panel height, px; 0 = as tall as the content needs
    "offset": {  # back of the wrist, like a watch: the place set by hand in the headset (2.0)
        "left": {"pos": [-0.1232, -0.0364, 0.0985], "rot": [58.68, 84.32, 165.51], "ref_h": 890},
        "right": {"pos": [0.1232, -0.0364, 0.0985], "rot": [58.68, -84.32, -165.51], "ref_h": 890},
    },
    "side": "back",  # back — on the back of the wrist (like a watch), palm — on the palm side
    "offset_palm": {  # inner side of the wrist, fingers up — text stays level
        "left": {"pos": [0.035, -0.01, 0.16], "rot": [90, 180, 90]},
        "right": {"pos": [-0.035, -0.01, 0.16], "rot": [90, 180, -90]},
    },
    "shift_cm": 0,  # shift along the arm: plus — towards the hand, minus — towards the elbow
    "tilt_deg": 0,  # panel tilt
    "poke": True,
    "ray": True,  # controller laser + trigger
    "ray_pitch": 0,  # laser direction correction up/down, degrees
    "poke_tip": [0.0, -0.015, -0.075],
    "laser": False,
    "clock": True,
    "vr_compact": False,
    "vr_panel": "collapsed",  # "expanded" keeps all trackers open on the wrist
    "order": "body",
    "desktop_layout": "tiles",
    "vr_background": "solid",
    "desktop_background": "soft",
    "desktop_sampling": "balanced",
    "pc_scale": 100,  # size of the PC window, %
    "pc_window": None,  # where the PC window was closed: monitor, place, size, maximized
    "tray": True,  # the window hides to the tray on close or minimize; «Выйти» is in the tray menu
    "tray_told": False,  # the «работает в трее» hint was shown once: never again
    "check_updates": True,  # ask GitHub for a newer release (installing always needs a click)
    "low_battery": 20,
    "warmup_all": False,  # the 20-minute warm-up for every sensor, not only BMI160 / BMI270
    "notify": True,  # short notices in front of the headset
    "notify_pos": "bottom",  # top_left, top, top_right, bottom_left, bottom, bottom_right
    "notify_size": "m",  # s, m, l
    "notify_dx_cm": 0,  # notices moved right (+) or left (−), cm at ~1 m
    "notify_dy_cm": 0,  # notices moved up (+) or down (−) from their place, cm at ~1 m
    "slimevr_host": "127.0.0.1",
    "slimevr_port": 21110,
    # 2.0: SteamVR devices, notices and the session
    "dev_show": True,
    "buzz": True,  # vibrate the panel's controller with a 2.0 notice  # headset and controllers in the open VR panel and on the PC
    "hmd_warn": "both",  # headset charge notices: both = 20 and 10 %, 10 = only 10 %, off
    "break_h": 2,  # break reminder after N hours in VR (quarters of an hour allowed), 0 = off
    "reset_remind": "off",  # «Давно не было сброса» after 20 / 40 / 60 minutes without a reset
    "economy": True,  # few frames in VR: the panel drops its animations until there are enough
    "wake_hmd": "10",  # sleep mode: wake up if the headset drops below this charge
    "auto_steamvr": False,  # open SlimeWrist together with SteamVR (SteamVR app manifest)
    "auto_slimevr": False,  # a tray helper starts with Windows and opens SlimeWrist with SlimeVR Server
    "tile_size": "m",  # PC tiles: s, m, l
}


CHOICES = {
    "lang": ("auto", *LANGS),
    "hand": ("left", "right"),
    "hmd_warn": ("both", "10", "off"),
    "wake_hmd": ("10", "5", "off"),
    "reset_remind": ("off", "20", "40", "60"),
    "tile_size": ("s", "m", "l"),
    "show_mode": ("wrist", "always", "button"),
    "button": ("menu", "grip", "a", "trigger"),
    "order": ("body", "name"),
    "desktop_layout": ("tiles", "list"),
    "vr_background": ("soft", "solid"),
    "desktop_background": ("soft", "solid"),
    "desktop_sampling": ("balanced", "gpu"),
    "pc_scale": (80, 90, 100, 110),
    "side": ("back", "palm"),
    "vr_panel": ("collapsed", "expanded"),
    "notify_pos": ("top_left", "top", "top_right", "bottom_left", "bottom", "bottom_right"),
    "notify_size": ("s", "m", "l"),
}
NUMBERS = {  # key: (minimum, maximum, integer?)
    "wrist_angle": (5, 89, False),
    "width_m": (0.03, 0.6, False),
    "low_battery": (0, 100, True),
    "break_h": (0, 6, False),
    "slimevr_port": (1, 65535, True),
    "shift_cm": (-15, 15, True),
    "notify_dx_cm": (-40, 40, True),
    "notify_dy_cm": (-40, 40, True),
    "tilt_deg": (-60, 60, True),
    "ray_pitch": (-90, 90, True),
    "layout_w": (700, 1100, True),
    "layout_h": (0, 1400, True),
}
BOOLS = (
    "poke",
    "ray",
    "laser",
    "clock",
    "vr_compact",
    "notify",
    "tray",
    "tray_told",
    "warmup_all",
    "economy",
)
OLD_OFFSETS = {  # first version's default position (palm side) — replaced with the new one
    "left": {"pos": [0.03, -0.01, 0.15], "rot": [0, 90, 0]},
    "right": {"pos": [-0.03, -0.01, 0.15], "rot": [0, -90, 0]},
}


def _vec3(v):
    return (
        isinstance(v, list)
        and len(v) == 3
        and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)
    )


def mirror_offset(o: dict) -> dict:
    """The same panel place on the other hand: the controllers are mirror images across X."""
    from . import mathx as M

    m = M.from_pose(o["pos"], o["rot"])
    s = (-1.0, 1.0, 1.0)
    mm = [[s[i] * m[i][j] * s[j] for j in range(3)] + [s[i] * m[i][3]] for i in range(3)]
    pos, rot = M.to_pose(mm)
    return {"pos": [round(v, 4) for v in pos], "rot": [round(v, 2) for v in rot]}


def carry_to_hand(data: dict, hand: str) -> None:
    """Switching hands keeps the panel where it was, mirrored: both «как часы» and «на ладони».

    A place the user set on that hand itself («Переместить рукой», marked ``own``) is kept:
    controllers are not always exact mirror images, so each hand may need its own place."""
    other = "left" if hand == "right" else "right"
    for key in ("offset", "offset_palm"):
        places = data.get(key)
        if isinstance(places, dict) and isinstance(places.get(other), dict):
            mine = places.get(hand)
            if isinstance(mine, dict) and mine.get("own"):
                continue
            places[hand] = mirror_offset(places[other])


def offset_key(cfg) -> str:
    """The position in use: on the back of the wrist or on the palm side."""
    return "offset_palm" if cfg.get("side", "back") == "palm" else "offset"


def validate(data: dict) -> list[str]:
    """Replace invalid values with defaults; return a list of what was fixed."""
    bad = []
    for k, ok in CHOICES.items():
        if data.get(k) not in ok:
            bad.append(k)
            data[k] = DEFAULTS[k]
    for k, (lo, hi, integer) in NUMBERS.items():
        v = data.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            bad.append(k)
            data[k] = DEFAULTS[k]
        elif integer:
            data[k] = int(v)
    for k in BOOLS:
        if not isinstance(data.get(k), bool):
            bad.append(k)
            data[k] = DEFAULTS[k]
    if not _vec3(data.get("poke_tip")):
        bad.append("poke_tip")
        data["poke_tip"] = list(DEFAULTS["poke_tip"])
    for key in ("offset", "offset_palm"):
        off = data.get(key)
        if not isinstance(off, dict):
            bad.append(key)
            data[key] = copy.deepcopy(DEFAULTS[key])
            continue
        for h in ("left", "right"):
            o = off.get(h)
            if not (isinstance(o, dict) and _vec3(o.get("pos")) and _vec3(o.get("rot"))):
                bad.append(f"{key}.{h}")
                off[h] = copy.deepcopy(DEFAULTS[key][h])
    if not isinstance(data.get("slimevr_host"), str) or not data.get("slimevr_host"):
        bad.append("slimevr_host")
        data["slimevr_host"] = DEFAULTS["slimevr_host"]
    return bad


def _merge(base, extra):
    out = copy.deepcopy(base)
    for k, v in (extra or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


class Config:
    def __init__(self, path):
        self.path = path
        self.mtime = None
        self.data = copy.deepcopy(DEFAULTS)
        self.error = ""
        if not os.path.exists(path):
            self.save()
        self.reload()

    def save(self):
        """Write through a temporary file so an interrupted write cannot corrupt config.json."""
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
        try:  # our own write is not an outside change: reload() must not re-read it
            self.mtime = os.path.getmtime(self.path)
        except OSError:
            pass

    def reload(self):
        """Reload the file if it changed; return True if the settings changed."""
        try:
            m = os.path.getmtime(self.path)
        except OSError:
            return False
        if m == self.mtime:
            return False
        self.mtime = m
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError(
                    tr("файл должен начинаться с {open} и заканчиваться {close}", open="{", close="}")
                )
            data = _merge(DEFAULTS, raw)
            # a saved place is whole: the default's «ref_h» must not merge into an older place
            # saved without it (it would move that panel)
            for key in ("offset", "offset_palm"):
                saved = raw.get(key)
                if isinstance(saved, dict) and isinstance(data.get(key), dict):
                    for h in ("left", "right"):
                        if isinstance(saved.get(h), dict):
                            data[key][h] = copy.deepcopy(saved[h])
            migrated = False
            for h in ("left", "right"):
                if isinstance(data.get("offset"), dict) and data["offset"].get(h) == OLD_OFFSETS[h]:
                    data["offset"][h] = copy.deepcopy(DEFAULTS["offset"][h])
                    migrated = True
            bad = validate(data)
            self.data = data
            if migrated:
                self.save()
            self.error = (
                tr("В config.json неверно: {keys} — взяты стандартные значения", keys=", ".join(bad))
                if bad
                else ""
            )
        except (OSError, ValueError) as e:
            self.error = tr("Ошибка в config.json: {e}", e=e)
            return False
        return True

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, d=None):
        return self.data.get(k, d)
