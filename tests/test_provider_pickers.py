"""
Silo's and Jellyfin's pickers (the user menu's Switch server, the Silo servers found on the network) open PM4K's
SelectDialog through dialog.showOptionsDialog(), with the arguments it takes.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib import jellyfin, silo  # noqa: E402
from lib.windows import dialog  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def picked(choice):
    """The SelectDialog the picker opens, answering choice (None: Back)."""
    return mock.patch.object(dialog.SelectDialog, 'open', return_value=SimpleNamespace(choice=choice))


class ProviderPickerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_switch_server_picker_backed_out_of(self):
        for module in (silo, jellyfin):
            with self.subTest(module.__name__), picked(None) as select:
                self.assertIsNone(module.pickServer('device', dialog_props={'hub.text2lines.400': '1'}))
            self.assertEqual(select.call_args.kwargs['heading'], 'Switch server')
            self.assertEqual(select.call_args.kwargs['options'][-1][1], 'Add server')

    def test_silo_servers_found_on_the_network_backed_out_of(self):
        found = [SimpleNamespace(baseUrl='http://silo.lan:8090', name='Silo')]
        with mock.patch.object(silo.discovery, 'find', return_value=found), picked(None) as select:
            self.assertIsNone(silo.addServerDialog('device', dialog_props={'hub.text2lines.400': '1'}))
        self.assertEqual(select.call_args.kwargs['options'][0], ('http://silo.lan:8090', 'Silo (http://silo.lan:8090)'))
