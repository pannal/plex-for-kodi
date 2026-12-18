"""
Subtitles from Silo beyond the file's own (decision D14): a subtitle file stored beside the video (an external track)
loads from the URL the attempt's plan lists for it (playback protocol v3, section 8), and
Plex Uno's subtitle download dialog searches and downloads through Silo (POST /api/v2/subtitles/search and
/download), then shows the new subtitle from the attempt's refreshed plan (a track_change replan). Responses are
written inline in the shape of /api/v2/openapi.json (Silo build-2987).
"""

import copy
from pathlib import Path
from unittest.mock import Mock, patch

from plexnet import plexplayer

from .base import KodiTestCase, ensure_plex_interface
from .silonet_fakes import FakeResponse, FakeSession, problem
from .test_silonet_detail import MOVIE, server, tile
from .test_silonet_playback import CAPABILITIES, NO_WATCH, WATCH_ROUTE, decision

BASE = 'http://silo.lan:8090/api/v2'
HOST = 'http://silo.lan:8090'


def ok(body, status=200):
    return FakeResponse(status, body)


def withExternal():
    detail = copy.deepcopy(MOVIE)
    detail['versions'][0]['subtitle_tracks'] = [
        {'index': 7, 'language': 'de', 'codec': 'subrip', 'title': 'German (file)', 'external': True},
        {'index': 4, 'language': 'en', 'codec': 'subrip', 'title': 'English', 'external': False},
    ]
    return detail


def planWith(*entries):
    answer = decision()
    answer['playback_plan']['plan_id'] = 'plan:1'
    answer['playback_plan']['plan_attempt_key'] = 'v3:1'
    answer['playback_plan']['subtitle'] = {'mode': 'off', 'inventory': list(entries)}
    return answer


EXTERNAL = {
    'track_id': 'file:241:subtitle:0',
    'combined_index': 0,
    'source': 'external',
    'delivery': 'sidecar',
    'language': 'deu',
    'url': '/api/v2/stream/S1/subtitles/0.vtt?file_id=241&external_subtitle_key=k1',
}
EMBEDDED = {
    'track_id': 'file:241:subtitle:1',
    'combined_index': 1,
    'source': 'embedded',
    'delivery': 'sidecar',
    'stream_index': 4,
    'url': '/api/v2/stream/S1/subtitles/1.vtt?file_id=241&embedded_stream_index=4',
}
DOWNLOADED = {
    'track_id': 'file:241:subtitle:2',
    'combined_index': 2,
    'source': 'downloaded',
    'delivery': 'sidecar',
    'url': '/api/v2/stream/S1/subtitles/2.vtt?file_id=241&downloaded_subtitle_id=st1',
}


RESULT = {
    'id': 'r1',
    'provider': 'opensubtitles',
    'language': 'en',
    'release_name': 'Twisters.2024.1080p',
    'format': 'srt',
    'score': 92.5,
    'downloads': 10,
    'hearing_impaired': False,
}


class SiloSubtitleFilesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_authenticated_subtitle_is_downloaded_before_kodi_gets_a_path(self):
        from lib import player

        vtt = FakeResponse()
        vtt.content = b'WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nExample\n'
        session = FakeSession(
            ok(withExternal()),
            ok(CAPABILITIES),
            ok(planWith(EXTERNAL), 201),
            problem(401, 'expired_token'),
            ok({'access_token': 'A2', 'refresh_token': 'R2'}),
            vtt,
            FakeResponse(204),
            routes={WATCH_ROUTE: NO_WATCH},
        )
        srv = server(session)
        srv.client.credentials.refreshToken = 'R1'
        srv.client.credentials.profileToken = 'PT1'
        movie = tile(srv, withExternal()).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        sub = movie.subtitleStreams[1]
        self.assertEqual(sub.getSubtitleServerPath(), HOST + EXTERNAL['url'])

        kodi = Mock()
        kodi.playerObject = None
        kodi.video.server = srv
        kodi.video.selectedSubtitleStream.return_value = sub
        handler = player.SeekPlayerHandler(kodi)
        handler.mode = handler.MODE_ABSOLUTE
        handler.playbackID = 'playback'
        rpc = Mock()
        rpc.Player.GetActivePlayers.return_value = []
        with patch.object(player.kodijsonrpc, 'rpc', rpc):
            handler.setSubtitles(do_sleep=False, honor_forced_subtitles_override=False, honor_deselect_subtitles=False)
        path = Path(kodi.setSubtitles.call_args.args[0])
        self.assertEqual(path.read_bytes(), vtt.content)
        self.assertEqual(path.suffix, '.vtt')
        request = session.calls[-1]
        self.assertEqual(request['headers']['Authorization'], 'Bearer A2')
        self.assertEqual(request['headers']['X-Profile-Id'], 'p1')
        self.assertEqual(request['headers']['X-Profile-Token'], 'PT1')
        self.assertFalse(request['allow_redirects'])
        self.assertEqual(srv.subtitlePlaybackPath(sub.getSubtitlePath()), str(path))
        srv.playback.attemptFor('241').stop()
        self.assertFalse(path.exists())

    def test_subtitle_redirect_does_not_send_profile_credentials_to_another_origin(self):
        redirect = FakeResponse(302, headers={'Location': 'https://other.example/sub.vtt'})
        session = FakeSession(
            ok(withExternal()), ok(CAPABILITIES), ok(planWith(EXTERNAL), 201), redirect, routes={WATCH_ROUTE: NO_WATCH}
        )
        srv = server(session)
        srv.client.credentials.profileToken = 'PT1'
        movie = tile(srv, withExternal()).reload()
        plexplayer.PlexPlayer(movie, 0).build()

        self.assertIsNone(srv.subtitlePlaybackPath(movie.subtitleStreams[1].getSubtitlePath()))
        self.assertEqual(session.calls[-1]['url'], HOST + EXTERNAL['url'])
        self.assertFalse(session.calls[-1]['allow_redirects'])

    def test_a_subtitle_file_beside_the_video_plays_from_the_plan(self):
        session = FakeSession(ok(withExternal()), ok(CAPABILITIES), ok(planWith(EXTERNAL, EMBEDDED), 201),
                              routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), withExternal()).reload()
        plexplayer.PlexPlayer(movie, 0).build()

        subtitles = movie.subtitleStreams

        self.assertEqual([s.title for s in subtitles], ['English', 'German (file)'])  # Kodi's own tracks first
        self.assertEqual(subtitles[0].typeIndex, 0)
        self.assertEqual(subtitles[1].getSubtitleServerPath(), HOST + EXTERNAL['url'])

    def test_subtitle_auth_not_attached_without_token_or_for_foreign_origin(self):
        foreign = dict(EXTERNAL, url='https://other.example/sub.vtt')
        session = FakeSession(ok(withExternal()), ok(CAPABILITIES), ok(planWith(foreign), 201),
                              routes={WATCH_ROUTE: NO_WATCH})
        srv = server(session)
        movie = tile(srv, withExternal()).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        self.assertEqual(movie.subtitleStreams[1].getSubtitleServerPath(), 'https://other.example/sub.vtt')
        self.assertEqual(srv.subtitlePlaybackPath(movie.subtitleStreams[1].getSubtitlePath()), foreign['url'])

        session2 = FakeSession(ok(withExternal()), ok(CAPABILITIES), ok(planWith(EXTERNAL), 201),
                               routes={WATCH_ROUTE: NO_WATCH})
        srv2 = server(session2)
        srv2.client.credentials.accessToken = None
        movie2 = tile(srv2, withExternal()).reload()
        plexplayer.PlexPlayer(movie2, 0).build()
        self.assertEqual(movie2.subtitleStreams[1].getSubtitleServerPath(), HOST + EXTERNAL['url'])
        self.assertIsNone(srv2.subtitlePlaybackPath(movie2.subtitleStreams[1].getSubtitlePath()))

    def test_default_port_origin_still_downloads_with_auth(self):
        from silonet.client import Credentials, SiloClient
        from silonet.server import SiloServer
        from lib.silo import StoredServer
        from .test_silonet_detail import DEVICE

        absolute = dict(EXTERNAL, url='https://silo.lan/api/v2/stream/S1/subtitles/0.vtt?file_id=241')
        watch_https = WATCH_ROUTE.replace(HOST, 'https://silo.lan:443')
        vtt = FakeResponse()
        vtt.content = b'WEBVTT\n'
        session = FakeSession(ok(withExternal()), ok(CAPABILITIES), ok(planWith(absolute), 201), vtt, FakeResponse(204),
                              routes={watch_https: NO_WATCH})
        client = SiloClient('https://silo.lan:443', DEVICE, Credentials(accessToken='A1', profileId='p1'), session=session)
        srv = SiloServer(StoredServer('https://silo.lan:443', 'srv-1', 'Silo'), client)
        movie = tile(srv, withExternal()).reload()
        plexplayer.PlexPlayer(movie, 0).build()
        path = Path(srv.subtitlePlaybackPath(movie.subtitleStreams[1].getSubtitlePath()))
        self.assertEqual(path.read_bytes(), vtt.content)
        self.assertEqual(session.calls[-1]['url'], absolute['url'])
        self.assertEqual(session.calls[-1]['headers']['Authorization'], 'Bearer A1')
        srv.playback.attemptFor('241').stop()

    def test_subrip_sidecar_delivers_original_srt_for_external_and_downloaded_tracks(self):
        caps = dict(CAPABILITIES, features=['playback_plan_v3', 'subrip_sidecar_v1'])
        ext_srt = dict(
            EXTERNAL,
            url='/api/v2/stream/S1/subtitles/0.srt?file_id=241&external_subtitle_key=k1&original=1',
        )
        dl_srt = dict(
            DOWNLOADED,
            url='/api/v2/stream/S1/subtitles/2.srt?file_id=241&downloaded_subtitle_id=st1&original=1',
        )
        srt_bytes = b'1\n00:00:01,000 --> 00:00:02,000\nExample\n'
        ext_resp = FakeResponse()
        ext_resp.content = srt_bytes
        dl_resp = FakeResponse()
        dl_resp.content = srt_bytes
        stored = {
            'subtitle': {
                'id': 'st1',
                'media_file_id': '241',
                'provider': 'opensubtitles',
                'language': 'en',
                'format': 'srt',
                'release_name': 'Twisters.2024.1080p',
                'score': 92.5,
                'hearing_impaired': False,
                'created_at': '2026-11-24T00:00:00.000Z',
                'timing': {},
            }
        }
        session = FakeSession(
            ok(withExternal()),
            ok({'results': [RESULT], 'warnings': []}),
            ok(caps),
            ok(planWith(ext_srt), 201),
            ext_resp,
            ok(stored),
            ok(planWith(ext_srt, dl_srt)),
            dl_resp,
            FakeResponse(204),
            routes={WATCH_ROUTE: NO_WATCH},
        )
        srv = server(session)
        movie = tile(srv, withExternal()).reload()
        found = movie.findSubtitles(language='en')
        plexplayer.PlexPlayer(movie, 0).build()

        start_call = next(c for c in session.calls if c['url'] == BASE + '/playback/start')
        self.assertEqual(start_call['json']['client_features'], ['playback_plan_v3', 'subrip_sidecar_v1'])

        ext_path = Path(srv.subtitlePlaybackPath(movie.subtitleStreams[1].getSubtitlePath()))
        self.assertEqual(ext_path.suffix, '.srt')
        self.assertEqual(ext_path.read_bytes(), srt_bytes)
        self.assertEqual(session.calls[-1]['url'], HOST + ext_srt['url'])

        stream = movie.downloadSubtitles(found[0].key)
        replan_call = next(c for c in session.calls if c['url'] == BASE + '/playback/S1/replan')
        self.assertEqual(replan_call['json']['client_features'], ['playback_plan_v3', 'subrip_sidecar_v1'])

        dl_path = Path(srv.subtitlePlaybackPath(stream.getSubtitlePath()))
        self.assertEqual(dl_path.suffix, '.srt')
        self.assertEqual(dl_path.read_bytes(), srt_bytes)
        self.assertEqual(session.calls[-1]['url'], HOST + dl_srt['url'])
        srv.playback.attemptFor('241').stop()


class SiloSubtitleSearchTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def movie(self, *responses):
        session = FakeSession(ok(MOVIE), *responses, routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), MOVIE).reload()
        self.session = session
        return movie

    def test_search(self):
        movie = self.movie(ok({'results': [RESULT], 'warnings': []}))

        found = movie.findSubtitles(language='en')

        call = self.session.calls[1]
        self.assertEqual(
            (call['method'], call['url'], call['json']),
            ('POST', BASE + '/subtitles/search', {'media_file_id': '241', 'languages': ['en']}),
        )
        self.assertEqual(
            [(f.providerTitle, f.title, f.score.asInt(), f.downloaded.asBool()) for f in found],
            [('opensubtitles', 'Twisters.2024.1080p', 92, False)],
        )

    def test_a_download_shows_from_the_refreshed_plan(self):
        stored = {
            'subtitle': {
                'id': 'st1',
                'media_file_id': '241',
                'provider': 'opensubtitles',
                'language': 'en',
                'format': 'srt',
                'release_name': 'Twisters.2024.1080p',
                'score': 92.5,
                'hearing_impaired': False,
                'created_at': '2026-11-24T00:00:00.000Z',
                'timing': {},
            }
        }
        movie = self.movie(
            ok({'results': [RESULT], 'warnings': []}),
            ok(CAPABILITIES),
            ok(planWith(), 201),
            ok(stored),
            ok(planWith(DOWNLOADED)),
        )
        found = movie.findSubtitles(language='en')
        plexplayer.PlexPlayer(movie, 0).build()

        stream = movie.downloadSubtitles(found[0].key)

        download, replan = self.session.calls[5], self.session.calls[6]
        self.assertEqual(
            (download['url'], download['json']['provider'], download['json']['subtitle_id']),
            (BASE + '/subtitles/download', 'opensubtitles', 'r1'),
        )
        self.assertEqual((replan['url'], replan['json']['operation']), (BASE + '/playback/S1/replan', 'track_change'))
        self.assertTrue(stream.isSelected())
        self.assertEqual(stream.getSubtitleServerPath(), HOST + DOWNLOADED['url'])


class SubtitleStreamIdsTest(KodiTestCase):
    def test_subtitle_files_without_an_index_keep_apart(self):
        # Silo's index is optional on a track (VersionSubtitleTrack): files beside the video may have none
        from silonet import detail

        version = {
            'file_id': '241',
            'subtitle_tracks': [
                {'index': 2, 'language': 'de', 'external': False},
                {'language': 'en', 'external': True},
                {'language': 'fr', 'external': True},
            ],
        }

        streams = [s for s in detail.mediaElement(version).iter('Stream') if s.get('streamType') == '3']

        self.assertEqual(len({s.get('id') for s in streams}), 3)
        self.assertEqual(
            [s.get('key') for s in streams],
            [None, '/silo/subtitles/241/external/0', '/silo/subtitles/241/external/1'],
        )
