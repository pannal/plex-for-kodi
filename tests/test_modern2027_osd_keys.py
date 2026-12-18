"""
Keys, focus and clicks in the Modern (2027) theme's OSD (lib/windows/seekdialog_modern2027.py, onAction(), onFocus(), onClick()): with
the OSD hidden, left/right seek by the skip steps and up/down skip chapters or open it; on the timeline left/right
seek from where playback is, as in PM4K's own OSD (10 seconds a step, or the skip steps with "Use Plex/Kodi steps for
timeline", applied by the tick once the auto-seek delay is up), and OK applies the seek or plays/pauses; the skip
button's OK skips (or ends the video on a final marker), Back tucks it into the OSD; Back abandons a seek, cancels a
buffer wait, closes the OSD or stops playback; a skip countdown can be cancelled or skipped at once; next/previous
item, tempo and play/pause keys.
"""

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

    def test_up_opens_the_osd_in_seek_mode(self):
        self.press(UP)

        self.assertTrue(self.osd_shown())
        self.assertEqual((self.dialog.selectedOffset, self.dialog._seeking), (100_000, True))

    def test_up_and_down_skip_chapters(self):
        self.dialog.chapters = [chapter(0), chapter(300_000)]

        self.press(UP)
        up = self.dialog.selectedOffset
        self.dialog.resetSeeking()
        self.press(DOWN)

        self.assertEqual((up, self.dialog.selectedOffset, self.osd_shown()), (300_000, 1, False))

    def test_like_the_plex_client_up_only_opens_the_osd(self):
        self.dialog.clientLikePlex = True
        self.dialog.chapters = [chapter(0), chapter(300_000)]

        self.press(UP)

        self.assertEqual((self.osd_shown(), self.dialog.selectedOffset), (True, None))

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

    def test_with_nothing_focused_a_move_focuses_the_buttons(self):
        self.focus = 0

        self.press(RIGHT)

        self.dialog.setFocusId.assert_called_once_with(self.dialog.SETTINGS_BUTTON_ID)
        self.assertIsNone(self.dialog.selectedOffset)


class OsdTest(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.MAIN_BUTTON_ID

    def test_the_timeline_seeks_from_where_playback_is_10_seconds_a_step(self):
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

        self.press(RIGHT)

        self.assertEqual(self.dialog.selectedOffset, 130_000)

    def test_the_tick_applies_a_timeline_step_once_the_delay_is_up(self):
        clock = self.clock()
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay, self.dialog.timeout = True, 1.0, None
        self.dialog.syncRows = mock.Mock()
        self.player.position = 100.0
        ENV.infolabels['Player.ProgressCache'] = '0'

        self.press(RIGHT)
        clock.now += 0.9
        self.dialog.tick()
        early = self.seeks()
        clock.now += 0.2
        self.dialog.tick()

        self.assertEqual((early, self.seeks()), ([], [110_000]))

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
        self.press(RIGHT)
        self.dialog.previousFocusID, self.focus = self.dialog.MAIN_BUTTON_ID, self.dialog.SETTINGS_BUTTON_ID
        self.dialog._focusArrived = self.focus

        self.press(UP)

        self.assertEqual((self.dialog.selectedOffset, self.seeks()), (None, []))

    def test_dpad_left_right_on_open_osd_seeks_instead_of_moving_focus_to_buttons(self):
        """Simulate Kodi evaluating XML nav before Python onAction: with button.seek empty on open,
        Left/Right must stay on MAIN_BUTTON_ID (100) and invoke timeline seeking, while Up reaches
        all 6 inline buttons and Down opens the drawers."""
        from .test_modern2027_osd import InlineOsdLayoutAndFocusTest

        root = InlineOsdLayoutAndFocusTest.compile_modern2027('script-plex-seek_dialog.xml.tpl')

        def xml_target(cid, tag):
            ctrl = root.find(".//control[@id='{}']".format(cid))
            for el in ctrl.findall(tag):
                cond = el.get('condition')
                if not cond:
                    return el.text
                if cond == '!String.IsEmpty(Window.Property(button.seek))' and self.dialog.getProperty('button.seek'):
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
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.getProperty('button.seek'), '')

        # First Right press with button.seek empty MUST stay on 100 and seek forward +10s
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertEqual(self.dialog.getProperty('button.seek'), '1')

        # Reset and verify Left press with button.seek empty seeks back -10s
        self.dialog.resetSeeking()
        kodi_dpad(LEFT)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        self.assertEqual(self.dialog.selectedOffset, 90_000)

        # Up leaves timeline for Settings (403), abandons seek, does NOT close OSD
        kodi_dpad(UP)
        self.assertEqual(self.focus, self.dialog.SETTINGS_BUTTON_ID)
        self.assertTrue(self.osd_shown())
        self.assertFalse(self.dialog._seeking)
        self.assertEqual(self.dialog.getProperty('button.seek'), '')
        self.assertIsNone(self.dialog.selectedOffset)

        # Left traverses every inline button and wraps round-robin back to Settings (403);
        # Right from Settings (403) wraps round-robin to Previous (404).
        visited = [self.focus]
        for _ in range(6):
            kodi_dpad(LEFT)
            visited.append(self.focus)
        self.assertEqual(
            visited,
            [
                self.dialog.SETTINGS_BUTTON_ID,
                self.dialog.SUBTITLE_BUTTON_ID,
                self.dialog.VS10_BUTTON_ID,
                self.dialog.NEXT_BUTTON_ID,
                self.dialog.PLAY_PAUSE_BUTTON_ID,
                self.dialog.PREV_BUTTON_ID,
                self.dialog.SETTINGS_BUTTON_ID,
            ],
        )
        kodi_dpad(RIGHT)
        self.assertEqual(self.focus, self.dialog.PREV_BUTTON_ID)

        # Down returns to timeline (100), Down again opens Chapters (501), Down again opens Play queue (511)
        kodi_dpad(DOWN)
        self.assertEqual(self.focus, self.dialog.MAIN_BUTTON_ID)
        kodi_dpad(DOWN)
        self.assertEqual(self.focus, self.dialog.BIG_SEEK_LIST_ID)
        kodi_dpad(DOWN)
        self.assertEqual(self.focus, self.dialog.QUEUE_LIST_ID)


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

        self.assertEqual(self.seeks(), [130_000])
        self.assertIsNotNone(self.dialog._clickAppliedSeekAt)

    def test_ok_on_the_timeline_otherwise_plays_or_pauses(self):
        self.dialog.onClick(self.dialog.MAIN_BUTTON_ID)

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
