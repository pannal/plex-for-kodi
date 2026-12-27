"""
lib/room_player: Kodi's player as a watch-together room sees it - Silo's watch party, Jellyfin's SyncPlay and Plex's
Watch Together all read what plays and where, and pause and seek it, through the same few calls.
"""

from unittest import mock

import xbmc
from kodienv import ENV

ENV.abort_requested = True  # importing lib.player starts its monitor thread otherwise, and the run never ends
import lib.player  # noqa: F401 - see above
from lib import room_player, util

from .base import KodiTestCase

SERVER = object()


class RoomPlayerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        for name, value in (('playing_video', False), ('time', 0.0), ('calls', [])):
            patch = mock.patch.object(xbmc.Player, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.player = room_player.RoomPlayer(SERVER, 'Watch party')

    def playing(self, video):
        xbmc.Player.playing_video = True
        patch = mock.patch('lib.player.PLAYER', mock.Mock(video=video))
        patch.start()
        self.addCleanup(patch.stop)

    def test_what_plays_is_the_rooms_item_on_the_rooms_server(self):
        self.assertIsNone(self.player.playingKey())  # nothing plays

        self.playing(mock.Mock(server=SERVER, ratingKey=718821))
        self.assertEqual(self.player.playingKey(), '718821')

    def test_an_item_from_another_server_is_not_the_rooms(self):
        self.playing(mock.Mock(server=object(), ratingKey=718821))

        self.assertIsNone(self.player.playingKey())

    def test_the_position_is_kodis_or_the_start_when_it_has_none(self):
        xbmc.Player.time = 61.5
        self.assertEqual(self.player.position(), 61.5)

        with mock.patch.object(xbmc.Player, 'getTime', side_effect=RuntimeError):
            self.assertEqual(self.player.position(), 0.0)

    def test_paused_is_kodis_pause(self):
        self.assertFalse(self.player.isPaused())

        ENV.cond_visibility['Player.Paused'] = True
        self.assertTrue(self.player.isPaused())

    def test_a_seek_before_the_start_goes_to_the_start(self):
        self.player.seek(-3.0)
        self.player.seek(42.0)

        self.assertEqual(xbmc.Player.calls, [('seekTime', 0.0), ('seekTime', 42.0)])

    def test_pausing_toggles_kodis_pause_only_when_it_differs(self):
        self.player.setPaused(False)  # playing already
        self.assertEqual(xbmc.Player.calls, [])

        self.player.setPaused(True)
        self.assertEqual(xbmc.Player.calls, [('pause', None)])

    def test_player_for_plays_the_item_from_the_seconds_in_over_the_window(self):
        from lib.windows import videoplayer

        for seconds, resume in ((0, False), (0.9, False), (1, True), (754.5, True)):
            video, window = mock.Mock(), mock.Mock()
            with self.subTest(seconds=seconds), mock.patch.object(videoplayer, 'play', return_value='cmd') as play:
                room_player.player_for(window)(video, seconds)
            video.set.assert_called_once_with('viewOffset', int(seconds * 1000))
            play.assert_called_once_with(video=video, resume=resume, context=window)
            window.processCommand.assert_called_once_with('cmd')

    def test_a_notice_carries_the_rooms_name(self):
        with mock.patch.object(util, 'showNotification') as notice:
            self.player.notify('The host left')

        notice.assert_called_once_with('The host left', header='Watch party')
