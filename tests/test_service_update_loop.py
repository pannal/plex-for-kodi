"""
The service's update loop raising no longer ends the service thread for the session: it's logged, and the loop
starts again after 5 s. Ported from Plex Uno b30dd520.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import service_runner  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class UpdateLoopTest(KodiTestCase):
    def test_a_crash_restarts_the_loop(self):
        uc = mock.Mock()
        uc.update_loop.side_effect = [RuntimeError('boom'), False]
        monitor = mock.Mock()
        monitor.abortRequested.return_value = False
        monitor.waitForAbort.return_value = False
        ku = mock.Mock(FROM_KODI_REPOSITORY=False)
        ku.ADDON.getSetting.side_effect = lambda key: 'false' if key == 'kiosk.mode' else 'true'
        with mock.patch.object(service_runner, 'uc', uc), mock.patch.object(service_runner, 'ku', ku), \
                mock.patch.object(service_runner, 'MONITOR', monitor), \
                mock.patch.object(service_runner, 'lo', mock.Mock()), \
                mock.patch.object(service_runner, 'getGlobalProperty', return_value=''), \
                mock.patch.object(service_runner, 'setGlobalProperty'):
            service_runner.main()
        self.assertEqual(uc.update_loop.call_count, 2)
        monitor.waitForAbort.assert_called_once_with(5)
