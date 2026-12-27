"""
An episode's detail from Silo with its season and its show's remembered tracks (silonet.trackprefs): the season
from /catalog/series/{id}/seasons/{num}, asked once for a batch of one season's episodes; the remembered audio and
subtitle choice (GET /api/v2/audio-prefs/{series} and /subtitle-prefs/{series}) marked selected; a track chosen for
an episode saved for its show (PUT); and a show's On Deck episode.
"""

from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import problem
from .silonet_items import make_server, movie, season, series

AUDIO_PREFS = 'GET /api/v2/audio-prefs/series-1'
SUBTITLE_PREFS = 'GET /api/v2/subtitle-prefs/series-1'
NONE_KEPT = problem(404, 'not_found')


def episode_detail(number=3):
    return {
        'content_id': f'episode-1-2-{number}',
        'type': 'episode',
        'title': f'Episode {number}',
        'series_id': 'series-1',
        'series_title': 'Harbor Lights',
        'season_number': 2,
        'episode_number': number,
        'versions': [
            {
                'file_id': f'f{number}',
                'resolution': '1080p',
                'container': 'mkv',
                'duration': 2700,
                'audio_tracks': [
                    {'title': 'English 5.1', 'language': 'en', 'codec': 'eac3', 'channels': 6, 'default': True},
                    {'title': 'German', 'language': 'de', 'codec': 'ac3', 'channels': 6, 'default': False},
                    {'title': 'Japanese', 'language': 'ja', 'codec': 'aac', 'channels': 2},
                ],
                'subtitle_tracks': [
                    {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
                    {'index': 4, 'language': 'de', 'codec': 'subrip', 'title': 'German', 'forced': True},
                    {
                        'language': 'fr',
                        'codec': 'subrip',
                        'title': 'French',
                        'external': True,
                        'hearing_impaired': True,
                    },
                ],
            }
        ],
    }


def routes(audio=NONE_KEPT, subtitle=NONE_KEPT, **extra):
    found = {
        'GET /api/v2/catalog/items/episode-1-2-3': episode_detail(3),
        'GET /api/v2/catalog/items/episode-1-2-4': episode_detail(4),
        'GET /api/v2/catalog/series/series-1/seasons/2': season(1, 2),
        AUDIO_PREFS: audio,
        SUBTITLE_PREFS: subtitle,
    }
    found.update(extra)
    return found


def selected(root, stream_type):
    return [s.get('selected') for s in root.iter('Stream') if s.get('streamType') == stream_type]


def logged(text):
    return any(text in message for message, _ in ENV.log_lines)


class EpisodeSeasonTest(KodiTestCase):
    def test_the_episodes_season(self):
        server, _ = make_server(routes())

        root = server.query('/library/metadata/episode-1-2-3')[0]

        self.assertEqual(
            (root.get('parentRatingKey'), root.get('parentKey'), root.get('parentTitle'), root.get('parentIndex')),
            ('season-1-2', '/library/metadata/season-1-2', 'Season 2', '2'),
        )

    def test_a_batch_asks_for_the_season_and_choices_once(self):
        server, session = make_server(routes())

        root = server.query('/library/metadata/episode-1-2-3,episode-1-2-4')

        self.assertEqual([e.get('ratingKey') for e in root], ['episode-1-2-3', 'episode-1-2-4'])
        self.assertEqual(
            [
                len(session.asked(k))
                for k in ('GET /api/v2/catalog/series/series-1/seasons/2', AUDIO_PREFS, SUBTITLE_PREFS)
            ],
            [1, 1, 1],
        )

    def test_without_its_season_the_episode_still_opens(self):
        server, _ = make_server(
            routes(**{'GET /api/v2/catalog/series/series-1/seasons/2': problem(500, 'internal_error')})
        )

        root = server.query('/library/metadata/episode-1-2-3')[0]

        self.assertEqual((root.get('ratingKey'), root.get('parentRatingKey')), ('episode-1-2-3', None))
        self.assertTrue(logged('season of episode-1-2-3 failed: 500 internal_error'))

    def test_one_failed_episode_of_several_is_left_out(self):
        server, _ = make_server(routes(**{'GET /api/v2/catalog/items/episode-1-2-4': problem(404, 'not_found')}))

        root = server.query('/library/metadata/episode-1-2-4,episode-1-2-3')

        self.assertEqual([e.get('ratingKey') for e in root], ['episode-1-2-3'])
        self.assertTrue(logged('episode-1-2-4 failed: 404 not_found'))

    def test_a_single_failed_item_is_none(self):
        server, _ = make_server(routes(**{'GET /api/v2/catalog/items/episode-1-2-4': problem(404, 'not_found')}))

        self.assertIsNone(server.query('/library/metadata/episode-1-2-4'))


class RememberedTracksTest(KodiTestCase):
    def detail(self, **prefs):
        server, _ = make_server(routes(**prefs))
        return server.query('/library/metadata/episode-1-2-3')[0]

    def test_nothing_remembered_keeps_the_files_defaults(self):
        root = self.detail()

        self.assertEqual((selected(root, '2'), selected(root, '3')), (['1', None, None], [None, None, None]))
        self.assertFalse(logged('preference of series-1 failed'))

    def test_audio_by_its_position(self):
        root = self.detail(audio={'audio_track_index': 2, 'audio_language': 'ja'})

        self.assertEqual(selected(root, '2'), ['0', '0', '1'])

    def test_audio_by_language_when_the_position_is_gone(self):
        root = self.detail(audio={'audio_track_index': 7, 'audio_language': 'de'})

        self.assertEqual(selected(root, '2'), ['0', '1', '0'])

    def test_audio_in_a_language_the_file_lacks(self):
        root = self.detail(audio={'audio_language': 'ko'})

        self.assertEqual(selected(root, '2'), ['1', None, None])

    def test_subtitles_off(self):
        root = self.detail(subtitle={'subtitle_mode': 'off', 'subtitle_track_index': -1})

        self.assertEqual(selected(root, '3'), ['0', '0', '0'])

    def test_subtitles_by_language(self):
        for language, expected in (('de', ['0', '1', '0']), ('fr', ['0', '0', '1']), ('ko', [None, None, None])):
            with self.subTest(language=language):
                root = self.detail(subtitle={'subtitle_mode': 'always', 'subtitle_language': language})

                self.assertEqual(selected(root, '3'), expected)

    def _multi_english_detail(self, tracks, subtitle_pref):
        ep = episode_detail(3)
        ep['versions'][0]['subtitle_tracks'] = tracks
        server, _ = make_server(
            routes(
                subtitle=subtitle_pref,
                **{'GET /api/v2/catalog/items/episode-1-2-3': ep},
            )
        )
        return server.query('/library/metadata/episode-1-2-3')[0]

    def test_subtitles_do_not_revert_to_forced_when_forced_is_first_in_language(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
            {'index': 4, 'language': 'en', 'codec': 'subrip', 'title': 'English (SDH)', 'hearing_impaired': True},
        ]
        pref = {
            'subtitle_track_index': 1,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': 'English',
                'forced': False,
                'hearing_impaired': False,
                'source': 'embedded',
            },
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1', '0'])

    def test_subtitles_match_signature_when_track_index_shifts_across_episodes(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English (SDH)', 'hearing_impaired': True},
            {'index': 4, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
        ]
        pref = {
            'subtitle_track_index': 1,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': 'English',
                'forced': False,
                'hearing_impaired': False,
                'source': 'embedded',
            },
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '0', '1'])

    def test_subtitles_preserve_explicit_forced_and_external_choices(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'language': 'en', 'codec': 'subrip', 'title': 'English', 'external': True},
        ]
        forced_pref = {
            'subtitle_track_index': 1,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': 'English (Forced)',
                'forced': True,
                'hearing_impaired': False,
                'source': 'embedded',
            },
        }
        self.assertEqual(selected(self._multi_english_detail(tracks, forced_pref), '3'), ['0', '1', '0'])

        external_pref = {
            'subtitle_track_index': 2,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': 'English',
                'forced': False,
                'hearing_impaired': False,
                'source': 'external',
            },
        }
        self.assertEqual(selected(self._multi_english_detail(tracks, external_pref), '3'), ['0', '0', '1'])

    def test_subtitles_keep_non_forced_choice_even_when_index_only_pref_lacks_signature(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
        ]
        pref = {'subtitle_track_index': 1, 'subtitle_language': 'eng', 'subtitle_mode': 'always'}
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1'])

    def test_subtitles_preserve_forced_flag_before_relaxing_to_source_only_fallback(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'language': 'en', 'codec': 'subrip', 'title': 'English', 'external': True},
        ]
        pref = {
            'subtitle_track_index': 0,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': 'English (SDH)',
                'forced': False,
                'hearing_impaired': True,
                'source': 'embedded',
            },
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1'])

    def test_subtitles_match_saved_codec_when_tracks_have_no_title(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'ass', 'title': ''},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': ''},
        ]
        pref = {
            'subtitle_track_index': 0,
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': 'eng',
                'label': '',
                'forced': False,
                'hearing_impaired': False,
                'source': 'embedded',
            },
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1'])

    def test_untagged_subtitles_do_not_revert_to_forced_when_positions_swap(self):
        tracks = [
            {'index': 2, 'language': '', 'codec': 'subrip', 'title': 'Forced', 'forced': True},
            {'index': 3, 'language': '', 'codec': 'subrip', 'title': 'Full'},
        ]
        pref = {
            'subtitle_track_index': 0,
            'subtitle_language': '',
            'subtitle_mode': 'always',
            'track_signature': {
                'codec': 'subrip',
                'language': '',
                'label': 'Full',
                'forced': False,
                'hearing_impaired': False,
                'source': 'embedded',
            },
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1'])

    def test_show_forced_subtitles_beats_stale_index_pointing_to_full_track(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
        ]
        for pref in (
            {
                'subtitle_track_index': 0,
                'subtitle_language': 'eng',
                'subtitle_mode': 'auto',
                'show_forced_subtitles': True,
            },
            {'subtitle_track_index': 0, 'subtitle_language': 'eng', 'subtitle_mode': 'forced'},
        ):
            with self.subTest(pref=pref):
                root = self._multi_english_detail(tracks, pref)
                self.assertEqual(selected(root, '3'), ['0', '1'])

        # Forced mode must not fall back to a full track when no forced track exists
        full_only = [{'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English'}]
        root = self._multi_english_detail(
            full_only,
            {'subtitle_track_index': 0, 'subtitle_language': 'eng', 'subtitle_mode': 'forced'},
        )
        self.assertEqual(selected(root, '3'), [None])

    def test_signature_without_forced_key_prefers_non_forced_track(self):
        tracks = [
            {'index': 2, 'language': 'en', 'codec': 'subrip', 'title': 'English (Forced)', 'forced': True},
            {'index': 3, 'language': 'en', 'codec': 'subrip', 'title': 'English'},
        ]
        pref = {
            'subtitle_language': 'eng',
            'subtitle_mode': 'always',
            'track_signature': {'source': 'embedded'},
        }
        root = self._multi_english_detail(tracks, pref)
        self.assertEqual(selected(root, '3'), ['0', '1'])

    def test_a_failed_answer_counts_as_none_and_is_logged(self):
        root = self.detail(audio=problem(500, 'internal_error'))

        self.assertEqual(selected(root, '2'), ['1', None, None])
        self.assertTrue(logged('audio preference of series-1 failed: 500 internal_error'))


class ChoosingTracksTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def episode(self, **extra):
        server, session = make_server(routes(**extra))
        video = server.getObject('/library/metadata/episode-1-2-3')
        return server, session, video, video.media[0].parts[0].streams

    def test_an_audio_track_is_kept_for_the_show(self):
        server, session, video, streams = self.episode(**{'PUT /api/v2/audio-prefs/series-1': None})
        german = [s for s in streams if s.streamType.asInt() == 2][1]

        server.rememberStream(video, 2, german, streams)

        self.assertEqual(
            session.sent('PUT /api/v2/audio-prefs/series-1'),
            [
                {
                    'audio_track_index': 1,
                    'audio_language': 'ger',
                    'track_signature': {
                        'codec': 'ac3',
                        'channels': 6,
                        'title': 'German',
                        'language': 'ger',
                        'default': False,
                    },
                }
            ],
        )

    def test_subtitles_off_are_kept(self):
        server, session, video, streams = self.episode(**{'PUT /api/v2/subtitle-prefs/series-1': None})

        server.rememberStream(video, 3, None, streams)

        self.assertEqual(
            session.sent('PUT /api/v2/subtitle-prefs/series-1'), [{'subtitle_track_index': -1, 'subtitle_mode': 'off'}]
        )

    def test_a_subtitle_file_beside_the_video(self):
        server, session, video, streams = self.episode(**{'PUT /api/v2/subtitle-prefs/series-1': None})
        french = [s for s in streams if s.streamType.asInt() == 3][2]

        server.rememberStream(video, 3, french, streams)

        self.assertEqual(
            session.sent('PUT /api/v2/subtitle-prefs/series-1'),
            [
                {
                    'subtitle_track_index': 2,
                    'subtitle_language': 'fre',
                    'subtitle_mode': 'always',
                    'track_signature': {
                        'codec': 'subrip',
                        'language': 'fre',
                        'label': 'French',
                        'forced': False,
                        'hearing_impaired': True,
                        'source': 'external',
                    },
                }
            ],
        )

    def test_an_embedded_forced_subtitle(self):
        server, session, video, streams = self.episode(**{'PUT /api/v2/subtitle-prefs/series-1': None})
        german = [s for s in streams if s.streamType.asInt() == 3][1]

        server.rememberStream(video, 3, german, streams)

        body = session.sent('PUT /api/v2/subtitle-prefs/series-1')[0]
        self.assertEqual(
            (body['subtitle_track_index'], body['track_signature']['forced'], body['track_signature']['source']),
            (1, True, 'embedded'),
        )

    def test_no_audio_choice_without_a_track(self):
        server, session, video, streams = self.episode()

        server.rememberStream(video, 2, None, streams)

        self.assertEqual([c['method'] for c in session.calls if c['method'] == 'PUT'], [])

    def test_a_failed_save_is_logged(self):
        server, _, video, streams = self.episode(**{'PUT /api/v2/audio-prefs/series-1': problem(500, 'internal_error')})

        server.rememberStream(video, 2, [s for s in streams if s.streamType.asInt() == 2][0], streams)

        self.assertTrue(logged('remembering audio of series-1 failed: 500 internal_error'))

    def test_a_movies_choice_is_not_kept(self):
        server, session = make_server({'GET /api/v2/catalog/items/movie-1': dict(movie(1), versions=[])})
        film = server.getObject('/library/metadata/movie-1')

        server.rememberStream(film, 2, None, [])
        server.rememberStream(None, 3, None, [])

        self.assertEqual(len(session.calls), 1)


class OnDeckTest(KodiTestCase):
    SHOW = dict(series(1), play_content_id='episode-1-2-3')

    def test_a_shows_next_episode(self):
        server, _ = make_server(routes(**{'GET /api/v2/catalog/items/series-1': self.SHOW}))

        root = server.query('/library/metadata/series-1', params={'includeOnDeck': 1})[0]

        self.assertEqual([v.get('ratingKey') for v in root.find('OnDeck')], ['episode-1-2-3'])

    def test_only_when_asked(self):
        server, session = make_server(routes(**{'GET /api/v2/catalog/items/series-1': self.SHOW}))

        root = server.query('/library/metadata/series-1')[0]

        self.assertIsNone(root.find('OnDeck'))
        self.assertEqual(len(session.calls), 1)

    def test_a_failed_on_deck_opens_the_show_without_it(self):
        server, _ = make_server(
            {
                'GET /api/v2/catalog/items/series-1': self.SHOW,
                'GET /api/v2/catalog/items/episode-1-2-3': problem(500, 'internal_error'),
            }
        )

        root = server.query('/library/metadata/series-1', params={'includeOnDeck': 1})[0]

        self.assertIsNone(root.find('OnDeck'))
        self.assertTrue(logged('on deck of series-1 failed: 500 internal_error'))
