"""
The music player screen (lib/windows/musicplayer.py, MusicPlayerWindow): opened on a track, it plays it - in its
album from its place there, in its playlist from its place there with the playlist's art, or on its own - unless it
already plays. Stop (the button, the key, or the play queue screen closing with it) stops the music with a fade and
closes the screen. Next and Previous skip in Kodi's playlist; at its end a server play queue is fetched again first,
and the skip waits on it. Behind another window only Stop reaches it, and while a track starts Back is held off. A
server play queue's state is shown (next, previous, repeat, shuffle); a local playlist shows none. The player and the
play queue are stand-ins.
"""

from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib import player, util  # noqa: E402
from lib.windows import currentplaylist, kodigui, musicplayer, opener  # noqa: E402

from .base import KodiTestCase  # noqa: E402

WINDOW_ID = 13050
TRACKS = ['track 1', 'track 2', 'track 3']


class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def __eq__(self, other):
        return self.action_id == other

    # Reproduce Kodi 22 RC1 comparing Action objects to integer constants.
    __ne__ = __eq__

    def getId(self):
        return self.action_id


STOP, BACK, UP = Key(xbmcgui.ACTION_STOP), Key(xbmcgui.ACTION_NAV_BACK), Key(xbmcgui.ACTION_MOVE_UP)


class Playlist(dict):
    def __init__(self, remote=False, refreshes=True, art=None):
        super().__init__(composite=art)
        self.isRemote, self.refreshes, self.defaultArt = remote, refreshes, 'image://playlist-default'
        self.isRepeat, self.isShuffled, self.next, self.prev = True, False, True, False
        self.setShuffle, self.on, self.off = mock.Mock(), mock.Mock(), mock.Mock()
        self.refreshed = []

    def items(self):
        return iter(TRACKS)

    def hasNext(self):
        return self.next

    def hasPrev(self):
        return self.prev

    def refresh(self, force=False, wait=False):
        self.refreshed.append((force, wait))
        return self.refreshes


class MusicPlayerTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.player = mock.Mock()
        self.playing, self.passed_on, self.closed = False, [], []
        self.current = WINDOW_ID
        for target, name, value in (
            (player, 'PLAYER', self.player),
            (util, 'trackIsPlaying', lambda track: self.playing),
            (xbmcgui, 'getCurrentWindowId', lambda: self.current),
            (kodigui.ControlledWindow, 'doClose', lambda win, **kw: self.closed.append(win)),
            (currentplaylist.CurrentPlaylistWindow, 'onAction', lambda win, action: self.passed_on.append(action)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def screen(self, track='track 2', playlist=None, album=None):
        win = musicplayer.MusicPlayerWindow.__new__(musicplayer.MusicPlayerWindow)
        win.track, win.playlist, win.album = track, playlist, album
        win.ignoreStopCommands, win.selectedOffset, win.exitCommand = False, 0, None
        win._winID, win.props = WINDOW_ID, {}
        win.setProperty = win.props.__setitem__
        self.win = win
        return win


class PlayTest(MusicPlayerTestCase):
    def test_in_its_album_from_its_place(self):
        album = mock.Mock(tracks=lambda: list(TRACKS))

        self.screen(album=album).play()

        self.player.playAlbum.assert_called_once_with(album, startpos=1, fanart=None)
        self.assertEqual((self.win.ignoreStopCommands, util.getGlobalProperty('ignore_spinner')), (True, '1'))

    def test_in_its_playlist_from_its_place_with_its_art(self):
        for art, fanart in (('image://composite', 'image://composite'), (None, 'image://playlist-default')):
            with self.subTest(art=art):
                playlist = Playlist(art=art)

                self.screen(track='track 3', playlist=playlist).play()

                self.player.playAudioPlaylist.assert_called_with(playlist, startpos=2, fanart=fanart)

    def test_on_its_own(self):
        self.screen().play()

        self.player.playAudio.assert_called_once_with('track 2')

    def test_not_again_when_it_already_plays_nor_without_a_track(self):
        self.playing = True
        self.screen().play()
        self.screen(track=None).play()

        self.assertEqual(self.player.method_calls, [])
        self.assertFalse(self.win.ignoreStopCommands)


class StopTest(MusicPlayerTestCase):
    def test_the_button_or_the_key_stops_with_a_fade_and_closes(self):
        for stop in (lambda win: win.onClick(win.STOP_BUTTON_ID), lambda win: win.onAction(STOP)):
            with self.subTest(stop=stop):
                self.player.reset_mock()
                self.closed.clear()
                win = self.screen()

                stop(win)

                self.player.stopAndWait.assert_called_once_with(fade=True)
                self.assertEqual(self.closed, [win])

    def test_closing_lets_go_of_the_player_and_the_play_queue(self):
        playlist = Playlist(remote=True)
        win = self.screen(playlist=playlist)

        win.doClose()

        self.player.off.assert_any_call('av.started', win.onPlayBackStarted)
        for signal in ('starting.audio', 'started.audio', 'changed.audio'):
            self.assertIn(signal, [c.args[0] for c in self.player.off.call_args_list])
        playlist.off.assert_called_once_with('change', win.updateProperties)

    def test_the_play_queue_screen_closing_with_stop_closes_this_too(self):
        win = self.screen()
        for command, closed in (('STOP', [win]), (None, [win]), ('HOME', [win, win])):
            with self.subTest(command=command), mock.patch.object(opener, 'handleOpen', return_value=command) as opened:
                win.onClick(win.PLAYLIST_BUTTON_ID)

                opened.assert_called_once_with(currentplaylist.CurrentPlaylistWindow, winID=WINDOW_ID)
                self.assertEqual(self.closed, closed)
        self.assertEqual(win.exitCommand, 'HOME')
        self.player.stopAndWait.assert_not_called()


class SkipTest(MusicPlayerTestCase):
    def test_next_and_previous_in_kodis_playlist(self):
        ENV.cond_visibility.update({'MusicPlayer.HasNext': True, 'MusicPlayer.HasPrevious': True})
        playlist = Playlist(remote=True)
        win = self.screen(playlist=playlist)

        win.onClick(win.SKIP_NEXT_BUTTON_ID)
        win.onClick(win.SKIP_PREV_BUTTON_ID)

        self.assertEqual(ENV.builtins, ['PlayerControl(Next)', 'PlayerControl(Previous)'])
        self.assertEqual(playlist.refreshed, [])

    def test_at_kodis_end_a_server_play_queue_is_fetched_again_first(self):
        playlist = Playlist(remote=True)
        win = self.screen(playlist=playlist)

        win.onClick(win.SKIP_NEXT_BUTTON_ID)
        playlist.refreshes = False
        win.onClick(win.SKIP_PREV_BUTTON_ID)

        self.assertEqual(playlist.refreshed, [(True, True), (True, True)])
        self.assertEqual(ENV.builtins, ['PlayerControl(Next)'])

    def test_a_local_playlist_leaves_its_end_to_kodi(self):
        playlist = Playlist()
        win = self.screen(playlist=playlist)

        win.onClick(win.SKIP_NEXT_BUTTON_ID)

        self.assertEqual((playlist.refreshed, ENV.builtins), ([], ['PlayerControl(Next)']))
        self.assertTrue(win.ignoreStopCommands)

    def test_shuffle_on_a_server_play_queue(self):
        playlist = Playlist(remote=True)
        win = self.screen(playlist=playlist)

        win.onClick(win.SHUFFLE_REMOTE_BUTTON_ID)

        playlist.setShuffle.assert_called_once_with()


class KeysTest(MusicPlayerTestCase):
    def test_behind_another_window_only_stop_reaches_it(self):
        win = self.screen()
        self.current = 10000

        win.onAction(UP)
        win.onAction(BACK)
        win.onAction(STOP)

        self.assertEqual(self.passed_on, [])
        self.player.stopAndWait.assert_called_once_with(fade=True)

    def test_in_front_keys_go_on_to_the_play_queues_handling(self):
        win = self.screen()

        win.onAction(UP)
        win.onAction(BACK)

        self.assertEqual(self.passed_on, [UP, BACK])

    def test_while_a_track_starts_back_waits_for_it_behind_another_window(self):
        win = self.screen()
        win.ignoreStopCommands, self.current = True, 10000

        win.onAction(BACK)
        win.onAction(UP)

        self.assertEqual(self.passed_on, [UP])


class PropertiesTest(MusicPlayerTestCase):
    def test_a_server_play_queues_state(self):
        win = self.screen(playlist=Playlist(remote=True))

        win.updateProperties()

        self.assertEqual(
            win.props, {'pq.isRemote': '1', 'pq.hasnext': '1', 'pq.hasprev': '', 'pq.repeat': '1', 'pq.shuffled': ''}
        )

    def test_a_local_playlist_shows_none(self):
        win = self.screen(playlist=Playlist())
        win.props.update({'pq.isRemote': '1', 'pq.hasnext': '1'})

        win.updateProperties()

        self.assertEqual(set(win.props.values()), {''})
        self.assertEqual(len(win.props), 5)
