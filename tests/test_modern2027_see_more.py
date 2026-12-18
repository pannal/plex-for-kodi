"""
The Modern (2027) theme's "See more" grids (Plex Uno's, lib/windows/see_more.py): a Home row's See more pill opens the row's
every item in a grid of the row's own tile shape, with the grid's own caption lines (lib/windows/grid_labels.py). The
grid holds a placeholder per item at once and fetches them a chunk at a time around focus. PM4K's themes keep the row's
end tile loading more in place.
"""

import datetime
import threading
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.util import T  # noqa: E402
from lib.windows import grid_labels, home, see_more  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase  # noqa: E402


class Value(str):
    def asInt(self):
        return int(self or 0)

    def asFloat(self):
        return float(self or 0)


class Item(object):
    def __init__(self, TYPE, **data):
        self.TYPE = TYPE
        self.data = data
        for key, value in data.items():
            setattr(self, key, value)

    def get(self, key, default=None):
        value = self.data.get(key, default)
        return Value(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else value


class LabelsTest(KodiTestCase):
    def test_the_row_without_its_library(self):
        self.assertEqual(grid_labels.baseIdentifier(SimpleNamespace(hubIdentifier='movie.recentlyadded.22')),
                         'movie.recentlyadded')

    def test_last_played(self):
        today = datetime.date(2026, 11, 30)

        def stamp(days):
            noon = datetime.datetime.combine(today - datetime.timedelta(days=days), datetime.time(12))
            return str(int(noon.timestamp()))

        self.assertEqual(grid_labels.lastPlayedText(stamp(0), today), T(35172, 'Today'))
        self.assertEqual(grid_labels.lastPlayedText(stamp(1), today), T(35173, 'Yesterday'))
        self.assertEqual(grid_labels.lastPlayedText(stamp(3), today), T(35174, '{0} days ago').format(3))

    def test_a_show_added_whole_is_its_name_alone(self):
        show = Item('show', title='Andor', childCount='2')
        self.assertEqual(grid_labels.lines('tv.recentlyadded', show), grid_labels.Lines('Andor', '', '', None))

    def test_an_added_episode_names_its_show_then_its_place_then_its_title(self):
        ep = Item('episode', grandparentTitle='Andor', title='One Way Out', index='3', parentIndex='1')
        lines = grid_labels.lines('tv.recentlyadded', ep)
        self.assertEqual((lines.line1, lines.line3), ('Andor', 'One Way Out'))
        self.assertIn('3', lines.line2)
        self.assertEqual(grid_labels.lines('tv.recentlyadded', ep, hide_title=True).line3,
                         T(33008, '[Spoilers removed]'))

    def test_a_rating_row(self):
        film = Item('movie', title='Heat', audienceRating='8.3', audienceRatingImage='imdb://image.rating')
        self.assertEqual(grid_labels.lines('movie.topunwatched', film).rating,
                         ('script.plex/ratings/imdb/image.rating.png', '8.3'))


class GridClassTest(KodiTestCase):
    def test_by_tile_shape_and_row(self):
        self.assertIs(see_more.hubGridWindow('square', 'music.recent.added'), see_more.SquareGridWindow)
        self.assertIs(see_more.hubGridWindow('ar16x9', 'video.recent'), see_more.Ar16x9GridWindow)
        self.assertIs(see_more.hubGridWindow('poster', 'tv.recentlyaired'), see_more.Poster3GridWindow)
        self.assertIs(see_more.hubGridWindow('poster', 'movie.recentlyadded'), see_more.PosterGridWindow)


class Server(object):
    def __init__(self, total):
        self.total = total
        self.asked = []

    def query(self, path, **kwargs):
        self.asked.append((path, kwargs))
        return ET.Element('MediaContainer', {'totalSize': str(self.total)})


def hub(total, items=(), identifier='movie.recentlyadded.1'):
    return SimpleNamespace(key='/hubs/sections/1/recent', server=Server(total), items=list(items),
                           hubIdentifier=identifier, title='Recently Added')


class Grid(list):
    selected = None

    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)

    def selectItem(self, pos):
        self.selected = pos

    def getSelectedPos(self):
        return self.selected

    def getSelectedItem(self):
        return self[self.selected] if self.selected is not None and self else None


def gridWindow(row):
    win = see_more.PosterGridWindow.__new__(see_more.PosterGridWindow)
    win.hub = row
    win.rowTitle = row.title
    win.base = grid_labels.baseIdentifier(row)
    win.total = 0
    win._requested = set()
    win._fillLock = threading.Lock()
    win.noTitles = False
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and '1' or '')
    win.gridControl = Grid()
    win.setFocusId = mock.Mock()
    win.postpone_simple = mock.Mock()
    win.updatePanelFrom = mock.Mock()
    return win


class HubGridTest(Modern2027TestCase, KodiTestCase):
    def test_its_count_is_the_lists_total(self):
        row = hub(130)
        win = gridWindow(row)
        self.assertEqual(win.count(), 130)
        self.assertEqual(row.server.asked, [('/hubs/sections/1/recent', {'limit': 0})])

    def test_a_placeholder_per_item_and_the_first_chunk_asked(self):
        win = gridWindow(hub(130, [Item('movie')]))
        win.setup()
        self.assertEqual(len(win.gridControl), 130)
        self.assertEqual(win.gridControl.selected, 0)
        self.assertEqual(win.props['grid.title'], 'Recently Added')
        win.postpone_simple.assert_called_once_with(win._fetchChunk, 0)

    def test_moving_near_a_chunks_end_asks_the_next(self):
        win = gridWindow(hub(130))
        win.total = 130
        win._requested = {0}
        win._requestAround(50)
        win.postpone_simple.assert_called_once_with(win._fetchChunk, 60)

    def test_a_chunk_fills_its_placeholders(self):
        row = hub(2)
        win = gridWindow(row)
        win.total = 2
        win.gridControl.addItems([see_more.kodigui.ManagedListItem(''), see_more.kodigui.ManagedListItem('')])
        win.gridControl.selected = 0
        films = [Item('movie', title='Heat', year='1995'), Item('movie', title='Alien', year='1979')]
        win.thumbFor = lambda obj: '/t'
        win.setWatchedInfo = mock.Mock()
        with mock.patch.object(see_more.plexobjects, 'listItems', return_value=films) as listed:
            win._fetchChunk(0)
        listed.assert_called_once_with(row.server, row.key, offset=0, limit=2)
        self.assertEqual([mli.getLabel() for mli in win.gridControl], ['Heat', 'Alien'])
        self.assertIs(win.gridControl[1].dataSource, films[1])
        win.updatePanelFrom.assert_called_once_with(films[0])

    def test_a_failed_chunk_is_asked_again_later(self):
        win = gridWindow(hub(2))
        win.total = 2
        win._requested = {0}
        with mock.patch.object(see_more.plexobjects, 'listItems', side_effect=ValueError('no')):
            win._fetchChunk(0)
        self.assertEqual(win._requested, set())

    def test_moving_asks_for_the_chunks_around_focus(self):
        win = gridWindow(hub(130))
        win.total = 130
        win._requested = {0}
        win.gridControl.addItems([see_more.kodigui.ManagedListItem('') for _ in range(130)])
        win.gridControl.selected = 55
        win.getFocusId = lambda: win.GRID_ID
        win.paginator = None
        down = SimpleNamespace(getId=lambda: see_more.xbmcgui.ACTION_MOVE_DOWN)
        with mock.patch.object(see_more.kodigui.ControlledWindow, 'onAction'):
            win.onAction(down)
        win.postpone_simple.assert_called_once_with(win._fetchChunk, 60)

    def test_back_goes_to_the_first_tile_then_leaves(self):
        win = gridWindow(hub(130))
        win.total = 130
        win.gridControl.addItems([see_more.kodigui.ManagedListItem('') for _ in range(130)])
        win.gridControl.selected = 40
        win.getFocusId = lambda: win.GRID_ID
        self.assertTrue(win.backToFirst())
        self.assertEqual(win.gridControl.selected, 0)
        self.assertFalse(win.backToFirst())


class HomePillTest(KodiTestCase):
    """Home's See more pill: the grid under the Modern (2027) theme, more loaded in place under PM4K's."""

    def window(self, rail):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = rail
        row = hub(130, [Item('movie')])
        row.more = Value('1')
        pill = home.kodigui.ManagedListItem('')
        pill.setBoolProperty('is.end', True)
        pill.setBoolProperty('is.more', True)
        control = mock.Mock()
        control.getSelectedItem.return_value = pill
        control.dataSource = row
        win.hubControls = [control]
        win.lastSection = home.home_section
        win._anyItemAction = False
        win._lastSelectedItem = None
        return win, row

    def test_modern2027_opens_the_rows_grid(self):
        win, row = self.window(rail=True)
        win.openWindow = mock.Mock()
        win.hubItemClicked(400)
        cls, kwargs = win.openWindow.call_args[0][0], win.openWindow.call_args[1]
        self.assertIs(cls, see_more.PosterGridWindow)
        self.assertIs(kwargs['hub'], row)

    def test_modern2027_doesnt_load_more_on_focus(self):
        win, _row = self.window(rail=True)
        win.cleanTasks = mock.Mock()
        win.tasks = []
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            win.checkHubItem(400)
        added.assert_not_called()

    def test_pm4k_loads_more_on_focus(self):
        win, _row = self.window(rail=False)
        win.cleanTasks = mock.Mock()
        win.tasks = []
        win.hasHero = False
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            win.checkHubItem(400)
        added.assert_called_once()
