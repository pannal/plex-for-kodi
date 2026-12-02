"""A recording in progress plays its live session, which goes on with the channel's next program once the
recording has finished: the player stops at the end of what was recorded."""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest.mock import Mock

from kodienv import ENV

ENV.abort_requested = True  # the player's monitor thread exits instead of keeping the test run alive

from lib import player
from plexnet import dvr
from tests.base import KodiTestCase


class StopAtRecordingEndTest(KodiTestCase):
    """The player stops at the end of a finished recording instead of playing the channel's next program."""

    def setUp(self):
        super(StopAtRecordingEndTest, self).setUp()
        self.stop = Mock()
        self.lengths = []
        video = SimpleNamespace(getServer=lambda: "server")
        self.handler = player.SeekPlayerHandler.__new__(player.SeekPlayerHandler)
        self.handler.player = SimpleNamespace(playerObject=SimpleNamespace(dvrTuned=object()), video=video,
                                              isPlayingVideo=lambda: True, stop=self.stop, currentTime=0)
        self.handler.ended, self.handler.seeking, self.handler.mode = False, 0, player.SeekPlayerHandler.MODE_RELATIVE
        self.handler.baseOffset, self.handler.dvrEnd, self.handler.dvrEndChecked = 200.0, None, 0
        self.original = dvr.finishedLength
        dvr.finishedLength = lambda server, item: self.lengths.pop(0) if self.lengths else None

    def tearDown(self):
        dvr.finishedLength = self.original
        super(StopAtRecordingEndTest, self).tearDown()

    def test_keeps_playing_while_recording(self):
        self.assertFalse(self.handler.checkRecordingEnd(now=1000))
        self.stop.assert_not_called()

    def test_stops_at_the_recorded_end(self):
        self.lengths.append(231)
        self.handler.player.currentTime = 20  # 220s of 231s
        self.assertFalse(self.handler.checkRecordingEnd(now=1000))
        self.assertEqual(231, self.handler.dvrEnd)
        self.handler.player.currentTime = 31
        self.assertTrue(self.handler.checkRecordingEnd(now=1001))
        self.stop.assert_called_once_with()

    def test_looks_for_the_finished_copy_every_15s(self):
        self.handler.checkRecordingEnd(now=1000)
        self.lengths.append(231)
        self.handler.checkRecordingEnd(now=1010)
        self.assertIsNone(self.handler.dvrEnd)
        self.handler.checkRecordingEnd(now=1016)
        self.assertEqual(231, self.handler.dvrEnd)

    def test_before_the_scheduled_end_looks_only_every_2_minutes(self):
        """Only a recording stopped early can have finished then; each look is a server query on the player thread."""
        self.handler.player.playerObject.dvrTuned = dvr.TunedRecording("/livetv/sessions/x", 1800 * 1000, 1000)
        self.handler.checkRecordingEnd(now=1100)
        self.lengths.append(231)
        self.handler.checkRecordingEnd(now=1200)
        self.assertIsNone(self.handler.dvrEnd)
        self.handler.checkRecordingEnd(now=1221)
        self.assertEqual(231, self.handler.dvrEnd)

    def test_not_for_other_playback(self):
        self.handler.player.playerObject = object()
        self.lengths.append(1)
        self.handler.player.currentTime = 1000
        self.assertFalse(self.handler.checkRecordingEnd(now=1000))
        self.stop.assert_not_called()

