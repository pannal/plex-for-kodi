"""
Theme music (lib/player.py, playBackgroundMusic()): a screen's theme starts at its own volume after the user's volume
is remembered; nothing starts while a video is starting, over other playback, with the volume at zero, or when the
same theme already plays; another theme replaces the playing one (faded out) and carries the user's volume across, so
a fade caught part-way down is never taken for it; a theme still queued is cancelled. The player, Kodi's volume and the
background queue are stand-ins.
"""

import threading
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import backgroundthread, player, util  # noqa: E402

from .base import KodiTestCase  # noqa: E402

BGM = player.BGMPlayerHandler


class ThemeMusicTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.queued, self.volume = [], 80
        for target, name, value in (
            (backgroundthread.BGThreader, 'addTask', self.queued.append),
            (BGM, '_getVolume', lambda handler: self.volume),
            (BGM, 'getVolume', lambda handler: self.volume),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        P = type(player.PLAYER)
        p = self.player = P.__new__(P)
        p.bgmLock = threading.RLock()
        p.startingVideoPlayback = p.lastPlayWasBGM = p.bgmPlaying = p.bgmStarting = False
        p.bgmGeneration, p.BGMTask, p.sessionID = 0, None, None
        p.handler = SimpleNamespace(getVolume=lambda: self.volume)
        p.isPlaying = mock.Mock(return_value=False)
        p.stopAndWait = mock.Mock()

    def theme(self, key, volume=50, **kwargs):
        self.player.playBackgroundMusic('themes/{0}.mp3'.format(key), volume, key, **kwargs)

    def tasks(self):
        return [(task.source, task.volume) for task in self.queued]

    def now_playing(self):
        self.player.isPlaying.return_value = True
        self.player.bgmPlaying = True


class StartTest(ThemeMusicTestCase):
    def test_a_theme_starts_at_its_volume(self):
        self.theme('42')

        p = self.player
        self.assertEqual(self.tasks(), [('themes/42.mp3', 50)])
        self.assertIsInstance(p.handler, BGM)
        self.assertEqual((p.handler.currentlyPlaying, p.handler.oldVolume, p.sessionID), ('42', 80, 'BGM42'))
        self.assertEqual((p.bgmStarting, p.lastPlayWasBGM, p.bgmGeneration), (True, True, 1))
        self.assertEqual(util.getSetting('last_good_volume', 0), 80)

    def test_a_theme_louder_than_the_user_leaves_their_volume_unrecorded(self):
        self.theme('42', volume=90)

        self.assertEqual(util.getSetting('last_good_volume', 0), 0)

    def test_when_nothing_starts(self):
        cases = [
            ('a video is starting', lambda: setattr(self.player, 'startingVideoPlayback', True)),
            ('something else plays', lambda: self.player.isPlaying.configure_mock(return_value=True)),
            ('the volume is at zero', lambda: setattr(self, 'volume', 0)),
        ]
        for name, arrange in cases:
            with self.subTest(name=name):
                self.setUp()
                arrange()

                self.theme('42')

                self.assertEqual((self.tasks(), self.player.stopAndWait.called), ([], False))

    def test_a_theme_still_queued_is_cancelled(self):
        queued = self.player.BGMTask = mock.Mock(isValid=lambda: True)

        self.theme('42')

        queued.cancel.assert_called_once_with()


class SwitchTest(ThemeMusicTestCase):
    def setUp(self):
        super().setUp()
        self.theme('42')
        self.queued[0].finished = True  # it ran: the theme is playing
        self.now_playing()

    def test_the_same_theme_isnt_restarted(self):
        self.theme('42')

        self.assertEqual((len(self.queued), self.player.stopAndWait.called), (1, False))

    def test_another_theme_fades_the_last_out_and_keeps_the_users_volume(self):
        self.volume = 20  # the outgoing theme's fade, part-way down

        self.theme('43', volume=40)

        self.player.stopAndWait.assert_called_once_with(fade=True, fade_fast=True)
        self.assertEqual((self.player.handler.currentlyPlaying, self.player.handler.oldVolume), ('43', 80))
        self.assertEqual((self.tasks()[-1], self.player.bgmGeneration), (('themes/43.mp3', 40), 2))
        self.assertEqual(util.getSetting('last_good_volume', 0), 80)

    def test_asked_not_to_fade(self):
        self.theme('43', fade=False)

        self.player.stopAndWait.assert_called_once_with(fade=False, fade_fast=True)

    def test_a_video_starting_meanwhile_wins(self):
        self.player.stopAndWait.side_effect = lambda **kw: setattr(self.player, 'startingVideoPlayback', True)

        self.theme('43')

        self.assertEqual((len(self.queued), self.player.handler.currentlyPlaying), (1, '42'))
