"""
The PM4K OSD's wait for the buffer (seekdialog.py, SeekDialog.waitForBuffer()) works as Modern (2027)'s does
(tests/test_modern2027_osd_buffer.py, whose cases are run again here on a SeekDialog) except that a wait that fails
is not caught: it ends the call with the error, and playback stays paused.
"""

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import seekdialog  # noqa: E402

from . import test_modern2027_osd_buffer as modern  # noqa: E402
from .modern2027_osd_fixture import WINDOW_ID, Player, handler  # noqa: E402


class PlainOsdMixin:
    def osd(self, duration=1_600_000, playlist=None, **player):
        self.player = Player(**player)
        self.handler = handler(self.player, duration, playlist)
        dialog = seekdialog.SeekDialog.create(show=False, handler=self.handler)
        dialog._winID = WINDOW_ID
        self.addCleanup(dialog.doClose, delete=True)
        return dialog


class WaitTest(PlainOsdMixin, modern.WaitTest):
    def test_a_failed_wait_still_plays_on(self):
        def unreadable(ms):
            ENV.infolabels[modern.CACHE] = ''

        self.patch(seekdialog.xbmc, 'sleep', unreadable)

        with self.assertRaises(ValueError):
            self.dialog.waitForBuffer()

        self.assertEqual(self.player.told, ['pause'])


class TooSmallToSeeTest(PlainOsdMixin, modern.TooSmallToSeeTest):
    def test_a_failed_wait_still_plays_on(self):
        util.MONITOR.waitForAbort.side_effect = RuntimeError('aborted')

        with self.assertRaises(RuntimeError):
            self.dialog.waitForBuffer()

        self.assertEqual(self.player.told, ['pause'])
