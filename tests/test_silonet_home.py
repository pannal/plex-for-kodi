"""
Silo's Home through SiloServer.hubs(): rows in the order of GET /api/v2/home/layout, the first ones' items with the
layout and the rest (or a row Silo cut short) from /api/v2/home/sections/{id}/items, asked at once; item limits only
when /api/v2/home/capabilities offers them; Favorites last; and a Home row's See more.
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import card, make_server, movie, page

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
                ('silo.favorites.favorites', 'Favorites', ['movie-9'], '1', 2),
            ],
        )
        self.assertEqual([h.get('key') for h in hubs][1:], ['/hubs/silo/2', '/hubs/silo/3', '/hubs/silo/favorites'])

    def test_row_items_carry_their_clear_logo(self):
        # Silo's artwork links are signed: the logo keeps its exp and sig, or Silo answers 404
        logo = '/api/v2/artwork/tmdb/movies/1/logo/original.x.webp?exp=2000000000&sig=bWFkZS11cC1zaWc'
        show_logo = '/api/v2/artwork/tmdb/tv/7/logo/original.y.webp?exp=2000000000&sig=bWFkZS11cC1zaWc'
        new_episode = card('episode-7-1-2', 'episode', 'Episode 2', series_id='series-7', logo_url=show_logo)
        layout = dict(
            LAYOUT,
            included_sections=[
                {'id': '1', 'items': [movie(1, logo_url=logo), new_episode, movie(3)], 'has_more': False}
            ],
        )
        server, _ = make_server(routes(**{'GET /api/v2/home/layout': layout}))

        hub = server.hubs(count=10)[0]

        self.assertEqual([item.clearLogo for item in hub.items], [logo, show_logo, None])

    def test_row_items_carry_overview_and_content_rating(self):
        film = movie(1, 'Eragon', overview='A farm boy finds a dragon egg.', content_rating='PG')
        ep = card(
            'episode-7-1-2', 'episode', 'Episode 2',
            series_id='series-7', overview='Ghost mystery begins.', content_rating='TV-Y7',
        )
        layout = dict(
            LAYOUT,
            included_sections=[{'id': '1', 'items': [film, ep], 'has_more': False}],
        )
        server, _ = make_server(routes(**{'GET /api/v2/home/layout': layout}))

        hub = server.hubs(count=10)[0]

        self.assertEqual(
            [(item.summary, item.contentRating) for item in hub.items],
            [('A farm boy finds a dragon egg.', 'PG'), ('Ghost mystery begins.', 'TV-Y7')],
        )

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

    def test_rows_name_the_shape_silos_own_app_gives_them(self):
        # Silo's web app draws Continue Watching and Next Up wide and every other row as posters (Home's "Server's own"
        # row style, lib/row_style.py)
        layout = dict(
            LAYOUT, sections=LAYOUT['sections'] + [{'id': '4', 'section_type': 'next_up', 'title': 'Next Up'}]
        )
        server, _ = make_server(
            routes(**{'GET /api/v2/home/layout': layout, 'GET /api/v2/home/sections/4/items': {'items': [movie(6)]}})
        )

        self.assertEqual(
            [(hub.title, hub.cardShape) for hub in server.hubs(count=10)],
            [
                ('Continue Watching', 'ar16x9'),
                ('Recently Added', 'poster'),
                ('Drama', 'poster'),
                ('Next Up', 'ar16x9'),
                ('Favorites', 'poster'),
            ],
        )

    def test_limits_never_past_what_silo_offers(self):
        server, session = make_server(routes())

        server.hubs(count=80)

        self.assertEqual(session.asked('GET /api/v2/home/layout'), [{'include_items': 3, 'item_limit': 50}])
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [{'item_limit': 50}])

    def test_a_rows_item_limit_goes_by_row_item_limit_max(self):
        # getHomeSectionItems takes item_limit up to row_item_limit_max (HomeCapabilities);
        # section_item_limit_max is listHomeSections' and listLibrarySections'
        server, session = make_server(
            routes(**{'GET /api/v2/home/capabilities': {'include_items_max': 3, 'section_item_limit_max': 100}})
        )

        server.hubs(count=10)

        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [None])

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

    def test_continue_watching_scrolls_on_to_its_next_page(self):
        # Home's infinite scroll (Hub.extend) asks for the next page in the row's path, not as offset/limit
        films = [movie(n) for n in range(1, 5)]
        layout = {
            'sections': [{'id': '1', 'section_type': 'continue_watching', 'title': 'Continue Watching'}],
            'included_sections': [{'id': '1', 'items': films[:2], 'has_more': True, 'total_count': 4}],
        }
        server, _ = make_server(
            routes(**{'GET /api/v2/home/layout': layout, 'GET /api/v2/home/sections/1/items': {'items': films}})
        )
        row = next(hub for hub in server.hubs(count=2) if hub.hubIdentifier == 'continueWatching')

        nextPage = row.extend(start=2, size=2)

        self.assertEqual([item.ratingKey for item in nextPage], ['movie-3', 'movie-4'])
        self.assertFalse(row.more)  # the last page: Home stops asking

    def test_favorites_without_total_count_keeps_paging_after_reset(self):
        # HomeWindow._showHub() calls hub.reset(), which recalculates more from offset + size < totalSize
        films = [movie(n) for n in range(1, 6)]

        def favorites(params):
            return page(films[: params['limit']], has_more=params['limit'] < len(films))

        server, _ = make_server(routes(**{'GET /api/v2/favorites': favorites}))
        row = next(hub for hub in server.hubs(count=2) if hub.hubIdentifier == 'silo.favorites.favorites')

        row.reset()

        self.assertTrue(row.more.asBool())
        page2 = row.extend(start=2, size=2)
        self.assertEqual([item.ratingKey for item in page2], ['movie-3', 'movie-4'])
        self.assertTrue(row.more.asBool())
        page3 = row.extend(start=4, size=2)
        self.assertEqual([item.ratingKey for item in page3], ['movie-5'])
        self.assertFalse(row.more.asBool())

    def test_a_row_advertises_only_retrievable_pages_without_a_limit_capability(self):
        # No item_limit sent (no row_item_limit_max): Silo answers the row's own limit of cards with its total_count,
        # and no has_more, which it sends only when the request carried item_limit
        layout = dict(
            LAYOUT,
            included_sections=[{'id': '1', 'items': [movie(1)]}, {'id': '2', 'items': [movie(2)], 'total_count': 30}],
        )
        server, _ = make_server(
            routes(
                **{
                    'GET /api/v2/home/capabilities': {},
                    'GET /api/v2/home/layout': layout,
                    'GET /api/v2/home/sections/2/items': {'items': [movie(2)], 'total_count': 30},
                }
            )
        )
        row = next(hub for hub in server.hubs(count=10) if hub.hubIdentifier == 'silo.2.recently_added')

        row.reset()

        self.assertEqual(row.totalSize, 1)
        self.assertFalse(row.more.asBool())

    def test_a_home_row_can_page_past_the_explicit_limit_if_its_own_limit_is_larger(self):
        films = [movie(n) for n in range(1, 56)]
        layout = {
            'sections': [{'id': '1', 'section_type': 'continue_watching', 'title': 'Continue Watching'}],
            'included_sections': [{'id': '1', 'items': films[:50], 'has_more': True, 'total_count': 55}],
        }

        def section(params):
            limit = params['item_limit'] if params else 55
            return {'items': films[:limit], 'total_count': 55}

        server, _ = make_server(
            routes(**{'GET /api/v2/home/layout': layout, 'GET /api/v2/home/sections/1/items': section})
        )
        row = next(hub for hub in server.hubs(count=50) if hub.hubIdentifier == 'continueWatching')
        row.reset()
        self.assertTrue(row.more.asBool())

        page = row.extend(start=50, size=10)

        self.assertEqual([item.ratingKey for item in page], [f'movie-{n}' for n in range(51, 56)])
        self.assertFalse(row.more.asBool())

    def test_row_without_more_ends_after_reset(self):
        # Rows with has_more=False (or omitted) and no total_count stay finished after hub.reset()
        layout = dict(
            LAYOUT,
            included_sections=[
                {
                    'id': '1',
                    'items': [movie(1), card('book-1', 'audiobook', 'A Book')],
                    'has_more': False,
                    'total_count': 2,
                },
            ],
        )
        server, _ = make_server(
            routes(**{'GET /api/v2/home/layout': layout, 'GET /api/v2/favorites': page([movie(9)], has_more=False)})
        )
        hubs = {hub.hubIdentifier: hub for hub in server.hubs(count=10)}

        for hub_id in ('continueWatching', 'silo.3.genre', 'silo.favorites.favorites'):
            with self.subTest(hub_id=hub_id):
                hubs[hub_id].reset()
                self.assertFalse(hubs[hub_id].more.asBool())


class SeeMoreTest(KodiTestCase):
    def test_a_home_rows_items(self):
        server, session = make_server(routes())

        chunk = server.query('/hubs/silo/2', offset=1, limit=1)

        self.assertEqual(([e.get('ratingKey') for e in chunk], chunk.get('totalSize')), (['movie-3'], '3'))
        self.assertEqual(session.asked('GET /api/v2/home/sections/2/items'), [None])

    def test_without_capabilities(self):
        server, session = make_server(routes(**{'GET /api/v2/home/capabilities': {}}))

        root = server.query('/hubs/silo/3')

        self.assertEqual((len(root), root.get('totalSize')), (1, '1'))
        self.assertEqual(session.asked('GET /api/v2/home/sections/3/items'), [None])
