"""
Choosing where to seek in the Modern (2027) theme's OSD (lib/windows/seekdialog_modern2027.py): as in PM4K's own OSD,
playback carries on while each step moves the seek point (never closer than 5 seconds to the end, nor before the
start), with the times either side of the bar showing the seek point's and the skip button following it; applying the
seek seeks there, abandoning it leaves playback alone. Chapter skips, the auto-seek delay (with "hold to scan" on, a
seek's first step waits for a hold), the seekbar's fills, the "Ends at" time, and repeat and shuffle for the play queue
or Kodi's own playlist.
"""

import time
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import PAUSED, Control, OsdTestMixin, Playlist, marker  # noqa: E402

BAR = 1496  # px


def chapter(start):
    return SimpleNamespace(startTime=lambda: start, tag=None)


class SeekTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.dialog = self.ready(self.osd(duration=1_600_000))
        self.dialog.offset, self.dialog.selectedOffset = 100_000, None  # nothing chosen, as after any seek
        self.dialog.useAutoSeek = False

    def seeks(self):
        return [c.args[0] for c in self.handler.seek.call_args_list]


class StepTest(SeekTestCase):
    def test_a_step_moves_the_seek_point_and_playback_carries_on(self):
        self.assertTrue(self.dialog.seekByOffset(30_000))

        get = self.dialog.getProperty
        self.assertEqual((self.player.told, self.dialog._seekPaused), ([], None))
        self.assertEqual((self.dialog.selectedOffset, self.dialog._seeking, get('button.seek')), (130_000, True, '1'))
        self.assertEqual((get('time.seek.current'), get('time.seek.left')), ('2:10', '24:30'))
        self.assertEqual(self.dialog.selectionIndicator.position, (232 + int(130_000 / 1_600_000 * BAR), 990))

    def test_already_paused_stays_paused(self):
        self.player.playState = PAUSED

        self.dialog.seekByOffset(30_000)

        self.assertEqual((self.player.told, self.dialog._seekPaused), ([], None))

    def test_not_closer_than_5_seconds_to_the_end(self):
        self.dialog.offset = 1_590_000

        self.dialog.seekByOffset(8_000)  # to 1_598_000, within the last 5 seconds
        forced = self.dialog._forcedLastSkipAmount
        self.dialog.seekByOffset(10_000)

        self.assertEqual((self.dialog.selectedOffset, forced, self.dialog._forcedLastSkipAmount), (1_595_000, 5_000, 0))

    def test_already_past_that_forward_does_nothing(self):
        self.dialog.offset = 1_597_000

        self.assertFalse(self.dialog.seekByOffset(10_000))
        self.assertTrue(self.dialog.seekByOffset(-10_000))
        self.assertEqual(self.dialog.selectedOffset, 1_587_000)

    def test_not_before_the_start(self):
        self.dialog.offset = 10_000

        self.dialog.seekByOffset(-30_000)

        self.assertEqual((self.dialog.selectedOffset, self.dialog._forcedLastSkipAmount), (1, -9_999))

    def test_the_skip_button_follows_the_seek_point(self):
        self.player.video.markers = [marker('intro', 120_000, 150_000)]
        self.dialog.markers = None

        self.dialog.seekByOffset(30_000)

        self.assertEqual(self.dialog.getProperty('show.markerSkip'), '1')

    def test_the_alternate_seek_never_steps_less_than_its_window(self):
        self.patch(util.addonSettings, 'altseekValidSeekWindow', 2_000)
        self.dialog.useAlternateSeek = True

        self.dialog.seekByOffset(-500)

        self.assertEqual(self.dialog.selectedOffset, 98_000)


class ApplyTest(SeekTestCase):
    def test_applying_the_seek(self):
        self.dialog.seekByOffset(30_000)

        self.dialog.doSeek()

        self.assertEqual(self.seeks(), [130_000])
        self.assertEqual((self.player.told, self.dialog._seekPaused, self.handler.unPauseAfterSeek), ([], None, False))
        self.assertEqual(
            (self.dialog._seeking, self.dialog.selectedOffset, self.dialog.getProperty('button.seek')),
            (False, None, ''),
        )

    def test_abandoning_it_leaves_playback_alone(self):
        self.dialog.seekByOffset(30_000)

        self.dialog.resetSeeking()

        self.assertEqual((self.player.told, self.dialog._seekPaused), ([], None))
        self.assertEqual(self.seeks(), [])

    def test_seeking_cancels_a_marker_countdown(self):
        self.dialog.autoSkipIntro = True
        self.player.video.markers = [marker('intro', 100_000, 150_000)]
        self.dialog.markers = None
        self.dialog.displayMarkers()

        self.dialog.doSeek(200_000)

        self.assertTrue(self.dialog.markers[0]['markerAutoSkipped'])
        self.assertEqual(self.seeks(), [200_000])


class ChapterTest(SeekTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.chapters = [chapter(0), chapter(300_000), chapter(600_000)]

    def skip(self, at, forward=True):
        self.dialog.selectedOffset = at
        skipped = self.dialog.skipChapter(forward)
        return skipped, self.dialog.selectedOffset

    def test_skipping_chapters(self):
        cases = [
            (310_000, True, (True, 600_000)),
            (310_000, False, (True, 300_000)),
            (301_000, False, (True, 1)),  # within 2 seconds of a chapter's start: the one before
            (650_000, True, (False, 650_000)),
        ]
        for at, forward, expected in cases:
            with self.subTest(at=at, forward=forward):
                self.assertEqual(self.skip(at, forward), expected)

    def test_with_auto_seek_off_the_seek_waits_for_ok(self):
        self.skip(310_000)

        self.assertEqual((self.seeks(), self.dialog.getProperty('button.seek')), ([], '1'))

    def test_with_auto_seek_and_no_delay_it_seeks_at_once(self):
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = True, 0

        self.skip(310_000)

        self.assertEqual(self.seeks(), [600_000])


class AutoSeekDelayTest(SeekTestCase):
    def test_each_step_waits_the_delay_as_set(self):
        clock = self.clock()
        self.dialog._autoSeekDelay = 0.5
        self.dialog._delayedSeek = mock.Mock()  # the thread that applies it once due

        self.dialog.delayedSeek()
        first = self.dialog._delayedSeekTimeout - clock.now
        clock.now += 0.1
        self.dialog.delayedSeek()
        later = self.dialog._delayedSeekTimeout - clock.now

        self.assertEqual([round(t, 3) for t in (first, later)], [0.5, 0.5])
        self.dialog._delayedSeekThread.join(5)

    def test_with_no_delay_each_step_seeks_at_once(self):
        self.patch(util.addonSettings, 'autoSeek', True)
        self.patch(util.addonSettings, 'autoSeekDelay', 0.0)
        dialog = self.ready(self.osd(duration=1_600_000))
        dialog.offset, dialog.selectedOffset, dialog.holdToScan = 100_000, None, False

        dialog.skipForward(without_osd=True)

        self.assertEqual(self.seeks(), [130_000])

    def test_with_hold_to_scan_no_delay_counts_as_half_a_second(self):
        clock = self.clock()
        self.dialog.holdToScan, self.dialog._autoSeekDelay = True, 0
        self.dialog._delayedSeek = mock.Mock()

        self.dialog.delayedSeek()
        clock.now += 0.9
        self.dialog.delayedSeek()

        self.assertEqual((self.seeks(), round(self.dialog._delayedSeekTimeout - clock.now, 3)), ([], 0.5))
        self.dialog._delayedSeekThread.join(5)

    def test_with_hold_to_scan_the_first_step_waits_at_least_a_second(self):
        clock = self.clock()
        self.dialog.holdToScan, self.dialog._autoSeekDelay = True, 0.5
        self.dialog._delayedSeek = mock.Mock()  # the thread that applies it once due

        self.dialog.delayedSeek()
        first = self.dialog._delayedSeekTimeout - clock.now
        clock.now += 0.1
        self.dialog.delayedSeek()
        kept = self.dialog._delayedSeekTimeout - (clock.now - 0.1)
        clock.now += 0.7
        self.dialog.delayedSeek()
        later = self.dialog._delayedSeekTimeout - clock.now

        self.assertEqual([round(t, 3) for t in (first, kept, later)], [1.0, 1.0, 0.5])
        self.dialog._delayedSeekThread.join(5)


class BarTest(SeekTestCase):
    def test_a_fill_with_a_rounded_end(self):
        fill, cap = Control(), Control()
        self.dialog._barCaps[fill] = cap
        cases = [(748, 744, (744, 0)), (2, 2, (0, 2000)), (2_000, BAR - 4, (BAR - 4, 0)), (-5, 0, (0, 2000))]
        for width, shown, cap_at in cases:
            with self.subTest(width=width):
                self.dialog.setBarPercent(fill, width)

                self.assertEqual((fill.percents[-1], cap.position), (shown * 100 / BAR, cap_at))

    def test_an_unchanged_width_isnt_set_again(self):
        fill = Control()

        self.dialog.setBarPercent(fill, 300)
        self.dialog.setBarPercent(fill, 300)

        self.assertEqual(fill.percents, [300 * 100 / BAR])

    def test_ends_at(self):
        clock = self.clock(0)
        clock.localtime = time.gmtime
        cases = [('%H:%M:%S', False, '9:05'), ('%H:%M:%S', True, '09:05'), ('%I:%M:%S %p', False, '9:05 AM')]
        for fmt, pad, expected in cases:
            with self.subTest(fmt=fmt, pad=pad):
                self.patch(util, 'timeFormat', fmt)
                self.patch(util, 'padHour', pad)

                self.assertEqual(self.dialog.endTimeDisplay((9 * 60 + 5) * 60_000), expected)


class RepeatShuffleTest(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()

    def test_kodis_own_playlist(self):
        dialog = self.osd()
        modes = []
        for condition in ('Playlist.IsRepeatOne', 'Playlist.IsRepeat', None):
            ENV.cond_visibility.clear()
            if condition:
                ENV.cond_visibility[condition] = True
            modes.append(dialog.repeatMode())
        for mode in ('all', 'one', 'off'):
            dialog.setRepeatMode(mode)

        self.assertEqual(modes, ['one', 'all', 'off'])
        self.assertEqual(
            ENV.builtins[-3:], ['PlayerControl(RepeatAll)', 'PlayerControl(RepeatOne)', 'PlayerControl(RepeatOff)']
        )
        self.assertFalse(dialog.canShuffle())

    def test_the_play_queue(self):
        queue = Playlist()
        dialog = self.osd(playlist=queue)
        dialog.updateProperties = mock.Mock()
        queue.isRepeat = True
        mode = dialog.repeatMode()

        dialog.setRepeatMode('one')
        dialog.setRepeatMode('off')

        self.assertEqual(mode, 'all')
        self.assertEqual(queue.setRepeat.call_args_list, [mock.call(False, one=True), mock.call(False, one=False)])
        queue.refresh.assert_called_once_with(force=True)
        dialog.updateProperties.assert_called_once_with()

    def test_shuffling_the_play_queue(self):
        queue = Playlist()
        dialog = self.osd(playlist=queue)

        shuffled = dialog.toggleShuffle()
        queue.isShuffled = True
        unshuffled = dialog.toggleShuffle()

        self.assertEqual((dialog.canShuffle(), shuffled, unshuffled), (True, True, False))
        self.assertEqual(queue.setShuffle.call_args_list, [mock.call(True), mock.call(False)])
