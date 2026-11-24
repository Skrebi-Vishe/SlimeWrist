"""Настройки из файла config.json рядом с программой. Изменения подхватываются на лету."""
import copy
import json
import math
import os

DEFAULTS = {
    "_help": "Описание каждой настройки — в файле README.md, раздел «Настройки».",
    "hand": "left",
    "show_mode": "wrist",
    "button": "menu",
    "wrist_angle": 55,
    "width_m": 0.12,
    "offset": {   # тыльная сторона запястья, как у часов
        "left": {"pos": [-0.035, -0.01, 0.16], "rot": [0, 90, 180]},
        "right": {"pos": [0.035, -0.01, 0.16], "rot": [0, -90, 180]},
    },
    "side": "back",       # back — на тыльной стороне (как часы), palm — на ладони
    "offset_palm": {      # на внутренней стороне запястья, пальцы вверх — текст ровно
        "left": {"pos": [0.035, -0.01, 0.16], "rot": [90, 180, 90]},
        "right": {"pos": [-0.035, -0.01, 0.16], "rot": [90, 180, -90]},
    },
    "shift_cm": 0,        # сдвиг вдоль руки: плюс — к кисти, минус — к локтю
    "tilt_deg": 0,        # наклон панели
    "poke": True,
    "ray": True,          # луч от контроллера + курок
    "ray_pitch": 0,       # поправка направления луча вверх/вниз, градусы
    "poke_tip": [0.0, -0.015, -0.075],
    "laser": False,
    "clock": True,
    "vr_compact": False,
    "order": "body",
    "desktop_layout": "tiles",
    "vr_background": "solid",
    "desktop_background": "soft",
    "desktop_sampling": "balanced",
    "low_battery": 20,
    "slimevr_host": "127.0.0.1",
    "slimevr_port": 21110,
}


CHOICES = {
    "hand": ("left", "right"),
    "show_mode": ("wrist", "always", "button"),
    "button": ("menu", "grip", "a", "trigger"),
    "order": ("body", "name"),
    "desktop_layout": ("tiles", "list"),
    "vr_background": ("soft", "solid"),
    "desktop_background": ("soft", "solid"),
    "desktop_sampling": ("balanced", "gpu"),
    "side": ("back", "palm"),
}
NUMBERS = {  # ключ: (минимум, максимум, целое ли)
    "wrist_angle": (5, 89, False),
    "width_m": (0.03, 0.6, False),
    "low_battery": (0, 100, True),
    "slimevr_port": (1, 65535, True),
    "shift_cm": (-15, 15, True),
    "tilt_deg": (-60, 60, True),
    "ray_pitch": (-90, 90, True),
}
BOOLS = ("poke", "ray", "laser", "clock", "vr_compact")
OLD_OFFSETS = {  # стандартное положение первой версии (на стороне ладони) — заменяем на новое
    "left": {"pos": [0.03, -0.01, 0.15], "rot": [0, 90, 0]},
    "right": {"pos": [-0.03, -0.01, 0.15], "rot": [0, -90, 0]},
}


def _vec3(v):
    return (isinstance(v, list) and len(v) == 3
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v))


def offset_key(cfg):
    """Какое положение сейчас в ходу: на тыльной стороне или на ладони."""
    return "offset_palm" if cfg.get("side", "back") == "palm" else "offset"


def validate(data):
    """Заменить неверные значения на стандартные. Вернуть список того, что исправлено."""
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
        """Записать через временный файл: если что-то прервёт запись, config.json не испортится."""
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def reload(self):
        """Перечитать файл, если он изменился. Вернуть True, если настройки поменялись."""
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
                raise ValueError("файл должен начинаться с { и заканчиваться }")
            data = _merge(DEFAULTS, raw)
            migrated = False
            for h in ("left", "right"):
                if isinstance(data.get("offset"), dict) and data["offset"].get(h) == OLD_OFFSETS[h]:
                    data["offset"][h] = copy.deepcopy(DEFAULTS["offset"][h])
                    migrated = True
            bad = validate(data)
            self.data = data
            if migrated:
                self.save()
                self.mtime = os.path.getmtime(self.path)
            self.error = ("В config.json неверно: " + ", ".join(bad) + " — взяты стандартные значения") if bad else ""
        except (OSError, ValueError) as e:
            self.error = f"Ошибка в config.json: {e}"
            return False
        return True

    def __getitem__(self, k):
        return self.data[k]

    def get(self, k, d=None):
        return self.data.get(k, d)
