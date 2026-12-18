"""
Watch together from an item's screen, through PM4K's options button (its dropdown): pre-play offers it for a film or
episode on a Silo or Jellyfin server, or on Plex with a plex.tv account, and so does an episode on the Episodes screen.
Choosing it on Jellyfin starts a SyncPlay group on the item (syncplay.start_with_item()); on Silo it puts the item up
next in the party this profile hosts (watch_together.pickItem(), with the file the server chose, or None for Silo to
pick); on Plex it hosts a Watch Together room on it (plex_watch_together.hostItem()).
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import plex_watch_together, room_player, syncplay, util, watch_together  # noqa: E402
from lib.windows import episodes, preplay  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def video(kind='movie'):
    server = mock.Mock(allowsMediaDeletion=False)
    server.fileId.return_value = None
    item = mock.Mock(type=kind, isWatched=False)
    item.viewOffset.asInt.return_value = 0
    item.getServer.return_value = item.server = server
    item.getLibrarySectionTitle.return_value = 'Films'
    return item


def preplayOptions(item, choice=None):
    """The pre-play options dropdown's keys, and the choice made in it run."""
    w = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
    w.video = item
    w.getProperty = mock.Mock(return_value='')
    account = mock.Mock(isAdmin=False, isSignedIn=True, isOffline=False)
    with mock.patch.object(preplay.plexapp, 'ACCOUNT', account), \
            mock.patch.object(preplay.dropdown, 'showDropdown', return_value=choice and {'key': choice}) as shown:
        w.optionsButtonClicked()
    return w, [o['key'] for o in shown.call_args[0][0] if o]


def episodeOptions(item, choice=None, boundary=''):
    w = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
    w.season = None
    w.show_ = video('show')
    mli = SimpleNamespace(dataSource=item, getProperty=lambda name: boundary if name == 'is.boundary' else '')
    w.episodeListControl = mock.Mock()
    w.episodeListControl.getSelectedItem.return_value = mli
    account = mock.Mock(isAdmin=False, isSignedIn=True, isOffline=False)
    with mock.patch.object(episodes.plexapp, 'ACCOUNT', account), \
            mock.patch.object(episodes.dropdown, 'showDropdown', return_value=choice and {'key': choice}) as shown:
        w.optionsButtonClicked()
    return w, [o['key'] for o in shown.call_args[0][0] if o]


class ItemWatchTogetherTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_offered_on_every_server_type(self):
        for server_type in ('plex', 'silo', 'jellyfin'):
            util.setSetting('server_type', server_type)
            with self.subTest(server_type):
                self.assertIn('watch_together', preplayOptions(video())[1])
                self.assertIn('watch_together', episodeOptions(video('episode'))[1])

    def test_plex_hosts_a_watch_together_room_on_it(self):
        util.setSetting('server_type', 'plex')
        for kind, options in (('movie', preplayOptions), ('episode', episodeOptions)):
            item = video(kind)
            with self.subTest(kind), mock.patch.object(plex_watch_together, 'hostItem') as host, \
                    mock.patch.object(room_player, 'player_for', return_value='play'):
                options(item, choice='watch_together')
            host.assert_called_once_with(item, 'play')

    def test_not_for_a_boundary_card_on_episodes(self):
        util.setSetting('server_type', 'jellyfin')
        self.assertNotIn('watch_together', episodeOptions(video('episode'), boundary='1')[1])

    def test_jellyfin_starts_a_syncplay_group_on_it(self):
        util.setSetting('server_type', 'jellyfin')
        for kind, options in (('movie', preplayOptions), ('episode', episodeOptions)):
            item = video(kind)
            with self.subTest(kind), mock.patch.object(syncplay, 'start_with_item') as start, \
                    mock.patch.object(room_player, 'player_for', return_value='play') as player_for:
                window, _ = options(item, choice='watch_together')
            start.assert_called_once_with(item, 'play')
            player_for.assert_called_once_with(window)

    def test_silo_puts_it_up_next_in_the_party(self):
        util.setSetting('server_type', 'silo')
        for kind, options in (('movie', preplayOptions), ('episode', episodeOptions)):
            item = video(kind)
            with self.subTest(kind), mock.patch.object(watch_together, 'pickItem') as pick, \
                    mock.patch.object(room_player, 'player_for', return_value='play'):
                options(item, choice='watch_together')
            pick.assert_called_once_with(item, None, 'play')
            item.server.fileId.assert_called_once_with(item)
