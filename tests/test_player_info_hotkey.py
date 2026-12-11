# coding=utf-8
"""
The O key in the video dialog opens PM4K's own player info, unless the user turns "Use the O key for player info"
off. The default is on, so nothing changes for anyone who does not touch it. With it off the key is left to Kodi's
keymap, for example to open another player information add-on.
"""
from __future__ import absolute_import

import os
import re
import xml.etree.ElementTree as ET
from unittest.mock import patch

from lib.addonsettings import AddonSettings, addonSettings
from lib.windows import seekdialog
from tests.base import KodiTestCase, LANGUAGE_DIR
from tests.test_seekdialog_markers import RecordingDialog
from . import REPO_ROOT

KEY_O = 61519  # Kodi key code of the letter O (0xF04F)
KEY_A = 61505  # another letter, which the video dialog does not handle itself
SETTING = "player_info_hotkey"


class Action(object):
    def __init__(self, button_code):
        self.button_code = button_code

    def getId(self):
        return seekdialog.xbmcgui.ACTION_NONE

    def getButtonCode(self):
        return self.button_code

    def __eq__(self, other):
        return self.getId() == other


class PlayerInfoHotkeyTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        self.d = RecordingDialog()

    def press(self, button_code):
        self.d._lastAction = None
        self.d._ignoreInput = self.d._playerNativePPIActive = self.d._playerDebugActive = False
        with patch.object(self.d, 'resetTimeout'), \
                patch.object(self.d, 'getFocusId', return_value=self.d.NO_OSD_BUTTON_ID), \
                patch.object(self.d, 'showPPIDialog') as show, \
                patch.object(self.d, 'hidePPIDialog') as hide, \
                patch.object(seekdialog.kodigui.BaseDialog, 'onAction') as passed_on, \
                patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
            self.d.onAction(Action(button_code))
        # passed_on: the action reached the base dialog, i.e. it was not consumed here and goes on to Kodi
        return show, hide, passed_on

    def test_o_opens_the_player_info_by_default(self):
        show, hide, passed_on = self.press(KEY_O)
        show.assert_called_once_with()
        hide.assert_not_called()
        passed_on.assert_not_called()

    def test_o_closes_the_player_info_when_it_is_open(self):
        self.d.setProperty('show.PPI', '1')
        show, hide, passed_on = self.press(KEY_O)
        hide.assert_called_once_with()
        show.assert_not_called()
        passed_on.assert_not_called()

    def test_o_is_left_alone_when_the_setting_is_off(self):
        with patch.object(addonSettings, 'playerInfoHotkey', False):
            show, hide, passed_on = self.press(KEY_O)
            self.d.setProperty('show.PPI', '1')
            show_open, hide_open, passed_on_open = self.press(KEY_O)
        show.assert_not_called()
        hide.assert_not_called()
        show_open.assert_not_called()
        hide_open.assert_not_called()
        # the key is not swallowed: it continues to the base dialog and from there to Kodi's keymap
        passed_on.assert_called_once()
        passed_on_open.assert_called_once()

    def test_other_keys_never_open_the_player_info(self):
        show, hide, passed_on = self.press(KEY_A)
        show.assert_not_called()
        hide.assert_not_called()
        passed_on.assert_called_once()


class PlayerInfoHotkeySettingTest(KodiTestCase):
    def setting(self):
        root = ET.parse(os.path.join(REPO_ROOT, "resources", "settings.xml")).getroot()
        found = [s for s in root.iter("setting") if s.get("id") == SETTING]
        self.assertEqual(len(found), 1, "the setting must be defined exactly once")
        return found[0]

    def test_defined_as_a_boolean_that_defaults_to_on(self):
        setting = self.setting()
        self.assertEqual(setting.get("type"), "boolean")
        self.assertEqual(setting.findtext("default"), "true")
        self.assertEqual(setting.find("control").get("type"), "toggle")

    def test_default_in_the_addon_settings_matches_the_xml_default(self):
        self.assertIn((SETTING, True), AddonSettings._proxiedSettings)
        self.assertIs(addonSettings.playerInfoHotkey, True)

    def test_label_and_help_exist_in_english(self):
        setting = self.setting()
        po = os.path.join(LANGUAGE_DIR, "resource.language.en_gb", "strings.po")
        with open(po, encoding="utf-8") as f:
            ids = set(re.findall(r'^msgctxt\s+"#(\d+)"\s*$', f.read(), re.M))
        self.assertIn(setting.get("label"), ids)
        self.assertIn(setting.get("help"), ids)
