"""
SiloServer's own answers outside the translated paths: whether Silo sees the connection as local
(GET /api/v2/playback/connection), unmapped Plex paths, getObject(), absolute URLs for Silo's relative paths, and the
fixed Plex features a Silo server doesn't have.
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import BASE, make_server, movie


def logged(text):
    return sum(text in message for message, _ in ENV.log_lines)


class ConnectionTest(KodiTestCase):
    def test_what_silo_says_of_the_connection(self):
        cases = [
            ({'connection': 'local'}, True),
            ({'connection': 'remote'}, False),
            ({'connection': 'provider:tailscale'}, False),
            ({}, False),
            (None, False),
            (problem(503, 'unavailable'), False),
        ]
        for answer, expected in cases:
            with self.subTest(answer=answer):
                server, _ = make_server({'GET /api/v2/playback/connection': answer})

                self.assertIs(server.anyLANConnection, expected)

    def test_fixed_answers(self):
        server, _ = make_server()

        self.assertEqual(
            (server.isLocalConnection(), server.supportsFeature('transcoder'), repr(server)),
            (True, False, '<SiloServer Home Silo>'),
        )

    def test_closing_closes_the_connections(self):
        server, session = make_server()

        server.close()
        server.dropIdleConnections()

        self.assertTrue(session.closed)


class UnmappedTest(KodiTestCase):
    def test_an_unmapped_path_is_empty_and_logged_once(self):
        server, session = make_server()

        roots = [server.query('/library/onDeck?X-Plex-Container-Size=5'), server.query('/library/onDeck')]

        self.assertEqual([len(r) for r in roots], [0, 0])
        self.assertEqual((logged('not mapped yet: /library/onDeck'), session.calls), (1, []))


class GetObjectTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_an_item(self):
        server, _ = make_server({'GET /api/v2/catalog/items/movie-1': dict(movie(1, 'Quiet Harbor'), versions=[])})

        item = server.getObject('/library/metadata/movie-1')

        self.assertEqual((item.TYPE, item.title, item.ratingKey), ('movie', 'Quiet Harbor', 'movie-1'))

    def test_nothing_silo_can_give(self):
        cases = [{'content_id': 'book-1', 'type': 'audiobook', 'title': 'A Book'}, problem(404, 'not_found')]
        for answer in cases:
            with self.subTest(answer=answer):
                server, _ = make_server({'GET /api/v2/catalog/items/x-1': answer})

                self.assertIsNone(server.getObject('/library/metadata/x-1'))


class UrlTest(KodiTestCase):
    def test_relative_and_absolute_paths(self):
        server, _ = make_server()

        self.assertEqual(
            [
                server.buildUrl('/api/v2/artwork/movie-1/p.x'),
                server.buildUrl('https://images.example.com/p.jpg'),
                server.getImageTranscodeURL('/api/v2/artwork/movie-1/p.x', 300, 450),
                server.buildUrl('/silo/subtitles/f1/external/0'),
            ],
            [
                BASE + '/api/v2/artwork/movie-1/p.x',
                'https://images.example.com/p.jpg',
                BASE + '/api/v2/artwork/movie-1/p.x',
                BASE + '/silo/subtitles/f1/external/0',
            ],
        )
