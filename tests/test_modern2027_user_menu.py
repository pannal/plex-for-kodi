"""
The Modern (2027) theme's user menu: a dialog of its own beside the sidebar (dialog.UserMenuDialog,
themes/modern-2027/script-plex-user_menu.xml.tpl) - PM4K's Home has an in-screen dropdown (250) instead. Its frame is as tall
as its options, its top where that dropdown's was.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import dialog, home, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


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
        self.assertEqual(args[1], [('settings', 'Settings'), ('exit', 'Exit')])
        self.assertTrue(kwargs['user_menu'])
        win.doUserOption.assert_called_once_with(force_option='exit')
        win.userList.addItems.assert_not_called()

    def test_nothing_picked(self):
        win = self.home(rail=True)
        with mock.patch.object(dialog, 'showOptionsDialog', return_value=None):
            win.showUserMenu()
        win.doUserOption.assert_not_called()

    def test_pm4ks_dropdown(self):
        win = self.home(rail=False)
        with mock.patch.object(dialog, 'showOptionsDialog') as shown:
            win.showUserMenu()
        shown.assert_not_called()
        win.userList.addItems.assert_called_once()

    def test_its_frame_fits_the_options(self):
        dlg = dialog.UserMenuDialog.__new__(dialog.UserMenuDialog)
        dlg.optionsList = mock.Mock()
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        dlg.fitFrame(3)
        rows = 3 * dialog.UserMenuDialog.ROW_HEIGHT
        dlg.optionsList.setHeight.assert_called_once_with(rows)
        controls[dialog.SelectDialog.FRAME_BACKDROP_ID].setHeight.assert_called_once_with(rows + util.vscalei(34))
        controls[dialog.SelectDialog.FRAME_GROUP_ID].setPosition.assert_called_once_with(345, util.vscalei(59))
