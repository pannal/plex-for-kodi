"""An unavailable version can stop before Kodi knows the duration."""

from unittest.mock import Mock
from kodienv import ENV

ENV.abort_requested = True
from lib import player
from .base import KodiTestCase


class VersionStartupTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.kodi = Mock(isExternal=False, playerObject=None)
        self.kodi.video.isExtra = False
        self.kodi.video.ratingKey = 'movie'
        self.kodi.video.server.prefs = {'LibraryVideoPlayedAtBehaviour': 0, 'LibraryVideoPlayedThreshold': 90}
        self.handler = player.SeekPlayerHandler(self.kodi)
        self.handler.mode = self.handler.MODE_ABSOLUTE

    def test_known_duration_still_completes_at_server_threshold(self):
        self.handler.duration = 100000
        self.assertFalse(self.handler.getVideoWatched(ref=89999))
        self.assertTrue(self.handler.getVideoWatched(ref=90000))

    def test_metadata_does_not_prove_playback_started(self):
        self.handler.duration = 3600000
        self.handler._progressHld['movie'] = 0
        self.handler.triggerProgressEvent()
        self.kodi.trigger.assert_not_called()

    def test_failed_start_does_not_replace_an_existing_resume_position(self):
        self.handler._progressHld['movie'] = 0
        self.handler.triggerProgressEvent()
        self.kodi.trigger.assert_not_called()
        self.assertEqual(self.handler.getVideoPlayedFac(ref=0), 0)
