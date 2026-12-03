"""
Opening a playlist (pannal/plex-for-kodi PR #317 by Snuffpig): it downloaded and parsed the whole playlist to learn
how many items it holds - seconds on a low-powered box for a few thousand tracks - then asked for the first page again
to show it. It asks for the first page alone now and reads the total from that answer (or, when the server sends
none, the playlist's leaf count); the other pages load in the background as before. A playlist up to
playlistMaxSize plays from memory, so with that raised above a page it's still loaded whole. Plex only: Silo and
Jellyfin have no playlists.
"""

import xml.etree.ElementTree as ET
from unittest import mock
from urllib.parse import parse_qs, urlparse

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import busy, playlist

from .base import KodiTestCase, ensure_plex_interface


class Container(ET.Element):
    """A response as plexnet reads it (if data:): true when it holds items - without ElementTree's deprecation."""

    def __bool__(self):
        return len(self) > 0


class Server:
    """A Plex server holding one playlist of count tracks: its items paged as asked, every request kept."""

    def __init__(self, count, totalSize=True):
        self.count, self.totalSize, self.requests = count, totalSize, []
        self.name, self.uuid = 'PMS', 'pms'

    def query(self, path, **kwargs):
        self.requests.append(path)
        args = {k: int(v[0]) for k, v in parse_qs(urlparse(path).query).items()}
        start = args.get('X-Plex-Container-Start', 0)
        size = args.get('X-Plex-Container-Size', self.count)
        container = Container('MediaContainer', {'size': str(max(0, min(size, self.count - start)))})
        if self.totalSize:
            container.set('totalSize', str(self.count))
        for n in range(start, min(start + size, self.count)):
            ET.SubElement(container, 'Track', {'type': 'track', 'ratingKey': str(n), 'key': f'/library/metadata/{n}',
                                               'title': f'Track {n}'})
        return container

    def unpaged(self):
        return [path for path in self.requests if 'X-Plex-Container-Start' not in path]


def window(server, leafCount):
    ensure_plex_interface()
    from plexnet import audio, plexlibrary  # noqa: F401 - audio registers the track type

    win = playlist.PlaylistWindow.__new__(playlist.PlaylistWindow)
    win.playlist = plexlibrary.Playlist(ET.Element('Playlist', {
        'ratingKey': '9', 'key': '/playlists/9/items', 'title': 'Mine', 'playlistType': 'audio',
        'leafCount': str(leafCount), 'duration': '1000'}), initpath='/playlists', server=server)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.playlistListControl = mock.Mock()
    win.updateListItem = lambda idx, item, mli=None: mli
    win.trigger = mock.Mock()
    win.tasks = mock.Mock()
    return win


class PlaylistFirstPageTest(KodiTestCase):
    def fill(self, win, maxSize=500):
        with mock.patch.object(busy.BusyWindow, 'create'), \
                mock.patch.object(playlist.backgroundthread.BGThreader, 'addTasksToFront'), \
                mock.patch.object(playlist.util.addonSettings, 'playlistMaxSize', maxSize):
            win.fillPlaylist()
        rows = win.playlistListControl.addItems.call_args[0][0]
        return len(rows), [call[0][0].start for call in win.tasks.add.call_args_list]  # the pages loaded later

    def test_a_long_playlist_opens_on_its_first_page(self):
        server = Server(1200)
        win = window(server, leafCount=6)  # clamped, as Home's playlists row has it
        rows, later = self.fill(win)
        self.assertEqual(server.unpaged(), [])
        self.assertEqual(len(server.requests), 1)
        self.assertEqual(rows, 1200)
        self.assertEqual(later, [500, 1000])
        self.assertEqual(win.playlist.leafCount.asInt(), 1200)
        self.assertEqual(len(win.playlist), 1200)

    def test_a_playlist_within_a_page_is_asked_for_once(self):
        server = Server(30)
        win = window(server, leafCount=6)
        rows, later = self.fill(win)
        self.assertEqual((rows, later), (30, []))
        self.assertEqual(len(list(win.playlist.items())), 30)
        self.assertEqual(len(server.requests), 1)

    def test_without_a_total_it_goes_by_the_leaf_count(self):
        server = Server(1200, totalSize=False)
        rows, _ = self.fill(window(server, leafCount=1200))
        self.assertEqual(rows, 1200)
        self.assertEqual(server.unpaged(), [])

    def test_with_the_max_size_above_a_page_it_is_still_loaded_whole(self):
        server = Server(800)
        win = window(server, leafCount=800)
        rows, _ = self.fill(win, maxSize=1000)
        self.assertEqual(rows, 800)
        self.assertEqual(len(server.unpaged()), 1)
        self.assertNotIn(None, list(win.playlist._items))
