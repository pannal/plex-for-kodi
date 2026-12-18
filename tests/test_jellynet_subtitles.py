"""
Subtitles and server paths on Jellyfin: searching remote subtitle providers (decision D14) and downloading one so it
becomes the chosen track, whether the search is offered at all (a library with an enabled provider, or the user's
SubtitleManagement policy when only admins may read the libraries), a library's folders for path mapping
(GET /Library/VirtualFolders), and the URLs Kodi is handed for subtitles and images.
"""

from urllib.parse import parse_qs, urlsplit

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import BASE, audio_stream, jid, make_server, media_source, movie, subtitle_stream, video_stream

MOVIE_ID, SOURCE_ID = jid(1), jid(2)
STREAMS = [video_stream(0), audio_stream(1), subtitle_stream(2, 'eng')]

RESULTS = [
    {
        'Id': 'os-1',
        'ProviderName': 'Open Subtitles',
        'Name': 'Exact',
        'Format': 'SRT',
        'ThreeLetterISOLanguageName': 'eng',
        'IsHashMatch': True,
    },
    {
        'Id': 'os-2',
        'ProviderName': 'Open Subtitles',
        'Name': 'Rated',
        'Format': 'ass',
        'CommunityRating': 8.6,
        'HearingImpaired': True,
    },
    {'Id': 'os-3', 'ProviderName': 'Podnapisi', 'Name': 'Forced', 'CommunityRating': 45, 'Forced': True},
    {'Name': 'No id'},
]


class SubtitleSearchTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def loaded(self, routes):
        all_routes = {f'GET /Items/{MOVIE_ID}': movie(MOVIE_ID, MediaSources=[media_source(SOURCE_ID, STREAMS)])}
        all_routes.update(routes)
        server, session = make_server(all_routes)
        return server, session, server.getObject(f'/library/metadata/{MOVIE_ID}')

    def test_results_become_subtitle_choices(self):
        server, session, video = self.loaded({f'GET /Items/{MOVIE_ID}/RemoteSearch/Subtitles/eng': RESULTS})

        found = server.searchSubtitles(video, 'en')

        self.assertEqual(
            [
                (str(s.key), str(s.providerTitle), str(s.score), str(s.codec), str(s.hearingImpaired), str(s.forced))
                for s in found
            ],
            [
                ('os-1', 'Open Subtitles', '100', 'srt', '0', '0'),
                ('os-2', 'Open Subtitles', '86', 'ass', '1', '0'),
                ('os-3', 'Podnapisi', '45', 'srt', '0', '1'),
            ],
        )

    def test_hearing_impaired_and_forced_searches_filter(self):
        server, _, video = self.loaded({f'GET /Items/{MOVIE_ID}/RemoteSearch/Subtitles/eng': RESULTS})

        self.assertEqual([str(s.key) for s in server.searchSubtitles(video, 'en', hearingImpaired=1)], ['os-2'])
        self.assertEqual([str(s.key) for s in server.searchSubtitles(video, 'en', forced=1)], ['os-3'])

    def test_languages_are_asked_by_their_three_letter_code(self):
        cases = [('de', 'ger'), ('pt-BR', 'por'), ('pob', 'por'), ('', 'eng'), ('xx', 'eng'), ('fra', 'fre')]
        for language, code in cases:
            with self.subTest(language=language):
                server, session, video = self.loaded({f'GET /Items/{MOVIE_ID}/RemoteSearch/Subtitles/{code}': []})
                self.assertEqual(server.searchSubtitles(video, language), [])
                self.assertEqual(len(session.asked(f'GET /Items/{MOVIE_ID}/RemoteSearch/Subtitles/{code}')), 1)

    def test_a_failed_search_finds_nothing(self):
        server, _, video = self.loaded(
            {f'GET /Items/{MOVIE_ID}/RemoteSearch/Subtitles/eng': problem(500, 'Internal Server Error')}
        )

        self.assertEqual(server.searchSubtitles(video, 'en'), [])

    def test_a_download_becomes_the_chosen_subtitle(self):
        downloaded = STREAMS + [subtitle_stream(3, 'eng', IsExternal=True, Codec='srt')]
        server, session, video = self.loaded({f'POST /Items/{MOVIE_ID}/RemoteSearch/Subtitles/os-1': None})
        server.client.session.routes[f'GET /Items/{MOVIE_ID}'] = movie(
            MOVIE_ID, MediaSources=[media_source(SOURCE_ID, downloaded)]
        )

        stream = server.downloadSubtitle(video, 'os-1')

        self.assertEqual((stream.index.asInt(), stream.isSelected()), (3, True))
        part = video.media()[0].parts[0]
        self.assertEqual(part.getSelectedStreamOfType(3).id, stream.id)
        self.assertEqual(session.asked(f'GET /Items/{MOVIE_ID}')[-1]['fields'], 'MediaSources,MediaStreams')

    def test_a_failed_download_chooses_nothing(self):
        server, _, video = self.loaded(
            {f'POST /Items/{MOVIE_ID}/RemoteSearch/Subtitles/os-1': problem(500, 'Internal Server Error')}
        )

        self.assertIsNone(server.downloadSubtitle(video, 'os-1'))
        self.assertIsNone(server.downloadSubtitle(video, ''))


FOLDERS = [
    {
        'Name': 'Films',
        'ItemId': '00000000-0000-0000-0000-00000000005a',
        'Locations': ['/media/films', ''],
        'LibraryOptions': {'SubtitleFetcherOrder': ['Open Subtitles'], 'DisabledSubtitleFetchers': ['Open Subtitles']},
    },
    {
        'Name': 'TV',
        'ItemId': jid(91),
        'Locations': ['/media/tv'],
        'LibraryOptions': {'SubtitleFetcherOrder': ['Open Subtitles', 'Podnapisi'], 'DisabledSubtitleFetchers': []},
    },
]


class LibraryFoldersTest(KodiTestCase):
    def test_a_librarys_folders(self):
        server, session = make_server({'GET /Library/VirtualFolders': FOLDERS})

        self.assertEqual(server.libraryLocations(jid(90)), ['/media/films'])
        self.assertEqual(server.libraryLocations(jid(91)), ['/media/tv'])
        self.assertEqual(server.libraryLocations(None), ['/media/films', '/media/tv'])
        self.assertEqual(server.libraryLocations(jid(99)), [])
        self.assertEqual(len(session.asked('GET /Library/VirtualFolders')), 1)

    def test_a_non_admin_gets_no_folders(self):
        server, session = make_server({'GET /Library/VirtualFolders': problem(403, 'Forbidden')})

        self.assertEqual(server.libraryLocations(jid(90)), [])
        self.assertEqual(server.libraryLocations(jid(90)), [])
        self.assertEqual(len(session.asked('GET /Library/VirtualFolders')), 1)

    def test_a_server_that_cannot_answer_is_asked_again(self):
        server, session = make_server({'GET /Library/VirtualFolders': problem(500, 'Internal Server Error')})

        self.assertIsNone(server.libraryLocations(jid(90)))
        server.client.session.routes['GET /Library/VirtualFolders'] = FOLDERS
        self.assertEqual(server.libraryLocations(jid(90)), ['/media/films'])


class SubtitleSearchOfferedTest(KodiTestCase):
    def test_offered_when_a_library_has_an_enabled_provider(self):
        server, _ = make_server({'GET /Library/VirtualFolders': FOLDERS})

        self.assertTrue(server.supportsFeature('subtitleSearch'))
        self.assertFalse(server.supportsFeature('somethingElse'))

    def test_not_offered_when_every_provider_is_disabled(self):
        server, _ = make_server({'GET /Library/VirtualFolders': FOLDERS[:1] + [{'Name': 'Odd'}]})

        self.assertFalse(server.supportsFeature('subtitleSearch'))

    def test_a_non_admin_is_offered_it_by_their_policy(self):
        # an answer is kept for the signed-in user; a failed one is asked again
        cases = [
            ({'Policy': {'EnableSubtitleManagement': True}}, True, 1),
            ({'Policy': {}}, False, 1),
            (problem(500, 'Internal Server Error'), False, 2),
        ]
        for me, expected, asked in cases:
            with self.subTest(me=me):
                server, session = make_server(
                    {'GET /Library/VirtualFolders': problem(403, 'Forbidden'), 'GET /Users/Me': me}
                )
                self.assertEqual(server.supportsFeature('subtitleSearch'), expected)
                server.supportsFeature('subtitleSearch')
                self.assertEqual(len(session.asked('GET /Users/Me')), asked)

    def test_the_policy_is_asked_again_for_another_user(self):
        server, session = make_server(
            {
                'GET /Library/VirtualFolders': problem(403, 'Forbidden'),
                'GET /Users/Me': {'Policy': {'EnableSubtitleManagement': True}},
            }
        )
        server.supportsFeature('subtitleSearch')

        server.client.token = 'T2'
        server.supportsFeature('subtitleSearch')

        self.assertEqual(len(session.asked('GET /Users/Me')), 2)


class UrlTest(KodiTestCase):
    def test_subtitle_urls_lose_plexs_query_and_any_key(self):
        server, _ = make_server()

        cases = [
            (
                f'/Videos/{MOVIE_ID}/{SOURCE_ID}/Subtitles/3/Stream.srt?encoding=utf-8&format=srt&autoAdjustSubtitle=1',
                f'{BASE}/Videos/{MOVIE_ID}/{SOURCE_ID}/Subtitles/3/Stream.srt',
            ),
            ('Items/x/Download?api_key=SECRET&static=true', f'{BASE}/Items/x/Download?static=true'),
            ('https://cdn.example.com/x.srt?token=abc', 'https://cdn.example.com/x.srt'),
            ('', ''),
        ]
        for path, expected in cases:
            with self.subTest(path=path):
                self.assertEqual(server.buildUrl(path), expected)

    def test_image_urls_ask_for_the_size_shown(self):
        server, _ = make_server()

        url = server.getImageTranscodeURL(f'/Items/{MOVIE_ID}/Images/Primary?tag=p', 300, 450)
        sized_elsewhere = server.getImageTranscodeURL('https://img.example.com/x.jpg?maxWidth=10', 'x', 0, tag='t')

        parts = urlsplit(url)
        self.assertEqual(f'{parts.scheme}://{parts.netloc}{parts.path}', f'{BASE}/Items/{MOVIE_ID}/Images/Primary')
        self.assertEqual(parse_qs(parts.query), {'tag': ['p'], 'maxWidth': ['300'], 'maxHeight': ['450']})
        self.assertEqual(parse_qs(urlsplit(sized_elsewhere).query), {'maxWidth': ['10'], 'tag': ['t']})
        self.assertTrue(sized_elsewhere.startswith('https://img.example.com/x.jpg?'))
        self.assertEqual(server.getImageTranscodeURL('', 1, 1), '')
