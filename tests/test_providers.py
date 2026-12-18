"""
Start-up goes through a provider table: Plex today, Silo and Jellyfin next.

One setting, server_type, names the server type; unset means first start. Only the
chosen provider's start-up module is imported.
"""

from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import patch

from kodienv import ENV

ENV.abort_requested = True
from lib import providers, util

from .base import KodiTestCase, ensure_plex_interface


class ProvidersTest(KodiTestCase):
    def test_first_start_has_no_active_provider(self):
        self.assertIsNone(providers.activeId())

    def test_saved_provider_is_active(self):
        providers.setActive(providers.SILO)
        self.assertEqual(providers.activeId(), "silo")

    def test_unknown_saved_value_counts_as_unset(self):
        util.setSetting("server_type", "emby")
        self.assertIsNone(providers.activeId())

    def test_set_active_refuses_an_unknown_provider(self):
        with self.assertRaises(KeyError):
            providers.setActive("emby")

    def test_picker_order_is_silo_plex_jellyfin(self):
        self.assertEqual(providers.ORDER, ("silo", "plex", "jellyfin"))

    def test_plex_start_passes_local_mode(self):
        util.setSetting("local_mode", True)
        with patch("lib.plex.init", return_value=True) as init:
            self.assertTrue(providers.init("plex"))
        init.assert_called_once_with(local=True)

    def test_other_providers_start_through_their_module(self):
        class Module:
            calls: ClassVar[list] = []

            @classmethod
            def init(cls):
                cls.calls.append("init")
                return True

            @classmethod
            def initAfterSwitch(cls, previous):
                cls.calls.append(("switch", previous))
                return True

        with patch.object(providers, "load", return_value=Module):
            self.assertTrue(providers.init("silo"))
            self.assertTrue(providers.init("jellyfin", previous="old-server"))
        self.assertEqual(Module.calls, ["init", ("switch", "old-server")])

    def test_other_providers_leave_plex_local_mode_saved(self):
        from plexnet import plexapp

        util.setSetting('local_mode', True)
        for provider in (providers.SILO, providers.JELLYFIN):
            with self.subTest(provider=provider), patch.object(plexapp.util, 'LOCAL_MODE', True), \
                    patch.object(providers, 'load') as load, patch.object(providers, '_announce'):
                load.return_value.init.side_effect = lambda: not plexapp.util.LOCAL_MODE
                self.assertTrue(providers.init(provider))
                self.assertTrue(util.getSetting('local_mode', False))

    def test_other_providers_signing_out_preserves_plex_settings(self):
        from plexnet import plexapp

        from lib import main

        for provider in (providers.SILO, providers.JELLYFIN):
            with self.subTest(provider=provider), patch.object(plexapp, 'ACCOUNT') as account, \
                    patch.object(main, 'signedOut', False):
                providers.setActive(provider)
                util.setSetting('local_mode', True)
                util.setSetting('auth.token', 'test-plex-session')
                main.signout()
                account.signOut.assert_called_once_with()
                self.assertTrue(util.getSetting('local_mode', False))
                self.assertEqual(util.getSetting('auth.token'), 'test-plex-session')

    def test_a_silo_or_jellyfin_start_announces_its_server_and_account(self):
        # PM4K's playback settings and data cache follow change:selectedServer (sent by Plex's server manager); a
        # Silo or Jellyfin start sets plexapp.SERVERMANAGER and plexapp.ACCOUNT itself, so providers.init() tells them
        ensure_plex_interface()
        from plexnet import plexapp

        server = SimpleNamespace(uuid="jellyfin-server-0001")
        account = SimpleNamespace(ID="user-1")

        class Module:
            @staticmethod
            def init():
                plexapp.SERVERMANAGER = SimpleNamespace(selectedServer=server)
                plexapp.ACCOUNT = account
                return True

        heard = []

        def onChange(**kwargs):
            heard.append(kwargs.get("server"))

        plexapp.util.APP.on("change:selectedServer", onChange)
        self.addCleanup(plexapp.util.APP.off, "change:selectedServer", onChange)
        with patch.object(providers, "load", return_value=Module), \
                patch.object(plexapp, "SERVERMANAGER", None), patch.object(plexapp, "ACCOUNT", None):
            self.assertTrue(providers.init("jellyfin"))
            self.assertEqual(heard, [server])
            self.assertIsNotNone(plexapp.util.INTERFACE.playbackManager(SimpleNamespace(ratingKey="item-1")))
