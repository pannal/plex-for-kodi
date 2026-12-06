"""
Finding Plex servers on the LAN (plexnet.gdm, Plex's GDM): an M-SEARCH broadcast to UDP 32414 on each interface
with a broadcast address, every answer read for five seconds becoming a discovered server (its plain LAN connection,
and a secure plex.direct one first when it names a secure host), and what was found handed to the server manager.
Sockets, interfaces and the clock are stand-ins.
"""

import socket
from types import SimpleNamespace
from unittest import mock

from plexnet import gdm, plexapp, plexconnection
from plexnet import util as pnUtil

from lib import util as libUtil

from .base import KodiTestCase, ensure_plex_interface

Connection = plexconnection.PlexConnection


def answer(name=b'Den', uuid=b'den-uuid', port=b'32400', host=None):
    lines = [b'HTTP/1.0 200 OK', b'Content-Type: plex/media-server', b'Version: 1.41.3.9314']
    for label, value in ((b'Resource-Identifier', uuid), (b'Name', name), (b'Port', port), (b'Host', host)):
        if value is not None:
            lines.append(label + b': ' + value)
    return b'\r\n'.join(lines) + b'\r\n\r\n'


class FakeSocket:
    instances = []

    def __init__(self, family, kind):
        self.sent, self.bound, self.options = [], None, []
        self.answers = [(answer(), ('10.0.0.5', 32414))]
        self.failures = 0
        FakeSocket.instances.append(self)

    def settimeout(self, seconds):
        self.timeout = seconds

    def bind(self, address):
        self.bound = address

    def setsockopt(self, *option):
        self.options.append(option)

    def sendto(self, packet, address):
        if self.failures:
            self.failures -= 1
            raise OSError('network is down')
        self.sent.append((packet, address))

    def recvfrom(self, size):
        if self.answers:
            return self.answers.pop(0)
        raise socket.timeout()


class DiscoveryTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.manager = mock.Mock()
        for target, name, value in ((plexapp, 'SERVERMANAGER', self.manager), (pnUtil, 'NO_HOST_CHECK', True)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.discovery = gdm.GDMDiscovery()
        self.discovery.servers = []


class AnswerTest(DiscoveryTestCase):
    def test_an_answer_becomes_a_server(self):
        self.discovery.onSocketEvent(answer(), ('10.0.0.5', 32414))

        server = self.discovery.servers[0]
        self.assertEqual((server.uuid, server.name, server.sameNetwork), ('den-uuid', 'Den', True))
        self.assertEqual(
            [(c.address, c.isLocal, c.isFallback, c.sources) for c in server.connections],
            [('http://10.0.0.5:32400', True, False, Connection.SOURCE_DISCOVERED)],
        )
        self.assertIs(server.activeConnection, server.connections[0])

    def test_a_secure_host_comes_first(self):
        self.discovery.onSocketEvent(answer(port=b'32401', host=b'0123abcd.plex.direct'), ('10.0.0.5', 32414))

        self.assertEqual(
            [(c.address, c.isSecure, c.isFallback) for c in self.discovery.servers[0].connections],
            [('https://10-0-0-5.0123abcd.plex.direct:32401', True, False), ('http://10.0.0.5:32401', False, True)],
        )

    def test_an_answer_without_a_name_or_id_is_ignored(self):
        self.discovery.onSocketEvent(answer(name=None), ('10.0.0.5', 32414))
        self.discovery.onSocketEvent(answer(uuid=None), ('10.0.0.6', 32414))

        self.assertEqual(self.discovery.servers, [])

    def test_an_answer_without_a_port_is_on_the_default_one(self):
        self.discovery.onSocketEvent(answer(port=None), ('10.0.0.5', 32414))

        self.assertEqual([c.address for c in self.discovery.servers[0].connections], ['http://10.0.0.5:32400'])

    def test_reading_a_field(self):
        message = answer()

        self.assertEqual(
            [gdm.parseFieldValue(message, label) for label in (b'Name: ', b'Port: ', b'Host: ')], ['Den', '32400', None]
        )

    def test_what_was_found_goes_to_the_server_manager(self):
        self.discovery.onSocketEvent(answer(), ('10.0.0.5', 32414))
        found = list(self.discovery.servers)

        self.discovery.discoveryFinished()

        self.manager.updateFromConnectionType.assert_called_once_with(found, Connection.SOURCE_DISCOVERED)
        self.assertIsNone(self.discovery.servers)

    def test_nothing_found_tells_no_one(self):
        self.discovery.discoveryFinished()

        self.manager.updateFromConnectionType.assert_not_called()


class RunTest(DiscoveryTestCase):
    def setUp(self):
        super().setUp()
        FakeSocket.instances = []
        clock = iter(range(100))
        fake_socket = SimpleNamespace(
            socket=FakeSocket,
            AF_INET=socket.AF_INET,
            SOCK_DGRAM=socket.SOCK_DGRAM,
            SOL_SOCKET=socket.SOL_SOCKET,
            SO_BROADCAST=socket.SO_BROADCAST,
            timeout=socket.timeout,
        )
        interfaces = [
            SimpleNamespace(name='eth0', ip='10.0.0.9', broadcast='10.0.0.255'),
            SimpleNamespace(name='lo', ip='127.0.0.1', broadcast=None),
        ]
        for target, name, value in (
            (gdm, 'socket', fake_socket),
            (gdm, 'time', SimpleNamespace(time=lambda: next(clock))),
            (gdm.netif, 'getInterfaces', lambda: interfaces),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_a_broadcast_on_each_lan_and_the_servers_that_answer(self):
        self.discovery._discover()

        (sock,) = FakeSocket.instances
        self.assertEqual(sock.bound, ('10.0.0.9', 0))
        self.assertIn((socket.SOL_SOCKET, socket.SO_BROADCAST, 1), sock.options)
        self.assertEqual(sock.sent, [(b'M-SEARCH * HTTP/1.1\r\n\r\n', ('10.0.0.255', 32414))])
        (servers, source), _ = self.manager.updateFromConnectionType.call_args
        self.assertEqual(([s.uuid for s in servers], source), (['den-uuid'], Connection.SOURCE_DISCOVERED))

    def test_a_failed_broadcast_is_sent_again(self):
        original = FakeSocket.__init__

        def failing_once(sock, family, kind):
            original(sock, family, kind)
            sock.failures = 1

        with mock.patch.object(FakeSocket, '__init__', failing_once):
            self.discovery._discover()

        self.assertEqual(len(FakeSocket.instances[0].sent), 1)

    def test_closing_stops_it(self):
        self.discovery.close()

        self.discovery._discover()

        self.assertEqual(FakeSocket.instances[0].sent, [])
        self.manager.updateFromConnectionType.assert_not_called()

    def test_every_discovery_broadcasts(self):
        libUtil.setSetting('gdm_discovery', True)

        for _ in range(2):
            self.discovery.discover()
            self.discovery.thread.join(5)

        self.assertEqual([len(sock.sent) for sock in FakeSocket.instances], [1, 1])
        self.assertEqual(self.manager.updateFromConnectionType.call_count, 2)


class SwitchTest(DiscoveryTestCase):
    def test_when_discovery_runs(self):
        alive = SimpleNamespace(is_alive=lambda: True)
        dead = SimpleNamespace(is_alive=lambda: False)
        cases = [
            (False, False, alive, False),
            (True, False, alive, True),
            (False, True, alive, True),
            (True, False, dead, False),
            (True, False, None, None),
        ]
        for enabled, local, thread, expected in cases:
            with self.subTest(enabled=enabled, local=local, thread=thread):
                libUtil.setSetting('gdm_discovery', enabled)
                self.discovery.thread = thread
                with mock.patch.object(pnUtil, 'LOCAL_MODE', local):
                    self.assertEqual(bool(self.discovery.isActive()), bool(expected))

    def test_discovering_only_when_enabled(self):
        with mock.patch.object(gdm.GDMDiscovery, '_discover') as run:
            libUtil.setSetting('gdm_discovery', False)
            self.discovery.discover()
            disabled = self.discovery.thread
            libUtil.setSetting('gdm_discovery', True)
            self.discovery.discover()
            self.discovery.thread.join(5)

        self.assertIsNone(disabled)
        run.assert_called_once_with()
