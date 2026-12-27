"""
lib/provider_server.py: what a Silo and a Jellyfin server share as PM4K's screens see them - the defaults every
non-Plex server answers the same way, and plexapp.SERVERMANAGER for the one server a Silo or Jellyfin session has.
"""

from types import SimpleNamespace

from lib import provider_server

from .base import KodiTestCase


def server(baseUrl='http://media.lan:8096', name='Media', serverId='srv-1'):
    stored = SimpleNamespace(baseUrl=baseUrl, serverId=serverId, name=name)
    client = SimpleNamespace(session='session')
    return provider_server.ProviderServer(stored, client, baseUrl)


class ProviderServerTest(KodiTestCase):
    def test_takes_its_identity_from_the_stored_server(self):
        srv = server()

        self.assertEqual((srv.uuid, srv.name, srv.session), ('srv-1', 'Media', 'session'))
        self.assertEqual(srv.activeConnection.address, 'http://media.lan:8096')

    def test_a_server_without_a_name_goes_by_its_address(self):
        self.assertEqual(server(name=None).name, 'http://media.lan:8096')

    def test_secure_only_over_https(self):
        self.assertFalse(server().isSecure)
        self.assertTrue(server('https://media.example.com').isSecure)

    def test_owns_only_its_own_urls(self):
        srv = server()

        self.assertTrue(srv.isRequestToServer('http://media.lan:8096/Items/1'))
        self.assertFalse(srv.isRequestToServer('http://other.lan:8096/Items/1'))
        self.assertFalse(srv.isRequestToServer(''))

    def test_answers_what_the_screens_ask_of_every_server(self):
        srv = server()

        self.assertTrue(srv.isReachable())
        self.assertTrue(srv.hasHubs())
        self.assertFalse(srv.isSecondary())
        self.assertEqual(srv.getToken(), '')
        self.assertEqual(srv.playlists(), [])
        self.assertIsNone(srv.updateReachability())


class VideoPartTest(KodiTestCase):
    def test_the_chosen_versions_part_first(self):
        chosen = object()
        video = SimpleNamespace(mediaChoice=SimpleNamespace(part=chosen), media=None)

        self.assertIs(provider_server.videoPart(video), chosen)

    def test_else_the_first_versions_first_part(self):
        first = object()
        video = SimpleNamespace(mediaChoice=None, media=lambda: [SimpleNamespace(parts=[first, object()])])

        self.assertIs(provider_server.videoPart(video), first)

    def test_none_for_an_item_without_files(self):
        self.assertIsNone(provider_server.videoPart(SimpleNamespace(mediaChoice=None, media=[])))


class ProviderServerManagerTest(KodiTestCase):
    def test_the_one_server_is_selected_and_connected(self):
        srv = server()
        manager = provider_server.ProviderServerManager([srv])

        self.assertIs(manager.selectedServer, srv)
        self.assertEqual(manager.getServers(), [srv])
        self.assertEqual(manager.connectedServers, [srv])
        self.assertIs(manager.getServer('srv-1'), srv)
        self.assertIsNone(manager.getServer('other'))

    def test_no_servers_none_selected(self):
        self.assertIsNone(provider_server.ProviderServerManager([]).selectedServer)

    def test_no_discover_service(self):
        self.assertIsNone(provider_server.ProviderServerManager([server()]).getDiscoverServer())

    def test_the_watchlist_is_the_servers_own_only_when_it_has_one(self):
        srv = server()

        self.assertIs(provider_server.ProviderServerManager([srv], watchlist=True).getWatchlistServer(), srv)
        self.assertIsNone(provider_server.ProviderServerManager([srv]).getWatchlistServer())

    def test_reachability_checks_do_nothing(self):
        self.assertIsNone(provider_server.ProviderServerManager([server()]).periodicReachabilityCheck(force=True))
