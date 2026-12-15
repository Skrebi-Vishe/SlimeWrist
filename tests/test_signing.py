# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The author's signature of updates: only a signed archive is installed."""

import os
import tempfile
import unittest

from slimewrist import ed25519, updater


class TestSigning(unittest.TestCase):
    def test_rfc8032_vector(self):
        seed = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        self.assertEqual(
            ed25519.public_key(seed).hex(), "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
        )

    def test_only_the_authors_archive_passes(self):
        seed = ed25519.new_seed()
        key = ed25519.public_key(seed)
        with tempfile.TemporaryDirectory() as d:
            zip_ = os.path.join(d, "SlimeWrist-portable.zip")
            with open(zip_, "wb") as f:
                f.write(b"release")
            sig = ed25519.sign(seed, ed25519.file_message(zip_)).hex()
            self.assertTrue(updater.signature_ok(zip_, sig, key))
            with open(zip_, "ab") as f:
                f.write(b"tampered")
            self.assertFalse(updater.signature_ok(zip_, sig, key))  # a changed archive
            other = ed25519.sign(ed25519.new_seed(), ed25519.file_message(zip_)).hex()
            self.assertFalse(updater.signature_ok(zip_, other, key))  # someone else's key
            self.assertFalse(updater.signature_ok(zip_, "not hex", key))
            self.assertTrue(updater.signature_ok(zip_, "", None))  # a copy without a key: as before

    def test_release_reads_its_signature(self):
        r = updater.Release(
            {
                "tag_name": "v9.9.9",
                "assets": [
                    {"name": "SlimeWrist-portable.zip", "browser_download_url": "https://github.com/a.zip"},
                    {
                        "name": "SlimeWrist-portable.zip.sig",
                        "browser_download_url": "https://github.com/a.sig",
                    },
                ],
            }
        )
        self.assertEqual(r.sig_url, "https://github.com/a.sig")


if __name__ == "__main__":
    unittest.main()
