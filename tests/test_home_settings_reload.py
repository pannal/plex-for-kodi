"""
A setting that changes what Home shows (path mapping indicators, the Continue Watching mode, ...) marks Home dirty
(HomeWindow.setDirty()), and Home reloads once it's shown again (onReInit()). The Modern (2027) theme's Settings are
dialogs over Home, so Home stays active and Kodi never calls onReInit() after them: Home reloads as they close instead.
A change made from another screen's Settings reloads Home when it's shown again, by Back or by the sidebar's Home entry.
The Continue Watching mode (combined or separate rows) and Linear hubs work the same way: Home keeps its rows while
Settings is open.
"""

import threading
import time
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import backgroundthread  # noqa: E402
from lib.windows import busy, home, kodigui, settings  # noqa: E402
from lib.windows.mixins import watchlist as watchlist_mixin  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from .home_fixture import FILMS, HOME, NativeList, RowsTestCase, film, rows  # noqa: E402
from .home_fixture import Hub as Row  # noqa: E402


class HomeSettingsReloadTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win._applyTheme = None
        win._closing = win._shuttingDown = win._ignoreReInit = False
        win._goRootHoldUntil = 0
        win._reloadOnReinit = win._recheckPD = False
        win._sidebarReturnSection = None
        win.lastFocusID = None
        win.go_root = False
        win.setFocusId = mock.Mock()
        win.cacheSpoilerSettings = mock.Mock()
        win.serverRefresh = mock.Mock(return_value=True)
        win._refreshDirtyOnDeckHubs = mock.Mock()
        patcher = mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False))
        patcher.start()
        self.addCleanup(patcher.stop)

    def openSettings(self, changes_home):
        with mock.patch.object(settings, 'openWindow', side_effect=changes_home and self.win.setDirty or None):
            self.win.doUserOption(force_option='settings')

    def test_modern_reloads_home_as_its_settings_close(self):
        self.openSettings(changes_home=True)

        self.win.serverRefresh.assert_called_once_with()
        self.assertFalse(self.win._reloadOnReinit)

    def test_nothing_changed_nothing_reloads(self):
        self.openSettings(changes_home=False)

        self.win.serverRefresh.assert_not_called()

    def test_pm4ks_themes_reload_when_home_is_shown_again(self):
        self.win.hasRail = False

        self.openSettings(changes_home=True)
        reloaded_at_once = self.win.serverRefresh.called
        self.win.onReInit()

        self.assertFalse(reloaded_at_once)
        self.win.serverRefresh.assert_called_once_with()

    def test_another_screens_change_reloads_home_from_the_sidebars_home_entry(self):
        win = self.win
        win.setDirty()  # Settings opened over another screen (windowutils.SidebarMixin.showSidebarUserMenu())
        win.go_root = True
        win.lastHubs = home.home_section.key
        for name in ('setHubFocus', 'cancelSectionChange', 'previewHomeFromSidebar'):
            setattr(win, name, mock.Mock())
        win.sectionList = mock.Mock()

        win.onReInit()

        win.serverRefresh.assert_called_once_with()
        self.assertFalse(win._reloadOnReinit)

    def test_go_root_reload_skips_preview_and_hub_switch_on_rail(self):
        win = self.win
        win.hasRail = True
        win.setDirty()
        win.go_root = True
        win.lastSection = FILMS
        win.lastHubs = FILMS.key
        for name in ('setHubFocus', 'cancelSectionChange', 'previewHomeFromSidebar', 'showHubs'):
            setattr(win, name, mock.Mock())
        win.sectionList = mock.Mock()
        before = time.time()

        win.onReInit()

        win.previewHomeFromSidebar.assert_not_called()
        win.showHubs.assert_not_called()
        win.serverRefresh.assert_called_once_with()
        self.assertFalse(win._reloadOnReinit)
        self.assertFalse(win.go_root)
        self.assertEqual(win.lastFocusID, win.SECTION_LIST_ID)
        self.assertIs(win.lastSection, home.home_section)
        self.assertEqual(win.lastHubs, home.home_section.key)
        win.sectionList.setSelectedItemByPos.assert_called_once_with(0)
        win.setFocusId.assert_called_with(win.SECTION_LIST_ID)
        self.assertGreater(win._goRootHoldUntil, before)

    def test_go_root_reload_skips_hub_switch_without_rail(self):
        win = self.win
        win.hasRail = False
        win.setDirty()
        win.go_root = True
        win.lastSection = FILMS
        win.lastHubs = FILMS.key
        for name in ('setHubFocus', 'cancelSectionChange', 'showHubs'):
            setattr(win, name, mock.Mock())
        win.sectionList = mock.Mock()
        before = time.time()

        win.onReInit()

        win.showHubs.assert_not_called()
        win.serverRefresh.assert_called_once_with()
        self.assertFalse(win._reloadOnReinit)
        self.assertFalse(win.go_root)
        self.assertEqual(win.lastFocusID, win.SECTION_LIST_ID)
        self.assertIs(win.lastSection, home.home_section)
        self.assertEqual(win.lastHubs, home.home_section.key)
        win.sectionList.setSelectedItemByPos.assert_called_once_with(0)
        win.setFocusId.assert_called_with(win.SECTION_LIST_ID)
        self.assertGreater(win._goRootHoldUntil, before)

    def test_go_root_reload_clears_dirty_on_deck_flag_for_next_reinit(self):
        win = self.win
        del win._refreshDirtyOnDeckHubs  # use real HomeWindow._refreshDirtyOnDeckHubs
        win._updateOnDeckHubs = mock.Mock()
        win.sectionHubs = {}
        win.lastSection = home.home_section
        win.lastHubs = home.home_section.key
        win.setDirty()
        win._odHubsDirty = True
        win.go_root = True
        for name in ('setHubFocus', 'cancelSectionChange', 'previewHomeFromSidebar'):
            setattr(win, name, mock.Mock())
        win.sectionList = mock.Mock()

        win.onReInit()

        win.serverRefresh.assert_called_once_with()
        self.assertFalse(win._odHubsDirty)
        win._updateOnDeckHubs.assert_not_called()

        # Next return to Home without playback must not run a stale on-deck refresh
        win._goRootHoldUntil = 0
        win.onReInit()
        win._updateOnDeckHubs.assert_not_called()

    def test_normal_reinit_reload_clears_dirty_on_deck_flag(self):
        win = self.win
        del win._refreshDirtyOnDeckHubs  # use real HomeWindow._refreshDirtyOnDeckHubs
        win._updateOnDeckHubs = mock.Mock()
        win.sectionHubs = {}
        win.lastSection = home.home_section
        win.setDirty()
        win._odHubsDirty = True

        win.onReInit()

        win.serverRefresh.assert_called_once_with()
        self.assertFalse(win._odHubsDirty)
        win._updateOnDeckHubs.assert_not_called()

    def test_normal_reinit_reload_does_not_switch_hubs_when_section_list_focused(self):
        win = self.win
        win.setDirty()
        win.lastFocusID = win.SECTION_LIST_ID
        win.lastSection = FILMS
        win.lastHubs = None
        win.showHubs = mock.Mock()

        win.onReInit()

        win.serverRefresh.assert_called_once_with(section=FILMS)
        win.showHubs.assert_not_called()

    def test_modern_settings_preserves_library_section_on_reload(self):
        self.win.lastSection = FILMS

        self.openSettings(changes_home=True)

        self.win.serverRefresh.assert_called_once_with(section=FILMS)
        self.assertFalse(self.win._reloadOnReinit)

    def test_pm4ks_themes_preserve_library_section_on_reinit(self):
        self.win.hasRail = False
        self.win.lastSection = FILMS

        self.openSettings(changes_home=True)
        reloaded_at_once = self.win.serverRefresh.called
        self.win.onReInit()

        self.assertFalse(reloaded_at_once)
        self.win.serverRefresh.assert_called_once_with(section=FILMS)

    def test_sidebar_return_section_with_pending_reload_targets_destination_once(self):
        win = self.win
        del win._refreshDirtyOnDeckHubs  # use real HomeWindow._refreshDirtyOnDeckHubs
        win._updateOnDeckHubs = mock.Mock()
        win.selectRecommended = mock.Mock()
        win.sectionHubs = {}
        win.lastSection = home.home_section
        win.sectionList = [SimpleNamespace(dataSource=home.home_section), SimpleNamespace(dataSource=FILMS)]
        win._sidebarReturnSection = FILMS.key
        win.setDirty()
        win._odHubsDirty = True

        win.onReInit()

        win.serverRefresh.assert_called_once_with(section=FILMS)
        win.selectRecommended.assert_not_called()
        win._updateOnDeckHubs.assert_not_called()
        self.assertIsNone(win._sidebarReturnSection)
        self.assertFalse(win._reloadOnReinit)
        self.assertFalse(win._odHubsDirty)
        self.assertEqual(win.lastFocusID, win.SECTION_LIST_ID)
        win.setFocusId.assert_called_with(win.SECTION_LIST_ID)


class _RailSections(list):
    def setSelectedItemByPos(self, pos):
        self.selected = pos


class ContinueWatchingModeTest(RowsTestCase):
    def setUp(self):
        super().setUp()
        win = self.win
        win.hasRail = True
        win._applyTheme = None
        win._closing = False
        win._reloadOnReinit = win._recheckPD = False
        win.setFocusId = mock.Mock()
        win.serverRefresh = mock.Mock(return_value=True)
        # the rail's entries, which mark the section Home shows (HomeWindow.markActiveSection())
        win.sectionList = [
            SimpleNamespace(dataSource=s.dataSource, setBoolProperty=mock.Mock()) for s in win.sectionList
        ]
        win.sectionHubs[None] = rows(Row('continueWatching', 'Continue Watching', [film(1), film(2)]))
        win.showHubs(HOME)

    def change_under_settings(self, change):
        """Settings (the Modern (2027) theme's dialogs over Home) changes a setting; what Home shows meanwhile."""
        shown_under_settings = []

        def toggle_the_setting():
            change()
            shown_under_settings.extend(self.labels(0))

        with mock.patch.object(settings, 'openWindow', side_effect=toggle_the_setting), mock.patch.object(
            home.util, 'ERROR'
        ) as error:
            self.win.doUserOption(force_option='settings')
        error.assert_not_called()
        return shown_under_settings

    def test_continue_watching_mode_keeps_homes_rows_under_settings_then_reloads(self):
        shown = self.change_under_settings(self.win.onContinueWatchingModeChanged)

        self.assertEqual(shown, ['Film 1', 'Film 2'])
        self.win.serverRefresh.assert_called_once_with()

    def test_linear_hubs_keeps_homes_rows_under_settings_then_reloads(self):
        shown = self.change_under_settings(self.win.onLinearHubsChanged)

        self.assertEqual(shown, ['Film 1', 'Film 2'])
        self.win.serverRefresh.assert_called_once_with()

    def test_go_root_after_continue_watching_change_does_not_clear_rows_or_fetch_before_refresh(self):
        win = self.win
        win.sectionHubs[FILMS.key] = rows(
            Row('movie.recentlyadded', 'Recent', [film(1), film(2)]), identifier=FILMS.key
        )
        win.lastSection = FILMS
        win.showHubs(FILMS)
        win.onContinueWatchingModeChanged()
        win._shuttingDown = win._ignoreReInit = False
        win._goRootHoldUntil = 0
        win._odHubsDirty = False
        win.go_root = True
        win.setHubFocus = mock.Mock()
        win.cancelSectionChange = mock.Mock()
        win._hideHero = mock.Mock()
        win.sectionList = _RailSections(win.sectionList)
        labels_before_refresh = []
        fetches_before_refresh = []

        def record_state():
            labels_before_refresh.extend(self.labels(0))
            fetches_before_refresh.extend(self.fetches())
            return True

        win.serverRefresh = mock.Mock(side_effect=record_state)
        home.plexapp.SERVERMANAGER.selectedServer.DEFER_HUBS = True
        with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)):
            win.onReInit()

        self.assertEqual(labels_before_refresh, ['Film 1', 'Film 2'])
        self.assertEqual(fetches_before_refresh, [])
        win.serverRefresh.assert_called_once_with()


def _library_section(key, title, kind='movie', defer_hubs=False):
    return SimpleNamespace(
        key=key,
        title=title,
        type=kind,
        TYPE=kind,
        isMapped=False,
        mappedPaths=[],
        mappingBroken=False,
        server=SimpleNamespace(DEFER_HUBS=defer_hubs, name='Server'),
    )


class ServerRefreshSectionPreservationTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.queued = []
        self.movies = _library_section('1', 'Movies', 'movie')
        self.shows = _library_section('2', 'TV Shows', 'show')
        self.server_sections = [self.movies, self.shows]
        self.server = SimpleNamespace(
            DEFER_HUBS=False,
            uuid='server-uuid',
            name='Server',
            hasHubs=lambda: True,
            playlists=lambda: [],
            library=SimpleNamespace(sections=lambda: list(self.server_sections)),
        )
        fake_busy = SimpleNamespace(create=lambda show=False: SimpleNamespace(show=lambda: None, doClose=lambda: None))
        for target, name, value in (
            (home.plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=self.server, serversByUuid={})),
            (home.plexapp, 'ACCOUNT', SimpleNamespace(ID='1', isOffline=False)),
            (backgroundthread.BGThreader, 'reset', mock.Mock()),
            (backgroundthread.BGThreader, 'addTasks', self.queued.extend),
            (backgroundthread.BGThreader, 'addTask', self.queued.append),
            (busy, 'BusyWindow', fake_busy),
            (home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)),
            (home, 'pmm', SimpleNamespace(mapping=None)),
            (watchlist_mixin, 'watchlistServer', lambda: None),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.getProperty = lambda key: win.props.get(key, '')
        self.section_native = NativeList(win.SECTION_LIST_ID)
        win.getControl = lambda cid: self.section_native
        win.sectionList = kodigui.ManagedControlList(win, win.SECTION_LIST_ID, 7)
        win.lock = threading.RLock()
        win._sectionChangeLock = threading.Lock()
        win.tasks = []
        win.sectionHubs = {}
        win.librarySettings = {}
        win.hubSettings = {}
        win.allSections = {}
        win.availableHubs = {}
        win.anyLibraryHidden = False
        win.wantedSections = None
        win.hasRail = True
        win.hasHero = False
        win._focusHomeOnLoad = False
        win._watchlistTask = None
        win.sidebarRevision = 0
        win.bottomItem = 0
        win._closing = win._shuttingDown = win._ignoreReInit = False
        win._applyTheme = None
        win._goRootHoldUntil = 0
        win._reloadOnReinit = win._recheckPD = win._odHubsDirty = False
        win._sidebarReturnSection = None
        win.go_root = False
        win.lastFocusID = None
        win.lastSection = home.home_section
        win.lastHubs = None
        win.displayServerAndUser = mock.Mock()
        win.loadLibrarySettings = mock.Mock()
        win.loadHubSettings = mock.Mock()
        win.setFocusId = mock.Mock()
        win.showHubs = mock.Mock()

    def test_reload_preserves_visible_library_section(self):
        old_movies = _library_section('1', 'Movies', 'movie')
        self.win.lastSection = old_movies
        self.win._reloadOnReinit = True

        self.assertTrue(self.win.applyPendingReload())

        self.assertIs(self.win.lastSection, self.movies)
        self.assertEqual(self.section_native.selected, 1)
        self.assertIs(self.win.sectionList[1].dataSource, self.movies)

    def test_server_refresh_falls_back_to_home_when_section_is_hidden(self):
        self.win.librarySettings = {'1': {'show': False}}
        self.win.lastSection = self.movies
        self.win.lastFocusID = self.win.TAB_LIST_ID

        self.assertTrue(self.win.serverRefresh(section=self.movies))

        self.assertIs(self.win.lastSection, home.home_section)
        self.assertEqual(self.section_native.selected, 0)
        self.assertEqual(self.win.lastFocusID, self.win.SECTION_LIST_ID)

    def test_reload_falls_back_to_home_when_current_section_was_hidden(self):
        self.win.librarySettings = {'1': {'show': False}}
        self.win.lastSection = self.movies
        self.win.lastFocusID = self.win.TAB_LIST_ID
        self.win._reloadOnReinit = True

        self.assertTrue(self.win.applyPendingReload())

        self.assertIs(self.win.lastSection, home.home_section)
        self.assertEqual(self.section_native.selected, 0)
        self.assertEqual(self.win.lastFocusID, self.win.SECTION_LIST_ID)

    def test_reload_preserves_deferred_watchlist_section_and_fetches_its_hubs(self):
        old_watchlist = _library_section(home.WATCHLIST_KEY, 'Watchlist', 'watchlist', defer_hubs=True)
        fresh_watchlist = _library_section(home.WATCHLIST_KEY, 'Watchlist', 'watchlist', defer_hubs=True)
        self.win.lastSection = old_watchlist
        self.win._reloadOnReinit = True

        with mock.patch.object(watchlist_mixin, 'watchlistServer', return_value=SimpleNamespace()), mock.patch.object(
            home, 'loadWatchlistSection', return_value=fresh_watchlist
        ):
            self.assertTrue(self.win.applyPendingReload())

        self.assertIs(self.win.lastSection, fresh_watchlist)
        self.win.showHubs.assert_called_once_with(fresh_watchlist)

    def test_reload_falls_back_to_home_when_watchlist_was_disabled(self):
        old_watchlist = _library_section(home.WATCHLIST_KEY, 'Watchlist', 'watchlist', defer_hubs=True)
        self.win.lastSection = old_watchlist
        self.win._reloadOnReinit = True

        self.assertTrue(self.win.applyPendingReload())

        self.assertIs(self.win.lastSection, home.home_section)
        self.assertEqual(self.section_native.selected, 0)

    def test_sidebar_return_to_hidden_section_with_pending_reload_falls_back_to_home(self):
        self.win.sectionList.addItems(
            [
                home.home_section.createListItem(True),
                kodigui.ManagedListItem('Movies', data_source=self.movies),
                kodigui.ManagedListItem('TV Shows', data_source=self.shows),
            ]
        )
        self.win.lastSection = self.shows
        self.win.librarySettings = {'1': {'show': False}}
        self.win._sidebarReturnSection = '1'
        self.win._reloadOnReinit = True

        self.win.onReInit()

        self.assertIs(self.win.lastSection, home.home_section)
        self.assertEqual(self.section_native.selected, 0)
        self.assertIsNone(self.win._sidebarReturnSection)
        self.assertFalse(self.win._reloadOnReinit)
        self.assertEqual(self.win.lastFocusID, self.win.SECTION_LIST_ID)
