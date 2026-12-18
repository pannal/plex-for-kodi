"""
lib/plex_watch_together: watch together on Plex (Plex Watch Together: a room on together.plex.tv, kept in step over
Plex's sync relay). A guest picks one of the rooms this account is in from Home's user menu and watches the room's
item from where the room is; the party keeps Kodi's player with the room - the room's pause and play, a member's seek,
and the drift the relay's position shows (a seek forward when behind, a slower tempo when a little ahead, Kodi 21+;
never a seek back: the member behind catches up on its side). A pause, play or seek here goes out to the room at once,
and this member is ready once the room's item has loaded here. The player and the relay connection
(plexnet.watchtogether.SessionSupervisor) are stand-ins.
"""

import json
from types import SimpleNamespace
from unittest import mock

import xbmc
from kodienv import ENV

ENV.abort_requested = True  # importing lib.player starts its monitor thread otherwise, and the run never ends
from plexnet import plexpeople, watchtogether

import lib.player  # noqa: F401 - see above
from lib import plex_watch_together as pwt
from lib import util, watch_together
from lib.windows import dialog, plexroomdialog
from lib.windows import watchtogether as dispatcher

from .base import KodiTestCase

KEY = '718821'
URI = 'server://abc123/com.plexapp.plugins.library/library/metadata/718821'
ANN = '{"deviceIdentifier":"a","deviceName":"TV","userID":"1"}'
BOB = '{"deviceIdentifier":"b","deviceName":"Web","userID":"2"}'


class FakePlayer:
    def __init__(self, key=KEY, position=100.0, paused=False):
        self.key, self.at, self.paused = key, position, paused
        self.buffering, self.tempoResult = False, True
        self.calls, self.notes = [], []

    def playingKey(self):
        return self.key

    def position(self):
        return self.at

    def isPaused(self):
        return self.paused

    def isBuffering(self):
        return self.buffering

    def seek(self, seconds):
        self.calls.append(('seek', round(seconds, 2)))
        self.at = seconds

    def setPaused(self, paused):
        self.calls.append(('paused', paused))
        self.paused = paused

    def setTempo(self, rate):
        self.calls.append(('tempo', rate))
        return self.tempoResult

    def notify(self, text):
        self.notes.append(text)


class FakeSupervisor:
    """plexnet.watchtogether.SessionSupervisor as a party uses it."""

    def __init__(self, forward_delay=0.0):
        remote = {'position': 0.0, 'paused': True, 'doSeek': False, 'setBy': None}
        self.session = SimpleNamespace(latency=SimpleNamespace(forward_delay=forward_delay), remote=remote, roster={})
        self.connected = True
        self.snapshots, self.readiness, self.calls = [], [], []
        self.on_state = self.on_start = None

    def outbound_state(self, local):
        self.snapshots.append(dict(local))
        self.calls.append('state')

    def request_seek(self):
        self.calls.append('seek')

    def send_now(self):
        self.calls.append('send')

    def mark_synced(self):
        self.calls.append('synced')

    def set_ready(self, ready, manually=False):
        self.readiness.append((ready, manually))

    def start(self):
        self.calls.append('start')
        if self.on_start:
            self.on_start(self)

    def stop(self, timeout=5.0):
        self.calls.append('stop')


class Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


def room(**changes):
    data = {
        'id': 'room-1',
        'title': 'Movie night',
        'sourceUri': URI,
        'syncplayHost': 'pop-fra00.syncplay.plex.services',
        'syncplayPort': 7776,
        'users': [{'id': 1, 'title': 'Ann'}, {'id': 2, 'username': 'bob'}, {'id': 3, 'title': 'Cy'}],
    }
    data.update(changes)
    return watchtogether.Room(data)


def party(player=None, forward_delay=0.0, now=1000.0, hosting=False):
    clock = Clock(now)
    p = pwt.Party(room(), KEY, player or FakePlayer(), FakeSupervisor(forward_delay), clock=clock, hosting=hosting,
                  selfId='1')
    return p, clock


def state(position, paused=False, doSeek=False):
    return {'position': position, 'paused': paused, 'doSeek': doSeek, 'setBy': BOB}


class PartySyncTest(KodiTestCase):
    def test_the_rooms_pause_pauses_its_item_here_and_goes_back_out_as_applied(self):
        p, _ = party(FakePlayer(position=100.0))

        p.onState(state(100.5, paused=True))

        self.assertEqual(p.player.calls, [('paused', True)])
        self.assertEqual(p.supervisor.snapshots[-1], {'position': 100.5, 'paused': True, 'doSeek': False})

    def test_the_rooms_play_plays_it(self):
        p, _ = party(FakePlayer(position=100.0, paused=True))

        p.onState(state(100.0))

        self.assertEqual(p.player.calls, [('paused', False)])

    def test_behind_the_room_it_seeks_forward_to_where_the_room_is_by_now(self):
        p, _ = party(FakePlayer(position=90.0), forward_delay=0.25)

        p.onState(state(100.0))

        self.assertEqual(p.player.calls, [('seek', 100.25)])
        self.assertEqual(p.supervisor.snapshots[-1]['position'], 100.25)

    def test_ahead_of_the_room_it_never_seeks_back(self):
        p, _ = party(FakePlayer(position=110.0))

        p.onState(state(100.0))

        self.assertEqual(p.player.calls, [])

    def test_a_little_ahead_it_plays_slower_until_back_with_the_room(self):
        p, _ = party(FakePlayer(position=102.0))

        p.onState(state(100.0))
        p.player.at = 100.5
        p.onState(state(100.0))

        self.assertEqual(p.player.calls, [('tempo', 0.95), ('tempo', 1.0)])

    def test_a_player_refusing_the_tempo_twice_is_left_at_its_small_drift(self):
        p, _ = party(FakePlayer(position=102.0))
        p.player.tempoResult = False

        for _ in range(4):
            p.onState(state(100.0))

        self.assertEqual(p.player.calls, [('tempo', 0.95), ('tempo', 0.95)])

    def test_a_tempo_not_possible_right_now_is_tried_again(self):
        p, _ = party(FakePlayer(position=102.0))
        p.player.tempoResult = None  # seeking or buffering

        for _ in range(3):
            p.onState(state(100.0))

        self.assertEqual(p.player.calls, [('tempo', 0.95)] * 3)

    def test_a_members_seek_moves_it_even_inside_the_drift_band(self):
        p, _ = party(FakePlayer(position=100.0))

        p.onState(state(101.0, doSeek=True))

        self.assertEqual(p.player.calls, [('seek', 101.0)])

    def test_no_seek_while_it_buffers_nor_within_three_seconds_of_the_last(self):
        p, clock = party(FakePlayer(position=50.0))
        p.player.buffering = True
        p.onState(state(100.0))
        self.assertEqual(p.player.calls, [])

        p.player.buffering = False
        p.onState(state(100.0))
        p.player.at = 50.0  # the seek fell short
        clock.now += 2.0
        p.onState(state(102.0))
        self.assertEqual(p.player.calls, [('seek', 100.0)])

        clock.now += 1.0
        p.onState(state(103.0))
        self.assertEqual(p.player.calls, [('seek', 100.0), ('seek', 103.0)])

    def test_nothing_is_applied_while_another_item_plays(self):
        p, _ = party(FakePlayer(key='other', position=10.0))

        p.onState(state(100.0, paused=True))

        self.assertEqual(p.player.calls, [])

    def test_nothing_is_applied_just_after_a_change_here(self):
        # last setBy wins, but only once ours lands: a State sent before it would undo it
        p, clock = party(FakePlayer(position=100.0))
        p.onLocalPause(False)

        p.onState(state(100.0, paused=True))
        self.assertEqual(p.player.calls, [])

        clock.now += 1.5
        p.onState(state(100.0, paused=True))
        self.assertEqual(p.player.calls, [('paused', True)])

    def test_its_position_goes_out_only_once_within_two_seconds_of_the_room(self):
        # a just-started item at 0 would otherwise become the room's position and drag everyone back
        p, _ = party(FakePlayer(position=0.0))
        p.onState(state(100.0))
        self.assertNotIn('synced', p.supervisor.calls)

        p.player.at = 99.0
        p.onState(state(100.0))
        self.assertIn('synced', p.supervisor.calls)

    def test_a_failing_apply_never_reaches_the_relay_connection(self):
        p, _ = party()
        p.player.position = mock.Mock(side_effect=RuntimeError('player gone'))

        with mock.patch.object(util, 'ERROR') as error:
            p.onState(state(100.0))

        error.assert_called_once_with()


class PartyLocalTest(KodiTestCase):
    def test_a_pause_here_goes_out_at_once(self):
        p, _ = party(FakePlayer(position=61.4, paused=True))

        p.onLocalPause(True)

        self.assertEqual(p.supervisor.snapshots, [{'position': 61.4, 'paused': True, 'doSeek': False}])
        self.assertEqual(p.supervisor.calls, ['state', 'send'])

    def test_play_here_goes_out_and_says_this_member_is_ready(self):
        p, _ = party(FakePlayer(position=61.4))

        p.onLocalPause(False)

        self.assertFalse(p.supervisor.snapshots[-1]['paused'])
        self.assertEqual(p.supervisor.readiness, [(True, True)])

    def test_a_seek_here_goes_out_as_the_rooms_seek(self):
        p, _ = party(FakePlayer(position=300.0))

        p.onLocalSeek(300.0)

        self.assertEqual(p.supervisor.calls, ['seek', 'state', 'send'])
        self.assertEqual(p.supervisor.snapshots[-1]['position'], 300.0)

    def test_the_players_own_event_for_a_room_change_is_not_the_users(self):
        p, clock = party(FakePlayer(position=100.0))
        p.onState(state(100.0, paused=True))
        del p.supervisor.calls[:]

        p.onLocalPause(True)  # Kodi's event for the pause the room made
        clock.now += 1.0
        p.onLocalPause(True)
        self.assertEqual(p.supervisor.calls, [])

        p.onLocalSeek(130.0)  # the user's own, in that time: another kind of change goes out
        self.assertEqual(p.supervisor.calls, ['seek', 'state', 'send'])

        clock.now += 1.0
        p.onLocalPause(True)
        self.assertEqual(p.supervisor.calls[-2:], ['state', 'send'])

    def test_events_for_another_item_or_after_the_room_ended_stay_here(self):
        p, _ = party(FakePlayer(key='other'))
        p.onLocalPause(True)
        p.onLocalSeek(5.0)

        p.player.key = KEY
        p.onGone()
        p.onLocalPause(True)

        self.assertEqual(p.supervisor.calls, [])


class PartyTickTest(KodiTestCase):
    def test_while_the_rooms_item_plays_its_position_goes_out_and_it_is_ready_once_loaded(self):
        p, _ = party(FakePlayer(position=42.0, paused=True))
        p.player.buffering = True
        p.tick()
        self.assertEqual(p.supervisor.snapshots[-1], {'position': 42.0, 'paused': True, 'doSeek': False})

        p.player.buffering = False
        p.tick()
        self.assertEqual(p.supervisor.readiness, [(False, False), (True, False)])

    def test_away_from_the_rooms_item_it_echoes_the_room_paused_and_is_not_ready(self):
        p, _ = party(FakePlayer(key=None))
        p.supervisor.session.remote['position'] = 812.0

        p.tick()

        self.assertEqual(p.supervisor.snapshots[-1], {'position': 812.0, 'paused': True, 'doSeek': False})
        self.assertEqual(p.supervisor.readiness, [(False, False)])

    def test_before_the_relay_answers_it_sends_the_start_paused(self):
        p, _ = party(FakePlayer(key=None))
        p.supervisor.session = None

        p.tick()

        self.assertEqual(p.supervisor.snapshots[-1], {'position': 0, 'paused': True, 'doSeek': False})

    def test_right_after_a_room_change_it_keeps_what_it_applied(self):
        # Kodi reports a pause a few ms late: sending its old state would undo the room's change
        p, _ = party(FakePlayer(position=100.0))
        p.onState(state(100.0, paused=True))
        p.player.paused = False

        p.tick()

        self.assertTrue(p.supervisor.snapshots[-1]['paused'])


class PartyEndTest(KodiTestCase):
    def test_the_room_ending_ends_the_sync_and_says_so_but_playback_goes_on(self):
        p, _ = party(FakePlayer(position=102.0))
        p.onState(state(100.0))  # a little ahead: slowed

        p.onGone()
        p.onState(state(10.0, paused=True))

        self.assertEqual(p.ended, 'gone')
        self.assertEqual(p.player.calls, [('tempo', 0.95), ('tempo', 1.0)])
        self.assertEqual(p.player.notes, ['The Watch Together room has ended'])

    def test_a_roster_or_readiness_change_redraws_the_rooms_screen(self):
        p, _ = party()
        shown = p.version

        p.onRoster(room(title='Film night'))
        p.onReady(BOB, True)
        p.onEvent('joined', BOB)

        self.assertEqual(p.version, shown + 3)
        self.assertEqual(p.room.title, 'Film night')


class SourceAndIdentityTest(KodiTestCase):
    def test_the_rooms_item_is_its_server_and_rating_key(self):
        self.assertEqual(pwt.parse_source_uri(URI), ('abc123', KEY))
        provider = 'provider://tv.plex.provider.library/' + URI + '?includeExternalMedia=1'
        self.assertEqual(pwt.parse_source_uri(provider), ('abc123', KEY))
        for uri in (None, '', 'provider://tv.plex.provider.vod/library/metadata/5d77', 'server://abc123/library/sections/1'):
            with self.subTest(uri):
                self.assertEqual(pwt.parse_source_uri(uri), (None, None))

    def identity(self, name):
        with mock.patch.object(pwt.plex, 'CLIENT_ID', 'kodi-client'), \
                mock.patch.object(pwt.plex, 'getFriendlyName', return_value=name), \
                mock.patch.object(pwt.plexapp, 'ACCOUNT', mock.Mock(ID=4242)):
            return pwt.identity()

    def test_this_kodi_and_account_name_it_to_the_relay(self):
        self.assertEqual(
            json.loads(self.identity('Living room')),
            {'deviceIdentifier': 'kodi-client', 'deviceName': 'Living room', 'userID': '4242'},
        )

    def test_a_long_device_name_is_cut_to_the_relays_limit(self):
        # the relay cuts an identity at 150 bytes blind, and a cut one can't be read back; json escapes each of
        # these characters to six bytes
        name = ''.join(map(chr, (0x5C45, 0x9593, 0x306E, 0x30C6, 0x30EC, 0x30D3))) * 10
        identity = self.identity(name)

        self.assertLess(len(identity.encode('utf-8')), 150)
        self.assertTrue(name.startswith(json.loads(identity)['deviceName']))


class FakeApi:
    def __init__(self, rooms=(), fail=None):
        self.listed, self.fail, self.left, self.created = list(rooms), fail, [], []

    def create(self, source_uri, title, users=None):
        if self.fail:
            raise self.fail
        self.created.append((source_uri, title, users))
        return room(title=title, users=[{'id': 4242, 'title': 'Me'}] + [{'id': i, 'title': f'P{i}'} for i in users])

    def rooms(self):
        if self.fail:
            raise self.fail
        return self.listed

    def leave(self, room_id):
        self.left.append(room_id)


class OpenRoomTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.server = mock.Mock()
        self.video = mock.Mock(ratingKey=KEY)
        self.server.getObject.return_value = self.video
        self.supervisors = []

        def supervisor(room, identity, token, ws_factory, **kwargs):
            sup = FakeSupervisor()
            sup.made = (room.id, json.loads(identity)['userID'], token, ws_factory)
            sup.on_start = lambda s: s.on_state(state(1234.0, paused=True))
            self.supervisors.append(sup)
            return sup

        account = mock.Mock(ID=4242, authToken='account-token')
        for patch in (
            mock.patch.object(pwt.watchtogether, 'SessionSupervisor', side_effect=supervisor),
            mock.patch.object(pwt, 'KodiPlayer', side_effect=lambda server: FakePlayer(key=None)),
            mock.patch.object(pwt.plexapp, 'SERVERMANAGER', mock.Mock(serversByUuid={'abc123': self.server})),
            mock.patch.object(pwt.plexapp, 'ACCOUNT', account),
            mock.patch.object(pwt.plex, 'CLIENT_ID', 'kodi-client'),
            mock.patch.object(pwt.plex, 'getFriendlyName', return_value='Living room'),
            mock.patch.object(pwt.Party, 'start'),  # no report thread here: tick() is tested on its own
            mock.patch.object(util, 'showNotification'),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(setattr, pwt, 'CURRENT', None)
        self.played = []

    def play(self, video, seconds):
        self.played.append((video, seconds))

    def notices(self):
        return [c.args[0] for c in util.showNotification.call_args_list]

    def test_a_guest_picks_a_room_and_watches_its_item_from_where_the_room_is(self):
        api = FakeApi([room(), room(id='room-2', title='Last week', endsAt=1)])
        offered = []

        def pick(heading, options):
            offered.extend(options)
            return 'join:room-1'

        pwt.openRoom(self.play, pick=pick, ask=lambda text: True, api=api)

        self.assertEqual(offered, [('join:room-1', ('Movie night', '3 participants'), False)])
        sup = self.supervisors[0]
        self.assertEqual(sup.made, ('room-1', '4242', 'account-token', watchtogether.RelayLink))
        self.assertEqual(self.played, [(self.video, 1234.0)])
        self.server.getObject.assert_called_once_with('/library/metadata/' + KEY)
        # stopped and chose to leave: out of the room on plex.tv, and off the relay
        self.assertEqual(api.left, ['room-1'])
        self.assertEqual(sup.calls[-1], 'stop')
        self.assertIsNone(pwt.current())

    def test_a_room_whose_item_is_on_no_server_here_is_not_joined(self):
        for uri in ('server://elsewhere/com.plexapp.plugins.library/library/metadata/1',
                    'provider://tv.plex.provider.vod/library/metadata/5d77'):
            with self.subTest(uri):
                util.showNotification.reset_mock()
                pwt.openRoom(self.play, pick=lambda h, o: 'join:room-1', api=FakeApi([room(sourceUri=uri)]))

                self.assertEqual(self.notices(), ["This room plays something from a server you can't reach"])
        self.assertEqual((self.supervisors, self.played), ([], []))

    def test_rooms_that_cant_be_loaded_say_so(self):
        pick = mock.Mock()
        pwt.openRoom(self.play, pick=pick, api=FakeApi(fail=watchtogether.WatchTogetherError('offline')))

        self.assertEqual(self.notices(), ["Couldn't load Watch Together rooms"])
        pick.assert_not_called()

    def test_no_room_says_so(self):
        pwt.openRoom(self.play, pick=mock.Mock(), api=FakeApi([room(endsAt=1)]))

        self.assertEqual(self.notices(), ["You're not in any Watch Together room"])

    def test_going_back_from_the_list_joins_nothing(self):
        pwt.openRoom(self.play, pick=lambda h, o: None, api=FakeApi([room()]))

        self.assertEqual((self.supervisors, self.played), ([], []))

    def test_staying_after_a_stop_shows_the_rooms_screen_and_back_keeps_the_room(self):
        api = FakeApi([room()])
        screens = []

        pwt.openRoom(self.play, pick=lambda h, o: 'join:room-1', ask=lambda text: False,
                     screen=lambda s: screens.append(s), api=api)

        session = pwt.current()
        self.assertEqual(screens, [session])
        self.assertEqual(api.left, [])
        self.assertNotIn('stop', self.supervisors[0].calls)

        # Home's Watch together again: the room's screen, its Play watches again
        answers = iter(['play', 'leave'])
        pwt.openRoom(self.play, pick=mock.Mock(side_effect=AssertionError('no rooms list in a room')),
                     ask=lambda text: False, screen=lambda s: next(answers), api=api)

        self.assertEqual(len(self.played), 2)
        self.assertEqual(api.left, ['room-1'])
        self.assertIsNone(pwt.current())

    def test_an_item_gone_from_the_server_says_so_and_shows_the_rooms_screen(self):
        self.server.getObject.side_effect = Exception('404')
        screens = []

        pwt.openRoom(self.play, pick=lambda h, o: 'join:room-1', screen=lambda s: screens.append('shown') or 'leave',
                     api=FakeApi([room()]))

        self.assertEqual(self.played, [])
        self.assertIn('This item is currently unavailable.', self.notices())
        self.assertEqual(screens, ['shown'])

    def test_home_closing_takes_this_kodi_off_the_relay_but_keeps_it_in_the_room(self):
        api = FakeApi([room()])
        pwt.openRoom(self.play, pick=lambda h, o: 'join:room-1', ask=lambda t: False, screen=lambda s: None, api=api)

        pwt.leaveCurrent()

        self.assertEqual(self.supervisors[0].calls[-1], 'stop')
        self.assertEqual(api.left, [])
        self.assertIsNone(pwt.current())


class PartyRowsTest(KodiTestCase):
    def test_the_room_what_to_do_and_who_is_in_it(self):
        p, _ = party()
        p.supervisor.session.roster = {ANN: {'isReady': True}, BOB + '_': {'isReady': False}}

        self.assertEqual(
            pwt.partyRows(p),
            [
                ('status', ('Movie night', 'Waiting for the host to start'), False),
                ('play', 'Play', False),
                ('leave', 'Leave room', False),
                dialog.optionGroup('Participants'),
                ('member', ('Ann', 'Ready'), False),
                ('member', ('bob', 'Joined'), False),
                ('member', ('Cy', 'Invited'), False),
            ],
        )

    def test_the_status_follows_the_room(self):
        p, _ = party(FakePlayer(key=None))
        p.onState(state(300.0, paused=True))
        self.assertEqual(pwt.partyRows(p)[0], ('status', ('Paused: Movie night', ''), False))

        p.onState(state(301.0))
        self.assertEqual(pwt.partyRows(p)[0], ('status', ('Playing: Movie night', ''), False))

    def test_play_and_leave_close_the_screen_other_rows_keep_it(self):
        session = SimpleNamespace(party=party()[0])
        self.assertFalse(pwt.choose(session, 'play'))
        self.assertFalse(pwt.choose(session, 'leave'))
        self.assertTrue(pwt.choose(session, 'member'))

    def test_the_screen_redraws_on_a_change_and_closes_when_the_room_ends(self):
        p, _ = party()
        session = SimpleNamespace(party=p, active=True)
        w = plexroomdialog.PlexRoomDialog.__new__(plexroomdialog.PlexRoomDialog)
        w.session, w.shownVersion, w.choice = session, p.version, None
        w.optionsList = mock.Mock(getSelectedPosition=mock.Mock(return_value=9))
        w.showOptions, w.doClose = mock.Mock(), mock.Mock()

        p.onReady(BOB, True)
        w.tick()
        w.showOptions.assert_called_once_with()
        self.assertEqual(w.selectedIdx, len(w.options) - 1)

        session.active = False
        w.tick()
        w.doClose.assert_called_once_with()
        self.assertIsNone(w.choice)


class HostPartyTest(KodiTestCase):
    def test_a_started_room_goes_out_as_the_hosts_play_once_its_item_plays(self):
        p, _ = party(FakePlayer(key=None), hosting=True)
        p.startRoom()
        p.onState(state(0.0, paused=True))  # a guest waiting at the start
        p.player.key, p.player.at = KEY, 0.4
        p.onState(state(0.0, paused=True))  # before the host's play went out: not applied
        self.assertEqual(p.player.calls, [])

        p.onLocalStart()

        self.assertEqual(p.supervisor.calls, ['synced', 'state', 'send'])
        self.assertEqual(p.supervisor.snapshots[-1], {'position': 0.4, 'paused': False, 'doSeek': False})
        self.assertEqual(p.supervisor.readiness, [(True, True)])

    def test_a_missed_start_event_is_caught_by_the_next_report(self):
        p, _ = party(FakePlayer(key=None), hosting=True)
        p.startRoom()
        p.player.key = KEY

        p.tick()

        self.assertIn({'position': 100.0, 'paused': False, 'doSeek': False}, p.supervisor.snapshots)
        self.assertIn('send', p.supervisor.calls)

    def test_a_host_waiting_to_start_is_ready_a_guest_away_from_the_item_is_not(self):
        host, _ = party(FakePlayer(key=None), hosting=True)
        guest, _ = party(FakePlayer(key=None))

        host.tick()
        guest.tick()

        self.assertEqual(host.supervisor.readiness, [(True, False)])
        self.assertEqual(guest.supervisor.readiness, [(False, False)])

    def test_everyone_invited_and_ready_starts_the_room(self):
        p, _ = party(hosting=True)  # the host is user 1; Ann, bob (2) and Cy (3) are in the room
        self.assertFalse(p.everyoneReady())

        p.supervisor.session.roster = {BOB: {'isReady': True}}
        self.assertFalse(p.everyoneReady())

        cy = '{"deviceIdentifier":"c","deviceName":"Cy","userID":"3"}'
        p.supervisor.session.roster = {BOB: {'isReady': True}, cy: {'isReady': True}}
        self.assertTrue(p.everyoneReady())

        p.room = room(users=[{'id': 1, 'title': 'Ann'}])  # no one else
        self.assertFalse(p.everyoneReady())

    def test_the_hosts_screen_before_and_after_the_start(self):
        p, _ = party(FakePlayer(key=None), hosting=True)
        p.supervisor.session.roster = {BOB: {'isReady': True}}

        self.assertEqual(
            pwt.partyRows(p),
            [
                ('status', ('Up next: Movie night', '1 of 2 ready'), False),
                ('start', 'Start for everyone', False),
                ('leave', 'Leave room', False),
                dialog.optionGroup('Participants'),
                ('member', ('Ann', 'Host'), False),
                ('member', ('bob', 'Ready'), False),
                ('member', ('Cy', 'Invited'), False),
            ],
        )
        self.assertFalse(pwt.choose(SimpleNamespace(party=p), 'start'))

        p.startRoom()
        p.onState(state(30.0))
        self.assertEqual(pwt.partyRows(p)[:2], [('status', ('Playing: Movie night', ''), False), ('play', 'Play', False)])

    def test_the_hosts_screen_closes_to_start_once_everyone_is_ready(self):
        p, _ = party(hosting=True)
        cy = '{"deviceIdentifier":"c","deviceName":"Cy","userID":"3"}'
        w = plexroomdialog.PlexRoomDialog.__new__(plexroomdialog.PlexRoomDialog)
        w.session, w.shownVersion, w.choice = SimpleNamespace(party=p, active=True), p.version, None
        w.optionsList, w.showOptions, w.doClose = mock.Mock(), mock.Mock(), mock.Mock()

        w.tick()
        w.doClose.assert_not_called()

        p.supervisor.session.roster = {BOB: {'isReady': True}, cy: {'isReady': True}}
        w.tick()
        w.doClose.assert_called_once_with()
        self.assertEqual(w.choice, 'start')


class HostItemTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.server = mock.Mock(uuid='abc123')
        self.video = mock.Mock(ratingKey=718821, title='Heat', server=self.server)
        self.supervisors = []

        def supervisor(room, identity, token, ws_factory, **kwargs):
            sup = FakeSupervisor()
            sup.made = room.id
            self.supervisors.append(sup)
            return sup

        account = mock.Mock(ID='4242', authToken='account-token')
        for patch in (
            mock.patch.object(pwt.watchtogether, 'SessionSupervisor', side_effect=supervisor),
            mock.patch.object(pwt, 'KodiPlayer', side_effect=lambda server: FakePlayer(key=None)),
            mock.patch.object(pwt.plexapp, 'ACCOUNT', account),
            mock.patch.object(pwt.plex, 'CLIENT_ID', 'kodi-client'),
            mock.patch.object(pwt.plex, 'getFriendlyName', return_value='Living room'),
            mock.patch.object(pwt.Party, 'start'),
            mock.patch.object(util, 'showNotification'),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(setattr, pwt, 'CURRENT', None)
        self.people = [plexpeople.Invitee(7, 'Ann', '', False), plexpeople.Invitee(8, 'bob', '', True)]
        self.played = []

    def play(self, video, seconds):
        self.played.append((video, seconds))

    def notices(self):
        return [c.args[0] for c in util.showNotification.call_args_list]

    def host(self, api, screen, pick=lambda heading, people: people[:1], ask=lambda text: False):
        pwt.hostItem(self.video, self.play, invitees=lambda video: self.people, pickPeople=pick, screen=screen,
                     ask=ask, api=api)

    def test_the_host_invites_people_into_a_new_room_and_waits_on_its_screen(self):
        api, screens = FakeApi(), []

        self.host(api, screen=lambda s: screens.append(s) or 'leave')

        self.assertEqual(api.created, [(URI, 'Heat', [7])])
        self.assertTrue(screens[0].party.hosting)
        self.assertEqual(screens[0].party.selfId, '4242')
        self.assertEqual(self.played, [])
        self.assertEqual(api.left, ['room-1'])  # left from its screen

    def test_start_for_everyone_plays_the_item_from_the_start_and_starts_the_room(self):
        api, screens = FakeApi(), iter(['start', 'leave'])
        sessions = []

        self.host(api, screen=lambda s: sessions.append(s) or next(screens))

        self.assertEqual(self.played, [(self.video, 0.0)])
        self.assertTrue(sessions[0].party.startedHere)

    def test_no_one_to_invite_says_so(self):
        self.people = []
        api = FakeApi()

        self.host(api, screen=mock.Mock())

        self.assertEqual(self.notices(), ['No one to invite'])
        self.assertEqual(api.created, [])

    def test_backing_out_of_the_people_picker_makes_no_room(self):
        api = FakeApi()
        for pick in (lambda h, p: None, lambda h, p: []):
            self.host(api, screen=mock.Mock(), pick=pick)

        self.assertEqual((api.created, self.supervisors), ([], []))

    def test_a_room_plex_tv_wont_make_says_so(self):
        api = FakeApi(fail=watchtogether.WatchTogetherError('POST /rooms -> 500'))

        self.host(api, screen=mock.Mock())

        self.assertEqual(self.notices(), ["Couldn't start Watch together"])
        self.assertEqual(self.supervisors, [])

    def test_an_item_without_its_servers_id_cant_be_watched_together(self):
        self.server.uuid = None
        api = FakeApi()

        self.host(api, screen=mock.Mock())

        self.assertEqual(self.notices(), ["This item can't be watched together"])
        self.assertEqual(api.created, [])

    def test_in_this_items_room_its_screen_opens(self):
        api = FakeApi()
        self.host(api, screen=lambda s: None)  # back from the screen: still in the room
        screens = []

        self.host(api, screen=lambda s: screens.append(s) or None)

        self.assertEqual(len(api.created), 1)
        self.assertEqual(screens, [pwt.current()])

    def test_in_another_room_it_asks_to_leave_it_first(self):
        api = FakeApi()
        self.host(api, screen=lambda s: None)
        self.video.ratingKey = 1

        self.host(api, screen=lambda s: None, ask=lambda text: False)  # stays
        self.assertEqual((len(api.created), api.left), (1, []))

        asked = []
        self.host(api, screen=lambda s: None, ask=lambda text: asked.append(text) or True)
        self.assertEqual(asked, ['Leave the room?'])
        self.assertEqual(api.left, ['room-1'])
        self.assertEqual(len(api.created), 2)


class InviteesTest(KodiTestCase):
    def test_home_users_and_friends_who_can_reach_the_server(self):
        account = mock.Mock(ID='4242', authToken='account-token', homeUsers=[
            {'id': '4242', 'title': 'Me'}, {'id': '7', 'title': 'Ann', 'thumb': 't'}, {'id': 'x'}])
        video = mock.Mock(server=mock.Mock(uuid='abc123', owned=True))
        with mock.patch.object(pwt.plexapp, 'ACCOUNT', account), \
                mock.patch.object(pwt.plex, 'CLIENT_ID', 'kodi-client'), \
                mock.patch.object(plexpeople, 'eligible_invitees', return_value=['someone']) as eligible:
            self.assertEqual(pwt.invitees(video), ['someone'])

        eligible.assert_called_once_with(
            'account-token', 'abc123', True,
            [{'id': 4242, 'title': 'Me', 'thumb': ''}, {'id': 7, 'title': 'Ann', 'thumb': 't'}], self_id=4242)
        self.assertEqual(plexpeople.CLIENT_ID, 'kodi-client')

    def test_home_users_alone_when_plex_tv_fails(self):
        account = mock.Mock(ID='4242', authToken='account-token', homeUsers=[{'id': '4242'}, {'id': '7', 'title': 'Ann'}])
        video = mock.Mock(server=mock.Mock(uuid='abc123', owned=False))
        with mock.patch.object(pwt.plexapp, 'ACCOUNT', account), \
                mock.patch.object(plexpeople, 'eligible_invitees', side_effect=RuntimeError('boom')), \
                mock.patch.object(util, 'ERROR'):
            self.assertEqual(pwt.invitees(video), [plexpeople.Invitee(7, 'Ann', '', True)])


class PlexKodiPlayerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        for name, value in (('playing_video', False), ('time', 0.0), ('calls', [])):
            patch = mock.patch.object(xbmc.Player, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.player = pwt.KodiPlayer(object())

    def playback(self, **handler):
        playback = mock.Mock(handler=mock.Mock(**handler))
        patch = mock.patch('lib.player.PLAYER', playback)
        patch.start()
        self.addCleanup(patch.stop)
        return playback

    def test_a_transcodes_position_counts_from_where_the_server_began_it(self):
        xbmc.Player.time = 12.5
        self.playback(isTranscoded=True, baseOffset=600.0)

        self.assertEqual(self.player.position(), 612.5)

    def test_a_direct_plays_position_counts_from_its_parts_start(self):
        xbmc.Player.time = 12.5
        self.playback(isTranscoded=False).playerObject = mock.Mock(startOffset=3600.0)

        self.assertEqual(self.player.position(), 3612.5)

    def test_a_seek_goes_through_playbacks_seek_dialog(self):
        # the dialog owns PM4K's seek: a transcode restarts at the new place
        seekDialog = mock.Mock()
        self.playback(dialog=seekDialog)

        self.player.seek(61.5)

        seekDialog.doSeek.assert_called_once_with(61500)
        self.assertEqual(xbmc.Player.calls, [])

    def test_without_a_seek_dialog_kodi_seeks(self):
        self.playback(dialog=None)

        self.player.seek(-2.0)

        self.assertEqual(xbmc.Player.calls, [('seekTime', 0.0)])

    def test_tempo_on_kodi_21_keeps_the_pitch(self):
        ENV.jsonrpc_responses['Player.GetActivePlayers'] = [
            {'playerid': 0, 'type': 'audio'},
            {'playerid': 1, 'type': 'video'},
        ]
        ENV.jsonrpc_responses['Player.SetTempo'] = 'OK'

        with mock.patch.object(util, 'KODI_VERSION_MAJOR', 21):
            self.assertIs(self.player.setTempo(0.95), True)

        self.assertIn(('Player.SetTempo', {'playerid': 1, 'tempo': 0.95}), ENV.jsonrpc_calls)

    def test_no_tempo_before_kodi_21_or_when_kodi_refuses_it(self):
        ENV.jsonrpc_responses['Player.GetActivePlayers'] = [{'playerid': 1, 'type': 'video'}]
        with mock.patch.object(util, 'KODI_VERSION_MAJOR', 20):
            self.assertIs(self.player.setTempo(0.95), False)
        self.assertEqual(ENV.jsonrpc_calls, [])

        with mock.patch.object(util, 'KODI_VERSION_MAJOR', 21):  # Player.SetTempo answers an error
            self.assertIs(self.player.setTempo(0.95), False)

    def test_no_tempo_right_now_while_it_seeks_or_buffers(self):
        for condition in ('Player.Seeking', 'Player.Caching'):
            with self.subTest(condition), mock.patch.object(util, 'KODI_VERSION_MAJOR', 21), \
                    mock.patch.dict(ENV.cond_visibility, {condition: True}):
                self.assertIsNone(self.player.setTempo(0.95))
                self.assertTrue(self.player.isBuffering())
        self.assertFalse(self.player.isBuffering())

    def test_kodis_events_go_to_the_party(self):
        self.player.party = mock.Mock()

        self.player.onAVStarted()
        self.player.onPlayBackPaused()
        self.player.onPlayBackResumed()
        self.player.onPlayBackSeek(61500, 1000)

        self.assertEqual(
            self.player.party.mock_calls,
            [
                mock.call.onLocalStart(),
                mock.call.onLocalPause(True),
                mock.call.onLocalPause(False),
                mock.call.onLocalSeek(61.5),
            ],
        )


class DispatcherTest(KodiTestCase):
    def test_plex_offers_watch_together_with_a_plex_tv_account(self):
        util.setSetting('server_type', 'plex')
        for signedIn, offline, offered in ((True, False, True), (True, True, False), (False, False, False)):
            account = mock.Mock(isSignedIn=signedIn, isOffline=offline)
            with self.subTest(signedIn=signedIn, offline=offline), \
                    mock.patch.object(pwt.plexapp, 'ACCOUNT', account):
                self.assertEqual(dispatcher.offered(), offered)
                self.assertEqual(dispatcher.offers(mock.Mock(type='movie')), offered)
                self.assertEqual(dispatcher.offers(mock.Mock(type='episode')), offered)
                self.assertFalse(dispatcher.offers(mock.Mock(type='show')))

    def test_plex_opens_its_rooms_hosts_an_item_and_home_closing_leaves_the_relay(self):
        util.setSetting('server_type', 'plex')
        with mock.patch.object(pwt, 'openRoom') as openRoom, mock.patch.object(pwt, 'hostItem') as hostItem, \
                mock.patch.object(watch_together, 'playerFor', return_value='play') as playerFor, \
                mock.patch.object(pwt, 'leaveCurrent') as leaveCurrent:
            dispatcher.openRoom('server', 'window')
            dispatcher.start('video', 'window')
            dispatcher.leave()

        self.assertEqual(playerFor.call_args_list, [mock.call('window')] * 2)
        openRoom.assert_called_once_with('play')
        hostItem.assert_called_once_with('video', 'play')
        leaveCurrent.assert_called_once_with()
