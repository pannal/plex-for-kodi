"""
When the version lookup fails the version button stays so the user can retry. Redrawing the screen's info (marking the
movie played, a reload) used to recompute the button from the files on hand and hide it again.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import episodes, preplay, version_menu  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def one_file():
    return mock.Mock(isAccessible=mock.Mock(return_value=True))


class RetryButtonTest(KodiTestCase):
    def movie_button(self, failed, valid=True):
        host = mock.MagicMock()
        host.fromWatchlist = False
        host.video.media.return_value = [one_file()]
        host.versionChoices = []
        host.versionLookup = SimpleNamespace(failed=failed)
        host.versionMissing = False
        with mock.patch.object(version_menu, 'valid', return_value=valid):
            preplay.PrePlayWindow.setInfo(host)
        return [c.args[1] for c in host.setBoolProperty.call_args_list if c.args[0] == 'media.multiple'][-1]

    def episode_button(self, failed, selected=True):
        host = mock.MagicMock()
        host.fromWatchlist = False
        row = mock.MagicMock()
        host.versionRow = row if selected else mock.MagicMock()
        host.versionLookup = SimpleNamespace(failed=failed)
        host.versionMissing = False
        video = mock.MagicMock()
        video.media.return_value = [one_file()]
        with mock.patch.object(version_menu, 'valid', return_value=True):
            episodes.EpisodesWindow.setPostReloadItemInfo(host, video, row)
        return [c.args[1] for c in row.setBoolProperty.call_args_list if c.args[0] == 'media.multiple'][-1]

    def test_a_failed_lookup_keeps_the_movie_button(self):
        self.assertTrue(self.movie_button(failed=True))

    def test_a_movie_with_one_file_and_no_failure_has_none(self):
        self.assertFalse(self.movie_button(failed=False))

    def test_another_videos_failure_does_not_show_it(self):
        self.assertFalse(self.movie_button(failed=True, valid=False))

    def test_a_failed_lookup_keeps_the_episode_button(self):
        self.assertTrue(self.episode_button(failed=True))

    def test_an_episode_with_one_file_and_no_failure_has_none(self):
        self.assertFalse(self.episode_button(failed=False))

    def test_the_failure_belongs_to_the_selected_episode_only(self):
        self.assertFalse(self.episode_button(failed=True, selected=False))
