"""
lib/stored_servers.py: the Silo or Jellyfin servers this Kodi knows, kept in a setting as JSON (the one start-up opens
stored last), and the user menu's Switch server picker over them.
"""

import json
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True  # importing lib.windows starts lib.player's monitor thread otherwise

from lib import stored_servers  # noqa: E402
from lib.stored_servers import ADD_SERVER, ServerList, StoredServer, normalizeUrl  # noqa: E402

from .base import KodiTestCase  # noqa: E402

SETTING = 'test_servers_json'
TWO = [
    {'base_url': 'http://a.lan:8096', 'server_id': 'srv-1', 'name': 'A'},
    {'base_url': 'http://b.lan:8096', 'server_id': 'srv-2', 'name': 'B', 'version': '10.11.0'},
]


class StoredServerTest(KodiTestCase):
    def test_a_version_is_stored_only_when_known(self):
        self.assertEqual(StoredServer('http://a', 'srv-1', 'A').toJson(),
                         {'base_url': 'http://a', 'server_id': 'srv-1', 'name': 'A'})
        self.assertEqual(StoredServer('http://a', 'srv-1', 'A', version='10.11.0').toJson()['version'], '10.11.0')

    def test_what_people_type_becomes_a_base_url(self):
        self.assertEqual(normalizeUrl(' media.lan:8096/ '), 'http://media.lan:8096')
        self.assertEqual(normalizeUrl('https://media.example.com/jf/'), 'https://media.example.com/jf')


class ServerListTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.servers = ServerList(SETTING)

    def test_reads_the_stored_servers_in_order(self):
        ENV.settings[SETTING] = json.dumps(TWO)

        stored = self.servers.all()

        self.assertEqual([(s.baseUrl, s.serverId, s.name, s.version) for s in stored],
                         [('http://a.lan:8096', 'srv-1', 'A', ''), ('http://b.lan:8096', 'srv-2', 'B', '10.11.0')])

    def test_nothing_stored_or_unreadable_is_no_servers(self):
        self.assertEqual(self.servers.all(), [])
        ENV.settings[SETTING] = '{not json'
        self.assertEqual(self.servers.all(), [])

    def test_entries_without_an_address_or_id_are_skipped(self):
        ENV.settings[SETTING] = json.dumps([{'base_url': 'http://a'}, {'server_id': 'x'}, 'junk', TWO[0]])

        self.assertEqual([s.serverId for s in self.servers.all()], ['srv-1'])

    def test_save_writes_them_back(self):
        self.servers.save([StoredServer('http://a.lan:8096', 'srv-1', 'A')])

        self.assertEqual(json.loads(ENV.settings[SETTING]), [TWO[0]])

    def test_store_puts_a_server_last_in_place_of_its_old_address(self):
        ENV.settings[SETTING] = json.dumps(TWO)

        self.servers.store(StoredServer('http://a2.lan:8096', 'srv-1', 'A'))

        self.assertEqual([(s.serverId, s.baseUrl) for s in self.servers.all()],
                         [('srv-2', 'http://b.lan:8096'), ('srv-1', 'http://a2.lan:8096')])

    def test_use_makes_a_server_the_one_start_up_opens(self):
        ENV.settings[SETTING] = json.dumps(TWO)

        self.servers.use('srv-1')

        self.assertEqual([s.serverId for s in self.servers.all()], ['srv-2', 'srv-1'])


class PickTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ENV.settings[SETTING] = json.dumps(TWO)
        self.servers = ServerList(SETTING)
        self.picker = mock.patch.object(stored_servers, 'showOptionsDialog').start()
        self.addCleanup(mock.patch.stopall)
        self.add = mock.Mock(return_value=None)

    def test_lists_the_servers_the_one_in_use_selected_then_add_server(self):
        self.picker.return_value = None

        self.assertIsNone(self.servers.pick(self.add))

        heading, options = self.picker.call_args[0][:2]
        self.assertEqual(heading, 'Switch server')
        self.assertEqual(options, [('srv-1', 'A (http://a.lan:8096)'), ('srv-2', 'B (http://b.lan:8096)'),
                                   (ADD_SERVER, 'Add server')])
        self.assertEqual(self.picker.call_args.kwargs['selected_idx'], 1)
        self.add.assert_not_called()

    def test_the_server_in_use_changes_nothing(self):
        self.picker.return_value = 'srv-2'

        self.assertIsNone(self.servers.pick(self.add))
        self.assertEqual([s.serverId for s in self.servers.all()], ['srv-1', 'srv-2'])

    def test_another_server_is_used_and_the_previous_one_returned(self):
        self.picker.return_value = 'srv-1'

        self.assertEqual(self.servers.pick(self.add), 'srv-2')
        self.assertEqual([s.serverId for s in self.servers.all()], ['srv-2', 'srv-1'])

    def test_add_server_asks_for_one(self):
        self.picker.return_value = ADD_SERVER
        self.add.return_value = StoredServer('http://c.lan:8096', 'srv-3', 'C')

        self.assertEqual(self.servers.pick(self.add), 'srv-2')
        self.add.assert_called_once_with()

    def test_add_server_given_up_or_the_same_server_returns_none(self):
        self.picker.return_value = ADD_SERVER

        self.assertIsNone(self.servers.pick(self.add))
        self.add.return_value = StoredServer('http://b2.lan:8096', 'srv-2', 'B')
        self.assertIsNone(self.servers.pick(self.add))

    def test_with_no_servers_nothing_is_selected(self):
        ENV.settings[SETTING] = ''
        self.picker.return_value = None

        self.servers.pick(self.add)

        self.assertIsNone(self.picker.call_args.kwargs['selected_idx'])
