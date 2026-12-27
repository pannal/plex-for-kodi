"""
Jellyfin's Sign in to continue screen (lib/windows/jellyfinuserselect.py): the server's users as tiles, the one signed
in picked. A user signed in on this Kodi, or without a password, switches at once; any other, or Manual Login, swaps
the tiles for User and Password - with a Quick Connect code below them that signs in once approved on another device.
A wrong password clears it and says so; an unreachable server says that. Back leaves the form, then the screen. Switch
server opens Connect to Server on this one's address and starts again only on another. Jellyfin, the keyboard and
the Quick Connect thread are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

import xbmcgui
from jellynet.auth import QuickConnectCode
from jellynet.errors import JellyfinAuthError, JellyfinError, JellyfinUnavailable
from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from lib import jellyfin, util  # noqa: E402
from lib.windows import busy, jellyfinuserselect, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .home_fixture import NativeList  # noqa: E402

Window = jellyfinuserselect.UserSelectWindow
SERVER = 'http://jellyfin.example:8096'


class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def getId(self):
        return self.action_id


def user(user_id, title, protected=True):
    return SimpleNamespace(id=user_id, title=title, thumb='', isProtected=protected)


SAM, ROBIN, GUEST = user('u1', 'Sam'), user('u2', 'Robin'), user('u3', 'Guest', protected=False)


class QuickConnect:
    """Jellyfin's Quick Connect: a code to show, then whoever approves it - or nobody."""

    code, result, error, turns = QuickConnectCode('482913', 'secret'), None, None, []

    def __init__(self, client):
        self.client = client

    def poll(self, show, wait):
        if self.error:
            raise self.error
        show(self.code)
        QuickConnect.turns.append(wait(0.5))
        return self.result


class SignInTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.account = SimpleNamespace(
            ID='u1',
            homeUsers=[SAM, ROBIN, GUEST],
            isSignedIn=True,
            isAuthenticated=False,
            client=SimpleNamespace(base_url=SERVER + '/'),
            safeUserThumb=lambda user_id, thumb='': 'image://user-' + user_id,
            hasSession=lambda user_id: user_id == 'u1',
            switchHomeUser=mock.Mock(return_value=True),
            recordAuth=mock.Mock(),
        )
        self.server = SimpleNamespace(name='Media', url=SERVER, uuid='server-1')
        self.threads, self.dialogs, self.typed = [], [], []
        QuickConnect.result, QuickConnect.error, QuickConnect.turns = None, None, []
        for target, name, value in (
            (plexapp, 'ACCOUNT', self.account),
            (plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=self.server)),
            (busy.BusyWindow, 'create', mock.Mock()),
            (util, 'messageDialog', lambda heading, msg='': self.dialogs.append(msg)),
            (util, 'MONITOR', SimpleNamespace(waitForAbort=lambda timeout: False)),
            (kodigui.BaseWindow, 'onAction', lambda win, action: None),
            (jellyfinuserselect.auth, 'QuickConnect', QuickConnect),
            (jellyfinuserselect, 'qrImage', lambda url: 'qr:' + url),
            (jellyfinuserselect, 'threading', SimpleNamespace(Thread=self.thread)),
            (xbmcgui, 'Dialog', lambda: SimpleNamespace(input=lambda heading, default='', **kw: self.typed.pop(0))),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.win = self.screen()

    def thread(self, target, args, **kwargs):
        self.threads.append((target, args))
        return SimpleNamespace(start=lambda: None)

    def screen(self):
        win = Window.__new__(Window)
        win.username = win.password = ''
        win._qc, win.task, win.selected, win._closing = 0, None, False, False
        win.focused, win.props = [], {}
        win.setProperty = win.props.__setitem__
        win.getProperty = lambda key: win.props.get(key, '')
        win.setFocusId = win.focused.append
        win.doClose = mock.Mock()
        self.native = NativeList(win.USER_LIST_ID)
        win.getControl = lambda control_id: self.native
        win.onFirstInit()
        return win

    def click(self, control_id, position=None):
        if position is not None:
            self.native.selected = position
        self.win.onClick(control_id)

    def quick_connect(self):
        """The newest Quick Connect thread, run now."""
        target, args = self.threads[-1]
        target(*args)


class UsersTest(SignInTestCase):
    def test_the_servers_users_the_signed_in_one_picked(self):
        self.assertEqual([item.label for item in self.win.userList], ['Sam', 'Robin', 'Guest'])
        self.assertEqual([item.label2 for item in self.win.userList], ['S', 'R', 'G'])
        self.assertEqual(self.native.selected, 0)
        self.assertEqual(
            (self.win.props['server.name'], self.win.props['label.heading']), ('Media', 'Sign in to continue')
        )
        self.assertEqual((self.win.props['mode'], self.win.focused[-1]), ('', Window.USER_LIST_ID))
        self.assertEqual(
            (self.win.props['initialized'], self.win.props['busy'], self.win.props['change.type']), ('1', '', '')
        )

    def test_nobody_listed_manual_login_has_focus(self):
        self.account.homeUsers, self.account.isSignedIn = [], False

        win = self.screen()

        self.assertEqual((win.focused[-1], win.props['change.type']), (Window.MANUAL_LOGIN_ID, '1'))

    def test_signed_in_here_or_no_password_switches_at_once(self):
        for position, user_id in ((0, 'u1'), (2, 'u3')):
            with self.subTest(user_id=user_id):
                self.win.doClose.reset_mock()

                self.click(Window.USER_LIST_ID, position)

                self.account.switchHomeUser.assert_called_with(user_id)
                self.assertIs(self.win.selected, True)
                self.win.doClose.assert_called_once_with()

    def test_a_switch_that_fails_says_why(self):
        for failure, message in (
            (False, 'Wrong username or password.'),
            (JellyfinUnavailable('down'), "Can't reach the Jellyfin server."),
        ):
            with self.subTest(failure=failure):
                self.account.switchHomeUser.side_effect = None
                if isinstance(failure, Exception):
                    self.account.switchHomeUser.side_effect = failure
                else:
                    self.account.switchHomeUser.return_value = failure

                self.click(Window.USER_LIST_ID, 0)

                self.assertTrue(self.dialogs[-1].startswith(message))
                self.assertIs(self.win.selected, False)
        self.win.doClose.assert_not_called()


class FormTest(SignInTestCase):
    def test_a_user_with_a_password_gets_the_form_named(self):
        self.click(Window.USER_LIST_ID, 1)

        self.assertEqual((self.win.props['mode'], self.win.props['username']), ('form', 'Robin'))
        self.assertEqual(self.win.focused[-1], Window.PASSWORD_ID)
        self.account.switchHomeUser.assert_not_called()
        self.assertEqual(len(self.threads), 1)

    def test_manual_login_starts_with_the_username(self):
        self.click(Window.MANUAL_LOGIN_ID)

        self.assertEqual((self.win.props['username'], self.win.focused[-1]), ('', Window.USERNAME_ID))

    def test_typed_in(self):
        self.click(Window.MANUAL_LOGIN_ID)
        self.typed.extend(['  alex ', 'hunter2', ''])

        self.click(Window.USERNAME_ID)
        self.click(Window.PASSWORD_ID)
        self.click(Window.USERNAME_ID)  # the keyboard cancelled: the name stays

        self.assertEqual((self.win.username, self.win.password), ('alex', 'hunter2'))
        self.assertEqual((self.win.props['username'], self.win.props['password']), ('alex', '\N{BULLET}' * 7))

    def test_signing_in(self):
        result = SimpleNamespace(user_id='u2')
        self.click(Window.USER_LIST_ID, 1)
        self.win.password = 'hunter2'
        with mock.patch.object(jellyfinuserselect.auth, 'passwordLogin', return_value=result) as login:
            self.click(Window.SIGN_IN_ID)

        login.assert_called_once_with(self.account.client, 'Robin', 'hunter2')
        self.account.recordAuth.assert_called_once_with(result)
        self.assertEqual((self.account.isAuthenticated, self.win.selected), (True, True))
        self.win.doClose.assert_called_once_with()

    def test_no_username_wrong_password_or_no_server(self):
        self.click(Window.MANUAL_LOGIN_ID)
        self.click(Window.SIGN_IN_ID)
        self.assertEqual(self.win.props['error'], 'Enter your username.')

        self.win.username, self.win.password = 'alex', 'wrong'
        with mock.patch.object(jellyfinuserselect.auth, 'passwordLogin', side_effect=JellyfinAuthError(401, 'no')):
            self.click(Window.SIGN_IN_ID)
        self.assertEqual(
            (self.win.props['error'], self.win.password, self.win.props['password']),
            ('Wrong username or password.', '', ''),
        )

        with mock.patch.object(jellyfinuserselect.auth, 'passwordLogin', side_effect=JellyfinError(0, 'refused')):
            self.click(Window.SIGN_IN_ID)
        self.assertTrue(self.win.props['error'].startswith("Can't reach the Jellyfin server."))
        self.assertEqual(self.win.props['busy'], '')
        self.win.doClose.assert_not_called()

    def test_back_leaves_the_form_then_the_screen(self):
        self.click(Window.MANUAL_LOGIN_ID)

        self.win.onAction(Key(xbmcgui.ACTION_NAV_BACK))
        self.assertEqual((self.win.props['mode'], self.win.focused[-1]), ('', Window.USER_LIST_ID))
        self.win.doClose.assert_not_called()

        self.win.onAction(Key(xbmcgui.ACTION_BACKSPACE))
        self.assertEqual(self.win.selected, 'cancel')
        self.win.doClose.assert_called_once_with()

    def test_cancel_goes_back_to_the_users(self):
        for open_it, cancel in (
            (Window.MANUAL_LOGIN_ID, Window.FORM_CANCEL_ID),
            (Window.QUICK_CONNECT_ID, Window.QUICK_CONNECT_CANCEL_ID),
        ):
            with self.subTest(cancel=cancel):
                self.click(open_it)

                self.click(cancel)

                self.assertEqual(self.win.props['mode'], '')

    def test_number_keys_do_nothing(self):
        self.win.onAction(Key(59))

        self.assertEqual((self.win.props['mode'], self.win.selected), ('', False))
        self.account.switchHomeUser.assert_not_called()


class QuickConnectTest(SignInTestCase):
    def test_the_code_shown_then_approved(self):
        QuickConnect.result = SimpleNamespace(user_id='u2')
        self.click(Window.QUICK_CONNECT_ID)
        self.assertEqual(
            (self.win.props['mode'], self.win.focused[-1]), ('quickconnect', Window.QUICK_CONNECT_CANCEL_ID)
        )

        self.quick_connect()

        page = SERVER + '/web/#/quickconnect'
        self.assertEqual(self.win.props['pin'], '482913')
        self.assertEqual(self.win.props['qr'], 'qr:' + page + '?code=482913')
        self.assertIn(page, self.win.props['instructions'])
        self.assertEqual(self.win.props['qc.ready'], '1')
        self.account.recordAuth.assert_called_once_with(QuickConnect.result)
        self.assertIs(self.win.selected, True)

    def test_a_code_left_behind_is_dropped(self):
        QuickConnect.result = SimpleNamespace(user_id='u2')
        self.click(Window.QUICK_CONNECT_ID)
        self.click(Window.QUICK_CONNECT_CANCEL_ID)

        self.quick_connect()

        self.assertEqual((self.win.props['pin'], self.win.props['qc.ready'], QuickConnect.turns), ('', '', [False]))
        self.account.recordAuth.assert_not_called()
        self.assertIs(self.win.selected, False)

    def test_each_view_asks_for_a_code_of_its_own(self):
        self.click(Window.MANUAL_LOGIN_ID)
        self.win.onAction(Key(xbmcgui.ACTION_NAV_BACK))
        self.click(Window.QUICK_CONNECT_ID)

        turns = [args[0] for _, args in self.threads]
        self.assertEqual(len(set(turns)), 2)
        self.assertEqual(turns[-1], self.win._qc)

    def test_switched_off_on_the_server(self):
        QuickConnect.error = JellyfinError(401, 'disabled')
        self.click(Window.QUICK_CONNECT_ID)

        self.quick_connect()

        self.assertEqual(self.win.props['qc.error'], 'Quick Connect is off on this server.')
        self.assertIs(self.win.selected, False)

    def test_nobody_approving_it_waits_on(self):
        self.click(Window.QUICK_CONNECT_ID)

        self.quick_connect()

        self.assertEqual((QuickConnect.turns, self.win.selected), ([True], False))


class SwitchServerTest(SignInTestCase):
    def switch(self, stored):
        with mock.patch.object(jellyfin, 'deviceIdentity', return_value='device'), mock.patch.object(
            jellyfin, 'connectToServer', return_value=stored
        ) as asked:
            self.click(Window.SWITCH_SERVER_ID)
        asked.assert_called_once_with('device', address=SERVER)

    def test_only_another_server_starts_again(self):
        self.switch(None)
        self.switch(SimpleNamespace(serverId='server-1', baseUrl=SERVER))
        self.win.doClose.assert_not_called()

        self.switch(SimpleNamespace(serverId='server-1', baseUrl='http://jellyfin.example:9000'))

        self.assertIs(self.win.selected, jellyfin.SWITCH_SERVER)
        self.win.doClose.assert_called_once_with()
