"""The Versions rank editor's drag follows the rows of the layout that is showing."""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util
from lib.windows import kodigui, version_settings
from .base import KodiTestCase


class Act(object):
    def __init__(self, action_id, y):
        self.action_id, self.y = action_id, y

    def getId(self):
        return self.action_id

    def getAmount2(self):
        return self.y

    def __eq__(self, other):
        return self.action_id == other


class RankDragLayoutTest(KodiTestCase):
    def drag(self, ships_templates, pixels):
        prefs = {'resolution': [['4k'], ['1080'], ['720']]}
        labels = {'4k': '4K', '1080': '1080p', '720': '720p'}
        with mock.patch.object(version_settings.ranking, 'save'), mock.patch.object(
            version_settings.dialog, 'showOptionsDialog'
        ) as shown:
            version_settings.edit_ranks(object(), prefs, 'resolution', 'Resolution', labels)
        win = version_settings.RankDialog.__new__(version_settings.RankDialog)
        for name, value in shown.call_args.kwargs.items():
            setattr(win, name, value)
        win.options = shown.call_args.args[1]
        win.optionsList = mock.Mock()
        win.optionsList.getSelectedPosition.return_value = 0
        win.mouseYTrans = lambda y: y
        win.showOptions = mock.Mock()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=ships_templates):
            win.onAction(Act(version_settings.xbmcgui.ACTION_MOUSE_DRAG, 100))
            win.onAction(Act(getattr(version_settings.xbmcgui, 'ACTION_MOUSE_DRAG_END', 109), 100 + pixels))
        return prefs['resolution']

    def test_pm4k_rows_are_taller_so_one_row_down_is_one_rank_down(self):
        # the PM4K select dialog's rows are 100 high (script-plex-settings_select_dialog.xml.tpl), not Modern's 52
        self.assertEqual(self.drag(False, util.vscalei(100)), [['1080'], ['4k'], ['720']])

    def test_modern_rows_keep_their_height(self):
        self.assertEqual(self.drag(True, util.vscalei(52)), [['1080'], ['4k'], ['720']])
