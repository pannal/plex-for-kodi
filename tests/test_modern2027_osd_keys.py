"""
Keys, focus and clicks in the Modern (2027) theme's OSD (lib/windows/seekdialog_modern2027.py, onAction(), onFocus(), onClick()): with
the OSD hidden, left/right seek by the skip steps and up/down skip chapters or open it; after OK selects the timeline left/right
seek from where playback is (10 seconds a step, or the skip steps with "Use Plex/Kodi steps for timeline"), waiting for OK to
apply or Back to cancel; the skip
button's OK skips (or ends the video on a final marker), Back tucks it into the OSD; Back abandons a seek, cancels a
buffer wait, closes the OSD or stops playback; a skip countdown can be cancelled or skipped at once; next/previous
item, tempo and play/pause keys.
"""

import re
import threading
import time
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402

from lib import util  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .test_osd import BUTTON_LABEL, PICTURE_LABEL, button, picture  # noqa: E402
from .modern2027_osd_fixture import Action, OsdTestMixin, marker  # noqa: E402

import json  # noqa: E402

UP, DOWN, LEFT, RIGHT = (
    xbmcgui.ACTION_MOVE_UP,
    xbmcgui.ACTION_MOVE_DOWN,
    xbmcgui.ACTION_MOVE_LEFT,
    xbmcgui.ACTION_MOVE_RIGHT,
)
OK, BACK, STOP = xbmcgui.ACTION_SELECT_ITEM, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP


def chapter(start):
    return SimpleNamespace(startTime=lambda: start, tag=None)


class KeyTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        ENV.infolabels[PICTURE_LABEL] = json.dumps(picture())
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button())
        dialog = self.dialog = self.ready(self.osd())
        dialog.offset, dialog.selectedOffset = 100_000, None
        dialog.chapters = []
        dialog.useAutoSeek = dialog.holdToScan = False
        # not "like the official Plex client" (player_official, on by default): up/down skip chapters, OK opens the OSD
        dialog.clientLikePlex, dialog.fastPauseResume = False, []
        dialog.setFocusId = mock.Mock()
        self.focus = dialog.NO_OSD_BUTTON_ID
        dialog.getFocusId = lambda: self.focus
        self.showing(False)

    def press(self, action_id, button=0):
        self.dialog.onAction(Action(action_id, button))

    def osd_shown(self):
        return self.dialog.getProperty('show.OSD') == '1'

    def seeks(self):
        return [c.args[0] for c in self.handler.seek.call_args_list]

    def stopped(self):
        return self.handler.stoppedManually and 'stop' in self.player.told


class HiddenOsdTest(KeyTestCase):
    def test_left_and_right_seek_by_the_skip_steps(self):
        self.press(RIGHT)
        forward = self.dialog.selectedOffset
        self.dialog.resetSeeking()
        self.press(LEFT)

        self.assertEqual((forward, self.dialog.selectedOffset), (130_000, 90_000))
        self.assertEqual((self.dialog._seekingWithoutOSD, self.osd_shown()), (True, False))
        self.assertEqual(self.dialog.getProperty('button.seek'), '1')

    def test_no_seeking_before_the_seek_on_start(self):
        self.handler.waitingForSOS = True

        self.press(RIGHT)

        self.assertIsNone(self.dialog.selectedOffset)

    def test_keys_as_the_osd_hides_are_dropped(self):
        self.dialog._osdHideAnimationTimeout = time.time()

        self.press(RIGHT)

        self.assertIsNone(self.dialog.selectedOffset)

    def test_up_opens_the_osd_on_play_button(self):
        self.press(UP)

        self.assertTrue(self.osd_shown())
        self.dialog.setFocusId.assert_called_with(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.assertFalse(self.dialog._seeking)

    def test_up_and_down_skip_chapters(self):
        self.dialog.chapters = [chapter(0), chapter(300_000)]

        self.press(UP)
        up = self.dialog.selectedOffset
        self.dialog.resetSeeking()
        self.press(DOWN)

        self.assertEqual((up, self.dialog.selectedOffset, self.osd_shown()), (300_000, 1, False))

    def test_like_the_plex_client_up_and_down_open_the_osd_on_play_button(self):
        self.dialog.clientLikePlex = True
        self.dialog.chapters = [chapter(0), chapter(300_000)]

        for key in (UP, DOWN):
            with self.subTest(key=key):
                self.dialog.setFocusId.reset_mock()
                self.dialog.setProperty('show.OSD', '')
                self.press(key)
                self.assertEqual((self.osd_shown(), self.dialog.selectedOffset), (True, None))
                self.dialog.setFocusId.assert_called_with(self.dialog.PLAY_PAUSE_BUTTON_ID)

    def test_back_stops_playback(self):
        self.press(BACK)

        self.assertTrue(self.stopped())
        self.handler.updateNowPlaying.assert_called_once_with(state='stopped', t=None, overrideChecks=True)

    def test_back_abandons_a_seek_instead(self):
        self.press(RIGHT)

        self.press(BACK)

        self.assertFalse(self.stopped())
        self.assertEqual((self.dialog.selectedOffset, self.seeks(), self.player.told), (None, [], []))

    def test_back_cancels_a_buffer_wait_instead(self):
        self.dialog.waitingForBuffer = True

        self.press(BACK)

        self.assertFalse(self.stopped())
        self.assertEqual((self.dialog._abortBufferWait, self.dialog.waitingForBuffer), (True, False))

    def test_back_as_the_osd_hides_is_dropped(self):
        self.dialog._osdHideAnimationTimeout = time.time() + 1

        self.press(BACK)

        self.assertFalse(self.stopped())

    def test_ignored_input_goes_to_kodi(self):
        self.dialog._ignoreInput = True

        self.press(BACK)

        self.assertFalse(self.stopped())
        self.assertEqual(self.passedOn, [BACK])

    def test_with_nothing_focused_a_move_focuses_the_play_button(self):
        self.focus = 0

        self.press(RIGHT)

        self.dialog.setFocusId.assert_called_once_with(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.assertIsNone(self.dialog.selectedOffset)


class OsdTest(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.MAIN_BUTTON_ID

    def test_the_timeline_seeks_from_where_playback_is_10_seconds_a_step(self):
        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        forward = self.dialog.selectedOffset
        self.dialog.resetSeeking()
        self.press(LEFT)

        self.assertEqual(
            (forward, self.dialog.selectedOffset, self.dialog._seekingWithoutOSD), (110_000, 90_000, False)
        )
        self.assertEqual(self.player.told, [])

    def test_or_by_the_skip_steps_when_set_to(self):
        self.dialog.useDynamicStepsForTimeline = True
        self.dialog.onClick(self.focus)

        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 130_000)

    def test_ok_then_right_then_ok_seeks_once_and_reopening_restores_navigation(self):
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [])
        self.dialog.offset = 102_000
        self.press(RIGHT)
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [112_000])
        self.assertFalse(self.osd_shown())

        self.dialog.showOSD()
        self.dialog.onFocus(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.dialog.onFocus(self.focus)
        self.press(RIGHT)
        self.assertIsNone(self.dialog.selectedOffset)

    def test_ok_twice_without_moving_releases_the_timeline_without_a_jump(self):
        for _ in range(2):
            self.dialog.onClick(self.focus)
            self.press(OK)
        self.press(LEFT)
        self.assertIsNone(self.dialog.selectedOffset)
        self.assertFalse(ENV.builtin_called('PlayerControl(Play)'))
        self.assertEqual(self.seeks(), [])

    def test_osd_timeline_auto_applies_steps_when_auto_seek_enabled(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = True, 1.0, None
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        self.assertIsNotNone(self.dialog.autoSeekTimeout)
        self.assertEqual(self.seeks(), [])

        clock.now += 1.2
        self.dialog.tick()

        self.assertEqual(self.seeks(), [110_000])

    def test_osd_timeline_waits_for_ok_when_auto_seek_disabled(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = False, 1.0, None
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        clock.now += 2.0
        self.dialog.tick()

        self.assertEqual(self.seeks(), [])
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertIsNone(self.dialog.autoSeekTimeout)

        # Explicit OK commits the seek.
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [110_000])

    def test_mouse_hover_on_timeline_disarms_pending_keyboard_auto_seek(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = True, 1.0, None
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        self.assertIsNotNone(self.dialog.autoSeekTimeout)
        self.dialog._delayedSeekTimeout = clock.now + 1.0

        # Mouse hovers over timeline around the middle of the bar.
        hover = mock.Mock()
        hover.getId.return_value = xbmcgui.ACTION_MOUSE_MOVE
        hover.getAmount1.return_value = self.dialog.BAR_X + self.dialog.SEEK_IMAGE_WIDTH // 2
        hover.getAmount2.return_value = (self.dialog.BAR_Y + self.dialog.BAR_BOTTOM) // 2
        hover.__eq__ = lambda _s, other: other == xbmcgui.ACTION_MOUSE_MOVE
        self.dialog.mouseXTrans = lambda x: x
        self.dialog.mouseYTrans = lambda y: y
        self.dialog.onAction(hover)

        self.assertIsNone(self.dialog.autoSeekTimeout)
        self.assertIsNone(self.dialog._delayedSeekTimeout)
        clock.now += 2.0
        self.dialog.tick()
        self.assertEqual(self.seeks(), [])

    def test_auto_seek_clears_seek_mode_when_stepped_back_to_current_offset(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = True, 1.0, None
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        self.player.playState = self.player.STATE_PAUSED
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        clock.now += 0.2
        self.press(LEFT)
        self.assertEqual(self.dialog.selectedOffset, 100_000)

        clock.now += 1.5
        self.dialog.tick()

        self.assertEqual(self.seeks(), [])
        self.assertFalse(self.dialog._seeking)
        self.assertIsNone(self.dialog.autoSeekTimeout)

    def test_auto_seek_clears_seek_mode_for_alt_seek_inside_valid_window(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = True, 1.0, None
        self.dialog.useAlternateSeek = True
        self.dialog.syncRows = mock.Mock()
        # Video duration is 1_000_000ms; place playhead 6s before end so clamped +10s lands 1s ahead (< 2s window).
        self.dialog._duration = 1_000_000
        self.dialog.offset = 994_000
        self.player.position = 994.0
        self.patch(util.addonSettings, 'altseekValidSeekWindow', 2000)
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 995_000)

        clock.now += 1.5
        self.dialog.tick()

        self.assertEqual(self.seeks(), [])
        self.assertFalse(self.dialog._seeking)
        self.assertIsNone(self.dialog.autoSeekTimeout)

    def test_holding_right_on_osd_timeline_throttles_fast_repeats(self):
        clock = self.clock(1000.0)
        self.dialog.onClick(self.focus)

        # Simulate native UR02 (~83ms repeat cadence) held for ~0.5s (7 events).
        for i in range(7):
            clock.now = 1000.0 + i * 0.083
            self.press(RIGHT)

        # With 120ms throttle, 0.0, 0.166, 0.332, 0.498 accept (4 steps = +40s), not 7 (+70s).
        self.assertEqual(self.dialog.selectedOffset, 140_000)

    def test_queued_repeat_backlog_draining_after_slow_step_does_not_overshoot(self):
        clock = self.clock(1000.0)
        self.dialog.onClick(self.focus)

        # First step's GUI work stalls for 200ms while repeats queue in Kodi's callback FIFO.
        orig_update = self.dialog.updateProgress

        def slow_update(*args, **kwargs):
            clock.now += 0.200
            return orig_update(*args, **kwargs)

        self.dialog.updateProgress = slow_update
        self.press(RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 110_000)

        # Queued repeats now drain back-to-back (<1ms apart) after the user already let go.
        focus_calls = mock.Mock(return_value=self.focus)
        self.dialog.getFocusId = focus_calls
        for _ in range(15):
            clock.now += 0.001
            self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 110_000)
        focus_calls.assert_not_called()

    def test_reversing_direction_and_ok_or_back_are_never_throttled(self):
        clock = self.clock(1000.0)
        self.dialog.onClick(self.focus)

        self.press(RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 110_000)

        # Immediate opposite direction applies without waiting for the throttle window.
        clock.now += 0.01
        self.press(LEFT)
        self.assertEqual(self.dialog.selectedOffset, 100_000)

        # Immediate Back still cancels the pending seek.
        clock.now += 0.01
        self.press(BACK)
        self.assertFalse(self.dialog._seeking)
        self.assertIsNone(self.dialog.selectedOffset)

    def test_non_osd_held_repeats_are_also_throttled(self):
        clock = self.clock(1000.0)
        self.dialog.hideOSD()
        self.dialog._osdHideAnimationTimeout = 0
        self.showing(False)
        self.focus = self.dialog.NO_OSD_BUTTON_ID

        # Rapid 30ms repeats (burst of 5 within 120ms): only the first steps.
        for i in range(5):
            clock.now = 1000.0 + i * 0.025
            self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 130_000)

        # After the cooldown passes, the next press steps again.
        clock.now = 1000.20
        self.press(RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 160_000)

    def test_dropped_repeats_extend_pending_auto_seek_deadline(self):
        clock = self.clock(1000.0)
        self.dialog.hideOSD()
        self.dialog._osdHideAnimationTimeout = 0
        self.showing(False)
        self.focus = self.dialog.NO_OSD_BUTTON_ID
        self.dialog.useAutoSeek = True
        self.dialog._autoSeekDelay = 0.1
        self.dialog._delayedSeek = mock.Mock()

        # Five Right presses, 83ms apart, with a 100ms auto-seek delay:
        # deadline must never expire between presses during the hold.
        for i in range(5):
            clock.now = 1000.0 + i * 0.083
            if i > 0:
                self.assertGreater(self.dialog._delayedSeekTimeout, clock.now)
            self.press(RIGHT)
            self.assertAlmostEqual(self.dialog._delayedSeekTimeout, clock.now + 0.1, places=3)

        # At 101ms after press 1 (while press 2 arrived at 83ms), deadline is still in the future.
        self.assertGreater(self.dialog._delayedSeekTimeout, 1000.0 + 4 * 0.083)
        if self.dialog._delayedSeekThread:
            self.dialog._delayedSeekThread.join(5)

    def test_zero_delay_auto_seek_still_throttles_fast_repeats(self):
        clock = self.clock(1000.0)
        self.dialog.hideOSD()
        self.dialog._osdHideAnimationTimeout = 0
        self.showing(False)
        self.focus = self.dialog.NO_OSD_BUTTON_ID
        self.dialog.useAutoSeek = True
        self.dialog._autoSeekDelay = 0.0

        for i in range(5):
            clock.now = 1000.0 + i * 0.020
            self.press(RIGHT)

        self.assertEqual(len(self.seeks()), 1)

        # After the throttle window passes, the next press seeks again.
        clock.now = 1000.15
        self.press(RIGHT)
        self.assertEqual(len(self.seeks()), 2)

    def test_deliberate_taps_spaced_150ms_with_50ms_gui_work_all_register(self):
        clock = self.clock(1000.0)
        self.dialog.onClick(self.focus)
        orig_update = self.dialog.updateProgress

        def gui_work(*args, **kwargs):
            clock.now += 0.050
            return orig_update(*args, **kwargs)

        self.dialog.updateProgress = gui_work

        # Tap 1 starts at 0ms, finishes at 50ms; Tap 2 starts at 150ms (150ms tap spacing).
        self.press(RIGHT)
        clock.now = 1000.150
        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 120_000)

    def test_osd_timeout_does_not_cancel_pending_seek_awaiting_confirmation(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = False, 1.0
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        self.dialog.timeout = clock.now + 4.0
        clock.now += 5.0
        self.dialog.tick()

        self.assertTrue(self.osd_shown())
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertEqual(self.seeks(), [])

    def test_osd_timeline_with_dynamic_steps_auto_applies_when_auto_seek_enabled(self):
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = True, 0.5
        self.dialog.useDynamicStepsForTimeline = True
        self.dialog.delayedSeek = mock.Mock()

        self.dialog.onClick(self.focus)
        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 130_000)
        self.dialog.delayedSeek.assert_called_once_with()

    def test_non_osd_seeking_still_auto_applies(self):
        self.dialog.hideOSD()
        self.dialog._osdHideAnimationTimeout = 0
        self.showing(False)
        self.focus = self.dialog.NO_OSD_BUTTON_ID
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = True, 0.5
        self.dialog.delayedSeek = mock.Mock()

        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 130_000)
        self.dialog.delayedSeek.assert_called_once_with()

    def test_scrubbing_across_intro_on_osd_timeline_does_not_show_countdown(self):
        clock = self.clock()
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', True)
        self.patch(util.addonSettings, 'autoSkipOffset', 3)
        self.dialog.autoSkipIntro = True
        self.player.video.markers = [marker('intro', 110_000, 140_000)]
        self.dialog.markers = None
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = True, 2.0
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.dialog.onFocus(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.dialog.onFocus(self.focus)
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.press(RIGHT)
        self.assertFalse(self.dialog.countingDownMarker)
        self.assertEqual(self.dialog.getProperty('show.markerSkip'), '')
        clock.now += 0.8
        self.dialog.tick()
        self.assertEqual(self.seeks(), [])
        self.assertFalse(self.dialog.countingDownMarker)
        self.press(BACK)

        self.assertEqual(self.seeks(), [])
        self.dialog.setFocusId.assert_called_with(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.assertFalse(self.dialog.countingDownMarker)
        self.assertTrue(self.osd_shown())

    def test_back_closes_the_osd(self):
        self.press(BACK)

        self.assertEqual((self.osd_shown(), self.stopped()), (False, False))

    def test_stop_stops_playback_regardless(self):
        self.press(STOP)

        self.assertTrue(self.stopped())

    def test_up_off_the_top_closes_the_osd(self):
        self.focus = self.dialog.SETTINGS_BUTTON_ID

        self.press(UP)

        self.assertFalse(self.osd_shown())

    def test_not_the_up_that_brought_focus_there(self):
        self.focus = self.dialog.SETTINGS_BUTTON_ID
        self.dialog._focusArrived = self.focus

        self.press(UP)

        self.assertTrue(self.osd_shown())

    def test_moving_off_the_timeline_abandons_the_seek(self):
        self.dialog.onClick(self.focus)
        self.press(RIGHT)
        self.dialog.previousFocusID, self.focus = self.dialog.MAIN_BUTTON_ID, self.dialog.SETTINGS_BUTTON_ID
        self.dialog._focusArrived = self.focus

        self.press(UP)

        self.assertEqual((self.dialog.selectedOffset, self.seeks()), (None, []))

    def test_show_osd_focuses_play_button_by_default(self):
        self.dialog.setFocusId.reset_mock()

        self.dialog.showOSD()

        self.dialog.setFocusId.assert_called_once_with(self.dialog.PLAY_PAUSE_BUTTON_ID)

    def test_first_up_after_show_osd_closes_osd_when_no_skip_pill(self):
        def track_focus(cid):
            self.focus = cid
            self.dialog.onFocus(cid)

        self.dialog.setFocusId = mock.Mock(side_effect=track_focus)
        self.dialog.showOSD()
        self.assertEqual(self.focus, self.dialog.PLAY_PAUSE_BUTTON_ID)

        self.press(UP)

        self.assertFalse(self.osd_shown())

    def test_first_up_after_back_from_seekbar_closes_osd_when_no_skip_pill(self):
        def track_focus(cid):
            self.focus = cid
            self.dialog.onFocus(cid)

        self.dialog.setFocusId = mock.Mock(side_effect=track_focus)
        self.dialog.showOSD()
        # Move onto seekbar as Kodi XML does (user D-pad, not programmatic)
        self.focus = self.dialog.MAIN_BUTTON_ID
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)
        self.press(RIGHT)

        # Back returns programmatically to Play/Pause
        self.press(BACK)
        self.assertTrue(self.osd_shown())
        self.assertEqual(self.focus, self.dialog.PLAY_PAUSE_BUTTON_ID)

        # Single Up closes the OSD
        self.press(UP)
        self.assertFalse(self.osd_shown())

    def test_dpad_entering_seekbar_clears_mouse_mode_so_ok_still_works(self):
        self.dialog.setProperty('mouse.mode', '1')
        self.dialog.onFocus(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.focus = self.dialog.MAIN_BUTTON_ID
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)

        # Arrival Right clears mouse.mode without seeking
        self.press(RIGHT)
        self.assertEqual(self.dialog.getProperty('mouse.mode'), '')
        self.assertFalse(self.dialog._seeking)

        # OK now enables seeking instead of being ignored by mouse mode
        ENV.builtins.clear()
        self.dialog.onClick(self.dialog.MAIN_BUTTON_ID)
        self.press(RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertFalse(ENV.builtin_called('PlayerControl(Play)'))

    def open_inline_bar(self):
        """Simulate Kodi evaluating the rendered XML navigation before Python onAction."""
        from .test_modern2027_osd import InlineOsdLayoutAndFocusTest

        root = InlineOsdLayoutAndFocusTest.compile_modern2027('script-plex-seek_dialog.xml.tpl')
        self.dialog.setProperty('nav.previous', '1')
        self.dialog.setProperty('nav.next', '1')
        self.dialog.setProperty('nav.vs10', '1')
        self.dialog.setProperty('nav.quick_subtitles', '1')

        def track_focus(cid):
            self.focus = cid
            self.dialog.onFocus(cid)

        self.dialog.setFocusId = mock.Mock(side_effect=track_focus)

        def xml_target(cid, tag):
            ctrl = root.find(".//control[@id='{}']".format(cid))
            for el in ctrl.findall(tag):
                cond = el.get('condition')
                if not cond:
                    return el.text
                condition = re.fullmatch(r'String\.IsEmpty\(Window\.Property\(([^)]+)\)\)', cond)
                if condition is None:
                    raise AssertionError('Unknown navigation condition: ' + cond)
                if not self.dialog.getProperty(condition.group(1)):
                    return el.text
            return None

        def kodi_dpad(action_id):
            tag = {LEFT: 'onleft', RIGHT: 'onright', UP: 'onup', DOWN: 'ondown'}[action_id]
            target = xml_target(str(self.focus), tag)
            if target and target != 'noop':
                self.focus = int(target)
                self.dialog.onFocus(self.focus)
            self.press(action_id)

        self.dialog._rowSyncTimer = mock.Mock()
        self.dialog.showOSD()
        self.assertEqual(self.focus, self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.assertEqual(self.dialog.getProperty('button.seek'), '')
        return kodi_dpad

    def test_dedicated_step_keeps_the_pending_position_for_arrow_adjustments(self):
        for step, arrow, expected in (
            (xbmcgui.ACTION_STEP_FORWARD, RIGHT, 120_000),
            (xbmcgui.ACTION_STEP_BACK, LEFT, 80_000),
        ):
            with self.subTest(step=step):
                kodi_dpad = self.open_inline_bar()
                kodi_dpad(RIGHT)
                kodi_dpad(RIGHT)
                self.press(step)
                kodi_dpad(arrow)
                self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
                self.assertEqual(self.dialog.selectedOffset, expected)
                self.press(BACK)
                self.assertEqual(self.focus, self.dialog.NEXT_BUTTON_ID)
                self.assertEqual(self.seeks(), [])

    def test_rejected_forward_step_leaves_the_timeline_free_to_navigate(self):
        kodi_dpad = self.open_inline_bar()
        kodi_dpad(RIGHT)
        kodi_dpad(RIGHT)
        self.dialog.offset = self.dialog.duration - 1_000
        self.press(xbmcgui.ACTION_STEP_FORWARD)
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.VS10_BUTTON_ID)
        self.assertEqual(self.seeks(), [])

    def test_dpad_crosses_timeline_until_ok_then_back_returns_to_previous(self):
        kodi_dpad = self.open_inline_bar()

        # Right moves Play (406) -> Next (409) -> Seekbar (100), without triggering a seek on arrival
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.NEXT_BUTTON_ID)
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertFalse(self.dialog._seeking)
        self.assertEqual(self.dialog.getProperty('button.seek'), '')
        self.assertIsNone(self.dialog.selectedOffset)

        # Cross to the right-hand buttons and back without moving playback.
        for key, target in (
            (RIGHT, self.dialog.VS10_BUTTON_ID),
            (RIGHT, self.dialog.SUBTITLE_BUTTON_ID),
            (LEFT, self.dialog.VS10_BUTTON_ID),
            (LEFT, self.dialog.MAIN_BUTTON_ID),
            (LEFT, self.dialog.NEXT_BUTTON_ID),
            (RIGHT, self.dialog.MAIN_BUTTON_ID),
        ):
            kodi_dpad(key)
            self.assertEqual(self.focus, target)
            self.assertEqual(self.dialog.getProperty('button.seek'), '')
        self.assertEqual(self.seeks(), [])

        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [])
        self.assertFalse(ENV.builtin_called('PlayerControl(Play)'))
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertEqual(self.dialog.getProperty('button.seek'), '1')
        kodi_dpad(LEFT)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.selectedOffset, 100_000)

        # Back abandons the seek and returns focus to Next (409), keeping the OSD open
        self.press(BACK)
        self.assertTrue(self.osd_shown())
        self.assertEqual(self.focus, self.dialog.NEXT_BUTTON_ID)
        self.assertFalse(self.dialog._seeking)
        self.assertEqual(self.dialog.getProperty('button.seek'), '')
        self.assertEqual(self.seeks(), [])

        # Back also releases the arrows. Crossing again must not require another OK.
        kodi_dpad(RIGHT)
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.VS10_BUTTON_ID)
        kodi_dpad(LEFT)
        kodi_dpad(LEFT)
        self.assertEqual(self.focus, self.dialog.NEXT_BUTTON_ID)

        # Traverse left from Next -> Play -> Prev -> Settings -> CC -> VS10 -> Seekbar (100)
        visited = [self.focus]
        for _ in range(6):
            kodi_dpad(LEFT)
            visited.append(self.focus)
        self.assertEqual(
            visited,
            [
                self.dialog.NEXT_BUTTON_ID,
                self.dialog.PLAY_PAUSE_BUTTON_ID,
                self.dialog.PREV_BUTTON_ID,
                self.dialog.SETTINGS_BUTTON_ID,
                self.dialog.SUBTITLE_BUTTON_ID,
                self.dialog.VS10_BUTTON_ID,
                self.dialog.MAIN_BUTTON_ID,
            ],
        )
        # Arrival from VS10 did not seek; Back returns directly to VS10 without closing OSD
        self.assertFalse(self.dialog._seeking)
        self.press(BACK)
        self.assertTrue(self.osd_shown())
        self.assertEqual(self.focus, self.dialog.VS10_BUTTON_ID)

        # Down from any inline button opens Chapters (501) in 1 press -> Down opens Play queue (511)
        kodi_dpad(DOWN)
        self.assertEqual(self.focus, self.dialog.BIG_SEEK_LIST_ID)
        kodi_dpad(DOWN)
        self.assertEqual(self.focus, self.dialog.QUEUE_LIST_ID)
        # Up returns Play queue -> Chapters -> Play/Pause (406)
        kodi_dpad(UP)
        self.assertEqual(self.focus, self.dialog.BIG_SEEK_LIST_ID)
        kodi_dpad(UP)
        self.assertEqual(self.focus, self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.assertTrue(self.osd_shown())

        # Second Back from the button closes the OSD
        self.press(BACK)
        self.assertFalse(self.osd_shown())

    def test_back_on_seekbar_falls_back_to_play_if_previous_button_hid(self):
        self.dialog.setProperty('nav.next', '1')
        self.dialog.onFocus(self.dialog.NEXT_BUTTON_ID)
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)
        self.focus = self.dialog.MAIN_BUTTON_ID
        self.dialog.setProperty('nav.next', '')
        self.dialog.setFocusId.reset_mock()

        self.press(BACK)

        self.assertTrue(self.osd_shown())
        self.dialog.setFocusId.assert_called_once_with(self.dialog.PLAY_PAUSE_BUTTON_ID)

    def test_stop_on_seekbar_still_stops_instead_of_returning_to_button(self):
        self.dialog.onFocus(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)
        self.focus = self.dialog.MAIN_BUTTON_ID

        self.press(STOP)

        self.assertTrue(self.stopped())


class OtherKeysTest(KeyTestCase):
    def test_play_pause_is_noted_for_the_resume(self):
        self.press(xbmcgui.ACTION_PLAYER_PLAYPAUSE)

        self.assertIsNotNone(self.dialog._playPauseInputAt)

    def test_next_and_previous_item(self):
        self.handler.hasNext.return_value = self.handler.hasPrev.return_value = True

        self.press(xbmcgui.ACTION_NEXT_ITEM)
        queued = self.handler.queuingNext
        self.press(xbmcgui.ACTION_PREV_ITEM)

        self.assertEqual(self.player.told, [('action', {'action': 'next'}), ('action', {'action': 'prev'})])
        self.assertEqual((queued, self.dialog._ignoreTick), (True, True))

    def test_no_next_item_no_next(self):
        self.press(xbmcgui.ACTION_NEXT_ITEM)

        self.assertEqual(self.player.told, [])

    def test_tempo(self):
        self.press(0, button=323714)
        self.press(0, button=323715)

        self.assertTrue(ENV.builtin_called('PlayerControl(tempodown)'))
        self.assertTrue(ENV.builtin_called('PlayerControl(tempoup)'))

    def test_the_mouse_and_keys(self):
        self.press(xbmcgui.ACTION_MOUSE_MOVE)
        moving = self.dialog.getProperty('mouse.mode')
        self.press(UP)

        self.assertEqual((moving, self.dialog.getProperty('mouse.mode')), ('1', ''))


class SkipButtonTest(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.patch(util.addonSettings, 'autoSkipOffset', 3)
        self.player.video.markers = [marker('intro', 60_000, 90_000), marker('credits', 1_500_000, 1_600_000, True)]
        self.dialog.markers = None
        self.at(60_000)
        self.focus = self.dialog.SKIP_MARKER_BUTTON_ID

    def at(self, ms):
        self.dialog.offset = ms
        self.dialog.displayMarkers()

    def test_ok_skips_the_intro(self):
        intro = self.dialog._currentMarker

        self.press(OK)

        self.assertEqual(
            (self.seeks(), intro['skipped'], self.dialog.getProperty('show.markerSkip')), ([91_000], True, '')
        )

    def test_ok_on_final_credits_ends_the_video(self):
        self.at(1_500_000)

        self.press(OK)

        self.assertTrue(self.stopped())
        self.handler.updateNowPlaying.assert_called_once_with(state='stopped', t=1_599_000, overrideChecks=True)

    def test_not_while_a_seek_is_applied(self):
        self.dialog._applyingSeek = True

        self.press(OK)

        self.assertEqual(self.seeks(), [])

    def test_back_tucks_it_into_the_osd(self):
        self.press(BACK)

        self.assertEqual(
            (self.dialog.getProperty('show.markerSkip'), self.dialog.getProperty('show.markerSkip_OSDOnly')), ('', '1')
        )
        self.assertTrue(self.dialog._currentMarker['hidden'])
        self.assertFalse(self.stopped())

    def test_down_opens_the_osd(self):
        self.press(DOWN)

        self.assertTrue(self.osd_shown())

    def test_left_and_right_still_seek(self):
        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 90_000)


class CountdownTest(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.patch(util.addonSettings, 'autoSkipOffset', 3)
        self.dialog.autoSkipIntro = True
        self.player.video.markers = [marker('intro', 60_000, 90_000)]
        self.dialog.markers = None
        self.dialog.offset = 60_000
        self.dialog.displayMarkers()

    def test_back_cancels_it(self):
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', True)

        self.press(BACK)

        self.assertTrue(self.dialog.markers[0]['markerAutoSkipped'])
        self.assertEqual((self.seeks(), self.stopped()), ([], False))

    def test_back_on_focused_skip_button_cancels_and_prevents_later_skip(self):
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', True)
        self.dialog.displayMarkers()  # countdown -> 2
        self.focus = self.dialog.SKIP_MARKER_BUTTON_ID

        self.press(BACK)
        for ms in (61_000, 62_000, 63_000, 64_000):
            self.dialog.offset = ms
            self.dialog.displayMarkers()

        self.assertTrue(self.dialog.markers[0]['markerAutoSkipped'])
        self.assertEqual((self.seeks(), self.stopped()), ([], False))
        self.dialog.setFocusId.assert_called_with(self.dialog.NO_OSD_BUTTON_ID)

    def test_back_on_focused_skip_button_with_cancel_disabled_does_not_hide_countdown(self):
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', False)
        self.focus = self.dialog.SKIP_MARKER_BUTTON_ID

        self.press(BACK)

        self.assertTrue(self.stopped())
        self.assertFalse(self.dialog.markers[0]['hidden'])

    def test_back_cancels_during_final_zero_second(self):
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', True)
        # Advance from 3 -> 2 -> 1 -> 0 ("  Skipping intro   ").
        self.dialog.displayMarkers()
        self.dialog.displayMarkers()
        self.dialog.displayMarkers()
        self.assertEqual(self.dialog._currentMarker['countdown'], 0)

        self.press(BACK)
        self.dialog.offset = 64_000
        self.dialog.displayMarkers()

        self.assertTrue(self.dialog.markers[0]['markerAutoSkipped'])
        self.assertEqual((self.seeks(), self.stopped()), ([], False))

    def test_hide_osd_does_not_focus_skip_button_during_countdown(self):
        self.dialog.setFocusId.reset_mock()

        self.dialog.hideOSD()

        self.dialog.setFocusId.assert_called_once_with(self.dialog.NO_OSD_BUTTON_ID)

    def test_ok_on_an_inline_control_does_not_also_skip_the_intro(self):
        self.patch(util.addonSettings, 'skipMarkerTimerImmediate', True)
        self.dialog.showOSD()
        self.showing(True)
        for control, method in (
            (self.dialog.SUBTITLE_BUTTON_ID, 'subtitleButtonClicked'),
            (self.dialog.VS10_BUTTON_ID, 'vs10ButtonClicked'),
            (self.dialog.SETTINGS_BUTTON_ID, 'showSettings'),
        ):
            with self.subTest(control=control), mock.patch.object(self.dialog, method, return_value=False) as menu:
                self.focus = control
                self.dialog.onClick(control)
                self.press(OK)
                menu.assert_called_once_with()
                self.assertEqual(self.seeks(), [])
                self.assertTrue(self.osd_shown())

        self.focus = self.dialog.PLAY_PAUSE_BUTTON_ID
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertTrue(ENV.builtin_called('PlayerControl(Play)'))
        self.assertEqual(self.seeks(), [])

    def test_ok_that_closed_a_menu_is_not_a_second_ok_on_the_new_focus(self):
        self.patch(util.addonSettings, 'skipMarkerTimerImmediate', True)
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.SUBTITLE_BUTTON_ID
        with mock.patch.object(self.dialog, 'subtitleButtonClicked', side_effect=self.dialog.hideOSD):
            self.dialog.onClick(self.focus)
        self.focus = self.dialog.NO_OSD_BUTTON_ID
        self.showing(False)
        self.press(OK)
        self.assertEqual(self.seeks(), [])

        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [91_000])

    def test_ok_delivered_while_a_menu_is_open_does_not_skip_the_intro(self):
        # A menu's doModal() runs Kodi's queued callbacks, so the paired OK can arrive before onClick() returns.
        self.patch(util.addonSettings, 'skipMarkerTimerImmediate', True)
        self.dialog.showOSD()
        self.showing(True)

        def deliver_ok():
            self.press(OK)

        for control, method in (
            (self.dialog.SUBTITLE_BUTTON_ID, 'subtitleButtonClicked'),
            (self.dialog.VS10_BUTTON_ID, 'vs10ButtonClicked'),
            (self.dialog.SETTINGS_BUTTON_ID, 'showSettings'),
        ):
            with self.subTest(control=control), mock.patch.object(self.dialog, method, side_effect=deliver_ok) as menu:
                self.focus = control
                self.dialog.onClick(control)
                menu.assert_called_once_with()
                self.assertEqual(self.seeks(), [])
                self.assertTrue(self.osd_shown())

    def test_next_ok_after_a_menu_that_received_its_ok_still_skips(self):
        self.patch(util.addonSettings, 'skipMarkerTimerImmediate', True)
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.SUBTITLE_BUTTON_ID

        def menu():
            self.press(OK)
            self.dialog.hideOSD()
            self.focus = self.dialog.NO_OSD_BUTTON_ID
            self.showing(False)

        with mock.patch.object(self.dialog, 'subtitleButtonClicked', side_effect=menu):
            self.dialog.onClick(self.dialog.SUBTITLE_BUTTON_ID)
        self.assertEqual(self.seeks(), [])

        self.dialog.onClick(self.focus)
        self.press(OK)
        self.assertEqual(self.seeks(), [91_000])

    def test_back_from_a_timeline_seek_cancels_a_due_countdown_before_a_tick_can_skip(self):
        # The player's monitor thread runs displayMarkers() through tick(). Back must cancel the countdown before a
        # tick can see the seek gone, or a countdown that reached 0 during the seek skips right after Back.
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', True)
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.MAIN_BUTTON_ID
        self.dialog.onClick(self.focus)
        self.press(OK)
        self.press(RIGHT)
        marker = self.dialog._currentMarker
        self.assertTrue(self.dialog.countingDownMarker)
        # due while the seek was pending: only the seek holds back its auto-skip
        marker['countdown'] = 0

        resetSeeking, ticks = self.dialog.resetSeeking, []

        def resetSeekingThenTick():
            resetSeeking()
            if not ticks:
                tick = threading.Thread(target=self.dialog.displayMarkers)
                ticks.append(tick)
                tick.start()
                tick.join(0.2)

        self.dialog.resetSeeking = resetSeekingThenTick
        self.press(BACK)
        ticks[0].join(5)

        self.assertEqual(self.seeks(), [])
        self.assertTrue(marker['markerAutoSkipped'])

    def test_ok_skips_at_once(self):
        self.patch(util.addonSettings, 'skipMarkerTimerCancel', False)
        self.patch(util.addonSettings, 'skipMarkerTimerImmediate', True)

        self.press(OK)

        self.assertEqual(self.seeks(), [91_000])


class FocusTest(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.refreshQueueRow = mock.Mock()
        self.dialog.syncRows = mock.Mock()

    def test_arriving_at_the_timeline_ends_seek_mode(self):
        self.press(RIGHT)

        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)

        self.assertEqual((self.dialog.selectedOffset, self.dialog._seeking), (None, False))
        self.dialog.syncRows.assert_called_once_with()

    def test_ok_on_a_chapter_seeks_there(self):
        self.dialog.lastFocusID, self.dialog.bigSeekChanged = self.dialog.BIG_SEEK_LIST_ID, 300_000
        self.dialog._rowSyncTimer = mock.Mock()

        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)

        self.assertEqual(self.seeks(), [300_000])

    def test_the_hint_names_the_rows_below(self):
        cases = [
            (self.dialog.SETTINGS_BUTTON_ID, [1], [], 'Chapters'),
            (self.dialog.SETTINGS_BUTTON_ID, [1], [1], 'Chapters/Play queue'),
            (self.dialog.BIG_SEEK_LIST_ID, [1], [1], 'Play queue'),
        ]
        for focus, chapters, queue, hint in cases:
            with self.subTest(focus=focus, chapters=chapters, queue=queue):
                self.dialog.bigSeekControl.items, self.dialog.queueControl.items = chapters, queue
                self.dialog._rowHint = None

                self.dialog.onFocus(focus)

                self.assertEqual(self.dialog.getProperty('rows.hint'), hint)

    def test_a_scan_keeps_the_timeline(self):
        self.dialog._scan = object()

        self.dialog.onFocus(self.dialog.SETTINGS_BUTTON_ID)

        self.dialog.setFocusId.assert_called_once_with(self.dialog.MAIN_BUTTON_ID)


class ClickTest(KeyTestCase):
    def test_ok_on_the_timeline_applies_the_seek(self):
        self.press(RIGHT)

        self.dialog.onClick(self.dialog.MAIN_BUTTON_ID)
        self.press(OK)

        self.assertEqual(self.seeks(), [130_000])
        self.assertFalse(self.osd_shown())

    def test_ok_on_the_play_button_plays_or_pauses(self):
        self.dialog.onClick(self.dialog.PLAY_PAUSE_BUTTON_ID)

        self.assertTrue(ENV.builtin_called('PlayerControl(Play)'))
        self.assertIsNotNone(self.dialog._playPauseInputAt)

    def test_ok_with_the_osd_hidden_opens_it(self):
        self.dialog.onClick(self.dialog.NO_OSD_BUTTON_ID)

        self.assertTrue(self.osd_shown())

    def test_or_pauses_when_set_to(self):
        self.dialog.fastPauseResume = ['playing']

        self.dialog.onClick(self.dialog.NO_OSD_BUTTON_ID)

        self.assertEqual((self.player.told, self.osd_shown()), (['pause'], False))

    def test_ok_while_seeking_without_the_osd_applies_it(self):
        self.press(RIGHT)

        self.dialog.onClick(self.dialog.NO_OSD_BUTTON_ID)

        self.assertEqual(self.seeks(), [130_000])

    def test_a_mouse_click_is_left_to_the_mouse_seek(self):
        self.dialog.setProperty('mouse.mode', '1')

        self.dialog.onClick(self.dialog.MAIN_BUTTON_ID)

        self.assertFalse(ENV.builtin_called('PlayerControl(Play)'))

    def test_settings_open_as_a_dialog(self):
        self.dialog.showSettings = mock.Mock(return_value=False)

        self.dialog.onClick(self.dialog.SETTINGS_BUTTON_ID)

        self.dialog.showSettings.assert_called_once_with()
        self.assertFalse(self.dialog.hasDialog)

    def test_nothing_while_input_is_ignored(self):
        self.dialog._ignoreInput = True

        self.dialog.onClick(self.dialog.NO_OSD_BUTTON_ID)

        self.assertFalse(self.osd_shown())
