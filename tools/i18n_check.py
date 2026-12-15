# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Check the translations in slimewrist/assets/i18n against the texts in the code.

    python tools/i18n_check.py          # what is missing or broken, per language

Every tr("…") / i18n_tr("…") text, tk(key, "…") key and trn/forms plural in main.py and
slimewrist/ must be in every language file, with the same {fields}. Texts made at run time
(DYNAMIC below) are listed by hand.
"""

from __future__ import annotations

import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDER = os.path.join(ROOT, "slimewrist", "assets", "i18n")
# tr() of a text built at run time: the model's states (looks.py) and the shift format
DYNAMIC = ("{n} см к кисти", "{n} см к локтю", "Ждём температуру", "Нет свежей температуры")
FORMS = {"ru": 3, "uk": 3, "pl": 3, "ja": 1, "zh-Hans": 1}  # others: 2


def code_texts() -> tuple[set[str], dict[str, str], dict[str, list[str]]]:
    """(texts, {tk key: Russian}, {plural key: Russian forms}) used in the code."""
    texts, keys, plurals = set(DYNAMIC), {}, {}
    files = [os.path.join(ROOT, "main.py")]
    for folder, _dirs, names in os.walk(os.path.join(ROOT, "slimewrist")):
        files += [os.path.join(folder, n) for n in names if n.endswith(".py")]
    for path in files:
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else fn.attr if isinstance(fn, ast.Attribute) else ""
            args = [a.value if isinstance(a, ast.Constant) else None for a in node.args]
            if name in ("tr", "i18n_tr") and args and isinstance(args[0], str):
                texts.add(args[0])
            elif name == "tk" and len(args) == 2 and isinstance(args[0], str):
                keys[args[0]] = args[1]
            elif name in ("trn", "forms"):
                forms = args[1:4] if name == "trn" else args[0:3]
                if len(forms) == 3 and all(isinstance(x, str) for x in forms):
                    plurals["|".join(forms)] = forms
    return texts, keys, plurals


def fields(s: str) -> list[str]:
    return sorted(re.findall(r"\{[^{}]*\}", s))


def problems(code: str) -> list[str]:
    texts, keys, plurals = code_texts()
    with open(os.path.join(FOLDER, f"{code}.json"), encoding="utf-8") as f:
        table = json.load(f)
    out = []
    for t in sorted(texts):
        got = table.get(t)
        if not isinstance(got, str):
            out.append(f"missing: {t}")
        elif fields(got) != fields(t):
            out.append(f"fields differ: {t} -> {got}")
    for k, ru in keys.items():
        got = table.get(k)
        if not isinstance(got, str) or not got:
            out.append(f"missing key: {k} ({ru})")
    for k, ru in plurals.items():
        got = table.get(k)
        if not isinstance(got, list) or len(got) != FORMS.get(code, 2):
            out.append(f"plural forms: {k}")
            continue
        for form in got:
            if fields(form) != fields(ru[2]):
                out.append(f"plural fields differ: {form}")
    return out


def main() -> int:
    bad = 0
    for name in sorted(os.listdir(FOLDER)):
        if name.endswith(".json"):
            found = problems(name[:-5])
            bad += len(found)
            print(f"{name[:-5]}: {'ok' if not found else len(found)}")
            for p in found:
                print("   ", p)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
