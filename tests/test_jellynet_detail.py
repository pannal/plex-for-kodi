"""
Detail screens from Jellyfin: an item's reload (/library/metadata/<id>) answered from GET /Items/{id} as the full Plex
element the pre-play screen reads - metadata, cast and crew, ratings, chapters, and each version as Media > Part >
Stream - plus a show's On Deck episode, extras without trailers (J-D10), batch reloads and the item's library.
"""

from jellynet.items import epoch

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import FakeResponse, problem
from .jellynet_items import (
    audio_stream,
    episode,
    jid,
    make_server,
    media_source,
    movie,
    page,
    series,
    subtitle_stream,
    ticks,
    user_data,
    video_stream,
    view,
)

MOVIE_ID = jid(1)
SOURCE_ID = jid(2)
SERIES_ID = jid(10)
SEASON_ID = jid(11)
EPISODE_ID = jid(12)


def streams_of(root, stream_type):
    return [s for s in root.iter('Stream') if s.get('streamType') == str(stream_type)]


def full_movie(**extra):
    streams = [
        video_stream(
            0,
            VideoRangeType='DOVIWithHDR10',
            DvVersionMajor=1,
            DvVersionMinor=0,
            DvProfile=8,
            DvLevel=6,
            RpuPresentFlag=1,
            ElPresentFlag=0,
            BlPresentFlag=1,
            DvBlSignalCompatibilityId=1,
        ),
        audio_stream(1, 'eng', IsDefault=True),
        audio_stream(2, 'de', Codec='ac3', Channels=2, DisplayTitle='Deutsch - Dolby Digital - Stereo'),
        subtitle_stream(3, 'eng'),
    ]
    dto = movie(
        MOVIE_ID,
        People=[
            {'Name': 'Actor One', 'Id': jid(101), 'Role': 'Hero', 'Type': 'Actor', 'PrimaryImageTag': 'a1'},
            {'Name': 'Guest Two', 'Id': jid(102), 'Role': 'Cameo', 'Type': 'GuestStar'},
            {'Name': 'Director Three', 'Id': jid(103), 'Type': 'Director'},
            {'Name': 'Writer Four', 'Id': jid(104), 'Type': 'Writer'},
            {'Name': 'Author Five', 'Id': jid(105), 'Type': 'Author'},
            {'Name': 'Producer Six', 'Id': jid(106), 'Type': 'Producer'},
            {'Name': 'Composer Seven', 'Id': jid(107), 'Type': 'Composer'},
            {'Name': '', 'Id': jid(108), 'Type': 'Actor'},
        ],
        Studios=[{'Name': 'Studio A', 'Id': jid(201)}, {'Name': 'Studio B', 'Id': jid(202)}],
        ProductionLocations=['United States of America', ''],
        MediaSources=[media_source(SOURCE_ID, streams)],
        Chapters=[
            {'StartPositionTicks': 0, 'Name': 'Opening', 'ImageTag': 'c0'},
            {'StartPositionTicks': ticks(600), 'Name': '', 'ImageTag': None},
            {'StartPositionTicks': ticks(4200), 'Name': 'Finale', 'ImageTag': 'c2'},
        ],
    )
    dto.update(extra)
    return dto


class DetailTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def detail(self, dto, path=None, routes=None):
        all_routes = {f'GET /Items/{dto["Id"]}': dto}
        all_routes.update(routes or {})
        server, session = make_server(all_routes)
        root = server.query(path or f'/library/metadata/{dto["Id"]}')
        self.assertIsNotNone(root)
        return root, server, session


class MovieDetailTest(DetailTestCase):
    def test_asks_for_the_fields_the_detail_screen_needs(self):
        _, _, session = self.detail(full_movie())

        fields = session.asked(f'GET /Items/{MOVIE_ID}')[0]['fields'].split(',')
        for field in ('People', 'Studios', 'MediaSources', 'MediaStreams', 'Chapters', 'Trickplay', 'Taglines'):
            self.assertIn(field, fields)

    def test_metadata_maps_to_the_plex_attributes_pre_play_reads(self):
        root, _, _ = self.detail(full_movie())

        self.assertEqual(root.tag, 'MediaContainer')
        self.assertEqual(root.get('size'), '1')
        item = root[0]
        self.assertEqual(item.tag, 'Video')
        expected = {
            'type': 'movie',
            'ratingKey': MOVIE_ID,
            'key': f'/library/metadata/{MOVIE_ID}',
            'title': 'Sample Movie',
            'year': '2024',
            'originallyAvailableAt': '2024-07-10',
            'summary': 'A made-up film.',
            'tagline': 'A made-up tagline.',
            'contentRating': 'PG-13',
            'duration': '6000000',
            'rating': '7.5',
            'ratingImage': 'rottentomatoes://image.rating.ripe',
            'audienceRating': '6.7',
            'audienceRatingImage': 'themoviedb://image.rating',
            'thumb': f'/Items/{MOVIE_ID}/Images/Primary?tag=p-tag',
            'art': f'/Items/{MOVIE_ID}/Images/Backdrop?tag=b-tag',
            'studio': 'Studio A',
            'addedAt': str(epoch('2026-05-25T06:28:46.0611276Z')),
        }
        self.assertEqual({key: item.get(key) for key in expected}, expected)
        self.assertEqual([g.get('tag') for g in item.findall('Genre')], ['Action', 'Adventure'])
        self.assertEqual([s.get('tag') for s in item.findall('Studio')], ['Studio A', 'Studio B'])
        self.assertEqual([c.get('tag') for c in item.findall('Country')], ['United States of America'])
        self.assertEqual(sorted(g.get('id') for g in item.findall('Guid')), ['imdb://tt0000001', 'tmdb://1'])
        self.assertEqual(
            [(i.get('type'), i.get('url')) for i in item.findall('Image')],
            [('clearLogo', f'/Items/{MOVIE_ID}/Images/Logo?tag=logo-tag')],
        )

    def test_ratings_carry_the_tomato_and_tmdb_images(self):
        root, _, _ = self.detail(full_movie(CriticRating=40, CommunityRating=8))

        ratings = [(r.get('type'), r.get('value'), r.get('image')) for r in root[0].findall('Rating')]
        self.assertEqual(
            ratings,
            [
                ('audience', '8.0', 'themoviedb://image.rating'),
                ('critic', '4.0', 'rottentomatoes://image.rating.rotten'),
            ],
        )

    def test_a_logo_inherited_from_the_parent_is_used(self):
        root, _, _ = self.detail(
            full_movie(ImageTags={'Primary': 'p-tag'}, ParentLogoItemId=jid(9), ParentLogoImageTag='plogo')
        )

        self.assertEqual(root[0].find('Image').get('url'), f'/Items/{jid(9)}/Images/Logo?tag=plogo')

    def test_cast_and_crew_by_kind(self):
        root, _, _ = self.detail(full_movie())
        item = root[0]

        roles = [(r.get('tag'), r.get('role'), r.get('id'), r.get('thumb')) for r in item.findall('Role')]
        self.assertEqual(
            roles,
            [
                ('Actor One', 'Hero', jid(101), f'/Items/{jid(101)}/Images/Primary?tag=a1'),
                ('Guest Two', 'Cameo', jid(102), None),
            ],
        )
        self.assertEqual([d.get('tag') for d in item.findall('Director')], ['Director Three'])
        self.assertEqual([w.get('tag') for w in item.findall('Writer')], ['Writer Four', 'Author Five'])
        self.assertEqual([p.get('tag') for p in item.findall('Producer')], ['Producer Six'])
        names = {e.get('tag') for e in item.iter() if e.tag in ('Role', 'Director', 'Writer', 'Producer')}
        self.assertNotIn('Composer Seven', names)

    def test_watch_state(self):
        cases = [
            (user_data(played=True, play_count=0), {'viewCount': '1', 'viewOffset': None}),
            (user_data(played=True, play_count=3), {'viewCount': '3', 'viewOffset': None}),
            (user_data(played=False, position_seconds=754), {'viewCount': None, 'viewOffset': '754000'}),
            ({'PlayCount': 2}, {'viewCount': '2', 'viewOffset': None}),
        ]
        for data, expected in cases:
            with self.subTest(data=data):
                root, _, _ = self.detail(full_movie(UserData=data))
                self.assertEqual({key: root[0].get(key) for key in expected}, expected)


class MediaVersionTest(DetailTestCase):
    def test_a_dolby_vision_version(self):
        root, _, _ = self.detail(full_movie())

        media = root[0].find('Media')
        expected_media = {
            'id': SOURCE_ID,
            'duration': '6000000',
            'bitrate': '34000',
            'container': 'mkv',
            'width': '3840',
            'height': '2160',
            'videoResolution': '4k',
            'videoCodec': 'hevc',
            'videoFrameRate': '24p',
            'audioCodec': 'dts',
            'audioChannels': '6',
            'aspectRatio': '1.78',
        }
        self.assertEqual({key: media.get(key) for key in expected_media}, expected_media)
        part = media.find('Part')
        self.assertEqual((part.get('id'), part.get('key'), part.get('size')), (SOURCE_ID, SOURCE_ID, '26904003318'))

        (video,) = streams_of(root, 1)
        expected_video = {
            'codec': 'hevc',
            'bitrate': '30000',
            'frameRate': '23.976',
            'bitDepth': '10',
            'chromaSubsampling': '4:2:0',
            'colorTrc': 'smpte2084',
            'DOVIPresent': '1',
            'DOVIProfile': '8',
            'DOVILevel': '6',
            'DOVIBLPresent': '1',
            'DOVIELPresent': '0',
            'DOVIRPUPresent': '1',
            'DOVIBLCompatID': '1',
            'DOVIVersion': '1.0',
            'selected': '1',
        }
        self.assertEqual({key: video.get(key) for key in expected_video}, expected_video)

    def test_video_resolution_and_frame_rate_buckets(self):
        cases = [
            ((1920, 1080, 25.0), ('1080', 'PAL')),
            ((1280, 720, 59.94), ('720', '60p')),
            ((720, 576, 29.97), ('480', 'NTSC')),
            ((640, 360, 50.0), ('sd', '50p')),
            ((1920, 800, 48.0), ('1080', '48p')),
        ]
        for (width, height, rate), expected in cases:
            with self.subTest(width=width, height=height, rate=rate):
                streams = [video_stream(0, Width=width, Height=height, AverageFrameRate=rate), audio_stream(1)]
                root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, streams)]))
                media = root[0].find('Media')
                self.assertEqual((media.get('videoResolution'), media.get('videoFrameRate')), expected)

    def test_hdr_transfer_from_the_range_type_when_the_stream_has_none(self):
        cases = [('HDR10', 'smpte2084'), ('DOVIWithHDR10', 'smpte2084'), ('HLG', 'arib-std-b67'), ('SDR', None)]
        for range_type, expected in cases:
            with self.subTest(range_type=range_type):
                video = video_stream(0, VideoRangeType=range_type)
                del video['ColorTransfer']
                root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, [video])]))
                self.assertEqual(streams_of(root, 1)[0].get('colorTrc'), expected)

    def test_hdr10_plus_layers_flag_hdr10_plus(self):
        # Jellyfin's VideoRangeType values carrying HDR10+ (10.11's enum)
        for range_type, expected in (('HDR10Plus', '1'), ('DOVIWithHDR10Plus', '1'), ('DOVIWithELHDR10Plus', '1'),
                                     ('DOVIWithHDR10', None)):
            with self.subTest(range_type=range_type):
                video = video_stream(0, VideoRangeType=range_type)
                root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, [video])]))
                self.assertEqual(streams_of(root, 1)[0].get('HDR10PlusPresent'), expected)

    def test_a_stream_without_dolby_vision_has_no_dovi_attributes(self):
        streams = [video_stream(0, VideoRangeType='SDR', PixelFormat='yuv422p'), audio_stream(1)]
        root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, streams)]))

        video = streams_of(root, 1)[0]
        self.assertFalse([key for key in video.keys() if key.startswith('DOVI')])
        self.assertEqual(video.get('chromaSubsampling'), '4:2:2')

    def test_video_bitrate_comes_from_the_container_when_the_stream_has_none(self):
        streams = [video_stream(0, BitRate=None), audio_stream(1, BitRate=1_000_000)]
        root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, streams, Bitrate=9_000_000)]))

        self.assertEqual(streams_of(root, 1)[0].get('bitrate'), '8000')

    def test_audio_languages_become_iso_639_2b(self):
        cases = [
            ('eng', ('eng', 'English')),
            ('de', ('ger', 'German')),
            ('fra', ('fre', 'French')),
            ('pt-BR', ('por', 'Portuguese')),
            ('und', ('und', 'Unknown')),
        ]
        for code, expected in cases:
            with self.subTest(code=code):
                streams = [video_stream(0), audio_stream(1, code)]
                root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, streams)]))
                audio = streams_of(root, 2)[0]
                self.assertEqual((audio.get('languageCode'), audio.get('language')), expected)

    def test_the_default_audio_track_is_selected(self):
        tracks = [audio_stream(1, 'eng'), audio_stream(2, 'ger', IsDefault=True), audio_stream(3, 'fre')]
        cases = [
            ({'DefaultAudioStreamIndex': 3}, '3'),
            ({'DefaultAudioStreamIndex': None}, '2'),
        ]
        for source_extra, expected_index in cases:
            with self.subTest(source=source_extra):
                source = media_source(SOURCE_ID, [video_stream(0)] + tracks, **source_extra)
                root, _, _ = self.detail(full_movie(MediaSources=[source]))
                selected = [a.get('index') for a in streams_of(root, 2) if a.get('selected') == '1']
                self.assertEqual(selected, [expected_index])

        plain = [audio_stream(1, 'eng'), audio_stream(2, 'ger')]
        source = media_source(SOURCE_ID, [video_stream(0)] + plain, DefaultAudioStreamIndex=None)
        root, _, _ = self.detail(full_movie(MediaSources=[source]))
        self.assertEqual([a.get('index') for a in streams_of(root, 2) if a.get('selected') == '1'], ['1'])

    def test_subtitles_list_embedded_tracks_before_external_ones(self):
        delivery = f'/Videos/{MOVIE_ID}/{SOURCE_ID}/Subtitles/5/0/Stream.srt?api_key=SECRET&ApiKey=X&copyTs=true'
        streams = [
            video_stream(0),
            audio_stream(1, IsDefault=True),
            subtitle_stream(5, 'eng', IsExternal=True, DeliveryUrl=delivery, Title='Full'),
            subtitle_stream(6, 'ger', IsExternal=True, Codec='webvtt', IsForced=True),
            subtitle_stream(3, 'eng', IsHearingImpaired=True),
        ]
        source = media_source(SOURCE_ID, streams, DefaultSubtitleStreamIndex=6)
        root, _, _ = self.detail(full_movie(MediaSources=[source]))

        subs = [
            tuple(s.get(k) for k in ('index', 'external', 'key', 'forced', 'hearingImpaired', 'selected'))
            for s in streams_of(root, 3)
        ]
        self.assertEqual(
            subs,
            [
                ('3', None, None, None, '1', None),
                ('5', '1', f'/Videos/{MOVIE_ID}/{SOURCE_ID}/Subtitles/5/0/Stream.srt?copyTs=true', None, None, None),
                ('6', '1', f'/Videos/{MOVIE_ID}/{SOURCE_ID}/Subtitles/6/Stream.vtt', '1', None, '1'),
            ],
        )

    def test_stream_ids_stay_unique_when_indexes_repeat(self):
        streams = [video_stream(0), audio_stream(1), subtitle_stream(2), subtitle_stream(2, 'ger', IsExternal=True)]
        root, _, _ = self.detail(full_movie(MediaSources=[media_source(SOURCE_ID, streams)]))

        ids = [s.get('id') for s in root.iter('Stream')]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(i.startswith(SOURCE_ID + ':') for i in ids))

    def test_each_version_is_its_own_media(self):
        first = media_source(jid(3), [video_stream(0), audio_stream(1)])
        second = media_source(jid(4), [video_stream(0, Width=1920, Height=1080), audio_stream(1)])
        root, _, _ = self.detail(full_movie(MediaSources=[first, second]))

        medias = root[0].findall('Media')
        self.assertEqual([(m.get('id'), m.get('videoResolution')) for m in medias], [(jid(3), '4k'), (jid(4), '1080')])
        self.assertEqual([m.find('Part').get('id') for m in medias], [jid(3), jid(4)])

    def test_streams_without_media_sources_make_one_version(self):
        dto = full_movie(MediaStreams=[video_stream(0), audio_stream(1)], Container='mp4', Path='/m/x.mp4')
        dto.pop('MediaSources')
        root, _, _ = self.detail(dto)

        (media,) = root[0].findall('Media')
        self.assertEqual((media.get('id'), media.get('container')), (MOVIE_ID, 'mp4'))
        self.assertEqual(media.find('Part').get('file'), '/m/x.mp4')

    def test_duration_comes_from_the_version_when_the_item_has_none(self):
        dto = full_movie(MediaSources=[media_source(SOURCE_ID, [video_stream(0)], seconds=90)])
        dto.pop('RunTimeTicks')
        root, _, _ = self.detail(dto)

        self.assertEqual(root[0].get('duration'), '90000')

    def test_chapters_get_millisecond_offsets_and_thumbnails(self):
        root, _, _ = self.detail(full_movie())

        chapters = [
            (c.get('index'), c.get('tag'), c.get('startTimeOffset'), c.get('endTimeOffset'), c.get('thumb'))
            for c in root[0].findall('Chapter')
        ]
        self.assertEqual(
            chapters,
            [
                ('0', 'Opening', '0', '600000', f'/Items/{MOVIE_ID}/Images/Chapter/0?tag=c0'),
                ('1', 'Chapter 2', '600000', '4200000', None),
                ('2', 'Finale', '4200000', '6000000', f'/Items/{MOVIE_ID}/Images/Chapter/2?tag=c2'),
            ],
        )


class OtherDetailTest(DetailTestCase):
    def test_an_episode_links_its_season_and_show(self):
        dto = episode(
            EPISODE_ID,
            SERIES_ID,
            SEASON_ID,
            4,
            season_number=2,
            ParentPrimaryImageItemId=SEASON_ID,
            ParentPrimaryImageTag='season-tag',
        )
        root, _, _ = self.detail(dto)

        item = root[0]
        expected = {
            'type': 'episode',
            'index': '4',
            'parentIndex': '2',
            'grandparentRatingKey': SERIES_ID,
            'grandparentKey': f'/library/metadata/{SERIES_ID}',
            'grandparentTitle': 'Sample Show',
            'grandparentThumb': f'/Items/{SERIES_ID}/Images/Primary?tag=sp-tag',
            'parentRatingKey': SEASON_ID,
            'parentKey': f'/library/metadata/{SEASON_ID}',
            'parentTitle': 'Season 2',
            'parentThumb': f'/Items/{SEASON_ID}/Images/Primary?tag=season-tag',
            'art': f'/Items/{SERIES_ID}/Images/Backdrop?tag=sb-tag',
        }
        self.assertEqual({key: item.get(key) for key in expected}, expected)

    def test_a_show_with_on_deck_asks_for_its_next_episode(self):
        next_episode = episode(EPISODE_ID, SERIES_ID, SEASON_ID, 5)
        root, _, session = self.detail(
            series(SERIES_ID),
            path=f'/library/metadata/{SERIES_ID}?includeOnDeck=1',
            routes={'GET /Shows/NextUp': page([next_episode])},
        )

        self.assertEqual(root[0].get('type'), 'show')
        self.assertEqual([v.get('ratingKey') for v in root[0].find('OnDeck')], [EPISODE_ID])
        asked = session.asked('GET /Shows/NextUp')[0]
        self.assertEqual((asked['seriesId'], asked['limit']), (SERIES_ID, 1))

    def test_on_deck_that_fails_leaves_the_show_without_it(self):
        root, _, _ = self.detail(
            series(SERIES_ID),
            path=f'/library/metadata/{SERIES_ID}?includeOnDeck=1',
            routes={'GET /Shows/NextUp': problem(500, 'Internal Server Error')},
        )

        self.assertEqual(root[0].get('ratingKey'), SERIES_ID)
        self.assertIsNone(root[0].find('OnDeck'))

    def test_a_show_without_on_deck_asked_never_fetches_it(self):
        _, _, session = self.detail(series(SERIES_ID))

        self.assertEqual(session.asked('GET /Shows/NextUp'), [])

    def test_a_refused_session_fails_the_whole_reload(self):
        server, _ = make_server(
            {
                f'GET /Items/{SERIES_ID}': series(SERIES_ID),
                'GET /Shows/NextUp': problem(401, 'Unauthorized'),
            }
        )

        self.assertIsNone(server.query(f'/library/metadata/{SERIES_ID}?includeOnDeck=1'))

    def test_an_unsupported_item_type_answers_an_empty_container(self):
        root, _, _ = self.detail({'Id': jid(50), 'Type': 'MusicAlbum', 'Name': 'Album'})

        self.assertEqual((root.get('size'), len(root)), ('0', 0))

    def test_a_video_extra_reloads_as_a_clip(self):
        clip = {
            'Id': jid(51),
            'Type': 'Video',
            'Name': 'Making of',
            'ExtraType': 'BehindTheScenes',
            'RunTimeTicks': ticks(300),
            'ImageTags': {'Primary': 'x'},
        }
        root, _, _ = self.detail(clip)

        item = root[0]
        self.assertEqual(
            (item.get('type'), item.get('title'), item.get('duration'), item.get('subtype')),
            ('clip', 'Making of', '300000', 'BehindTheScenes'),
        )

    def test_a_video_extra_keeps_its_films_logo(self):
        clip = {
            'Id': jid(51),
            'Type': 'Video',
            'Name': 'Making of',
            'ParentLogoItemId': jid(9),
            'ParentLogoImageTag': 'plogo',
        }

        root, _, _ = self.detail(clip)

        self.assertEqual(root[0].find('Image').get('url'), f'/Items/{jid(9)}/Images/Logo?tag=plogo')

    def test_a_trailer_extra_is_not_answered(self):
        trailer = {'Id': jid(52), 'Type': 'Video', 'Name': 'Trailer', 'ExtraType': 'Trailer'}
        root, _, _ = self.detail(trailer)

        self.assertEqual(len(root), 0)


class ExtrasTest(DetailTestCase):
    FEATURES = [
        {'Id': jid(60), 'Type': 'Video', 'Name': 'Featurette', 'ExtraType': 'Featurette', 'RunTimeTicks': ticks(120)},
        {'Id': jid(61), 'Type': 'Video', 'Name': 'Behind', 'ExtraType': 'BehindTheScenes'},
        {'Id': jid(62), 'Type': 'Video', 'Name': 'Trailer', 'ExtraType': 'Trailer'},
        {'Id': jid(63), 'Type': 'Video', 'Name': 'Deleted', 'ExtraType': 'Deleted Scene'},
        {
            'Id': jid(64),
            'Type': 'Video',
            'Name': 'Odd',
            'ExtraType': 'Clip',
            'MediaSources': [media_source(jid(65), [video_stream(0)], seconds=60)],
        },
    ]

    def test_extras_join_the_reload_without_trailers(self):
        root, _, _ = self.detail(
            full_movie(SpecialFeatureCount=5),
            path=f'/library/metadata/{MOVIE_ID}?includeExtras=1',
            routes={f'GET /Items/{MOVIE_ID}/SpecialFeatures': self.FEATURES},
        )

        extras = root[0].find('Extras')
        self.assertEqual(extras.get('size'), '4')
        self.assertEqual(
            [(v.get('title'), v.get('extraType'), v.get('type')) for v in extras],
            [('Featurette', '10', 'clip'), ('Behind', '5', 'clip'), ('Deleted', '2', 'clip'), ('Odd', '12', 'clip')],
        )
        self.assertEqual(extras[0].get('duration'), '120000')
        self.assertEqual(extras[3].find('Media').get('id'), jid(65))

    def test_no_special_features_means_no_extras_request(self):
        root, _, session = self.detail(
            full_movie(SpecialFeatureCount=0), path=f'/library/metadata/{MOVIE_ID}?includeExtras=1'
        )

        self.assertIsNone(root[0].find('Extras'))
        self.assertEqual(session.asked(f'GET /Items/{MOVIE_ID}/SpecialFeatures'), [])

    def test_extras_that_fail_leave_the_detail_whole(self):
        root, _, _ = self.detail(
            full_movie(SpecialFeatureCount=2),
            path=f'/library/metadata/{MOVIE_ID}?includeExtras=1',
            routes={f'GET /Items/{MOVIE_ID}/SpecialFeatures': problem(500, 'Internal Server Error')},
        )

        self.assertEqual(root[0].get('ratingKey'), MOVIE_ID)
        self.assertIsNone(root[0].find('Extras'))

    def test_the_extras_route_lists_clips(self):
        server, _ = make_server({f'GET /Items/{MOVIE_ID}/SpecialFeatures': self.FEATURES})

        root = server.query(f'/library/metadata/{MOVIE_ID}/extras')

        self.assertEqual([v.get('ratingKey') for v in root], [jid(60), jid(61), jid(63), jid(64)])


class BatchAndSectionTest(DetailTestCase):
    def test_a_batch_reload_keeps_the_asked_order_and_skips_missing_items(self):
        first, third = movie(jid(1), 'First'), movie(jid(3), 'Third')
        server, session = make_server({'GET /Items': page([third, first])})

        root = server.query(f'/library/metadata/{jid(1)},{jid(2)},{jid(3)}')

        self.assertEqual([v.get('title') for v in root], ['First', 'Third'])
        self.assertEqual(session.asked('GET /Items')[0]['ids'], f'{jid(1)},{jid(2)},{jid(3)}')

    def test_an_item_learns_its_library_from_its_ancestors(self):
        library_id = jid(90)
        server, session = make_server(
            {
                'GET /UserViews': page([view(library_id, 'Films', 'movies')]),
                f'GET /Items/{MOVIE_ID}': full_movie(),
                f'GET /Items/{MOVIE_ID}/Ancestors': [
                    {'Id': jid(91), 'Type': 'Folder', 'Name': 'Sub folder'},
                    {'Id': library_id, 'Type': 'CollectionFolder', 'Name': 'Films', 'CollectionType': 'movies'},
                ],
            }
        )
        server.query('/library/sections')

        item = server.query(f'/library/metadata/{MOVIE_ID}')[0]
        again = server.query(f'/library/metadata/{MOVIE_ID}')[0]

        self.assertEqual(
            (item.get('librarySectionID'), item.get('librarySectionTitle'), item.get('librarySectionType')),
            (library_id, 'Films', 'movie'),
        )
        self.assertEqual(again.get('librarySectionID'), library_id)
        self.assertEqual(len(session.asked(f'GET /Items/{MOVIE_ID}/Ancestors')), 1)

    def test_an_item_whose_ancestors_fail_has_no_library(self):
        server, _ = make_server(
            {
                'GET /UserViews': page([view(jid(90), 'Films', 'movies')]),
                f'GET /Items/{MOVIE_ID}': full_movie(),
                f'GET /Items/{MOVIE_ID}/Ancestors': problem(500, 'Internal Server Error'),
            }
        )
        server.query('/library/sections')

        item = server.query(f'/library/metadata/{MOVIE_ID}')[0]

        self.assertEqual(item.get('ratingKey'), MOVIE_ID)
        self.assertIsNone(item.get('librarySectionID'))

    def test_the_plex_object_model_reads_the_detail(self):
        server, _ = make_server({f'GET /Items/{MOVIE_ID}': full_movie()})

        item = server.getObject(f'/library/metadata/{MOVIE_ID}')

        self.assertEqual((item.TYPE, item.title, item.year.asInt()), ('movie', 'Sample Movie', 2024))
        part = item.media()[0].parts[0]
        self.assertEqual(
            sorted((s.streamType.asInt(), s.index.asInt()) for s in part.streams),
            [(1, 0), (2, 1), (2, 2), (3, 3)],
        )
        self.assertEqual(part.getSelectedStreamOfType(2).languageCode, 'eng')
        self.assertEqual([r.tag for r in item.roles()], ['Actor One', 'Guest Two'])

    def test_a_missing_item_answers_nothing_for_get_object(self):
        server, _ = make_server({f'GET /Items/{MOVIE_ID}': FakeResponse(204)})

        self.assertIsNone(server.getObject(f'/library/metadata/{MOVIE_ID}'))

    def test_single_media_source_with_empty_streams_inherits_top_level_media_streams(self):
        top_streams = [
            video_stream(0, Width=3840, Height=2160, VideoRangeType='HDR10'),
            audio_stream(1, 'eng', Codec='truehd', Channels=8, IsDefault=True),
        ]
        bare_source = media_source(SOURCE_ID, [])
        dto = full_movie(MediaSources=[bare_source], MediaStreams=top_streams)

        root, _, _ = self.detail(dto)
        item = root[0]
        media = item.find('Media')
        self.assertIsNotNone(media)
        self.assertEqual(media.get('videoResolution'), '4k')
        self.assertEqual(len(streams_of(root, 1)), 1)
        self.assertEqual(len(streams_of(root, 2)), 1)
        # caller's dict must not be mutated in place
        self.assertEqual(bare_source['MediaStreams'], [])

    def test_multiple_media_sources_do_not_borrow_top_level_streams_ambiguously(self):
        dto = full_movie(
            MediaSources=[media_source(jid(3), []), media_source(jid(4), [])],
            MediaStreams=[video_stream(0, Width=3840, Height=2160)],
        )
        root, _, _ = self.detail(dto)
        self.assertEqual(streams_of(root, 1), [])
