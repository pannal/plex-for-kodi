"""
Home rows page in place. Modern's context menu can also open a grid of the hub's items.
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

from .base import KodiTestCase, Modern2027TestCase, ensure_plex_interface  # noqa: E402
from .jellynet_items import grouped_latest, jid, make_server, movie, page, series, view  # noqa: E402
from .test_jellynet_home import FILMS, home_server  # noqa: E402


class Value(str):
    def asInt(self):
        return int(self or 0)

    def asFloat(self):
        return float(self or 0)


class Item(object):
    def __init__(self, TYPE, **data):
        self.TYPE = self.type = TYPE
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

    def addItems(self, items, preserve_selection=False):
        self.extend(items)

    def selectItem(self, pos):
        self.selected = pos

    def getSelectedPos(self):
        return self.selected

    def getSelectedItem(self):
        return self[self.selected] if self.selected is not None and self else None

    def removeItem(self, index, reselect=True):
        del self[index]

    def replaceItem(self, pos, item):
        self[pos] = item


def gridWindow(row, cls=see_more.PosterGridWindow):
    win = cls.__new__(cls)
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
        listed.assert_called_once_with(row.server, row.key, offset=0, limit=win.CHUNK_SIZE)
        self.assertEqual([mli.getLabel() for mli in win.gridControl], ['Heat', 'Alien'])
        self.assertIs(win.gridControl[1].dataSource, films[1])
        win.updatePanelFrom.assert_called_once_with(films[0])

    def test_a_refilled_tile_drops_the_rating_it_showed(self):
        win = gridWindow(hub(1))
        win.thumbFor = lambda obj: '/t'
        win.setWatchedInfo = mock.Mock()
        mli = see_more.kodigui.ManagedListItem('')
        mli.setProperty('rating.image', 'script.plex/ratings/imdb.png')
        mli.setProperty('rating', '8.1')
        win.fillItem(mli, Item('movie', title='Heat', year='1995'))
        self.assertEqual((mli.getProperty('rating.image'), mli.getProperty('rating')), ('', ''))

    def test_finding_a_tiles_page_waits_for_a_chunk_being_written(self):
        from lib import version_groups

        win = gridWindow(hub(130))
        win.total = 130
        win.versionPages = version_groups.PagedCards(130)
        asked = threading.Thread(target=win._requestAround, args=(5,))
        with win._fillLock:
            asked.start()
            asked.join(0.2)
            # a chunk's write (_fetchChunk()) can shorten positions: not read meanwhile
            self.assertTrue(asked.is_alive())
            win.postpone_simple.assert_not_called()
        asked.join(2)
        win.postpone_simple.assert_called_once_with(win._fetchChunk, 0)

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


class JellyfinLatestSeeMoreTest(Modern2027TestCase, KodiTestCase):
    """Opening See more on a Jellyfin Latest row pages past its initial 101-item window without gaps."""

    FILMS = jid(90)

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def _latestHub(self, count, scope):
        latest = [movie(jid(100 + n), 'New {0}'.format(n)) for n in range(count)]
        routes = {
            'GET /DisplayPreferences/usersettings': {'CustomPrefs': {}},
            'GET /Users/Me': {'Configuration': {}},
            'GET /UserViews': page([view(self.FILMS, 'Films', 'movies')]),
            'GET /UserItems/Resume': page([]),
            'GET /Shows/NextUp': page([]),
            'GET /Items': page([]),
            'GET /Items/Latest': lambda params: latest[: params['limit']],
        }
        server, session = make_server(routes)
        if scope == 'home':
            row = next(h for h in server.hubs(count=10) if h.title == 'Latest Films')
        else:
            row = next(h for h in server.hubs(section=self.FILMS, count=10) if h.title == 'Recently Added')
        return row, latest, session

    def _window(self, row):
        from tests.test_managed_list_refresh import NativeList

        class ResettingNativeList(NativeList):
            """Kodi's ControlList resets selection to 0 when addItems() appends rows."""

            def addItems(self, items):
                super().addItems(items)
                self.selected = 0

        class HostWindow(object):
            def __init__(self):
                self.native = ResettingNativeList()

            def getControl(self, control_id):
                return self.native

        win = gridWindow(row)
        win.gridControl = see_more.kodigui.ManagedControlList(HostWindow(), win.GRID_ID, 5)
        queued = []
        win.postpone_simple = lambda fn, *args: queued.append((fn, args))
        win.setWatchedInfo = mock.Mock()
        return win, queued

    def test_latest_row_with_125_items_grows_past_101_and_fills_every_tile(self):
        for scope in ('home', 'library'):
            with self.subTest(scope=scope):
                row, _latest, _session = self._latestHub(125, scope)
                win, queued = self._window(row)

                win.setup()
                self.assertEqual((win.total, len(win.gridControl)), (101, 101))
                self.assertEqual([args for _, args in queued], [(0,)])

                fn, args = queued.pop(0)
                fn(*args)
                self.assertEqual((win.total, len(win.gridControl)), (101, 101))
                self.assertEqual(
                    [win.gridControl[i].getLabel() for i in range(60)], ['New {0}'.format(i) for i in range(60)]
                )
                self.assertIsNone(win.gridControl[60].dataSource)

                win.gridControl.selectItem(50)
                win._requestAround(50)
                self.assertEqual([args for _, args in queued], [(60,)])

                fn, args = queued.pop(0)
                fn(*args)
                self.assertEqual((win.total, len(win.gridControl)), (121, 121))
                self.assertEqual(win.gridControl.getSelectedPos(), 50)
                self.assertEqual(
                    win.gridControl[120].getProperty('thumb.fallback'), 'script.plex/thumb_fallbacks/movie.png'
                )
                self.assertEqual(win.gridControl[120].getProperty('index'), '120')
                self.assertEqual(
                    [win.gridControl[i].getLabel() for i in range(120)], ['New {0}'.format(i) for i in range(120)]
                )

                win.gridControl.selectItem(110)
                win._requestAround(110)
                self.assertEqual([args for _, args in queued], [(120,)])

                fn, args = queued.pop(0)
                fn(*args)
                self.assertEqual((win.total, len(win.gridControl)), (125, 125))
                self.assertEqual(win.gridControl.getSelectedPos(), 110)
                self.assertEqual(
                    [mli.getLabel() for mli in win.gridControl], ['New {0}'.format(i) for i in range(125)]
                )
                self.assertTrue(all(mli.dataSource is not None for mli in win.gridControl))

                win.gridControl.selectItem(124)
                win._requestAround(124)
                self.assertEqual(queued, [])

    def test_latest_in_a_mixed_library_pages_past_a_short_grouped_response(self):
        shows = [series(jid(3000 + n), 'Show {0}'.format(n)) for n in range(100)]
        raw = [('show', n, show) for n, show in enumerate(shows) for _ in range(12)]
        grouped = grouped_latest(raw)

        def latest(params):
            if params.get('groupItems') == 'false':
                return [item for _, _, item in raw[: params['limit']]]
            return grouped(params)

        server, _ = home_server(
            **{'GET /Items/Latest': latest, 'GET /UserViews': page([view(FILMS, 'Films', 'mixed')])}
        )
        row = next(hub for hub in server.hubs(count=10) if hub.title == 'Latest Films')
        win, queued = self._window(row)
        win.setup()
        while queued:
            fetch, args = queued.pop(0)
            fetch(*args)

        win.gridControl.selectItem(min(50, win.total - 1))
        win._requestAround(win.gridControl.getSelectedPos())
        while queued:
            fetch, args = queued.pop(0)
            fetch(*args)

        self.assertEqual(
            [mli.getLabel() for mli in win.gridControl],
            [show['Name'] for show in shows],
        )

    def test_latest_rows_up_to_100_items_stay_exact_and_never_over_grow(self):
        for scope in ('home', 'library'):
            for count in (25, 100):
                with self.subTest(scope=scope, count=count):
                    row, _latest, _session = self._latestHub(count, scope)
                    win, queued = self._window(row)

                    win.setup()
                    self.assertEqual((win.total, len(win.gridControl)), (count, count))

                    for pos in (0, min(50, count - 1), count - 1):
                        win.gridControl.selectItem(pos)
                        win._requestAround(pos)
                        while queued:
                            fn, args = queued.pop(0)
                            fn(*args)

                    self.assertEqual((win.total, len(win.gridControl)), (count, count))
                    self.assertEqual(
                        [mli.getLabel() for mli in win.gridControl], ['New {0}'.format(i) for i in range(count)]
                    )
                    self.assertTrue(all(mli.dataSource is not None for mli in win.gridControl))

    def test_latest_chunk_boundaries_102_120_and_121_fill_with_zero_gaps(self):
        for count in (102, 120, 121):
            with self.subTest(count=count):
                row, _latest, _session = self._latestHub(count, 'home')
                win, queued = self._window(row)

                win.setup()
                self.assertEqual((win.total, len(win.gridControl)), (101, 101))

                for pos in (0, 50, count - 12, count - 1):
                    target = min(pos, win.total - 1)
                    win.gridControl.selectItem(target)
                    win._requestAround(target)
                    while queued:
                        fn, args = queued.pop(0)
                        fn(*args)

                self.assertEqual((win.total, len(win.gridControl)), (count, count))
                self.assertEqual(
                    [mli.getLabel() for mli in win.gridControl], ['New {0}'.format(i) for i in range(count)]
                )
                self.assertTrue(all(mli.dataSource is not None for mli in win.gridControl))

    def test_growing_total_past_current_focus_requests_next_chunk_immediately(self):
        row = hub(60, [Item('movie')])
        win = gridWindow(row)
        win.total = 60
        win._requested = {0}
        win.gridControl.addItems([see_more.kodigui.ManagedListItem('') for _ in range(60)])
        win.gridControl.selected = 55
        container = SimpleNamespace(totalSize=Value('100'))
        films = [Item('movie', title='Film {0}'.format(i), year='2024', container=container) for i in range(60)]
        win.thumbFor = lambda obj: '/t'
        win.setWatchedInfo = mock.Mock()
        with mock.patch.object(see_more.plexobjects, 'listItems', return_value=films):
            win._fetchChunk(0)
        self.assertEqual((win.total, len(win.gridControl)), (100, 100))
        win.postpone_simple.assert_called_once_with(win._fetchChunk, 60)

    def test_shrinking_list_while_browsing_does_not_crash(self):
        row, latest, _session = self._latestHub(125, 'home')
        win, queued = self._window(row)
        win.setup()
        while queued:
            fn, args = queued.pop(0)
            fn(*args)

        # Items deleted on server before the next chunk arrives (fewer than initial 101 placeholders).
        del latest[80:]
        win.gridControl.selectItem(50)
        win._requestAround(50)
        while queued:
            fn, args = queued.pop(0)
            fn(*args)

        self.assertEqual(win.total, 101)
        self.assertEqual([win.gridControl[i].getLabel() for i in range(80)], ['New {0}'.format(i) for i in range(80)])


class Image(str):
    def asTranscodedImageURL(self, width, height, **kwargs):
        return '{0}@{1}x{2}{3}'.format(self, width, height, ' blurred' if kwargs.get('blur') else '') if self else ''


class WideGridTest(Modern2027TestCase, KodiTestCase):
    """The 16:9 grid's tiles show what the 16:9 row's tiles show (HomeWindow._showHub(), with_art): an item's art, not
    its poster cropped to 16:9; a clip its own thumb, 16:9 already."""

    def test_art_not_a_cropped_poster(self):
        win = gridWindow(hub(6), see_more.Ar16x9GridWindow)
        items = [
            Item('episode', defaultArt=Image('/show/art'), defaultThumb=Image('/season/poster')),
            Item('season', defaultArt=Image('/show/art'), defaultThumb=Image('/season/poster')),
            Item('show', defaultArt=Image('/show/art'), defaultThumb=Image('/show/poster')),
            Item('movie', defaultArt=Image('/film/art'), defaultThumb=Image('/film/poster')),
            Item('clip', defaultArt=Image('/clip/art'), defaultThumb=Image('/clip/thumb')),
            Item('episode', defaultArt=Image(''), defaultThumb=Image('/season/poster')),
        ]

        size = '@{0}x{1}'.format(*see_more.Ar16x9GridWindow.THUMB_DIM)
        paths = ('/show/art', '/show/art', '/show/art', '/film/art', '/clip/thumb', '/season/poster')
        self.assertEqual([win.thumbFor(item) for item in items], [path + size for path in paths])

    def spoilerWindow(self, identifier='tv.recentlyadded.2', blur_resume=False):
        win = gridWindow(hub(6, identifier=identifier), see_more.Ar16x9GridWindow)
        # the default spoiler settings (settings.py): unwatched episodes, their images blurred; no genre exemptions
        win.spoilerSetting, win.noImages, win.noResumeImages, win.spoilersAllowedFor = (
            ['unwatched', 'blur_images', 'hide_summary'] + (['blur_resume_images'] if blur_resume else []),
            True,
            blur_resume,
            (),
        )
        return win

    def episode(self, watched=False, show_art='/show/art'):
        return Item(
            'episode',
            isWatched=watched,
            isPlayed=watched,
            art=Image('/episode/still'),
            grandparentArt=Image(show_art),
            thumb=Image('/episode/thumb'),
            defaultArt=Image('/episode/still'),
            defaultThumb=Image('/season/poster'),
        )

    def test_a_hidden_episode_shows_its_shows_art_not_its_own(self):
        # an episode's own art can be a still from it (Jellyfin's and Silo's backdrops): while its spoilers are hidden
        # and images are blurred, the tile is its show's art, or the poster it inherits when there's none
        win = self.spoilerWindow()
        items = [self.episode(), self.episode(show_art=''), self.episode(watched=True)]

        size = '@{0}x{1}'.format(*see_more.Ar16x9GridWindow.THUMB_DIM)
        self.assertEqual(
            [win.thumbFor(item) for item in items],
            ['/show/art' + size, '/season/poster' + size, '/episode/still' + size],
        )

    def test_a_continue_watching_grid_uses_the_episodes_own_thumbnail_as_its_row_does(self):
        size = '@{0}x{1}'.format(*see_more.Ar16x9GridWindow.THUMB_DIM)
        for blur_resume, shown in ((False, '/episode/thumb' + size), (True, '/episode/thumb' + size + ' blurred')):
            with self.subTest(blur_resume=blur_resume), mock.patch.object(
                see_more.util.addonSettings, 'continueUseThumb', True, create=True
            ):
                win = self.spoilerWindow(identifier='continueWatching', blur_resume=blur_resume)

                self.assertEqual(win.thumbFor(self.episode()), shown)

    def test_the_stand_in_is_wide(self):
        win = gridWindow(hub(1, [Item('episode')]), see_more.Ar16x9GridWindow)

        win.setup()

        self.assertEqual(win.gridControl[0].getProperty('thumb.fallback'), 'script.plex/thumb_fallbacks/movie16x9.png')


class HomePagingTest(KodiTestCase):
    def window(self, rail):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = rail
        row = hub(130, [Item('movie')])
        row.more = Value('1')
        pill = win.createHubEndItem()
        control = mock.Mock()
        control.getSelectedItem.return_value = pill
        control.getSelectedPos.return_value = 0
        control.getItemByPos.side_effect = lambda pos: control.items[pos]
        control.dataSource = row
        control.items = [pill]
        win.hubControls = [control]
        win.lastSection = home.home_section
        win._anyItemAction = False
        win._lastSelectedItem = None
        return win, row

    def test_modern2027_opens_the_rows_grid(self):
        win, row = self.window(rail=True)
        win.processCommand = mock.Mock()
        with mock.patch.object(home.opener, 'handleOpen', return_value='HOME:1') as opened:
            win.hubItemClicked(400)
            opened.assert_not_called()
            win.openSeeMore(row)
        win.processCommand.assert_called_once_with('HOME:1')
        cls, kwargs = opened.call_args[0][0], opened.call_args[1]
        self.assertIs(cls, see_more.PosterGridWindow)
        self.assertIs(kwargs['hub'], row)

    def test_moving_right_prefetches_once_across_the_page_boundary(self):
        win, _row = self.window(rail=True)
        control = win.hubControls[0]
        pill = control.getSelectedItem()
        tile = home.kodigui.ManagedListItem('Tenth movie')
        control.items = [tile] * 10 + [pill]
        control.size.return_value = len(control.items)
        control.getSelectedPos.return_value = 3
        control.getViewPosition.return_value = 2
        win.getProperty = mock.Mock(return_value='poster')
        win.cleanTasks = win.updateBackgroundFrom = mock.Mock()
        win.tasks = []
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            win.checkHubItem(400, home.xbmcgui.ACTION_MOVE_RIGHT)
            control.getSelectedPos.return_value = 10
            win.checkHubItem(400, home.xbmcgui.ACTION_MOVE_RIGHT)
        added.assert_called_once_with(win.tasks[0])
        control.selectItem.assert_not_called()

    def test_wide_rows_wait_for_their_own_viewport_to_approach_the_page_end(self):
        win, _row = self.window(rail=True)
        control = win.hubControls[0]
        marker = control.getSelectedItem()
        control.items = [home.kodigui.ManagedListItem('Episode')] * 10 + [marker]
        win.getProperty = mock.Mock(return_value='ar16x9')
        win._loadHubPage = mock.Mock()
        control.getViewPosition.return_value = 1
        win._prefetchVisibleHub(control, 4)
        win._loadHubPage.assert_not_called()
        win._prefetchVisibleHub(control, 5)
        win._loadHubPage.assert_called_once_with(control, marker)

    def test_appending_restores_the_live_selection_after_kodi_resets_it(self):
        win, row = self.window(rail=True)
        control = win.hubControls[0]
        control.items = [home.kodigui.ManagedListItem('Movie') for _ in range(10)] + control.items
        control.size.return_value = 11
        control.getSelectedPos.return_value = 8
        control.addItems.side_effect = lambda _: setattr(control.getSelectedPos, 'return_value', 0)
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        row.is_watchlist = False
        row.title = 'Movies'
        win.lastFocusID = 400
        win.backgroundSet = True
        win.setProperty = win.updateBackgroundFrom = mock.Mock()
        win.createListItem = lambda obj, wide: home.kodigui.ManagedListItem(obj.title, data_source=obj)
        film = SimpleNamespace(type='movie', title='Movie eleven', cachable=False)
        with mock.patch.object(home.util, 'getSetting', return_value=False), mock.patch.object(
                home.plexapp.util.INTERFACE, 'getRCBaseKey', return_value='server', create=True):
            win._showHub(row, hubitems=[film], identifier=row.hubIdentifier, index=0)
        self.assertEqual(control.replaceItem.call_args.args[0], 10)
        self.assertIs(control.replaceItem.call_args.args[1].dataSource, film)
        control.selectItem.assert_called_once_with(8)

    def test_slow_page_reserves_a_bounded_tail_and_keeps_focus_as_it_fills(self):
        from tests.test_managed_list_refresh import Window
        win, row = self.window(rail=True)
        control = home.kodigui.ManagedControlList(Window(), 400, 7)
        win.hubControls = [control]
        win.backgroundSet = True
        win.lastFocusID = 400
        win.updateBackgroundFrom = mock.Mock()
        win.setProperty = mock.Mock()
        win.createListItem = lambda obj, wide: home.kodigui.ManagedListItem(obj.title, data_source=obj)
        films = [SimpleNamespace(type='movie', title=str(i), cachable=False) for i in range(24)]
        row.items = films[:10]
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        row.reset = mock.Mock()
        row.is_watchlist = False
        with mock.patch.object(home.util, 'getSetting', return_value=False), mock.patch.object(
                home.plexapp.util.INTERFACE, 'getRCBaseKey', return_value='server', create=True):
            win._showHub(row, index=0, identifier='movies')
            self.assertEqual(len(control.items), 40)
            self.assertTrue(all(tile.getProperty('is.placeholder') for tile in control.items[10:]))
            control.selectItem(15)
            last_reserved = control.items[-1]
            with mock.patch.object(type(control), 'addItems', autospec=True) as grow, \
                    mock.patch.object(control.control, 'selectItem', wraps=control.control.selectItem) as reselect:
                win._showHub(row, hubitems=films[10:20], index=0, identifier='movies')
                grow.assert_not_called()
                reselect.assert_not_called()
            self.assertIs(control.items[-1], last_reserved)
            self.assertEqual(len(control.items), 40)
            self.assertIs(control.getSelectedItem().dataSource, films[15])
            win.updateBackgroundFrom.assert_called_once_with(films[15])
            self.assertEqual(win._loadedHubSize(control), 20)
            control.selectItem(23)
            row.more.asBool.return_value = False
            win._showHub(row, hubitems=films[20:22], index=0, identifier='movies')
            self.assertEqual(len(control.items), 22)
            self.assertIs(control.getSelectedItem().dataSource, films[21])
            self.assertEqual(win._loadedHubSize(control), 22)
        self.assertFalse(row.server.asked)

    def test_refresh_restores_the_live_movie_after_navigation_and_a_shorter_row(self):
        from tests.test_managed_list_refresh import Window
        win, row = self.window(rail=True)
        control = home.kodigui.ManagedControlList(Window(), 400, 7)
        win.hubControls = [control]
        win.backgroundSet = win._anyItemAction = True
        win.lastFocusID = 400
        win.updateBackgroundFrom = mock.Mock(return_value=True)
        win.setProperty = win._prefetchVisibleHub = mock.Mock()
        win.createListItem = lambda obj, wide: home.kodigui.ManagedListItem(obj.title, data_source=obj)
        films = [SimpleNamespace(type='movie', title=str(i), ratingKey=str(i), cachable=False) for i in range(30)]
        row.items = films[:]
        row.reset = mock.Mock()
        row.is_watchlist = False
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        with mock.patch.object(home.util, 'getSetting', return_value=False), mock.patch.object(
                home.plexapp.util.INTERFACE, 'getRCBaseKey', return_value='server', create=True):
            win._showHub(row, index=0, identifier='movies')
            control.selectItem(20)
            depths = win._hubRefreshDepths()
            fresh = SimpleNamespace(**vars(row))
            fresh.items = films[:10]
            fresh.extend = mock.Mock(return_value=films[:27])
            home.refreshVisibleHubPages([fresh], depths)
            fresh.extend.assert_called_once_with(start=0, size=27)
            # The user moves again while the refresh is in flight, then the server inserts a new movie.
            control.selectItem(21)
            fresh.items = [films[-1]] + films[:26]
            win._showHub(fresh, index=0, identifier='movies', reselect_pos=('20', 20))
            self.assertEqual(control.getSelectedPos(), 22)
            win.updateBackgroundFrom.assert_called_once_with(films[21])
            fresh.items = films[:9]
            win._showHub(fresh, index=0, identifier='movies', reselect_pos=('21', 22))
            self.assertEqual(control.getSelectedPos(), 8)
            self.assertIs(control.getSelectedItem().dataSource, films[8])
            win.updateBackgroundFrom.assert_called_with(films[8])

    def test_refresh_follows_the_focused_hub_when_another_row_moves_ahead_of_it(self):
        from tests.test_managed_list_refresh import Window
        win, first = self.window(rail=True)
        other = hub(3, [Item('movie')], identifier='other')
        first.items = [SimpleNamespace(ratingKey=k) for k in ('a', 'b', 'c')]
        for row in (other, first):
            row.random = ''
            row.getCleanHubIdentifier = lambda is_home, row=row: row.hubIdentifier
        controls = [home.kodigui.ManagedControlList(Window(), 400 + n, 7) for n in range(2)]
        def fill(row, hub_index, **kwargs):
            control = controls[hub_index]
            control.dataSource = row
            control.replaceItems([home.kodigui.ManagedListItem('Film', data_source=obj) for obj in row.items])
            return True
        fill(first, 0)
        fill(other, 1)
        controls[0].selectItem(2)
        win.hubControls = controls
        win.lastHubs = None
        win.updateHubs = {}
        section = SimpleNamespace(key=None, type='home', server=SimpleNamespace(DEFER_HUBS=True))
        hubs = home.HubsList([other, first]).init()
        hubs.identifier = None
        win.sectionHubs = {None: hubs}
        win.getCombinedHubsForSection = lambda _: hubs
        win.getFocusId = lambda: 400
        win.isHubHidden = lambda *args: False
        win.showHub = fill
        win.getHubDisplayType = lambda *args: 'poster'
        win.attributeCrossSectionHub = win.storeLastBG = win.setProperty = mock.Mock()
        win.focusFirstValidHub = mock.Mock()
        win._showHubs(section, update=True)
        win.focusFirstValidHub.assert_called_once_with(1)
        self.assertEqual(controls[1].getSelectedItem().dataSource.ratingKey, 'c')

    def test_home_redraws_once_after_both_library_and_cross_section_results(self):
        for cross_first in (True, False):
            with self.subTest(cross_first=cross_first):
                win, _ = self.window(rail=True)
                win.lock = threading.RLock()
                win._pendingLibrarySections = win._pendingCrossSources = 1
                win.sectionHubs = {None: home.HubsList(['home']).init()}
                win.lastHubs = None
                win.lastSection = SimpleNamespace(key=None)
                win.hubSettings = {}
                win.hasCrossSectionHubs = lambda key: True
                win.getRequiredSourceSections = lambda key: ['1']
                win.sortHubsByUserOrder = lambda hubs, **kwargs: hubs
                win.showHubs = mock.Mock()
                results = [(win.crossSectionHubsCallback, '1'), (win.sectionHubsCallback, '2')]
                if not cross_first:
                    results.reverse()
                for callback, key in results:
                    result = home.HubsList([key]).init()
                    result.identifier = key
                    callback(SimpleNamespace(key=key), result)
                self.assertEqual((win._pendingCrossSources, win._pendingLibrarySections), (0, 0))
                win.showHubs.assert_called_once_with(win.lastSection, update=True)

    def test_page_requested_before_row_replacement_cannot_write_into_the_new_row(self):
        win, row = self.window(rail=True)
        win.lock = threading.RLock()
        win.tasks = []
        win.cleanTasks = win.extendHubCallback = mock.Mock()
        control = win.hubControls[0]
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask'):
            win._loadHubPage(control, control.items[-1])
        win.extendHubCallback.reset_mock()
        control.items = [win.createHubEndItem()]
        win.tasks[0].callback(row, [object()])
        win.extendHubCallback.assert_not_called()

    def test_all_placeholders_share_one_request_and_an_empty_reply_restores_real_focus(self):
        from tests.test_managed_list_refresh import Window
        win, row = self.window(rail=True)
        control = home.kodigui.ManagedControlList(Window(), 400, 7)
        movie = object()
        row.items = [movie]
        control.dataSource = row
        control.addItems([home.kodigui.ManagedListItem('Movie', data_source=movie)] +
                         [win.createHubEndItem() for _ in range(3)])
        win.hubControls = [control]
        win.tasks = []
        win.cleanTasks = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        win.lastFocusID = 400
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            for pos in (1, 2, 3):
                control.selectItem(pos)
                win.checkHubItem(400)
            added.assert_called_once()
        win._showHub(row, hubitems=[], index=0, identifier='movies')
        self.assertEqual(len(control.items), 1)
        self.assertIs(control.getSelectedItem().dataSource, movie)
        win.updateBackgroundFrom.assert_called_once_with(movie)

    def test_arriving_directly_on_the_loading_tile_also_extends(self):
        win, _row = self.window(rail=True)
        win.cleanTasks = mock.Mock()
        win.tasks = []
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            win.checkHubItem(400)
        added.assert_called_once()

    def test_pm4k_loads_more_on_focus(self):
        win, _row = self.window(rail=False)
        win.cleanTasks = mock.Mock()
        win.tasks = []
        win.hasHero = False
        with mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as added:
            win.checkHubItem(400)
        added.assert_called_once()
