"""
Playing from Silo (playback protocol v3: silo-server's docs/architecture/playback-protocol-v3.md and
docs/playback-api.md): the player's PlexPlayer.build() starts a Silo attempt and plays the plan's stream - for nearly
every file the original, which Kodi plays and seeks itself (decision D11) - and the player's timelines become the
attempt's progress and stop. Responses are written inline in the shape of /api/v2/openapi.json's PlaybackDecision
(Silo build-2987).
"""

import re
from threading import Barrier
from unittest import mock

from plexnet import nowplayingmanager, plexplayer, serverdecision, util

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import FakeResponse, FakeSession, problem
from .test_silonet_detail import MOVIE, server, tile

BASE = 'http://silo.lan:8090/api/v2'
CAPABILITIES = {'installation_id': 'inst-1', 'protocol_versions': [3], 'state': 'available', 'allowed': True}


def decision(delivery='original_http', url='/api/v2/stream/S1?st=t', start=0.0):
    return {
        'protocol_version': 3,
        'server_features': ['playback_plan_v3'],
        'outcome': 'playable',
        'session_id': 'S1',
        'playback_plan': {
            'protocol_version': 3,
            'delivery': delivery,
            'stream': {
                'url': url,
                'protocol': 'http_progressive',
                'container': 'mkv',
                'headers': {},
                'header_refresh': 'none',
            },
            'timeline': {
                'source_start_seconds': start,
                'stream_origin_seconds': 0,
                'player_start_seconds': start,
                'timeline_offset_seconds': 0,
                'can_seek_anywhere': True,
                'seek_restoration': 'player_position',
            },
            'selected_tracks': {'audio': {'id': 'file:241:audio:0', 'index': 0}},
            'decision_reason': 'validated_original_playback',
        },
    }


def ok(body, status=200):
    return FakeResponse(status, body)


# the played file's markers and chapters (silonet.watch), none
NO_WATCH = FakeResponse(200, {'versions': []})
WATCH_ROUTE = BASE + '/watch/movie-tmdb-718821'


def playback_session(*responses):
    return FakeSession(ok(MOVIE), ok(CAPABILITIES), *responses, routes={WATCH_ROUTE: NO_WATCH})


def starts(session):
    return [call for call in session.calls if call['url'] == BASE + '/playback/start']


class SiloPlayTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_the_watch_read_overlaps_negotiation(self):
        both = Barrier(2)

        def reply(response):
            both.wait(timeout=0.5)
            return response

        session = FakeSession(ok(MOVIE), ok(CAPABILITIES), routes={
            BASE + '/playback/start': lambda: reply(ok(decision(), 201)),
            BASE + '/watch/movie-tmdb-718821': lambda: reply(NO_WATCH),
        })
        movie = tile(server(session), MOVIE).reload()
        video = plexplayer.PlexPlayer(movie, 0)
        video.build()
        self.assertEqual(video.metadata.streamUrls, ['http://silo.lan:8090/api/v2/stream/S1?st=t'])

    def built(self, *responses, offset=0):
        session = playback_session(*responses)
        srv = server(session)
        movie = tile(srv, MOVIE).reload()
        player = plexplayer.PlexPlayer(movie, offset)
        player.build()
        self.session, self.server = session, srv
        return player

    def test_a_watch_party_plays_the_rooms_file(self):
        # D26: every member plays the room's file, and Silo keeps to it (allow_alternate_versions false)
        session = playback_session(ok(decision(), 201))
        srv = server(session)
        movie = tile(srv, MOVIE).reload()
        srv.pinnedFiles[str(movie.ratingKey)] = 777

        plexplayer.PlexPlayer(movie, 0).build()

        body = starts(session)[0]['json']
        self.assertEqual((body['file_id'], body['allow_alternate_versions']), ('777', False))

    def test_explicit_version_cannot_be_substituted(self):
        from lib.windows import copies

        session = playback_session(ok(decision(), 201))
        movie = tile(server(session), MOVIE).reload()
        copies.chooseVersion(movie, movie.media[0])
        plexplayer.PlexPlayer(movie, 0).build()
        body = starts(session)[0]['json']
        self.assertEqual(body['file_id'], str(movie.media[0].parts[0].id))
        self.assertIs(body.get('allow_alternate_versions'), False)

    def test_multipart_continuation_and_resume_use_part_local_positions(self):
        files = [dict(MOVIE['versions'][0], file_id=str(241 + i), duration=d) for i, d in enumerate((1800, 1900))]
        parts = [{'part_index': i, 'versions': [v]} for i, v in enumerate(files, 1)]
        film = dict(MOVIE, playback_variants=[{'parts': parts, 'total_duration': 3700}])

        def play(offset):
            session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(), 201), routes={WATCH_ROUTE: NO_WATCH})
            movie = tile(server(session), film).reload()
            player = plexplayer.PlexPlayer(movie, offset)
            player.build()
            return player, starts(session)[0]['json']

        first, _ = play(0)
        self.assertTrue(first.hasMoreParts())
        self.assertEqual(first.getNextPartOffset(), 1800000)
        second, start = play(first.getNextPartOffset())
        self.assertEqual((start['file_id'], start['start_position']), ('242', 0))
        self.assertEqual((second.startOffset, second.metadata.partDuration), (1800, 1900000))
        self.assertFalse(second.hasMoreParts())
        resumed, start = play(1860000)
        self.assertEqual(start['file_id'], '242')
        self.assertLessEqual(start['start_position'], 60)
        self.assertGreater(start['start_position'], 50)
        self.assertTrue(resumed.offsetIsValid(1860))

        # A fractional boundary can round down when converted through seconds.
        files[0]['duration'] = 1024.003
        first, _ = play(0)
        self.assertEqual(first.getNextPartOffset(), 1024003)
        _, start = play(first.getNextPartOffset())
        self.assertEqual(start['file_id'], '242')

    def test_multipart_chain_carries_every_later_files_length(self):
        # the OSD adds up the later files' lengths (seekdialog's time.add): each link needs its own
        files = [dict(MOVIE['versions'][0], file_id=str(241 + i), duration=d) for i, d in enumerate((1800, 1900, 2000))]
        parts = [{'part_index': i, 'versions': [v]} for i, v in enumerate(files, 1)]
        film = dict(MOVIE, playback_variants=[{'parts': parts, 'total_duration': 5700}])
        session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(), 201), routes={WATCH_ROUTE: NO_WATCH})
        player = plexplayer.PlexPlayer(tile(server(session), film).reload(), 0)
        player.build()
        links, link = [], player.metadata.nextPart
        while link:
            links.append((link.partIndex, link.startOffset, link.partDuration))
            link = link.nextPart
        self.assertEqual(links, [(1, 1800.0, 1900000), (2, 3700.0, 2000000)])
        self.assertEqual(player.getNextPartOffset(), 1800000)

    def test_a_movie_plays_its_original(self):
        player = self.built(ok(decision(), 201))

        start = starts(self.session)[0]
        self.assertIn(BASE + '/playback/capabilities', [call['url'] for call in self.session.calls])
        body = start['json']
        self.assertEqual(
            (body['installation_id'], body['protocol_version'], body['file_id'], body['profile_id']),
            ('inst-1', 3, '241', 'p1'),
        )
        self.assertEqual(
            (body['progress_persistence'], body['quality_preference'], body['subtitle_fidelity_preference']),
            ('server', 'auto', 'preserve'),
        )
        self.assertRegex(body['playback_attempt_id'], r'^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$')
        caps = body['client_capabilities']
        self.assertEqual(caps['video_evidence'], 'declared')
        self.assertTrue({'hevc', 'h264'} <= set(caps['codecs_video']))
        self.assertTrue({'truehd', 'dts', 'eac3'} <= set(caps['codecs_audio']))
        self.assertIn('mkv', caps['containers'])
        original = body['client_playback_context']['deliveries']['original_http']
        self.assertTrue(original['enabled'] and original['supported_on_device'])
        self.assertEqual(body['audio_track_index'], 0)
        # Kodi renders the file's own subtitles; Silo's subtitle index is another numbering (protocol section 8)
        self.assertNotIn('subtitle_track_index', body)

        meta = player.metadata
        self.assertEqual(meta.streamUrls, ['http://silo.lan:8090/api/v2/stream/S1?st=t'])
        self.assertFalse(meta.isTranscoded)
        self.assertEqual(meta.playStart, 0)
        self.assertIs(player.getServerDecision(), player)

    def built_with(self, quality=16, disableHdr=False):
        session = playback_session(ok(decision(), 201))
        movie = tile(server(session), MOVIE).reload()
        settings = type(movie.settings)
        preference = settings.getPreference

        def getPreference(self, name, default=None):
            return disableHdr if name == 'disable_hdr' else preference(self, name, default)

        with (
            mock.patch.object(settings, 'getQualityIndex', lambda self, kind: quality),
            mock.patch.object(settings, 'getPreference', getPreference),
        ):
            plexplayer.PlexPlayer(movie, 0).build()
        return starts(session)[0]['json']

    def test_original_quality_has_no_cap(self):
        body = self.built_with(16)

        self.assertEqual(body['quality_preference'], 'auto')
        self.assertNotIn('bandwidth_cap_kbps', body)

    def test_a_lower_quality_is_a_bitrate_cap(self):
        body = self.built_with(7)  # 3 Mbps on PM4K's ladder

        self.assertEqual((body['quality_preference'], body['bandwidth_cap_kbps']), ('auto', 3000))

    def test_hdr_turned_off_asks_for_sdr(self):
        body = self.built_with(disableHdr=True)

        caps = body['client_capabilities']
        self.assertFalse(caps['hdr'])
        self.assertEqual(caps['hdr_details']['dolby_vision_profiles'], [])
        self.assertFalse(caps['hdr_details']['hdr10'])

    def test_resuming_starts_where_it_was(self):
        player = self.built(ok(decision(start=596.5), 201), offset=600000)

        self.assertAlmostEqual(starts(self.session)[0]['json']['start_position'], 596.5)
        self.assertEqual(player.metadata.playStart, 596)

    def test_a_transcode_with_the_whole_timeline_seeks_as_the_original_does(self):
        player = self.built(ok(decision('server_transcode_hls', '/api/v2/playback/transcode/S1/master.m3u8'), 201))

        self.assertFalse(player.metadata.isTranscoded)
        self.assertEqual(player.metadata.streamUrls, ['http://silo.lan:8090/api/v2/playback/transcode/S1/master.m3u8'])

    def test_a_growing_window_plays_as_a_transcode(self):
        growing = decision('server_remux_hls', '/api/v2/playback/transcode/S1/master.m3u8')
        growing['playback_plan']['timeline'].update(can_seek_anywhere=False, stream_origin_seconds=598.0)

        player = self.built(ok(growing, 201))

        self.assertTrue(player.metadata.isTranscoded)

    def test_a_refusal_says_why(self):
        refusal = {
            'protocol_version': 3,
            'server_features': [],
            'outcome': 'terminal',
            'terminal': {'reason': 'stream_limit_reached', 'message': 'Too many streams', 'retryable': True},
        }

        with self.assertRaises(serverdecision.DecisionFailure) as raised:
            self.built(ok(refusal, 201))

        self.assertEqual(raised.exception.reason, 'Too many streams')

    def test_a_new_installation_is_asked_for_again(self):
        player = self.built(
            problem(409, 'installation_changed'), ok(dict(CAPABILITIES, installation_id='inst-2')), ok(decision(), 201)
        )

        self.assertEqual(starts(self.session)[1]['json']['installation_id'], 'inst-2')
        self.assertEqual(player.metadata.streamUrls, ['http://silo.lan:8090/api/v2/stream/S1?st=t'])

    def test_requests_subrip_sidecar_only_when_server_advertises_it(self):
        caps = dict(CAPABILITIES, features=['playback_plan_v3', 'subrip_sidecar_v1', 'header_authenticated_media_v1'])
        session = FakeSession(ok(MOVIE), ok(caps), ok(decision(), 201), routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), MOVIE).reload()
        plexplayer.PlexPlayer(movie, 0).build()

        self.assertEqual(starts(session)[0]['json']['client_features'], ['playback_plan_v3', 'subrip_sidecar_v1'])

    def test_omits_subrip_sidecar_when_server_does_not_advertise_it(self):
        self.built(ok(decision(), 201))

        self.assertEqual(starts(self.session)[0]['json']['client_features'], ['playback_plan_v3'])

    def test_installation_change_refreshes_negotiated_features(self):
        upgraded = dict(CAPABILITIES, installation_id='inst-2', features=['playback_plan_v3', 'subrip_sidecar_v1'])
        self.built(problem(409, 'installation_changed'), ok(upgraded), ok(decision(), 201))

        first, second = starts(self.session)
        self.assertEqual(first['json']['client_features'], ['playback_plan_v3'])
        self.assertEqual(second['json']['client_features'], ['playback_plan_v3', 'subrip_sidecar_v1'])
        self.assertNotEqual(first['json']['playback_attempt_id'], second['json']['playback_attempt_id'])


class SiloProgressTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        session = playback_session(ok(decision(), 201))
        self.server = server(session)
        movie = tile(self.server, MOVIE).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        self.session = session

    def timeline(self, state, ms):
        self.server.reportTimeline({'ratingKey': 'movie-tmdb-718821', 'state': state, 'time': ms})

    def test_playing_and_paused_are_progress(self):
        self.session.queue(ok({'outcome': 'applied'}), ok({'outcome': 'applied'}))

        self.timeline('playing', 60000)
        self.timeline('paused', 61500)

        self.assertEqual([c['url'] for c in self.session.calls[4:]], [BASE + '/playback/S1/progress'] * 2)
        self.assertEqual(
            [c['json'] for c in self.session.calls[4:]],
            [
                {'installation_id': 'inst-1', 'sequence': 1, 'position': 60.0, 'is_paused': False},
                {'installation_id': 'inst-1', 'sequence': 2, 'position': 61.5, 'is_paused': True},
            ],
        )

    def test_stopped_stops_the_attempt_once(self):
        self.session.queue(ok({'outcome': 'stopped'}))

        self.timeline('stopped', 90000)
        self.timeline('stopped', 90000)

        self.assertEqual(len(self.session.calls), 5)
        stop = self.session.calls[4]
        self.assertEqual((stop['method'], stop['url']), ('DELETE', BASE + '/playback/S1'))
        self.assertTrue(
            re.match(r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$', stop['json']['stop_id'])
        )
        self.assertEqual(
            (stop['json']['position'], stop['json']['sequence'], stop['json']['is_paused']), (90.0, 1, False)
        )

    def test_an_ended_session_is_let_go(self):
        self.session.queue(problem(404, 'not_found'))

        self.timeline('playing', 60000)
        self.timeline('playing', 75000)

        self.assertEqual(len(self.session.calls), 5)  # the 404'd progress; nothing after


class SiloMultipartProgressTest(KodiTestCase):
    """Kodi's timeline counts the whole presentation; an attempt plays one file and Silo counts that file's seconds."""

    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        files = [dict(MOVIE['versions'][0], file_id=str(241 + i), duration=d) for i, d in enumerate((1800, 1900))]
        parts = [{'part_index': i, 'versions': [v]} for i, v in enumerate(files, 1)]
        film = dict(MOVIE, playback_variants=[{'parts': parts, 'total_duration': 3700}])
        self.session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(start=60.0), 201),
                                   routes={WATCH_ROUTE: NO_WATCH})
        self.server = server(self.session)
        movie = tile(self.server, film).reload()
        plexplayer.PlexPlayer(movie, 1860000).build()

    def timeline(self, state, ms):
        self.server.reportTimeline({'ratingKey': 'movie-tmdb-718821', 'state': state, 'time': ms})

    def test_progress_and_stop_carry_the_files_own_seconds(self):
        self.session.queue(ok({'outcome': 'applied'}), ok({'outcome': 'stopped'}))

        self.timeline('playing', 1900000)
        self.timeline('stopped', 1910000)

        progress, stop = self.session.calls[-2:]
        self.assertEqual(progress['url'], BASE + '/playback/S1/progress')
        self.assertEqual(progress['json']['position'], 100.0)
        self.assertEqual(stop['json']['position'], 110.0)

    def test_a_subtitle_replan_asks_from_the_files_own_second(self):
        self.session.queue(ok({'outcome': 'applied'}), ok({'outcome': 'unplayable'}))

        self.timeline('playing', 1900000)
        self.server.playback.attempts['movie-tmdb-718821'].refresh()

        self.assertEqual(self.session.calls[-1]['json']['position_seconds'], 100.0)


class SiloPartChangeTest(KodiTestCase):
    def test_a_subtitle_remembered_in_one_file_is_not_applied_to_the_next(self):
        # playback-m02, m11: the cached subtitle index counts that file's tracks; the next file has its own selection
        ensure_plex_interface()
        files = [dict(MOVIE['versions'][0], file_id=str(241 + i), duration=d) for i, d in enumerate((1800, 1900))]
        parts = [{'part_index': i, 'versions': [v]} for i, v in enumerate(files, 1)]
        film = dict(MOVIE, playback_variants=[{'parts': parts, 'total_duration': 3700}])
        session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(), 201),
                              ok({'outcome': 'stopped'}), ok(decision(), 201), routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), film).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        self.assertIsNotNone(movie.selectedSubtitleStream(fallback=True))  # remembers the first file's track
        plexplayer.PlexPlayer(movie, 1860000).build()
        self.assertIsNone(movie.selectedSubtitleStream())


class SiloUnknownFinalPartTest(KodiTestCase):
    """A split film whose last file has no length: what Silo knows of the runtime still bounds that file's seeks."""

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def play(self, offset, total=None, **film_fields):
        files = [dict(MOVIE['versions'][0], file_id=str(241 + i), duration=d) for i, d in enumerate((1800, None))]
        parts = [{'part_index': i, 'versions': [v]} for i, v in enumerate(files, 1)]
        variant = {'parts': parts}
        if total:
            variant['total_duration'] = total
        film = dict(MOVIE, playback_variants=[variant], **film_fields)
        session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(), 201), routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), film).reload()
        player = plexplayer.PlexPlayer(movie, offset)
        player.build()
        return movie, player

    def test_the_last_file_has_what_remains_of_the_known_total(self):
        _, player = self.play(1860000, total=3700)
        self.assertEqual(player.metadata.partDuration, 1900000)
        self.assertTrue(player.offsetIsValid(3000))
        self.assertFalse(player.offsetIsValid(4000))

    def test_the_last_file_has_what_remains_of_the_catalog_runtime(self):
        movie, player = self.play(1860000)  # MOVIE's runtime is 123 minutes
        self.assertEqual(movie.duration.asInt(), 7380000)
        self.assertEqual(player.metadata.partDuration, 7380000 - 1800000)

    def test_the_runtime_survives_a_split_with_flat_files_listed(self):
        movie, _ = self.play(0, duration_seconds=3700)  # MOVIE lists a flat file of 7344 s, which is not the runtime
        self.assertEqual(movie.duration.asInt(), 3700000)

    def test_without_any_runtime_the_last_file_can_still_seek_in_place(self):
        movie, player = self.play(1860000, runtime=0)
        self.assertFalse(movie.duration.asInt())
        self.assertEqual(player.metadata.partDuration, 0)
        self.assertTrue(player.offsetIsValid(3000))
        self.assertFalse(player.offsetIsValid(1000))


class SiloTimelinesTest(KodiTestCase):
    """The player's timelines (nowplayingmanager) go to a Silo server's attempt, not to Plex's /:/timeline."""

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_timeline_is_progress(self):
        session = playback_session(ok(decision(), 201), ok({'outcome': 'applied'}))
        srv = server(session)
        movie = tile(srv, MOVIE).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        manager = nowplayingmanager.NowPlayingManager()
        item = util.AttributeDict(ratingKey='movie-tmdb-718821', duration=7344000, key=movie.key)

        manager.updatePlaybackState('video', item, 'playing', 42000, server=srv)
        manager.waitForTimelines(5)

        self.assertEqual(session.calls[4]['url'], BASE + '/playback/S1/progress')
        self.assertEqual(session.calls[4]['json']['position'], 42.0)

    def test_the_worker_ends_when_idle(self):
        """The add-on's exit waits for every thread (lib/main.py waitForThreads()): an idle worker that never ended
        made it hard-exit, and Kodi then reopened the half-closed add-on (seen on the box, 2026-11-24)."""
        import threading
        import time

        session = playback_session(ok(decision(), 201), ok({'outcome': 'applied'}))
        srv = server(session)
        movie = tile(srv, MOVIE).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        manager = nowplayingmanager.NowPlayingManager()
        item = util.AttributeDict(ratingKey='movie-tmdb-718821', duration=7344000, key=movie.key)
        manager.updatePlaybackState('video', item, 'playing', 42000, server=srv)
        manager.waitForTimelines(5)

        deadline = time.time() + 5
        while time.time() < deadline and any(t.name == 'silo.timelines' for t in threading.enumerate()):
            time.sleep(0.1)

        self.assertFalse(any(t.name == 'silo.timelines' for t in threading.enumerate()))


class SiloPlayerSeamsTest(KodiTestCase):
    """What the player's seek dialog asks of the item's server: its signals (the timeline and stream-terminated
    callbacks it subscribes), and for the playback info panel a Plex transcode session, which Silo has none of."""

    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_signals(self):
        srv = server(FakeSession())
        heard = []

        def callback(**kwargs):
            heard.append(kwargs)

        srv.on('np:timelineResponse', callback)
        srv.trigger('np:timelineResponse', response='r')
        srv.off('np:timelineResponse', callback)
        srv.trigger('np:timelineResponse', response='again')

        self.assertEqual(heard, [{'response': 'r'}])

    def test_no_transcode_session(self):
        from plexnet import exceptions

        srv = server(FakeSession())

        with self.assertRaises(exceptions.NotFound):
            srv.findVideoSession('session', 'movie-tmdb-718821')
        self.assertEqual(list(srv.sessions), [])

    def test_a_stream_urls_token_is_kept_out_of_the_log(self):
        cleaned = util.cleanToken('http://silo.lan:8090/api/v2/stream/S1?st=eyJhbGci.secret&seek=5')

        self.assertEqual(cleaned, 'http://silo.lan:8090/api/v2/stream/S1?st=****&seek=5')
