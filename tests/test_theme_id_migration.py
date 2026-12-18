"""
A theme saved under its ID from before the Modern (2027) rename.

The Modern (2027) themes were saved as 'uno' and 'uno-compact' before the rename. Those IDs name no
theme any more, so start-up moves a saved one to its new ID; any other saved theme stays as it is.
"""

from lib import util

from .base import KodiTestCase


class ThemeIdMigrationTest(KodiTestCase):
    def assertMigrates(self, saved, expected):
        util.setSetting('theme', saved)
        util.migrateThemeSetting()
        self.assertEqual(util.getSetting('theme'), expected)

    def test_a_saved_uno_theme_becomes_modern_2027(self):
        self.assertMigrates('uno', 'modern-2027')

    def test_a_saved_uno_compact_theme_becomes_modern_2027_compact(self):
        self.assertMigrates('uno-compact', 'modern-2027-compact')

    def test_other_saved_themes_stay(self):
        for theme in ('modern-2027', 'modern-2027-compact', 'modern-colored', 'modern'):
            with self.subTest(theme=theme):
                self.assertMigrates(theme, theme)
