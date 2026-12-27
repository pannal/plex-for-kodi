"""
The library grid's Play and "Shuffle All" ignore a second press while the first is starting (playBtnClicked).
Coming back to the screen, e.g. from the player, clears that (PlaybackBtnMixin.onReInit()), so they work again.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402
from lib.windows import library  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Host(object):
    refill = False

    def __init__(self):
        self.playBtnClicked = True


class PlayGuardTest(KodiTestCase):
    def test_play_works_again_once_the_grid_shows_again(self):
        host = Host()
        with mock.patch.object(player, 'PLAYER', mock.Mock(bgmPlaying=False)):
            library.LibraryWindow.onReInit(host)
        self.assertFalse(host.playBtnClicked)
