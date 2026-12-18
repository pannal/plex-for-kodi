"""
Search on Jellyfin (decision D20: this server's libraries only): /hubs/search answered from GET /Items?searchTerm=...
as one Plex hub per kind (films, shows, episodes, collections) in the order the server ranked them, each capped at the
count asked, and GET /Persons?searchTerm=... as a People hub whose entries open the person screen.
"""

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import boxset, episode, jid, make_server, movie, page, series, view


def person(number, name, tag='face'):
    return {'Id': jid(number), 'Name': name, 'Type': 'Person', 'ImageTags': {'Primary': tag} if tag else {}}


TITLES = [
    series(jid(1), 'Alpha Show'),
    movie(jid(2), 'Alpha Movie'),
    episode(jid(3), jid(1), jid(4), 1, Name='Alpha Episode'),
    movie(jid(5), 'Alpha Movie 2'),
    boxset(jid(6), 'Alpha Collection'),
    {'Id': jid(7), 'Type': 'MusicAlbum', 'Name': 'Alpha Album'},
]


class SearchTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def search(self, path, items=TITLES, people=(), routes=None, **query_kwargs):
        all_routes = {'GET /Items': page(items), 'GET /Persons': page(list(people))}
        all_routes.update(routes or {})
        server, session = make_server(all_routes)
        return server.query(path, **query_kwargs), server, session

    def test_titles_group_into_hubs_in_ranked_order(self):
        root, _, _ = self.search('/hubs/search?query=alpha', people=[person(20, 'Alpha Actor')])

        self.assertEqual(
            [(hub.get('type'), hub.get('title'), [i.get('title') or i.get('tag') for i in hub]) for hub in root],
            [
                ('show', 'Shows', ['Alpha Show']),
                ('movie', 'Movies', ['Alpha Movie', 'Alpha Movie 2']),
                ('episode', 'Episodes', ['Alpha Episode']),
                ('actor', 'People', ['Alpha Actor']),
            ],
        )

    def test_the_default_search_asks_for_films_shows_and_episodes(self):
        _, _, session = self.search('/hubs/search?query=%20alpha%20')

        asked = session.asked('GET /Items')[0]
        self.assertEqual(
            (asked['searchTerm'], asked['includeItemTypes'], asked['recursive'], asked['limit']),
            ('alpha', 'Movie,Series,Episode', 'true', 100),
        )
        self.assertEqual(session.asked('GET /Persons')[0]['searchTerm'], 'alpha')

    def test_each_hub_is_capped_at_the_count_asked(self):
        films = [movie(jid(100 + n), f'Film {n}') for n in range(5)]
        root, _, _ = self.search('/hubs/search?query=film&limit=2', items=films)

        (hub,) = root
        self.assertEqual([i.get('title') for i in hub], ['Film 0', 'Film 1'])

    def test_people_open_the_person_screen(self):
        root, server, session = self.search(
            '/hubs/search?query=sam',
            items=[],
            people=[person(20, 'Sam One'), person(21, 'Sam Two', tag=None), {'Id': jid(22)}],
            routes={'GET /Persons/Sam%20One': person(20, 'Sam One')},
        )

        (hub,) = root
        self.assertEqual(
            [(d.get('tagType'), d.get('tag'), d.get('id'), d.get('thumb')) for d in hub],
            [
                ('actor', 'Sam One', jid(20), f'/Items/{jid(20)}/Images/Primary?tag=face'),
                ('actor', 'Sam Two', jid(21), None),
            ],
        )
        server.query(f'/library/people/{jid(20)}')
        self.assertEqual(len(session.asked('GET /Persons/Sam%20One')), 1)

    def test_a_blank_search_asks_nothing(self):
        root, _, session = self.search('/hubs/search?query=%20')

        self.assertEqual((len(root), session.calls), (0, []))

    def test_a_failed_title_search_still_lists_people(self):
        root, _, _ = self.search(
            '/hubs/search?query=sam',
            people=[person(20, 'Sam One')],
            routes={'GET /Items': problem(500, 'Internal Server Error')},
        )

        self.assertEqual([hub.get('type') for hub in root], ['actor'])

    def test_a_refused_session_fails_the_search(self):
        root, _, _ = self.search('/hubs/search?query=sam', routes={'GET /Items': problem(401, 'Unauthorized')})

        self.assertIsNone(root)

    def test_a_search_inside_one_library_asks_for_its_parent(self):
        _, _, session = self.search('/hubs/search?query=alpha&contentDirectoryID=' + jid(90))

        self.assertEqual(session.asked('GET /Items')[0]['parentId'], jid(90))


class ScopedSearchTest(KodiTestCase):
    """server.hubs(search_query=..., section_ids=...): the search screen's type filter and library filter."""

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def scoped(self, section_ids, items=TITLES, people=()):
        server, session = make_server(
            {
                'GET /UserViews': page(
                    [
                        view(jid(90), 'Films', 'movies'),
                        view(jid(91), 'TV', 'tvshows'),
                        view(jid(92), 'Collections', 'boxsets'),
                        view(jid(93), 'Everything'),
                    ]
                ),
                'GET /Items': page(items),
                'GET /Persons': page(list(people)),
            }
        )
        server.query('/library/sections')
        hubs = server.hubs(search_query='alpha', count=10, section_ids=section_ids)
        return hubs, session

    def asked_types(self, session):
        return session.asked('GET /Items')[0]['includeItemTypes'] if session.asked('GET /Items') else None

    def test_type_filters(self):
        cases = [
            ('movie', 'Movie', False),
            ('shows', 'Series,Episode', False),
            ('collections', 'BoxSet', False),
            ('people', None, True),
            ('all', 'Movie,Series,Episode', True),
        ]
        for token, item_types, people in cases:
            with self.subTest(token=token):
                _, session = self.scoped([token], people=[person(20, 'Alpha Actor')])
                self.assertEqual(self.asked_types(session), item_types)
                self.assertEqual(bool(session.asked('GET /Persons')), people)

    def test_one_type_asks_for_exactly_the_count(self):
        _, session = self.scoped(['movie'])

        self.assertEqual(session.asked('GET /Items')[0]['limit'], 10)

    def test_libraries_by_kind(self):
        cases = [
            ([jid(90)], 'Movie', jid(90)),
            ([jid(91)], 'Series,Episode', jid(91)),
            ([jid(92)], 'BoxSet', jid(92)),
            ([jid(93)], 'Movie,Series,Episode', jid(93)),
            ([jid(90), jid(91)], 'Movie,Series,Episode', None),
        ]
        for section_ids, item_types, parent in cases:
            with self.subTest(section_ids=section_ids):
                _, session = self.scoped(section_ids)
                asked = session.asked('GET /Items')[0]
                self.assertEqual((asked['includeItemTypes'], asked.get('parentId')), (item_types, parent))

    def test_results_become_plex_hubs(self):
        hubs, _ = self.scoped(None, people=[person(20, 'Alpha Actor')])

        self.assertEqual([hub.type for hub in hubs], ['show', 'movie', 'episode', 'actor'])
        self.assertEqual([item.title for item in hubs[1].items], ['Alpha Movie', 'Alpha Movie 2'])

    def test_no_results_mean_no_hubs(self):
        hubs, _ = self.scoped(None, items=[])

        self.assertEqual(hubs, [])
