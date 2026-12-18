"""
The Modern (2027) theme's user menu: a dialog of its own beside the sidebar (dialog.UserMenuDialog,
themes/modern-2027/script-plex-user_menu.xml.tpl) - PM4K's Home has an in-screen dropdown (250) instead. Its frame is as tall
as its options, its top where that dropdown's was.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
import xbmcgui

from lib import util
from lib.windows import dialog, home, kodigui

from .base import KodiTestCase


class UserMenuTest(KodiTestCase):
    def home(self, rail):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = rail
        items = [kodigui.ManagedListItem('Settings', data_source='settings'),
                 kodigui.ManagedListItem('Exit', data_source='exit')]
        win.userMenuItems = lambda: items
        win.doUserOption = mock.Mock()
        win.userList = mock.Mock()
        win.getControl = mock.Mock()
        win.setFocusId = mock.Mock()
        return win

    def test_a_dialog_beside_the_sidebar(self):
        win = self.home(rail=True)
        with mock.patch.object(dialog, 'showOptionsDialog', return_value='exit') as shown:
            win.showUserMenu()
        args, kwargs = shown.call_args
        self.assertEqual(args[1], [
            ('settings', 'Settings', False, {'more': '1'}),
            ('exit', 'Exit', False, {'divider': '1'}),
        ])
        self.assertTrue(kwargs['user_menu'])
        win.doUserOption.assert_called_once_with(force_option='exit')
        win.userList.addItems.assert_not_called()

    def test_submenu_chevrons_and_single_exit_group_divider(self):
        win = self.home(rail=True)
        win.userMenuItems = lambda: [
            kodigui.ManagedListItem('Switch User', data_source='switch'),
            kodigui.ManagedListItem('Refresh Users', data_source='refresh_users'),
            kodigui.ManagedListItem('Watch together', data_source='watch_together'),
            kodigui.ManagedListItem('Switch server', data_source='switch_server'),
            kodigui.ManagedListItem('Local users', data_source='local_users'),
            kodigui.ManagedListItem('Switch server', data_source='server_selector'),
            kodigui.ManagedListItem('Settings', data_source='settings'),
            kodigui.ManagedListItem('Sign Out', data_source='signout'),
            kodigui.ManagedListItem('Minimize', data_source='minimize'),
            kodigui.ManagedListItem('Exit', data_source='exit'),
        ]
        with mock.patch.object(dialog, 'showOptionsDialog', return_value=None) as shown:
            win.pickUserOption()
        rows = shown.call_args[0][1]
        by_key = {row[0]: (row[3] if len(row) > 3 else {}) for row in rows}
        for key in ('switch', 'watch_together', 'switch_server', 'local_users', 'server_selector', 'settings'):
            self.assertEqual(by_key[key].get('more'), '1', key)
        for key in ('refresh_users', 'signout', 'minimize', 'exit'):
            self.assertEqual(by_key[key].get('more', ''), '', key)
        self.assertEqual(by_key['signout'].get('divider'), '1')
        self.assertEqual(by_key['minimize'].get('divider', ''), '')
        self.assertEqual(by_key['exit'].get('divider', ''), '')

    def test_nothing_picked(self):
        win = self.home(rail=True)
        with mock.patch.object(dialog, 'showOptionsDialog', return_value=None):
            win.showUserMenu()
        win.doUserOption.assert_not_called()

    def test_it_waits_for_a_pick_with_nothing_playing(self):
        """With nothing playing, neither the CRON tick nor a key closes the menu before a pick. The picker it is
        (SelectDialog) closes itself then unless it's told it isn't a playback one: on the box it closed a second after
        opening, and the pick landed nowhere."""
        win = self.home(rail=True)
        closed = []

        def opened(**kwargs):
            dlg = dialog.UserMenuDialog.__new__(dialog.UserMenuDialog)
            dlg.windowId = 13001  # Kodi gives a window its ID as it makes it
            dialog.UserMenuDialog.__init__(dlg, dialog.UserMenuDialog.xmlFile, '', 'Main', '1080i', **kwargs)
            dlg.doClose = lambda: closed.append('closed')
            dlg.getFocusId = lambda: None
            dlg.tick()
            dlg.onAction(xbmcgui.ACTION_MOVE_DOWN)
            return dlg

        # Kodi's own onAction(), which the stubs leave out: a move only moves
        with mock.patch.object(dialog.UserMenuDialog, 'open', side_effect=opened), \
                mock.patch.object(xbmcgui.WindowXMLDialog, 'onAction', create=True), \
                mock.patch.object(util, 'garbageCollect'):
            win.showUserMenu()
        self.assertEqual(closed, [])

    def test_pm4ks_dropdown(self):
        win = self.home(rail=False)
        with mock.patch.object(dialog, 'showOptionsDialog') as shown:
            win.showUserMenu()
        shown.assert_not_called()
        win.userList.addItems.assert_called_once()

    def test_its_frame_fits_the_options(self):
        dlg = dialog.UserMenuDialog.__new__(dialog.UserMenuDialog)
        dlg.heading = ''
        dlg.anchor = None
        dlg.optionsList = mock.Mock()
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.fitFrame(3)
        rows = 3 * dialog.UserMenuDialog.ROW_HEIGHT
        expected_h = rows + util.vscalei(2 * dialog.UserMenuDialog.PAD_Y)
        dlg.optionsList.setHeight.assert_called_once_with(rows)
        controls[dialog.SelectDialog.FRAME_BACKDROP_ID].setHeight.assert_called_once_with(expected_h)
        controls[dialog.SelectDialog.FRAME_BORDER_ID].setHeight.assert_called_once_with(expected_h)
        controls[dialog.SelectDialog.FRAME_GROUP_ID].setPosition.assert_called_once_with(
            dialog.UserMenuDialog.FRAME_X,
            util.vscalei(dialog.UserMenuDialog.FRAME_TOP + dialog.UserMenuDialog.PAD_Y),
        )
