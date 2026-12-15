# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""New versions from GitHub Releases: check in the background, install only on request.

The app never updates itself on its own. It asks GitHub which release is the
latest; when that is newer than this copy, the PC window offers «Обновить». Only
after that click is the portable ZIP downloaded, unpacked next to the program and
swapped in by a small PowerShell script once SlimeWrist has closed. The user's own
files (settings, warm-up state, log) are never touched.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import zipfile

from . import __version__

REPO = "Skrebi-Vishe/SlimeWrist"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET = "SlimeWrist-portable.zip"
KEEP = ("config.json", "slimewrist.log", "slimewrist-warmup-state.json")
TIMEOUT = 15
# Where the release archive may come from: GitHub and its download hosts, nothing else
TRUSTED_HOSTS = ("github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
MAX_DOWNLOAD = 300 * 1024 * 1024  # the archive is ~60 MB; anything far bigger is not ours
MAX_UNPACKED = 1024 * 1024 * 1024  # a «zip bomb» guard: total size once unpacked
MAX_FILES = 20000


def trusted_url(url: str | None) -> bool:
    """An https link to one of TRUSTED_HOSTS."""
    from urllib.parse import urlsplit

    parts = urlsplit(url or "")
    return parts.scheme == "https" and (parts.hostname or "").lower() in TRUSTED_HOSTS


def parse_version(text: str) -> tuple[int, ...]:
    """«v1.2.0» / «1.2» → (1, 2, 0). Anything that is not a version gives ()."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    if not m:
        return ()
    parts = [int(x) for x in m.group(1).split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def is_newer(latest: str, current: str = __version__) -> bool:
    new, old = parse_version(latest), parse_version(current)
    return bool(new) and bool(old) and new > old


def can_install() -> bool:
    """Only the portable build replaces itself; a source checkout updates with git."""
    return bool(getattr(sys, "frozen", False)) and sys.platform == "win32"


def _get(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": f"SlimeWrist/{__version__}"})
    return urllib.request.urlopen(req, timeout=timeout)


def program_folder(unpacked: str) -> str:
    """The folder with SlimeWrist.exe in an unpacked release: its root or its only subfolder."""
    if os.path.isfile(os.path.join(unpacked, "SlimeWrist.exe")):
        return unpacked
    inner = [os.path.join(unpacked, n) for n in os.listdir(unpacked)]
    inner = [p for p in inner if os.path.isdir(p)]
    if len(inner) == 1 and os.path.isfile(os.path.join(inner[0], "SlimeWrist.exe")):
        return inner[0]
    raise ValueError("в архиве нет SlimeWrist.exe")


class Release:
    def __init__(self, data: dict):
        self.tag = data.get("tag_name", "")
        self.version = ".".join(str(x) for x in parse_version(self.tag)) or self.tag
        self.notes = (data.get("body") or "").strip()
        page = data.get("html_url")
        self.page = page if trusted_url(page) else PAGE  # the «Открыть страницу» link stays on GitHub
        self.zip_url = next(
            (a.get("browser_download_url") for a in data.get("assets", []) if a.get("name") == ASSET), None
        )
        # the author's signature of the archive (see tools/sign_release.py)
        self.sig_url = next(
            (
                a.get("browser_download_url")
                for a in data.get("assets", [])
                if a.get("name") == ASSET + ".sig"
            ),
            None,
        )


def release_key() -> bytes | None:
    """The author's public key shipped with the app; ``None`` in copies made before signing."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "release_key.pub")
    try:
        with open(path, encoding="ascii") as f:
            key = bytes.fromhex(f.read().strip())
        return key if len(key) == 32 else None
    except (OSError, ValueError):
        return None


def signature_ok(archive: str, sig_hex: str, key: bytes | None) -> bool:
    """True if ``archive`` carries the author's signature (always True without a key)."""
    if key is None:
        return True
    from . import ed25519

    try:
        sig = bytes.fromhex(sig_hex.strip())
    except ValueError:
        return False
    return ed25519.verify(key, ed25519.file_message(archive), sig)


class Updater:
    """Background check plus the install step. All UI work stays with the caller:
    it reads ``state`` / ``release`` / ``progress`` on its own timer."""

    def __init__(self, log=print):
        self.log = log
        self.state = "idle"  # idle | checking | available | latest | downloading | ready | error
        self.release: Release | None = None
        self.progress = 0.0
        self.error = ""
        self._lock = threading.Lock()

    # -- check --------------------------------------------------------------
    def check(self):
        with self._lock:
            if self.state in ("checking", "downloading", "ready"):
                return
            self.state = "checking"
        threading.Thread(target=self._check, name="update-check", daemon=True).start()

    def _check(self):
        try:
            with _get(API) as r:
                release = Release(json.loads(r.read().decode("utf-8")))
            self.release = release
            newer = is_newer(release.tag)
            if newer and release_key() is not None and not release.sig_url:
                # not signed yet (the author signs right after the build): not offered until it is
                newer = False
                self.log(f"Обновления: {release.tag} ещё без подписи автора — жду")
            self.state = "available" if newer else "latest"
            self.log(f"Обновления: на GitHub {release.tag or '—'}, у вас {__version__}")
        except Exception as e:  # no internet, GitHub down, no releases yet: just stay quiet
            self.state, self.error = "idle", str(e)
            self.log(f"Обновления: проверить не удалось ({e})")

    # -- install ------------------------------------------------------------
    def install(self):
        """Download and unpack in the background; then ``restart_into_update`` swaps the files."""
        if self.state != "available" or not self.release or not self.release.zip_url or not can_install():
            return False
        self.state, self.progress = "downloading", 0.0
        threading.Thread(target=self._download, name="update-download", daemon=True).start()
        return True

    def _download(self):
        try:
            if not trusted_url(self.release.zip_url):
                raise ValueError("ссылка на архив ведёт не на GitHub")
            work = tempfile.mkdtemp(prefix="SlimeWrist-update-")
            archive = os.path.join(work, ASSET)
            with _get(self.release.zip_url, timeout=60) as r, open(archive, "wb") as out:
                if not trusted_url(r.geturl()):  # where the redirects ended up
                    raise ValueError("архив отдаёт не GitHub")
                total = int(r.headers.get("Content-Length") or 0)
                if total > MAX_DOWNLOAD:
                    raise ValueError("архив слишком большой")
                done = 0
                while chunk := r.read(1 << 16):
                    out.write(chunk)
                    done += len(chunk)
                    if done > MAX_DOWNLOAD:
                        raise ValueError("архив слишком большой")
                    if total:
                        self.progress = done / total
            key = release_key()
            if key is not None:  # only the author's archive is installed
                if not trusted_url(self.release.sig_url):
                    raise ValueError("нет подписи автора")
                with _get(self.release.sig_url) as r:
                    if not trusted_url(r.geturl()):
                        raise ValueError("подпись отдаёт не GitHub")
                    sig_hex = r.read(1024).decode("ascii", "replace")
                if not signature_ok(archive, sig_hex, key):
                    raise ValueError("обновление не подписано автором — не устанавливаю")
            unpacked = os.path.join(work, "SlimeWrist")
            with zipfile.ZipFile(archive) as z:
                infos = z.infolist()
                if len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED:
                    raise ValueError("архив распаковывается в слишком много данных")
                for name in z.namelist():  # refuse paths that would leave the folder
                    target = os.path.realpath(os.path.join(unpacked, name))
                    if not target.startswith(os.path.realpath(unpacked) + os.sep):
                        raise ValueError(f"подозрительный путь в архиве: {name}")
                z.extractall(unpacked)
            self.unpacked = program_folder(unpacked)
            self.state = "ready"
            self.log(f"Обновление {self.release.tag} скачано: {unpacked}")
        except Exception as e:
            self.state, self.error = "available", str(e)
            self.log(f"Обновление не скачалось: {e}")

    def restart_into_update(self):
        """Start the swap script and return; the caller then quits the app."""
        app_dir = os.path.dirname(sys.executable)
        script = os.path.join(os.path.dirname(self.unpacked), "apply-update.ps1")
        with open(script, "w", encoding="utf-8-sig") as f:
            f.write(SWAP_SCRIPT)
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-WindowStyle",
                "Hidden",
                "-File",
                script,
                "-AppPid",
                str(os.getpid()),
                "-Source",
                self.unpacked,
                "-Target",
                app_dir,
            ],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )


# Waits for SlimeWrist to close and swaps in the new program. Only the names the new
# version ships (SlimeWrist.exe, _internal, README.md, ...) are replaced; everything else
# in the folder — settings, log, warm-up state, anything the user keeps there — stays as it
# is. The replaced items are first moved aside and come back if anything goes wrong.
SWAP_SCRIPT = r"""
param([int]$AppPid, [string]$Source, [string]$Target)
$ErrorActionPreference = 'Stop'
Wait-Process -Id $AppPid -Timeout 60 -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
$keep = @('config.json', 'slimewrist.log', 'slimewrist-warmup-state.json')
$old = Join-Path $Target '_previous-version'
if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
New-Item -ItemType Directory -Path $old | Out-Null
$names = @(Get-ChildItem -LiteralPath $Source -Force | Where-Object { $_.Name -notin $keep } | ForEach-Object Name)
$moved = @()
try {
  foreach ($n in $names) {
    $p = Join-Path $Target $n
    if (Test-Path -LiteralPath $p) { Move-Item -LiteralPath $p -Destination $old; $moved += $n }
  }
  foreach ($n in $names) { Copy-Item -LiteralPath (Join-Path $Source $n) -Destination $Target -Recurse -Force }
  Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
} catch {
  foreach ($n in $names) {  # drop whatever of the new version got copied
    $p = Join-Path $Target $n
    if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue }
  }
  foreach ($n in $moved) { Move-Item -LiteralPath (Join-Path $old $n) -Destination $Target -Force }
}
Start-Process -FilePath (Join-Path $Target 'SlimeWrist.exe') -WorkingDirectory $Target
"""
