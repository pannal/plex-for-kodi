"""
Shutting down before any server type started (Back on the first-start server picker): plexapp has no server manager
yet, and the add-on still closes its requests and timers and exits instead of stopping on the missing manager.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class ShutdownWithoutServerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_pre_shutdown_without_a_server_manager(self):
        with mock.patch.object(plexapp, 'SERVERMANAGER', None):
            plexapp.util.APP.preShutdown()

    def test_pre_shutdown_closes_the_selected_server(self):
        server = mock.Mock()
        with mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=server)):
            plexapp.util.APP.preShutdown()
        server.close.assert_called_once_with()
