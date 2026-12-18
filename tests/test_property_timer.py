"""
kodigui.PropertyTimer sets a window property, then sets it back once its time runs out (the OSD hiding, say). Each
reset restarts the time: only the newest reset's wait may fire, the earlier ones stand down unfired. Closing it drops
the owning window's callback, which would keep a closed screen alive.
"""

import threading
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class PropertyTimerTest(KodiTestCase):
    def setUp(self):
        super(PropertyTimerTest, self).setUp()
        monitor = mock.Mock()
        monitor.abortRequested.return_value = False
        patcher = mock.patch.object(kodigui, 'MONITOR', monitor)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.fired = []

    def timer(self):
        # a long time, run out on demand (stop(trigger=True)): nothing hangs on how quickly the resets land
        return kodigui.PropertyTimer(13001, 5, 'OSD', '', init_value=False, callback=lambda: self.fired.append(1))

    def test_several_resets_fire_once(self):
        timer = self.timer()
        before = set(threading.enumerate())
        for _ in range(4):
            timer.reset(init=False)
        earlier = [thread for thread in threading.enumerate() if thread not in before and thread is not timer._thread]
        for thread in earlier:
            thread.join(2)
            self.assertFalse(thread.is_alive())
        self.assertEqual(self.fired, [])
        timer.stop(trigger=True)
        self.assertEqual(self.fired, [1])

    def test_close_drops_the_callback(self):
        timer = self.timer()
        timer.reset(init=False)
        timer.close()
        self.assertIsNone(timer._callback)
