"""
Scanning the timeline in the Modern (2027) theme's OSD (lib/windows/seekdialog_modern2027.py, scanAction(); Plex Uno's
docs/hold-to-fast-forward.md): a remote's fast-forward or rewind, or holding left/right on the timeline with "hold to
scan" on, pauses the video and moves the seek point on its own; taps step its speed along -16x..0x..16x; OK or
Play/Pause seek to where it's got to, Back drops it and plays on, and so does Stop, as it does during any seek - a
second Stop stops. The scan's own thread is run a tick at a time by hand.
"""

import threading
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402

from lib.windows import seek_scan, seekdialog_modern2027  # noqa: E402

from .test_modern2027_osd_keys import BACK, DOWN, LEFT, OK, RIGHT, STOP, UP, KeyTestCase  # noqa: E402
from .modern2027_osd_fixture import PAUSED, PLAYING  # noqa: E402

FF, RW = xbmcgui.ACTION_PLAYER_FORWARD, xbmcgui.ACTION_PLAYER_REWIND
TRICK_PLAY = 'Player.Forwarding | Player.Rewinding'


class Thread:
    """A thread the OSD starts, left for the test to run."""

    def __init__(self, target, args=(), name=None, **kwargs):
        self.target, self.args, self.name = target, args, name
        self.started = False

    def start(self):
        self.started = True

    def is_alive(self):
        return False


class ScanTestCase(KeyTestCase):
    def setUp(self):
        super().setUp()
        self.threads = []

        def thread(*args, **kwargs):
            self.threads.append(Thread(*args, **kwargs))
            return self.threads[-1]

        self.patch(seekdialog_modern2027, 'threading', SimpleNamespace(Thread=thread, Lock=threading.Lock))
        self.now = self.clock(1000.0)
        ENV.cond_visibility[TRICK_PLAY] = False

    def at(self, seconds, action_id):
        self.now.now = 1000.0 + seconds
        self.press(action_id)

    def scanning(self):
        dialog = self.dialog
        return dialog.getProperty('scan.active'), dialog.getProperty('scan.label'), dialog.getProperty('scan.direction')

    def tick(self, seconds):
        """The scan's thread, once round its loop seconds later."""
        (scan_thread,) = [t for t in self.threads if t.name == 'SeekDialog.scan']
        self.now.now += seconds
        with mock.patch.object(seekdialog_modern2027.util.MONITOR, 'waitForAbort', side_effect=[False, True]):
            scan_thread.target(*scan_thread.args)


class MediaKeysTest(ScanTestCase):
    def test_fast_forward_starts_a_scan_from_where_playback_is(self):
        self.press(FF)

        self.assertEqual(self.scanning(), ('1', '2x', 'forward'))
        self.assertEqual(self.dialog.selectedOffset, 100_000)
        self.assertEqual((self.player.told, self.osd_shown(), self.passedOn), (['pause'], True, []))
        self.dialog.setFocusId.assert_called_with(self.dialog.MAIN_BUTTON_ID)
        self.assertTrue(all(t.started for t in self.threads))

    def test_a_scan_pauses_a_playing_video_and_leaves_a_paused_one(self):
        for state, told in ((PLAYING, ['pause']), (PAUSED, [])):
            with self.subTest(state=state):
                self.dialog.resetSeeking()
                self.player.playState, self.player.told = state, []

                self.dialog.startScan(seek_scan.FORWARD)

                self.assertEqual((self.player.told, self.scanning()[0]), (told, '1'))

    def test_rewind_scans_back(self):
        self.press(RW)

        self.assertEqual(self.scanning(), ('1', '2x', 'back'))

    def test_it_moves_on_its_own(self):
        self.press(FF)

        self.tick(1.0)

        self.assertEqual(self.dialog.selectedOffset, 160_000)
        self.assertEqual(self.dialog.getProperty('scan.label'), '2x')

    def test_taps_step_its_speed(self):
        self.press(FF)
        labels = []
        for second, key in ((1, FF), (2, RW), (3, RW), (4, RW)):
            self.at(second, key)
            labels.append(self.scanning()[1:])

        self.assertEqual(labels, [('4x', 'forward'), ('2x', 'forward'), ('0x', ''), ('2x', 'back')])
        # 1s at 2x, 1s at 4x, 1s at 2x, then stopped
        self.assertEqual(self.dialog.selectedOffset, 100_000 + 60_000 + 120_000 + 60_000)

    def test_a_video_kodi_is_fast_forwarding_is_slowed_then_paused(self):
        ENV.cond_visibility[TRICK_PLAY] = True

        self.press(FF)

        self.assertEqual(ENV.builtins.count('PlayerControl(Play)'), 2)
        self.assertEqual((self.dialog._seekPaused, self.player.told), ('trickplay', []))

    def test_no_scan_where_there_cant_be_one(self):
        cases = [
            ('waiting for the resume seek', 'handler', 'waitingForSOS', True),
            ('playing in another player', 'player', 'isExternal', True),
            ('a seek being applied', 'dialog', '_applyingSeek', True),
        ]
        for label, owner, name, value in cases:
            with self.subTest(label), mock.patch.object(getattr(self, owner), name, value):
                self.press(FF)

                self.assertEqual(self.scanning(), ('', '', ''))
                self.assertEqual(self.threads, [])


class EndingTest(ScanTestCase):
    def setUp(self):
        super().setUp()
        self.press(FF)
        self.tick(1.0)

    def test_ok_seeks_to_where_it_got(self):
        self.press(OK)

        self.assertEqual(self.seeks(), [160_000])
        self.assertEqual((self.scanning(), self.osd_shown()), (('', '', ''), False))

    def test_ok_on_the_timeline_leaves_the_seek_to_its_click(self):
        self.focus = self.dialog.MAIN_BUTTON_ID

        self.press(OK)
        self.assertEqual((self.scanning(), self.seeks()), (('', '', ''), []))
        self.dialog.onClick(self.dialog.MAIN_BUTTON_ID)

        self.assertEqual(self.seeks(), [160_000])

    def test_play_pause_seeks_and_plays(self):
        self.press(xbmcgui.ACTION_PLAYER_PLAYPAUSE)

        self.assertEqual((self.seeks(), self.handler.unPauseAfterSeek), ([160_000], True))

    def test_back_drops_it_and_plays_on(self):
        self.press(BACK)

        self.assertEqual((self.seeks(), self.dialog.selectedOffset, self.scanning()), ([], None, ('', '', '')))
        self.assertEqual(self.player.told, ['pause', 'play'])
        self.assertTrue(self.osd_shown())

    def test_stop_drops_it_as_it_does_any_seek_then_stops(self):
        self.press(STOP)
        self.assertEqual((self.scanning(), self.seeks(), self.player.told), (('', '', ''), [], ['pause', 'play']))
        self.assertFalse(self.stopped())

        self.press(STOP)

        self.assertTrue(self.stopped())

    def test_up_and_down_keep_the_timeline(self):
        for key in (UP, DOWN):
            with self.subTest(key=key):
                self.dialog.setFocusId.reset_mock()

                self.press(key)

                self.dialog.setFocusId.assert_called_once_with(self.dialog.MAIN_BUTTON_ID)
                self.assertEqual(self.scanning()[0], '1')

    def test_a_new_scan_ends_the_old_ones_thread(self):
        first = self.threads[0]
        self.dialog._endScan()
        self.press(FF)
        self.now.now += 1.0

        with mock.patch.object(seekdialog_modern2027.util.MONITOR, 'waitForAbort', side_effect=[False, True]):
            first.target(*first.args)

        self.assertEqual(self.dialog.selectedOffset, 160_000)


class HoldTest(ScanTestCase):
    """With "hold to scan" on: a held left/right's fast repeats are a hold; its press and first repeat skip."""

    def setUp(self):
        super().setUp()
        self.dialog.holdToScan = True
        self.dialog.showOSD()
        self.showing(True)
        self.focus = self.dialog.MAIN_BUTTON_ID

    def hold(self, key, *times):
        for second in times:
            self.at(second, key)

    def test_holding_right_scans_forward(self):
        self.dialog.onClick(self.focus)
        # the press, its first repeat after the repeat delay, then repeats 50ms apart
        self.hold(RIGHT, 0, 0.5, 0.55, 0.6)
        skipped_to = self.dialog.selectedOffset
        self.assertEqual(self.scanning()[0], '')

        self.at(0.65, RIGHT)

        self.assertEqual(self.scanning(), ('1', '2x', 'forward'))
        self.assertEqual(self.dialog.selectedOffset, skipped_to)

    def test_the_held_keys_repeats_do_nothing_then(self):
        self.dialog.onClick(self.focus)
        self.hold(RIGHT, 0, 0.5, 0.55, 0.6, 0.65)

        self.hold(RIGHT, 0.7, 0.75)

        self.assertEqual(self.scanning()[1], '2x')

    def test_taps_are_skips(self):
        self.dialog.onClick(self.focus)
        self.hold(LEFT, 0, 0.5, 1.0, 1.5)

        self.assertEqual(self.scanning()[0], '')
        self.assertEqual(self.dialog.selectedOffset, 100_000 - 4 * 10_000)

    def test_a_timeline_steps_auto_seek_waits_for_the_hold(self):
        self.dialog.onClick(self.focus)
        # a short auto-seek delay: the press's step isn't applied before its repeats can show it's a hold
        self.dialog.useAutoSeek, self.dialog._autoSeekDelay = True, 0.3

        self.at(0, RIGHT)
        first = self.dialog.autoSeekTimeout - self.now.now
        self.at(0.9, RIGHT)

        self.assertEqual([round(first, 3), round(self.dialog.autoSeekTimeout - self.now.now, 3)], [1.0, 0.5])

    def test_arriving_on_timeline_from_button_does_not_skip_or_seed_hold(self):
        self.dialog.onFocus(self.dialog.PLAY_PAUSE_BUTTON_ID)
        self.dialog.onFocus(self.dialog.MAIN_BUTTON_ID)
        self.focus = self.dialog.MAIN_BUTTON_ID

        # Arrival press is absorbed; no seek or scan yet
        self.at(0, RIGHT)
        self.assertIsNone(self.dialog.selectedOffset)
        self.assertEqual(self.scanning()[0], '')

        # Repeats before OK cannot start a seek or scan, even if focus hasn't moved yet.
        self.hold(RIGHT, 0.01, 0.02, 0.03, 0.04)
        self.assertIsNone(self.dialog.selectedOffset)
        self.assertEqual(self.scanning()[0], '')
        self.dialog.onClick(self.focus)
        self.at(0.05, RIGHT)
        self.assertEqual(self.dialog.selectedOffset, 110_000)
        self.assertEqual(self.scanning()[0], '')

    def test_off_the_timeline_no_hold(self):
        self.focus = self.dialog.SETTINGS_BUTTON_ID

        self.hold(RIGHT, 0, 0.05, 0.1, 0.15, 0.2)

        self.assertEqual(self.scanning()[0], '')

    def test_off_no_hold(self):
        self.dialog.onClick(self.focus)
        self.dialog.holdToScan = False

        self.hold(RIGHT, 0, 0.05, 0.1, 0.15, 0.2)

        self.assertEqual(self.scanning()[0], '')
