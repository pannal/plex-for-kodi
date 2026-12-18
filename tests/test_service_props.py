"""
"Start Plex On Kodi Startup" with the stock add-on installed too: both services shared the script.plex.* global
properties, so whichever ran second at boot found the other's service.started, took itself for a restart after an
update and skipped its kiosk start. A renamed copy (UM4K is script.um4k) keeps its own service.started and
service.version, suffixed with its add-on ID; the stock ID keeps the plain names. Ported from Plex Uno 507109e1.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import kodi_util, service_runner  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class ServicePropsTest(KodiTestCase):
    def test_a_renamed_copy_has_its_own(self):
        self.assertEqual(kodi_util.serviceProp('service.started', 'script.um4k'), 'service.started.script.um4k')
        self.assertEqual(kodi_util.serviceProp('service.started', 'script.plexmod'), 'service.started')

    def test_the_service_reads_and_writes_its_own(self):
        seen = {}
        with mock.patch.object(service_runner, 'getGlobalProperty', side_effect=lambda key: seen.setdefault('get', key)
                               and ''), \
                mock.patch.object(service_runner, 'setGlobalProperty',
                                  side_effect=lambda key, *a, **k: seen.setdefault('set', key)), \
                mock.patch.object(service_runner, 'lo', mock.Mock()), \
                mock.patch.object(service_runner.ku, 'FROM_KODI_REPOSITORY', True), \
                mock.patch.object(service_runner.ku.ADDON, 'getSetting', return_value='false'):
            service_runner.main()
        self.assertEqual(seen['get'], kodi_util.SERVICE_STARTED_PROP)
        self.assertEqual(seen['set'], kodi_util.SERVICE_STARTED_PROP)
