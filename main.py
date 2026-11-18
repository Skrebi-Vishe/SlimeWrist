"""SlimeVR — панель на запястье.

python main.py            — панель в VR
python main.py --desktop  — панель в окне на рабочем столе (без шлема)
python main.py --install  — только установить дополнения для Python
"""
import importlib
import os
import subprocess
import sys

# У pythonw нет консоли. Перенаправляем сообщения в файл, чтобы GUI запускался
# как обычное приложение и ошибки не терялись.
if sys.stdout is None:
    _log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "slimewrist.log")
    sys.stdout = open(_log_path, "a", encoding="utf-8", buffering=1)
    sys.stderr = sys.stdout

NEEDED = {"openvr": "openvr", "PIL": "Pillow", "flatbuffers": "flatbuffers"}


def ensure_packages(force=False):
    missing = []
    for mod, pkg in NEEDED.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if not missing and not force:
        return True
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
    print(f"Python {sys.version.split()[0]}  ({sys.executable})\n")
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
