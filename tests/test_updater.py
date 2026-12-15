"""Update checks: version compare, release parsing, quiet failures, safe unpacking."""

import io
import json
import os
import time
import unittest
import zipfile
from unittest.mock import patch

from slimewrist import __version__, updater

# These tests are about checking and unpacking; the signature has its own tests (test_signing).
# The author's PC has the real public key in assets, so it is switched off here explicitly.
_no_key = patch.object(updater, "release_key", lambda: None)


def setUpModule():
    _no_key.start()


def tearDownModule():
    _no_key.stop()


ZIP_URL = "https://github.com/Skrebi-Vishe/SlimeWrist/releases/download/v99.0.0/SlimeWrist-portable.zip"


class FakeResponse(io.BytesIO):
    def __init__(self, data, headers=None, url="https://objects.githubusercontent.com/asset"):
        super().__init__(data)
        self.headers = headers or {}
        self.url = url

    def geturl(self):
        return self.url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def release(tag, assets=True):
    data = {
        "tag_name": tag,
        "html_url": "https://github.com/Skrebi-Vishe/SlimeWrist/releases/tag/" + tag,
        "body": "notes",
    }
    if assets:
        data["assets"] = [{"name": updater.ASSET, "browser_download_url": ZIP_URL}]
    return json.dumps(data).encode()


def wait(u, states=("available", "latest", "idle", "ready")):
    for _ in range(200):
        if u.state in states:
            return
        time.sleep(0.01)


class TestVersions(unittest.TestCase):
    def test_parse_and_compare(self):
        self.assertEqual(updater.parse_version("v1.2"), (1, 2, 0))
        self.assertEqual(updater.parse_version("1.10.3-beta"), (1, 10, 3))
        self.assertEqual(updater.parse_version("latest"), ())
        self.assertTrue(updater.is_newer("v1.10.0", "1.9.9"))
        self.assertFalse(updater.is_newer("v1.0.0", "1.0.0"))
        self.assertFalse(updater.is_newer("v0.9", "1.0.0"))
        self.assertFalse(updater.is_newer("nightly", "1.0.0"))

    def test_version_is_set(self):
        self.assertTrue(updater.parse_version(__version__))


class TestCheck(unittest.TestCase):
    def test_newer_release_is_offered_never_installed_by_itself(self):
        u = updater.Updater(log=lambda *_: None)
        with patch.object(updater, "_get", return_value=FakeResponse(release("v99.0.0"))):
            u.check()
            wait(u)
        self.assertEqual(u.state, "available")
        self.assertEqual(u.release.version, "99.0.0")
        self.assertEqual(u.release.zip_url, ZIP_URL)

    def test_same_version_is_quiet(self):
        u = updater.Updater(log=lambda *_: None)
        with patch.object(updater, "_get", return_value=FakeResponse(release("v" + __version__))):
            u.check()
            wait(u)
        self.assertEqual(u.state, "latest")

    def test_no_internet_is_quiet(self):
        u = updater.Updater(log=lambda *_: None)
        with patch.object(updater, "_get", side_effect=OSError("offline")):
            u.check()
            wait(u)
        self.assertEqual(u.state, "idle")

    def test_install_needs_the_portable_build(self):
        u = updater.Updater(log=lambda *_: None)
        u.state, u.release = "available", updater.Release(json.loads(release("v99.0.0")))
        with patch.object(updater, "can_install", return_value=False):
            self.assertFalse(u.install())
        self.assertEqual(u.state, "available")


class TestDownload(unittest.TestCase):
    def _zip(self, names):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for n in names:
                z.writestr(n, "x")
        return buf.getvalue()

    def _run(self, names, served_from="https://objects.githubusercontent.com/asset"):
        u = updater.Updater(log=lambda *_: None)
        u.state, u.release = "available", updater.Release(json.loads(release("v99.0.0")))
        data = self._zip(names)
        with (
            patch.object(
                updater,
                "_get",
                return_value=FakeResponse(data, {"Content-Length": str(len(data))}, served_from),
            ),
            patch.object(updater, "can_install", return_value=True),
        ):
            self.assertTrue(u.install())
            wait(u, ("ready", "available"))
        return u

    def test_good_archive_is_unpacked(self):
        u = self._run(["SlimeWrist.exe", "_internal/a.dll"])
        self.assertEqual(u.state, "ready")
        self.assertTrue(os.path.isfile(os.path.join(u.unpacked, "_internal", "a.dll")))
        self.assertEqual(u.progress, 1.0)

    def test_archive_escaping_the_folder_is_refused(self):
        u = self._run(["SlimeWrist.exe", "../evil.txt"])
        self.assertEqual(u.state, "available")
        self.assertIn("подозрительный", u.error)

    def test_archive_with_a_top_folder_is_unpacked(self):
        u = self._run(["SlimeWrist/SlimeWrist.exe", "SlimeWrist/_internal/a.dll"])
        self.assertEqual(u.state, "ready")
        self.assertTrue(u.unpacked.endswith("SlimeWrist"))
        self.assertTrue(os.path.isfile(os.path.join(u.unpacked, "SlimeWrist.exe")))

    def test_only_https_downloads(self):
        u = updater.Updater(log=lambda *_: None)
        data = json.loads(release("v99.0.0"))
        data["assets"][0]["browser_download_url"] = "file:///C:/evil.zip"
        u.state, u.release = "available", updater.Release(data)
        with patch.object(updater, "can_install", return_value=True):
            self.assertTrue(u.install())
            wait(u, ("ready", "available"))
        self.assertEqual(u.state, "available")
        self.assertIn("GitHub", u.error)

    def test_only_github_downloads(self):
        u = updater.Updater(log=lambda *_: None)
        data = json.loads(release("v99.0.0"))
        data["assets"][0]["browser_download_url"] = "https://evil.example/SlimeWrist-portable.zip"
        u.state, u.release = "available", updater.Release(data)
        with patch.object(updater, "can_install", return_value=True):
            self.assertTrue(u.install())
            wait(u, ("ready", "available"))
        self.assertEqual(u.state, "available")
        self.assertIn("GitHub", u.error)

    def test_redirect_away_from_github_is_refused(self):
        u = self._run(["SlimeWrist.exe"], served_from="https://evil.example/zip")
        self.assertEqual(u.state, "available")
        self.assertIn("GitHub", u.error)

    def test_zip_bomb_is_refused(self):
        with patch.object(updater, "MAX_UNPACKED", 1):
            u = self._run(["SlimeWrist.exe", "_internal/a.dll"])
        self.assertEqual(u.state, "available")
        self.assertIn("слишком много", u.error)

    def test_release_page_link_stays_on_github(self):
        data = json.loads(release("v99.0.0"))
        data["html_url"] = "https://evil.example/"
        self.assertEqual(updater.Release(data).page, updater.PAGE)

    def test_swap_replaces_only_shipped_names(self):
        self.assertIn("Get-ChildItem -LiteralPath $Source", updater.SWAP_SCRIPT)
        self.assertNotIn("Get-ChildItem -LiteralPath $Target", updater.SWAP_SCRIPT)

    def test_archive_without_program_is_refused(self):
        u = self._run(["readme.txt"])
        self.assertEqual(u.state, "available")

    def test_swap_script_keeps_user_files(self):
        for name in updater.KEEP:
            self.assertIn(name, updater.SWAP_SCRIPT)


if __name__ == "__main__":
    unittest.main()
