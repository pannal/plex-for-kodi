# coding=utf-8
"""Marker timing uses landed time; signalling protects only overlays needing it."""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest.mock import patch

import json

from kodienv import ENV
ENV.abort_requested = True
from lib import player  # noqa: F401 - initialize player before the seek dialog
from lib.windows import seekdialog
from tests.base import KodiTestCase
from tests.test_osd import PICTURE_LABEL, BUTTON_LABEL, WINDOW_ID, picture, button


class RecordingDialog(seekdialog.SeekDialog):
    def __init__(self):
        p = SimpleNamespace(isExternal=False, playerObject=SimpleNamespace(startOffset=0),
                            playState='playing', STATE_PLAYING='playing', STATE_PAUSED='paused',
                            STATE_STOPPED='stopped', position=1490.689)
        p.getTime = lambda: p.position
        self.handler = SimpleNamespace(player=p, seekOnStart=None, waitingForSOS=False,
                                       seekBackTo=None, playlist=None, creditMarkerHit=None)
        self.props = {'initialized': '1'}
        self._winID = WINDOW_ID
        self._closing = False
        self.playlistDialog = None
        self.initialized = True
        self._ignoreTick = False
        self.offset = 1492040
        self.selectedOffset = self.offset
        self.pausedAt = None
        self.ldTimer = False
        self.idleTime = None
        self.hasDialog = False
        self._playlistDialogVisible = False
        self._seeking = self._applyingSeek = False
        self.autoSeekTimeout = None
        self.timeout = float('inf')
        self.useAlternateSeek = False
        self.isDirectPlay = True
        self.baseOffset = 0
        self._duration = 1600000
        self._enableMarkerSkip = True
        self.showSkipIntro = self.showSkipCredits = True
        self.showIntroSkipEarly = False
        self.bingeMode = False
        self.autoSkipCredits = True
        self._creditsSkipShownStarted = None
        self.skipCreditsButtonTimeout = 100
        self._currentMarker = None
        self._navigatedViaMarkerOrChapter = False
        self.lastFocusID = None
        self.osd = False
        self.seeks = []
        self.updated = []
        self.resets = 0
        m = seekdialog.MARKERS['credits'].copy()
        m.update(marker_type='credits', marker=seekdialog.Marker({
            'startTimeOffset':1495040, 'endTimeOffset':1600000, 'final':True}))
        self._markers = [m]

    def setProperty(self, name, value):
        self.props[name] = value

    def getProperty(self, name):
        return self.props.get(name, '')

    def getBoolProperty(self, name):
        return bool(self.getProperty(name))

    def osdVisible(self):
        return self.osd

    def updateCurrent(self, **kwargs):
        self.updated.append(self.offset)

    def resetSeeking(self):
        self.resets += 1

    def resetAutoSeekTimer(self, value):
        self.autoSeekTimeout = None

    def doSeek(self, *args, **kwargs):
        self.seeks.append(self.offset)


class SeekDialogMarkerTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        self.setting = patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 1)
        self.setting.start()
        self.addCleanup(self.setting.stop)
        self.d = RecordingDialog()
        ENV.infolabels[PICTURE_LABEL] = json.dumps(picture())
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button())

    def test_optimistic_chapter_target_does_not_flash_then_hide_countdown(self):
        visible = []
        names = []
        # Device E1: requested early-show boundary1492040, actual playback is behind it.
        for position in (1490.689, 1491.809, 1492.889, 1494.089, 1495.089):
            self.d.player.position = position
            self.d.tick()
            visible.append(bool(self.d.getProperty('show.markerSkip')))
            names.append(self.d.getProperty('skipMarkerName'))
        self.assertEqual(visible, [False, False, True, True, True])
        self.assertEqual(names[2:], ['Skipping credits (3)', 'Skipping credits (2)', 'Skipping credits (1)'])
        self.assertEqual(self.d.seeks, [], 'keyframe preroll must not cause a corrective seek')

    def test_backward_seek_hides_marker_on_first_actual_position_tick(self):
        self.d.player.position = 1493
        self.d.tick()
        self.assertTrue(self.d.getProperty('show.markerSkip'))
        self.d.player.position = 1400
        self.d.tick()
        self.assertFalse(self.d.getProperty('show.markerSkip'))
        self.assertIsNone(self.d._markers[0]['countdown'])

    def test_current_position_crossing_marker_boundary_is_not_one_tick_late(self):
        self.d.offset = 1491000
        self.d.player.position = 1493
        self.d.tick()
        self.assertTrue(self.d.getProperty('show.markerSkip'))

    def test_buffer_wait_refreshes_position_after_wait(self):
        self.d.offset = 1491000
        def buffered():
            self.d.player.position = 1493
            return True
        self.d.waitForBuffer = buffered
        self.d.tick(waitForBuffer=True)
        self.assertTrue(self.d.getProperty('show.markerSkip'))
        self.assertEqual(self.d.offset, 1493000)

    def test_cancelled_buffer_wait_does_not_refresh_or_advance_markers(self):
        self.d.waitForBuffer = lambda: False
        self.d.tick(waitForBuffer=True)
        self.assertEqual(self.d.offset, 1492040)
        self.assertIsNone(self.d._currentMarker)

    def test_stopped_player_resets_without_advancing_marker_countdown(self):
        def stopped():
            raise RuntimeError('Stopped')
        self.d.player.getTime = stopped
        self.d.tick()
        self.assertEqual(self.d.resets, 1)
        self.assertIsNone(self.d._currentMarker)

    def test_startup_seek_and_explicit_preinit_offset_keep_their_existing_path(self):
        for field in ('seekOnStart', 'waitingForSOS', 'seekBackTo'):
            with self.subTest(field=field):
                d = RecordingDialog()
                d.player.position = 1493
                setattr(d.handler, field, 5000)
                d.tick()
                self.assertIsNone(d._currentMarker)
        self.d.initialized = False
        self.d.tick(offset=5000)
        self.assertEqual(self.d.seeks, [5000])
        self.assertIsNone(self.d._currentMarker)

    def test_osd_pauses_countdown_and_cancel_hides_it_without_seek(self):
        self.d.player.position = 1493
        self.d.tick()
        count = self.d._markers[0]['countdown']
        self.d.osd = True
        self.d.tick()
        self.assertEqual(self.d._markers[0]['countdown'], count)
        self.d.displayMarkers(cancelTimer=True)
        self.assertFalse(self.d.getProperty('show.markerSkip'))
        self.assertEqual(self.d.seeks, [])

    def test_contained_standalone_intro_and_credits_buttons_do_not_signal_osd(self):
        for marker_type in ('intro', 'credits'):
            for auto_skip in (False, True):
                with self.subTest(marker_type=marker_type, auto_skip=auto_skip):
                    d = RecordingDialog()
                    marker = seekdialog.MARKERS[marker_type].copy()
                    marker.update(marker_type=marker_type, marker=d._markers[0]['marker'])
                    d._markers = [marker]
                    setattr(d, marker['markerAutoSkip'], auto_skip)
                    setattr(d, marker['markerAutoSkipShownTimer'], None)
                    setattr(d, marker['markerSkipBtnTimeout'], 100)
                    d.player.position = 1493
                    d.tick()
                    self.assertTrue(d.getProperty('show.markerSkip'))
                    self.assertFalse(d.getProperty('show.markerSkip_OSDOnly'))
                    self.assertFalse(d.getProperty('show.OSD'))
                    self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_marker_timeout_does_not_signal_osd(self):
        self.d.autoSkipCredits = False
        self.d.player.position = 1493
        self.d.tick()
        self.assertTrue(self.d.getProperty('show.markerSkip'))
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        self.d._creditsSkipShownStarted = 0
        self.d.tick()
        self.assertTrue(self.d.getProperty('show.markerSkip_OSDOnly'))
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_osd_show_hide_with_marker_does_not_reassert_signal(self):
        self.d.playlistDialog = None
        with patch.object(self.d, 'osdVisible', lambda: bool(self.d.getProperty('show.OSD'))):
            self.d.player.position = 1493
            self.d.tick()
            self.d.showOSD(focusButton=False)
            self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
            self.d.tick()
            self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
            self.d.hideOSD()
            self.assertTrue(self.d.getProperty('show.markerSkip'))
            self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
            self.d.tick()
            self.assertTrue(self.d.getProperty('show.markerSkip'))
            self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_marker_disappearance_and_cancellation_keep_open_osd_signalled(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                d = RecordingDialog()
                d.player.position = 1493
                d.tick()
                d.showOSD(focusButton=False)
                if cancel:
                    d.displayMarkers(cancelTimer=True)
                else:
                    d.player.position = 1400
                    d.tick()
                self.assertFalse(d.getProperty('show.markerSkip'))
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
                d.hideOSD(closing=True)
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_unavailable_geometry_restores_old_visible_marker_signal(self):
        for label in (PICTURE_LABEL, BUTTON_LABEL):
            with self.subTest(label=label):
                ENV.infolabels[PICTURE_LABEL] = json.dumps(picture())
                ENV.infolabels[BUTTON_LABEL] = json.dumps(button())
                ENV.infolabels[label] = ''
                d = RecordingDialog()
                d.player.position = 1493
                d.tick()
                self.assertTrue(d.getProperty('show.markerSkip'))
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
                d.displayMarkers(cancelTimer=True)
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_outside_marker_signal_clears_on_timeout_and_disappearance(self):
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        for disappear in (False, True):
            with self.subTest(disappear=disappear):
                d = RecordingDialog()
                d.autoSkipCredits = False
                d.player.position = 1493
                d.tick()
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
                if disappear:
                    d.player.position = 1400
                else:
                    d._creditsSkipShownStarted = 0
                d.tick()
                self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_paused_tick_refreshes_geometry_without_changing_marker_countdown(self):
        self.d.player.position = 1493
        self.d.tick()
        countdown = self.d._markers[0]['countdown']
        self.d.player.playState = self.d.player.STATE_PAUSED
        self.d.pausedAt = 0
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button())
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        ENV.infolabels[PICTURE_LABEL] = ''
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        self.assertEqual(self.d._markers[0]['countdown'], countdown)
        self.assertEqual(self.d.seeks, [])

    def test_hiding_full_osd_keeps_protection_for_an_outside_marker(self):
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        self.d.player.position = 1493
        self.d.tick()
        self.d.showOSD(focusButton=False)
        self.d.hideOSD()
        self.assertTrue(self.d.getProperty('show.markerSkip'))
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')

    def test_closing_fences_late_marker_signal_refresh(self):
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        self.d.player.position = 1493
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        self.d.hideOSD(closing=True)
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        seekdialog.util.setGlobalProperty('osd_active', '1')  # a new playback owns it now
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')

    def test_direct_close_clears_and_fences_signal(self):
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        self.d.player.position = 1493
        self.d.tick()
        with patch.object(self.d, 'killTimeKeeper'), \
                patch.object(seekdialog.kodigui.BaseDialog, 'doClose'):
            self.d.doClose()
        self.assertTrue(self.d._closing)
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_closing_during_snapshot_read_does_not_reassert_signal(self):
        self.d.setProperty('show.markerSkip', '1')

        def close_during_read(window_id, control_id):
            self.d.hideOSD(closing=True)
            return True

        with patch.object(seekdialog, 'markerNeedsOSD', side_effect=close_during_read):
            self.d._updateOSDSignal()
        self.assertTrue(self.d._closing)
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_osd_opening_during_snapshot_read_keeps_full_osd_signal(self):
        self.d.setProperty('show.markerSkip', '1')

        def open_during_read(window_id, control_id):
            self.d.showOSD(focusButton=False)
            return False

        with patch.object(seekdialog, 'markerNeedsOSD', side_effect=open_during_read):
            self.d._updateOSDSignal()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')

    def test_marker_hidden_during_snapshot_read_does_not_reassert_signal(self):
        self.d.setProperty('show.markerSkip', '1')

        def hide_during_read(window_id, control_id):
            self.d.setProperty('show.markerSkip', '')
            return True

        with patch.object(seekdialog, 'markerNeedsOSD', side_effect=hide_during_read):
            self.d._updateOSDSignal()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_hidden_parent_and_marker_reset_clear_marker_owned_signal(self):
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button(bottom=960))
        self.d.player.position = 1493
        self.d.tick()
        self.d.setProperty('initialized', '')
        self.d._updateOSDSignal()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        self.d.setProperty('initialized', '1')
        self.d._updateOSDSignal()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        self.d.resetMarkerStates()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')

    def test_metadata_only_marker_queries_do_not_write_osd_signal(self):
        with patch.object(seekdialog.util, 'setGlobalProperty') as write:
            self.d.displayMarkers(setMarkersSkipped=True, offset=1)
            self.d._markers = []
            self.d.displayMarkers(onlyReturnIntroMD=True, offset=1000)
            # An early intro query returns before display/visibility handling.
            marker = seekdialog.MARKERS['intro'].copy()
            marker.update(marker_type='intro', marker=seekdialog.Marker({
                'startTimeOffset': 1000, 'endTimeOffset': 5000}))
            self.d._markers = [marker]
            self.d.autoSkipIntro = True
            self.d.offset = 1000
            self.d.displayMarkers(onlyReturnIntroMD=True, offset=1000)
        write.assert_not_called()

    def test_back_hides_marker_and_clears_its_fallback_signal(self):
        class Action(object):
            def getId(self):
                return seekdialog.xbmcgui.ACTION_NAV_BACK

            def __eq__(self, other):
                return self.getId() == other

        ENV.infolabels[PICTURE_LABEL] = ''
        self.d.autoSkipCredits = False
        self.d.player.position = 1493
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        self.d._lastAction = None
        self.d._ignoreInput = self.d._playerNativePPIActive = False
        with patch.object(self.d, 'resetTimeout'), \
                patch.object(self.d, 'getFocusId', return_value=self.d.SKIP_MARKER_BUTTON_ID), \
                patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
            self.d.onAction(Action())
        self.assertFalse(self.d.getProperty('show.markerSkip'))
        self.assertTrue(self.d.getProperty('show.markerSkip_OSDOnly'))
        self.assertTrue(self.d._currentMarker['hidden'])
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
        self.assertEqual(self.d.seeks, [])

    def test_auto_skip_clears_marker_signal_before_seeking(self):
        ENV.infolabels[PICTURE_LABEL] = ''
        self.d.player.position = 1493
        self.d.tick()
        self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '1')
        self.d._currentMarker['countdown'] = 0
        self.d._currentMarker['marker'].final = False

        def seek(target):
            self.assertEqual(seekdialog.util.getGlobalProperty('osd_active'), '')
            self.assertEqual(target, 1600000 + seekdialog.MARKER_END_JUMP_OFF)

        with patch.object(self.d, 'doSeek', side_effect=seek) as call:
            self.assertTrue(self.d.displayMarkers())
        call.assert_called_once()
        self.assertFalse(self.d.getProperty('show.markerSkip'))
        self.assertIsNone(self.d._currentMarker['countdown'])

    def _intro_dialog(self):
        d = RecordingDialog()
        m = seekdialog.MARKERS['intro'].copy()
        m.update(marker_type='intro', marker=seekdialog.Marker({
            'startTimeOffset': 60000, 'endTimeOffset': 90000, 'final': False}))
        d._markers = [m]
        d.autoSkipIntro = True
        d._introSkipShownStarted = None
        d.skipIntroButtonTimeout = 100
        d.player.position = 60.0
        d._lastAction = None
        d._ignoreInput = d._playerNativePPIActive = d._playerDebugActive = False
        d.waitingForBuffer = False
        d._osdHideAnimationTimeout = 0
        return d

    def _action(self, action_id):
        class Action(object):
            def getId(self):
                return action_id

            def getButtonCode(self):
                return 0

            def __eq__(self, other):
                return self.getId() == other

        return Action()

    def _back_action(self):
        return self._action(seekdialog.xbmcgui.ACTION_NAV_BACK)

    def test_entering_intro_after_deadline_seeks_once(self):
        for offset in (0, -1):
            with self.subTest(offset=offset), patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', offset):
                d = self._intro_dialog()
                d.player.position = 65.0
                for _ in range(3):
                    d.tick()
                self.assertEqual(len(d.seeks), 1)
                self.assertFalse(d.countingDownMarker)

    def test_back_on_focused_skip_button_cancels_countdown_and_does_not_skip(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 3), \
                patch.object(seekdialog.util.addonSettings, 'skipMarkerTimerCancel', True):
            d.tick()  # countdown -> 3
            d.tick()  # countdown -> 2
            self.assertEqual(d.getProperty('skipMarkerName'), 'Skipping intro (2)')
            with patch.object(d, 'resetTimeout'), \
                    patch.object(d, 'getFocusId', return_value=d.SKIP_MARKER_BUTTON_ID), \
                    patch.object(d, 'setFocusId') as set_focus, \
                    patch.object(d, 'stop') as stop, \
                    patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                    patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
                d.onAction(self._back_action())
            self.assertTrue(d._markers[0]['markerAutoSkipped'])
            self.assertFalse(d.countingDownMarker)
            self.assertFalse(d.getProperty('show.markerSkip'))
            set_focus.assert_called_with(d.NO_OSD_BUTTON_ID)
            stop.assert_not_called()
            # Subsequent ticks must not silently count down and skip.
            for pos in (61.0, 62.0, 63.0, 64.0):
                d.player.position = pos
                d.tick()
            self.assertEqual(d.seeks, [])

    def test_back_on_focused_skip_button_with_cancel_disabled_does_not_hide_countdown(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 3), \
                patch.object(seekdialog.util.addonSettings, 'skipMarkerTimerCancel', False):
            d.tick()  # countdown -> 3
            with patch.object(d, 'resetTimeout'), \
                    patch.object(d, 'getFocusId', return_value=d.SKIP_MARKER_BUTTON_ID), \
                    patch.object(d, 'sendTimeline'), \
                    patch.object(d, 'stop') as stop, \
                    patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                    patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
                d.onAction(self._back_action())
            stop.assert_called_once()
            self.assertFalse(d._markers[0]['hidden'])

    def test_hide_osd_does_not_focus_skip_button_during_countdown(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 3):
            d.tick()
            self.assertTrue(d.countingDownMarker)
            focused = []
            with patch.object(d, 'setFocusId', side_effect=focused.append):
                d.hideOSD()
            self.assertEqual(focused, [d.NO_OSD_BUTTON_ID])

        # Manual (non-auto-skip) marker still receives focus when OSD hides.
        d2 = self._intro_dialog()
        d2.autoSkipIntro = False
        d2.tick()
        focused2 = []
        with patch.object(d2, 'setFocusId', side_effect=focused2.append):
            d2.hideOSD()
        self.assertEqual(focused2, [d2.NO_OSD_BUTTON_ID, d2.SKIP_MARKER_BUTTON_ID])

    def test_back_cancels_countdown_during_final_zero_second(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 2), \
                patch.object(seekdialog.util.addonSettings, 'skipMarkerTimerCancel', True):
            d.tick()  # countdown -> 2
            d.tick()  # countdown -> 1
            d.tick()  # countdown -> 0 ("  Skipping intro   ")
            self.assertEqual(d._currentMarker['countdown'], 0)
            self.assertTrue(d.countingDownMarker)
            with patch.object(d, 'resetTimeout'), \
                    patch.object(d, 'getFocusId', return_value=d.NO_OSD_BUTTON_ID), \
                    patch.object(d, 'stop') as stop, \
                    patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                    patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
                d.onAction(self._back_action())
            stop.assert_not_called()
            self.assertTrue(d._markers[0]['markerAutoSkipped'])
            d.player.position = 63.0
            d.tick()
            self.assertEqual(d.seeks, [])

    def _intro_and_credits_dialog(self):
        d = self._intro_dialog()
        credits = seekdialog.MARKERS['credits'].copy()
        credits.update(marker_type='credits', marker=seekdialog.Marker({
            'startTimeOffset': 1495040, 'endTimeOffset': 1600000, 'final': False}))
        d._markers.append(credits)
        d.handler.playlist = SimpleNamespace(hasNext=lambda: True)
        return d

    def test_back_cancels_the_countdown_on_show_not_the_playheads_marker(self):
        # the timeline previews the credits' countdown while the playhead is in the intro, or in no marker
        for position in (61.0, 30.0):
            with self.subTest(position=position), \
                    patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 3):
                d = self._intro_and_credits_dialog()
                intro, credits = d._markers
                d.player.position = position
                d.offset = int(position * 1000)
                d._seeking = True
                d.displayMarkers(offset=1496000)
                self.assertIs(d._currentMarker, credits)
                self.assertTrue(d.countingDownMarker)
                d.displayMarkers(cancelTimer=True)
                self.assertFalse(d.countingDownMarker)
                self.assertTrue(credits['markerAutoSkipped'])
                self.assertTrue(credits['hidden'])
                self.assertFalse(intro['markerAutoSkipped'])
                self.assertFalse(intro['hidden'])

    def test_marker_state_is_read_under_the_marker_lock(self):
        d = self._intro_dialog()
        held = []

        class Lock(object):
            depth = 0

            def __enter__(self):
                Lock.depth += 1

            def __exit__(self, *args):
                Lock.depth -= 1

        class Player(object):
            STATE_PLAYING, STATE_PAUSED, STATE_STOPPED = 'playing', 'paused', 'stopped'
            isExternal = False
            playerObject = SimpleNamespace(startOffset=0)
            position = 61.0

            def getTime(self):
                return self.position

            @property
            def playState(self):
                held.append(('playState', Lock.depth > 0))
                return 'playing'

        d._markerLock = Lock()
        d.handler.player = Player()
        d.osdVisible = lambda: held.append(('osd', Lock.depth > 0)) or False
        d.displayMarkers()
        self.assertTrue(held)
        self.assertTrue(all(inside for _, inside in held), held)

    def test_leaving_a_counting_marker_clears_the_countdown_look(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 3):
            d.tick()
            self.assertEqual(d.getProperty('marker.countdown'), '1')
            d.player.position = 95.0
            d.tick()
        self.assertEqual(d.getProperty('marker.countdown'), '')

    def test_the_start_query_ignores_a_marker_that_isnt_an_early_intro(self):
        # a late resume into the credits: seekOnStart's question (player.py) mustn't run the marker logic
        d = self._intro_and_credits_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 0):
            self.assertFalse(d.displayMarkers(onlyReturnIntroMD=True, offset=1500000))
        self.assertEqual(d.seeks, [])
        self.assertIsNone(d._currentMarker)
        self.assertEqual(d.getProperty('show.markerSkip'), '')

    def test_a_marker_due_on_entry_skips_on_its_first_tick(self):
        d = self._intro_dialog()
        d.player.position = 65.0
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 0):
            d.tick()
        self.assertEqual(len(d.seeks), 1)

    def test_concurrent_cancel_and_tick_are_serialized(self):
        import threading
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 2):
            d.tick()  # countdown -> 2
            d.tick()  # countdown -> 1
            d.tick()  # countdown -> 0
            entered = threading.Event()
            release = threading.Event()
            cancel_done = threading.Event()
            orig_get = d.getCurrentMarkerDef

            def slow_get(offset=None):
                entered.set()
                release.wait(timeout=2)
                return orig_get(offset=offset)

            d.getCurrentMarkerDef = slow_get

            def run_tick():
                d.displayMarkers()

            def run_cancel():
                d.displayMarkers(cancelTimer=True)
                cancel_done.set()

            tick_thread = threading.Thread(target=run_tick)
            cancel_thread = threading.Thread(target=run_cancel)
            tick_thread.start()
            try:
                self.assertTrue(entered.wait(timeout=2))
                d.getCurrentMarkerDef = orig_get

                cancel_thread.start()
                # Cancel must wait until the in-flight displayMarkers() releases the lock.
                self.assertFalse(cancel_done.wait(timeout=0.05), 'cancel ran concurrently inside displayMarkers')
            finally:
                release.set()
                tick_thread.join(timeout=2)
                if cancel_thread.is_alive():
                    cancel_thread.join(timeout=2)
            self.assertTrue(cancel_done.is_set())
            self.assertEqual(len(d.seeks), 1)

    def test_select_skip_button_when_current_marker_cleared_is_safe(self):
        d = self._intro_dialog()
        d._currentMarker = None
        select_action = self._action(seekdialog.xbmcgui.ACTION_SELECT_ITEM)
        with patch.object(d, 'resetTimeout'), \
                patch.object(d, 'getFocusId', return_value=d.SKIP_MARKER_BUTTON_ID), \
                patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
            d.onAction(select_action)
        self.assertEqual(d.seeks, [])

    def test_paused_classic_dialog_does_not_autoskip_at_zero_countdown(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 2):
            d.tick()  # countdown -> 2
            d.tick()  # countdown -> 1
            d.tick()  # countdown -> 0
            self.assertEqual(d._currentMarker['countdown'], 0)
            d.player.playState = d.player.STATE_PAUSED
            d.displayMarkers()
            self.assertEqual(d.seeks, [])
            self.assertFalse(d._markers[0]['markerAutoSkipped'])

    def test_seeking_classic_dialog_holds_countdown_and_does_not_autoskip(self):
        d = self._intro_dialog()
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 2):
            d.tick()  # countdown -> 2
            d._seeking = True
            d.displayMarkers()
            d.displayMarkers()
            self.assertEqual(d._currentMarker['countdown'], 2)
            d._seeking = False
            d.tick()  # countdown -> 1
            d.tick()  # countdown -> 0
            d._seeking = True
            d.displayMarkers()
            self.assertEqual(d.seeks, [])
            self.assertFalse(d._markers[0]['markerAutoSkipped'])

    def test_seeking_classic_dialog_does_not_focus_skip_button(self):
        focused = {}
        for seeking in (False, True):
            d = self._intro_dialog()
            d.autoSkipIntro = False
            d.offset = 60000
            d._seeking = seeking
            with patch.object(d, 'setFocusId') as set_focus:
                d.displayMarkers()
            self.assertEqual(d.getProperty('show.markerSkip'), '1')
            focused[seeking] = [call.args for call in set_focus.call_args_list]
        self.assertEqual(focused, {False: [(d.SKIP_MARKER_BUTTON_ID,)], True: []})

    def test_first_marker_lock_requests_from_two_threads_share_one_lock(self):
        import threading
        d = seekdialog.SeekDialog.__new__(seekdialog.SeekDialog)
        both_inside = threading.Barrier(2)
        real_rlock = threading.RLock

        def slow_rlock():
            try:
                both_inside.wait(timeout=0.5)
            except threading.BrokenBarrierError:
                pass
            return real_rlock()

        locks = []
        threads = [threading.Thread(target=lambda: locks.append(d._getMarkerLock())) for _ in range(2)]
        with patch.object(seekdialog.threading, 'RLock', side_effect=slow_rlock):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=2)
        self.assertEqual(len(locks), 2)
        self.assertIs(locks[0], locks[1])

    def test_select_final_marker_during_countdown_clears_countdown_state(self):
        d = self._intro_dialog()
        d._markers[0]['marker'].final = True
        with patch.object(seekdialog.util.addonSettings, 'autoSkipOffset', 2):
            d.tick()
            self.assertTrue(d.countingDownMarker)
            select_action = self._action(seekdialog.xbmcgui.ACTION_SELECT_ITEM)
            with patch.object(d, 'resetTimeout'), \
                    patch.object(d, 'getFocusId', return_value=d.SKIP_MARKER_BUTTON_ID), \
                    patch.object(d, 'handleFinalMarker', return_value=True) as handle_final, \
                    patch.object(seekdialog.util.MONITOR, 'tv_standby', False), \
                    patch.object(seekdialog.util, 'ERROR', side_effect=AssertionError('action failed')):
                d.onAction(select_action)
            handle_final.assert_called_once()
            self.assertFalse(d.countingDownMarker)
            self.assertTrue(d._markers[0]['markerAutoSkipped'])
