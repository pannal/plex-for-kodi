"""
A reused handler's late stop belongs to the file that is stopping. Next, Previous and play-at record the outgoing
file's progress first; then playVideoPlaylist() moves player.video on to the next item and reloads it, and that
item's startup is installed only later, in _playVideo(). A stop or end of the outgoing file in that gap reported
its play time and credits hit as the next item's progress, so an unfinished episode could count as watched.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class LateOutgoingStopTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.outgoing = mock.Mock(isExtra=False, ratingKey='1', type='episode')
        self.successor = mock.Mock(isExtra=False, ratingKey='2', type='episode', has_credit_markers=False)
        self.successor.server.prefs = {'LibraryVideoPlayedAtBehaviour': 2, 'LibraryVideoPlayedThreshold': 90}
        self.kodi = mock.Mock(isExternal=False, playerObject=None, video=self.successor)
        self.handler = player.SeekPlayerHandler(self.kodi)
        self.handler.mode = self.handler.MODE_ABSOLUTE
        self.handler.duration = 1_500_000
        self.handler._progressHld['2'] = 1_450_000
        # the outgoing file reached its credits; the flag is reset only when the next startup is installed
        self.handler.creditMarkerHit = 'final'

    def progress(self, startup_video):
        self.handler._videoStartup = mock.Mock(video=startup_video)
        with mock.patch('lib.version_progress.record') as record:
            self.handler.triggerProgressEvent()
        return record

    def test_a_stop_of_the_outgoing_file_during_the_switch_reports_nothing_for_the_next_item(self):
        record = self.progress(self.outgoing)
        record.assert_not_called()
        self.kodi.trigger.assert_not_called()

    def test_once_the_next_items_startup_is_installed_its_progress_is_reported(self):
        record = self.progress(self.successor)
        record.assert_called_once_with(self.successor, True)
        self.kodi.trigger.assert_called_once_with('video.progress', data=(mock.ANY, mock.ANY, '2', True))
