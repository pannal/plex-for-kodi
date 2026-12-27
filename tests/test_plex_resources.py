"""
A Plex server as plex.tv's resources list it (plexnet.plexresource.PlexResource): its connections with the
account's access token, secure ones first (plain ones then only a fallback), a plain variant of each plex.direct
address when the server requires secure connections, plain ones first when local connections are preferred, and a
direct LAN connection for a secure address found on the LAN.
"""

from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from plexnet import plexconnection, plexresource
from plexnet import util as pnUtil

from .base import KodiTestCase, ensure_plex_interface

Connection = plexconnection.PlexConnection


def device(*connections, https_required='0', product='Plex Media Server', provides='server'):
    xml = (
        f'<Device name="Den" product="{product}" provides="{provides}" clientIdentifier="den-uuid" '
        f'accessToken="device-token" httpsRequired="{https_required}" serverClass="" sourceType="">'
        + ''.join(
            f'<Connection protocol="{protocol}" address="{address}" port="32400" uri="{uri}" local="{local}"/>'
            for protocol, address, uri, local in connections
        )
        + '</Device>'
    )
    return ElementTree.fromstring(xml)


LOCAL_SECURE = ('https', '10.0.0.5', 'https://10-0-0-5.0123abcd.plex.direct:32400', '1')
REMOTE_SECURE = ('https', '203.0.113.9', 'https://203-0-113-9.0123abcd.plex.direct:32400', '0')
LOCAL_PLAIN = ('http', '10.0.0.5', 'http://10.0.0.5:32400', '1')


class ResourceTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        for name, value in (('NO_HOST_CHECK', True), ('CHECK_LOCAL', False)):
            patcher = mock.patch.object(pnUtil, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def connections(self, resource):
        return [(c.address, c.isLocal, c.isFallback, c.token, c.sources) for c in resource.connections]

    def test_a_servers_connections(self):
        resource = plexresource.PlexResource(device(LOCAL_SECURE, LOCAL_PLAIN, REMOTE_SECURE))

        self.assertEqual(
            (resource.uuid, resource.accessToken, resource.product), ('den-uuid', 'device-token', 'Plex Media Server')
        )
        self.assertEqual(
            self.connections(resource),
            [
                (REMOTE_SECURE[2], False, False, 'device-token', Connection.SOURCE_MYPLEX),
                (LOCAL_SECURE[2], True, False, 'device-token', Connection.SOURCE_MYPLEX),
                (LOCAL_PLAIN[2], True, True, 'device-token', Connection.SOURCE_MYPLEX),
            ],
        )

    def test_plain_connections_alone_are_no_fallback(self):
        resource = plexresource.PlexResource(device(LOCAL_PLAIN))

        self.assertEqual([c.isFallback for c in resource.connections], [False])

    def test_a_server_requiring_secure_connections_gets_plain_variants(self):
        resource = plexresource.PlexResource(device(LOCAL_SECURE, https_required='1'))

        self.assertEqual(
            [(c.address, c.isFallback) for c in resource.connections],
            [(LOCAL_SECURE[2], False), ('http://10.0.0.5:32400', True)],
        )

    def test_preferring_local_puts_plain_connections_first(self):
        with mock.patch.object(pnUtil, 'LOCAL_OVER_SECURE', True):
            resource = plexresource.PlexResource(device(LOCAL_SECURE, LOCAL_PLAIN))

        self.assertEqual([c.address for c in resource.connections], [LOCAL_PLAIN[2], LOCAL_SECURE[2]])

    def test_not_a_server(self):
        for resource in (
            plexresource.PlexResource(device(LOCAL_PLAIN, product='Plex for Kodi', provides='player')),
            plexresource.PlexResource(None),
        ):
            with self.subTest(resource=resource):
                self.assertEqual(resource.connections, [])

    def test_a_secure_address_on_the_lan_adds_a_direct_connection(self):
        alive = SimpleNamespace(is_alive=True, max_rtt=1)
        with mock.patch.object(pnUtil, 'CHECK_LOCAL', True), mock.patch.dict(
            plexconnection.LOCALS_SEEN, clear=True
        ), mock.patch.object(plexconnection, 'ping', return_value=alive):
            resource = plexresource.PlexResource(device(LOCAL_SECURE))

        self.assertEqual(
            [(c.address, c.isLocal, c.isFallback, c.sources) for c in resource.connections],
            [
                (LOCAL_SECURE[2], True, False, Connection.SOURCE_MYPLEX),
                ('http://10.0.0.5:32400', True, True, Connection.SOURCE_DISCOVERED),
            ],
        )

    def test_a_lan_address_plex_tv_already_lists_isnt_added_twice(self):
        alive = SimpleNamespace(is_alive=True, max_rtt=1)
        with mock.patch.object(pnUtil, 'CHECK_LOCAL', True), mock.patch.dict(
            plexconnection.LOCALS_SEEN, clear=True
        ), mock.patch.object(plexconnection, 'ping', return_value=alive):
            resource = plexresource.PlexResource(device(LOCAL_SECURE, LOCAL_PLAIN))

        self.assertEqual(
            [(c.address, c.sources) for c in resource.connections],
            [(LOCAL_SECURE[2], Connection.SOURCE_MYPLEX), (LOCAL_PLAIN[2], Connection.SOURCE_MYPLEX)],
        )
