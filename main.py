"""SlimeVR — панель на запястье.

python main.py            — панель в VR
python main.py --desktop  — панель в окне на рабочем столе (без шлема)
python main.py --demo     — изолированный показ дизайна, без сети и config.json
python main.py --install  — только установить дополнения для Python
"""
import importlib
import os
import subprocess
import sys

# У pythonw нет консоли. Перенаправляем сообщения в файл, чтобы GUI запускался
# как обычное приложение и ошибки не терялись.
if sys.stdout is None:
    _app_dir = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    _log_path = os.path.join(_app_dir, "slimewrist.log")
    sys.stdout = open(_log_path, "a", encoding="utf-8", buffering=1)
    sys.stderr = sys.stdout

NEEDED = {"openvr": "openvr", "PIL": "Pillow", "flatbuffers": "flatbuffers", "PySide6": "PySide6"}
_single_instance_handle = None


def acquire_single_instance():
    """Не допускает несколько окон, которые поверх друг друга ломают макет."""
    global _single_instance_handle
    if sys.platform != "win32":
        return True
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _single_instance_handle = kernel32.CreateMutexW(None, False, "Global\\Skrebi.SlimeWrist" + (".Demo" if "--demo" in sys.argv else ""))
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            ctypes.windll.user32.MessageBoxW(
                None,
                "SlimeWrist уже запущен. Откройте существующее окно через панель задач.",
                "SlimeWrist",
                0x40,
            )
            return False
    except Exception:
        # Если системный mutex недоступен, приложение всё равно должно запускаться.
        pass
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
        raise RuntimeError("В сборке отсутствуют компоненты: " + ", ".join(missing) + ". Распакуйте архив SlimeWrist целиком.")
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
            print("Готово! Теперь запускайте панель файлом «запуск.bat»"
                  " или «проверка без шлема.bat».")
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
