"""
The Modern (2027) theme's sidebar user button on a screen other than Home opens Home's user menu over that screen
(windowutils.SidebarMixin), where it used to go back to Home first, to Recommended. Settings, Refresh Users and Local users
run on the screen; a new theme from Settings goes Home, which draws the screens again in it. Every other option closes
the screens back to Home, which runs it as from its own user button (HomeWindow.doUserOption()): they sign out, switch
user or server, restart, leave, or play (Watch together's player opens over Home). Back from the menu leaves the
screen as it was. The server button still goes back to Home's server list.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import localmode  # noqa: E402
from lib.windows import dialog, home, settings, windowutils  # noqa: E402
from plexnet import plexapp  # noqa: E402

from .base import KodiTestCase  # noqa: E402

IN_PLACE = ("settings", "refresh_users", "local_users")
HOMES = (
    "update",
    "switch",
    "watch_together",
    "switch_server",
    "server_selector",
    "server_type",
    "go_local",
    "go_online",
    "signin",
    "signout",
    "minimize",
    "exit",
)


class Screen(windowutils.SidebarMixin):
    """A screen with the sidebar: what it does to get back to Home."""

    def __init__(self):
        self.goHome = mock.Mock()
        self.goHomeRoot = mock.Mock()
        self.closeWithCommand = mock.Mock()

    def left(self):
        return self.goHome.called or self.goHomeRoot.called or self.closeWithCommand.called


class UserButtonTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.home = SimpleNamespace(pickUserOption=mock.Mock(return_value=None), _applyTheme=False)
        patcher = mock.patch.object(windowutils, "HOME", self.home)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.openSettings = self.patch(settings, "openWindow")
        self.refreshUsers = mock.Mock()
        account = mock.patch.object(plexapp, "ACCOUNT", SimpleNamespace(updateHomeUsers=self.refreshUsers))
        account.start()
        self.addCleanup(account.stop)
        self.localUsers = self.patch(localmode, "seedUsersFromServer")

    def patch(self, target, name):
        patcher = mock.patch.object(target, name)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def click(self, choice):
        self.home.pickUserOption.return_value = choice
        screen = Screen()
        self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_USER_BUTTON_ID))
        self.home.pickUserOption.assert_called_once_with()
        self.home.pickUserOption.reset_mock()
        return screen

    def test_back_from_the_menu_leaves_the_screen_as_it_was(self):
        screen = self.click(None)
        self.assertFalse(screen.left())
        for call in (self.openSettings, self.refreshUsers, self.localUsers):
            call.assert_not_called()

    def test_settings_and_users_run_on_the_screen(self):
        for choice, call, args in (
            (IN_PLACE[0], self.openSettings, ()),
            (IN_PLACE[1], self.refreshUsers, ()),
            (IN_PLACE[2], self.localUsers, ()),
        ):
            with self.subTest(choice=choice):
                screen = self.click(choice)
                self.assertFalse(screen.left())
                self.assertEqual(call.call_count, 1)
        self.refreshUsers.assert_called_once_with(refreshSubscription=True)
        self.localUsers.assert_called_once_with(reselect=True)

    def test_a_new_theme_from_settings_goes_home(self):
        self.openSettings.side_effect = lambda: setattr(self.home, "_applyTheme", "modern-2027-compact")
        screen = self.click("settings")
        screen.goHomeRoot.assert_called_once_with()
        screen.goHome.assert_not_called()

    def test_the_rest_go_home_for_home_to_run(self):
        for choice in HOMES:
            with self.subTest(choice=choice):
                screen = self.click(choice)
                screen.goHome.assert_called_once_with("@user:" + choice)
        for call in (self.openSettings, self.refreshUsers, self.localUsers):
            call.assert_not_called()

    def test_the_server_button_still_goes_to_homes_server_list(self):
        screen = Screen()
        self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_SERVER_BUTTON_ID))
        screen.goHome.assert_called_once_with("@server")
        self.home.pickUserOption.assert_not_called()


class HomeTest(KodiTestCase):
    def window(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.setFocusId = mock.Mock()
        win.doUserOption = mock.Mock()
        win.showUserMenu = mock.Mock()
        return win

    def test_home_runs_the_option_a_screen_sent(self):
        for choice in HOMES:
            with self.subTest(choice=choice):
                win = self.window()
                win.processCommand("HOME:@user:" + choice)
                win.doUserOption.assert_called_once_with(force_option=choice)
                win.setFocusId.assert_called_once_with(win.USER_BUTTON_ID)
                win.showUserMenu.assert_not_called()

    def test_the_menu_is_homes_own(self):
        # one menu for every screen: Home's options for the server type on (Plex, Silo, Jellyfin), in its dialog
        win = home.HomeWindow.__new__(home.HomeWindow)
        items = [
            home.kodigui.ManagedListItem("Settings", data_source="settings"),
            home.kodigui.ManagedListItem("Exit", data_source="exit"),
        ]
        win.userMenuItems = mock.Mock(return_value=items)
        with mock.patch.object(dialog, "showOptionsDialog", return_value="exit") as menu:
            self.assertEqual(win.pickUserOption(), "exit")
        self.assertEqual(menu.call_args[0][1], [
            ("settings", "Settings", False, {"more": "1"}),
            ("exit", "Exit", False, {"divider": "1"}),
        ])
        self.assertTrue(menu.call_args[1]["user_menu"])

    def test_homes_own_button_runs_what_was_picked(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.doUserOption = mock.Mock()
        for choice, runs in (("settings", True), (None, False)):
            with self.subTest(choice=choice):
                win.doUserOption.reset_mock()
                win.pickUserOption = mock.Mock(return_value=choice)
                win.showUserMenu()
                self.assertEqual(win.doUserOption.called, runs)


class SearchTest(KodiTestCase):
    """Search is a dialog over the screen it was opened from (search.dialog()), which waits for it to close and passes
    its command on: an option for Home has to get there from Search too."""

    def test_an_option_for_home_leaves_search_for_home(self):
        from contextlib import nullcontext
        from lib.windows import search

        win = search.SearchDialog.__new__(search.SearchDialog)
        win.isActive = True
        win.exitCommand = None
        win.doClose = mock.Mock()
        homeWin = SimpleNamespace(
            pickUserOption=mock.Mock(return_value="switch_server"), _applyTheme=False, show=mock.Mock(), go_root=False
        )
        parent = mock.Mock(propertyContext=lambda name: nullcontext())
        with mock.patch.object(windowutils, "HOME", homeWin):
            win.onClick(windowutils.SIDEBAR_USER_BUTTON_ID)
        # dialog() returns once Search is closed, without waiting on
        with mock.patch.object(search.SearchDialog, "open", return_value=win), mock.patch.object(
            search.util.MONITOR, "waitForAbort", side_effect=AssertionError("Search still open")
        ):
            self.assertEqual(search.dialog(parent), "HOME:@user:switch_server")
        win.doClose.assert_called_once_with()
