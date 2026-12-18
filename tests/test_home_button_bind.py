# coding=utf-8
"""
Mapped Home button (Settings -> UI -> Map key to home / util.HOME_BUTTON_MAPPED):
- Works from any window regardless of the key's default Kodi action (keyboard Home / ACTION_FIRST_PAGE,
  ACTION_CONTEXT_MENU, or RunScript/ACTION_BUILT_IN_FUNCTION for the exact mapped button code), without
  first running the window's own action handler.
- Skips non-Home builtin actions (like ShutDown or longpress MODIFIER_LONG) and busy/shutdown/reorder states.
- HomeWindow.goHome() on the Modern (2027) rail routes cleanly through go_root, cancelling pending section
  changes and clearing stale _previousSidebarFocus so focus lands on Home (0), not bottomItem.
- Modern (2027) SettingsPickerDialog handles the bound Home key by closing nested pickers and returning to Home.
- SchnorchelDialog ignores mouse movement and editString handles Select (-1) cleanly without crashing.
"""

from __future__ import absolute_import

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402

from lib import actions, util  # noqa: E402
from lib.windows import episodes, home, kodigui, library, preplay, settings, subitems, tracks, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402


HOME_KEY_CODE = 61576  # Keyboard Home key button code


class Act(int):
    def __new__(cls, action_id, button=0):
        act = int.__new__(cls, action_id)
        act._button = button
        return act

    def getId(self):
        return int(self)

    def getButtonCode(self):
        return self._button


class MappedHomeDispatchTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(util, 'HOME_BUTTON_MAPPED', str(HOME_KEY_CODE))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _make_home(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._ignoreInput = win._shuttingDown = win._skipNextAction = win._checkingForExit = False
        win._goRootHoldUntil = 0
        win.movingSection = None
        win.changingServer = False
        win.hasRail = True
        win.lastFocusID = 401
        win.getFocusId = lambda: 401
        win.checkHubItem = mock.Mock(return_value=None)
        win.hubMenu = mock.Mock(return_value=None)
        win.goHome = mock.Mock()
        return win

    def test_keyboard_home_key_on_home_hub_row_triggers_go_home(self):
        win = self._make_home()
        win.onAction(Act(xbmcgui.ACTION_FIRST_PAGE, HOME_KEY_CODE))
        win.goHome.assert_called_once_with(with_root=True)
        win.checkHubItem.assert_not_called()

    def test_context_menu_key_mapped_to_home_triggers_go_home_on_home_row(self):
        win = self._make_home()
        win.onAction(Act(xbmcgui.ACTION_CONTEXT_MENU, HOME_KEY_CODE))
        win.goHome.assert_called_once_with(with_root=True)
        win.hubMenu.assert_not_called()

    def test_mapped_home_button_ignored_when_busy_or_reordering(self):
        for attr, value in (('_ignoreInput', True), ('_shuttingDown', True),
                            ('movingSection', object()), ('changingServer', True)):
            with self.subTest(attr=attr):
                win = self._make_home()
                setattr(win, attr, value)
                win.onAction(Act(xbmcgui.ACTION_FIRST_PAGE, HOME_KEY_CODE))
                win.goHome.assert_not_called()

    def test_builtin_action_triggers_go_home_only_for_exact_mapped_button_code(self):
        # CoreELEC/Ugoos keymaps bind <browser_home> to RunScript(pm4k_home.py), which arrives
        # as ACTION_BUILT_IN_FUNCTION with the key's button code (and MODIFIER_LONG on longpress).
        win = self._make_home()
        win.onAction(Act(kodigui.ACTION_BUILT_IN_FUNCTION, HOME_KEY_CODE))
        win.goHome.assert_called_once_with(with_root=True)

        # Long-press (MODIFIER_LONG) or another builtin (e.g. ShutDown on power key) must still be skipped
        for button_code in (HOME_KEY_CODE | actions.MODIFIERS['MODIFIER_LONG'][0], 61999, 0):
            with self.subTest(button_code=button_code):
                win = self._make_home()
                win.onAction(Act(kodigui.ACTION_BUILT_IN_FUNCTION, button_code))
                win.goHome.assert_not_called()
                win.checkHubItem.assert_not_called()

        # Also works on MultiWindow (LibraryWindow) when mapped key arrives as ACTION_BUILT_IN_FUNCTION
        lib_win = library.LibraryWindow.__new__(library.LibraryWindow)
        lib_win.sidebarList = None
        lib_win.dragging = False
        lib_win.goHome = mock.Mock()
        lib_win._currentOnAction = mock.Mock()
        lib_win.onAction(Act(kodigui.ACTION_BUILT_IN_FUNCTION, HOME_KEY_CODE))
        lib_win.goHome.assert_called_once_with(with_root=True)

    def test_keyboard_home_key_on_detail_screens_goes_home_without_calling_prev(self):
        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow, subitems.ShowWindow, tracks.AlbumWindow):
            with self.subTest(cls=cls.__name__), \
                    mock.patch.object(preplay.xbmc, 'getCondVisibility', return_value=True):
                win = cls.__new__(cls)
                win._ignoreInput = win._shuttingDown = False
                win.sidebarList = None
                win.initialized = True
                win.currentItemLoaded = True
                win.lastFocusID = 300
                win.getFocusId = lambda: 300
                win.prev = mock.Mock()
                win.goHome = mock.Mock()
                win.onAction(Act(xbmcgui.ACTION_FIRST_PAGE, HOME_KEY_CODE))
                win.goHome.assert_called_once_with(with_root=True)
                win.prev.assert_not_called()

    def test_mapped_home_button_on_library_window_preempts_context_menu(self):
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.sidebarList = None
        win.dragging = False
        win.itemOptions = mock.Mock(return_value=True)
        win.goHome = mock.Mock()
        win._currentOnAction = mock.Mock()
        win.onAction(Act(xbmcgui.ACTION_CONTEXT_MENU, HOME_KEY_CODE))
        win.goHome.assert_called_once_with(with_root=True)
        win.itemOptions.assert_not_called()

    def test_non_matching_action_still_runs_normally(self):
        win = self._make_home()
        win.onAction(Act(xbmcgui.ACTION_FIRST_PAGE, 99999))
        win.goHome.assert_not_called()
        win.checkHubItem.assert_called_once()


class HomeWindowGoHomeRailTest(KodiTestCase):
    def test_go_home_on_rail_uses_go_root_and_clears_previous_sidebar_focus(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win._previousSidebarFocus = win.SERVER_BUTTON_ID
        win._goRootHoldUntil = 9999999999
        win.go_root = False
        called = []

        def fake_reinit():
            called.append((win.go_root, win._previousSidebarFocus, win._goRootHoldUntil))

        win.onReInit = fake_reinit
        win.goHome(with_root=True)
        self.assertEqual(called, [(True, None, 0)])

    def test_reinit_go_root_clears_previous_sidebar_focus_before_focusing_section_list(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._shuttingDown = win._closing = win._ignoreReInit = False
        win._goRootHoldUntil = 0
        win._applyTheme = False
        win._redrawRowStyleOnReinit = False
        win.go_root = True
        win.hasRail = True
        win._previousSidebarFocus = win.SERVER_BUTTON_ID
        win.lastHubs = '4'
        win.lastSection = SimpleNamespace(key='4')
        win.sectionList = mock.Mock()
        win.setHubFocus = mock.Mock()
        win.cancelSectionChange = mock.Mock()
        win.applyPendingReload = mock.Mock(return_value=False)
        win.previewHomeFromSidebar = mock.Mock()
        win._refreshDirtyOnDeckHubs = mock.Mock()

        prev_when_focused = []

        def fake_set_focus(control_id):
            prev_when_focused.append((control_id, win._previousSidebarFocus))

        win.setFocusId = fake_set_focus
        with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)), \
                mock.patch.object(home.xbmc, 'executebuiltin'):
            win.onReInit()

        self.assertEqual(prev_when_focused, [(win.SECTION_LIST_ID, None)])
        win.cancelSectionChange.assert_called_once()
        win.sectionList.setSelectedItemByPos.assert_called_once_with(0)
        win.previewHomeFromSidebar.assert_called_once_with(True)


class SettingsHomeBindTest(KodiTestCase):
    def test_settings_picker_dialog_go_home_closes_nested_pickers(self):
        d1 = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        d2 = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        d1.doClose = mock.Mock()
        d2.doClose = mock.Mock()
        old_open = list(settings.SettingsPickerDialog._open)
        settings.SettingsPickerDialog._goHomeState[0] = False
        try:
            settings.SettingsPickerDialog._open[:] = [d1, d2]
            with mock.patch.object(util, 'HOME_BUTTON_MAPPED', str(HOME_KEY_CODE)):
                d2.onAction(Act(xbmcgui.ACTION_FIRST_PAGE, HOME_KEY_CODE))
            d2.doClose.assert_called_once()
            d1.doClose.assert_called_once()
            self.assertTrue(settings.SettingsPickerDialog._goHomeState[0])
        finally:
            settings.SettingsPickerDialog._open[:] = old_open
            settings.SettingsPickerDialog._goHomeState[0] = False

    def test_home_do_user_option_settings_goes_home_when_settings_requested_home(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win._applyTheme = False
        win._closing = False
        win._redrawRowStyleOnReinit = False
        win.setFocusId = mock.Mock()
        win.goHome = mock.Mock()
        win.applyPendingReload = mock.Mock(return_value=False)
        with mock.patch.object(settings, 'openWindow', return_value='HOME'):
            win.doUserOption(force_option='settings')
        win.goHome.assert_called_once_with(with_root=True)
        win.applyPendingReload.assert_not_called()

    def test_sidebar_user_menu_goes_home_when_settings_requested_home(self):
        screen = windowutils.SidebarMixin()
        screen.goHomeRoot = mock.Mock()
        fake_home = SimpleNamespace(pickUserOption=mock.Mock(return_value='settings'), _applyTheme=False)
        with mock.patch.object(windowutils, 'HOME', fake_home), \
                mock.patch.object(settings, 'openWindow', return_value='HOME'):
            screen.showSidebarUserMenu()
        screen.goHomeRoot.assert_called_once_with()

    def test_schnorchel_dialog_ignores_mouse_move(self):
        dlg = settings.SchnorchelDialog.__new__(settings.SchnorchelDialog)
        dlg.key = 'sentinel'
        dlg.close = mock.Mock()
        dlg.onAction(Act(xbmcgui.ACTION_MOUSE_MOVE, 0))
        dlg.close.assert_not_called()
        self.assertEqual(dlg.key, 'sentinel')

    def test_edit_string_clears_setting_when_value_setter_returns_minus_one(self):
        setting = mock.Mock()
        setting.value_setter.return_value = -1

        pickers = settings.SettingsPickers.__new__(settings.SettingsPickers)
        pickers.editString(setting)
        setting.set.assert_called_once_with(None)

        setting.reset_mock()
        setting.value_setter.return_value = -1
        win = settings.SettingsWindow.__new__(settings.SettingsWindow)
        mli = mock.Mock()
        win.editString(mli, setting)
        setting.set.assert_called_once_with(None)
        mli.setLabel2.assert_called_once()

    def test_edit_string_sets_code_from_action_key(self):
        ak = actions.ActionKey(HOME_KEY_CODE)
        setting = mock.Mock()
        setting.value_setter.return_value = ak

        pickers = settings.SettingsPickers.__new__(settings.SettingsPickers)
        pickers.editString(setting)
        setting.set.assert_called_once_with(HOME_KEY_CODE)
