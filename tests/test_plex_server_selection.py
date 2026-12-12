"""
Which Plex server the add-on uses (plexnet.plexservermanager): the search for one after sign-in, preferring the
server used last, then an owned one, then a local connection; waiting for plex.tv's resources and for pending
reachability tests; dropping a server that stops answering; the server list kept between runs (local mode keeps
only LAN connections); manual connections; and a user switch. Servers are stand-ins reporting reachability results,
except where the saved state is read back into real PlexServer objects.
"""

import json
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from plexnet import gdm, plexapp, plexconnection, plexobjects, plexresource, plexserver
from plexnet import util as pnUtil

from lib import util as libUtil

from .base import KodiTestCase, ensure_plex_interface

MYPLEX = plexresource.ResourceConnection.SOURCE_MYPLEX
DISCOVERED = plexresource.ResourceConnection.SOURCE_DISCOVERED
MANUAL = plexresource.ResourceConnection.SOURCE_MANUAL


class Account:
    def __init__(self, ID='1', signed_in=True, authenticated=True, active=True):
        self.ID = ID
        self.isSignedIn = signed_in
        self.isAuthenticated = authenticated
        self.active = active

    def isActive(self):
        return self.active


class Server:
    """A server as the manager sees it: what it is, and the reachability results it reports."""

    def __init__(self, uuid, owned=False, local=False, reachable=True, supported=True, synced=False, pending=0):
        self.uuid = uuid
        self.name = uuid.title()
        self.owned = owned
        self.local = local
        self.synced = synced
        self.isSupported = supported
        self.activeConnection = SimpleNamespace(address=f'https://{uuid}.example:32400') if reachable else None
        self.pendingReachabilityRequests = pending
        self.pendingSecureRequests = 0
        self.prefs = {}
        self.serverPrefs = []
        self.connections = []
        self.sameNetwork = False
        self.dnsRebindingProtection = False
        self.keepAfterRefresh = True
        self.allowChannelAccess = False
        self.supportsVideoTranscoding = False
        self.tested = []
        self.resets = 0
        self.cancelled = False
        self.merged = None

    def __repr__(self):
        return f'<Server {self.uuid}>'

    def isLocalConnection(self):
        return self.local

    def isSecondary(self):
        return False

    def isReachable(self):
        return bool(self.activeConnection)

    def getPrefs(self):
        return self.serverPrefs

    def updateReachability(self, force=True, allowFallback=False):
        self.tested.append(force)

    def cancelReachability(self):
        self.cancelled = True

    def markAsRefreshing(self):
        pass

    def markUpdateFinished(self, source):
        return self.keepAfterRefresh

    def merge(self, other):
        self.merged = other

    def resetLastTest(self):
        self.resets += 1

    def answers(self, manager, reachable):
        """Its last pending test came back."""
        self.pendingReachabilityRequests = 0
        if not reachable:
            self.activeConnection = None
        manager.updateReachabilityResult(self, reachable)


def pref(pid, value):
    values = {'id': pid, 'value': plexobjects.PlexValue(str(value))}
    return SimpleNamespace(get=values.get)


class ManagerTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.interface = ensure_plex_interface()
        self.account = Account()
        self.app = mock.Mock()
        self.timer = mock.Mock()
        self.refreshResources = mock.Mock()
        for target, name, value in (
            (plexapp, 'ACCOUNT', self.account),
            (pnUtil, 'APP', self.app),
            (plexapp, 'createTimer', mock.Mock(return_value=self.timer)),
            (plexapp, 'refreshResources', self.refreshResources),
            (pnUtil, 'NO_HOST_CHECK', True),
            (gdm.DISCOVERY, 'isActive', mock.Mock(return_value=False)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        from plexnet import plexservermanager

        self.module = plexservermanager

    def manager(self, preferred='', *servers, resources_pending=False):
        if preferred:
            self.interface.setPreference(f'lastServerId.{self.account.ID}', preferred)
        manager = self.module.PlexServerManager()
        manager.searchContext.waitingForResources = resources_pending
        for server in servers:
            manager.mergeServer(server)
        return manager

    def selections(self):
        return [c.kwargs['server'] for c in self.app.trigger.call_args_list if c.args == ('change:selectedServer',)]

    def remembered(self):
        return self.interface.getPreference(f'lastServerId.{self.account.ID}', '')


class SearchTest(ManagerTestCase):
    def test_the_server_used_last_is_chosen_as_soon_as_it_answers(self):
        friend, den = Server('friend', local=True), Server('den', pending=1)
        manager = self.manager('den', friend, den)

        friend.answers(manager, True)
        waiting = manager.selectedServer
        den.answers(manager, True)

        self.assertIsNone(waiting)
        self.assertIs(manager.selectedServer, den)
        self.assertEqual((self.selections(), self.remembered()), ([den], 'den'))

    def test_without_it_the_best_server_found_is_chosen(self):
        gone = Server('gone', pending=1)
        friend, cabin, den = (
            Server('friend', local=True),
            Server('cabin', owned=True),
            Server('den', owned=True, local=True),
        )
        manager = self.manager('gone', gone, friend, cabin, den)

        for server in (friend, cabin, den):
            server.answers(manager, True)
        waiting = manager.selectedServer
        gone.answers(manager, False)

        self.assertIsNone(waiting)
        self.assertIs(manager.selectedServer, den)
        self.assertIsNone(manager.searchContext.preferredServer)

    def test_an_owned_server_still_testing_is_waited_for(self):
        friend, den = Server('friend', local=True), Server('den', owned=True, pending=1)
        manager = self.manager('', friend, den)

        friend.answers(manager, True)
        waiting = manager.selectedServer
        den.answers(manager, True)

        self.assertIsNone(waiting)
        self.assertIs(manager.selectedServer, den)

    def test_the_first_owned_server_to_answer_is_chosen(self):
        cabin, den = Server('cabin', owned=True), Server('den', owned=True, local=True, pending=1)
        manager = self.manager('', cabin, den)

        cabin.answers(manager, True)

        self.assertIs(manager.selectedServer, cabin)

    def test_any_server_is_waited_for_until_one_answers(self):
        first, second = Server('first', pending=1), Server('second', pending=1)
        manager = self.manager('', first, second)

        first.answers(manager, False)
        waiting = manager.selectedServer
        second.answers(manager, True)

        self.assertIsNone(waiting)
        self.assertIs(manager.selectedServer, second)

    def test_nothing_reachable_selects_nothing(self):
        first, second = Server('first', pending=1), Server('second', pending=1)
        manager = self.manager('', first, second)

        first.answers(manager, False)
        second.answers(manager, False)

        self.assertIsNone(manager.selectedServer)
        self.assertEqual(self.selections(), [])

    def test_a_synced_server_is_only_a_fallback(self):
        phone, friend = Server('phone', synced=True), Server('friend', pending=1)
        manager = self.manager('', phone, friend)

        phone.answers(manager, True)
        friend.answers(manager, True)

        self.assertIs(manager.selectedServer, friend)

    def test_a_synced_server_when_nothing_else_answers(self):
        phone, friend = Server('phone', synced=True), Server('friend', pending=1)
        manager = self.manager('', phone, friend)

        phone.answers(manager, True)
        friend.answers(manager, False)

        self.assertIs(manager.selectedServer, phone)
        self.assertEqual(self.remembered(), '')  # a synced server is never remembered

    def test_plex_tv_resources_are_waited_for(self):
        den = Server('den')
        manager = self.manager('', den, resources_pending=True)

        den.answers(manager, True)
        waiting = manager.selectedServer
        manager.resourcesUnavailable()
        settled = manager.checkSelectedServerSearch()

        self.assertIsNone(waiting)
        self.assertEqual(den.tested, [True])
        self.assertIs(settled, den)

    def test_resources_from_plex_tv_start_the_tests(self):
        den, box = Server('den'), Server('box')
        manager = self.manager('', resources_pending=True)

        manager.updateFromConnectionType([box], DISCOVERED)
        before = (manager.searchContext.waitingForResources, list(box.tested))
        manager.updateFromConnectionType([den], MYPLEX)

        self.assertEqual(before, (True, []))
        self.assertFalse(manager.searchContext.waitingForResources)
        self.assertEqual((den.tested, box.tested), ([True], [True]))
        self.assertEqual(sorted(s.uuid for s in manager.getServers()), ['box', 'den'])

    def test_a_server_that_stops_answering_is_dropped(self):
        den = Server('den')
        manager = self.manager('', den)
        manager.setSelectedServer(den, force=True)
        manager.transcodeServer = manager.channelServer = den

        den.answers(manager, False)

        self.assertEqual((manager.selectedServer, manager.transcodeServer, manager.channelServer), (None, None, None))


class ChoosingTest(ManagerTestCase):
    def test_what_can_be_selected(self):
        den, friend = Server('den'), Server('friend')
        manager = self.manager('', den, friend)
        cases = [
            ('no connection', Server('down', reachable=False), False, False),
            ('too old', Server('old', supported=False), True, False),
            ('a first one', den, False, True),
            ('the same one', den, True, False),
            ('another, not forced', friend, False, False),
            ('another, forced', friend, True, True),
        ]
        for label, server, force, expected in cases:
            with self.subTest(label):
                self.assertIs(manager.setSelectedServer(server, force), expected)
        self.assertIs(manager.selectedServer, friend)

    def test_how_servers_rank(self):
        manager = self.manager()
        owned, shared = Server('owned', owned=True), Server('shared')
        local, remote = Server('local', owned=True, local=True), Server('remote', owned=True)
        cases = [
            (None, shared, -1),
            (None, None, 0),
            (Server('old', supported=False), shared, -1),
            (shared, None, 1),
            (owned, shared, 1),
            (shared, owned, -1),
            (local, remote, 1),
            (remote, local, -1),
            (owned, remote, 0),
        ]
        for first, second, expected in cases:
            with self.subTest(first=first, second=second):
                self.assertEqual(manager.compareServers(first, second), expected)

    def test_an_owned_servers_watched_threshold_is_kept(self):
        den = Server('den-0000aaaa', owned=True)
        den.serverPrefs = [
            pref('LibraryVideoPlayedThreshold', 90),
            pref('LibraryVideoPlayedAtBehaviour', 3),
            pref('FriendlyName', 7),
        ]
        manager = self.manager('', den)

        manager.setSelectedServer(den, force=True)

        expected = {'LibraryVideoPlayedThreshold': 90, 'LibraryVideoPlayedAtBehaviour': 3}
        self.assertEqual(den.prefs, expected)
        self.assertEqual(json.loads(self.interface.getRegistry('PlexServerPrefs', sec='0000aaaa')), expected)

    def test_a_shared_server_reuses_what_was_kept(self):
        self.interface.setRegistry('PlexServerPrefs', json.dumps({'LibraryVideoPlayedThreshold': 80}), sec='1111bbbb')
        for uuid, expected in (('friend-1111bbbb', {'LibraryVideoPlayedThreshold': 80}), ('other-2222cccc', {})):
            with self.subTest(uuid=uuid):
                server = Server(uuid)
                manager = self.manager('', server)

                manager.setSelectedServer(server, force=True)

                self.assertEqual(server.prefs, expected)

    def test_a_channel_server(self):
        manager = self.manager()
        shared = Server('friend')
        shared.allowChannelAccess = shared.supportsVideoTranscoding = True
        owned = Server('den', owned=True)
        owned.allowChannelAccess = owned.supportsVideoTranscoding = True
        channels_only = Server('box')
        channels_only.allowChannelAccess = True

        for servers, expected in (([shared, owned], owned), ([channels_only], channels_only), ([Server('x')], None)):
            with self.subTest(servers=servers):
                manager.serversByUuid = {s.uuid: s for s in servers}
                manager.channelServer = None

                self.assertIs(manager.getChannelServer(), expected)

    def test_the_transcode_server_is_the_selected_one(self):
        den = Server('den', owned=True)
        manager = self.manager('', den)
        before = manager.getTranscodeServer('video')

        manager.setSelectedServer(den, force=True)

        self.assertEqual((before, manager.getTranscodeServer('video')), (None, den))
        self.assertTrue(manager.isValidForTranscoding(den))
        self.assertFalse(manager.isValidForTranscoding(Server('friend')))


class TestingRoundsTest(ManagerTestCase):
    def test_nothing_is_tested_before_sign_in_completes(self):
        self.account.isAuthenticated = False
        den = Server('den')
        manager = self.manager('', den)

        manager.updateReachability(True)

        self.assertEqual((den.tested, manager.reachabilityNeverTested), ([], True))

    def test_the_server_used_last_is_tested_first(self):
        den, friend = Server('den'), Server('friend')
        manager = self.manager('den', den, friend)

        manager.updateReachability(True, True)

        self.assertEqual((den.tested, friend.tested), ([True], []))
        self.app.addTimer.assert_called_once_with(self.timer)

    def test_lan_discovery_delays_testing_when_that_server_is_unknown(self):
        friend = Server('friend')
        manager = self.manager('den', friend)

        with mock.patch.object(gdm.DISCOVERY, 'isActive', return_value=True):
            manager.updateReachability(True)

        self.assertEqual(friend.tested, [])
        self.app.addTimer.assert_called_once_with(self.timer)

    def test_the_delayed_round_waits_for_the_server_used_last(self):
        den, friend = Server('den'), Server('friend')
        manager = self.manager('den', den, friend)
        manager.updateReachability(True, True)

        den.pendingReachabilityRequests = 1
        manager.onDeferUpdateReachabilityTimer()
        waiting = (list(friend.tested), self.timer.cancel.called)
        den.pendingReachabilityRequests = 0
        manager.onDeferUpdateReachabilityTimer()

        self.assertEqual(waiting, ([], False))
        self.assertEqual((friend.tested, manager.deferReachabilityTimer), ([True], None))
        self.timer.cancel.assert_called_once_with()

    def test_when_the_server_used_last_fails_the_rest_are_tested_at_once(self):
        den, friend = Server('den', pending=1), Server('friend')
        manager = self.manager('den', den, friend)
        manager.updateReachability(True, True)

        den.answers(manager, False)

        self.assertEqual(friend.tested, [True])
        self.assertIsNone(manager.deferReachabilityTimer)

    def test_the_periodic_check_retests_the_selected_server(self):
        den = Server('den')
        manager = self.manager('', den)
        manager.periodicReachabilityCheck()
        before = (den.resets, list(den.tested))
        manager.setSelectedServer(den, force=True)

        manager.periodicReachabilityCheck()

        self.assertEqual(before, (0, []))
        self.assertEqual((den.resets, den.tested), (1, [True]))

    def test_cancelling_every_test(self):
        den = Server('den')
        manager = self.manager('den', den)
        manager.updateReachability(True, True)

        manager.cancelReachability()

        self.assertTrue(den.cancelled)
        self.timer.cancel.assert_called_once_with()
        self.assertIsNone(manager.deferReachabilityTimer)

    def test_stale_pending_tests_are_forgotten(self):
        den = Server('den', pending=2)
        den.pendingSecureRequests = 1
        den.connections = [SimpleNamespace(hasPendingRequest=True, lastTestedAt=50)]
        manager = self.manager('', den)

        manager.resetReachabilityState()

        self.assertEqual((den.pendingReachabilityRequests, den.pendingSecureRequests), (0, 0))
        self.assertEqual(vars(den.connections[0]), {'hasPendingRequest': False, 'lastTestedAt': None})
        self.assertFalse(manager.hasPendingRequests())


class ServerListTest(ManagerTestCase):
    def test_the_lists(self):
        den, down = Server('den', pending=1), Server('down', reachable=False)
        den.connections = [SimpleNamespace(address='https://den.example:32400')]
        manager = self.manager('', den, down)
        manager.serversByUuid['myplex'] = Server('myplex')

        self.assertEqual(sorted(s.uuid for s in manager.getServers()), ['den', 'down'])
        self.assertEqual([s.uuid for s in manager.connectedServers], ['den'])
        self.assertEqual(manager.allConnections, ['https://den.example:32400'])
        self.assertTrue(manager.hasPendingRequests())
        self.assertEqual((manager.getServer(None), manager.getServer('den')), (None, den))

    def test_a_known_server_is_merged(self):
        den, again = Server('den'), Server('den')
        manager = self.manager('', den)

        merged = manager.mergeServer(again)

        self.assertEqual((merged, den.merged, manager.getServers()), (den, again, [den]))

    def test_a_server_left_without_connections_is_removed(self):
        den, friend = Server('den'), Server('friend')
        den.keepAfterRefresh = False
        manager = self.manager('', den, friend)
        manager.setSelectedServer(den, force=True)
        manager.transcodeServer = manager.channelServer = den

        manager.updateFromConnectionType([], MYPLEX)

        self.assertEqual([s.uuid for s in manager.getServers()], ['friend'])
        self.assertEqual((manager.selectedServer, manager.transcodeServer, manager.channelServer), (None, None, None))


class AccountChangeTest(ManagerTestCase):
    def test_another_user_starts_a_new_search(self):
        self.interface.setPreference('lastServerId.2', 'cabin')
        den = Server('den')
        manager = self.manager('', den)
        manager.setSelectedServer(den, force=True)

        manager.onAccountChange(Account(ID='2'), reallyChanged=True)

        self.assertIsNone(manager.selectedServer)
        self.assertTrue(den.cancelled)
        self.assertEqual(manager.searchContext.preferredServer, 'cabin')
        self.refreshResources.assert_called_once_with()

    def test_the_same_user_again_keeps_everything(self):
        den = Server('den')
        manager = self.manager('', den)
        manager.setSelectedServer(den, force=True)

        manager.onAccountChange(self.account, reallyChanged=False)

        self.assertIs(manager.selectedServer, den)
        self.refreshResources.assert_not_called()

    def test_signing_out_drops_plex_tv_servers(self):
        den, box = Server('den'), Server('box')
        den.keepAfterRefresh = False
        manager = self.manager('', den, box)

        manager.onAccountChange(Account(signed_in=False))

        self.assertEqual([s.uuid for s in manager.getServers()], ['box'])


class SavedStateTest(ManagerTestCase):
    LOCAL_SECURE = 'https://10-0-0-5.0123abcd.plex.direct:32400'
    LOCAL_PLAIN = 'http://10.0.0.5:32400'
    REMOTE_SECURE = 'https://203-0-113-9.0123abcd.plex.direct:32400'

    def setUp(self):
        super().setUp()
        self.account.isAuthenticated = False  # loading tests nothing: the servers stay as saved

    def saved(self):
        den = plexserver.createPlexServerForName('den-uuid-0001', 'Den')
        den.owned = True
        Connection = plexconnection.PlexConnection
        den.connections = [
            Connection(Connection.SOURCE_MYPLEX, self.LOCAL_SECURE, True, 'tok'),
            Connection(Connection.SOURCE_DISCOVERED, self.LOCAL_PLAIN, True, None),
            Connection(Connection.SOURCE_MYPLEX, self.REMOTE_SECURE, False, 'tok'),
        ]
        away = plexserver.createPlexServerForName('away-uuid-0002', 'Away')
        away.connections = [
            Connection(Connection.SOURCE_MYPLEX, 'https://198-51-100-7.4567ef.plex.direct:32400', False, 't')
        ]
        secondary = plexserver.createPlexServerForName('second-uuid-3', 'Secondary')
        secondary.serverClass = 'secondary'
        manager = self.manager('', den, away, secondary)
        manager.saveState()

    def test_the_server_list_is_read_back(self):
        self.saved()

        manager = self.manager()

        self.assertEqual(sorted(manager.serversByUuid), ['away-uuid-0002', 'den-uuid-0001'])
        den = manager.serversByUuid['den-uuid-0001']
        self.assertEqual((den.name, den.owned), ('Den', True))
        self.assertEqual(
            [(c.address, c.isLocal, c.token, c.isFallback, repr(c.sources)) for c in den.connections],
            [
                (self.REMOTE_SECURE, False, 'tok', False, 'MYPLEX'),
                (self.LOCAL_SECURE, True, 'tok', False, 'MYPLEX'),
                (self.LOCAL_PLAIN, True, None, True, 'DISCOVERED'),
            ],
        )
        self.app.trigger.assert_any_call('loaded:server_connections', servers=mock.ANY, source='stored')

    def test_local_mode_keeps_only_lan_connections(self):
        self.saved()

        with mock.patch.object(pnUtil, 'LOCAL_MODE', True):
            manager = self.manager()

        self.assertEqual(list(manager.serversByUuid), ['den-uuid-0001'])
        self.assertEqual([c.address for c in manager.serversByUuid['den-uuid-0001'].connections], [self.LOCAL_PLAIN])

    def test_a_plex_direct_lan_address_becomes_a_direct_one_in_local_mode(self):
        saved = {
            'servers': [
                {
                    'name': 'Den',
                    'uuid': 'den-uuid-0001',
                    'owned': True,
                    'connections': [
                        {'sources': 4, 'address': self.LOCAL_SECURE, 'isLocal': True, 'isSecure': True, 'token': 'tok'},
                        {
                            'sources': 2,
                            'address': 'http://10.0.0.6:None',
                            'isLocal': True,
                            'isSecure': False,
                            'token': None,
                        },
                    ],
                }
            ]
        }
        self.interface.setRegistry('PlexServerManager', json.dumps(saved))

        with mock.patch.object(pnUtil, 'LOCAL_MODE', True):
            manager = self.manager()

        self.assertEqual([c.address for c in manager.serversByUuid['den-uuid-0001'].connections], [self.LOCAL_PLAIN])

    def test_an_unreadable_list_loads_nothing(self):
        for value in ('{broken', 'null'):
            with self.subTest(value=value):
                self.interface.setRegistry('PlexServerManager', value)

                self.assertEqual(self.manager().serversByUuid, {})

    def test_clearing_the_list(self):
        self.saved()
        manager = self.manager()

        manager.clearServers()
        cleared = json.loads(self.interface.getRegistry('PlexServerManager'))
        manager.clearState()

        self.assertEqual((manager.serversByUuid, cleared), ({}, {'servers': []}))
        self.assertFalse(self.interface.getRegistry('PlexServerManager'))


class ManualConnectionsTest(ManagerTestCase):
    def setUp(self):
        super().setUp()
        self.account.isAuthenticated = False
        libUtil.setSetting('manual_ip_0', '192.168.0.20')
        stored = [{'connection': '192.168.0.30', 'port': '32401', 'token': 'T3', 'name': 'Attic'}, {'name': 'none'}]
        libUtil.setSetting('local_servers_json', json.dumps(stored))

    def test_the_connections_set_up(self):
        connections = self.manager().getManualConnections()

        self.assertEqual(
            [(c.connection, str(c.port), c.token, c.name) for c in connections],
            [('192.168.0.20', '32400', None, None), ('192.168.0.30', '32401', 'T3', 'Attic')],
        )

    def test_each_is_asked_who_it_is(self):
        self.manager().refreshManualConnections()

        asked = [(c.args[0].url, c.args[1].serverAddress, c.args[1].name) for c in self.app.startRequest.call_args_list]
        self.assertEqual(
            asked,
            [
                ('http://192.168.0.20:32400/identity', 'http://192.168.0.20:32400', None),
                ('http://192.168.0.30:32401/identity', 'http://192.168.0.30:32401', 'Attic'),
            ],
        )

    def test_none_set_up(self):
        libUtil.setSetting('manual_ip_0', '')
        libUtil.setSetting('local_servers_json', '')

        self.manager().refreshManualConnections()

        self.app.startRequest.assert_not_called()

    def test_an_answer_adds_the_server(self):
        manager = self.manager()
        context = SimpleNamespace(
            serverAddress='http://192.168.0.30:32401', address='192.168.0.30', token='T3', name=''
        )
        response = SimpleNamespace(
            isSuccess=lambda: True,
            getBodyXml=lambda: ElementTree.fromstring('<MediaContainer machineIdentifier="attic-uuid"/>'),
        )

        manager.onManualConnectionsResponse(None, response, context)

        server = manager.serversByUuid['attic-uuid']
        self.assertEqual((server.name, server.sourceType), ('192.168.0.30', MANUAL))
        self.assertEqual(
            [(c.address, c.token, c.isLocal, c.sources) for c in server.connections],
            [('http://192.168.0.30:32401', 'T3', True, MANUAL)],
        )

    def test_no_server_from_a_failed_or_anonymous_answer(self):
        manager = self.manager()
        context = SimpleNamespace(
            serverAddress='http://192.168.0.30:32401', address='192.168.0.30', token=None, name=''
        )
        for success, body in ((False, '<MediaContainer machineIdentifier="x"/>'), (True, '<MediaContainer/>')):
            with self.subTest(success=success, body=body):
                response = SimpleNamespace(isSuccess=lambda: success, getBodyXml=lambda: ElementTree.fromstring(body))

                manager.onManualConnectionsResponse(None, response, context)

        self.assertEqual(manager.serversByUuid, {})


class TranscodeServerTest(ManagerTestCase):
    """A synced selected server hands transcoding to the best reachable server that can do it."""

    def setUp(self):
        super().setUp()
        self.cabin = Server('cabin', synced=True)
        self.den = Server('den', owned=True)
        self.friend = Server('friend')

    def chosen(self, transcode_type, *servers):
        manager = self.manager('', self.cabin, *servers)
        manager.selectedServer = self.cabin
        return manager.getTranscodeServer(transcode_type)

    def test_a_server_that_transcodes_that_type(self):
        self.den.supportsVideoTranscoding = True

        self.assertIs(self.chosen('video', self.den), self.den)

    def test_not_one_that_cant(self):
        self.assertIs(self.chosen('video', self.den), self.cabin)

    def test_any_type_the_best_reachable_server(self):
        self.assertIs(self.chosen(None, self.friend, self.den), self.den)


class ManualConnectionChangeTest(ManagerTestCase):
    """Changed manual connections are all cleared; a selected server reached only through one stays selected."""

    def attic(self, listed_elsewhere):
        attic = Server('attic')
        attic.activeConnection.sources = MANUAL
        attic.keepAfterRefresh = listed_elsewhere
        return attic

    def changed(self, attic):
        manager = self.manager('', attic)
        manager.setSelectedServer(attic, force=True)
        manager.onManualConnectionChange()
        return manager

    def test_a_server_reached_only_manually_stays_selected(self):
        attic = self.attic(listed_elsewhere=False)
        connection = attic.activeConnection

        manager = self.changed(attic)

        self.assertIs(manager.selectedServer, attic)
        self.assertEqual((attic.activeConnection, attic.connections), (connection, [connection]))

    def test_a_server_still_listed_is_left_as_it_is(self):
        attic = self.attic(listed_elsewhere=True)

        manager = self.changed(attic)

        self.assertEqual((manager.selectedServer, attic.connections), (attic, []))
