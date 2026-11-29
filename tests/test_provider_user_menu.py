"""
Home's user menu (the user button's list) for each server type, and Home closing when the server ends the session:
- Plex keeps PM4K's menu (Go local, no Switch server);
- Silo and Jellyfin add Switch server, and drop Go local (Plex's local mode);
- Switch server closes Home with {'switch_server': <the server left>}, which start-up (lib/main.py) opens the new one with;
- the server ending the session (account:session_ended, heard by however many requests) closes Home once.
"""

from unittest import mock

from kodienv import ENV  # noqa: F401  (the fake Kodi modules home.py imports)

from lib import util
from lib.windows import home

from .base import KodiTestCase, ensure_plex_interface


def userMenuHome():
    """A HomeWindow with only what its user menu touches."""
    win = home.HomeWindow.__new__(home.HomeWindow)
    win.userList = mock.Mock()
    win.getControl = mock.Mock()
    win.setFocusId = mock.Mock()
    win.windowSetBackground = mock.Mock()
    win.doClose = mock.Mock()
    win.hubControls = None  # no hubs on screen: no carried properties for a dialog
    win.closeOption = None
    win._shuttingDown = False
    return win


def menuOptions(win):
    """The user menu's options as (option, label) pairs, in order."""
    items = win.userList.addItems.call_args[0][0]
    return [(mli.dataSource, mli.label) for mli in items]


class ProviderUserMenuTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def menu(self, server_type):
        util.setSetting('server_type', server_type)
        account = mock.Mock(isSignedIn=True, isOffline=False, homeUsers=[mock.Mock()])
        with mock.patch.object(home.plexapp, 'ACCOUNT', account):
            win = userMenuHome()
            win.showUserMenu(mouse=True)
        return [option for option, _ in menuOptions(win)]

    def test_plex_keeps_pm4ks_menu(self):
        options = self.menu('plex')
        self.assertIn('go_local', options)
        self.assertNotIn('switch_server', options)

    def test_silo_and_jellyfin_offer_switch_server_not_go_local(self):
        for server_type in ('silo', 'jellyfin'):
            with self.subTest(server_type):
                options = self.menu(server_type)
                self.assertNotIn('go_local', options)
                self.assertLess(options.index('switch_server'), options.index('settings'))

    def test_switch_server_on_silo_closes_home_for_the_new_server(self):
        from lib import silo

        util.setSetting('server_type', 'silo')
        win = userMenuHome()
        with mock.patch.object(silo, 'pickServer', return_value='silo-1') as pick, \
                mock.patch.object(silo, 'deviceIdentity', return_value='device'):
            win.doUserOption('switch_server')
        pick.assert_called_once_with('device', dialog_props=None)
        self.assertEqual(win.closeOption, {'switch_server': 'silo-1'})
        win.doClose.assert_called_once_with()

    def test_switch_server_given_up_keeps_home_open(self):
        from lib import silo

        util.setSetting('server_type', 'silo')
        win = userMenuHome()
        with mock.patch.object(silo, 'pickServer', return_value=None), \
                mock.patch.object(silo, 'deviceIdentity', return_value='device'):
            win.doUserOption('switch_server')
        self.assertIsNone(win.closeOption)
        win.doClose.assert_not_called()

    def test_session_end_closes_home_once(self):
        win = userMenuHome()
        win.onSessionEnded()
        win.onSessionEnded()
        self.assertEqual(win.closeOption, 'session_ended')
        win.doClose.assert_called_once_with()

    def test_session_end_while_shutting_down_does_nothing(self):
        win = userMenuHome()
        win._shuttingDown = True
        win.onSessionEnded()
        self.assertIsNone(win.closeOption)
        win.doClose.assert_not_called()
