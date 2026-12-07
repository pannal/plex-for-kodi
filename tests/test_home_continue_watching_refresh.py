"""
Continue Watching after playback (lib/windows/home.py, onReInit()): a playback session marks Home's on-deck rows dirty
(updateOnDeckHubs()), and when Home is shown again its rows are reloaded, so the title just played appears in Continue
Watching - whether Home comes back by Back or from the sidebar's Home entry (go_root).
"""

import threading
from types import SimpleNamespace
from unittest import mock

from lib import backgroundthread
from lib.windows import home

from .home_fixture import HOME, Hub, RowsTestCase, film, rows


class ReloadingHub(Hub):
    """A row the server lists anew on reload: the title just played first."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.server_items = list(self.items)
        # a real row's server, which the Home rail compares on a refresh (HomeWindow._sameRefreshHub())
        self.server = HOME.server

    def reload(self, limit=None, **kwargs):
        self.items = list(self.server_items)


class Sections(list):
    def setSelectedItemByPos(self, pos):
        pass


class ContinueWatchingAfterPlaybackTest(RowsTestCase):
    def setUp(self):
        super().setUp()
        for target, name, value in (
            (backgroundthread.BGThreader, 'addTasks', self.queued.extend),
            (home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)),
            (home.panel_colors, 'warm', lambda items: None),
            (home.panel_colors, 'warmLater', lambda items: None),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        home.plexapp.SERVERMANAGER.selectedServer.DEFER_HUBS = False
        win = self.win
        win._shuttingDown = win._closing = False
        win.sectionList = Sections(win.sectionList)
        win._ignoreReInit, win._goRootHoldUntil, win._applyTheme, win._reloadOnReinit = False, 0, None, False
        win.go_root, win._odHubsDirty, win.lastHubs = False, False, None
        win.setFocusId = mock.Mock()
        win._sectionChangeLock = threading.Lock()
        self.continueWatching = ReloadingHub('continueWatching', 'Continue Watching', [film(1), film(2)])
        win.sectionHubs[None] = rows(self.continueWatching)
        win.showHubs(home.home_section)

    def play_then_come_back(self, from_sidebar):
        self.continueWatching.server_items = [film(9), film(1), film(2)]
        self.win.updateOnDeckHubs()
        self.win.hasRail = from_sidebar
        self.win.go_root = from_sidebar
        self.win.onReInit()
        for task in [task for task in self.queued if isinstance(task, home.UpdateHubTask)]:
            task.run()

    def test_back_on_home_it_shows_the_title_just_played(self):
        self.play_then_come_back(from_sidebar=False)

        self.assertEqual(self.labels(0), ['Film 9', 'Film 1', 'Film 2'])

    def test_back_on_home_from_the_sidebar_too(self):
        self.play_then_come_back(from_sidebar=True)

        self.assertEqual(self.labels(0), ['Film 9', 'Film 1', 'Film 2'])
