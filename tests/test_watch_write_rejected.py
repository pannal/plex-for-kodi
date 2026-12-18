"""A watched change the server did not take must not leave a local edition record behind."""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib import playback_sync, version_progress as progress
from lib.windows.mixins import common
from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film


class RejectedWatchWriteTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        manager = mock.Mock(_currentServerUUID='media', _currentUserID='viewer')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')

    def movie(self):
        node = film('a')
        node.attrib.update(duration='7200000', viewOffset='0', lastViewedAt='0')
        return video.Movie(node, server=self.server)

    def toggle(self, item, state):
        with (
            mock.patch.object(item, 'reload'),
            mock.patch.object(playback_sync, 'accountScope', return_value='account'),
        ):
            return common.CommonMixin.toggleWatched(SimpleNamespace(), item, state=state)

    def test_mark_played_that_never_reached_the_server_is_not_recorded(self):
        item = self.movie()
        self.server.query.return_value = None  # timeout, dropped connection, Jellyfin 503
        self.assertIsNone(self.toggle(item, True))
        self.assertEqual(progress.local(item, ''), {})
        self.assertEqual(item.viewCount.asInt(), 0)

    def test_mark_unplayed_that_never_reached_the_server_is_not_recorded(self):
        item = self.movie()
        self.server.query.return_value = None
        self.assertIsNone(self.toggle(item, False))
        self.assertEqual(progress.local(item, ''), {})

    def test_mark_played_the_server_answered_is_recorded(self):
        item = self.movie()
        self.server.query.return_value = b''  # Plex answers a scrobble with an empty body
        self.assertTrue(self.toggle(item, True))
        self.assertEqual(progress.local(item, '')['count'], 1)
        self.assertEqual(item.viewCount.asInt(), 1)
