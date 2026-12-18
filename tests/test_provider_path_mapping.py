"""
Path mapping on Silo and Jellyfin, as Plex does it: a library's folders on the server are its locations, which the
library menu's "Map path" rows map to a Kodi source (path_mapping.json). A Plex library lists its folders itself; a Silo
or Jellyfin one gets them from the server (GET /api/v2/libraries, GET /Library/VirtualFolders), which may refuse an
account that isn't an admin. A mapped file the server sends unchanged (Silo's original, Jellyfin's direct play) plays
straight from that source, while the playback stays the server's; a remux or transcode never does.
"""

import copy
import os
import shutil
import tempfile
from unittest import mock
from xml.etree import ElementTree

from plexnet import plexlibrary, plexpart, plexplayer

from lib import path_mapping
from lib.path_mapping import pmm

from . import test_jellynet_playback as jf
from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import FakeResponse as JellyfinResponse
from .jellynet_fakes import FakeSession as JellyfinSession
from .jellynet_fakes import problem as jellyfinProblem
from .silonet_fakes import FakeSession, problem
from .test_silonet_detail import MOVIE, server, tile
from .test_silonet_playback import CAPABILITIES, NO_WATCH, WATCH_ROUTE, decision, ok

SERVER_ROOT = '/data/media/radarr-sqp1/'
FILM: dict = copy.deepcopy(MOVIE)
FILM['versions'][0]['file_path'] = SERVER_ROOT + 'Heat (1995)/Heat.mkv'
LIBRARIES = ok(
    {
        'items': [
            {'id': '2', 'name': '2160p Movies', 'type': 'movies'},
            {'id': '5', 'name': '2160p Shows', 'type': 'series'},
        ]
    }
)
LIBRARY_PATHS = ok(
    {
        'items': [
            {'id': '2', 'name': '2160p Movies', 'type': 'movies', 'paths': ['/data/media/radarr-sqp1']},
            {'id': '5', 'name': '2160p Shows', 'type': 'series', 'paths': ['/data/media/tv', '/data/media/anime/']},
        ]
    }
)
USER_VIEWS = JellyfinResponse(
    200,
    {
        'Items': [
            {'Id': 'lib-movies', 'Name': 'Movies', 'CollectionType': 'movies', 'ImageTags': {}},
            {'Id': 'lib-shows', 'Name': 'Shows', 'CollectionType': 'tvshows', 'ImageTags': {}},
        ],
        'TotalRecordCount': 2,
    },
)
VIRTUAL_FOLDERS = JellyfinResponse(
    200,
    [
        {'Name': 'Movies', 'ItemId': 'lib-movies', 'CollectionType': 'movies', 'Locations': ['/data/media/movies']},
        {'Name': 'Shows', 'ItemId': 'lib-shows', 'CollectionType': 'tvshows',
         'Locations': ['/data/media/tv', '/data/media/anime/']},
    ],
)


class MappedShareCase(KodiTestCase):
    """path_mapping.json mapping a temporary folder (the Kodi source) to SERVER_ROOT on the server named server_name."""

    server_name = None
    server_root = None

    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.share = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.share)
        for patch in (
            mock.patch.object(pmm, 'PATH_MAP', {self.server_name: {self.share + os.sep: self.server_root}}),
            mock.patch.object(pmm, 'BROKEN_MAP', {}),
            mock.patch.object(pmm, 'NOTIFIED', set()),
            mock.patch.object(plexpart.addonSettings, 'verifyMappedFiles', True),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def onShare(self, relative):
        local = os.path.join(self.share, *relative.split('/'))
        os.makedirs(os.path.dirname(local), exist_ok=True)
        open(local, 'w').close()
        return local


class PlexLibraryLocationsTest(KodiTestCase):
    def test_a_library_that_lists_its_folders_keeps_them_and_asks_nothing(self):
        data = ElementTree.Element('Directory', {'key': '1', 'type': 'movie', 'title': 'Movies'})
        ElementTree.SubElement(data, 'Location', {'id': '1', 'path': '/srv/movies'})
        ElementTree.SubElement(data, 'Location', {'id': '2', 'path': 'D:\\Films\\'})
        plex = mock.Mock(spec=['name'])  # no libraryLocations(): a Plex server

        section = plexlibrary.LibrarySection(data, server=plex)

        self.assertEqual(section.locations, ['/srv/movies/', 'D:\\Films\\'])

    def test_a_server_that_cant_list_folders_gives_none(self):
        data = ElementTree.Element('Directory', {'key': '1', 'type': 'movie', 'title': 'Movies'})
        self.assertEqual(plexlibrary.LibrarySection(data, server=mock.Mock(spec=['name'])).locations, [])


class SiloLibraryLocationsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_librarys_folders_are_its_locations(self):
        session = FakeSession(LIBRARIES, LIBRARY_PATHS)
        movies, shows = plexlibrary.Library(None, server=server(session)).sections()

        self.assertEqual(shows.locations, ['/data/media/tv/', '/data/media/anime/'])
        self.assertEqual(movies.locations, [SERVER_ROOT])
        self.assertTrue(session.calls[1]['url'].endswith('/api/v2/libraries'))
        self.assertEqual(len(session.calls), 2)  # asked once

    def test_folders_silo_couldnt_list_are_asked_again(self):
        session = FakeSession(LIBRARIES, problem(503, 'dependency_unavailable'), LIBRARY_PATHS)
        movies = plexlibrary.Library(None, server=server(session)).sections()[0]

        self.assertEqual(movies.locations, [])  # Silo restarting when the sidebar was built
        self.assertEqual(movies.locations, [SERVER_ROOT])

    def test_folders_silo_wont_list_are_none(self):
        # GET /api/v2/libraries is refused to an account that isn't an admin
        session = FakeSession(LIBRARIES, problem(403, 'forbidden'))
        movies = plexlibrary.Library(None, server=server(session)).sections()[0]

        self.assertEqual(movies.locations, [])
        self.assertEqual(movies.locations, [])
        self.assertEqual(len(session.calls), 2)  # not asked again


class SiloMappedPlaybackTest(MappedShareCase):
    server_name = 'Silo'
    server_root = SERVER_ROOT

    def play(self, delivery='original_http', film=FILM):
        """What Kodi is handed to play the film as Silo plans it, and the requests made."""
        # the watch info is read beside the playback start (plexplayer._buildSilo()): routed, not queued
        session = FakeSession(ok(film), ok(CAPABILITIES), ok(decision(delivery), 201), routes={WATCH_ROUTE: NO_WATCH})
        movie = tile(server(session), film).reload()
        meta = plexplayer.PlexPlayer(movie, 0).build()
        return meta, session.calls

    def test_a_mapped_original_plays_the_local_file(self):
        local = self.onShare('Heat (1995)/Heat.mkv')

        meta, calls = self.play()

        self.assertEqual((meta.streamUrls, meta.isMapped, meta.isRequestToServer), ([local], True, False))
        self.assertTrue(any(c['url'].endswith('/api/v2/playback/start') for c in calls))  # still Silo's playback

    def test_a_transcode_never_plays_the_local_file(self):
        self.onShare('Heat (1995)/Heat.mkv')

        meta, _calls = self.play('server_transcode_hls')

        self.assertFalse(meta.isMapped)
        self.assertTrue(meta.streamUrls[0].startswith('http://silo.lan:8090/'))

    def test_a_missing_mapped_file_plays_silos_stream(self):
        with mock.patch.object(path_mapping, 'showNotification') as notice:
            meta, _calls = self.play()

        self.assertFalse(meta.isMapped)
        self.assertTrue(meta.streamUrls[0].startswith('http://silo.lan:8090/'))
        notice.assert_called_once()

    def test_a_file_outside_every_mapped_folder_plays_silos_stream(self):
        film = copy.deepcopy(FILM)
        film['versions'][0]['file_path'] = '/data/media/other/Heat.mkv'

        meta, _calls = self.play(film=film)

        self.assertFalse(meta.isMapped)


class JellyfinLibraryLocationsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_librarys_folders_are_its_locations(self):
        session = JellyfinSession(USER_VIEWS, VIRTUAL_FOLDERS)
        movies, shows = plexlibrary.Library(None, server=jf.make_server(session)).sections()

        self.assertEqual(movies.locations, ['/data/media/movies/'])
        self.assertEqual(shows.locations, ['/data/media/tv/', '/data/media/anime/'])
        self.assertEqual(session.calls[1]['url'], f'{jf.BASE}/Library/VirtualFolders')
        self.assertEqual(len(session.calls), 2)  # asked once

    def test_folders_jellyfin_couldnt_list_are_asked_again(self):
        session = JellyfinSession(USER_VIEWS, jellyfinProblem(503, 'Service Unavailable'), VIRTUAL_FOLDERS)
        movies = plexlibrary.Library(None, server=jf.make_server(session)).sections()[0]

        self.assertEqual(movies.locations, [])
        self.assertEqual(movies.locations, ['/data/media/movies/'])

    def test_folders_jellyfin_wont_list_are_none(self):
        # GET /Library/VirtualFolders is refused to an account that isn't an admin
        session = JellyfinSession(USER_VIEWS, jellyfinProblem(403, 'Forbidden'))
        movies = plexlibrary.Library(None, server=jf.make_server(session)).sections()[0]

        self.assertEqual(movies.locations, [])
        self.assertEqual(movies.locations, [])
        self.assertEqual(len(session.calls), 2)  # not asked again


class JellyfinMappedPlaybackTest(MappedShareCase):
    server_name = 'Home Jellyfin'
    server_root = '/media/movies/'  # test_jellynet_playback.make_movie()'s file: /media/movies/sample.mkv

    def play(self, sources=None):
        session = JellyfinSession(jf.playback_info_response(sources))
        meta = plexplayer.PlexPlayer(jf.make_movie(jf.make_server(session)), 0).build()
        return meta, session.calls

    def test_a_mapped_direct_play_plays_the_local_file(self):
        local = self.onShare('sample.mkv')

        meta, calls = self.play()

        self.assertEqual((meta.streamUrls, meta.isMapped, meta.isRequestToServer), ([local], True, False))
        self.assertTrue(calls[0]['url'].endswith('/Items/item-1/PlaybackInfo'))  # still Jellyfin's playback

    def test_a_transcode_never_plays_the_local_file(self):
        self.onShare('sample.mkv')

        meta, _calls = self.play([{
            'Id': 'src-1', 'Container': 'mkv', 'Path': '/media/movies/sample.mkv', 'MediaStreams': [],
            'SupportsDirectPlay': False, 'SupportsDirectStream': False, 'SupportsTranscoding': True,
            'TranscodingUrl': '/Videos/item-1/master.m3u8?MediaSourceId=src-1&PlaySessionId=ps-1',
        }])

        self.assertFalse(meta.isMapped)
        self.assertTrue(meta.streamUrls[0].startswith(f'{jf.BASE}/Videos/item-1/master.m3u8'))

    def test_a_missing_mapped_file_plays_jellyfins_stream(self):
        with mock.patch.object(path_mapping, 'showNotification') as notice:
            meta, _calls = self.play()

        self.assertFalse(meta.isMapped)
        self.assertTrue(meta.streamUrls[0].startswith(f'{jf.BASE}/'))
        notice.assert_called_once()
