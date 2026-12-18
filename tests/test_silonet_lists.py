"""
Silo's watchlist and favorites through SiloServer: the Watchlist screen's rows (hubs() of its section), their See
more, the watchlist grid, an item's userState and the add and remove actions Plex Uno's watchlist code sends, and
whether an item is a favorite. Lists are cursor-paged (GET /api/v2/watchlist, PageInfo) up to 1000 items.
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import make_server, movie, page, series
from .test_silonet_detail import MOVIE, tile

WATCHLIST = 'GET /api/v2/watchlist'
SECTION = '/library/sections/watchlist'
NEWEST_FIRST = [movie(1), series(1), movie(2), movie(3)]


def logged(text):
    return any(text in message for message, _ in ENV.log_lines)


class WatchlistRowsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_row_of_each_kind(self):
        server, session = make_server({WATCHLIST: page(NEWEST_FIRST)})

        hubs = server.hubs(section=SECTION, count=2)

        self.assertEqual(
            [
                (
                    h.title,
                    h.hubIdentifier,
                    h.get('key'),
                    [i.ratingKey for i in h.items],
                    str(h.get('more')),
                    h.totalSize,
                )
                for h in hubs
            ],
            [
                (
                    'Movies',
                    'silo.watchlist.movie.watchlist',
                    '/hubs/silo/watchlist.movie',
                    ['movie-1', 'movie-2'],
                    '1',
                    3,
                ),
                ('Shows', 'silo.watchlist.series.watchlist', '/hubs/silo/watchlist.series', ['series-1'], '0', 1),
            ],
        )
        self.assertEqual(session.asked(WATCHLIST), [{'limit': 200}])

    def test_a_kind_with_nothing_has_no_row(self):
        server, _ = make_server({WATCHLIST: page([movie(1)])})

        self.assertEqual([h.title for h in server.hubs(section=SECTION, count=10)], ['Movies'])

    def test_every_page_is_read(self):
        answers = [page([movie(1)], has_more=True, next_cursor='c2'), page([movie(2)])]
        server, session = make_server({WATCHLIST: lambda params: answers.pop(0)})

        hubs = server.hubs(section=SECTION, count=10)

        self.assertEqual([i.ratingKey for i in hubs[0].items], ['movie-1', 'movie-2'])
        self.assertEqual(session.asked(WATCHLIST), [{'limit': 200}, {'limit': 200, 'cursor': 'c2'}])

    def test_reading_stops_at_1000(self):
        server, session = make_server(
            {WATCHLIST: lambda params: page([movie(n) for n in range(200)], has_more=True, next_cursor='more')}
        )

        hubs = server.hubs(section=SECTION, count=5)

        self.assertEqual((len(session.calls), hubs[0].totalSize), (5, 1000))

    def test_more_without_a_cursor_stops(self):
        server, session = make_server({WATCHLIST: page([movie(1)], has_more=True)})

        server.hubs(section=SECTION, count=5)

        self.assertEqual(len(session.calls), 1)

    def test_failed_rows_are_none(self):
        server, _ = make_server({WATCHLIST: problem(503, 'unavailable')})

        self.assertEqual(server.hubs(section=SECTION, count=5), [])


class WatchlistGridTest(KodiTestCase):
    def test_see_more_lists_the_rows_kind(self):
        server, _ = make_server({WATCHLIST: page(NEWEST_FIRST)})

        root = server.query('/hubs/silo/watchlist.movie')

        self.assertEqual(
            ([e.get('ratingKey') for e in root], root.get('totalSize')), (['movie-1', 'movie-2', 'movie-3'], '3')
        )

    def test_the_watchlist_grid_pages_and_counts(self):
        server, _ = make_server({WATCHLIST: page(NEWEST_FIRST)})

        chunk = server.query('/library/sections/watchlist/all', offset=1, limit=2)
        count = server.query('/library/sections/watchlist/all', offset=0, limit=0)

        self.assertEqual(
            ([e.get('ratingKey') for e in chunk], chunk.get('totalSize'), chunk.get('offset')),
            (['series-1', 'movie-2'], '4', '1'),
        )
        self.assertEqual((len(count), count.get('totalSize'), count.get('offset')), (0, '4', '0'))

    def test_the_watchlist_grid_pages_from_container_query_params(self):
        # LibrarySection.items() sends paging as X-Plex-Container-Start/Size in the path query string
        server, _ = make_server({WATCHLIST: page(NEWEST_FIRST)})

        chunk = server.query('/library/sections/watchlist/all?X-Plex-Container-Start=2&X-Plex-Container-Size=2')
        count = server.query('/library/sections/watchlist/all?X-Plex-Container-Start=0&X-Plex-Container-Size=0')

        self.assertEqual(
            ([e.get('ratingKey') for e in chunk], chunk.get('totalSize'), chunk.get('offset')),
            (['movie-2', 'movie-3'], '4', '2'),
        )
        self.assertEqual((len(count), count.get('totalSize'), count.get('offset')), (0, '4', '0'))


class WatchlistStateTest(KodiTestCase):
    MEMBERSHIP = 'GET /api/v2/watchlist/movie-1/membership'

    def test_on_the_watchlist(self):
        server, _ = make_server({self.MEMBERSHIP: {'is_member': True}})

        root = server.query('/library/metadata/movie-1/userState')

        self.assertEqual([(e.tag, e.get('watchlistedAt')) for e in root], [('UserState', '1')])

    def test_not_on_it(self):
        server, _ = make_server({self.MEMBERSHIP: {'is_member': False}})

        root = server.query('/library/metadata/movie-1/userState')

        self.assertEqual([(e.tag, e.get('watchlistedAt')) for e in root], [('UserState', None)])

    def test_unknown_when_silo_cant_say(self):
        server, _ = make_server({self.MEMBERSHIP: problem(500, 'internal_error')})

        self.assertIsNone(server.query('/library/metadata/movie-1/userState'))
        self.assertTrue(logged('watchlist membership of movie-1 failed: 500 internal_error'))

    def test_adding_and_removing(self):
        server, session = make_server({'PUT /api/v2/watchlist/movie-1': None, 'DELETE /api/v2/watchlist/movie-1': None})

        added = server.query('/actions/addToWatchlist', ratingKey='movie-1', method='put')
        removed = server.query('/actions/removeFromWatchlist', ratingKey='movie-1', method='put')

        self.assertEqual(
            [(c['method'], c['path']) for c in session.calls],
            [('PUT', '/api/v2/watchlist/movie-1'), ('DELETE', '/api/v2/watchlist/movie-1')],
        )
        self.assertEqual((len(added), len(removed)), (0, 0))

    def test_an_action_without_an_item_asks_nothing(self):
        server, session = make_server()

        root = server.query('/actions/addToWatchlist')

        self.assertEqual((len(root), session.calls), (0, []))
        self.assertTrue(logged('not mapped yet: /actions/addToWatchlist'))


class FavoriteTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_whether_an_item_is_a_favorite(self):
        key = f'GET /api/v2/favorites/{MOVIE["content_id"]}/membership'
        for answer, expected in (
            ({'is_member': True}, True),
            ({'is_member': False}, False),
            ({}, False),
            (problem(500, 'internal_error'), None),
        ):
            with self.subTest(answer=answer):
                server, _ = make_server({key: answer})

                self.assertIs(server.isFavorite(tile(server, MOVIE)), expected)

    def test_see_more_of_favorites(self):
        server, session = make_server({'GET /api/v2/favorites': page([movie(4), series(2)])})

        root = server.query('/hubs/silo/favorites', offset=0, limit=50)

        self.assertEqual(([e.get('ratingKey') for e in root], root.get('totalSize')), (['movie-4', 'series-2'], '2'))
        self.assertEqual(session.asked('GET /api/v2/favorites'), [{'limit': 200}])
