"""
How a Plex server is found reachable (plexnet.plexserver.PlexServer and plexconnection.PlexConnection): each
connection is tested with GET / (secure ones first, plain ones only when allowed and the secure ones failed), the
answer must come from the same server, the best connection by score (reachable, local, secure) becomes the active
one, and the result reaches the server manager. Also merging what plex.tv, LAN discovery and manual entries say of a
server and its connections, dropping connections a source stopped listing, and a connection's own score, URLs and
LAN checks. HTTP answers are handed to the connections directly; nothing goes on the network.
"""

import socket
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from plexnet import callback, plexapp, plexconnection, plexresource, plexserver
from plexnet import util as pnUtil

from lib import util as libUtil

from .base import KodiTestCase, ensure_plex_interface

Connection = plexconnection.PlexConnection
REMOTE_SECURE = 'https://203-0-113-9.0123abcd.plex.direct:32400'
LOCAL_SECURE = 'https://10-0-0-5.0123abcd.plex.direct:32400'
LOCAL_PLAIN = 'http://10.0.0.5:32400'


def identity(uuid='den-uuid', version='1.41.3.9314', **extra):
    attrs = {
        'machineIdentifier': uuid,
        'version': version,
        'friendlyName': 'Den',
        'platform': 'Linux',
        'transcoderVideo': '1',
        'transcoderAudio': '1',
        'multiuser': '1',
    }
    attrs.update(extra)
    return ElementTree.Element('MediaContainer', attrs)


class Answer:
    def __init__(self, status=200, body=None):
        self.status = status
        self.body = body

    def isSuccess(self):
        return 200 <= self.status < 300

    def getStatus(self):
        return self.status

    def getBodyXml(self):
        return self.body


OK = Answer(200, identity())
DOWN = Answer(500)


class ReachabilityTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.interface = ensure_plex_interface()
        self.started = []
        self.deferred = []
        self.manager = mock.Mock()
        self.app = mock.Mock()
        self.app.startRequest.side_effect = lambda request, context: self.started.append((request, context)) or True
        account = SimpleNamespace(ID='1', isAuthenticated=True, isSignedIn=False, isActive=lambda: True)
        self.patch(plexapp, 'ACCOUNT', account)
        self.patch(pnUtil, 'APP', self.app)
        from plexnet import plexservermanager  # builds its manager on import: needs the account and app

        self.patch(plexservermanager, 'MANAGER', self.manager)
        self.patch(pnUtil, 'NO_HOST_CHECK', True)
        self.patch(pnUtil, 'CHECK_LOCAL', False)
        self.patch(callback.Callable, 'deferCall', lambda callable_, timeout=0.1: self.deferred.append(callable_))
        libUtil.setSetting('allow_insecure', 'always')

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)

    def server(self, owned=True):
        den = plexserver.createPlexServerForName('den-uuid', 'Den')
        den.owned = True
        den.connections = [
            Connection(Connection.SOURCE_MYPLEX, REMOTE_SECURE, False, 'tok'),
            Connection(Connection.SOURCE_MYPLEX, LOCAL_SECURE, True, 'tok'),
            Connection(Connection.SOURCE_DISCOVERED, LOCAL_PLAIN, True, None, True),
        ]
        return den

    def requested(self):
        return [request.url for request, _ in self.started]

    def answer(self, server, address, answer):
        """The pending test of the connection at address comes back."""
        request, context = next((r, c) for r, c in self.started if r.url.startswith(address))
        self.started.remove((request, context))
        connection = next(c for c in server.connections if c.address == address)
        connection.onReachabilityResponse(request, answer, context)

    def results(self):
        return [(c.args[0].uuid, c.args[1]) for c in self.manager.updateReachabilityResult.call_args_list]


class ReachabilityTest(ReachabilityTestCase):
    def test_secure_connections_are_tested_first(self):
        den = self.server()

        den.updateReachability(True)

        self.assertEqual(self.requested(), [REMOTE_SECURE + '/', LOCAL_SECURE + '/'])
        self.assertEqual((den.pendingReachabilityRequests, den.pendingSecureRequests, den.hasFallback), (2, 2, True))

    def test_the_best_connection_becomes_active(self):
        den = self.server()
        den.updateReachability(True)

        self.answer(den, LOCAL_SECURE, OK)
        self.answer(den, REMOTE_SECURE, DOWN)

        self.assertEqual(den.activeConnection.address, LOCAL_SECURE)
        self.assertTrue(den.isReachable())
        self.assertTrue(den.isLocalConnection())
        self.assertEqual(self.results(), [('den-uuid', True), ('den-uuid', True)])
        self.assertEqual(self.requested(), [])  # a reachable secure connection needs no plain one

    def test_what_the_answer_says_of_the_server(self):
        den = self.server()
        den.updateReachability(True)

        self.answer(den, LOCAL_SECURE, Answer(200, identity(friendlyName='Den Box', allowMediaDeletion='1')))

        self.assertEqual(
            (
                den.name,
                den.rawVersion,
                den.platform,
                den.isSupported,
                bool(den.supportsVideoTranscoding),
                den.supportsAudioTranscoding,
                den.multiuser,
                den.allowsMediaDeletion,
                den.features.get('streamingBrain'),
            ),
            ('Den Box', '1.41.3.9314', 'Linux', True, True, True, True, True, True),
        )

    def test_a_secure_connection_is_held_out_for(self):
        den = self.server()
        den.connections[1] = Connection(Connection.SOURCE_DISCOVERED, LOCAL_PLAIN, True, None)
        den.connections.pop()
        den.updateReachability(True)

        self.answer(den, LOCAL_PLAIN, OK)
        holding = den.activeConnection
        self.answer(den, REMOTE_SECURE, OK)

        self.assertIsNone(holding)
        self.assertEqual(den.activeConnection.address, LOCAL_PLAIN)  # local scores above secure once all are in

    def test_plain_connections_are_tried_when_secure_ones_fail(self):
        den = self.server()
        den.updateReachability(True)

        self.answer(den, REMOTE_SECURE, DOWN)
        self.answer(den, LOCAL_SECURE, DOWN)
        retest = self.requested()
        self.answer(den, LOCAL_PLAIN, OK)

        self.assertEqual(retest, [LOCAL_PLAIN + '/'])
        self.assertEqual(den.activeConnection.address, LOCAL_PLAIN)
        self.assertEqual(self.results()[-1], ('den-uuid', True))

    def test_plain_connections_are_never_tested_when_not_allowed(self):
        libUtil.setSetting('allow_insecure', 'never')
        den = self.server()

        den.updateReachability(True)
        for deferred in self.deferred:
            deferred()
        self.answer(den, REMOTE_SECURE, DOWN)
        self.answer(den, LOCAL_SECURE, DOWN)

        self.assertNotIn(LOCAL_PLAIN + '/', self.requested())
        self.assertEqual(den.connections[2].state, Connection.STATE_INSECURE)
        self.assertTrue(den.hasInsecureConnections())
        self.assertIsNone(den.activeConnection)
        self.assertEqual(self.results()[-1], ('den-uuid', False))

    def test_answers_that_dont_count(self):
        cases = [
            ('another server', Answer(200, identity(uuid='someone-else')), Connection.STATE_UNREACHABLE),
            ('no body', Answer(200, None), Connection.STATE_UNREACHABLE),
            ('signed out', Answer(401), Connection.STATE_UNAUTHORIZED),
            ('an error', DOWN, Connection.STATE_UNREACHABLE),
        ]
        for label, answer, state in cases:
            with self.subTest(label):
                self.started.clear()
                den = self.server()
                den.updateReachability(True)

                self.answer(den, LOCAL_SECURE, answer)

                self.assertEqual(den.connections[1].state, state)
                self.assertIsNone(den.activeConnection)

    def test_a_server_too_old_isnt_supported(self):
        original = self.interface.getGlobal
        den = self.server()
        den.updateReachability(True)

        with mock.patch.object(
            self.interface,
            'getGlobal',
            side_effect=lambda name, default=None: (
                '1.50.0.0' if name == 'minServerVersionArr' else original(name, default)
            ),
        ):
            self.answer(den, LOCAL_SECURE, OK)

        self.assertFalse(den.isSupported)
        self.assertFalse(den.isReachable())
        self.assertTrue(den.isReachable(onlySupported=False))

    def test_a_pending_or_recent_test_isnt_repeated(self):
        den = self.server()
        den.updateReachability(True)
        den.updateReachability(True)
        pending = len(self.started)
        self.answer(den, LOCAL_SECURE, OK)
        self.answer(den, REMOTE_SECURE, OK)

        den.updateReachability(True)
        recent = len(self.started)
        den.resetLastTest()
        den.updateReachability(True)

        self.assertEqual((pending, recent, len(self.started)), (2, 0, 2))

    def test_unforced_with_a_known_connection_tests_nothing(self):
        den = self.server()
        den.updateReachability(True)
        self.answer(den, LOCAL_SECURE, OK)
        self.started.clear()

        den.updateReachability(False)

        self.assertEqual(self.started, [])

    def test_the_request_carries_the_servers_token(self):
        den = self.server()

        den.updateReachability(True)

        request = self.started[0][0]
        self.assertEqual(request.session.headers.get('X-Plex-Token'), 'tok')

    def test_cancelling(self):
        den = self.server()
        den.updateReachability(True)
        requests = [request for request, _ in self.started]

        with mock.patch('plexnet.http.HttpRequest.cancel') as cancel:
            den.cancelReachability()

        self.assertEqual(cancel.call_count, 2)
        self.assertEqual([r.ignoreResponse for r in requests], [True, True])

    def test_local_mode_tests_only_plain_lan_connections(self):
        den = self.server()
        den.activeConnection = den.connections[0]

        with mock.patch.object(pnUtil, 'LOCAL_MODE', True):
            den.updateReachability(True, allowFallback=True)

        self.assertEqual(self.requested(), [LOCAL_PLAIN + '/'])
        self.assertIsNone(den.activeConnection)

    def test_with_the_real_manager(self):
        from plexnet import plexservermanager

        manager = plexservermanager.PlexServerManager()
        manager.searchContext.waitingForResources = False
        den = self.server()
        manager.mergeServer(den)
        den.getPrefs = lambda: []  # an owned server's prefs are read when it is selected

        with mock.patch.object(plexservermanager, 'MANAGER', manager):
            den.updateReachability(True)
            self.answer(den, LOCAL_SECURE, OK)
            self.answer(den, REMOTE_SECURE, DOWN)

        self.assertIs(manager.selectedServer, den)
        self.assertEqual(manager.selectedServer.activeConnection.address, LOCAL_SECURE)


class MergeTest(ReachabilityTestCase):
    def discovered(self):
        box = plexserver.createPlexServerForName('den-uuid', 'den.lan')
        box.sourceType = plexresource.ResourceConnection.SOURCE_DISCOVERED
        box.owned = False
        box.connections = [Connection(Connection.SOURCE_DISCOVERED, LOCAL_PLAIN, True, None)]
        return box

    def from_plex_tv(self, owned=True):
        den = plexserver.createPlexServerForName('den-uuid', 'Den')
        den.sourceType = plexresource.ResourceConnection.SOURCE_MYPLEX
        den.owned = owned
        den.connections = [
            Connection(Connection.SOURCE_MYPLEX, LOCAL_PLAIN, True, 'tok'),
            Connection(Connection.SOURCE_MYPLEX, REMOTE_SECURE, False, 'tok'),
        ]
        return den

    def test_plex_tv_knows_best(self):
        box = self.discovered()

        box.merge(self.from_plex_tv())

        self.assertEqual((box.name, box.owned), ('Den', True))
        self.assertEqual(
            [(c.address, c.token, repr(c.sources)) for c in box.connections],
            [(LOCAL_PLAIN, 'tok', 'DISCOVERED, MYPLEX'), (REMOTE_SECURE, 'tok', 'MYPLEX')],
        )

    def test_discovery_doesnt_change_who_owns_it(self):
        den = self.from_plex_tv(owned=False)
        claim = self.discovered()
        claim.owned = True

        den.merge(claim)

        self.assertEqual((den.owned, den.name), (False, 'den.lan'))
        self.assertEqual(den.connections[0].token, 'tok')

    def test_a_manual_entry_keeps_the_name(self):
        den = self.from_plex_tv()
        manual = self.discovered()
        manual.sourceType = plexresource.ResourceConnection.SOURCE_MANUAL

        den.merge(manual)

        self.assertEqual(den.name, 'Den')

    def test_connections_a_source_no_longer_lists_are_dropped(self):
        den = self.from_plex_tv()
        den.merge(self.discovered())
        den.connections.append(Connection(Connection.SOURCE_DISCOVERED, 'http://10.0.0.7:32400', True, None, True))
        den.activeConnection = den.connections[1]

        den.markAsRefreshing()
        kept = den.markUpdateFinished(Connection.SOURCE_MYPLEX)

        self.assertTrue(kept)
        self.assertEqual(
            [(c.address, c.token, c.sources, c.isFallback) for c in den.connections],
            [
                (LOCAL_PLAIN, None, Connection.SOURCE_DISCOVERED, False),
                ('http://10.0.0.7:32400', None, Connection.SOURCE_DISCOVERED, False),
            ],
        )
        self.assertIsNone(den.activeConnection)

    def test_a_server_left_without_connections(self):
        den = self.from_plex_tv()

        den.markAsRefreshing()

        self.assertFalse(den.markUpdateFinished(Connection.SOURCE_MYPLEX))


class ConnectionTest(ReachabilityTestCase):
    def test_scores(self):
        cases = [
            (REMOTE_SECURE, False, None, False, 1),
            (LOCAL_PLAIN, True, None, False, 2),
            (LOCAL_SECURE, True, None, False, 3),
            (LOCAL_SECURE, True, Connection.STATE_REACHABLE, False, 7),
            (LOCAL_PLAIN, True, Connection.STATE_REACHABLE, True, 8),
            (LOCAL_SECURE, True, Connection.STATE_REACHABLE, True, 7),
        ]
        for address, local, state, local_first, expected in cases:
            with self.subTest(address=address, state=state, local_first=local_first):
                with mock.patch.object(pnUtil, 'LOCAL_OVER_SECURE', local_first):
                    connection = Connection(Connection.SOURCE_MYPLEX, address, local, None)
                    connection.state = state or connection.state

                    self.assertEqual(connection.getScore(True), expected)

    def test_the_same_address_is_the_same_connection(self):
        first = Connection(Connection.SOURCE_MYPLEX, LOCAL_PLAIN, True, 'a')
        second = Connection(Connection.SOURCE_DISCOVERED, LOCAL_PLAIN, False, None)

        self.assertEqual((first == second, first != second, first == None), (True, False, False))  # noqa: E711
        self.assertFalse(first == Connection(Connection.SOURCE_MYPLEX, LOCAL_SECURE, True, 'a'))

    def test_merging_tokens(self):
        cases = [
            (Connection.SOURCE_DISCOVERED, 'mine', 'theirs', 'mine'),
            (Connection.SOURCE_DISCOVERED, None, 'theirs', 'theirs'),
            (Connection.SOURCE_MYPLEX, 'mine', 'plex-tv', 'plex-tv'),
            (Connection.SOURCE_MYPLEX, 'mine', None, None),
        ]
        for source, mine, theirs, expected in cases:
            with self.subTest(source=source, mine=mine, theirs=theirs):
                connection = Connection(Connection.SOURCE_MANUAL, LOCAL_PLAIN, False, mine)

                connection.merge(Connection(source, LOCAL_PLAIN, True, theirs, True))

                self.assertEqual(
                    (connection.token, connection.isLocal, connection.isFallback, connection.sources),
                    (expected, True, True, Connection.SOURCE_MANUAL | source),
                )

    def test_urls_carry_a_token(self):
        den = plexserver.createPlexServerForName('den-uuid', 'Den')
        den.connections = [Connection(Connection.SOURCE_MYPLEX, REMOTE_SECURE, False, 'server-token')]
        own = Connection(Connection.SOURCE_MANUAL, LOCAL_PLAIN, True, 'own-token')
        bare = Connection(Connection.SOURCE_MANUAL, LOCAL_PLAIN, True, None)

        self.assertEqual(
            [
                own.buildUrl(den, '/library/sections'),
                own.buildUrl(den, '/library/sections', includeToken=True),
                bare.buildUrl(den, '/library/sections?type=1', includeToken=True),
                bare.buildUrl(den, 'https://elsewhere.example/x'),
                own.simpleBuildUrl(den, '/photo'),
            ],
            [
                LOCAL_PLAIN + '/library/sections',
                LOCAL_PLAIN + '/library/sections?X-Plex-Token=own-token',
                LOCAL_PLAIN + '/library/sections?type=1&X-Plex-Token=server-token',
                'https://elsewhere.example/x',
                LOCAL_PLAIN + '/photo&X-Plex-Token=own-token',
            ],
        )

    def test_local_mode_uses_the_users_own_server_token(self):
        den = plexserver.createPlexServerForName('den-uuid', 'Den')
        own = Connection(Connection.SOURCE_MANUAL, LOCAL_PLAIN, True, 'stored-token')
        for tokens, auth, expected in (
            ({'den-uuid': 'user-token'}, 'account', 'user-token'),
            ({}, 'account', 'account'),
            ({}, None, 'stored-token'),
        ):
            with self.subTest(tokens=tokens, auth=auth):
                account = SimpleNamespace(serverTokens=tokens, authToken=auth)
                with mock.patch.object(pnUtil, 'LOCAL_MODE', True), mock.patch.object(
                    pnUtil, 'ACCOUNT', account, create=True
                ):
                    self.assertEqual(
                        own.buildUrl(den, '/x', includeToken=True), f'{LOCAL_PLAIN}/x?X-Plex-Token={expected}'
                    )

    def test_which_addresses_are_on_a_local_network(self):
        connection = Connection(Connection.SOURCE_MANUAL, LOCAL_PLAIN, True, None)
        cases = [
            ('10.1.2.3', '10.0.0.0/8'),
            ('192.168.0.9', '192.168.0.0/16'),
            ('172.20.0.2', '172.16.0.0/12'),
            ('127.0.0.1', '127.0.0.0/8'),
            ('fd00::5', 'fd00::/8'),
            ('8.8.8.8', False),
            ('2001:db8::1', False),
        ]
        for ip, expected in cases:
            with self.subTest(ip=ip):
                network = connection.ipInLocalNet(ip)

                self.assertEqual(str(network) if network else network, expected)


class LanCheckTest(ReachabilityTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(plexconnection.LOCALS_SEEN, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, address, ping=None, resolve=None):
        with mock.patch.object(
            plexconnection, 'ping', ping or mock.Mock(return_value=SimpleNamespace(is_alive=True, max_rtt=1))
        ), mock.patch.object(plexconnection, 'resolve', resolve or mock.Mock(return_value=['10.0.0.5'])):
            connection = Connection(Connection.SOURCE_MYPLEX, address, False, None, skipLocalCheck=True)
            found = connection.checkLocal()
        return connection, found

    def test_a_plex_direct_address_on_the_lan(self):
        connection, found = self.check(LOCAL_SECURE)

        self.assertTrue(found)
        self.assertEqual(
            (connection.isLocal, connection.localVerified, connection.isSecureButLocal),
            (True, True, ('10.0.0.5', 32400)),
        )

    def test_a_host_name_is_resolved_first(self):
        resolve = mock.Mock(return_value=['10.0.0.5'])

        connection, found = self.check('http://nas.home:32400', resolve=resolve)

        self.assertTrue(found)
        self.assertEqual((connection.isSecureButLocal, resolve.call_args.args), (False, ('nas.home',)))

    def test_not_on_the_lan(self):
        cases = [
            ('a public address', REMOTE_SECURE, None, None),
            ('no answer to ping', LOCAL_SECURE, mock.Mock(side_effect=OSError('timeout')), None),
            ('ping says dead', LOCAL_SECURE, mock.Mock(return_value=SimpleNamespace(is_alive=False)), None),
            ('a name that does not resolve', 'http://nowhere.home:32400', None, mock.Mock(side_effect=socket.gaierror)),
        ]
        for label, address, ping, resolve in cases:
            with self.subTest(label):
                plexconnection.LOCALS_SEEN.clear()

                connection, found = self.check(address, ping, resolve)

                self.assertFalse(found)
                self.assertFalse(connection.isLocal)

    def test_an_address_is_pinged_once(self):
        ping = mock.Mock(return_value=SimpleNamespace(is_alive=True, max_rtt=1))

        self.check(LOCAL_SECURE, ping)
        connection, found = self.check(
            LOCAL_PLAIN.replace('http://10.0.0.5', 'https://10-0-0-5.0123abcd.plex.direct'), ping
        )

        self.assertTrue(found)
        self.assertEqual(ping.call_count, 1)

    def test_plex_direct_names_resolve_natively(self):
        cases = [(['10.0.0.5'], True), (['0.0.0.0'], False), (OSError('no dns'), False)]
        for answer, expected in cases:
            with self.subTest(answer=answer):
                resolve = (
                    mock.Mock(side_effect=answer) if isinstance(answer, Exception) else mock.Mock(return_value=answer)
                )
                with mock.patch.object(pnUtil, 'NO_HOST_CHECK', False), mock.patch.object(pnUtil, 'resolve', resolve):
                    connection = Connection(Connection.SOURCE_MYPLEX, LOCAL_SECURE, True, None)

                self.assertEqual(connection.pdHostnameResolved, expected)
