"""
The OSD's time keeper (plexnet's RepeatingCounterTimer) calls the OSD back every second. Its function is its own
count(), so a timer is a reference cycle only a full collection frees: stopping it drops the callback, so a closed
OSD isn't kept alive until then (a 110-117 ms collection on every playback stop on a CoreELEC box).
"""

import gc
import weakref
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import util as pnUtil  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class Owner(object):
    def tick(self, **kwargs):
        pass


class TimeKeeperTest(KodiTestCase):
    def setUp(self):
        super(TimeKeeperTest, self).setUp()
        ensure_plex_interface()  # the timer thread logs through plexnet's interface
        patcher = mock.patch.object(pnUtil, 'APP', SimpleNamespace(timers=[]))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_a_stopped_timer_lets_its_owner_go(self):
        owner = Owner()
        timer = pnUtil.RepeatingCounterTimer(60, owner.tick)  # starts itself
        timer.stop()
        self.assertFalse(timer.is_alive())
        ref = weakref.ref(owner)
        gc.disable()  # freed by its reference count alone: no collection may run here
        try:
            del owner
            self.assertIsNone(ref())
        finally:
            gc.enable()
