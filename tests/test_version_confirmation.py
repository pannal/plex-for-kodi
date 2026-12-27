"""
Answering the runtime question (resume or start over) stores that answer on the item for Play to read. When Play stops
before reading it (the file is unavailable), the answer stayed on the item and a later Play of the other file, which
shares the item, read it as its own.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import episodes, preplay, version_menu  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class StaleConfirmationTest(KodiTestCase):
    def video(self):
        video = SimpleNamespace(available=lambda: False)
        video.versionConfirmed = False
        return video

    def test_an_unavailable_movie_does_not_keep_the_answer(self):
        # a real window: a mock would stand in for any helper playVideo() hands its work to
        host = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        host.playBtnClicked = False
        host.startOver = None
        host.video = self.video()
        with mock.patch.object(version_menu, 'ready', return_value=True), mock.patch.object(util, 'messageDialog'):
            preplay.PrePlayWindow.playVideo(host)
        self.assertNotIn('versionConfirmed', vars(host.video))

    def test_an_unavailable_episode_does_not_keep_the_answer(self):
        host = mock.MagicMock()
        host._returnRefreshFailed = False
        host.playBtnClicked = False
        episode = self.video()
        with mock.patch.object(util, 'messageDialog'):
            episodes.EpisodesWindow.episodeListClicked(host, force_episode=episode, from_auto_play=True)
        self.assertNotIn('versionConfirmed', vars(episode))
