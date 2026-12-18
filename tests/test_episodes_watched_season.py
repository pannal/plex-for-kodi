"""
A fully watched season with no episode to land on selects its first row, and the episode paginator is told about
that row's episode, not the list item: it compares episodes by ratingKey, and a list item has none.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import episodes  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class WatchedSeasonTest(KodiTestCase):
    def test_the_paginator_gets_the_episode(self):
        host = mock.MagicMock()
        host.episode = None
        host.season.isFullyWatched = True
        mli = mock.MagicMock()
        host.episodeListControl.__getitem__.return_value = mli
        episodes.EpisodesWindow.selectEpisode(host)
        host.episodesPaginator.setEpisode.assert_called_once_with(mli.dataSource)
