"""
Waiting for the buffer on a slow connection (lib/windows/seekdialog_modern2027.py, waitForBuffer()): playback pauses until
Kodi's cache holds a full buffer (about 30% of Kodi's cache setting), or a tenth of a small file, showing how full in
a busy dialog that can be closed, then plays on; too long a wait or a closed dialog stops playback. A buffer too small
for Kodi's whole percentages to show is waited out for a set time instead.
"""

from kodienv import ENV

ENV.abort_requested = True
import lib.cache  # noqa: E402
from lib import util  # noqa: E402
from lib.windows import seekdialog_modern2027  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import PAUSED, PLAYING, OsdTestMixin  # noqa: E402

MB = 1024 * 1024
CACHE, PROGRESS = 'Player.ProgressCache', 'Player.Progress'


class Busy:
    """The busy dialog a buffer wait shows: what it said; closeOn closes it (Back) at that message."""

    shown = []
    closeOn = None

    def __init__(self):
        self.messages = []
        self.shouldClose = False
        Busy.shown.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def setMessage(self, message):
        self.messages.append(message)
        if Busy.closeOn == len(self.messages):
            self.shouldClose = True


class BufferTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        Busy.shown, Busy.closeOn = [], None
        self.patch(seekdialog_modern2027.busy, 'BusyClosableMsgContext', Busy)
        self.patch(lib.cache.kcm, 'memorySize', 20)  # MB
        self.patch(util.addonSettings, 'bufferWaitMax', 2)  # seconds
        self.patch(util.addonSettings, 'bufferInsufficientWait', 3)
        self.patch(seekdialog_modern2027.xbmc, 'sleep', self.sleep)
        self.filling = 1
        self.buffered(1)

    def buffered(self, percent, progress=40):
        """Kodi's cache holds percent of the file beyond where playback is."""
        ENV.infolabels[PROGRESS] = str(progress)
        ENV.infolabels[CACHE] = str(progress + percent)

    def sleep(self, ms):
        """A 200ms check of the wait: the cache fills by self.filling percent."""
        ENV.infolabels[CACHE] = str(int(ENV.infolabels[CACHE]) + self.filling)

    def messages(self):
        return [message for busy in Busy.shown for message in busy.messages]


class WaitTest(BufferTestCase):
    def setUp(self):
        super().setUp()
        self.dialog = self.osd(size=200 * MB)  # a full 20 MB buffer is 3.6% of it

    def test_playback_pauses_until_a_full_buffer(self):
        self.buffered(3)

        self.assertTrue(self.dialog.waitForBuffer())

        self.assertEqual(self.player.told, ['pause', 'pause'])
        self.assertEqual(self.player.playState, PLAYING)
        self.assertEqual(len(self.messages()), 1)
        self.assertEqual(self.dialog.getProperty('show.OSD'), '1')
        self.assertFalse(self.dialog.waitingForBuffer)

    def test_a_small_file_needs_a_tenth_of_it(self):
        dialog = self.osd(size=50 * MB)
        self.filling = 3

        dialog.waitForBuffer()

        self.assertEqual(self.messages(), ['Buffer: 10 %', 'Buffer: 40 %', 'Buffer: 70 %'])

    def test_a_full_buffer_isnt_waited_for(self):
        self.buffered(4)

        self.dialog.waitForBuffer()

        self.assertEqual((self.player.told, Busy.shown), ([], []))

    def test_paused_it_stays_paused(self):
        self.player.playState = PAUSED
        self.filling = 3

        self.dialog.waitForBuffer()

        self.assertEqual((self.player.told, self.player.playState), ([], PAUSED))

    def test_too_long_a_wait_stops_playback(self):
        self.filling = 0

        self.assertTrue(self.dialog.waitForBuffer())

        self.assertTrue(ENV.builtin_called('buffer in time (2s)'))
        self.assertEqual(self.player.told, ['pause', 'stop'])
        self.assertTrue(self.handler.stoppedManually)

    def test_closing_the_busy_dialog_stops_playback(self):
        self.filling = 0
        Busy.closeOn = 2

        self.dialog.waitForBuffer()

        self.assertEqual(len(self.messages()), 2)
        self.assertEqual(self.player.told, ['pause', 'stop'])
        self.assertFalse(ENV.builtin_called('buffer in time'))

    def test_a_failed_wait_still_plays_on(self):
        def unreadable(ms):
            ENV.infolabels[CACHE] = ''

        self.patch(seekdialog_modern2027.xbmc, 'sleep', unreadable)

        self.assertTrue(self.dialog.waitForBuffer())

        self.assertEqual(self.player.told, ['pause', 'pause'])
        self.assertTrue(ENV.logged('waiting for the buffer failed'))


class TooSmallToSeeTest(BufferTestCase):
    def setUp(self):
        super().setUp()
        self.dialog = self.osd()  # 4 GB: a 20 MB buffer is under 1% of it, below Kodi's whole percentages

    def test_waited_out_for_a_set_time(self):
        self.assertTrue(self.dialog.waitForBuffer())

        util.MONITOR.waitForAbort.assert_called_once_with(3)
        self.assertEqual((self.player.told, self.messages()), (['pause', 'pause'], ['Buffering']))
        self.assertFalse(self.dialog.waitingForBuffer)

    def test_a_failed_wait_still_plays_on(self):
        util.MONITOR.waitForAbort.side_effect = RuntimeError('aborted')

        self.assertTrue(self.dialog.waitForBuffer())

        self.assertEqual(self.player.told, ['pause', 'pause'])
        self.assertTrue(ENV.logged('waiting failed'))

    def test_paused_it_stays_paused(self):
        self.player.playState = PAUSED

        self.dialog.waitForBuffer()

        self.assertEqual(self.player.told, [])
