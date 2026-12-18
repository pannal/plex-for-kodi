"""
The episodes screen in the Modern (2027) theme (themes/modern-2027/script-plex-episodes.xml.tpl): its season tabs (205, where PM4K's
template has a row of the other seasons at 401) - Show, then every season with this one marked - its summary popup
(350: the selected episode's summary under the show's title and the episode's) and the dim behind the rows below the
episodes. PM4K's season card and Resume/Restart pair aren't part of the port.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.util import T  # noqa: E402
from lib.windows import episodes, info, kodigui  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase  # noqa: E402


class Rows(list):
    selected = None

    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)

    def getSelectedItem(self):
        return self.selected

    def setSelectedItemByPos(self, pos):
        self.selected = self[pos]


def season(key):
    return SimpleNamespace(ratingKey=key, title='Season ' + key)


def window():
    win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.seasonsListControl = Rows()
    win.season = season('2')
    win.show_ = SimpleNamespace(ratingKey='9', title='Show', server='srv')
    win.fromWatchlist = False
    return win


class SeasonTabsTest(Modern2027TestCase, KodiTestCase):
    def test_the_template_decides_the_seasons_list(self):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.getControl = mock.Mock()
        win.useSeasonTabs()
        self.assertEqual((win.SEASONS_LIST_ID, win.hasSeasonTabs), (205, True))
        pm4k = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        pm4k.getControl = mock.Mock(side_effect=RuntimeError('Non-Existent Control 205'))
        pm4k.useSeasonTabs()
        self.assertEqual((pm4k.SEASONS_LIST_ID, pm4k.hasSeasonTabs), (401, False))

    def test_the_tabs(self):
        win = window()
        win.fillSeasonTabs([season('1'), win.season, season('3')])
        tabs = win.seasonsListControl
        self.assertEqual([mli.getLabel() for mli in tabs], [T(35058, 'Show'), 'Season 1', 'Season 2', 'Season 3'])
        self.assertEqual([mli.getProperty('current') for mli in tabs], ['', '', '1', ''])
        self.assertIs(tabs.selected, tabs[2])

    def test_vertical_navigation_skips_missing_rows_and_keeps_tabs_in_the_header(self):
        from tests.test_modern2027_home_cover import render

        root = render('modern-2027', 'episodes')
        def targets(cid, direction):
            return [(nav.get('condition'), nav.text) for nav in root.find(".//control[@id='{}']".format(cid))
                    .findall(direction)]

        self.assertIsNone(root.find(".//control[@id='350']"))
        self.assertEqual(targets(205, 'ondown'), [(None, '400')])
        self.assertEqual(targets(400, 'onup'), [('Control.IsVisible(205)', '205'), (None, '9000')])
        self.assertEqual(targets(300, 'ondown'), [('Control.IsVisible(502)', '402'),
                                                  ('Control.IsVisible(503)', '403'),
                                                  ('Control.IsVisible(504)', '404'), (None, 'noop')])
        self.assertIn(('Control.IsVisible(301)', '301'), targets(403, 'onup'))
        self.assertEqual(targets(205, 'onup'), [(None, 'noop')])

    def test_initial_fill_and_refresh_share_the_tab_model(self):
        win = window()
        win.hasSeasonTabs = win.manuallySelectedSeason = True
        show = mock.Mock()
        show.seasons.return_value = [season('1'), season('2'), season('3')]
        win.fillEpisodeSeasons(show)
        self.assertEqual(win.seasonsListControl.selected.dataSource.ratingKey, '2')
        win.seasonsListControl.setSelectedItemByPos(3)
        win.fillEpisodeSeasons(show, update=True, seasons=show.seasons.return_value)
        self.assertEqual(win.seasonsListControl.selected.dataSource.ratingKey, '3')
        self.assertEqual(win.seasonsListControl[2].getProperty('current'), '1')
        show.seasons.assert_called_once_with()

    def test_season_pages_include_overflow_directions_and_absolute_click_targets(self):
        for count in (7, 8, 14, 19):
            items = [kodigui.ManagedListItem(str(i)) for i in range(count)]
            items[-1].setBoolProperty('current', True)
            episodes.windowutils.prepareSeasonTabPages(items)
            for index, item in enumerate(items):
                slot = int(item.getProperty('tab.focus'))
                start = index - slot
                self.assertEqual(item.getProperty('tab.label.{}'.format(slot)), str(index))
                self.assertEqual(item.getProperty('tab.index.{}'.format(slot)), str(index))
                self.assertEqual(bool(item.getProperty('tab.before')), start > 0)
                self.assertEqual(bool(item.getProperty('tab.after')), start + 7 < count)
            self.assertEqual(items[-1].getProperty('tab.active'), '6')

    def test_single_season_keeps_show_and_active_season_tabs(self):
        for parent_key in ('1', 'show'):
            win = window()
            win.season = season(parent_key)
            win.fillSeasonTabs([season('1')])
            tabs = win.seasonsListControl
            self.assertEqual([tab.getLabel() for tab in tabs], [T(35058, 'Show'), 'Season 1'])
            self.assertIs(tabs.selected, tabs[1])
            self.assertEqual(tabs[1].getProperty('current'), '1')

    def test_the_show_tab_opens_the_show(self):
        win = window()
        win.SEASONS_LIST_ID = 205
        win.fillSeasonTabs([season('1'), win.season])
        win.seasonsListControl.selected = win.seasonsListControl[0]
        win.processCommand = mock.Mock()
        with mock.patch.object(episodes.opener, 'open', return_value='cmd') as opened:
            win.onClick(205)
        opened.assert_called_once_with('9', came_from='2', server='srv')
        win.processCommand.assert_called_once_with('cmd')


class SummaryTest(KodiTestCase):
    def test_the_selected_episodes_summary(self):
        win = window()
        mli = kodigui.ManagedListItem('Pilot')
        mli.setProperty('title', 'Pilot')
        mli.setProperty('summary', 'It begins.')
        win.episodeListControl = mock.Mock(getSelectedItem=lambda: mli)
        with mock.patch.object(info, 'showSummary') as shown:
            win.onClick(350)
        shown.assert_called_once_with('Show', 'It begins.', subtitle='Pilot')


class RowDimTest(KodiTestCase):
    def test_fresh_episode_focus_uses_the_selected_card(self):
        win = window()
        win.closing = win.initialized = win.hadUserInteraction = False
        win.hasSeasonTabs = True
        win.episodeListControl = mock.Mock()
        win.setCondFocusId = mock.Mock()
        win.selectPlayButton()
        win.setCondFocusId.assert_called_once_with(win.EPISODE_LIST_ID)
        win.episodeListControl.selectItem.assert_not_called()
        win.setCondFocusId.reset_mock()
        win.hadUserInteraction = True
        win.selectPlayButton()
        win.setCondFocusId.assert_not_called()

    def test_returning_to_the_episode_header_clears_all_scroll_offsets(self):
        win = window()
        win.hasSeasonTabs = True
        win.relatedListControl = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        win.setCondFocusId = mock.Mock()
        with mock.patch.object(episodes.xbmc, 'getCondVisibility', return_value=True):
            for cid in (402, 403, 404, 301, 400, 350, 205, 9001, 400, 318, 402):
                with self.subTest(control=cid):
                    win.onFocus(cid)
                    lower = cid in (402, 403, 404)
                    self.assertEqual(win.props['on.extras'], '1' if lower else '')
                    self.assertEqual(win.props['hub.focus'], str(cid - 400) if lower else '0')
        win.setCondFocusId.assert_not_called()

    def test_dim_below_the_episodes(self):
        win = window()
        win.setPlayButtonState = mock.Mock()
        writes = []
        win.setProperty = lambda key, value: writes.append((key, value))
        win.relatedListControl = mock.Mock()
        with mock.patch.object(episodes.xbmc, 'getCondVisibility', return_value=False):
            for cid in (400, 402, 301):
                win.onFocus(cid)
        self.assertEqual([v for k, v in writes if k == 'row.focused'], ['1', ''])


class OpeningFocusTest(KodiTestCase):
    """Where a season opens (selectPlayButton(), once its selected episode has loaded): the Modern (2027) theme on the episode
    list, its button row a Down away below it; PM4K's themes on Play. Once the user has moved, focus stays put."""

    def opened(self, modern2027, moved=False):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.closing = False
        win.fromWatchlist = False
        win.modern2027Buttons = modern2027
        win.currentItemLoaded = True
        win.hadUserInteraction = moved
        win.episodeListControl = mock.Mock(getSelectedItem=lambda: kodigui.ManagedListItem('Episode 1'))
        win.getFocusId = lambda: 0
        win.setFocusId = mock.Mock()
        with mock.patch.object(episodes.kodigui, 'waitForVisibility'), \
                mock.patch.object(episodes.xbmc, 'getCondVisibility', return_value=True):
            win.selectPlayButton()
        return win.setFocusId.call_args_list

    def test_the_modern2027_theme_opens_on_the_episode_list(self):
        self.assertEqual(self.opened(modern2027=True), [mock.call(episodes.EpisodesWindow.EPISODE_LIST_ID)])

    def test_pm4ks_themes_open_on_play(self):
        self.assertEqual(self.opened(modern2027=False), [mock.call(episodes.EpisodesWindow.PLAY_BUTTON_ID)])

    def test_once_the_user_has_moved_focus_stays(self):
        self.assertEqual(self.opened(modern2027=True, moved=True), [])
