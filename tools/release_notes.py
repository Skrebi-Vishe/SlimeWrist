# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Print the release notes for the version in slimewrist/__init__.py (or the one given).

Takes the section «## [X.Y.Z]» from CHANGELOG.md and adds a short install note.
Used by the release workflow and by «выпустить версию.bat».
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def current_version() -> str:
    text = (ROOT / "slimewrist" / "__init__.py").read_text(encoding="utf-8")
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def notes(version: str) -> str:
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|^\[[^\]]+\]:|\Z)", log, re.M | re.S)
    body = m.group(1).strip() if m else f"SlimeWrist {version}"
    return (
        body
        + "\n\n**Как установить:** скачайте `SlimeWrist-Setup.exe` и запустите — или без установки: "
        + "скачайте `SlimeWrist-portable.zip`, распакуйте и запустите `SlimeWrist\\SlimeWrist.exe`.\n"
        + "Если Windows покажет «Windows защитил ваш компьютер», нажмите «Подробнее» → «Выполнить в любом случае».\n"
        + "Уже установлен SlimeWrist 1.0.0 или новее — он сам предложит обновиться.\n"
    )


if __name__ == "__main__":
    args = sys.argv[1:]
    out = None
    if "--out" in args:  # write UTF-8 straight to a file: consoles mangle Cyrillic
        i = args.index("--out")
        out = args[i + 1]
        del args[i : i + 2]
    text = notes(args[0] if args else current_version())
    if out:
        pathlib.Path(out).write_text(text, encoding="utf-8")
    else:
        print(text)
