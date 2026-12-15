# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Interface language.

The Russian text in the code is the key; translations live in assets/i18n/<code>.json as
{"Русский текст": "Translation"}. A plural is keyed by its three Russian forms joined with
«|» and translated to a list of forms for the target language.

The language is chosen once at start (main.py calls init before the UI modules are imported),
so a change in settings applies after a restart. Until init runs, everything stays Russian:
tests and tools see the source text.
"""

from __future__ import annotations

import json
import locale
import os
import re
import sys

# code -> name in that language (shown in the language list as is)
LANGS = {
    "ru": "Русский",
    "en": "English",
    "de": "Deutsch",
    "es": "Español",
    "fr": "Français",
    "ja": "日本語",
    "pl": "Polski",
    "pt-BR": "Português (Brasil)",
    "uk": "Українська",
    "zh-Hans": "简体中文",
}
CJK = ("ja", "zh-Hans")

_lang = "ru"
_table: dict = {}


def lang() -> str:
    return _lang


def _plural_index(code: str, n: int, forms: int) -> int:
    n = abs(int(n))
    if code in ("ru", "uk"):
        i = 0 if n % 10 == 1 and n % 100 != 11 else 1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2
    elif code == "pl":
        i = 0 if n == 1 else 1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2
    elif code in ("fr", "pt-BR"):
        i = 0 if n in (0, 1) else 1
    elif code in CJK:
        i = 0
    else:
        i = 0 if n == 1 else 1
    return min(i, forms - 1)


def tr(text: str, **kw) -> str:
    """The text in the interface language; {name} fields are filled from kw."""
    out = _table.get(text, text) if _table else text
    if not isinstance(out, str):
        out = text
    return out.format(**kw) if kw else out


def tk(key: str, text: str) -> str:
    """A text that needs its own key: the same Russian means different things in different places
    (a two-letter tracker label, «Поворот» as a wrist turn or as a reset)."""
    out = _table.get(key) if _table else None
    return out if isinstance(out, str) else text


def trn(n: int, one: str, few: str, many: str, **kw) -> str:
    """A plural: Russian forms for 1, 2 and 5; {n} and other fields are filled in."""
    forms = _table.get(f"{one}|{few}|{many}") if _table else None
    if isinstance(forms, list) and forms and all(isinstance(f, str) for f in forms):
        text = forms[_plural_index(_lang, n, len(forms))]
    else:
        text = (one, few, many)[_plural_index("ru", n, 3)]
    return text.format(n=n, **kw)


def forms(one: str, few: str, many: str) -> list[str]:
    """Every form of a plural in the interface language (templates, fields not filled)."""
    got = _table.get(f"{one}|{few}|{many}") if _table else None
    if isinstance(got, list) and got and all(isinstance(f, str) for f in got):
        return list(got)
    return [one, few, many]


def core(template: str) -> str:
    """The longest fixed piece of a template: how to recognise its text once filled in."""
    pieces = re.split(r"\{[^{}]*\}", template)
    return max(pieces, key=len)


def low(text: str) -> str:
    """The text inside a sentence: a small first letter (German nouns and CJK stay as they are)."""
    if _lang in ("de",) + CJK:
        return text
    return text[:1].lower() + text[1:]


def number(v: float, digits: int = 1) -> str:
    """A decimal number written the way the language writes it."""
    s = f"{v:.{digits}f}"
    return s if _lang in ("en", "ja", "zh-Hans") else s.replace(".", ",")


def system_lang() -> str:
    """The Windows interface language, if it is one of ours; otherwise English."""
    name = ""
    if sys.platform == "win32":
        try:
            import ctypes

            name = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        except Exception:
            name = ""
    if not name:
        name = os.environ.get("LANG", "") or (locale.getlocale()[0] or "")
    name = name.replace("-", "_").lower()
    base = name.split("_")[0]
    if base in ("ru", "be", "kk"):
        return "ru"
    if base == "pt":
        return "pt-BR"
    if base == "zh":
        return "zh-Hans"
    return base if base in LANGS else "en"


def _folder() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "i18n")


def load(code: str) -> dict:
    if code == "ru":
        return {}
    with open(os.path.join(_folder(), f"{code}.json"), encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, dict) else {}


def set_lang(code: str) -> str:
    """Switch to a language (unknown or broken -> English, then Russian)."""
    global _lang, _table
    if code not in LANGS:
        code = "en"
    try:
        table = load(code)
    except Exception:
        code, table = "ru", {}
    _lang, _table = code, table
    return code


def chosen(app_dir: str, argv=None) -> str:
    """--lang xx from the command line, else "lang" in config.json, else the Windows language."""
    argv = sys.argv if argv is None else argv
    if "--lang" in argv and argv.index("--lang") + 1 < len(argv):
        return argv[argv.index("--lang") + 1]
    try:
        with open(os.path.join(app_dir, "config.json"), encoding="utf-8") as f:
            value = json.load(f).get("lang", "auto")
    except Exception:
        value = "auto"
    return value if value in LANGS else system_lang()


def init(app_dir: str, argv=None) -> str:
    return set_lang(chosen(app_dir, argv))
