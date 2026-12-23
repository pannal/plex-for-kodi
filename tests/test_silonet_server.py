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


class SectionInfoTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_section_info_route_resolves_library_title_and_type(self):
        libs = {'items': [{'id': '2', 'name': '2160p Movies', 'type': 'movies'}]}
        server, _ = make_server({'GET /api/v2/user/libraries': libs})

        root = server.query('/library/sections/2')

        self.assertEqual((root.attrib.get('title1'), root.attrib.get('type')), ('2160p Movies', 'movie'))

    def test_get_library_section_title_resolves_or_returns_empty_string_never_none(self):
        libs = {'items': [{'id': '2', 'name': '2160p Movies', 'type': 'movies'}]}
        detail_movie = dict(movie(1, '1917'), versions=[])
        server, _ = make_server({
            'GET /api/v2/user/libraries': libs,
            'GET /api/v2/catalog/items/movie-1': detail_movie,
        })

        item = server.getObject('/library/metadata/movie-1')
        item.librarySectionID = '2'
        self.assertEqual(item.getLibrarySectionTitle(), '2160p Movies')

        orphan = server.getObject('/library/metadata/movie-1')
        orphan.librarySectionID = '999'
        self.assertEqual(orphan.getLibrarySectionTitle(), '')

    def test_section_getters_handle_failed_library_list_without_crashing(self):
        detail_movie = dict(movie(1, '1917'), versions=[])
        server, _ = make_server({
            'GET /api/v2/user/libraries': problem(503, 'unavailable'),
            'GET /api/v2/catalog/items/movie-1': detail_movie,
        })

        item = server.getObject('/library/metadata/movie-1')
        item.librarySectionID = '2'

        self.assertEqual(item.getLibrarySectionTitle(), '')
        self.assertEqual(item.getLibrarySectionType(), '')

    def test_more_menu_omits_blank_go_to_section_and_shows_resolved_title(self):
        from types import SimpleNamespace
        from unittest import mock

        from lib.windows import episodes, preplay, subitems

        def make_item(kind, section_title):
            item = mock.Mock(type=kind, isWatched=False)
            item.viewOffset.asInt.return_value = 0
            item.server = mock.Mock(allowsMediaDeletion=False)
            item.getLibrarySectionTitle.return_value = section_title
            return item

        account = mock.Mock(isAdmin=False, isSignedIn=True, isOffline=False)

        for section_title, expect_present in (('', False), ('2160p Movies', True)):
            with self.subTest(screen='preplay', section_title=section_title):
                w = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
                w.video = make_item('movie', section_title)
                w.hasResumeButtons = True
                w.actionRowAnchor = mock.Mock(return_value=(315, 660, 'top-left'))
                with mock.patch.object(preplay.plexapp, 'ACCOUNT', account), \
                        mock.patch.object(preplay.dropdown, 'showDetailMenu', return_value=None) as shown:
                    w.optionsButtonClicked()
                opts = [o for o in shown.call_args[0][0] if o]
                to_section = [o for o in opts if o['key'] == 'to_section']
                if expect_present:
                    self.assertEqual(len(to_section), 1)
                    self.assertIn(section_title, to_section[0]['display'])
                else:
                    self.assertEqual(to_section, [])

            with self.subTest(screen='episodes', section_title=section_title):
                w = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
                w.season = None
                w.show_ = make_item('show', section_title)
                w.hasSeasonTabs = True
                w.actionRowAnchor = mock.Mock(return_value=(245, 900, 'bottom-left'))
                ep = make_item('episode', section_title)
                mli = SimpleNamespace(dataSource=ep, getProperty=lambda name: '')
                w.episodeListControl = mock.Mock()
                w.episodeListControl.getSelectedItem.return_value = mli
                with mock.patch.object(episodes.plexapp, 'ACCOUNT', account), \
                        mock.patch.object(episodes.dropdown, 'showDetailMenu', return_value=None) as shown:
                    w.optionsButtonClicked()
                opts = [o for o in shown.call_args[0][0] if o]
                to_section = [o for o in opts if o['key'] == 'to_section']
                if expect_present:
                    self.assertEqual(len(to_section), 1)
                    self.assertIn(section_title, to_section[0]['display'])
                else:
                    self.assertEqual(to_section, [])

            with self.subTest(screen='subitems', section_title=section_title):
                w = subitems.ShowWindow.__new__(subitems.ShowWindow)
                w.mediaItem = make_item('show', section_title)
                w.seasonTabsControl = object()
                w.hasSummaryButton = True
                w.actionRowAnchor = mock.Mock(return_value=(245, 580, 'top-left'))
                with mock.patch.object(subitems.plexapp, 'ACCOUNT', account), \
                        mock.patch.object(subitems.dropdown, 'showDetailMenu', return_value=None) as shown:
                    w.optionsButtonClicked()
                opts = [o for o in shown.call_args[0][0] if o]
                to_section = [o for o in opts if o['key'] == 'to_section']
                if expect_present:
                    self.assertEqual(len(to_section), 1)
                    self.assertIn(section_title, to_section[0]['display'])
                else:
                    self.assertEqual(to_section, [])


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
