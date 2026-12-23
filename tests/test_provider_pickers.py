"""
Silo's and Jellyfin's pickers (the user menu's Switch server, the Silo servers found on the network) open PM4K's
SelectDialog through dialog.showOptionsDialog(), with the arguments it takes.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = (
    True  # importing lib.windows starts lib.player's monitor thread otherwise
)

from lib import jellyfin, silo
from lib.windows import dialog, silosignin

from .base import KodiTestCase, ensure_plex_interface
from .test_silo_signin import click, connectWindow


def picked(choice):
    """The SelectDialog the picker opens, answering choice (None: Back)."""
    return mock.patch.object(
        dialog.SelectDialog, "open", return_value=SimpleNamespace(choice=choice)
    )


class ProviderPickerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_switch_server_picker_backed_out_of(self):
        for module in (silo, jellyfin):
            with self.subTest(module.__name__), picked(None) as select:
                self.assertIsNone(
                    module.pickServer(
                        "device", dialog_props={"hub.text2lines.400": "1"}
                    )
                )
            self.assertEqual(select.call_args.kwargs["heading"], "Switch server")
            self.assertEqual(select.call_args.kwargs["options"][-1][1], "Add server")

    def test_silo_servers_found_on_the_network_backed_out_of(self):
        found = [SimpleNamespace(baseUrl="http://silo.lan:8090", name="Silo")]
        window = connectWindow(click(silosignin.PinLoginWindow.CANCEL_ID))
        with (
            mock.patch.object(silo.discovery, "find", return_value=found),
            mock.patch.object(silosignin.PinLoginWindow, "create", return_value=window),
            picked(None) as select,
        ):
            self.assertIsNone(
                silo.addServerDialog("device", dialog_props={"hub.text2lines.400": "1"})
            )
        select.assert_not_called()
        self.assertEqual(
            [(s.name, s.baseUrl) for s in window.discovered],
            [("Silo", "http://silo.lan:8090")],
        )
        self.assertTrue(window.closed)
