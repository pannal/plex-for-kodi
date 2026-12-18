"""
Under the Modern (2027) theme, pre-play's Related and collection rows and the show and episodes screens' Related row load
their first 20 items in one request, as the hub rows do, with a "See more" tile after them when the list holds more
(pagination.RowMaxMixin). "See more" opens the poster grid of the whole list under the row's heading
(see_more.openRowGrid()); an episode's Related list is its show's. PM4K's themes, and a Watchlist item's rows
(Discover's), keep paging.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import episodes, kodigui, pagination, preplay, see_more, subitems  # noqa: E402
from plexnet import video  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Row(list):
    def replaceItems(self, items):
        self[:] = items

    def reset(self):
        del self[:]


class Rows(pagination.RowMaxMixin, pagination.BaseRelatedPaginator):
    def __init__(self, data, leaf_count):
        pagination.BaseRelatedPaginator.__init__(self, Row(), parent_window=None, leaf_count=leaf_count)
        self.data = data

    def getData(self, offset, amount):
        return self.data[offset:offset + amount]

    def createListItem(self, item):
        return kodigui.ManagedListItem(item.title, data_source=item)

    def prepareListItem(self, item, mli):
        pass


def items(n):
    return [SimpleNamespace(title='Film {0}'.format(i), TYPE='movie', type='movie') for i in range(n)]


class RowMaxTest(KodiTestCase):
    def test_twenty_then_see_more(self):
        rows = Rows(items(30), 30)
        rows.paginate()
        self.assertEqual(len(rows.control), 21)
        self.assertTrue(rows.control[-1].getProperty('is.more'))
        self.assertIsNone(rows.control[-1].dataSource)
        self.assertEqual(rows.total, 30)

    def test_a_short_list_has_no_see_more(self):
        rows = Rows(items(12), 12)
        rows.paginate()
        self.assertEqual(len(rows.control), 12)
        self.assertFalse(any(mli.getProperty('is.more') for mli in rows.control))
        self.assertTrue(rows.control[-1].getProperty('last.item'))

    def test_only_the_modern2027_theme_and_not_the_watchlist(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            self.assertTrue(pagination.rowMax(from_watchlist=False))
            self.assertFalse(pagination.rowMax(from_watchlist=True))
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            self.assertFalse(pagination.rowMax(from_watchlist=False))


def window(cls, item_attr, item, row):
    """A screen as onClick() sees it, its Related row holding row, with the grid's opener recorded."""
    win = cls.__new__(cls)
    win.sidebarClicked = lambda control_id: False
    win.openWindow = mock.Mock()
    win.openItem = mock.Mock()
    win.getProperty = lambda key: 'Related' if key == 'related.header' else ''
    win.relatedListControl = row
    setattr(win, item_attr, item)
    return win


class SeeMoreOpensTheGridTest(KodiTestCase):
    def setUp(self):
        super(SeeMoreOpensTheGridTest, self).setUp()
        self.film = SimpleNamespace(TYPE='movie', type='movie', title='Alien')
        self.more = kodigui.ManagedListItem('See more')
        self.more.setBoolProperty('is.more', True)
        self.row = Row([kodigui.ManagedListItem('Alien', data_source=self.film), self.more])
        self.row.getSelectedItem = lambda: self.more
        self.item = mock.Mock()
        self.item.relatedKey.return_value = '/library/metadata/5/similar?count=36'

    def assertOpensGrid(self, win):
        win.openItem.assert_not_called()
        (cls,), kwargs = win.openWindow.call_args
        self.assertIs(cls, see_more.PosterGridWindow)
        hub = kwargs['hub']
        self.assertEqual((hub.key, hub.title, hub.items),
                         ('/library/metadata/5/similar?count=36', 'Related', [self.film]))
        self.assertIs(hub.server, self.item.server)
        self.assertEqual(kwargs['title'], 'Related')

    def test_pre_play(self):
        win = window(preplay.PrePlayWindow, 'video', self.item, self.row)
        preplay.PrePlayWindow.onClick(win, preplay.PrePlayWindow.RELATED_LIST_ID)
        self.assertOpensGrid(win)

    def test_show(self):
        win = window(subitems.ShowWindow, 'mediaItem', self.item, self.row)
        subitems.ShowWindow.onClick(win, subitems.ShowWindow.RELATED_LIST_ID)
        self.assertOpensGrid(win)

    def test_episodes(self):
        win = window(episodes.EpisodesWindow, 'show_', self.item, self.row)
        episodes.EpisodesWindow.onClick(win, episodes.EpisodesWindow.RELATED_LIST_ID)
        self.assertOpensGrid(win)

    def test_a_film_still_opens(self):
        self.row.getSelectedItem = lambda: self.row[0]
        win = window(preplay.PrePlayWindow, 'video', self.item, self.row)
        preplay.PrePlayWindow.onClick(win, preplay.PrePlayWindow.RELATED_LIST_ID)
        win.openItem.assert_called_once_with(self.row)
        win.openWindow.assert_not_called()


class RelatedKeyTest(KodiTestCase):
    def test_an_episodes_related_list_is_its_shows(self):
        # getRelated() asks the show's, so the grid's key does too
        show = video.Show.__new__(video.Show)
        show.ratingKey = '7'
        episode = video.Episode.__new__(video.Episode)
        episode.show = lambda: show
        self.assertEqual(episode.relatedKey(), '/library/metadata/7/similar?count=36')
