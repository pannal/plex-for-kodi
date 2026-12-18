"""
Moving along a Home row (lib/windows/home.py, checkHubItem()): Back jumps to the row's first item; the focused item
sets the hero; reaching the end tile loads the next page into the row (infinite scroll, under every theme); and with
"Hubs round-robin" on, pressing on past either end wraps around - right past a fully loaded row's last item to its
first, left past the first to its last (loading the rest of the row first, when the server has more). Rows are real
ManagedControlLists over a stand-in for Kodi's list control.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402

from lib import backgroundthread, util  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase  # noqa: E402
from .home_fixture import NativeList, Value  # noqa: E402

LEFT, RIGHT, BACK = xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_NAV_BACK
ROW = 400


class NavigationTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.queued = []
        for target, name, value in (
            (backgroundthread.BGThreader, 'addTask', self.queued.append),
            (util.addonSettings, 'dynamicBackgrounds', False),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win.tasks, win._lastSelectedItem, win._anyItemAction = [], None, False
        win.hasHero = win.hasRail = False
        win.updateBackgroundFrom = mock.Mock()
        self.native = NativeList(ROW)
        win.getControl = lambda control_id: self.native

    def row(self, count, more=False, key='/hubs/sections/3/recentlyAdded'):
        hub = SimpleNamespace(more=Value('1' if more else ''), key=key, hubIdentifier='movie.recentlyadded')
        control = kodigui.ManagedControlList(self.win, ROW, 5, data_source=hub)
        items = [kodigui.ManagedListItem('Film {0}'.format(i), data_source='film-{0}'.format(i)) for i in range(count)]
        if more:
            items.append(self.win.createHubEndItem())
        control.addItems(items)
        self.win.hubControls = [control]
        return control

    def on(self, pos, action=None):
        self.native.selected = pos
        return self.win.checkHubItem(ROW, action)

    def extended(self):
        return [(task.hub, task.reselect_pos) for task in self.queued if isinstance(task, home.ExtendHubTask)]


class MovingTest(NavigationTestCase):
    def test_back_jumps_to_the_first_item_then_goes_on(self):
        self.row(4)

        jumped = self.on(2, BACK)
        at_first = self.on(0, BACK)

        self.assertEqual((jumped, at_first, self.native.selected), (None, True, 0))
        self.win.updateBackgroundFrom.assert_called_once_with('film-0')

    def test_art_and_page_prefetch_use_the_same_live_selection_once_per_action(self):
        self.win.hasHero = self.win.hasRail = True
        self.win._headerArt = object()
        self.win._prepareHeaderNeighbours = mock.Mock()
        self.win._prefetchVisibleHub = mock.Mock()
        control = self.row(4)
        with mock.patch.object(self.native, 'getSelectedPosition', wraps=self.native.getSelectedPosition) as read:
            self.on(2, RIGHT)
            self.on(1, RIGHT)
            self.assertEqual(read.call_count, 2)
        self.assertEqual(self.win.updateBackgroundFrom.call_args_list, [mock.call('film-2'), mock.call('film-1')])
        calls = [mock.call(control, 2), mock.call(control, 1)]
        self.assertEqual(self.win._prepareHeaderNeighbours.call_args_list, calls)
        self.assertEqual(self.win._prefetchVisibleHub.call_args_list, calls)

    def test_invalid_native_position_falls_back_to_last_item_or_empty(self):
        self.win.hasHero = True
        control = self.row(2)
        self.on(-1, RIGHT)
        control.reset()
        self.on(99, RIGHT)
        self.win.updateBackgroundFrom.assert_called_once_with('film-1')

    def test_the_focused_item_sets_the_hero(self):
        self.win.hasHero = True
        self.row(2, more=True)

        self.on(1, RIGHT)
        self.on(2, RIGHT)

        self.assertEqual(self.win.updateBackgroundFrom.call_args_list, [mock.call('film-1')])
        self.assertTrue(self.win._anyItemAction)


class LoadingMoreTest(NavigationTestCase):
    def test_the_end_tile_loads_the_next_page(self):
        control = self.row(3, more=True)

        self.on(3, RIGHT)

        self.assertEqual(self.extended(), [(control.dataSource, None)])
        self.assertEqual(control[3].getProperty('is.updating'), '1')

    def test_not_while_it_is_loading(self):
        control = self.row(3, more=True)
        control[3].setBoolProperty('is.updating', True)

        self.on(3, RIGHT)

        self.assertEqual(self.extended(), [])

    def test_under_the_modern2027_theme_it_loads_the_next_page_too(self):
        self.win.hasRail = True
        control = self.row(3, more=True)

        self.on(3, RIGHT)

        self.assertEqual(self.extended(), [(control.dataSource, None)])
        self.assertEqual(control[3].getProperty('is.updating'), '1')

    def test_a_row_the_server_lists_no_key_for_still_loads_more(self):
        self.win.hasRail = True
        control = self.row(3, more=True, key=None)

        self.on(3, RIGHT)

        self.assertEqual(self.extended(), [(control.dataSource, None)])


class WrapAroundTest(NavigationTestCase):
    def setUp(self):
        super().setUp()
        util.setSetting('hubs_round_robin', True)

    def test_right_past_the_last_item_wraps_to_the_first(self):
        self.row(4)

        self.on(3, RIGHT)
        arrived = self.native.selected
        self.on(3, RIGHT)

        self.assertEqual((arrived, self.native.selected, self.win._lastSelectedItem), (3, 0, (ROW, 0)))
        self.win.updateBackgroundFrom.assert_called_once_with('film-0')

    def test_a_replaced_tile_does_not_wrap_the_new_row(self):
        control = self.row(3)
        self.win.hasHero = True
        self.win._lastSelectedItem = (ROW, 2)
        replacement = kodigui.ManagedListItem('Replacement', data_source='new')
        self.win.updateBackgroundFrom.side_effect = lambda _: control.replaceItems([replacement])

        self.on(2, RIGHT)

        self.win.updateBackgroundFrom.assert_called_once_with('film-2')
        self.assertIs(control.items[0], replacement)

    def test_left_past_the_first_item_wraps_to_the_last(self):
        self.row(4)

        self.on(0, LEFT)
        self.on(0, LEFT)

        self.assertEqual((self.native.selected, self.win._lastSelectedItem), (3, (ROW, 3)))

    def test_left_past_the_first_loads_the_rest_of_the_row_first(self):
        control = self.row(4, more=True)

        self.on(0, LEFT)
        self.on(0, LEFT)

        self.assertEqual((self.extended(), self.native.selected), ([(control.dataSource, (None, -1))], 0))

    def test_a_row_with_more_to_load_doesnt_wrap_right(self):
        self.row(4, more=True)

        self.on(3, RIGHT)
        self.on(3, RIGHT)

        self.assertEqual(self.native.selected, 3)

    def test_off_no_wrapping(self):
        util.setSetting('hubs_round_robin', False)
        self.row(4)

        for _ in range(2):
            self.on(3, RIGHT)

        self.assertEqual(self.native.selected, 3)
