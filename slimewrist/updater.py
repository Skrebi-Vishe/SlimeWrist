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


class Release:
    def __init__(self, data: dict):
        self.tag = data.get("tag_name", "")
        self.version = ".".join(str(x) for x in parse_version(self.tag)) or self.tag
        self.notes = (data.get("body") or "").strip()
        self.page = data.get("html_url") or PAGE
        self.zip_url = next(
            (a.get("browser_download_url") for a in data.get("assets", []) if a.get("name") == ASSET), None
        )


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
            self.state = "available" if is_newer(release.tag) else "latest"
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
            work = tempfile.mkdtemp(prefix="SlimeWrist-update-")
            archive = os.path.join(work, ASSET)
            with _get(self.release.zip_url, timeout=60) as r, open(archive, "wb") as out:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while chunk := r.read(1 << 16):
                    out.write(chunk)
                    done += len(chunk)
                    if total:
                        self.progress = done / total
            unpacked = os.path.join(work, "SlimeWrist")
            with zipfile.ZipFile(archive) as z:
                for name in z.namelist():  # refuse paths that would leave the folder
                    target = os.path.realpath(os.path.join(unpacked, name))
                    if not target.startswith(os.path.realpath(unpacked) + os.sep):
                        raise ValueError(f"подозрительный путь в архиве: {name}")
                z.extractall(unpacked)
            if not os.path.isfile(os.path.join(unpacked, "SlimeWrist.exe")):
                raise ValueError("в архиве нет SlimeWrist.exe")
            self.unpacked = unpacked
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


# Waits for SlimeWrist to close, moves the old program aside, copies the new one in,
# keeps the user's files and starts SlimeWrist again. On any error the old copy returns.
SWAP_SCRIPT = r"""
param([int]$AppPid, [string]$Source, [string]$Target)
$ErrorActionPreference = 'Stop'
Wait-Process -Id $AppPid -Timeout 60 -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
$keep = @('config.json', 'slimewrist.log', 'slimewrist-warmup-state.json')
$old = Join-Path $Target ('_previous-version')
if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
New-Item -ItemType Directory -Path $old | Out-Null
try {
  Get-ChildItem -LiteralPath $Target -Force | Where-Object { $_.Name -notin $keep -and $_.Name -ne '_previous-version' } |
    ForEach-Object { Move-Item -LiteralPath $_.FullName -Destination $old }
  Get-ChildItem -LiteralPath $Source -Force | Where-Object { $_.Name -notin $keep } |
    ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Target -Recurse -Force }
  Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue
} catch {
  Get-ChildItem -LiteralPath $old -Force | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Target -Recurse -Force }
}
Start-Process -FilePath (Join-Path $Target 'SlimeWrist.exe') -WorkingDirectory $Target
"""
