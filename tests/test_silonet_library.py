"""
A Silo library's screens through SiloServer.query(), the Plex paths plexlibrary asks: the sections list, the grid's
count and chunks from GET /api/v2/catalog (seek windows, pieces past 200, sorts and filters), the Collections tab,
a collection's titles, the A-Z bar from POST /api/v2/catalog/letters, the sort and filter menus, a library's
Recommended rows and their See more, Scan Library Files and Refresh metadata, and the library's folders.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import library as library_window

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import card, make_server, movie

CATALOG = 'GET /api/v2/catalog'
LIBRARIES = {
    'items': [
        {'id': 'lib-films', 'name': 'Films', 'type': 'movies', 'poster_url': '/api/v2/artwork/lib-films/p.x'},
        {'id': 'lib-shows', 'name': 'Series', 'type': 'series'},
        {'id': 'lib-all', 'name': 'Everything', 'type': 'mixed'},
        {'id': 'lib-books', 'name': 'Books', 'type': 'audiobooks'},
    ]
}


def catalog(total):
    """GET /api/v2/catalog over a library of total films: the window each request asks for (seek, limit)."""

    def answer(params):
        start = params.get('seek', 0)
        end = min(total, start + params['limit'])
        return {'items': [movie(n) for n in range(start, end)], 'total': total}

    return answer


class SectionsTest(KodiTestCase):
    def test_the_libraries_modern2027_has_screens_for(self):
        server, _ = make_server({'GET /api/v2/user/libraries': LIBRARIES})

        root = server.query('/library/sections')

        self.assertEqual(
            [(d.get('key'), d.get('title'), d.get('type'), d.get('mixed'), d.get('thumb')) for d in root],
            [
                ('lib-films', 'Films', 'movie', None, '/api/v2/artwork/lib-films/p.x'),
                ('lib-shows', 'Series', 'show', None, ''),
                ('lib-all', 'Everything', 'movie', '1', ''),
            ],
        )

    def test_a_failed_list_answers_none(self):
        server, _ = make_server({'GET /api/v2/user/libraries': problem(500, 'internal_error')})

        self.assertIsNone(server.query('/library/sections'))


class GridTest(KodiTestCase):
    def test_the_count_alone(self):
        server, session = make_server({CATALOG: {'items': [movie(1)], 'total': 345}})

        root = server.query('/library/sections/lib-films/all?X-Plex-Container-Start=0&X-Plex-Container-Size=0')

        self.assertEqual((len(root), root.get('totalSize')), (0, '345'))
        self.assertEqual(session.asked(CATALOG), [{'source': 'query', 'library_id': 'lib-films', 'limit': 1}])

    def test_a_chunk_is_a_seek_window(self):
        server, session = make_server({CATALOG: catalog(120)})

        root = server.query(
            '/library/sections/lib-films/all?sort=titleSort:desc&X-Plex-Container-Start=50&X-Plex-Container-Size=3'
        )

        self.assertEqual(
            session.asked(CATALOG),
            [{'source': 'query', 'library_id': 'lib-films', 'sort': '-title', 'seek': 50, 'limit': 3}],
        )
        self.assertEqual([e.get('ratingKey') for e in root], ['movie-50', 'movie-51', 'movie-52'])
        self.assertEqual((root.get('totalSize'), root.get('offset')), ('120', '50'))
        self.assertEqual({e.get('librarySectionID') for e in root}, {'lib-films'})

    def test_a_chunk_past_200_is_asked_in_pieces(self):
        server, session = make_server({CATALOG: catalog(1000)})

        root = server.query('/library/sections/lib-films/all?X-Plex-Container-Start=0&X-Plex-Container-Size=450')

        self.assertEqual([(p['seek'], p['limit']) for p in session.asked(CATALOG)], [(0, 200), (200, 200), (400, 50)])
        self.assertEqual(len(root), 450)

    def test_the_whole_listing_stops_at_its_end(self):
        server, session = make_server({CATALOG: catalog(250)})

        root = server.query('/library/sections/lib-films/all')

        self.assertEqual([(p['seek'], p['limit']) for p in session.asked(CATALOG)], [(0, 200), (200, 200)])
        self.assertEqual((len(root), root.get('totalSize')), (250, '250'))

    def test_a_short_answer_ends_the_listing(self):
        server, session = make_server({CATALOG: {'items': [movie(n) for n in range(30)], 'total': 500}})

        root = server.query('/library/sections/lib-films/all?X-Plex-Container-Start=0&X-Plex-Container-Size=100')

        self.assertEqual((len(session.calls), len(root), root.get('totalSize')), (1, 30, '500'))

    def test_titles_modern2027_has_no_screens_for_are_left_out(self):
        items = [movie(1), card('book-1', 'audiobook', 'A Book'), card('series-1', 'series', 'A Show')]
        server, _ = make_server({CATALOG: {'items': items, 'total': 3}})

        root = server.query('/library/sections/lib-all/all?X-Plex-Container-Start=0&X-Plex-Container-Size=3')

        self.assertEqual([(e.tag, e.get('type')) for e in root], [('Video', 'movie'), ('Directory', 'show')])

    def test_sorts_silo_has(self):
        cases = [
            ('titleSort', 'title'),
            ('titleSort:asc', 'title'),
            ('addedAt:desc', '-added_at'),
            ('originallyAvailableAt:desc', '-release_date'),
            ('rating:desc', '-rating_rt_critic'),
            ('viewOffset:desc', '-progress'),
            ('duration:asc,titleSort', 'runtime'),
            ('lastViewedAt:desc', None),
            ('random', None),
        ]
        for sort, expected in cases:
            with self.subTest(sort=sort):
                server, session = make_server({CATALOG: catalog(5)})

                server.query(
                    f'/library/sections/lib-films/all?sort={sort}&X-Plex-Container-Start=0&X-Plex-Container-Size=5'
                )

                self.assertEqual(session.asked(CATALOG)[0].get('sort'), expected)

    def test_filters_silo_takes(self):
        server, session = make_server({CATALOG: catalog(5)})

        server.query('/library/sections/lib-films/all?genre=Drama&contentRating=PG-13&year=1999')

        asked = session.asked(CATALOG)[0]
        self.assertEqual((asked['genre'], asked['content_rating']), ('Drama', 'PG-13'))
        self.assertNotIn('year', asked)

    def test_every_episode_of_a_library(self):
        server, session = make_server({CATALOG: {'items': [], 'total': 0}})

        server.query('/library/sections/lib-shows/all?type=4&X-Plex-Container-Start=0&X-Plex-Container-Size=50')

        self.assertEqual(session.asked(CATALOG)[0]['type'], 'episode')

    def test_a_failed_chunk_answers_none(self):
        server, _ = make_server({CATALOG: problem(503, 'unavailable')})

        self.assertIsNone(
            server.query('/library/sections/lib-films/all?X-Plex-Container-Start=0&X-Plex-Container-Size=5')
        )


class CollectionsTest(KodiTestCase):
    TAB = {
        'collections': [
            {
                'id': 'c1',
                'title': 'Heist Films',
                'item_count': 7,
                'poster_url': '/api/v2/artwork/c1/p.x',
                'backdrop_url': '/api/v2/artwork/c1/b.x',
                'description': 'Crews and vaults.',
            },
            {'id': 'c2', 'title': 'Space', 'item_count': 0},
        ],
        'groups': [{'collections': [{'id': 'c2', 'title': 'Space'}, {'id': 'c3', 'title': 'Mine', 'item_count': 2}]}],
    }

    def server(self):
        return make_server(
            {'GET /api/v2/user/libraries': LIBRARIES, 'GET /api/v2/library/lib-films/collections': self.TAB}
        )

    def test_the_collections_tab(self):
        server, _ = self.server()
        server.query('/library/sections')  # the library list says what kind of titles its collections hold

        root = server.query('/library/sections/lib-films/all?type=18')

        self.assertEqual(
            [(d.get('ratingKey'), d.get('childCount'), d.get('subtype')) for d in root],
            [('c1', '7', 'movie'), ('c2', '0', 'movie'), ('c3', '2', 'movie')],
        )
        first = root[0]
        self.assertEqual(
            (first.get('type'), first.get('key'), first.get('thumb'), first.get('art'), first.get('summary')),
            (
                'collection',
                '/library/collections/c1/children',
                '/api/v2/artwork/c1/p.x',
                '/api/v2/artwork/c1/b.x',
                'Crews and vaults.',
            ),
        )
        self.assertIsNone(root[2].get('thumb'))

    def test_a_page_of_the_tab_and_its_count(self):
        server, _ = self.server()

        chunk = server.query('/library/sections/lib-films/all?type=18&X-Plex-Container-Start=1&X-Plex-Container-Size=1')
        count = server.query('/library/sections/lib-films/all?type=18&X-Plex-Container-Start=0&X-Plex-Container-Size=0')

        self.assertEqual(
            ([d.get('ratingKey') for d in chunk], chunk.get('totalSize'), chunk.get('offset')), (['c2'], '3', '1')
        )
        self.assertEqual((len(count), count.get('totalSize')), (0, '3'))

    def test_no_kind_before_the_library_list(self):
        server, _ = self.server()

        root = server.query('/library/sections/lib-films/all?type=18')

        self.assertEqual({d.get('subtype') for d in root}, {None})

    def test_a_collections_titles(self):
        server, session = make_server({CATALOG: catalog(9)})

        root = server.query('/library/collections/c1/children?X-Plex-Container-Start=2&X-Plex-Container-Size=2')

        self.assertEqual(
            session.asked(CATALOG), [{'source': 'library_collection', 'collection_id': 'c1', 'seek': 2, 'limit': 2}]
        )
        self.assertEqual(([e.get('ratingKey') for e in root], root.get('totalSize')), (['movie-2', 'movie-3'], '9'))

    def _silo_collection(self, routes):
        from plexnet import plexobjects

        all_routes = {
            'GET /api/v2/user/libraries': LIBRARIES,
            'GET /api/v2/library/lib-films/collections': self.TAB,
        }
        all_routes.update(routes)
        server, session = make_server(all_routes)
        items = plexobjects.listItems(server, '/library/sections/lib-films/all?type=18')
        session.calls.clear()
        return items[0], session

    def test_existing_and_empty_collections_still_exist(self):
        for label, payload in (('non_empty', catalog(3)), ('empty', {'items': [], 'total': 0})):
            with self.subTest(case=label):
                coll, session = self._silo_collection({CATALOG: payload})

                self.assertTrue(coll.exists())
                self.assertEqual(
                    session.asked(CATALOG), [{'source': 'library_collection', 'collection_id': 'c1', 'limit': 1}]
                )

    def test_deleted_collection_does_not_exist(self):
        coll, _ = self._silo_collection({CATALOG: problem(404, 'not_found')})

        self.assertFalse(coll.exists())

    def test_marked_deleted_collection_respects_force_full_check(self):
        coll, session = self._silo_collection({CATALOG: catalog(3)})
        coll.deleted = True

        self.assertFalse(coll.exists())
        self.assertEqual(session.calls, [])
        self.assertTrue(coll.exists(force_full_check=True))

    def test_transient_error_keeps_collection(self):
        coll, _ = self._silo_collection({CATALOG: problem(503, 'unavailable')})

        self.assertTrue(coll.exists())

    def test_backing_out_of_silo_collection_keeps_tile_in_library_grid(self):
        coll, _ = self._silo_collection({CATALOG: catalog(3)})
        win = object.__new__(library_window.LibraryWindow)
        win.section = mock.Mock(TYPE='movie')
        win._listGeneration = 1
        win._closeSignalled = False
        win.subOptionCache = {}
        win.librarySettings = mock.Mock()
        win.librarySettings.getItemType.return_value = 'collection'
        win.processCommand = mock.Mock()
        mli = mock.Mock(dataSource=coll)
        mli.pos.return_value = 0
        win.showPanelControl = mock.Mock()
        win.showPanelControl.getSelectedItem.return_value = mli

        with mock.patch.object(library_window.opener, 'open', return_value=None):
            win.showPanelClicked()

        win.showPanelControl.removeItem.assert_not_called()

    def test_backing_out_of_deleted_silo_collection_removes_tile_from_library_grid(self):
        coll, _ = self._silo_collection({CATALOG: problem(404, 'not_found')})
        win = object.__new__(library_window.LibraryWindow)
        win.section = mock.Mock(TYPE='movie')
        win._listGeneration = 1
        win._closeSignalled = False
        win.subOptionCache = {}
        win.librarySettings = mock.Mock()
        win.librarySettings.getItemType.return_value = 'collection'
        win.processCommand = mock.Mock()
        mli = mock.Mock(dataSource=coll)
        mli.pos.return_value = 0
        win.showPanelControl = mock.Mock()
        win.showPanelControl.getSelectedItem.return_value = mli

        with mock.patch.object(library_window.opener, 'open', return_value=None):
            win.showPanelClicked()

        win.showPanelControl.removeItem.assert_called_once_with(0)


class JumpBarTest(KodiTestCase):
    LETTERS = 'POST /api/v2/catalog/letters'
    RUNS = {
        'runs': [
            {'letter': '#', 'position': 0},
            {'letter': 'A', 'position': 3},
            {'letter': 'B', 'position': 10},
            {'letter': 'A', 'position': 12},
            {'position': 19},
        ],
        'total': 20,
    }

    def test_each_run_sized_to_the_next(self):
        server, session = make_server({self.LETTERS: self.RUNS})

        root = server.query('/library/sections/lib-films/firstCharacter?includeCollections=1')

        self.assertEqual(
            [(d.get('key'), d.get('title'), d.get('size')) for d in root],
            [('#', '#', '3'), ('A', 'A', '7'), ('B', 'B', '2'), ('A~2', 'A', '7'), ('#~2', '#', '1')],
        )
        self.assertEqual(session.sent(self.LETTERS), [{'library_id': 'lib-films', 'order': 'asc'}])

    def test_descending_titles(self):
        server, session = make_server({self.LETTERS: {'runs': [], 'total': 0}})

        root = server.query('/library/sections/lib-films/firstCharacter?sort=titleSort:desc')

        self.assertEqual(len(root), 0)
        self.assertEqual(session.sent(self.LETTERS)[0]['order'], 'desc')

    def test_no_bar_for_collections_or_a_filtered_grid(self):
        server, session = make_server()

        for path in (
            '/library/sections/lib-films/firstCharacter?type=18',
            '/library/sections/lib-films/firstCharacter?genre=Drama',
        ):
            with self.subTest(path=path):
                self.assertEqual(len(server.query(path)), 0)
        self.assertEqual(session.calls, [])


class MenusTest(KodiTestCase):
    def test_the_sort_menu(self):
        server, session = make_server()

        root = server.query('/library/sections/lib-films/sorts')

        self.assertEqual(
            [(d.get('key'), d.get('defaultDirection')) for d in root],
            [
                ('titleSort', 'asc'),
                ('addedAt', 'desc'),
                ('originallyAvailableAt', 'desc'),
                ('year', 'desc'),
                ('rating', 'desc'),
                ('audienceRating', 'desc'),
                ('contentRating', 'asc'),
                ('duration', 'desc'),
                ('viewOffset', 'desc'),
            ],
        )
        self.assertEqual(session.calls, [])

    def test_the_filter_menu(self):
        server, _ = make_server()

        root = server.query('/library/sections/lib-films/filters')

        self.assertEqual(
            [(d.get('filter'), d.get('filterType'), d.get('key'), d.get('title')) for d in root],
            [
                ('genre', 'string', '/library/sections/lib-films/genre', 'Genre'),
                ('contentRating', 'string', '/library/sections/lib-films/contentRating', 'Content Rating'),
            ],
        )

    def test_a_filters_choices(self):
        facets = {'genres': ['Drama', '', 'Comedy'], 'content_ratings': ['PG', 'R'], 'studios': ['Ignored']}
        server, session = make_server({'GET /api/v2/catalog/filters': facets})

        genres = server.query('/library/sections/lib-films/genre')
        ratings = server.query('/library/sections/lib-films/contentRating')

        self.assertEqual([(d.get('key'), d.get('title')) for d in genres], [('Drama', 'Drama'), ('Comedy', 'Comedy')])
        self.assertEqual([d.get('key') for d in ratings], ['PG', 'R'])
        self.assertEqual(
            session.asked('GET /api/v2/catalog/filters')[0],
            {'source': 'query', 'library_id': 'lib-films', 'skip_technical': 'true'},
        )


class RecommendedTest(KodiTestCase):
    ROWS = 'GET /api/v2/library/lib-films/sections'
    SECTIONS = {
        'sections': [
            {
                'id': '7',
                'section_type': 'recently_added',
                'title': 'Recently Added',
                'items': [movie(1), movie(2)],
                'has_more': None,
            },
            {'id': '8', 'section_type': 'genre', 'title': 'Drama', 'items': [movie(3)], 'has_more': None},
            {
                'id': '9',
                'section_type': 'genre',
                'title': 'Comedy',
                'items': [movie(4)],
                'has_more': True,
                'total_count': 40,
            },
        ]
    }

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_librarys_rows(self):
        server, session = make_server({self.ROWS: self.SECTIONS})

        hubs = server.hubs(section='lib-films', count=2)

        self.assertEqual(session.asked(self.ROWS), [{'item_limit': 2}])
        self.assertEqual(
            [(h.title, h.hubIdentifier, str(h.get('more')), h.get('key'), len(h.items)) for h in hubs],
            [
                ('Recently Added', 'silo.7.recently_added', '1', '/hubs/silo/library/lib-films/7', 2),
                ('Drama', 'silo.8.genre', '0', '/hubs/silo/library/lib-films/8', 1),
                ('Comedy', 'silo.9.genre', '1', '/hubs/silo/library/lib-films/9', 1),
            ],
        )
        self.assertEqual(hubs[2].totalSize, 40)

    def test_no_count_asks_silos_own(self):
        server, session = make_server({self.ROWS: self.SECTIONS})

        hubs = server.hubs(section='lib-films')

        self.assertEqual(session.asked(self.ROWS), [None])
        self.assertEqual([str(h.get('more')) for h in hubs], ['0', '0', '1'])

    def test_see_more_pages_the_rows_items(self):
        items = {'items': [movie(n) for n in range(4)]}
        server, session = make_server({'GET /api/v2/library/lib-films/sections/7/items': items})

        chunk = server.query('/hubs/silo/library/lib-films/7', offset=1, limit=2)
        count = server.query('/hubs/silo/library/lib-films/7', limit=0)

        self.assertEqual(([e.get('ratingKey') for e in chunk], chunk.get('totalSize')), (['movie-1', 'movie-2'], '4'))
        self.assertEqual((len(count), count.get('totalSize')), (0, '4'))

    def test_failed_rows_are_none(self):
        server, _ = make_server({self.ROWS: problem(500, 'internal_error')})

        self.assertEqual(server.hubs(section='lib-films', count=2), [])
        self.assertTrue(any('library rows failed: 500' in message for message, _ in ENV.log_lines))

    def test_library_row_without_total_count_keeps_paging_after_reset(self):
        # HomeWindow._showHub() calls hub.reset(), which recalculates more from offset + size < totalSize
        films = [movie(n) for n in range(1, 6)]
        sections = {
            'sections': [
                {
                    'id': '7',
                    'section_type': 'recently_added',
                    'title': 'Recently Added',
                    'items': films[:2],
                    'has_more': None,
                },
                {'id': '8', 'section_type': 'genre', 'title': 'Drama', 'items': [movie(9)], 'has_more': None},
            ]
        }
        server, _ = make_server(
            {self.ROWS: sections, 'GET /api/v2/library/lib-films/sections/7/items': {'items': films}}
        )
        full_row, short_row = server.hubs(section='lib-films', count=2)

        full_row.reset()
        short_row.reset()

        self.assertTrue(full_row.more.asBool())
        self.assertFalse(short_row.more.asBool())
        page2 = full_row.extend(start=2, size=2)
        self.assertEqual([item.ratingKey for item in page2], ['movie-3', 'movie-4'])
        self.assertTrue(full_row.more.asBool())
        page3 = full_row.extend(start=4, size=2)
        self.assertEqual([item.ratingKey for item in page3], ['movie-5'])
        self.assertFalse(full_row.more.asBool())


class AdminActionsTest(KodiTestCase):
    def test_scan_library_files(self):
        server, session = make_server({'POST /api/v2/scan': None})

        server.query('/library/sections/lib-films/refresh', method='POST')

        self.assertEqual(session.sent('POST /api/v2/scan'), [{'library_id': 'lib-films'}])

    def test_refresh_metadata(self):
        server, session = make_server({'POST /api/v2/admin/items/movie-1/refresh-metadata': None})

        server.query('/library/metadata/movie-1/refresh', method='PUT')

        self.assertEqual(len(session.calls), 1)


class LocationsTest(KodiTestCase):
    def test_a_librarys_folders_read_once(self):
        answer = {'items': [{'id': 'lib-films', 'paths': ['/media/films', '/media/more']}, {'id': 5, 'paths': None}]}
        server, session = make_server({'GET /api/v2/libraries': answer})

        self.assertEqual(server.libraryLocations('lib-films'), ['/media/films', '/media/more'])
        self.assertEqual(server.libraryLocations(5), [])
        self.assertEqual(server.libraryLocations('lib-other'), [])
        self.assertEqual(len(session.calls), 1)

    def test_refused_and_failed_answers_are_asked_again(self):
        answers = [
            problem(403, 'forbidden'),
            problem(500, 'internal_error'),
            {'items': [{'id': 'lib-films', 'paths': ['/m']}]},
        ]
        server, session = make_server({'GET /api/v2/libraries': lambda params: answers.pop(0)})

        self.assertEqual([server.libraryLocations('lib-films') for _ in range(4)], [[], None, ['/m'], ['/m']])
        self.assertEqual(len(session.calls), 3)
