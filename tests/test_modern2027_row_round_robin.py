"""
Round-robin in the rows of the Modern (2027) theme's other screens (a movie's, a show's, a season's, a person's): with
"Other hubs round-robin" on (hubs_round_robin_other), Left on a row's first item wraps to its end and Right on its last
item to its start, as PM4K's own themes always do; off, Left opens the sidebar. Home publishes the setting as the global
property script.plex.wrap.rows, which the rows' navigation reads.

The rows wrap the way PM4K's do: Kodi wraps the rows that hold every item, and the episodes row, which pages, wraps in
Python (ContinuousEpisodesPaginator.wrap()) to the season's real first or last episode. Rows that page and never wrapped
in PM4K (Related, a collection's) are left as they are.
"""

import copy
import re
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib.kodi_util import GLOBAL_PROP_PREFIX  # noqa: E402
from tests.base import KodiTestCase, make_engine  # noqa: E402

# the running add-on's own name for it (TemplateEngine.compile() renames script.plex. properties)
WRAP = 'Window(10000).Property({}.wrap.rows)'.format(GLOBAL_PROP_PREFIX)
# the rows PM4K's themes wrap (no onleft/onright of their own), by window
WRAPPED = {
    'pre_play': ('400', '401', '402'),
    'episodes': ('402', '403'),
    'seasons': ('400', '401', '402'),
    'person': ('400',),
}
# rows that page and never wrapped in PM4K
UNWRAPPED = {'pre_play': ('403',), 'episodes': ('404',), 'seasons': ('403',)}


def holds(condition, labels):
    if condition is None:
        return True
    match = re.match(r'^(!?)String\.IsEmpty\((.+)\)$', condition.strip())
    if not match:
        raise AssertionError('condition this test cannot read: {}'.format(condition))
    empty = not labels.get(match.group(2), '')
    return empty != bool(match.group(1))


def move(control, direction, labels):
    """Kodi's move off a horizontal row's edge item (CGUIBaseContainer::OnLeft()/OnRight(), CGUIWindow::OnMove()):
    'wrap' when no action holds or one moves to the row itself, else the first control id that holds, else 'stay'."""
    held = [(a.text or '').strip() for a in control.findall('on' + direction) if holds(a.get('condition'), labels)]
    target = next((text for text in held if text.isdigit()), None)
    if not held or target == control.get('id'):
        return 'wrap'
    return target or 'stay'


class RowsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-round-robin-'))
        data = prepare_template_data('modern-2027', copy.deepcopy(TEMPLATE_CONTEXTS))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
        cls.windows = {
            name: ET.fromstring(engine.compile('script-plex-{}.xml.tpl'.format(name), data))
            for name in ('pre_play', 'episodes', 'seasons', 'person')
        }

    def row(self, window, control_id):
        return self.windows[window].find(".//control[@id='{}']".format(control_id))

    def edges(self, window, control_id, wrap):
        labels = {WRAP: '1' if wrap else ''}
        row = self.row(window, control_id)
        return move(row, 'left', labels), move(row, 'right', labels)

    def test_with_the_setting_on_the_rows_wrap_both_ways(self):
        for window, rows in WRAPPED.items():
            for control_id in rows:
                with self.subTest(window=window, row=control_id):
                    self.assertEqual(self.edges(window, control_id, wrap=True), ('wrap', 'wrap'))

    def test_with_it_off_left_opens_the_sidebar(self):
        for window, rows in WRAPPED.items():
            for control_id in rows:
                with self.subTest(window=window, row=control_id):
                    self.assertEqual(self.edges(window, control_id, wrap=False), ('9000', 'stay'))

    def test_the_episodes_row_holds_still_for_its_own_wrap(self):
        # PM4K's episodes row does the same (onleft noop): Kodi would only wrap to the last episode it holds
        for control_id in ('500', '400'):  # the row and the group around it
            with self.subTest(control=control_id):
                self.assertEqual(self.edges('episodes', control_id, wrap=True), ('stay', 'stay'))
                self.assertEqual(self.edges('episodes', control_id, wrap=False), ('9000', 'stay'))

    def test_rows_that_page_keep_their_sidebar(self):
        for window, rows in UNWRAPPED.items():
            for control_id in rows:
                for wrap in (True, False):
                    with self.subTest(window=window, row=control_id, wrap=wrap):
                        self.assertEqual(self.edges(window, control_id, wrap)[0], '9000')


class SettingTest(KodiTestCase):
    def test_it_sits_after_homes_own_and_is_off(self):
        from lib.windows import settings

        ids = [s.ID for s in settings.Settings()['ui'][1] if s]
        self.assertEqual(ids[ids.index('hubs_round_robin') + 1], 'hubs_round_robin_other')
        setting = next(s for s in settings.Settings()['ui'][1] if s and s.ID == 'hubs_round_robin_other')
        self.assertIs(setting.default, False)

    def test_home_publishes_it_for_the_other_screens(self):
        from lib import util
        from lib.windows import home
        from plexnet import plexapp
        from plexnet.signalsmixin import SignalsMixin

        class Monitor(SignalsMixin):
            # Kodi is closing: the player's monitor thread, which reads it too, stops at once
            def abortRequested(self):
                return True

            def waitForAbort(self, timeout=None):
                return True

        app = SignalsMixin()
        # Home's signal sources, each a fresh one: hooking Home up leaves the real ones as they are
        for target, name, value in (
            (plexapp.util, 'APP', app),
            (plexapp, 'SERVERMANAGER', SignalsMixin()),
            (home.player, 'PLAYER', SignalsMixin()),
            (util, 'MONITOR', Monitor()),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.setBoolProperty = mock.Mock()
        win.hookSignals()
        for enabled, published in ((True, '1'), (False, '')):
            with self.subTest(enabled=enabled):
                util.setSetting('hubs_round_robin_other', enabled)  # as Settings does: it stores, then signals
                app.trigger('change:hubs_round_robin_other', value=enabled)
                self.assertEqual(util.getGlobalProperty('wrap.rows'), published)


class EpisodesRowWrapTest(KodiTestCase):
    """The episodes row's own wrap, gated by hubs_round_robin_other on Modern (2027)."""

    def make_window(self, count=57, has_season_tabs=True, continuous=True):
        from lib.windows import episodes, kodigui

        from .test_modern2027_subview_pagination import RebindingList

        base = episodes.ContinuousEpisodesPaginator if continuous else episodes.EpisodesPaginator

        class Season(base):
            thumbFallback = None

            def createListItem(self, data):
                return kodigui.ManagedListItem(str(data.index), data_source=data)

            def prepareListItem(self, data, mli):
                pass

            def pageLoaded(self, cards):
                pass

        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.episode = None
        win.hasSeasonTabs = has_season_tabs
        win.initialized = True
        win.closing = False
        win.tasks = []
        win.manuallySelected = False
        win.postpone_simple = lambda fn, *args: fn(*args)
        win.setProgress = mock.Mock()
        win.fillRoles = mock.Mock()

        def fake_reload(items, **kwargs):
            # Real reloadItems() sync-loads the selected card and sets self.lastItem = cur_mli
            win.lastItem = win.episodeListControl.getSelectedItem()

        win.reloadItems = mock.Mock(side_effect=fake_reload)

        native = RebindingList()
        win.episodeListControl = kodigui.ManagedControlList(SimpleNamespace(getControl=lambda _: native), 400, 5)
        season = [SimpleNamespace(index=n + 1) for n in range(count)]
        pages = Season(win.episodeListControl, win, leaf_count=len(season))
        pages.getData = lambda offset, amount: season[offset : offset + amount]
        pages.paginate()
        if continuous:
            pages.prefetch()
        win.episodesPaginator = pages
        win.lastItem = win.episodeListControl.getSelectedItem()
        return win

    def press(self, win, action):
        win.checkForHeaderFocus(action)
        return win.episodeListControl.getSelectedItem().dataSource.index

    def test_left_on_the_first_episode_goes_to_the_seasons_last(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', True)
        for count in (5, 57):
            with self.subTest(count=count):
                win = self.make_window(count=count, has_season_tabs=True)
                self.assertEqual(win.episodeListControl.getSelectedItem().dataSource.index, 1)
                self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_LEFT), count)
                self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_RIGHT), 1)

    def test_modern2027_right_on_last_episode_stops_when_setting_is_off(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', False)
        for count, continuous in ((5, True), (57, True), (5, False)):
            with self.subTest(count=count, continuous=continuous):
                win = self.make_window(count=count, has_season_tabs=True, continuous=continuous)
                if count > win.episodesPaginator.pageSize:
                    # move to the final page and select the last episode
                    offset = count - win.episodesPaginator.pageSize
                    win.episodesPaginator.offset = offset
                    win.episodesPaginator.populate(
                        win.episodesPaginator.getData(offset, win.episodesPaginator.pageSize)
                    )
                win.episodeListControl.selectItem(len(win.episodeListControl.items) - 1)
                win.lastItem = win.episodeListControl.getSelectedItem()
                self.assertEqual(win.lastItem.dataSource.index, count)
                self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_RIGHT), count)

    def test_modern2027_left_on_first_episode_stops_when_setting_is_off(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', False)
        win = self.make_window(count=57, has_season_tabs=True)
        self.assertEqual(win.episodeListControl.getSelectedItem().dataSource.index, 1)
        self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_LEFT), 1)

    def test_non_modern2027_themes_still_wrap_when_setting_is_off(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', False)
        win = self.make_window(count=5, has_season_tabs=False, continuous=False)
        win.episodeListControl.selectItem(4)
        win.lastItem = win.episodeListControl.getSelectedItem()
        self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_RIGHT), 1)
        self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_LEFT), 5)

    def test_cross_page_wrap_refreshes_progress_and_roles(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', True)
        win = self.make_window(count=57, has_season_tabs=True)
        order = []

        def record_reload(items, **kwargs):
            selected = win.episodeListControl.getSelectedItem()
            win.lastItem = selected
            order.append(('reload', selected.dataSource.index))

        win.reloadItems = mock.Mock(side_effect=record_reload)
        win.setProgress = mock.Mock(side_effect=lambda mli: order.append(('progress', mli.dataSource.index)))
        win.fillRoles = mock.Mock(
            side_effect=lambda: order.append(('roles', win.episodeListControl.getSelectedItem().dataSource.index))
        )

        self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_LEFT), 57)
        self.assertEqual(order, [('reload', 57), ('progress', 57), ('roles', 57)])

        order.clear()
        self.assertEqual(self.press(win, episodes.xbmcgui.ACTION_MOVE_RIGHT), 1)
        self.assertEqual(order, [('reload', 1), ('progress', 1), ('roles', 1)])

    def test_cross_page_wrap_skips_progress_and_roles_if_reload_closes_window(self):
        from lib import util
        from lib.windows import episodes

        util.setSetting('hubs_round_robin_other', True)
        win = self.make_window(count=57, has_season_tabs=True)

        def close_on_reload(items, **kwargs):
            win.closing = True

        win.reloadItems = mock.Mock(side_effect=close_on_reload)
        win.checkForHeaderFocus(episodes.xbmcgui.ACTION_MOVE_LEFT)
        win.setProgress.assert_not_called()
        win.fillRoles.assert_not_called()
