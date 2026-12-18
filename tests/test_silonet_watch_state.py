"""
Watched state on Silo through SiloServer.query(): Mark as played and unplayed (/:/scrobble, /:/unscrobble, as plexnet
Video.markWatched() and markUnwatched() send them) are POST and DELETE /api/v2/watched/{id}, and Remove from Continue
Watching clears the resume position (DELETE /api/v2/progress/{id}/position).
"""

from kodienv import ENV

from .base import KodiTestCase
from .silonet_fakes import problem
from .silonet_items import make_server


class WatchStateTest(KodiTestCase):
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
