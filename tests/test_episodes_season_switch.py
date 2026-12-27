"""
Next Season and Previous Season on a season merged with other libraries' copies: the paginator holds that season's
merged rows, so a switch has to build a fresh one, or the new season's header shows the old season's episodes.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import episodes, pagination  # noqa: E402

from .base import KodiTestCase  # noqa: E402

ROWS = {1: ['s1e1', 's1e2', 's1e3'], 2: ['s2e1', 's2e2']}


def season(index):
    return mock.MagicMock(index=index, ratingKey='season{0}'.format(index), leafCount=len(ROWS[index]))


class SeasonSwitchTest(KodiTestCase):
    def setUp(self):
        super(SeasonSwitchTest, self).setUp()
        for target, kw in (
            (episodes.version_tv, dict(season_items=lambda show, number: ROWS[number])),
            (pagination, dict(continuousRows=lambda from_watchlist: False)),
        ):
            for name, value in kw.items():
                patcher = mock.patch.object(target, name, value)
                patcher.start()
                self.addCleanup(patcher.stop)

    def window(self, current):
        host = mock.MagicMock()
        host.season = current
        host.episodesPaginator = None
        host.fromWatchlist = False
        return host

    def test_the_new_season_pages_its_own_episodes(self):
        host = self.window(season(1))
        episodes.EpisodesWindow._setup(host)
        self.assertEqual(host.episodesPaginator.getData(0, 10), ROWS[1])

        host.season = season(2)
        episodes.EpisodesWindow._setup(host)
        self.assertEqual(host.episodesPaginator.getData(0, 10), ROWS[2])
        self.assertEqual(host.episodesPaginator.leafCount, 2)

    def test_the_same_season_keeps_its_paginator(self):
        host = self.window(season(1))
        episodes.EpisodesWindow._setup(host)
        paginator = host.episodesPaginator
        episodes.EpisodesWindow._setup(host)
        self.assertIs(host.episodesPaginator, paginator)
