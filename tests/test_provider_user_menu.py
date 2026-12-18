"""
Home's user menu (the user button's list) for each server type, and Home closing when the server ends the session:
- Plex keeps PM4K's menu (Go local, no Switch server) and adds Watch together (its plex.tv rooms);
- Silo and Jellyfin add Watch together and Switch server, and drop Go local (Plex's local mode);
- Watch together opens Plex's Watch Together rooms, Jellyfin's SyncPlay groups, or Silo's watch party (joined by its
  code, or the one this profile is in);
- Switch server closes Home with {'switch_server': <the server left>}, which start-up (lib/main.py) opens the new one with;
- the server ending the session (account:session_ended, heard by however many requests) closes Home once.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib import room_player, util  # noqa: E402
from lib.windows import home  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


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

    def test_plex_keeps_pm4ks_menu_and_offers_watch_together(self):
        options = self.menu('plex')
        self.assertIn('go_local', options)
        self.assertNotIn('switch_server', options)
        self.assertLess(options.index('watch_together'), options.index('settings'))

    def test_silo_and_jellyfin_offer_watch_together_not_go_local_or_switch_server(self):
        for server_type in ('silo', 'jellyfin'):
            with self.subTest(server_type):
                options = self.menu(server_type)
                self.assertNotIn('go_local', options)
                self.assertNotIn('switch_server', options)
                self.assertNotIn('server_selector', options)
                self.assertLess(options.index('watch_together'), options.index('settings'))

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

    def test_sidebar_server_button_opens_the_current_providers_picker(self):
        from lib import jellyfin, silo

        for provider, module in (('silo', silo), ('jellyfin', jellyfin)):
            with self.subTest(provider=provider):
                util.setSetting('server_type', provider)
                win = userMenuHome()
                with mock.patch.object(module, 'pickServer', return_value='old-server') as pick, \
                        mock.patch.object(module, 'deviceIdentity'):
                    win.processCommand('HOME:@server')
                pick.assert_called_once()
                self.assertEqual(win.closeOption, {'switch_server': 'old-server'})

    def test_expired_pin_closes_home_for_verification(self):
        win = userMenuHome()
        win.onVerificationRequired()
        win.onVerificationRequired()
        self.assertEqual(win.closeOption, 'verification_required')
        win.doClose.assert_called_once_with()

    def test_watch_together_on_jellyfin_opens_syncplay(self):
        from lib import syncplay

        util.setSetting('server_type', 'jellyfin')
        server = mock.Mock(platform='jellyfin')
        win = userMenuHome()
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=server)), \
                mock.patch.object(syncplay, 'open_syncplay') as opened, \
                mock.patch.object(room_player, 'player_for', return_value='play') as player_for:
            win.doUserOption('watch_together')
        opened.assert_called_once_with(server, 'play')
        player_for.assert_called_once_with(win)
        win.doClose.assert_not_called()

    def test_watch_together_on_silo_joins_a_party_or_opens_its_own(self):
        from lib import watch_together

        util.setSetting('server_type', 'silo')
        server = mock.Mock(platform='silo')
        for party in (None, mock.Mock(name='party')):
            with self.subTest(in_party=party is not None), \
                    mock.patch.object(home.plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=server)), \
                    mock.patch.object(watch_together, 'current', return_value=party), \
                    mock.patch.object(room_player, 'player_for', return_value='play'), \
                    mock.patch.object(watch_together, 'joinParty') as join, \
                    mock.patch.object(watch_together, 'runParty') as run:
                userMenuHome().doUserOption('watch_together')
                if party is None:
                    join.assert_called_once_with(server, 'play')
                    run.assert_not_called()
                else:
                    run.assert_called_once_with(party, 'play')
                    join.assert_not_called()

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
