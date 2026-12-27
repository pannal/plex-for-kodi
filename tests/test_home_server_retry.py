"""
No server found at start (the Plex Media Server was down or unreachable): Home asks for the server list again every
30 seconds until a server is selected, so the server is picked up once it's back without restarting Kodi. A selected
server stops the asking. Ported from pannal/plex-for-kodi PR #308 by x9sim9 (possibly upstream #127 and #221).
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import home

from .base import KodiTestCase


def window():
    win = home.HomeWindow.__new__(home.HomeWindow)
    win._shuttingDown = False
    win.movingSection = False
    win._updateSourceChanged = False
    win.lastSection = None
    win._ignoreTick = False
    return win


class ServerRetryTest(KodiTestCase):
    def ticks(self, server, times):
        win = window()
        manager = SimpleNamespace(selectedServer=server)
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', manager), \
                mock.patch.object(home.plexapp, 'refreshResources') as refresh, \
                mock.patch.object(home.HomeWindow, 'is_active', new_callable=mock.PropertyMock, return_value=False), \
                mock.patch.object(home.time, 'time') as clock:
            for now in times:
                clock.return_value = now
                win.tick()
        return refresh.call_count

    def test_no_server_asks_again_every_30_seconds(self):
        self.assertEqual(self.ticks(None, [1000.0, 1001.0, 1029.0]), 1)
        self.assertEqual(self.ticks(None, [1000.0, 1015.0, 1031.0, 1045.0, 1062.0]), 3)

    def test_a_selected_server_never_asks(self):
        self.assertEqual(self.ticks(SimpleNamespace(name='PMS'), [1000.0, 1031.0, 1062.0]), 0)
