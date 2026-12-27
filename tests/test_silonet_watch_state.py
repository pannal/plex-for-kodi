"""
Watched state on Silo through SiloServer.query(): Mark as played and unplayed (/:/scrobble, /:/unscrobble, as plexnet
Video.markWatched() and markUnwatched() send them) are POST and DELETE /api/v2/watched/{id}, and Remove from Continue
Watching clears the resume position (DELETE /api/v2/progress/{id}/position).
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import card, make_server, movie


def _hub_item(section_type, item_data, routes):
    layout = {
        'sections': [{'id': '1', 'section_type': section_type, 'title': 'Row'}],
        'included_sections': [{'id': '1', 'items': [item_data], 'has_more': False}],
    }
    all_routes = {
        'GET /api/v2/home/capabilities': {'include_items_max': 4},
        'GET /api/v2/home/layout': layout,
        'GET /api/v2/favorites': {'items': [], 'page': {'has_more': False}},
        f'GET /api/v2/catalog/items/{item_data["content_id"]}': item_data,
    }
    all_routes.update(routes)
    server, session = make_server(all_routes)
    hub = server.hubs(count=10)[0]
    session.calls.clear()
    return hub.items[0], session


class WatchStateTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_each_action_and_its_request(self):
        cases = [
            ('/:/scrobble?key=movie-1&identifier=com.plexapp.plugins.library', 'POST', '/api/v2/watched/movie-1'),
            ('/:/unscrobble?key=series-1&identifier=com.plexapp.plugins.library', 'DELETE', '/api/v2/watched/series-1'),
            (
                '/actions/removeFromContinueWatching?ratingKey=episode-1',
                'DELETE',
                '/api/v2/progress/episode-1/position',
            ),
        ]
        for path, method, silo in cases:
            with self.subTest(path=path):
                server, session = make_server({f'{method} {silo}': None})

                root = server.query(path, method='put')

                self.assertEqual([(c['method'], c['path']) for c in session.calls], [(method, silo)])
                self.assertEqual(len(root), 0)

    def test_no_item_asks_nothing(self):
        server, session = make_server()

        root = server.query('/:/scrobble?identifier=com.plexapp.plugins.library')

        self.assertEqual((len(root), session.calls), (0, []))

    def test_a_refused_change_is_none(self):
        server, _ = make_server({'POST /api/v2/watched/movie-1': problem(403, 'forbidden')})

        self.assertIsNone(server.query('/:/scrobble?key=movie-1'))
        self.assertTrue(any('/:/scrobble failed: 403 forbidden' in message for message, _ in ENV.log_lines))

    def test_remove_in_progress_movie_dismisses_continue_watching(self):
        stamp = '2026-12-10T12:00:00.000Z'
        item_data = movie(
            1,
            position_seconds=600,
            item_source='in_progress',
            progress_updated_at=stamp,
        )
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'PUT /api/v2/home/dismissals/continue_watching/movie-1': None},
        )

        item.removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/continue_watching/movie-1',
            {'progress_updated_at': stamp},
        ))

    def test_remove_in_progress_episode_dismisses_continue_watching(self):
        stamp = '2026-12-10T12:00:00.000Z'
        item_data = card(
            'episode-7-1-2',
            'episode',
            'Episode 2',
            series_id='series-7',
            position_seconds=300,
            item_source='in_progress',
            progress_updated_at=stamp,
        )
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'PUT /api/v2/home/dismissals/continue_watching/episode-7-1-2': None},
        )

        item.removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/continue_watching/episode-7-1-2',
            {'progress_updated_at': stamp},
        ))

    def test_remove_next_up_episode_in_continue_watching_dismisses_next_up(self):
        item_data = card(
            'episode-7-1-2',
            'episode',
            'Episode 2',
            series_id='series-7',
            item_source='next_up',
        )
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'PUT /api/v2/home/dismissals/next_up/episode-7-1-2': None},
        )

        item.removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/next_up/episode-7-1-2',
            {'series_id': 'series-7'},
        ))

    def test_remove_episode_on_separate_next_up_row_dismisses_next_up(self):
        item_data = card(
            'episode-7-1-2',
            'episode',
            'Episode 2',
            series_id='series-7',
            progress_updated_at='2026-12-10T12:00:00.000Z',
        )
        item, session = _hub_item(
            'next_up',
            item_data,
            {'PUT /api/v2/home/dismissals/next_up/episode-7-1-2': None},
        )

        item.removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/next_up/episode-7-1-2',
            {'series_id': 'series-7'},
        ))

    def test_remove_falls_back_to_clearing_position_when_server_lacks_dismissals(self):
        stamp = '2026-12-10T12:00:00.000Z'
        for status in (404, 405):
            with self.subTest(status=status):
                item_data = movie(1, position_seconds=600, item_source='in_progress', progress_updated_at=stamp)
                item, session = _hub_item(
                    'continue_watching',
                    item_data,
                    {
                        'PUT /api/v2/home/dismissals/continue_watching/movie-1': problem(status, 'not_found'),
                        'DELETE /api/v2/progress/movie-1/position': None,
                    },
                )

                item.removeFromContinueWatching()

                self.assertEqual(
                    [(c['method'], c['path']) for c in session.calls[:2]],
                    [
                        ('PUT', '/api/v2/home/dismissals/continue_watching/movie-1'),
                        ('DELETE', '/api/v2/progress/movie-1/position'),
                    ],
                )

    def test_remove_falls_back_to_clearing_position_without_dismissal_metadata(self):
        item_data = movie(1, position_seconds=600)
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'DELETE /api/v2/progress/movie-1/position': None},
        )

        item.removeFromContinueWatching()

        self.assertEqual(
            (session.calls[0]['method'], session.calls[0]['path']),
            ('DELETE', '/api/v2/progress/movie-1/position'),
        )

    def test_remove_does_not_fallback_on_permission_error(self):
        stamp = '2026-12-10T12:00:00.000Z'
        item_data = movie(1, position_seconds=600, item_source='in_progress', progress_updated_at=stamp)
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'PUT /api/v2/home/dismissals/continue_watching/movie-1': problem(403, 'forbidden')},
        )

        item.removeFromContinueWatching()

        self.assertEqual(
            [(c['method'], c['path']) for c in session.calls if c['method'] != 'GET'],
            [('PUT', '/api/v2/home/dismissals/continue_watching/movie-1')],
        )
        self.assertTrue(any('403 forbidden' in message for message, _ in ENV.log_lines))

    def test_remove_reloaded_next_up_row_keeps_next_up_surface(self):
        item_data = card(
            'episode-7-1-2',
            'episode',
            'Episode 2',
            series_id='series-7',
            progress_updated_at='2026-12-10T12:00:00.000Z',
        )
        layout = {
            'sections': [{'id': '4', 'section_type': 'next_up', 'title': 'Next Up'}],
            'included_sections': [{'id': '4', 'items': [item_data], 'has_more': False}],
        }
        server, session = make_server({
            'GET /api/v2/home/capabilities': {'include_items_max': 4},
            'GET /api/v2/home/layout': layout,
            'GET /api/v2/home/sections/4/items': {'items': [item_data]},
            'GET /api/v2/favorites': {'items': [], 'page': {'has_more': False}},
            'GET /api/v2/catalog/items/episode-7-1-2': item_data,
            'PUT /api/v2/home/dismissals/next_up/episode-7-1-2': None,
        })
        hub = server.hubs(count=10)[0]
        hub.reload()
        session.calls.clear()

        hub.items[0].removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/next_up/episode-7-1-2',
            {'series_id': 'series-7'},
        ))

    def test_remove_colon_item_id_keeps_clean_path(self):
        stamp = '2026-12-10T12:00:00.000Z'
        item_data = card(
            'movie:heat-1995',
            'movie',
            'Heat',
            position_seconds=600,
            item_source='in_progress',
            progress_updated_at=stamp,
        )
        item, session = _hub_item(
            'continue_watching',
            item_data,
            {'PUT /api/v2/home/dismissals/continue_watching/movie:heat-1995': None},
        )

        item.removeFromContinueWatching()

        put = session.calls[0]
        self.assertEqual((put['method'], put['path'], put['json']), (
            'PUT',
            '/api/v2/home/dismissals/continue_watching/movie:heat-1995',
            {'progress_updated_at': stamp},
        ))

    def test_remove_in_progress_episode_without_timestamp_clears_position_not_next_up(self):
        for extra in ({'item_source': 'in_progress'}, {'position_seconds': 300}):
            with self.subTest(**extra):
                item_data = card(
                    'episode-7-1-2',
                    'episode',
                    'Episode 2',
                    series_id='series-7',
                    **extra,
                )
                item, session = _hub_item(
                    'continue_watching',
                    item_data,
                    {'DELETE /api/v2/progress/episode-7-1-2/position': None},
                )

                item.removeFromContinueWatching()

                self.assertEqual(
                    (session.calls[0]['method'], session.calls[0]['path']),
                    ('DELETE', '/api/v2/progress/episode-7-1-2/position'),
                )
