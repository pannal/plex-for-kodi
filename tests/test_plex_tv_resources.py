"""
The account's servers from plex.tv (plexnet.myplexmanager): asking plex.tv for them, each server in its answer
becoming a PlexServer with its plex.tv connections and token, devices that aren't servers left out, the servers
handed to the server manager as plex.tv's, and plex.tv's own servers (plexnet.myplexserver): plex.tv itself and
Discover, with Discover's rows. Also each server's own access token, fetched for local mode
(MyPlexAccount.fetchServerTokens()). Answers are synthetic; nothing reaches plex.tv.
"""

from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from plexnet import myplexaccount, myplexmanager, plexapp, plexconnection, plexresource, plexserver
from plexnet import util as pnUtil

from .base import KodiTestCase, ensure_plex_interface

Connection = plexconnection.PlexConnection

DEN = (
    '<Device name="Den" product="Plex Media Server" productVersion="1.41.3.9314-a0bfb8370" platform="Linux" '
    'clientIdentifier="den-uuid" provides="server" owned="1" accessToken="den-token" publicAddressMatches="1" '
    'httpsRequired="0" synced="0" dnsRebindingProtection="1" sourceTitle="">'
    '<Connection protocol="https" address="10.0.0.5" port="32400" '
    'uri="https://10-0-0-5.0123abcd.plex.direct:32400" local="1"/>'
    '<Connection protocol="https" address="203.0.113.9" port="32400" '
    'uri="https://203-0-113-9.0123abcd.plex.direct:32400" local="0"/>'
    '</Device>'
)
FRIEND = (
    '<Device name="Friend" product="Plex Media Server" productVersion="1.40.0.7998-c29d4c0c8" platform="Windows" '
    'clientIdentifier="friend-uuid" provides="server" owned="0" accessToken="friend-token" publicAddressMatches="0" '
    'httpsRequired="1" synced="0" sourceTitle="pat">'
    '<Connection protocol="https" address="198.51.100.7" port="32400" '
    'uri="https://198-51-100-7.4567cdef.plex.direct:32400" local="0"/>'
    '</Device>'
)
PHONE = (
    '<Device name="Phone" product="Plex for Android (Mobile)" productVersion="10.0" platform="Android" '
    'clientIdentifier="phone-uuid" provides="player,controller" owned="1" accessToken="phone-token"/>'
)


def container(*devices):
    return '<MediaContainer size="{0}">{1}</MediaContainer>'.format(len(devices), ''.join(devices))


class Event:
    """What requests hands back: the answer's status and body."""

    def __init__(self, status, text=''):
        self.status_code = status
        self.text = text
        self.content = text.encode('utf-8')
        self.headers = {}
        self.reason = 'OK' if status < 300 else 'Error'

    def close(self):
        pass


class PlexTvTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.account = SimpleNamespace(
            isSecure=True,
            authToken='account-token',
            ID='1',
            isSignedIn=True,
            isOffline=False,
            isAuthenticated=True,
            isActive=lambda: True,
            signOut=mock.Mock(),
        )
        self.servers = mock.Mock(selectedServer=None)
        self.app = mock.Mock()
        for target, name, value in (
            (plexapp, 'ACCOUNT', self.account),
            (plexapp, 'SERVERMANAGER', self.servers),
            (pnUtil, 'APP', self.app),
            (pnUtil, 'NO_HOST_CHECK', True),
            (pnUtil, 'CHECK_LOCAL', False),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)


class RefreshTest(PlexTvTestCase):
    def asked(self, force=False):
        myplexmanager.MyPlexManager().refreshResources(force)
        (request, context), _ = self.app.startRequest.call_args
        return request, context

    def test_plex_tv_is_asked_for_the_servers(self):
        request, context = self.asked()

        self.assertTrue(request.url.startswith('https://plex.tv/pms/resources'), request.url)
        self.assertIn('includeHttps=1', request.url)
        self.assertEqual((context.requestType, context.timeout), ('resources', pnUtil.PLEXTV_TIMEOUT))
        self.assertEqual(request.session.headers['Accept'], 'application/xml')
        self.assertEqual(request.session.headers['X-Plex-Token'], 'account-token')

    def test_secure_connections_only_when_the_account_wants_them(self):
        self.account.isSecure = False

        request, _ = self.asked()

        self.assertNotIn('includeHttps', request.url)

    def test_forcing_it_tests_every_server_again(self):
        self.asked()
        self.servers.resetLastTest.assert_not_called()

        self.asked(force=True)

        self.servers.resetLastTest.assert_called_once_with()


class AnswerTest(PlexTvTestCase):
    def answered(self, event):
        manager = myplexmanager.MyPlexManager()
        manager.refreshResources()
        (request, context), _ = self.app.startRequest.call_args
        request.onResponse(event, context)
        return manager

    def found(self):
        (servers, source), _ = self.servers.updateFromConnectionType.call_args
        self.assertEqual(source, Connection.SOURCE_MYPLEX)
        return servers

    def test_each_server_with_its_plex_tv_connections(self):
        manager = self.answered(Event(200, container(DEN, FRIEND, PHONE)))

        den, friend = self.found()
        self.assertTrue(manager.gotResources)
        self.assertEqual(
            [(s.uuid, s.name, s.owned, s.owner, s.platform, s.rawVersion) for s in (den, friend)],
            [
                ('den-uuid', 'Den', True, '', 'Linux', '1.41.3.9314-a0bfb8370'),
                ('friend-uuid', 'Friend', False, 'pat', 'Windows', '1.40.0.7998-c29d4c0c8'),
            ],
        )
        self.assertEqual(
            [(c.address, c.isLocal, c.token, c.sources) for c in den.connections],
            [
                ('https://203-0-113-9.0123abcd.plex.direct:32400', False, 'den-token', Connection.SOURCE_MYPLEX),
                ('https://10-0-0-5.0123abcd.plex.direct:32400', True, 'den-token', Connection.SOURCE_MYPLEX),
            ],
        )
        self.assertEqual(
            [(c.address, c.token, c.isFallback) for c in friend.connections],
            [
                ('https://198-51-100-7.4567cdef.plex.direct:32400', 'friend-token', False),
                ('http://198.51.100.7:32400', 'friend-token', True),
            ],
        )

    def test_what_a_server_says_about_itself(self):
        self.answered(Event(200, container(DEN, FRIEND)))

        den, friend = self.found()
        self.assertEqual(
            [(s.sameNetwork, s.synced, s.dnsRebindingProtection, s.DEFER_HUBS) for s in (den, friend)],
            [(True, False, True, False), (False, False, False, False)],
        )
        self.assertEqual(den.versionNorm, pnUtil.normalizedVersion('1.41.3.9314-a0bfb8370'))

    def test_everyone_hears_what_plex_tv_listed(self):
        self.answered(Event(200, container(DEN)))

        servers = self.found()
        self.app.trigger.assert_called_once_with('loaded:myplex_servers', servers=servers, source='myplex')

    def test_no_servers_listed(self):
        manager = self.answered(Event(200, container(PHONE)))

        self.assertEqual(self.found(), [])
        self.assertTrue(manager.gotResources)

    def test_a_failed_answer_uses_the_last_good_one(self):
        self.answered(Event(200, container(DEN)))
        self.servers.reset_mock()

        manager = self.answered(Event(503))

        self.assertEqual([s.uuid for s in self.found()], ['den-uuid'])
        self.assertTrue(manager.gotResources)

    def test_401_on_resources_signs_out_when_online(self):
        self.answered(Event(200, container(DEN)))
        self.servers.reset_mock()
        self.account.signOut.reset_mock()

        self.answered(Event(401))

        self.account.signOut.assert_called_once_with(True)
        self.servers.updateFromConnectionType.assert_not_called()

    def test_401_on_resources_signs_out_when_offline_without_selected_server(self):
        self.account.isOffline = True
        self.servers.selectedServer = None

        self.answered(Event(401))

        self.account.signOut.assert_called_once_with(True)

    def test_401_on_resources_keeps_offline_session_when_server_is_selected(self):
        self.account.isOffline = True
        self.servers.selectedServer = mock.Mock()

        self.answered(Event(401))

        self.account.signOut.assert_not_called()

    def test_401_on_stale_resources_request_does_not_sign_out_new_token(self):
        manager = myplexmanager.MyPlexManager()
        manager.refreshResources()
        (request, context), _ = self.app.startRequest.call_args
        self.account.authToken = 'newer-token'

        request.onResponse(Event(401), context)

        self.account.signOut.assert_not_called()

    def test_token_change_after_request_construction_still_records_request_header_token(self):
        orig_request = myplexmanager.myplexrequest.MyPlexRequest

        def switching_request(path):
            req = orig_request(path)
            self.account.authToken = 'replacement-token'
            return req

        manager = myplexmanager.MyPlexManager()
        with mock.patch.object(myplexmanager.myplexrequest, 'MyPlexRequest', side_effect=switching_request):
            manager.refreshResources()
        (request, context), _ = self.app.startRequest.call_args

        self.assertEqual(context.requestToken, 'account-token')
        request.onResponse(Event(401), context)

        self.account.signOut.assert_not_called()
        self.servers.updateFromConnectionType.assert_not_called()

    def test_stale_resources_200_does_not_overwrite_cache_or_servers(self):
        pnUtil.INTERFACE.setRegistry('mpaResources', container(FRIEND), 'xml_cache')
        manager = myplexmanager.MyPlexManager()
        manager.refreshResources()
        (request, context), _ = self.app.startRequest.call_args
        self.account.authToken = 'newer-token'

        request.onResponse(Event(200, container(DEN)), context)

        self.assertEqual(pnUtil.INTERFACE.getRegistry('mpaResources', None, 'xml_cache'), container(FRIEND))
        self.servers.updateFromConnectionType.assert_not_called()
        self.app.trigger.assert_not_called()
        self.assertFalse(manager.gotResources)

    def test_stale_resources_error_does_not_touch_servers(self):
        pnUtil.INTERFACE.setRegistry('mpaResources', container(FRIEND), 'xml_cache')
        manager = myplexmanager.MyPlexManager()
        manager.refreshResources()
        (request, context), _ = self.app.startRequest.call_args
        self.account.authToken = 'newer-token'

        request.onResponse(Event(503), context)

        self.servers.updateFromConnectionType.assert_not_called()
        self.servers.resourcesUnavailable.assert_not_called()


class ServerTest(PlexTvTestCase):
    def server(self, xml):
        return plexserver.PlexServer(ElementTree.fromstring(xml))

    def test_the_same_server_is_the_same_uuid_and_owner(self):
        den = self.server(DEN)
        cases = [
            ('itself again', self.server(DEN), True),
            ('another', self.server(FRIEND), False),
            ('shared by someone else', self.server(DEN.replace('sourceTitle=""', 'sourceTitle="pat"')), False),
            ('nothing', None, False),
            ('not a server', plexresource.PlexResource(ElementTree.fromstring(DEN)), False),
        ]
        for label, other, expected in cases:
            with self.subTest(label):
                self.assertEqual((den == other, den != other), (expected, not expected))

    def test_a_server_without_a_version(self):
        server = self.server(DEN.replace(' productVersion="1.41.3.9314-a0bfb8370"', ''))

        self.assertEqual((server.rawVersion, server.versionNorm), (None, None))

    def test_how_it_is_shown_in_the_log(self):
        server = self.server(DEN)

        self.assertEqual(str(server), repr(server))
        self.assertIn("'Den' owned: True uuid: den-uuid", str(server))


class LanConnectionTest(PlexTvTestCase):
    """A plex.direct address found on the LAN also gets a direct http connection."""

    def resource(self, uri):
        xml = (
            '<Device name="Den" product="Plex Media Server" clientIdentifier="den-uuid" provides="server" '
            'accessToken="den-token" httpsRequired="0">'
            '<Connection protocol="https" address="10.0.0.5" port="32400" uri="{0}" local="1"/></Device>'
        ).format(uri)
        alive = SimpleNamespace(is_alive=True, max_rtt=1)
        with mock.patch.object(pnUtil, 'CHECK_LOCAL', True), mock.patch.dict(
            plexconnection.LOCALS_SEEN, clear=True
        ), mock.patch.object(plexconnection, 'ping', return_value=alive):
            return plexresource.PlexResource(ElementTree.fromstring(xml))

    def test_preferring_local_puts_it_first(self):
        with mock.patch.object(pnUtil, 'LOCAL_OVER_SECURE', True):
            resource = self.resource('https://10-0-0-5.0123abcd.plex.direct:32400')

        self.assertEqual(
            [(c.address, c.isFallback, c.sources) for c in resource.connections],
            [
                ('http://10.0.0.5:32400', False, Connection.SOURCE_DISCOVERED),
                ('https://10-0-0-5.0123abcd.plex.direct:32400', False, Connection.SOURCE_MYPLEX),
            ],
        )

    def test_none_without_a_port(self):
        resource = self.resource('https://10-0-0-5.0123abcd.plex.direct')

        self.assertEqual([c.address for c in resource.connections], ['https://10-0-0-5.0123abcd.plex.direct'])


class ServerTokensTest(PlexTvTestCase):
    """Local mode keeps each server's own access token: the server accepts it without plex.tv."""

    def fetched(self, get):
        with mock.patch('requests.get', get):
            return myplexaccount.MyPlexAccount.fetchServerTokens(None, 'user-token')

    def test_each_servers_token(self):
        no_id = DEN.replace('clientIdentifier="den-uuid"', 'clientIdentifier=""').replace('Den', 'Attic')
        body = container(DEN, FRIEND, PHONE, no_id).encode('utf-8')
        get = mock.Mock(return_value=SimpleNamespace(content=body))

        tokens = self.fetched(get)

        self.assertEqual(tokens, {'den-uuid': 'den-token', 'friend-uuid': 'friend-token'})
        (url,), kwargs = get.call_args
        self.assertEqual(
            (url, kwargs['headers']['X-Plex-Token']), ('https://plex.tv/api/resources?includeHttps=1', 'user-token')
        )

    def test_none_when_plex_tv_cant_be_asked(self):
        tokens = self.fetched(mock.Mock(side_effect=OSError('network is down')))

        self.assertEqual(tokens, {})


DISCOVER_LISTS = {
    '/hubs/sections/watchlist': (
        '<MediaContainer size="2">'
        '<Hub key="/hubs/sections/watchlist/continueWatching" hubIdentifier="watchlist.continueWatching" '
        'title="Continue Watching" type="mixed"/>'
        '<Hub key="/hubs/sections/watchlist/unknown" hubIdentifier="watchlist.unknown" title="Unknown" type="mixed"/>'
        '</MediaContainer>'
    ),
    '/hubs/sections/home': (
        '<MediaContainer size="2">'
        '<Hub key="/hubs/sections/home/trending-for-you" hubIdentifier="home.trending" title="Trending For You" '
        'type="mixed"/>'
        '<Hub key="/hubs/sections/home/coming-soon" hubIdentifier="home.comingSoon" title="Coming Soon" type="mixed"/>'
        '</MediaContainer>'
    ),
    '/hubs/sections/watchlist/continueWatching': (
        '<MediaContainer size="1" totalSize="1">'
        '<Video type="movie" ratingKey="5d77" guid="plex://movie/5d77" title="Film A" year="2024"/></MediaContainer>'
    ),
    '/hubs/sections/home/trending-for-you': (
        '<MediaContainer size="1" totalSize="1" title="Trending For You">'
        '<Video type="movie" ratingKey="5d78" guid="plex://movie/5d78" title="Film B" year="2025"/></MediaContainer>'
    ),
    '/hubs/sections/home/coming-soon': '<MediaContainer size="0"/>',
}


class PlexTvServerTest(PlexTvTestCase):
    """plex.tv and Discover as servers: their fixed connections, and Discover's rows."""

    def setUp(self):
        super().setUp()
        from plexnet import myplexserver, plexservermanager

        self.module = myplexserver
        self.serverManager = plexservermanager

    def test_plex_tv_itself(self):
        server = self.module.MyPlexServer()

        self.assertEqual((server.uuid, server.name, server.getToken()), ('myplex', 'plex.tv', 'account-token'))
        self.assertEqual([c.address for c in server.connections], ['https://plex.tv'])
        self.assertIs(server.activeConnection, server.connections[0])
        self.assertEqual(server.buildUrl('/pms/resources'), 'https://plex.tv/pms/resources')

    def test_a_node_address_goes_to_a_server_that_can_run_channels(self):
        server = self.module.MyPlexServer()
        lan = plexconnection.PlexConnection(Connection.SOURCE_MANUAL, 'http://10.0.0.5:32400', True, None)
        channels = plexserver.createPlexServerForConnection(lan)
        node = 'https://node.plexapp.com:32443/system/services/search'
        cases = [('one', channels, 'http://10.0.0.5:32400/system/services/search'), ('none', None, node)]
        for label, channel_server, expected in cases:
            with self.subTest(label), mock.patch.object(
                self.serverManager.MANAGER, 'getChannelServer', return_value=channel_server
            ):
                self.assertEqual(server.buildUrl(node), expected)

    def test_discover(self):
        server = self.module.PlexDiscoverServer()

        self.assertEqual((server.uuid, server.name, server.synced), ('plexdiscover', 'discover.plex.tv', True))
        self.assertEqual(server.activeConnection.address, 'https://discover.provider.plex.tv')

    def test_discover_leaves_a_rate_limit_to_the_add_on(self):
        retry = self.module.DiscoverRetry(3)

        self.assertEqual(
            [retry.is_retry('GET', status, True) for status in (429, 503)],
            [False, True],
        )

    def test_discovers_rows(self):
        server = self.module.PlexDiscoverServer()
        asked = []

        def query(path, params=None, **kwargs):
            asked.append((path, params.get('contentDirectoryID'), params.get('excludeFields')))
            return ElementTree.fromstring(DISCOVER_LISTS[path])

        with mock.patch.object(server, 'query', query):
            hubs = server.hubs()

        self.assertEqual(
            [(hub.key, hub.title, [item.title for item in hub.items]) for hub in hubs],
            [
                ('/hubs/sections/watchlist/continueWatching', 'Continue Watching', ['Film A']),
                ('/hubs/sections/home/trending-for-you', 'Discover: Trending For You', ['Film B']),
                ('/hubs/sections/home/coming-soon', 'Discover: Coming Soon', []),
            ],
        )
        self.assertTrue(all(hub.is_watchlist for hub in hubs))
        self.assertEqual(
            asked,
            [
                ('/hubs/sections/watchlist', None, 'summary'),
                ('/hubs/sections/home', None, 'summary'),
                ('/hubs/sections/watchlist/continueWatching', 'watchlist', None),
                ('/hubs/sections/home/trending-for-you', 'home', None),
                ('/hubs/sections/home/coming-soon', 'home', None),
            ],
        )
        self.assertEqual(
            server.currentHubs,
            {
                'None:watchlist.continueWatching': 'Continue Watching',
                'None:home.trending': 'Discover: Trending For You',
                'None:home.comingSoon': 'Discover: Coming Soon',
            },
        )
