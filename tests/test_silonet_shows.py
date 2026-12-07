"""
A Silo show's seasons and episodes through SiloServer.query(): /library/metadata/<id>/children (a series' seasons
from /catalog/series/{id}/seasons, a season's episodes from /catalog/items/{id}/episodes), every episode of a show
(allLeaves, season by season, paged) and an episode tile's season by number.
"""

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import episode, episode_file, make_server, movie, season, series

SHOW = series(1, 'Harbor Lights', backdrop_url='/api/v2/artwork/series-1/b.x')
SEASON_DETAIL = {
    'content_id': 'season-1-2',
    'type': 'season',
    'title': 'Season 2',
    'season_number': 2,
    'poster_url': '/api/v2/artwork/season-1-2/p.x',
    'series_id': 'series-1',
    'series_title': 'Harbor Lights',
    'backdrop_url': '/api/v2/artwork/series-1/b.x',
}


def routes(**extra):
    found = {
        'GET /api/v2/catalog/items/series-1': SHOW,
        'GET /api/v2/catalog/items/season-1-2': SEASON_DETAIL,
        'GET /api/v2/catalog/items/movie-1': movie(1),
        'GET /api/v2/catalog/series/series-1/seasons': {
            'items': [season(1, 1, watched=10, unplayed=0), season(1, 2, watched=3, unplayed=7, overview='Year two.')]
        },
        'GET /api/v2/catalog/items/season-1-1/episodes': {'items': [episode(1, 1, n) for n in (1, 2, 3)]},
        'GET /api/v2/catalog/items/season-1-2/episodes': {
            'items': [
                episode(
                    1,
                    2,
                    1,
                    overview='It starts.',
                    files=[episode_file('f1', '2160p', hdr=True), episode_file('f2', '720p')],
                ),
                episode(1, 2, 2, files=[]),
                {'title': 'No id'},
            ]
        },
    }
    found.update(extra)
    return found


class SeasonsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_series_seasons(self):
        server, _ = make_server(routes())

        root = server.query('/library/metadata/series-1/children')

        self.assertEqual(
            [
                (d.tag, d.get('type'), d.get('ratingKey'), d.get('index'), d.get('leafCount'), d.get('viewedLeafCount'))
                for d in root
            ],
            [
                ('Directory', 'season', 'season-1-1', '1', '10', '10'),
                ('Directory', 'season', 'season-1-2', '2', '10', '3'),
            ],
        )
        second = root[1]
        self.assertEqual(
            (
                second.get('key'),
                second.get('parentRatingKey'),
                second.get('parentTitle'),
                second.get('summary'),
                second.get('parentThumb'),
                second.get('art'),
            ),
            (
                '/library/metadata/season-1-2/children',
                'series-1',
                'Harbor Lights',
                'Year two.',
                '/api/v2/artwork/series-1/p.x',
                '/api/v2/artwork/series-1/b.x',
            ),
        )

    def test_plexnets_show_lists_them(self):
        server, _ = make_server(routes())

        show = server.getObject('/library/metadata/series-1')

        self.assertEqual([(s.title, s.index.asInt()) for s in show.seasons()], [('Season 1', 1), ('Season 2', 2)])

    def test_a_seasons_episodes(self):
        server, _ = make_server(routes())

        root = server.query('/library/metadata/season-1-2/children')

        self.assertEqual(
            [(v.get('ratingKey'), v.get('index')) for v in root], [('episode-1-2-1', '1'), ('episode-1-2-2', '2')]
        )
        first = root[0]
        self.assertEqual(
            {
                k: first.get(k)
                for k in (
                    'type',
                    'thumb',
                    'summary',
                    'parentRatingKey',
                    'parentIndex',
                    'parentTitle',
                    'grandparentRatingKey',
                    'grandparentTitle',
                    'duration',
                )
            },
            {
                'type': 'episode',
                'thumb': '/api/v2/artwork/episode-1-2-1/still.x',
                'summary': 'It starts.',
                'parentRatingKey': 'season-1-2',
                'parentIndex': '2',
                'parentTitle': 'Season 2',
                'grandparentRatingKey': 'series-1',
                'grandparentTitle': 'Harbor Lights',
                'duration': '2700000',
            },
        )
        self.assertEqual(
            [(m.get('id'), m.get('videoResolution'), m.find('Part').get('key')) for m in first.findall('Media')],
            [('f1', '4k', '/library/parts/f1/file'), ('f2', '720', '/library/parts/f2/file')],
        )
        self.assertEqual(root[1].findall('Media'), [])

    def test_a_movie_has_no_children(self):
        server, session = make_server(routes())

        root = server.query('/library/metadata/movie-1/children')

        self.assertEqual((len(root), len(session.calls)), (0, 1))

    def test_a_season_by_number(self):
        server, _ = make_server(routes(**{'GET /api/v2/catalog/series/series-1/seasons/2': season(1, 2)}))

        root = server.query('/library/metadata/series-1/season/2')

        self.assertEqual(
            [(d.get('ratingKey'), d.get('parentRatingKey'), d.get('index')) for d in root],
            [('season-1-2', 'series-1', '2')],
        )

    def test_a_season_silo_doesnt_have(self):
        server, _ = make_server({'GET /api/v2/catalog/series/series-1/seasons/9': {}})

        self.assertEqual(len(server.query('/library/metadata/series-1/season/9')), 0)

    def test_a_failed_answer_is_none(self):
        server, _ = make_server({'GET /api/v2/catalog/items/series-1': problem(404, 'not_found')})

        self.assertIsNone(server.query('/library/metadata/series-1/children'))


class AllEpisodesTest(KodiTestCase):
    def test_every_episode_season_by_season(self):
        server, _ = make_server(routes())

        root = server.query('/library/metadata/series-1/allLeaves')

        self.assertEqual(
            [e.get('ratingKey') for e in root],
            ['episode-1-1-1', 'episode-1-1-2', 'episode-1-1-3', 'episode-1-2-1', 'episode-1-2-2'],
        )
        self.assertEqual(root.get('totalSize'), '5')
        self.assertEqual([e.get('parentRatingKey') for e in root][2:4], ['season-1-1', 'season-1-2'])

    def test_a_page_of_them_and_the_count(self):
        server, _ = make_server(routes())

        chunk = server.query('/library/metadata/series-1/allLeaves', offset=2, limit=2)
        count = server.query('/library/metadata/series-1/allLeaves', limit=0)

        self.assertEqual(
            ([e.get('ratingKey') for e in chunk], chunk.get('totalSize')), (['episode-1-1-3', 'episode-1-2-1'], '5')
        )
        self.assertEqual((len(count), count.get('totalSize')), (0, '5'))

    def test_a_season_without_an_id_is_skipped(self):
        server, session = make_server(
            routes(**{'GET /api/v2/catalog/series/series-1/seasons': {'items': [{'season_number': 0}, season(1, 1)]}})
        )

        root = server.query('/library/metadata/series-1/allLeaves')

        self.assertEqual(len(root), 3)
        self.assertEqual(len(session.asked('GET /api/v2/catalog/items/season-1-1/episodes')), 1)

    def test_only_a_series_has_them(self):
        server, session = make_server(routes())

        root = server.query('/library/metadata/season-1-2/allLeaves')

        self.assertEqual((len(root), len(session.calls)), (0, 1))
