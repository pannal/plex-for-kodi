"""
Discover has no allLeaves (a 404): a Discover show's episodes are its seasons', listed season by season. A show hiding
its one season (skipChildren) opens as the show and asks for exactly that, so one opened from a person's credits
couldn't be - the episode pick failed and the screen closed. A server's show still asks allLeaves, in one request.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexobjects, video  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class DiscoverShowEpisodesTest(KodiTestCase):
    def setUp(self):
        super(DiscoverShowEpisodesTest, self).setUp()
        ensure_plex_interface()
        self.server = mock.Mock(uuid='plexdiscover')
        self.show = video.Show(ElementTree.fromstring('<Directory ratingKey="5d9c" type="show"/>'), server=self.server)

    def seasons(self, *counts):
        seasons = []
        for number, count in enumerate(counts, 1):
            season = mock.Mock()
            season.episodes.return_value = ['s%de%d' % (number, n) for n in range(1, count + 1)]
            seasons.append(season)
        return seasons

    def test_each_seasons_episodes_and_no_allleaves(self):
        with mock.patch.object(video.Show, 'seasons', return_value=self.seasons(2, 1)), \
                mock.patch.object(plexobjects, 'listItems') as listItems:
            self.assertEqual(['s1e1', 's1e2', 's2e1'], self.show.episodes())
        listItems.assert_not_called()

    def test_watched_reaches_each_season(self):
        seasons = self.seasons(1)
        with mock.patch.object(video.Show, 'seasons', return_value=seasons):
            self.show.episodes(watched=False)
        seasons[0].episodes.assert_called_once_with(watched=False)

    def test_a_page_of_them(self):
        with mock.patch.object(video.Show, 'seasons', return_value=self.seasons(3, 3)):
            self.assertEqual(['s1e3', 's2e1'], self.show.episodes(offset=2, limit=2))

    def test_a_servers_show_asks_for_allleaves(self):
        self.server.uuid = 'animal'
        with mock.patch.object(plexobjects, 'listItems', return_value=[]) as listItems:
            self.show.episodes()
        self.assertIn('/allLeaves', listItems.call_args[0][1])
