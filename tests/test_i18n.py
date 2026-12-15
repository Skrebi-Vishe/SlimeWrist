# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Interface languages: every text of the code is translated, and switching works."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import i18n_check  # noqa: E402

from slimewrist import i18n  # noqa: E402


class TestTranslations(unittest.TestCase):
    def test_every_language_has_every_text(self):
        for code in i18n.LANGS:
            if code == "ru":
                continue
            with self.subTest(code=code):
                self.assertEqual(i18n_check.problems(code), [])


class TestSwitching(unittest.TestCase):
    def tearDown(self):
        i18n.set_lang("ru")

    def test_russian_is_the_source(self):
        i18n.set_lang("ru")
        self.assertEqual(i18n.tr("Готов"), "Готов")
        self.assertEqual(i18n.tr("{m} мин", m=5), "5 мин")
        self.assertEqual(i18n.trn(21, "{n} трекер", "{n} трекера", "{n} трекеров"), "21 трекер")

    def test_english_and_plurals(self):
        i18n.set_lang("en")
        self.assertEqual(i18n.tr("Готов"), "Ready")
        self.assertEqual(i18n.trn(1, "{n} трекер", "{n} трекера", "{n} трекеров"), "1 tracker")
        self.assertEqual(i18n.trn(5, "{n} трекер", "{n} трекера", "{n} трекеров"), "5 trackers")
        self.assertEqual(i18n.tk("reset.yaw", "Поворот"), "Yaw")

    def test_slavic_plurals(self):
        i18n.set_lang("pl")
        forms = ("{n} трекер", "{n} трекера", "{n} трекеров")
        self.assertEqual(
            [i18n.trn(n, *forms) for n in (1, 2, 5, 22)],
            ["1 tracker", "2 trackery", "5 trackerów", "22 trackery"],
        )

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(i18n.set_lang("xx"), "en")

    def test_choice_from_config_and_command_line(self):
        import json
        import tempfile

        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "config.json"), "w", encoding="utf-8") as f:
                json.dump({"lang": "de"}, f)
            self.assertEqual(i18n.chosen(d, []), "de")
            self.assertEqual(i18n.chosen(d, ["--lang", "ja"]), "ja")

    def test_core_finds_a_filled_template(self):
        i18n.set_lang("fr")
        text = i18n.tr("{name}: заряд {pct} %", name="Pied G", pct=12)
        self.assertIn(i18n.core(i18n.tr("{name}: заряд {pct} %")), text)


if __name__ == "__main__":
    unittest.main()
