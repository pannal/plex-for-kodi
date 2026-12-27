"""
Editing an IP address setting, in the Settings window and in the Modern (2027) pickers: with a value set it asks Edit or
Clear first; Edit asks for the address and keeps an empty answer as no change; Clear empties the setting. The window
also shows the new value on the row.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402
from lib.windows import settings  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def edit(where, value, yesno=True, answer='10.0.0.2'):
    """Run where's editIP on a setting holding value; the dialogs answer yesno and answer. Returns (setting, row, dialog)."""
    setting = SimpleNamespace(value=value, get=lambda: setting.value, set=lambda v: setattr(setting, 'value', v))
    row = mock.Mock()
    dialog = mock.Mock()
    dialog.yesno.return_value = yesno
    dialog.input.return_value = answer
    with mock.patch.object(xbmcgui, 'Dialog', return_value=dialog):
        if where == 'window':
            settings.SettingsWindow.editIP(object.__new__(settings.SettingsWindow), row, setting)
        else:
            settings.SettingsPickers.editIP(object.__new__(settings.SettingsPickers), setting)
    return setting, row, dialog


class EditIPTest(KodiTestCase):
    def test_a_first_address_is_asked_for_without_the_edit_or_clear_question(self):
        for where in ('window', 'pickers'):
            with self.subTest(where):
                setting, row, dialog = edit(where, '')
                dialog.yesno.assert_not_called()
                self.assertEqual(dialog.input.call_args[0][1:], ('', xbmcgui.INPUT_IPADDRESS))
                self.assertEqual(setting.value, '10.0.0.2')

    def test_edit_asks_for_the_address_starting_from_the_current_one(self):
        for where in ('window', 'pickers'):
            with self.subTest(where):
                setting, row, dialog = edit(where, '10.0.0.1')
                dialog.yesno.assert_called_once()
                self.assertEqual(dialog.input.call_args[0][1:], ('10.0.0.1', xbmcgui.INPUT_IPADDRESS))
                self.assertEqual(setting.value, '10.0.0.2')

    def test_an_empty_answer_changes_nothing(self):
        for where in ('window', 'pickers'):
            with self.subTest(where):
                setting, row, dialog = edit(where, '10.0.0.1', answer='')
                self.assertEqual(setting.value, '10.0.0.1')
                row.setLabel2.assert_not_called()

    def test_clear_empties_the_setting(self):
        for where in ('window', 'pickers'):
            with self.subTest(where):
                setting, row, dialog = edit(where, '10.0.0.1', yesno=False)
                dialog.input.assert_not_called()
                self.assertEqual(setting.value, '')

    def test_the_window_shows_the_new_value_on_its_row(self):
        setting, row, dialog = edit('window', '10.0.0.1')
        row.setLabel2.assert_called_once_with('10.0.0.2')
        setting, row, dialog = edit('window', '10.0.0.1', yesno=False)
        row.setLabel2.assert_called_once_with('')
