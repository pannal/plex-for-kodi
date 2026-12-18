import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from lib import panel_texture
from lib.windows import home
from .base import KodiTestCase


class SteppedPanelTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for target, name, value in ((panel_texture, '_RAM_DIR', str(self.root / 'absent')),
                                    (panel_texture.util, 'PROFILE', tmp.name)):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def texture(self, colour):
        path = self.root / str(colour)
        rows = [bytes([colour]) * (3 * panel_texture.GRID_WIDTH)] * panel_texture.GRID_HEIGHT
        path.write_bytes(panel_texture.png(rows))
        return str(path)

    def test_intermediate_colours_and_reused_textures(self):
        black, white = self.texture(0), self.texture(255)
        frames = list(panel_texture.fadeFrames(black, white))
        self.assertEqual(frames[-1], white)
        self.assertEqual([panel_texture._panelPixels(p)[0] for p in frames], [51, 102, 153, 204, 255])
        with mock.patch.object(panel_texture, 'png', side_effect=AssertionError('rewrote a cached frame')):
            self.assertEqual(list(panel_texture.fadeFrames(black, white)), frames)
        reversed_frames = list(panel_texture.fadeFrames(frames[1], black))
        self.assertEqual([panel_texture._panelPixels(p)[0] for p in reversed_frames], [82, 61, 41, 20, 0])

    def test_prefers_pm4k_ram_folder_with_profile_fallback(self):
        self.assertEqual(Path(panel_texture._stepFolder()), Path(panel_texture.folder()) / 'steps')
        ram = Path(panel_texture._RAM_DIR)
        ram.mkdir()
        self.assertEqual(Path(panel_texture._stepFolder()), ram / 'pm4k-panel-steps')

    def test_storage_stays_bounded_and_preserves_a_displayed_frame(self):
        black = self.texture(0)
        held = next(panel_texture.fadeFrames(black, self.texture(255)))
        window = mock.Mock()
        panel_texture.showing(window, held)
        for colour in range(60, 160, 3):
            list(panel_texture.fadeFrames(black, self.texture(colour)))
        self.assertTrue(os.path.isfile(held))
        self.assertLessEqual(len(list(Path(held).parent.iterdir())), 21)

    def test_unreadable_source_still_reaches_destination(self):
        white = self.texture(255)
        self.assertEqual(list(panel_texture.fadeFrames(str(self.root / 'missing'), white)), [white])

    def stepped(self, colour, mode):
        """A Home window on the stepped panel showing colour's small texture, about to step to white in this dither
        mode, and the textures it paints from then on."""
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._panelControlID = win.STEPPED_PANEL_CONTROL
        win._paintPanelTexture(self.texture(colour))
        win._panelColors = ('FFFFFFFF',) * 4
        timer = win._panelTimer = mock.Mock()
        timer.finished.wait.return_value = False
        painted = []
        paint = win._paintPanelTexture

        def record(path=None):
            painted.append(path)
            paint(path)

        win._paintPanelTexture = record
        for target, name, value in ((home.threading, 'current_thread', mock.Mock(return_value=timer)),
                                    (panel_texture, 'textureFor', mock.Mock(return_value=self.texture(255))),
                                    (panel_texture, 'mode', mock.Mock(return_value=mode))):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        return win, timer, painted

    def test_baked_dither_follows_the_steps(self):
        for mode in (panel_texture.CLASSIC, panel_texture.BAKE):
            win, _, painted = self.stepped(0, mode)
            self.assertEqual(win._paintRested(win._panelColors), mode == panel_texture.BAKE, mode)
            self.assertEqual([panel_texture._panelPixels(p)[0] for p in painted], [51, 102, 153, 204, 255], mode)

    def test_steps_start_from_the_colours_under_a_bake(self):
        win, _, painted = self.stepped(0, panel_texture.BAKE)
        bake = self.root / 'bake.bmp'
        bake.write_bytes(b'BM')  # what bake() makes: no PNG the steps could read
        win._bakeFadedIn(win._panelColors, str(bake))
        self.assertEqual(win._panelTexture, str(bake))
        del painted[:]
        self.assertTrue(win._paintRested(win._panelColors))
        self.assertEqual([panel_texture._panelPixels(p)[0] for p in painted], [51, 102, 153, 204, 255])

    def test_bake_shows_once_the_focus_rests_with_no_crossfade(self):
        win, timer, painted = self.stepped(0, panel_texture.BAKE)
        win._lastPanelChange = 0.0  # the focus moved just now
        timer.finished.wait.side_effect = lambda seconds: seconds > win.PANEL_FADE  # it moves again before it rests
        with mock.patch.object(home.time, 'monotonic', return_value=0.0):
            self.assertFalse(win._paintRested(win._panelColors))
        self.assertEqual(len(painted), panel_texture.FADE_STEPS)  # the steps still ran

        win._startPanelTimer = mock.Mock()
        win._fadeInBake(win._panelColors, 'baked.bmp', time.time())
        self.assertEqual(win._panelTexture, 'baked.bmp')  # at once: the stepped control has no fade to wait for
        self.assertFalse(win._startPanelTimer.called)

    def test_quick_reversal_keeps_small_texture_under_bake(self):
        win, _, painted = self.stepped(255, panel_texture.BAKE)
        bake = self.root / 'bake.bmp'
        bake.write_bytes(b'BM')
        win._bakeFadedIn(win._panelColors, str(bake))
        del painted[:]

        # Returning to the same colours before another fade starts leaves the shown bake in place.
        self.assertFalse(win._paintRested(win._panelColors))
        self.assertEqual(painted, [])
        # Even a repeated bake paint keeps the small PNG under it, so the next move still steps.
        win._bakeFadedIn(win._panelColors, str(bake))
        del painted[:]
        with mock.patch.object(panel_texture, 'textureFor', return_value=self.texture(0)):
            self.assertTrue(win._paintRested(win._panelColors))
        self.assertEqual([panel_texture._panelPixels(p)[0] for p in painted], [204, 153, 102, 51, 0])

    def test_stale_bake_timer_cannot_overwrite_a_newer_fade(self):
        win, _, painted = self.stepped(0, panel_texture.BAKE)
        before = win._panelTexture
        win._panelTimer = mock.Mock()  # another timer took over while bake() ran
        win._fadeInBake(win._panelColors, 'stale.bmp', time.time())
        self.assertEqual(win._panelTexture, before)
        self.assertEqual(painted, [])

    def test_home_can_change_focus_while_another_panel_bakes(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._panelControlID = win.STEPPED_PANEL_CONTROL
        win._heroTextures = object()
        win._paintPanelTexture(self.texture(0))
        win._panelColors = ('FF000000',) * 4
        first_step_ready = threading.Event()
        bake_started = threading.Event()
        release_bake = threading.Event()
        step_submitted = threading.Event()
        focus_changed = threading.Event()
        fade_frames = panel_texture.fadeFrames
        showing = panel_texture.showing

        def frames(source, target):
            for path in fade_frames(source, target):
                first_step_ready.set()
                bake_started.wait(5)
                yield path

        def pause_bake(_image):
            bake_started.set()
            release_bake.wait(5)
            raise OSError('Test stops the bake here')

        def show(window, path):
            step_submitted.set()
            showing(window, path)

        def move_focus():
            win._setPanelCorners(dict.fromkeys(win.PANEL_CORNERS, 'FF888888'))
            focus_changed.set()

        baker = threading.Thread(target=panel_texture.bake, args=(('FF111111',) * 4,))
        navigation = threading.Thread(target=move_focus)
        with (
            mock.patch.dict(sys.modules, {'PIL': SimpleNamespace(Image=object())}),
            mock.patch.object(panel_texture, 'mode', return_value=panel_texture.BAKE),
            mock.patch.object(panel_texture, 'fadeFrames', side_effect=frames),
            mock.patch.object(panel_texture, '_dither', side_effect=pause_bake),
            mock.patch.object(panel_texture, 'showing', side_effect=show),
        ):
            win._setPanelCorners(dict.fromkeys(win.PANEL_CORNERS, 'FFFFFFFF'))
            first_timer = win._panelTimer
            try:
                self.assertTrue(first_step_ready.wait(2))
                baker.start()
                self.assertTrue(step_submitted.wait(2))
                navigation.start()
                self.assertTrue(focus_changed.wait(1), 'Focus update waited for the unrelated bake')
            finally:
                release_bake.set()
                for worker in (baker, navigation):
                    if worker.ident is not None:
                        worker.join()
                win._panelTimer.cancel()
                win._panelTimer.join()
                first_timer.join()

    def test_replaced_timer_cannot_finish_an_old_fade(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._panelControlID = win.STEPPED_PANEL_CONTROL
        win._panelColors = ('FF000000',) * 4
        win._panelTexture = self.texture(0)
        timer = win._panelTimer = mock.Mock()
        submitted = []

        def paint(path):
            submitted.append(path)
            win._panelTexture = path
            # A reversal (even back to the same target) replaces the pending timer.
            win._panelTimer = mock.Mock()

        win._paintPanelTexture = paint
        timer.finished.wait.return_value = False
        with mock.patch.object(home.threading, 'current_thread', return_value=timer), \
                mock.patch.object(panel_texture, 'textureFor', return_value=self.texture(255)):
            self.assertFalse(win._paintRested(win._panelColors))
        self.assertEqual([panel_texture._panelPixels(p)[0] for p in submitted], [51])
