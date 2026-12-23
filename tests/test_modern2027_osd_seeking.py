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

BAR = 1404  # px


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
        self.assertEqual(self.dialog.selectionIndicator.position, (250 + int(130_000 / 1_600_000 * BAR), 990))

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

    def test_scrubbing_onto_a_marker_does_not_flash_the_skip_button(self):
        self.dialog.autoSkipIntro = True
        self.player.video.markers = [marker('intro', 120_000, 150_000)]
        self.dialog.markers = None

        self.dialog.seekByOffset(30_000)
        self.dialog.tick()

        self.assertEqual(self.dialog.getProperty('show.markerSkip'), '')
        self.assertEqual(self.dialog.getProperty('marker.countdown'), '')
        self.assertIsNone(self.dialog._currentMarker)

    def test_the_alternate_seek_never_steps_less_than_its_window(self):
        self.patch(util.addonSettings, 'altseekValidSeekWindow', 2_000)
        self.dialog.useAlternateSeek = True

        self.dialog.seekByOffset(-500)

        self.assertEqual(self.dialog.selectedOffset, 98_000)


class PreviewScrubTest(SeekTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.hasBif = True
        self.dialog.hidePreviews = False
        self.bif_writes = []
        orig_set = self.dialog.setProperty

        def record_bif(key, value):
            if key == 'bif.image':
                self.bif_writes.append(value)
            return orig_set(key, value)

        self.dialog.setProperty = record_bif

    def test_repeated_steps_never_blank_preview_and_throttle_updates(self):
        clock = self.clock(1000.0)
        self.dialog._schedulePreview = mock.Mock()

        self.dialog.seekByOffset(10_000)
        first = self.dialog.getProperty('bif.image')
        self.assertTrue(first)

        # Rapid held repeats within the remote throttle window keep the current preview visible
        # without blanking bif.image or spamming new URLs; the latest offset is queued for a trailing update.
        for _ in range(5):
            clock.now += 0.05
            self.dialog.seekByOffset(10_000)

        self.assertNotIn('', self.bif_writes)
        self.assertEqual(self.bif_writes, [first])
        self.assertEqual(self.dialog._schedulePreview.call_args.args[0], 160_000)

        # Leaving seek mode clears the preview once.
        self.dialog.resetSeeking()
        self.assertEqual(self.dialog.getProperty('bif.image'), '')

    def test_held_local_previews_coalesce_and_deliver_trailing_frame(self):
        import os
        import shutil
        import tempfile
        import threading

        from lib.windows import previews
        from lib.windows.bif_index import BifIndex

        from .test_bif_index import build, jpeg

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, ignore_errors=True)
        store = previews.PreviewStore()
        store.folder = os.path.join(tmpdir, previews.FOLDER)
        os.makedirs(store.folder)
        bif_path = os.path.join(store.folder, '5.bif')
        with open(bif_path, 'wb') as f:
            f.write(build([jpeg(i) for i in range(40)], interval=10_000))
        store._indexes['5'] = BifIndex(bif_path)
        self.patch(previews, 'store', store)

        first_started = threading.Event()
        release_first = threading.Event()
        orig_picture = store.picture

        def gated_picture(part_id, ms):
            if not first_started.is_set():
                first_started.set()
                release_first.wait(timeout=2)
            return orig_picture(part_id, ms)

        store.picture = gated_picture

        # Hold the first extraction so the remaining 7 steps deterministically overlap.
        self.dialog.seekByOffset(10_000)
        self.assertTrue(first_started.wait(timeout=2), 'first preview extraction did not start')
        for _ in range(7):
            self.dialog.seekByOffset(10_000)
        release_first.set()

        # Wait for the single coalesced background worker to finish delivering the trailing frame.
        worker = self.dialog._previewThread
        if worker is not None:
            worker.join(timeout=2)

        final_img = self.dialog.getProperty('bif.image')
        self.assertEqual(final_img, 'special://temp/{0}/5/18.jpg'.format(previews.FOLDER))
        self.assertNotIn('', self.bif_writes)
        # Intermediate frames were coalesced: only the blocked first extraction and the trailing frame ran.
        extracted = os.listdir(os.path.join(store.folder, '5'))
        self.assertLessEqual(len(extracted), 2)

    def test_cached_local_previews_update_at_most_once_per_interval_without_blanking(self):
        import os
        import shutil
        import tempfile

        from lib.windows import previews
        from lib.windows.bif_index import BifIndex

        from .test_bif_index import build, jpeg

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, ignore_errors=True)
        store = previews.PreviewStore()
        store.folder = os.path.join(tmpdir, previews.FOLDER)
        os.makedirs(store.folder)
        bif_path = os.path.join(store.folder, '5.bif')
        with open(bif_path, 'wb') as f:
            f.write(build([jpeg(i) for i in range(30)], interval=10_000))
        store._indexes['5'] = BifIndex(bif_path)
        for ms in (110_000, 120_000, 130_000):
            store.picture(5, ms)
        self.patch(previews, 'store', store)

        clock = self.clock(1000.0)
        self.dialog._schedulePreview = mock.Mock()

        self.dialog.seekByOffset(10_000)
        first = 'special://temp/{0}/5/11.jpg'.format(previews.FOLDER)
        self.assertEqual(self.bif_writes, [first])

        # Within PREVIEW_LOCAL_INTERVAL (0.1s), keep the current frame and queue the trailing one.
        clock.now += 0.04
        self.dialog.seekByOffset(10_000)
        self.assertEqual(self.bif_writes, [first])
        self.assertEqual(self.dialog._schedulePreview.call_args.args[0], 120_000)

        # Once the interval has elapsed, an already-cached frame updates synchronously.
        clock.now += 0.08
        self.dialog.seekByOffset(10_000)
        third = 'special://temp/{0}/5/13.jpg'.format(previews.FOLDER)
        self.assertEqual(self.bif_writes, [first, third])
        self.assertNotIn('', self.bif_writes)

    def test_in_flight_extraction_does_not_overwrite_newer_cached_preview_after_reversing(self):
        import os
        import shutil
        import tempfile
        import threading

        from lib.windows import previews
        from lib.windows.bif_index import BifIndex

        from .test_bif_index import build, jpeg

        tmpdir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmpdir, ignore_errors=True)
        store = previews.PreviewStore()
        store.folder = os.path.join(tmpdir, previews.FOLDER)
        os.makedirs(store.folder)
        bif_path = os.path.join(store.folder, '5.bif')
        with open(bif_path, 'wb') as f:
            f.write(build([jpeg(i) for i in range(30)], interval=10_000))
        store._indexes['5'] = BifIndex(bif_path)
        # Pre-populate 10s (110s after +10s from 100s) so reversing back hits the cached fast path.
        cached_110 = store.picture(5, 110_000)
        self.patch(previews, 'store', store)

        started = threading.Event()
        release = threading.Event()
        orig_preview = self.dialog.previewImage

        def slow_preview(offset, scanning=False):
            if offset == 120_000:
                started.set()
                release.wait(timeout=2)
            return orig_preview(offset, scanning=scanning)

        self.dialog.previewImage = slow_preview

        # Step to 110s (cached fast path), wait past local throttle, then step to 120s (uncached worker).
        self.dialog.seekByOffset(10_000)
        self.assertEqual(self.dialog.getProperty('bif.image'), cached_110)
        self.dialog._bifUpdatedAt -= 1.0

        self.dialog.seekByOffset(10_000)
        self.assertTrue(started.wait(timeout=2), 'background extraction for 120s did not start')

        # Reverse back to 110s while 120s extraction is still in flight.
        self.dialog.seekByOffset(-10_000)
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertEqual(self.dialog.getProperty('bif.image'), cached_110)

        release.set()
        worker = self.dialog._previewThread
        if worker is not None:
            worker.join(timeout=2)

        self.assertEqual(self.dialog.getProperty('bif.image'), cached_110)

    def test_crossing_into_part_without_previews_clears_stale_thumbnail(self):
        # Part 1 (0..115s) has previews; part 2 (115s+) returns empty URL.
        self.player.playerObject.getBifUrl = (
            lambda offset: 'http://pms.invalid/bif/{0}'.format(offset) if offset < 115_000 else ''
        )
        self.dialog.PREVIEW_REMOTE_INTERVAL = 0.05

        self.dialog.seekByOffset(10_000)  # 110s -> shows preview
        self.assertEqual(self.dialog.getProperty('bif.image'), 'http://pms.invalid/bif/110000')

        # Step into 120s within throttle window -> background worker delivers empty URL and clears stale thumbnail.
        self.dialog.seekByOffset(10_000)
        worker = self.dialog._previewThread
        if worker is not None:
            worker.join(timeout=2)

        self.assertEqual(self.dialog.getProperty('bif.image'), '')

    def test_reset_seeking_clears_bif_image_even_if_cached_url_is_already_empty(self):
        self.dialog.setProperty('bif.image', 'http://pms.invalid/stale')
        self.dialog._bifUrl = ''

        self.dialog.resetSeeking()

        self.assertEqual(self.dialog.getProperty('bif.image'), '')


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
