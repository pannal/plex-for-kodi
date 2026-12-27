# coding=utf-8
"""The skip marker's countdown: what Back and an applied seek cancel is the countdown they saw."""

from __future__ import absolute_import

from types import SimpleNamespace
from unittest.mock import patch

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: F401 - initialize player before the seek dialog
from lib.windows import seekdialog, seekdialog_modern2027
from tests import test_seekdialog_markers as markers
from tests.base import KodiTestCase


class MarkerCountdownTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        for name, value in (('autoSkipOffset', 2), ('skipMarkerTimerCancel', True)):
            patcher = patch.object(seekdialog.util.addonSettings, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def intro_and_credits_dialog(self):
        d = markers.SeekDialogMarkerTest._intro_dialog(self)
        credits = seekdialog.MARKERS['credits'].copy()
        credits.update(
            marker_type='credits',
            marker=seekdialog.Marker({'startTimeOffset': 95000, 'endTimeOffset': 120000, 'final': False}),
        )
        d._markers.append(credits)
        d.handler.playlist = SimpleNamespace(hasNext=lambda: True)
        return d

    @staticmethod
    def tick_swaps_marker_after_first_lock_release(d, credits):
        """The monitor's tick takes the lock the moment it is free and shows the credits' countdown."""

        class Lock(object):
            depth = 0
            swapped = False

            def __enter__(self):
                Lock.depth += 1

            def __exit__(self, *args):
                Lock.depth -= 1
                if not Lock.depth and not Lock.swapped:
                    Lock.swapped = True
                    credits['countdown'] = 2
                    d._currentMarker = credits

        d._markerLock = Lock()

    def test_back_on_the_osd_cancels_the_countdown_it_checked(self):
        d = self.intro_and_credits_dialog()
        intro, credits = d._markers
        d.tick()
        self.assertIs(d._currentMarker, intro)
        self.tick_swaps_marker_after_first_lock_release(d, credits)
        with patch.object(d, 'setFocusId'):
            self.assertTrue(d._handleSkipMarkerBack())
        self.assertTrue(intro['markerAutoSkipped'])
        self.assertFalse(credits['markerAutoSkipped'])
        self.assertFalse(credits['hidden'])

    def test_back_on_the_countdown_button_cancels_the_countdown_it_checked(self):
        d = self.intro_and_credits_dialog()
        intro, credits = d._markers
        d.tick()
        self.assertIs(d._currentMarker, intro)
        self.tick_swaps_marker_after_first_lock_release(d, credits)
        back = markers.SeekDialogMarkerTest._action(self, seekdialog.xbmcgui.ACTION_NAV_BACK)
        self.assertTrue(d._handleCountdownAction(back, d.SKIP_MARKER_BUTTON_ID))
        self.assertTrue(intro['markerAutoSkipped'])
        self.assertFalse(credits['markerAutoSkipped'])
        self.assertFalse(credits['hidden'])

    def test_skipping_the_final_credits_from_their_lead_in_counts_as_reaching_them(self):
        d = markers.RecordingDialog()
        final = d._markers[0]
        d.player.position = 1493.0  # 2 s before the credits start: their button is up, the playhead is not in them yet
        d.offset = 1493000
        with patch.object(d, 'sendTimeline'), patch.object(d, 'stop'):
            d.handleFinalMarker(final)
        self.assertEqual(d.handler.creditMarkerHit, 'final')

    def test_a_final_marker_that_only_seeks_does_not_count_as_reaching_the_credits(self):
        d = markers.RecordingDialog()
        final = d._markers[0]
        final['marker'].endTimeOffset = 1550000
        with patch.object(d, 'sendTimeline'), patch.object(d, 'stop'):
            d.handleFinalMarker(final)
        self.assertIsNone(d.handler.creditMarkerHit)

    def show_credits_preview(self, d):
        """The seek preview at 100 s shows the credits' countdown; the playhead is in the intro at 61 s."""
        intro, credits = d._markers
        d.player.position = 61.0
        d.offset = 61000
        d._seeking = True
        d.displayMarkers(offset=100000)
        self.assertIs(d._currentMarker, credits)
        self.assertTrue(d.countingDownMarker)
        d._seeking = False
        return intro, credits

    def apply_seek(self, d, how):
        d.handler.seek = lambda *args, **kwargs: None
        d.handler.unPauseAfterSeek = False
        d._seekPaused = None
        d.useAutoSeek = False
        with patch.object(d, 'updateProgress'), patch.object(d, 'resetSkipSteps'):
            if how == 'classic':
                seekdialog.SeekDialog.doSeek(d, 100000)
            elif how == 'modern':
                seekdialog_modern2027.Modern2027SeekDialog.doSeek(d, 100000)
            else:
                with patch.object(d, 'seekByOffset', return_value=True):
                    seekdialog.SeekDialog.skipByOffset(d, 39000)

    def test_applying_a_seek_leaves_the_previewed_marker_to_auto_skip(self):
        for how in ('classic', 'modern', 'skip'):
            with self.subTest(how=how):
                d = self.intro_and_credits_dialog()
                intro, credits = self.show_credits_preview(d)
                self.apply_seek(d, how)
                self.assertFalse(d.countingDownMarker)
                self.assertFalse(credits['markerAutoSkipped'])
                self.assertFalse(credits['hidden'])
                self.assertFalse(intro['markerAutoSkipped'])

    def test_applying_a_seek_cancels_the_countdown_of_the_marker_the_playhead_is_in(self):
        for how in ('classic', 'modern', 'skip'):
            with self.subTest(how=how):
                d = self.intro_and_credits_dialog()
                intro, credits = d._markers
                d.tick()
                self.assertIs(d._currentMarker, intro)
                self.assertTrue(d.countingDownMarker)
                self.apply_seek(d, how)
                self.assertFalse(d.countingDownMarker)
                self.assertTrue(intro['markerAutoSkipped'])
