"""
Remembered tracks on Jellyfin (decision D13): an audio or subtitle track picked on one episode is picked again on the
show's other episodes - by position when the language still matches, else by language, keeping external vs embedded
and forced subtitles apart (SM4K #49) - while a film's choice is not kept. Playback resolves the same choice against
a raw MediaSource (trackprefs.select_media_source_indices).
"""

from jellynet import trackprefs
from plexnet.plexstream import NoneStream

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_items import audio_stream, episode, jid, make_server, media_source, movie, subtitle_stream, video_stream

SERIES, SEASON = jid(10), jid(11)
EP1, EP2, OTHER_SHOW_EP, FILM = jid(12), jid(13), jid(14), jid(15)


def ep(item_id, streams, series_id=SERIES):
    return episode(item_id, series_id, SEASON, 1, MediaSources=[media_source(item_id + 's', streams)])


EP1_STREAMS = [
    video_stream(0),
    audio_stream(1, 'eng', IsDefault=True),
    audio_stream(2, 'ger'),
    subtitle_stream(3, 'eng'),
    subtitle_stream(4, 'eng', IsExternal=True, IsForced=True),
]


def selected(root, stream_type):
    return [
        (s.get('index'), s.get('languageCode'), s.get('external'))
        for s in root.iter('Stream')
        if s.get('streamType') == str(stream_type) and s.get('selected') == '1'
    ]


class RememberedTracksTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def server_with(self, second_streams, second_id=EP2, series_id=SERIES):
        server, _ = make_server(
            {
                f'GET /Items/{EP1}': ep(EP1, EP1_STREAMS),
                f'GET /Items/{second_id}': ep(second_id, second_streams, series_id=series_id),
                f'GET /Items/{FILM}': movie(FILM, MediaSources=[media_source(FILM + 's', EP1_STREAMS)]),
            }
        )
        return server

    def pick(self, server, item_id, stream_type, predicate):
        video = server.getObject(f'/library/metadata/{item_id}')
        part = video.media()[0].parts[0]
        stream = next((s for s in part.streams if s.streamType.asInt() == stream_type and predicate(s)), None)
        server.rememberStream(video, stream_type, stream, part.streams)

    def test_audio_follows_the_language_when_the_position_changed(self):
        server = self.server_with(
            [video_stream(0), audio_stream(1, 'eng'), audio_stream(2, 'fre'), audio_stream(3, 'ger')]
        )
        self.pick(server, EP1, 2, lambda s: s.languageCode == 'ger')

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 2), [('3', 'ger', None)])

    def test_audio_keeps_its_position_when_the_language_matches(self):
        server = self.server_with(
            [
                video_stream(0),
                audio_stream(1, 'ger', Title='Commentary'),
                audio_stream(2, 'ger', Title='Main', IsDefault=True),
            ]
        )
        self.pick(server, EP1, 2, lambda s: s.languageCode == 'ger')

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 2), [('2', 'ger', None)])

    def test_an_external_forced_subtitle_is_picked_again(self):
        server = self.server_with(
            [
                video_stream(0),
                audio_stream(1),
                subtitle_stream(5, 'eng'),
                subtitle_stream(6, 'eng', IsExternal=True),
                subtitle_stream(7, 'eng', IsExternal=True, IsForced=True),
            ]
        )
        self.pick(server, EP1, 3, lambda s: s.forced.asBool())

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 3), [('7', 'eng', '1')])

    def test_an_embedded_subtitle_stays_embedded(self):
        server = self.server_with(
            [
                video_stream(0),
                audio_stream(1),
                subtitle_stream(6, 'eng', IsExternal=True),
                subtitle_stream(5, 'eng'),
            ]
        )
        self.pick(server, EP1, 3, lambda s: not s.key)

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 3), [('5', 'eng', None)])

    def test_subtitles_turned_off_stay_off(self):
        streams = [video_stream(0), audio_stream(1), subtitle_stream(5, 'eng')]
        server, _ = make_server(
            {
                f'GET /Items/{EP1}': ep(EP1, EP1_STREAMS),
                f'GET /Items/{EP2}': ep(EP2, streams)
                | {'MediaSources': [media_source(EP2 + 's', streams, DefaultSubtitleStreamIndex=5)]},
            }
        )
        video = server.getObject(f'/library/metadata/{EP1}')
        part = video.media()[0].parts[0]
        server.rememberStream(video, 3, NoneStream(), part.streams)

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 3), [])

    def test_another_show_is_not_affected(self):
        server = self.server_with(
            [video_stream(0), audio_stream(1, 'eng', IsDefault=True), audio_stream(2, 'ger')],
            second_id=OTHER_SHOW_EP,
            series_id=jid(20),
        )
        self.pick(server, EP1, 2, lambda s: s.languageCode == 'ger')

        root = server.query(f'/library/metadata/{OTHER_SHOW_EP}')

        self.assertEqual(selected(root, 2), [('1', 'eng', None)])

    def test_a_films_choice_is_not_kept(self):
        server = self.server_with([video_stream(0), audio_stream(1, 'eng', IsDefault=True), audio_stream(2, 'ger')])
        self.pick(server, FILM, 2, lambda s: s.languageCode == 'ger')

        root = server.query(f'/library/metadata/{EP2}')

        self.assertEqual(selected(root, 2), [('1', 'eng', None)])


class MediaSourceIndicesTest(KodiTestCase):
    SOURCE = media_source(
        'src',
        [
            video_stream(0),
            audio_stream(1, 'eng'),
            audio_stream(2, 'ger', Title='Main'),
            audio_stream(3, 'ger', Title='Commentary'),
            subtitle_stream(9, 'eng', IsExternal=True),
            subtitle_stream(4, 'eng'),
            subtitle_stream(5, 'ger', IsForced=True),
        ],
    )

    def test_audio_by_language_and_title(self):
        audio = {'audio_track_index': 0, 'audio_language': 'ger', 'track_signature': {'title': 'Commentary'}}

        self.assertEqual(trackprefs.select_media_source_indices(self.SOURCE, audio, None), (3, None))

    def test_audio_by_position_when_the_language_matches(self):
        audio = {'audio_track_index': 1, 'audio_language': 'de'}

        self.assertEqual(trackprefs.select_media_source_indices(self.SOURCE, audio, None), (2, None))

    def test_subtitles_by_source_and_forced_flag(self):
        cases = [
            ({'subtitle_language': 'eng', 'track_signature': {'source': 'external'}}, 9),
            ({'subtitle_language': 'eng', 'track_signature': {'source': 'embedded'}}, 4),
            ({'subtitle_language': 'ger', 'track_signature': {'forced': True}}, 5),
            ({'subtitle_track_index': 1, 'track_signature': {'source': 'embedded'}}, 5),
            ({'subtitle_mode': 'off', 'subtitle_language': 'eng'}, None),
            ({'subtitle_language': 'jpn'}, None),
        ]
        for subtitle, expected in cases:
            with self.subTest(subtitle=subtitle):
                self.assertEqual(trackprefs.select_media_source_indices(self.SOURCE, None, subtitle), (None, expected))

    def test_no_choice_picks_nothing(self):
        self.assertEqual(trackprefs.select_media_source_indices(self.SOURCE, None, None), (None, None))

    def test_subtitles_honor_saved_index_label_and_codec_when_language_matches(self):
        source = media_source(
            'src-multi',
            [
                video_stream(0),
                audio_stream(1, 'eng'),
                subtitle_stream(10, 'eng', Title='Commentary', Codec='ass'),
                subtitle_stream(11, 'eng', Title='English', Codec='subrip'),
            ],
        )
        pref_label = {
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
        self.assertEqual(trackprefs.select_media_source_indices(source, None, pref_label), (None, 11))

        # Reversed order with untitled tracks matches saved codec
        source_untitled = media_source(
            'src-codec',
            [
                video_stream(0),
                audio_stream(1, 'eng'),
                subtitle_stream(20, 'eng', Title='', Codec='ass'),
                subtitle_stream(21, 'eng', Title='', Codec='subrip'),
            ],
        )
        pref_codec = {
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
        self.assertEqual(trackprefs.select_media_source_indices(source_untitled, None, pref_codec), (None, 21))
