"""
The background settings in Settings > User Interface, moved out of Kodi's own add-on settings where few found them:
"Show dynamic background art", and the plain background's colour when it's off - dark presets, true black by default,
or any colour typed as a hex code. Kodi's add-on settings no longer declare them, so there's one place to set them.
"""

import os
from collections import deque
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib import addonsettings  # noqa: E402
from lib.windows import settings  # noqa: E402

from .base import KodiTestCase  # noqa: E402

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOVED = ('dynamic_backgrounds', 'background_colour', 'custom_background_colour')


def ui():
    return {s.ID: s for s in settings.Settings.SETTINGS['ui'][1] if s is not None}


class PlaceTest(KodiTestCase):
    def test_in_user_interface(self):
        found = ui()
        self.assertIsInstance(found['dynamic_backgrounds'], settings.BoolSetting)
        self.assertIs(found['dynamic_backgrounds'].default, True)
        self.assertEqual(found['background_colour'].default, 'ff000000')
        for ID in ('dynamic_backgrounds', 'background_colour'):
            self.assertTrue(found[ID].desc, ID)

    def test_retired_from_kodis_addon_settings(self):
        root = ET.parse(os.path.join(REPO_ROOT, 'resources', 'settings.xml')).getroot()
        for ID in MOVED:
            self.assertIsNone(root.find(f".//setting[@id='{ID}']"), ID)
        self.assertEqual([d.get('setting') for d in root.iter('dependency') if d.get('setting') in MOVED], [])

    def test_a_new_install_with_the_art_off_gets_black(self):
        ENV.settings['dynamic_backgrounds'] = 'false'
        self.assertEqual(addonsettings.AddonSettings().backgroundColour, 'ff000000')


class HexColourTest(KodiTestCase):
    def test_hex_codes(self):
        for typed, code in (('1a2b3c', 'ff1a2b3c'), ('#1A2B3C', 'ff1a2b3c'), (' 0x1a2b3c ', 'ff1a2b3c'),
                            ('801a2b3c', '801a2b3c'), ('#FF000000', 'ff000000')):
            with self.subTest(typed=typed):
                self.assertEqual(settings.hexColour(typed), code)

    def test_not_hex_codes(self):
        for typed in ('', None, 'blue', '12345', '1234567', 'gg0000', '#'):
            with self.subTest(typed=typed):
                self.assertIsNone(settings.hexColour(typed))


class ColourTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.colour = ui()['background_colour']

    def test_black_by_default(self):
        self.assertEqual(self.colour.get(), 'ff000000')
        self.assertEqual(self.colour.valueLabel(), settings.T(35428, 'Black'))

    def test_a_preset_is_saved_and_a_typed_colour_dropped(self):
        ENV.settings['custom_background_colour'] = 'ff102030'
        self.colour.set('ff111111')
        self.assertEqual(ENV.settings['background_colour'], 'ff111111')
        self.assertEqual(ENV.settings['custom_background_colour'], '')
        self.assertEqual(self.colour.valueLabel(), settings.T(35429, 'Near black'))

    def test_a_typed_hex_code(self):
        ENV.dialog_answers = deque(['#1A2B3C'])
        self.colour.set(settings.BackgroundColourSetting.CUSTOM)
        self.assertEqual(ENV.settings['custom_background_colour'], 'ff1a2b3c')
        self.assertEqual(ENV.settings['background_colour'], settings.BackgroundColourSetting.CUSTOM)
        self.assertEqual(self.colour.valueLabel(), '#1A2B3C')
        self.assertEqual(self.colour.options[self.colour.optionIndex()][0], settings.BackgroundColourSetting.CUSTOM)

    def test_something_else_typed_changes_nothing_and_says_so(self):
        ENV.dialog_answers = deque(['blue'])
        self.colour.set(settings.BackgroundColourSetting.CUSTOM)
        self.assertEqual(self.colour.get(), 'ff000000')
        self.assertFalse(ENV.settings.get('custom_background_colour'))
        self.assertIn('notification', [call[0] for call in ENV.dialog_calls])

    def test_cancelling_the_keyboard_changes_nothing(self):
        ENV.dialog_answers = deque([''])
        self.colour.set(settings.BackgroundColourSetting.CUSTOM)
        self.assertEqual(self.colour.get(), 'ff000000')
        self.assertFalse(ENV.settings.get('custom_background_colour'))

    def test_a_colour_kodis_own_list_saved_shows_as_its_hex_code(self):
        ENV.settings['background_colour'] = 'ff8b0000'
        self.assertEqual(self.colour.valueLabel(), '#8B0000')
