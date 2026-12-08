"""Modern detail rows page through real items while preserving focus on both sides."""
from types import SimpleNamespace
from unittest import mock

from .base import KodiTestCase
from .test_managed_list_refresh import NativeList
from lib.windows import episodes, kodigui, pagination


class RebindingList(NativeList):
    """Kodi rebinds the entire list even when addItems appends offscreen cards."""
    def addItems(self, cards):
        super().addItems(cards)
        self.selected = 0

    def getListItem(self, pos):
        return self.items[pos]


class Rows(pagination.ContinuousRowMixin, pagination.BaseRelatedPaginator):
    thumbFallback = None

    def getData(self, offset, amount):
        return list(range(offset, min(offset + amount, self.leafCount)))

    def createListItem(self, item):
        return kodigui.ManagedListItem(str(item), data_source=item)

    def prepareListItem(self, item, mli):
        pass


class ContinuousRowTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.pending = []
        native = RebindingList()
        self.control = kodigui.ManagedControlList(SimpleNamespace(getControl=lambda _: native), 400, 5)
        parent = SimpleNamespace(postpone_simple=lambda fn, *args: self.pending.append((fn, args)))
        self.pages = Rows(self.control, parent, leaf_count=1147)
        self.pages.paginate()

    def move(self, number):
        self.control.selectItem(number - self.pages.offset)
        self.assertEqual(self.control.getSelectedItem().dataSource, number)
        self.pages.prefetch()
        for fn, args in self.pending:
            fn(*args)
        self.pending.clear()
        self.assertEqual(self.control.getSelectedItem().dataSource, number)
        self.assertLessEqual(len(self.control.items), 80)
        self.assertTrue(all(card.dataSource is not None for card in self.control.items))

    def test_entire_large_season_forward_and_back(self):
        for number in range(1147):
            self.move(number)
        self.assertTrue(self.control.items[-1].getProperty('last.item'))
        for number in reversed(range(1147)):
            self.move(number)
        self.assertEqual(self.pages.offset, 0)

    def test_stale_page_after_refresh_is_ignored(self):
        self.control.selectItem(15)
        self.pages.prefetch()
        self.pages.prefetch()
        self.assertEqual(len(self.pending), 1)
        self.pages.paginate()
        fn, args = self.pending.pop()
        fn(*args)
        self.assertEqual(len(self.control.items), 20)

    def test_next_page_is_navigable_before_detail_enrichment(self):
        def enrich(cards):
            for card in cards:
                self.assertIs(self.control.getListItem(card.dataSource), card)
        with mock.patch.object(self.pages, 'pageLoaded', side_effect=enrich) as loaded:
            self.move(15)
        loaded.assert_called_once()

    def test_failed_fetch_can_retry(self):
        self.control.selectItem(15)
        with mock.patch.object(self.pages, 'getData', return_value=None):
            self.move(15)
        self.assertEqual(len(self.control.items), 20)
        self.move(16)
        self.assertEqual(len(self.control.items), 40)

    def test_modern_server_rows_only(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            self.assertTrue(pagination.continuousRows(False))
            self.assertFalse(pagination.continuousRows(True))

    def test_sparse_deep_link_never_requests_a_whole_season(self):
        library = [SimpleNamespace(index=3 * i + 1) for i in range(1158)]
        selected = library[777]
        pages = episodes.ContinuousEpisodesPaginator(self.control, SimpleNamespace(episode=selected), leaf_count=len(library))
        calls = []

        def fetch(offset, amount):
            calls.append((offset, amount))
            return library[offset:offset + amount]

        pages.getData = fetch
        rows = pages.initialPage
        self.assertIn(selected, rows)
        self.assertEqual(pages.offset + rows.index(selected), 777)
        self.assertLessEqual(max(amount for offset, amount in calls), 36)
        self.assertLessEqual(len(calls), 8)


class OpenRowItemTest(KodiTestCase):
    def test_related_cards_open_in_each_detail_view(self):
        from lib.windows import preplay, subitems
        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow, subitems.ShowWindow):
            with self.subTest(window=cls.__name__):
                win = cls.__new__(cls)
                win.sidebarClicked = lambda control_id: False
                win.openItem = mock.Mock()
                win.relatedListControl = mock.Mock()
                win.onClick(win.RELATED_LIST_ID)
                win.openItem.assert_called_once_with(win.relatedListControl)

    def test_episode_related_key_is_its_shows(self):
        from plexnet import video
        show = video.Show.__new__(video.Show)
        show.ratingKey = '7'
        episode = video.Episode.__new__(video.Episode)
        episode.show = lambda: show
        self.assertEqual(episode.relatedKey(), '/library/metadata/7/similar?count=36')
