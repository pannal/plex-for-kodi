"""
kodigui.PropertyTimer sets a window property, then sets it back once its time runs out (the OSD hiding, say). Each
reset restarts the time: only the newest reset's wait may fire, the earlier ones stand down unfired. Closing it drops
the owning window's callback, which would keep a closed screen alive. It writes to the window object it was given (a
sampled window ID can belong to another dialog, or be retired), and holds that window weakly.
"""

import gc
import threading
import weakref
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Screen(object):
    """A window as the timer sees it: something with properties."""

    def __init__(self):
        self.props = {}

    def setProperty(self, key, value):
        self.props[key] = value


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
        self.screen = Screen()
        return kodigui.PropertyTimer(self.screen, 5, 'OSD', '', init_value=False,
                                     callback=lambda: self.fired.append(1))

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

    def test_reset_and_timeout_write_to_the_given_window(self):
        timer = self.timer()
        timer.reset(init='1')
        self.assertEqual(self.screen.props, {'OSD': '1'})
        timer.stop(trigger=True)
        self.assertEqual(self.screen.props, {'OSD': ''})

    def test_timer_does_not_keep_its_window_alive(self):
        timer = self.timer()
        timer.reset(init='1')
        timer.close()
        gone = weakref.ref(self.screen)
        del self.screen
        gc.collect()
        self.assertIsNone(gone())
        timer.reset(init='1')  # a late reset after the window went: nothing to write to, no error
