"""
Silo's Home through SiloServer.hubs(): rows in the order of GET /api/v2/home/layout, the first ones' items with the
layout and the rest (or a row Silo cut short) from /api/v2/home/sections/{id}/items, asked at once; item limits only
when /api/v2/home/capabilities offers them; Favorites last; and a Home row's See more.
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import make_server, movie, page

CAPABILITIES = {'include_items_max': 3, 'row_item_limit_max': 50, 'section_item_limit_max': 100}
LAYOUT = {
    'sections': [
        {'id': '1', 'section_type': 'continue_watching', 'title': 'Continue Watching'},
        {'id': '2', 'section_type': 'recently_added', 'title': 'Recently Added'},
        {'id': '3', 'section_type': 'genre', 'title': 'Drama'},
    ],
    'included_sections': [
        {'id': '1', 'items': [movie(1)], 'has_more': False},
        {'id': '2', 'items': [movie(2)], 'has_more': True, 'total_count': 30},
    ],
}


def routes(**extra):
    found = {
        'GET /api/v2/home/capabilities': CAPABILITIES,
        'GET /api/v2/home/layout': LAYOUT,
        'GET /api/v2/home/sections/2/items': {
            'items': [movie(2), movie(3), movie(4)],
            'has_more': True,
            'total_count': 30,
        },
        'GET /api/v2/home/sections/3/items': {'items': [movie(5)]},
        'GET /api/v2/favorites': page([movie(9)], has_more=True),
    }
    found.update(extra)
    return found


def logged(text):
    return any(text in message for message, _ in ENV.log_lines)


class HomeRowsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_rows_in_silos_order_with_favorites_last(self):
        server, _ = make_server(routes())

        hubs = server.hubs(count=10, continue_watching_count=4)

        self.assertEqual(
            [(h.hubIdentifier, h.title, [i.ratingKey for i in h.items], str(h.get('more')), h.totalSize) for h in hubs],
            [
                ('continueWatching', 'Continue Watching', ['movie-1'], '0', 1),
                ('silo.2.recently_added', 'Recently Added', ['movie-2', 'movie-3', 'movie-4'], '1', 30),
                ('silo.3.genre', 'Drama', ['movie-5'], '0', 1),
                ('silo.favorites.favorites', 'Favorites', ['movie-9'], '1', 1),
            ],
        )
        self.assertEqual([h.get('key') for h in hubs][1:], ['/hubs/silo/2', '/hubs/silo/3', '/hubs/silo/favorites'])

    def test_only_rows_silo_cut_short_are_asked_again(self):
        server, session = make_server(routes())

        server.hubs(count=10, continue_watching_count=4)

        self.assertEqual(session.asked('GET /api/v2/home/layout'), [{'include_items': 3, 'item_limit': 10}])
        self.assertEqual(
            sorted(c['path'] for c in session.calls if c['path'].startswith('/api/v2/home/sections/')),
            ['/api/v2/home/sections/2/items', '/api/v2/home/sections/3/items'],
        )
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [{'item_limit': 10}])
        self.assertEqual(session.asked('GET /api/v2/favorites'), [{'limit': 10}])

    def test_limits_never_past_what_silo_offers(self):
        server, session = make_server(routes())

        server.hubs(count=80)

        self.assertEqual(session.asked('GET /api/v2/home/layout'), [{'include_items': 3, 'item_limit': 50}])
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [{'item_limit': 80}])

    def test_no_limits_without_capabilities(self):
        server, session = make_server(routes(**{'GET /api/v2/home/capabilities': {}}))

        server.hubs(count=10)

        self.assertEqual(session.asked('GET /api/v2/home/layout'), [None])
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [None])
        self.assertEqual(session.asked('GET /api/v2/favorites'), [{'limit': 10}])

    def test_capabilities_are_asked_once(self):
        server, session = make_server(routes())

        server.hubs(count=10)
        server.hubs(count=10)

        self.assertEqual(len(session.asked('GET /api/v2/home/capabilities')), 1)

    def test_failed_capabilities_are_asked_again(self):
        answers = [problem(503, 'unavailable'), CAPABILITIES]
        server, session = make_server(routes(**{'GET /api/v2/home/capabilities': lambda params: answers.pop(0)}))

        server.hubs(count=10)
        server.hubs(count=10)

        self.assertEqual(session.asked('GET /api/v2/home/layout'), [None, {'include_items': 3, 'item_limit': 10}])
        self.assertTrue(logged('home capabilities failed: 503 unavailable'))

    def test_a_failed_row_is_left_out(self):
        server, _ = make_server(routes(**{'GET /api/v2/home/sections/3/items': problem(500, 'internal_error')}))

        hubs = server.hubs(count=10)

        self.assertEqual([h.title for h in hubs], ['Continue Watching', 'Recently Added', 'Favorites'])
        self.assertTrue(logged('home row genre failed: 500 internal_error'))

    def test_a_failed_layout_has_no_rows(self):
        server, _ = make_server(routes(**{'GET /api/v2/home/layout': problem(503, 'unavailable')}))

        self.assertEqual(server.hubs(count=10), [])
        self.assertTrue(logged('home rows failed: 503 unavailable'))

    def test_no_favorites_row_without_favorites(self):
        for answer in (page([]), problem(500, 'internal_error')):
            with self.subTest(answer=answer):
                server, _ = make_server(routes(**{'GET /api/v2/favorites': answer}))

                self.assertNotIn('Favorites', [h.title for h in server.hubs(count=10)])

    def test_favorites_without_a_count(self):
        server, session = make_server(routes())

        server.hubs()

        self.assertEqual(session.asked('GET /api/v2/favorites'), [{'limit': 20}])


class SeeMoreTest(KodiTestCase):
    def test_a_home_rows_items(self):
        server, session = make_server(routes())

        chunk = server.query('/hubs/silo/2', offset=1, limit=1)

        self.assertEqual(([e.get('ratingKey') for e in chunk], chunk.get('totalSize')), (['movie-3'], '3'))
        self.assertEqual(session.asked('GET /api/v2/home/sections/2/items'), [{'item_limit': 100}])

    def test_without_capabilities(self):
        server, session = make_server(routes(**{'GET /api/v2/home/capabilities': {}}))

        root = server.query('/hubs/silo/3')

        self.assertEqual((len(root), root.get('totalSize')), (1, '1'))
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [None])
