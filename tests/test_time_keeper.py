"""
The OSD's time keeper (plexnet's RepeatingCounterTimer) calls the OSD back every second. Its function is its own
count(), so a timer is a reference cycle only a full collection frees: stopping it drops the callback, so a closed
OSD isn't kept alive until then (a 110-117 ms collection on every playback stop on a CoreELEC box).
"""

import gc
import weakref

from kodienv import ENV

ENV.abort_requested = True
from plexnet import util as pnUtil  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Owner(object):
    def tick(self, **kwargs):
        pass


class TimeKeeperTest(KodiTestCase):
    def test_a_stopped_timer_lets_its_owner_go(self):
        owner = Owner()
        timer = pnUtil.RepeatingCounterTimer(60, owner.tick)
        timer.start()
        timer.stop()
        self.assertFalse(timer.is_alive())
        ref = weakref.ref(owner)
        gc.disable()  # freed by its reference count alone: no collection may run here
        try:
            del owner
            self.assertIsNone(ref())
        finally:
            gc.enable()
