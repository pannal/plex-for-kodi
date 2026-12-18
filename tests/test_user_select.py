"""
Plex's Home user select screen (lib/windows/userselect.py): the Home's users in a row, the signed-in one picked, and a
refresh tile at the end. A PIN-protected user takes a four-digit PIN - from the remote's number keys, the on-screen
pad, or a phone remote's SMS keys - shown as dots; the fourth digit signs in, and a wrong PIN says so and clears it.
Back deletes a digit, then leaves the PIN pad, then closes the screen; the refresh tile reloads the users (or, without
a plex.tv account, the server's profiles). The power button offers Sign Out and Exit, and in kiosk mode whatever the
device can do: shut down, suspend, hibernate, reboot. plex.tv, Kodi and the busy spinner are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402
from plexnet.exceptions import UserSwitchForbiddenException  # noqa: E402

from lib import localmode, plex, util  # noqa: E402
from lib.windows import busy, dropdown, kodigui, userselect  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase  # noqa: E402
from .home_fixture import NativeList  # noqa: E402

PIN_PAD = 'ControlGroup(400).HasFocus(0)'
DOTS = ' '.join('\N{BULLET}' * 4)


def remote(digit):
    """The remote's number keys (REMOTE_0..9)."""
    return Key(58 + digit)


def sms(digit):
    """A phone remote's SMS keys (JUMP_SMS2..9)."""
    return Key(140 + digit)


class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def getId(self):
        return self.action_id


def user(user_id, title, protected=False, admin=False):
    return SimpleNamespace(id=user_id, title=title, thumb='', isProtected=protected, isAdmin=admin)


OWNER = user('1', 'Alex', admin=True)
KID = user('2', 'Kim', protected=True)
GUEST = user('3', 'Guest')


class UserSelectTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.account = SimpleNamespace(
            ID='2',
            homeUsers=[OWNER, KID, GUEST],
            switchUser=True,
            safeUserThumb=lambda user_id, thumb='': 'image://user-{0}'.format(user_id),
            switchHomeUser=mock.Mock(return_value=True),
            updateHomeUsers=mock.Mock(),
        )
        self.dialogs = []
        for target, name, value in (
            (plexapp, 'ACCOUNT', self.account),
            (plex, 'CallbackEvent', mock.MagicMock()),
            (busy.BusyWindow, 'create', mock.Mock()),
            (util, 'messageDialog', lambda heading, msg='': self.dialogs.append(msg)),
            (localmode, 'isAccountLess', lambda: False),
            (localmode, 'needsProfileToken', lambda user, server=None: False),
            (kodigui.BaseWindow, 'onAction', lambda win, action: None),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.win = self.screen()

    def screen(self):
        win = userselect.UserSelectWindow.__new__(userselect.UserSelectWindow)
        win.task, win.selected, win.focused, win.props = None, False, [], {}
        win.setProperty = win.props.__setitem__
        win.getProperty = lambda key: win.props.get(key, '')
        win.setFocusId = win.focused.append
        win.doClose = mock.Mock()
        self.native = NativeList(win.USER_LIST_ID)
        win.getControl = {win.USER_LIST_ID: self.native}.__getitem__
        win.onFirstInit()
        return win

    def pick(self, position):
        self.native.selected = position
        return self.win.userList.getSelectedItem()

    def press(self, *keys):
        for key in keys:
            self.win.onAction(key)

    def on_pin_pad(self):
        ENV.cond_visibility[PIN_PAD] = True


class ListTest(UserSelectTestCase):
    def test_the_homes_users_then_a_refresh_tile(self):
        items = list(self.win.userList)

        self.assertEqual([item.label for item in items], ['Alex', 'Kim', 'Guest', ''])
        self.assertEqual([item.getProperty('protected') for item in items[:3]], ['', '1', ''])
        self.assertEqual([item.getProperty('admin') for item in items[:3]], ['1', '', ''])
        self.assertEqual(items[1].getProperty('pin'), 'Kim')
        self.assertEqual((items[3].getProperty('empty'), bool(items[3].dataSource)), ('1', False))

    def test_the_signed_in_user_is_picked_and_the_screen_ready(self):
        self.assertEqual(self.native.selected, 1)
        self.assertEqual(self.win.focused, [self.win.USER_LIST_ID])
        self.assertEqual((self.win.props['initialized'], self.win.props['busy']), ('1', ''))


class PinTest(UserSelectTestCase):
    def test_four_digits_sign_in(self):
        kim = self.pick(1)

        self.press(remote(1), remote(2), remote(3))
        self.assertEqual(kim.getProperty('pin'), ' '.join('\N{BULLET}' * 3))
        self.on_pin_pad()
        self.press(remote(0))

        self.account.switchHomeUser.assert_called_once_with('2', '1230')
        self.assertEqual(self.win.focused[-1], self.win.PIN_ENTRY_GROUP_ID)
        self.assertIs(self.win.selected, True)
        self.win.doClose.assert_called_once_with()

    def test_the_pad_and_a_phone_remotes_keys(self):
        self.pick(1)

        self.win.onClick(205)
        self.press(sms(7), sms(9))
        self.win.onClick(210)

        self.account.switchHomeUser.assert_called_once_with('2', '5790')

    def test_a_wrong_pin_says_so_and_clears(self):
        kim = self.pick(1)
        self.account.switchHomeUser.return_value = False

        self.press(remote(9), remote(9), remote(9), remote(9))

        self.assertEqual(self.dialogs, ['Wrong pin entered!'])
        self.assertEqual((kim.getProperty('pin'), kim.getProperty('editing.pin')), ('Kim', ''))
        self.assertIs(self.win.selected, False)
        self.win.doClose.assert_not_called()

    def test_a_user_no_longer_allowed_reloads_the_users(self):
        self.pick(1)
        self.account.switchHomeUser.side_effect = UserSwitchForbiddenException('gone')

        self.press(remote(1), remote(1), remote(1), remote(1))

        self.account.updateHomeUsers.assert_called_once_with()
        self.assertEqual(self.win.selected, 'retry')
        self.win.doClose.assert_called_once_with()

    def test_number_keys_mean_nothing_on_an_open_user(self):
        guest = self.pick(2)

        self.press(remote(1), sms(2))

        self.assertEqual((guest.getProperty('editing.pin'), self.win.focused), ('', [self.win.USER_LIST_ID]))

    def test_the_list_getting_focus_starts_the_pin_over(self):
        kim = self.pick(1)
        self.press(remote(4), remote(2))

        self.win.onFocus(self.win.USER_LIST_ID)
        self.press(remote(1), remote(2), remote(3), remote(4))

        self.account.switchHomeUser.assert_called_once_with('2', '1234')
        self.assertEqual(kim.getProperty('pin'), DOTS)


class BackTest(UserSelectTestCase):
    def test_back_deletes_a_digit_then_leaves_the_pad_then_closes(self):
        kim = self.pick(1)
        self.press(remote(4), remote(2))
        self.on_pin_pad()
        back = Key(xbmcgui.ACTION_NAV_BACK)

        self.press(back)
        self.assertEqual((kim.getProperty('editing.pin'), kim.getProperty('pin')), ('4', '\N{BULLET}'))
        self.press(back)
        self.assertEqual((kim.getProperty('editing.pin'), kim.getProperty('pin')), ('', 'Kim'))
        self.press(back)
        self.assertEqual(self.win.focused[-1], self.win.USER_LIST_ID)
        self.win.doClose.assert_not_called()

        ENV.cond_visibility[PIN_PAD] = False
        self.press(Key(xbmcgui.ACTION_BACKSPACE))
        self.assertEqual(self.win.selected, 'cancel')
        self.win.doClose.assert_called_once_with()


class ClickTest(UserSelectTestCase):
    def test_a_protected_user_opens_the_pin_pad(self):
        self.pick(1)

        self.win.onClick(self.win.USER_LIST_ID)

        self.assertEqual(self.win.focused[-1], self.win.PIN_ENTRY_GROUP_ID)
        self.account.switchHomeUser.assert_not_called()

    def test_an_open_user_signs_in_at_once(self):
        self.pick(2)

        self.win.onClick(self.win.USER_LIST_ID)

        self.account.switchHomeUser.assert_called_once_with('3', None)
        self.assertIs(self.win.selected, True)

    def test_a_profile_needing_a_token_is_asked_for_it_first(self):
        self.pick(0)
        order = []
        self.account.switchHomeUser.side_effect = lambda user_id, pin: order.append('sign in') or True
        with mock.patch.object(
            localmode, 'needsProfileToken', lambda user, server=None: user is OWNER
        ), mock.patch.object(localmode, 'promptProfileToken', lambda user, server=None: order.append('token')):
            self.win.onClick(self.win.USER_LIST_ID)

        self.assertEqual(order, ['token', 'sign in'])

    def test_refresh_reloads_the_users(self):
        self.account.homeUsers = [OWNER, GUEST]
        self.pick(3)

        self.win.onClick(self.win.USER_LIST_ID)

        self.account.updateHomeUsers.assert_called_once_with(refreshSubscription=True)
        self.assertEqual([item.label for item in self.win.userList], ['Alex', 'Guest', ''])
        self.assertEqual((self.win.props['busy'], self.win.props['initialized']), ('', '1'))

    def test_without_an_account_refresh_picks_the_servers_profiles_again(self):
        self.pick(3)
        with mock.patch.object(localmode, 'isAccountLess', lambda: True), mock.patch.object(
            localmode, 'seedUsersFromServer'
        ) as seeded:
            self.win.onClick(self.win.USER_LIST_ID)

        seeded.assert_called_once_with(reselect=True)
        self.account.updateHomeUsers.assert_not_called()
        self.assertEqual(len(self.win.userList), 4)


class PowerTest(UserSelectTestCase):
    def choose(self, key):
        answer = {'key': key} if key else None
        with mock.patch.object(dropdown, 'showDropdown', return_value=answer) as menu:
            self.win.onClick(self.win.SHUTDOWN_BUTTON_ID)
        return [option['key'] for option in menu.call_args[0][0]]

    def test_sign_out_or_exit(self):
        self.assertEqual(self.choose('sign_out'), ['sign_out', 'exit'])
        self.assertEqual(self.win.selected, 'signout')
        self.win.selected = False
        self.choose('exit')
        self.assertIs(self.win.selected, False)
        self.assertEqual(self.win.doClose.call_count, 2)

    def test_kiosk_mode_offers_what_the_device_can_do(self):
        util.setSetting('kiosk.mode', True)
        ENV.cond_visibility.update({'System.CanPowerDown': True, 'System.CanHibernate': True})

        self.assertEqual(self.choose(None), ['sign_out', 'exit', 'shutdown', 'hibernate'])
        ENV.cond_visibility.update({'System.CanSuspend': True, 'System.CanReboot': True})
        for key, builtin in (
            ('shutdown', 'Powerdown()'),
            ('suspend', 'Suspend()'),
            ('hibernate', 'Hibernate()'),
            ('reboot', 'Reset()'),
        ):
            with self.subTest(key=key):
                ENV.builtins.clear()

                self.choose(key)

                self.assertEqual(ENV.builtins, [builtin])
        self.win.doClose.assert_not_called()

    def test_backed_out_of_nothing_happens(self):
        self.choose(None)

        self.assertEqual((self.win.selected, ENV.builtins), (False, []))
        self.win.doClose.assert_not_called()
