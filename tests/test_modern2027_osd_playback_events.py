"""
What the Modern (2027) theme's OSD does as playback changes (lib/windows/seekdialog_modern2027.py): a resume after a play/pause press
closes it, the end of a pause for seeking isn't a resume or an idle pause, a long pause can seek back a little on
resume (or on the pause itself), playback idle too long stops; the once-a-second time keeper counts playback time and
a tick follows playback, resumes a seek's pause that never ended, applies a due auto-seek and hides the OSD on time.
"""

import time
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import PAUSED, OsdTestMixin  # noqa: E402

PLAYING_VIDEO = 'Player.HasVideo + Player.Playing'


class PlaybackTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.dialog = self.osd()
        self.showing(False)

    def seeks(self):
        return [c.args[0] for c in self.handler.seek.call_args_list]


class ResumeTest(PlaybackTestCase):
    def test_a_play_pause_press_closes_the_osd(self):
        self.dialog.showOSD()
        self.showing(True)
        self.dialog._playPauseInputAt = time.time()

        self.dialog.onPlayBackResumed()

        self.assertEqual(self.dialog.getProperty('show.OSD'), '')
        self.assertIsNone(self.dialog._playPauseInputAt)

    def test_an_old_press_doesnt(self):
        self.dialog.showOSD()
        self.showing(True)
        self.dialog._playPauseInputAt = time.time() - 10

        self.dialog.onPlayBackResumed()

        self.assertEqual(self.dialog.getProperty('show.OSD'), '1')

    def test_a_scans_trick_play_ending_is_still_seeking(self):
        self.dialog._seekPaused = 'trickplay'

        self.dialog.onPlayBackResumed()

        self.assertEqual(self.dialog._seekPaused, 'seeking')

    def test_the_end_of_a_pause_for_seeking(self):
        self.dialog.resumeSeekBehind = 5000
        self.dialog._seekPaused, self.dialog.idleTime = 'applying', 5

        self.dialog.onPlayBackResumed()

        self.assertEqual((self.dialog._seekPaused, self.dialog.idleTime, self.seeks()), (None, None, []))

    def test_after_the_alternate_seeks_own_pause(self):
        self.handler.pausedForSeek = True
        self.dialog.idleTime = 5

        self.dialog.onPlayBackResumed()

        self.assertEqual((self.handler.pausedForSeek, self.dialog.idleTime), (False, 5))

    def test_seeking_back_after_a_long_pause(self):
        self.dialog.resumeSeekBehind, self.dialog.resumeSeekBehindAfter = 5000, 60
        self.dialog.offset = 100_000
        for paused_for, expected in ((61, [95_000]), (10, [])):
            with self.subTest(paused_for=paused_for):
                self.handler.seek.reset_mock()
                self.dialog.pausedAt = time.time() - paused_for

                self.dialog.onPlayBackResumed()

                self.assertEqual((self.seeks(), self.dialog.pausedAt), (expected, None))

    def test_never_further_back_than_the_start(self):
        self.dialog.resumeSeekBehind, self.dialog.resumeSeekBehindAfter = 5000, 0
        self.dialog.offset = 3_000

        self.dialog.onPlayBackResumed()

        self.assertEqual(self.seeks(), [])


class PauseTest(PlaybackTestCase):
    def test_a_pause_starts_the_idle_clock(self):
        self.dialog.onPlayBackPaused()

        self.assertIsNotNone(self.dialog.idleTime)
        self.assertIsNotNone(self.dialog.pausedAt)

    def test_a_pause_for_seeking_isnt_idle(self):
        self.dialog._seekPaused = 'seeking'

        self.dialog.onPlayBackPaused()

        self.assertEqual((self.dialog.idleTime, self.player.told), (None, []))

    def test_a_seek_abandoned_before_its_pause_plays_on(self):
        self.dialog._seekPaused = 'resuming'

        self.dialog.onPlayBackPaused()

        self.assertEqual(self.player.told, ['play'])

    def test_waiting_to_seek_back(self):
        self.handler.seekBackTo = 5_000

        self.dialog.onPlayBackPaused()

        self.assertIsNone(self.dialog.idleTime)

    def test_an_audio_switch_on_coreelec_plays_on(self):
        self.dialog.useAlternateSeek = self.dialog.videoPausedForAudioStreamChange = True

        self.dialog.onPlayBackPaused()

        self.assertEqual((self.player.told, self.dialog.videoPausedForAudioStreamChange), (['play'], False))
        self.assertIsNone(self.dialog.idleTime)

    def test_seeking_back_on_the_pause_itself(self):
        self.dialog.resumeSeekBehind, self.dialog.resumeSeekBehindAfter = 5000, 0
        self.dialog.resumeSeekBehindPause = True
        self.dialog.offset = 100_000

        self.dialog.onPlayBackPaused()

        self.assertEqual((self.seeks(), self.dialog.pausedAt), ([95_000], None))


class EndTest(PlaybackTestCase):
    def test_the_end_of_playback_ends_a_scan_and_the_time_keeper(self):
        for event in ('onPlayBackStopped', 'onPlayBackEnded', 'onPlayBackFailed'):
            with self.subTest(event):
                keeper = mock.Mock()
                self.dialog.timeKeeper, self.dialog._scan = keeper, object()
                self.dialog.setProperty('scan.active', '1')

                getattr(self.dialog, event)()

                keeper.stop.assert_called_once_with()
                self.assertEqual((self.dialog.timeKeeper, self.dialog._scan), (None, None))
                self.assertEqual(self.dialog.getProperty('scan.active'), '')


class TimeKeeperTest(PlaybackTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.started = True
        self.dialog.timeKeeperTime = self.dialog.playbackTime = 0

    def test_idle_too_long_stops_playback(self):
        self.dialog.stopPlaybackOnIdle = 60
        self.dialog.idleTime = time.time() - 61

        self.dialog.onTimeKeeperCallback()

        self.assertEqual((self.handler.stoppedManually, self.player.told), (True, ['stopAndWait']))
        self.handler.updateNowPlaying.assert_called_once_with(state='stopped', t=None, overrideChecks=True)

    def test_not_yet_idle_long_enough(self):
        self.dialog.stopPlaybackOnIdle = 60
        self.dialog.idleTime = time.time() - 30

        self.dialog.onTimeKeeperCallback()

        self.assertEqual(self.player.told, [])

    def test_paused_in_kodi_starts_the_idle_clock(self):
        self.dialog.stopPlaybackOnIdle = 60
        ENV.cond_visibility['Player.Paused'] = True
        for seek_paused, scan, idle in ((None, None, True), ('seeking', None, False), (None, object(), False)):
            with self.subTest(seek_paused=seek_paused, scan=scan):
                self.dialog.idleTime = None
                self.dialog._seekPaused, self.dialog._scan = seek_paused, scan

                self.dialog.onTimeKeeperCallback()

                self.assertEqual(self.dialog.idleTime is not None, idle)

    def test_playing_counts_a_second(self):
        ENV.cond_visibility[PLAYING_VIDEO] = True

        self.dialog.onTimeKeeperCallback()
        self.dialog.onTimeKeeperCallback(tick=False)

        self.assertEqual((self.dialog.timeKeeperTime, self.dialog.playbackTime), (1000, 1000))

    def test_not_started_counts_nothing(self):
        ENV.cond_visibility[PLAYING_VIDEO] = True
        self.dialog.started = False

        self.dialog.onTimeKeeperCallback()

        self.assertEqual(self.dialog.timeKeeperTime, 0)

    def test_an_external_player_is_counted_regardless(self):
        self.player.isExternal = True
        self.dialog.started = False

        self.dialog.onTimeKeeperCallback()

        self.assertEqual(self.dialog.timeKeeperTime, 1000)

    def test_a_transcode_shows_the_time_kept(self):
        ENV.cond_visibility[PLAYING_VIDEO] = True
        self.dialog.isDirectPlay = False
        self.dialog.updateCurrent = mock.Mock()

        self.dialog.onTimeKeeperCallback()

        self.dialog.updateCurrent.assert_called_once_with(update_position_control=True, atOffset=1000)


class TickTest(PlaybackTestCase):
    def setUp(self):
        super().setUp()
        self.ready(self.dialog)
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '12'
        self.patch(util.addonSettings, 'playerShowBuffer', True)

    def test_follows_playback(self):
        self.player.position = 120.5
        self.dialog.idleTime = 5

        self.dialog.tick()

        self.assertEqual((self.dialog.offset, self.dialog.idleTime), (120_500, None))

    def test_the_bar_shows_played_and_buffered(self):
        self.dialog.tick()  # 100s of 1600s played: 93px of the 1496px bar; 12% buffered: 179px

        played, buffered = self.dialog.positionControl, self.dialog.cacheControl
        self.assertEqual((played.percents[-1], buffered.percents[-1]), (89 * 100 / 1496, 175 * 100 / 1496))
        self.assertEqual(self.dialog._barCaps[buffered].position, (175, 0))  # a rounded end, 4px

    def test_not_before_its_shown_nor_for_an_external_player(self):
        for setup in (
            lambda: setattr(self.dialog, 'initialized', False),
            lambda: setattr(self.player, 'isExternal', True),
            lambda: setattr(self.dialog, '_ignoreTick', True),
        ):
            with self.subTest(setup=setup):
                self.ready(self.dialog)
                self.player.isExternal = self.dialog._ignoreTick = False
                self.dialog.offset = 0
                setup()

                self.dialog.tick()

                self.assertEqual(self.dialog.offset, 0)

    def test_playback_gone_ends_seeking(self):
        self.dialog.selectedOffset = 50_000
        self.player.getTime = mock.Mock(side_effect=RuntimeError('not playing'))

        self.dialog.tick()

        self.assertIsNone(self.dialog.selectedOffset)

    def test_a_seek_pause_that_never_ended_plays_on(self):
        self.dialog.setSeekPaused('applying')
        self.dialog._seekPausedAt = time.time() - 6
        self.handler.unPauseAfterSeek = True
        self.player.playState = PAUSED

        self.dialog.tick()

        self.assertEqual(
            (self.player.told, self.dialog._seekPaused, self.handler.unPauseAfterSeek), (['play'], 'resuming', False)
        )

    def test_a_due_auto_seek_is_applied(self):
        self.dialog.offset, self.dialog.selectedOffset = 100_000, None  # nothing chosen yet, as after any seek
        self.dialog.seekByOffset(30_000)
        self.dialog.autoSeekTimeout = time.time() - 1

        self.assertTrue(self.dialog.tick())

        self.assertEqual(self.seeks(), [130_000])

    def test_the_osd_hides_on_time(self):
        self.dialog.syncRows = mock.Mock()
        self.dialog.showOSD()
        self.showing(True)
        self.dialog.timeout = time.time() - 1

        self.dialog.tick()

        self.assertEqual(self.dialog.getProperty('show.OSD'), '')
        self.assertTrue(ENV.builtin_called('Dialog.Close(videoosd,true)'))

    def test_not_while_a_seek_is_waiting(self):
        self.dialog.syncRows = mock.Mock()
        self.dialog.showOSD()
        self.showing(True)
        self.dialog.timeout = time.time() - 1
        self.dialog.autoSeekTimeout = time.time() + 5

        self.dialog.tick()

        self.assertEqual(self.dialog.getProperty('show.OSD'), '1')

    def test_a_stuck_busy_dialog_is_closed(self):
        ENV.cond_visibility['Window.IsActive(busydialog) + !Player.Caching'] = True

        self.dialog.tick()

        self.assertTrue(ENV.builtin_called('Dialog.Close(busydialog,1)'))

    def test_seeking_back_after_a_long_pause(self):
        self.dialog.resumeSeekBehind, self.dialog.resumeSeekBehindAfter = 5000, 60
        self.dialog.resumeSeekBehindPause = True
        self.dialog.pausedAt = time.time() - 61
        self.dialog.offset = 100_000

        self.dialog.tick()

        self.assertEqual((self.seeks(), self.dialog.pausedAt), ([95_000], None))

    def test_the_buffer_wait_comes_first(self):
        self.dialog.waitForBuffer = mock.Mock(return_value=False)

        self.dialog.tick(waitForBuffer=True)

        self.assertEqual(self.dialog.offset, 0)
