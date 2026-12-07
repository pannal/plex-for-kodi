"""
Home's keys (lib/windows/home.py, onAction()): what each key does where focus is - on a row (move, Play, the watched
toggle, the options menu), on the section list (its menu, or moving a section), on the server and user buttons (the
picker, a quick switch back to the previous server or user), across the header row without the Modern (2027) theme's rail, and
Back: back to Home from a library, then the exit question - stay, minimize to Kodi's home or exit/quit. Input is
ignored while Home is busy or shutting down, and one action can be swallowed on purpose.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402
from plexnet import plexapp  # noqa: E402
from plexnet import util as pnUtil  # noqa: E402

from lib import providers, util  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase  # noqa: E402

ROW = 401
W = home.HomeWindow


class Act(int):
    def __new__(cls, value, button=0):
        act = int.__new__(cls, value)
        act.button = button
        return act

    def getId(self):
        return int(self)

    def getButtonCode(self):
        return self.button


SELECT, MENU, PLAY = Act(xbmcgui.ACTION_SELECT_ITEM), Act(xbmcgui.ACTION_CONTEXT_MENU), Act(xbmcgui.ACTION_PLAYER_PLAY)
BACK, RIGHT, LEFT = Act(xbmcgui.ACTION_NAV_BACK), Act(xbmcgui.ACTION_MOVE_RIGHT), Act(xbmcgui.ACTION_MOVE_LEFT)
CLICK, WATCHED = Act(xbmcgui.ACTION_MOUSE_LEFT_CLICK), Act(xbmcgui.ACTION_NONE, 61527)

ROUTED = (
    'sectionMenu',
    'serverRefresh',
    'checkSectionItem',
    'sectionMover',
    'showServers',
    'selectServer',
    'showUserMenu',
    'doUserOption',
    'checkHubItem',
    'toggleWatched',
    'hubItemClicked',
    'hubMenu',
    'goHome',
    'confirmExit',
    'storeLastBG',
    'doClose',
    'unhookSignals',
    'setHubFocus',
    'setFocusId',
)


class KeysTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.passed = []
        for target, name, value in (
            (kodigui.BaseWindow, 'onAction', lambda win, action: self.passed.append(action)),
            (providers, 'active', lambda: SimpleNamespace(id=providers.PLEX)),
            (home.background, 'setShutdown', mock.Mock()),
            (plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=SimpleNamespace(uuid='current'))),
            (plexapp, 'ACCOUNT', SimpleNamespace(ID='1', getHomeUser=mock.Mock())),
            (pnUtil, 'ACCOUNT', SimpleNamespace(ID='1')),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = self.win = W.__new__(W)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win._ignoreInput = win._shuttingDown = win._skipNextAction = win._checkingForExit = False
        win._goRootHoldUntil, win.lastFocusID, win.lastNonOptionsFocusID = 0, ROW, None
        win.movingSection, win.changingServer, win.hasRail, win.closeOption = None, False, False, None
        win.sectionList = SimpleNamespace(control=SimpleNamespace(getSelectedPosition=lambda: 0))
        for name in ROUTED:
            setattr(win, name, mock.Mock(return_value=None))
        win.checkHubItem.return_value = True
        self.focus = ROW
        win.getFocusId = lambda: self.focus

    def press(self, action, focus=None):
        if focus is not None:
            self.focus = focus
        self.win.onAction(action)

    def called(self):
        return {name: getattr(self.win, name).call_args for name in ROUTED if getattr(self.win, name).called}


class RowTest(KeysTestCase):
    def test_moving_along_a_row(self):
        self.press(RIGHT)
        self.win.checkHubItem.return_value = None
        self.press(LEFT)

        self.assertEqual(
            self.win.checkHubItem.call_args_list, [mock.call(ROW, action=RIGHT), mock.call(ROW, action=LEFT)]
        )
        self.assertEqual(self.passed, [RIGHT])

    def test_play_watched_and_the_menu(self):
        for action, expected in (
            (PLAY, {'hubItemClicked': mock.call(ROW, auto_play=True)}),
            (WATCHED, {'toggleWatched': mock.call(ROW)}),
            (MENU, {'hubMenu': mock.call(ROW)}),
        ):
            with self.subTest(action=action):
                for name in ROUTED:
                    getattr(self.win, name).reset_mock()

                self.press(action)

                self.assertEqual(self.called(), expected)
        self.assertEqual(self.passed, [])

    def test_a_menu_choice_that_names_a_section_goes_there(self):
        self.win.hubMenu.return_value = 'a section'

        self.press(MENU)

        self.win.serverRefresh.assert_called_once_with(section='a section')


class SectionListTest(KeysTestCase):
    def test_its_menu_holds_section_changes_while_open(self):
        held = []
        self.win.sectionMenu.side_effect = lambda: held.append(self.win.block_section_change) or 'films'

        self.press(MENU, W.SECTION_LIST_ID)

        self.assertEqual((held, self.win.block_section_change), ([True], False))
        self.win.serverRefresh.assert_called_once_with(section='films')

    def test_moving_a_section(self):
        self.win.movingSection = 'films'

        self.press(RIGHT, W.SECTION_LIST_ID)

        self.assertEqual(self.called(), {'sectionMover': mock.call('films', RIGHT)})

    def test_other_keys_check_the_section(self):
        self.press(RIGHT, W.SECTION_LIST_ID)

        self.win.checkSectionItem.assert_called_once_with(action=RIGHT)


class ButtonsTest(KeysTestCase):
    def test_the_server_button(self):
        self.press(SELECT, W.SERVER_BUTTON_ID)
        self.press(CLICK)

        self.assertEqual(self.win.showServers.call_args_list, [mock.call(), mock.call(mouse=True)])
        self.assertEqual(self.win.props['show.servers'], '1')

    def test_menu_on_it_switches_back_to_the_previous_server(self):
        for previous, switched in (('current', []), ('other', [mock.call('other')])):
            with self.subTest(previous=previous):
                self.win.selectServer.reset_mock()
                util.setSetting('previous_server.1', previous)

                self.press(MENU, W.SERVER_BUTTON_ID)

                self.assertEqual(self.win.selectServer.call_args_list, switched)

    def test_the_user_button(self):
        self.press(SELECT, W.USER_BUTTON_ID)
        self.press(CLICK)

        self.assertEqual(self.win.showUserMenu.call_args_list, [mock.call(), mock.call(mouse=True)])
        self.assertEqual(self.win.props['show.options'], '1')

    def test_menu_on_it_switches_back_to_the_previous_user(self):
        cases = [
            ('1', None, []),
            ('2', SimpleNamespace(id='2', isProtected=False), [mock.call(force_option={'fast_switch': '2'})]),
            ('3', SimpleNamespace(id='3', isProtected=True), [mock.call(force_option='switch')]),
            ('4', None, [mock.call(force_option='switch')]),
        ]
        for previous, user, options in cases:
            with self.subTest(previous=previous):
                self.win.doUserOption.reset_mock()
                plexapp.ACCOUNT.getHomeUser.return_value = user
                util.setSetting('previous_user', previous)

                self.press(MENU, W.USER_BUTTON_ID)

                self.assertEqual(self.win.doUserOption.call_args_list, options)

    def test_across_the_header_row(self):
        self.press(RIGHT, W.SERVER_BUTTON_ID)
        self.press(LEFT, W.USER_BUTTON_ID)
        self.press(RIGHT, W.PLAYER_STATUS_BUTTON_ID)
        self.win.hasRail = True
        self.press(RIGHT, W.SERVER_BUTTON_ID)

        self.assertEqual(
            self.win.setFocusId.call_args_list,
            [mock.call(W.USER_BUTTON_ID), mock.call(W.SERVER_BUTTON_ID), mock.call(W.SERVER_BUTTON_ID)],
        )

    def test_select_in_the_server_list_returns_to_its_button(self):
        self.press(SELECT, W.SERVER_LIST_ID)

        self.win.setFocusId.assert_called_once_with(W.SERVER_BUTTON_ID)


class BackTest(KeysTestCase):
    def answer(self, button, modifier=None):
        self.win.confirmExit.return_value = SimpleNamespace(button=button, modifier=modifier)
        self.press(BACK, W.SECTION_LIST_ID)

    def test_from_a_library_back_to_home(self):
        self.win.sectionList.control.getSelectedPosition = lambda: 2

        self.press(BACK, W.SECTION_LIST_ID)

        self.win.goHome.assert_called_once_with()
        self.win.confirmExit.assert_not_called()

    def test_staying(self):
        self.answer(2)

        self.assertEqual((self.win.doClose.called, ENV.builtins, self.win._checkingForExit), (False, [], False))

    def test_minimizing_to_kodis_home(self):
        util.setGlobalProperty('is_active', '1')

        self.answer(1)

        self.assertTrue(ENV.builtin_called('ActivateWindow(10000)'))
        self.assertEqual((util.getGlobalProperty('is_active'), self.win.doClose.called), ('', False))
        self.win.storeLastBG.assert_called_once_with()

    def test_exiting_or_quitting(self):
        for modifier, option, unhooked in ((None, 'exit', False), ('quit', 'quit', True)):
            with self.subTest(modifier=modifier):
                self.win._shuttingDown = False
                self.win.unhookSignals.reset_mock()

                self.answer(0, modifier)

                self.assertEqual((self.win.closeOption, self.win._shuttingDown), (option, True))
                self.assertEqual(self.win.unhookSignals.called, unhooked)
                self.win.doClose.assert_called_with()

    def test_no_question_when_back_never_exits(self):
        util.setSetting('disable_exit_on_back', True)

        self.press(BACK, W.SECTION_LIST_ID)

        self.win.confirmExit.assert_not_called()

    def test_while_switching_servers_back_is_ignored(self):
        self.win.changingServer = True

        self.press(BACK, W.SECTION_LIST_ID)

        self.assertEqual((self.win.confirmExit.called, self.win.doClose.called, self.passed), (False, False, []))


class IgnoredTest(KeysTestCase):
    def test_busy_or_shutting_down(self):
        for flag in ('_ignoreInput', '_shuttingDown'):
            with self.subTest(flag=flag):
                setattr(self.win, flag, True)

                self.press(PLAY)

                self.assertEqual((self.called(), self.passed), ({}, []))
                setattr(self.win, flag, False)

    def test_one_action_swallowed_on_purpose(self):
        self.win._skipNextAction = True

        self.press(PLAY)
        self.press(PLAY)

        self.assertEqual(self.win.hubItemClicked.call_count, 1)
