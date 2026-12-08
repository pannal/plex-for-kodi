import os
import tempfile
from pathlib import Path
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
