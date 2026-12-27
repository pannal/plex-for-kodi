"""
Home rows group copies of a title into one card. A later page can change a card already on screen, and the pages'
bookkeeping has to follow the server's rows, not the cards.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import home  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from . import test_modern2027_see_more  # noqa: E402


class HeroRefreshTest(KodiTestCase):
    def redraw(self, focused):
        """A later page changes the card in the first row; True if the hero was told, with the card focused or not."""
        win, row = test_modern2027_see_more.HomePagingTest.window(self, rail=True)
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        card = mock.Mock()
        tile = home.kodigui.ManagedListItem('', data_source=card)
        win.hubControls[0].items.insert(0, tile)
        win.hubControls[0].getSelectedItem.return_value = tile if focused else mock.Mock()
        win.hasHero = True
        win.lastFocusID = 400
        win.updateListItem = mock.Mock()
        win.setHeroInfo = mock.Mock()

        def grouped(hub, items, resume, extend=False):
            hub.versionChanged = [card]
            return []

        with mock.patch.object(home.version_groups, 'home', side_effect=grouped), mock.patch.object(
            win, '_loadHubPage'
        ):
            win._showHub(row, hubitems=[mock.Mock()], index=0)
        win.updateListItem.assert_called_once_with(tile)
        return win.setHeroInfo.call_args_list == [mock.call(card)]

    def recard(self, focused):
        """A later page makes another copy the card in the first row; True if the hero was told about the new copy."""
        win, row = test_modern2027_see_more.HomePagingTest.window(self, rail=True)
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        old, card = mock.Mock(), mock.Mock()
        tile = home.kodigui.ManagedListItem('', data_source=old)
        control = win.hubControls[0]
        control.items.insert(0, tile)
        control.getSelectedItem.return_value = tile if focused else mock.Mock()
        win.hasHero = True
        win.lastFocusID = 400
        win.setHeroInfo = mock.Mock()

        def grouped(hub, items, resume, extend=False):
            hub.versionRecarded = [old]
            return []

        drawn = home.kodigui.ManagedListItem('drawn', data_source=card)
        with mock.patch.object(home.version_groups, 'home', side_effect=grouped), mock.patch.object(
            win, '_loadHubPage'
        ), mock.patch.object(win, '_hubTile', return_value=drawn), mock.patch.object(
            win, '_hubTileWide', return_value=False
        ), mock.patch.object(
            win, '_decorateHubTile'
        ):
            win._showHub(row, hubitems=[mock.Mock()], index=0)
        control.replaceItem.assert_called_once_with(0, drawn)
        return win.setHeroInfo.call_args_list == [mock.call(old)]

    def test_a_focused_card_that_becomes_another_copy_refreshes_its_hero(self):
        self.assertTrue(self.recard(focused=True))

    def test_an_unfocused_card_that_becomes_another_copy_leaves_the_hero_alone(self):
        self.assertFalse(self.recard(focused=False))

    def test_the_focused_card_refreshes_its_hero(self):
        self.assertTrue(self.redraw(focused=True))

    def test_an_unfocused_card_leaves_the_hero_alone(self):
        self.assertFalse(self.redraw(focused=False))


class WrapLeftTest(KodiTestCase):
    """Left from a row's first card wraps to its last: a page of nothing but copies still has to select it."""

    def row(self, more):
        win, hub = test_modern2027_see_more.HomePagingTest.window(self, rail=True)
        hub.more = mock.Mock()
        hub.more.asBool.return_value = more
        control = win.hubControls[0]
        tiles = [
            home.kodigui.ManagedListItem('1', data_source=mock.Mock()),
            home.kodigui.ManagedListItem('2', data_source=mock.Mock()),
        ]
        control.items[:] = tiles + [control.items[0]]
        control.size.return_value = len(control.items)
        control.getSelectedPos.return_value = 0
        win.lastFocusID = 400
        win.updateBackgroundFrom = mock.Mock(return_value=True)
        win._loadHubPage = mock.Mock()
        return win, hub, control

    def showCopies(self, win, hub):
        with mock.patch.object(home.version_groups, 'home', return_value=[]):
            win._showHub(hub, hubitems=[mock.Mock()], index=0, reselect_pos=(None, -1))

    def test_the_last_page_of_copies_still_wraps_to_the_last_card(self):
        win, hub, control = self.row(more=False)
        self.showCopies(win, hub)
        control.selectItem.assert_called_once_with(1)

    def test_a_page_of_copies_asks_for_the_next_one_still_wrapping(self):
        win, hub, control = self.row(more=True)
        self.showCopies(win, hub)
        control.selectItem.assert_not_called()
        win._loadHubPage.assert_called_once_with(control, control.items[-1], reselect_pos=(None, -1))


class RefreshDepthTest(KodiTestCase):
    """A scheduled refresh refetches the rows through the old viewport: the server's rows, which grouped copies outnumber."""

    def depths(self, cards, selected, **hub):
        win = home.HomeWindow.__new__(home.HomeWindow)
        control = mock.Mock()
        control.dataSource = mock.Mock(hubIdentifier='movie.recent', key='/hubs/recent', **hub)
        control.items = [home.kodigui.ManagedListItem(str(i), data_source=mock.Mock()) for i in range(cards)]
        control.getSelectedPos.return_value = selected
        win.hubControls = [control]
        return win._hubRefreshDepths()

    def test_grouped_rows_are_refetched_by_the_servers_rows(self):
        # 20 rows made 10 cards, card 8 selected: all 20 rows, or the refresh drops the selected card's copies
        self.assertEqual(self.depths(10, 8, versionOffset=20), {('movie.recent', '/hubs/recent'): 20})

    def test_ungrouped_rows_keep_their_depth(self):
        self.assertEqual(self.depths(10, 8), {})
        self.assertEqual(self.depths(30, 15), {('movie.recent', '/hubs/recent'): 22})
