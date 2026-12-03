# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The app's journal: slimewrist.log next to the program.

Plain ``print`` goes to the journal when there is no console (see main.py). This module adds
two helpers: ``open_journal`` (size limit, crash dumps) and ``once`` for best-effort calls,
so a failing optional feature leaves one line in the journal instead of nothing or a flood.
"""

from __future__ import annotations

import faulthandler
import os
import sys
import time

MAX_BYTES = 2 * 1024 * 1024  # start a new journal after 2 MB; the previous one is kept as .old
_seen: set[str] = set()


def open_journal(path: str, version: str):
    """Point stdout/stderr at the journal and record native crashes there too."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            os.replace(path, path[:-4] + ".old.log" if path.endswith(".log") else path + ".old")
    except OSError:
        pass  # no journal yet, or it is in use: keep appending
    journal = open(path, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = journal
    faulthandler.enable(journal)  # a crash inside native code still leaves a trace
    print(f"\n===== SlimeWrist {version} · {time.strftime('%Y-%m-%d %H:%M:%S')} =====")
    return journal


def once(what: str, error: BaseException) -> None:
    """Record a failure of an optional step the first time it happens."""
    key = f"{what}: {type(error).__name__}"
    if key in _seen:
        return
    _seen.add(key)
    print(f"[{time.strftime('%H:%M:%S')}] {what} не удалось: {error!r}")
