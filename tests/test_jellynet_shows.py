"""
A show's seasons and episodes from Jellyfin: /library/metadata/<id>/children answered for a show (its seasons), a
season (its episodes, paged) or a collection (its items), and /library/metadata/<show>/allLeaves (every episode).
The item's type is looked up once and then remembered from what the server has already answered.
"""

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import boxset, episode, jid, make_server, movie, page, season, series, user_data

SERIES_ID = jid(10)
SEASON_1 = jid(11)
SEASON_2 = jid(12)


def episodes(season_id, count, season_number=1, first=1):
    return [
        episode(jid(1000 + season_number * 100 + n), SERIES_ID, season_id, n, season_number=season_number)
        for n in range(first, first + count)
    ]


class SeasonsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_show_lists_its_seasons_with_watched_counts(self):
        server, session = make_server(
            {
                f'GET /Items/{SERIES_ID}': series(SERIES_ID),
                f'GET /Shows/{SERIES_ID}/Seasons': page(
                    [
                        season(SEASON_1, SERIES_ID, 1, ChildCount=10, UserData=user_data(UnplayedItemCount=0)),
                        season(SEASON_2, SERIES_ID, 2, ChildCount=8, UserData=user_data(UnplayedItemCount=8)),
                    ]
                ),
            }
        )

        root = server.query(f'/library/metadata/{SERIES_ID}/children')

        rows = [
            (d.tag, d.get('type'), d.get('index'), d.get('leafCount'), d.get('viewedLeafCount'), d.get('key'))
            for d in root
        ]
        self.assertEqual(
            rows,
            [
                ('Directory', 'season', '1', '10', '10', f'/library/metadata/{SEASON_1}/children'),
                ('Directory', 'season', '2', '8', '0', f'/library/metadata/{SEASON_2}/children'),
            ],
        )
        self.assertEqual(root[0].get('parentRatingKey'), SERIES_ID)
        self.assertEqual(root.get('totalSize'), '2')
        self.assertEqual(session.asked(f'GET /Shows/{SERIES_ID}/Seasons')[0]['enableUserData'], 'true')

    def test_the_item_type_is_looked_up_once(self):
        server, session = make_server(
            {
                f'GET /Items/{SERIES_ID}': series(SERIES_ID),
                f'GET /Shows/{SERIES_ID}/Seasons': page([season(SEASON_1, SERIES_ID, 1)]),
            }
        )

        server.query(f'/library/metadata/{SERIES_ID}/children')
        server.query(f'/library/metadata/{SERIES_ID}/children')

        self.assertEqual(len(session.asked(f'GET /Items/{SERIES_ID}')), 1)
        self.assertEqual(len(session.asked(f'GET /Shows/{SERIES_ID}/Seasons')), 2)

    def test_a_season_seen_in_the_season_list_needs_no_lookup(self):
        server, session = make_server(
            {
                f'GET /Items/{SERIES_ID}': series(SERIES_ID),
                f'GET /Shows/{SERIES_ID}/Seasons': page([season(SEASON_1, SERIES_ID, 1)]),
                f'GET /Shows/{SERIES_ID}/Episodes': page(episodes(SEASON_1, 3)),
            }
        )
        server.query(f'/library/metadata/{SERIES_ID}/children')

        root = server.query(f'/library/metadata/{SEASON_1}/children')

        self.assertEqual([v.get('index') for v in root], ['1', '2', '3'])
        self.assertEqual(session.asked(f'GET /Items/{SEASON_1}'), [])
        self.assertEqual(session.asked(f'GET /Shows/{SERIES_ID}/Episodes')[0]['seasonId'], SEASON_1)

    def test_seasons_missing_their_show_link_are_filled_in(self):
        bare = {'Id': SEASON_1, 'Name': 'Specials', 'IndexNumber': 0}
        server, _ = make_server(
            {
                f'GET /Items/{SERIES_ID}': series(SERIES_ID),
                f'GET /Shows/{SERIES_ID}/Seasons': {'Items': [bare, 'junk']},
            }
        )

        root = server.query(f'/library/metadata/{SERIES_ID}/children')

        self.assertEqual([(d.get('type'), d.get('parentRatingKey')) for d in root], [('season', SERIES_ID)])


class EpisodesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def season_server(self, answer):
        return make_server(
            {
                f'GET /Items/{SEASON_1}': season(SEASON_1, SERIES_ID, 1),
                f'GET /Shows/{SERIES_ID}/Episodes': answer,
            }
        )

    def test_a_season_pages_its_episodes(self):
        server, session = self.season_server(page(episodes(SEASON_1, 2, first=3), total=10))

        root = server.query(f'/library/metadata/{SEASON_1}/children?X-Plex-Container-Start=2&X-Plex-Container-Size=2')

        self.assertEqual([v.get('index') for v in root], ['3', '4'])
        self.assertEqual((root.get('totalSize'), root.get('offset')), ('10', '2'))
        asked = session.asked(f'GET /Shows/{SERIES_ID}/Episodes')[0]
        self.assertEqual((asked['startIndex'], asked['limit'], asked['seasonId']), (2, 2, SEASON_1))

    def test_the_first_page_starts_at_zero(self):
        server, session = self.season_server(page(episodes(SEASON_1, 2), total=10))

        server.query(f'/library/metadata/{SEASON_1}/children', limit=2)

        asked = session.asked(f'GET /Shows/{SERIES_ID}/Episodes')[0]
        self.assertEqual((asked['startIndex'], asked['limit']), (0, 2))

    def test_a_count_only_request_asks_for_no_items(self):
        server, session = self.season_server(page([], total=24))

        root = server.query(f'/library/metadata/{SEASON_1}/children?X-Plex-Container-Size=0')

        self.assertEqual((len(root), root.get('totalSize')), (0, '24'))
        self.assertEqual(session.asked(f'GET /Shows/{SERIES_ID}/Episodes')[0]['limit'], 0)

    def test_episodes_carry_their_versions_for_playback(self):
        server, _ = self.season_server(page(episodes(SEASON_1, 1)))

        root = server.query(f'/library/metadata/{SEASON_1}/children')

        self.assertEqual(root[0].get('type'), 'episode')
        self.assertEqual(root[0].get('parentRatingKey'), SEASON_1)
        self.assertEqual(root[0].get('grandparentRatingKey'), SERIES_ID)

    def test_a_season_whose_show_is_unknown_has_no_episodes(self):
        server, session = make_server({f'GET /Items/{SEASON_1}': {'Id': SEASON_1, 'Type': 'Season'}})

        root = server.query(f'/library/metadata/{SEASON_1}/children')

        self.assertEqual(len(root), 0)
        self.assertEqual(session.asked(f'GET /Shows/{SERIES_ID}/Episodes'), [])

    def test_all_leaves_lists_every_episode_of_the_show(self):
        server, session = make_server(
            {f'GET /Shows/{SERIES_ID}/Episodes': page(episodes(SEASON_1, 2) + episodes(SEASON_2, 1, 2))}
        )

        root = server.query(f'/library/metadata/{SERIES_ID}/allLeaves')

        self.assertEqual([(v.get('parentIndex'), v.get('index')) for v in root], [('1', '1'), ('1', '2'), ('2', '1')])
        self.assertNotIn('seasonId', session.asked(f'GET /Shows/{SERIES_ID}/Episodes')[0])

    def test_episodes_seen_teach_the_server_their_season_and_show(self):
        server, session = make_server(
            {
                f'GET /Shows/{SERIES_ID}/Episodes': page(episodes(SEASON_1, 1)),
                f'GET /Shows/{SERIES_ID}/Seasons': page([season(SEASON_1, SERIES_ID, 1)]),
            }
        )
        server.query(f'/library/metadata/{SERIES_ID}/allLeaves')

        server.query(f'/library/metadata/{SEASON_1}/children')
        server.query(f'/library/metadata/{SERIES_ID}/children')

        self.assertFalse([c for c in session.calls if c['path'] in (f'/Items/{SEASON_1}', f'/Items/{SERIES_ID}')])

    def test_a_failing_season_answers_nothing(self):
        server, _ = self.season_server(problem(500, 'Internal Server Error'))

        self.assertIsNone(server.query(f'/library/metadata/{SEASON_1}/children'))


class CollectionChildrenTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_collection_lists_its_items(self):
        collection_id = jid(70)
        server, session = make_server(
            {
                f'GET /Items/{collection_id}': boxset(collection_id),
                'GET /Items': page([movie(jid(71), 'One'), movie(jid(72), 'Two')]),
            }
        )

        root = server.query(f'/library/metadata/{collection_id}/children')

        self.assertEqual([v.get('title') for v in root], ['One', 'Two'])
        self.assertEqual(session.asked('GET /Items')[0]['parentId'], collection_id)

    def test_the_collection_route_lists_the_same_items(self):
        collection_id = jid(70)
        server, session = make_server({'GET /Items': page([movie(jid(71), 'One')], total=5)})

        root = server.query(f'/library/collections/{collection_id}/children?sort=year:desc')

        self.assertEqual((len(root), root.get('totalSize')), (1, '5'))
        asked = session.asked('GET /Items')[0]
        self.assertEqual(
            (asked['parentId'], asked['sortBy'], asked['sortOrder']), (collection_id, 'ProductionYear', 'Descending')
        )

    def test_children_of_a_movie_are_empty(self):
        server, _ = make_server({f'GET /Items/{jid(1)}': movie(jid(1))})

        self.assertEqual(len(server.query(f'/library/metadata/{jid(1)}/children')), 0)
