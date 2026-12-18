"""
Search in the Modern (2027) theme: its type buttons show once a search has found something it can show, whichever type is
chosen - a type with nothing for this query can still be changed (has.results). Its results are one grid (2100, where
PM4K's own template has a row per type): every type's results in their rows' order, each drawn in its art's shape
(art.type) with a line saying what it is. Its type buttons are 911-916, People among them.
"""

from contextlib import nullcontext
from threading import Lock
from types import SimpleNamespace
from unittest import mock

from lib.util import T

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import search  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class V(str):
    def asInt(self):
        return int(self or 0)


def hub(kind, size):
    return SimpleNamespace(type=kind, size=V(str(size)), title=kind, items=[])


def dialog(section=''):
    win = search.SearchDialog.__new__(search.SearchDialog)
    win.props = {'search.section': section}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.getProperty = lambda key: win.props.get(key, '')
    win.hubControls = [mock.Mock() for _ in range(search.SearchDialog.SEARCH_HUB_COUNT)]
    win.opaqueBackground = mock.Mock()
    win.showHub = mock.Mock(return_value=2100)
    win.historyList = mock.Mock()
    return win


class SearchWorkerTest(KodiTestCase):
    def test_a_query_typed_during_a_fetch_replaces_the_old_results(self):
        win = dialog()
        win.isActive = True
        win._closing = False
        win.sectionID = None
        win.resultsThread = None
        win._resultsLock = Lock()
        win.edit = mock.Mock()
        win.edit.getText.return_value = 'Alien'
        win.propertyContext = lambda key: nullcontext()
        win.showHubs = mock.Mock()
        clock = [0.0]

        def wait(seconds):
            clock[0] += seconds
            return False

        def fetch(search_query, **kwargs):
            if search_query == 'Alien':
                win.edit.getText.return_value = 'Aliens'
                win.updateResults()
            return [search_query]

        server = mock.Mock()
        server.hubs.side_effect = fetch
        with mock.patch.object(search.plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=server)), \
                mock.patch.object(search.threading, 'Thread') as thread, \
                mock.patch.object(search.time, 'monotonic', side_effect=lambda: clock[0]), \
                mock.patch.object(search.util.MONITOR, 'waitForAbort', side_effect=wait):
            win.updateResults()
            thread.call_args.kwargs['target']()

        self.assertEqual([call.kwargs['search_query'] for call in server.hubs.call_args_list], ['Alien', 'Aliens'])
        win.showHubs.assert_called_once_with(['Aliens'])


class HasResultsTest(KodiTestCase):
    def test_found_anything_it_can_show(self):
        win = dialog()
        win.showHubs([hub('movie', 3)])
        self.assertEqual(win.props['has.results'], '1')

    def test_even_when_the_chosen_type_has_none(self):
        win = dialog(section='show')
        win.showHubs([hub('movie', 3)])
        self.assertEqual((win.props['has.results'], win.props['no.results']), ('1', '1'))

    def test_nothing_or_nothing_it_can_show(self):
        win = dialog()
        win.showHubs([hub('movie', 0), hub('unknown.type', 4)])
        self.assertEqual(win.props['has.results'], '')
        win.props['has.results'] = '1'
        win.clearHubs()
        self.assertEqual(win.props['has.results'], '')


class Art(str):
    def asTranscodedImageURL(self, w, h, **kw):
        return '{0}@{1}x{2}'.format(self, w, h)


class Item(dict):
    def __init__(self, TYPE, **values):
        dict.__init__(self, values)
        self.TYPE = TYPE
        self.title = values.get('title', '')
        self.tag = values.get('tag', '')
        self.reasonTitle = ''

    def get(self, key, default=''):
        value = dict.get(self, key, default)
        return Art(value) if key in ('thumb', 'composite') else value


class Grid(object):
    def __init__(self):
        self.items = []

    def reset(self):
        self.items = []

    def addItems(self, items):
        self.items.extend(items)


class GridTest(KodiTestCase):
    def window(self, section='all'):
        win = dialog(section)
        win.grid = Grid()
        win.hubControls = [win.grid]
        return win

    def results(self, win, *hubs):
        win.showHubs([SimpleNamespace(type=kind, size=V(str(len(items))), title=kind, items=items)
                      for kind, items in hubs])
        return win.grid.items

    def test_one_grid_of_every_type(self):
        win = self.window()
        items = self.results(win, ('movie', [Item('movie', title='Heat', year='1995', thumb='/m')]),
                             ('episode', [Item('episode', title='Pilot', grandparentTitle='Show', parentIndex='1',
                                               index='2', thumb='/e')]),
                             ('actor', [Item('Role', tag='Al Pacino', thumb='/a')]))
        self.assertEqual([mli.getLabel() for mli in items], ['Heat', 'Pilot', 'Al Pacino'])
        self.assertEqual([mli.getProperty('art.type') for mli in items], ['poster', 'ar16x9', 'circle'])
        self.assertEqual(items[0].getLabel2(), u'1995 \u00b7 ' + T(35144, 'Movie'))
        self.assertEqual(items[1].getProperty('subtitle'), 'Show')
        self.assertEqual(items[1].getLabel2(), u'{0} {1} \u00b7 {2}'.format(T(32310, 'S{}').format('1'),
                                                                    T(32311, 'E{}').format('2'), T(35145, 'Episode')))
        self.assertEqual(items[2].getLabel2(), T(32473, 'Actor'))
        self.assertTrue(items[1].thumbnailImage.endswith('@%dx%d' % search.util.scaleResolution(133, 75)))
        self.assertEqual(win.props['no.results'], '')

    def test_a_type_button_keeps_its_types(self):
        win = self.window('people')
        items = self.results(win, ('movie', [Item('movie', title='Heat', thumb='/m')]),
                             ('actor', [Item('Role', tag='Al Pacino', thumb='/a')]))
        self.assertEqual([mli.getLabel() for mli in items], ['Al Pacino'])
        self.assertEqual(self.results(self.window('people'), ('movie', [Item('movie', thumb='/m')])), [])

    def test_the_type_buttons(self):
        self.assertEqual([search.SearchDialog.SECTION_BUTTONS[cid] for cid in range(911, 917)],
                         ['all', 'movie', 'show', 'artist', 'photo', 'people'])

    def test_its_lists_are_the_ones_the_template_has(self):
        win = search.SearchDialog.__new__(search.SearchDialog)

        def getControl(cid):
            if cid != 2100:
                raise RuntimeError('Non-Existent Control %d' % cid)
            return mock.Mock()
        win.getControl = getControl
        self.assertEqual([c.controlID for c in win.hubLists()], [2100])

    def test_single_grid_keeps_its_own_down_navigation(self):
        win = self.window()
        win.getFocusId = lambda: 2100
        self.assertFalse(win._skipEmptyRow(search.xbmcgui.ACTION_MOVE_DOWN))


class SearchDrawTest(KodiTestCase):
    def test_typing_goes_on_while_results_are_drawn(self):
        from threading import Event, Thread

        win = dialog()
        win.isActive, win._closing, win.sectionID = True, False, None
        win._resultsLock = Lock()
        win.resultsThread = mock.Mock()  # a worker is running: typing only queues the query
        win.edit = mock.Mock()
        win.edit.getText.return_value = 'Aliens'
        win.propertyContext = lambda key: nullcontext()
        drawing, release = Event(), Event()

        def draw(hubs):
            drawing.set()
            release.wait(5)

        win.showHubs = draw
        server = mock.Mock()
        server.hubs.return_value = ['row']
        request = win._searchRequest = (0, 'Alien')
        with mock.patch.object(search.plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=server)):
            worker = Thread(target=win._reallyUpdateResults, args=(request,))
            worker.start()
            self.assertTrue(drawing.wait(5))
            typing = Thread(target=win.updateResults)
            typing.start()
            typing.join(1)
            blocked = typing.is_alive()
            release.set()
            worker.join(5)
            typing.join(5)

        self.assertFalse(blocked)
        self.assertEqual(win._searchRequest[1], 'Aliens')
