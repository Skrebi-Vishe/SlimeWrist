# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""SlimeWrist — a SlimeVR tracker panel on your wrist in SteamVR.

python main.py            — the panel in VR (plus the PC window)
python main.py --desktop  — the PC window only, no headset needed
python main.py --panel    — the wrist panel in a window: the mouse acts as the laser
python main.py --demo     — isolated demo data: no network, no config.json
python main.py --shots D  — save pictures of the PC window (demo data) into folder D
python main.py --install  — only install the Python packages
"""

import importlib
import os
import subprocess
import sys

# pythonw has no console: send output to a log file so the GUI starts like a normal app
# and errors are not lost.
if sys.stdout is None:
    from slimewrist import __version__
    from slimewrist.log import open_journal

    _app_dir = (
        os.path.dirname(sys.executable)
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__))
    )
    open_journal(os.path.join(_app_dir, "slimewrist.log"), __version__)
else:
    import faulthandler

    faulthandler.enable()  # with a console: native crashes print a Python stack there

NEEDED = {"openvr": "openvr", "PIL": "Pillow", "flatbuffers": "flatbuffers", "PySide6": "PySide6"}
_single_instance_handle = None


def i18n_tr(text, **kw):
    from slimewrist.i18n import tr

    return tr(text, **kw)


def wait_for_previous():
    """«--wait-pid N»: a restart from the settings (a new language) waits for the old SlimeWrist
    to close, so the second-start check does not stop the new one."""
    if "--wait-pid" not in sys.argv or sys.platform != "win32":
        return
    try:
        import ctypes

        pid = int(sys.argv[sys.argv.index("--wait-pid") + 1])
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            kernel32.WaitForSingleObject(handle, 20000)
            kernel32.CloseHandle(handle)
    except (ValueError, IndexError, OSError, AttributeError) as e:
        print(f"Ожидание прошлого запуска не удалось: {e!r}")


def acquire_single_instance():
    """Prevent several instances whose windows would stack on top of each other."""
    global _single_instance_handle
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # own instance: no shared state
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _single_instance_handle = kernel32.CreateMutexW(
            None,
            False,
            "Global\\Skrebi.SlimeWrist"
            + (".Demo" if "--demo" in sys.argv else ".Panel" if "--panel" in sys.argv else ""),
        )
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            if "--autostart" in sys.argv:  # started by SteamVR or the helper: already open, fine
                return False
            ctypes.WinDLL("user32").MessageBoxW(
                None,
                i18n_tr(
                    "SlimeWrist уже запущен. Откройте окно через значок SlimeWrist в трее или на панели задач."
                ),
                "SlimeWrist",
                0x40,
            )
            return False
    except Exception as e:  # if the system mutex is unavailable, the app must still start
        print(f"Проверка второго запуска не удалась: {e!r}")
    return True


def ensure_packages(force=False):
    missing = []
    for mod, pkg in NEEDED.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if not missing and not force:
        return True
    if getattr(sys, "frozen", False):
        raise RuntimeError(
            i18n_tr(
                "В сборке отсутствуют компоненты: {names}. Распакуйте архив SlimeWrist целиком.",
                names=", ".join(missing),
            )
        )
    print("Устанавливаю дополнения для Python:", ", ".join(missing or NEEDED.values()))
    print("Нужен интернет, это займёт около минуты.\n")
    req = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt")
    code = subprocess.call([sys.executable, "-m", "pip", "install", "--upgrade", "-r", req])
    if code != 0:
        print("\nУстановка не удалась. Сделайте скриншот этого окна и пришлите его.")
        return False
    importlib.invalidate_caches()
    print("\nДополнения установлены.\n")
    return True


if __name__ == "__main__":
    from slimewrist import i18n

    # before the UI modules are imported: their texts are taken in this language
    i18n.init(
        os.path.dirname(sys.executable)
        if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.abspath(__file__))
    )
    if "--shots" in sys.argv:  # pictures of the PC window with demo data, for design checks
        if ensure_packages():
            from slimewrist.demo import shots

            folder = (
                sys.argv[sys.argv.index("--shots") + 1]
                if len(sys.argv) > sys.argv.index("--shots") + 1
                else "shots"
            )
            if "--lang" in sys.argv:  # a language check: the big window, a mid one and the narrow one
                shots(folder, sizes=((1440, 900), (1100, 700), (800, 600)))
            else:
                shots(folder)
        sys.exit(0)
    if "--watch-slimevr" in sys.argv:  # 2.0: the small tray-less helper for «Запуск вместе с SlimeVR»
        from slimewrist.autostart import watch_slimevr

        watch_slimevr()
        sys.exit(0)
    wait_for_previous()
    if not acquire_single_instance():
        sys.exit(0)
    print(f"Python {sys.version.split()[0]}  ({sys.executable})\n")
    if "--demo" in sys.argv:
        if ensure_packages():
            from slimewrist.demo import run

            run()
        sys.exit(0)
    if "--install" in sys.argv:
        if ensure_packages(force=True):
            print("Готово! Теперь запускайте панель файлом «запуск.bat» или «проверка без шлема.bat».")
        sys.exit(0)
    if not ensure_packages():
        sys.exit(1)
    try:
        from slimewrist.app import main

        main()
    except Exception:
        import traceback

        traceback.print_exc()
        print("\nПроизошла ошибка. Сделайте скриншот этого окна и пришлите его.")
        sys.exit(1)
