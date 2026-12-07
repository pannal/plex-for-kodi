"""
lib/windows/jellyfinuserselect.py: what Jellyfin's Sign in to continue screen shares with Plex's user select - the
power button's menu (Sign Out, Exit) - and where it differs: no PIN entry to reset when the user list gets focus.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib.windows import dropdown, jellyfinuserselect  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def window():
    win = jellyfinuserselect.UserSelectWindow.__new__(jellyfinuserselect.UserSelectWindow)
    win.selected = False
    win.task = None
    win.doClose = mock.Mock()
    win.propertyContext = mock.MagicMock()
    win.userList = mock.Mock()
    return win


class PowerMenuTest(KodiTestCase):
    def choose(self, key):
        win = window()
        with mock.patch.object(dropdown, 'showDropdown', return_value={'key': key} if key else None) as menu:
            win.onClick(win.SHUTDOWN_BUTTON_ID)
        return win, [option['key'] for option in menu.call_args[0][0]]

    def test_offers_sign_out_and_exit(self):
        _, keys = self.choose(None)

        self.assertEqual(keys, ['sign_out', 'exit'])

    def test_sign_out_closes_signed_out(self):
        win, _ = self.choose('sign_out')

        self.assertEqual(win.selected, 'signout')
        win.doClose.assert_called_once_with()

    def test_exit_closes_with_nobody_chosen(self):
        win, _ = self.choose('exit')

        self.assertFalse(win.selected)
        win.doClose.assert_called_once_with()

    def test_backed_out_of_stays_open(self):
        win, _ = self.choose(None)

        win.doClose.assert_not_called()


class FocusTest(KodiTestCase):
    def test_the_user_list_getting_focus_touches_no_user(self):
        win = window()
        win.userList.getSelectedItem.return_value = None

        getattr(win, 'onFocus', lambda controlID: None)(win.USER_LIST_ID)  # none of its own: Kodi's does nothing

        win.userList.getSelectedItem.assert_not_called()


class FinishedTest(KodiTestCase):
    def test_finishing_cancels_a_running_task(self):
        win = window()
        win.task = mock.Mock()

        win.finished()

        win.task.cancel.assert_called_once_with()
