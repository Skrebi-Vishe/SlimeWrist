# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""SlimeWrist 2.0: start together with SteamVR or with SlimeVR Server.

* SteamVR: an application manifest (``slimewrist.vrmanifest``) registered through
  ``IVRApplications`` with auto-launch on; SteamVR then starts SlimeWrist itself.
* SlimeVR Server has no way to start other programs, so a small helper
  (``SlimeWrist --watch-slimevr``) starts with Windows (HKCU «Run», no admin rights) and
  opens SlimeWrist when the SlimeVR process appears. It has no window and uses almost no CPU.

Both are off by default and are switched in the settings («Устройства» in VR, «Автозапуск»
on the PC). A second copy started this way closes quietly (``--autostart``).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time

APP_KEY = "skrebi.slimewrist"
RUN_NAME = "SlimeWrist helper"
SLIMEVR_EXE = ("slimevr.exe", "slimevr-server.exe")


def _base():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _launch(extra=()):
    """(program, arguments) that start this SlimeWrist."""
    if getattr(sys, "frozen", False):
        return sys.executable, list(extra)
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pyw = exe[: -len("python.exe")] + "pythonw.exe"
        exe = pyw if os.path.exists(pyw) else exe
    return exe, [os.path.join(_base(), "main.py"), *extra]


def sync_steamvr(cfg, log=print):
    """Turn SteamVR's auto-launch of SlimeWrist on or off to match ``auto_steamvr``."""
    import openvr

    apps = openvr.VRApplications()
    want = bool(cfg.get("auto_steamvr", False))
    installed = bool(apps.isApplicationInstalled(APP_KEY))
    if want:
        exe, args = _launch(["--autostart"])
        manifest = {
            "source": "builtin",
            "applications": [
                {
                    "app_key": APP_KEY,
                    "launch_type": "binary",
                    "binary_path_windows": exe,
                    "arguments": subprocess.list2cmdline(args),
                    "is_dashboard_overlay": True,
                    "strings": {
                        "en_us": {"name": "SlimeWrist", "description": "SlimeVR trackers on your wrist"},
                        "ru_ru": {"name": "SlimeWrist", "description": "Трекеры SlimeVR на запястье"},
                    },
                }
            ],
        }
        path = os.path.join(_base(), "slimewrist.vrmanifest")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        if not installed:
            apps.addApplicationManifest(path, False)
        apps.setApplicationAutoLaunch(APP_KEY, True)
        log("Автозапуск со SteamVR включён")
    elif installed:
        apps.setApplicationAutoLaunch(APP_KEY, False)
        log("Автозапуск со SteamVR выключен")


def sync_windows(cfg, log=print):
    """Register or remove the SlimeVR helper in HKCU «Run» to match ``auto_slimevr``."""
    if sys.platform != "win32":
        return
    import winreg

    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_READ | winreg.KEY_SET_VALUE,
    )
    try:
        if cfg.get("auto_slimevr", False):
            exe, args = _launch(["--watch-slimevr"])
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, subprocess.list2cmdline([exe, *args]))
            if not _helper_running():
                subprocess.Popen([exe, *args], close_fds=True, creationflags=0x08000000)  # no window
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)


def _mutex(name):
    import ctypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, False, name)
    return h, ctypes.get_last_error() == 183


_HELPER = "Global\\Skrebi.SlimeWrist.Helper"


def _helper_running():
    import ctypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
    k.OpenMutexW.restype = ctypes.c_void_p
    h = k.OpenMutexW(0x00100000, False, _HELPER)  # SYNCHRONIZE
    if h:
        k.CloseHandle(h)
        return True
    return False


def watch_slimevr(interval=5.0):
    """The helper: open SlimeWrist each time SlimeVR starts (once per SlimeVR run)."""
    from .runtime_probe import process_running

    handle, exists = _mutex(_HELPER)
    if exists:
        return
    seen = False
    while True:
        try:
            cfg_path = os.path.join(_base(), "config.json")
            with open(cfg_path, encoding="utf-8") as f:
                if not json.load(f).get("auto_slimevr", False):
                    return  # switched off: the helper ends itself
        except (OSError, ValueError):
            pass
        up = any(process_running(n) for n in SLIMEVR_EXE)
        if up and not seen:
            exe, args = _launch(["--autostart"])
            subprocess.Popen([exe, *args], close_fds=True, cwd=_base())
        seen = up
        time.sleep(interval)
