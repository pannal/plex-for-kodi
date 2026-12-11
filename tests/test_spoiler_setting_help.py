"""
Under the Modern (2027) theme the video player hides an episode's preview thumbnails and covers its chapter images rather than
blurring them, so the spoiler setting's option says so ("Hide preview thumbnails and chapter images"), and two of its
options show their own help while focused in the options list. PM4K's themes blur, and keep the old wording. Ported
from Plex Uno c536b8f9.
"""

import importlib
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui, settings  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def spoilerSetting(modern2027):
    with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=modern2027):
        module = importlib.reload(settings)
    for _section, entries in module.Settings.SETTINGS.values():
        for entry in entries:
            if getattr(entry, 'ID', None) == 'no_episode_spoilers4':
                return module, entry


class SpoilerSettingHelpTest(KodiTestCase):
    def setUp(self):
        super(SpoilerSettingHelpTest, self).setUp()
        # the theme is read as the module loads: loaded again as it was, afterwards
        self.addCleanup(importlib.reload, settings)

    def test_the_modern2027_theme_says_hide_and_helps_per_option(self):
        module, setting = spoilerSetting(True)
        self.assertEqual(dict(setting.options)['blur_chapters'], 'Hide preview thumbnails and chapter images')
        self.assertEqual(set(setting.optionDescs), {'no_unwatched_episode_titles', 'blur_chapters'})
        win = module.SettingsWindow.__new__(module.SettingsWindow)
        win.settingsList = mock.Mock()
        win.optionsList = mock.MagicMock()
        win.setFocusId = mock.Mock()
        win.fillList(setting)
        items = win.optionsList.addItems.call_args[0][0]
        helps = dict((mli.dataSource, mli.getProperty('description')) for mli in items)
        self.assertTrue(helps['blur_chapters'])
        self.assertEqual(helps['hide_summary'], '')

    def test_pm4ks_themes_keep_the_blur_wording(self):
        _module, setting = spoilerSetting(False)
        self.assertNotEqual(dict(setting.options)['blur_chapters'], 'Hide preview thumbnails and chapter images')
        self.assertEqual(setting.optionDescs, {})
