"""
The show screen in the Modern (2027) theme (themes/modern-2027/script-plex-seasons.xml.tpl): its season tabs over the screen (205: Show,
this screen, then a tab per season, which opens it as the season row does), the season count in the header and each
season's episode count. Its rows' depth (hub.focus) counts from 1 at the season row, which its slides key on; PM4K's
own template counts from 0.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.util import T  # noqa: E402
from lib.windows import kodigui, subitems  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Rows(list):
    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)

    def getSelectedItem(self):
        return self.selected


def season(key, title):
    return SimpleNamespace(ratingKey=key, title=title)


def window(tabs=True):
    win = subitems.ShowWindow.__new__(subitems.ShowWindow)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.subItemListControl = Rows(kodigui.ManagedListItem(s.title, data_source=s)
                                  for s in (season('11', 'Season 1'), season('12', 'Season 2')))
    win.seasonTabsControl = Rows() if tabs else None
    win.fromWatchlist = False
    return win


class SeasonTabsTest(KodiTestCase):
    def test_the_tabs(self):
        win = window()
        win.fillSeasonTabs()
        tabs = win.seasonTabsControl
        self.assertEqual([mli.getLabel() for mli in tabs], [T(35058, 'Show'), 'Season 1', 'Season 2'])
        self.assertEqual([mli.getProperty('current') for mli in tabs], ['1', '', ''])

    def test_pm4ks_template_has_none(self):
        win = window(tabs=False)
        win.fillSeasonTabs()  # nothing to fill, nothing raised

    def test_a_season_tab_opens_its_season(self):
        win = window()
        win.fillSeasonTabs()
        win.subItemListClicked = mock.Mock()
        win.seasonTabsControl.selected = win.seasonTabsControl[2]
        win.onClick(205)
        win.subItemListClicked.assert_called_once_with(win.subItemListControl[1])

    def test_the_show_tab_is_this_screen(self):
        win = window()
        win.fillSeasonTabs()
        win.subItemListClicked = mock.Mock()
        win.seasonTabsControl.selected = win.seasonTabsControl[0]
        win.onClick(205)
        win.subItemListClicked.assert_not_called()

    def test_row_depth(self):
        for tabs, expected in ((True, ['1', '2']), (False, ['0', '1'])):
            win = window(tabs)
            win.trackSidebarFocus = mock.Mock()
            win.relatedListControl = mock.Mock()
            depths = []
            with mock.patch.object(subitems.xbmc, 'getCondVisibility', return_value=False):
                for cid in (400, 401):
                    win.onFocus(cid)
                    depths.append(win.props['hub.focus'])
            self.assertEqual(depths, expected, tabs)


class CountsTest(KodiTestCase):
    def test_the_season_count(self):
        win = window()
        win.mediaItem = SimpleNamespace(childCount='3')
        win.setSeasonCount()
        words = T(34003, '{} seasons').format(3).split(' ')
        self.assertEqual(win.props['season.count'], ' '.join(words[:-1] + [words[-1].capitalize()]))
        win.mediaItem = SimpleNamespace(childCount='1')
        win.setSeasonCount()
        self.assertTrue(win.props['season.count'].startswith('1 '))

    def test_each_seasons_episode_count(self):
        win = window()
        thumb = mock.Mock(asTranscodedImageURL=lambda *a: '/t')
        show = SimpleNamespace(type='show')
        mli = win._createListItem(show, SimpleNamespace(title='Season 1', defaultThumb=thumb,
                                                        leafCount=mock.Mock(asInt=lambda: 10)))
        self.assertEqual(mli.getProperty('episode.count'), T(35056, '{} episodes').format(10))
        mli = win._createListItem(show, SimpleNamespace(title='Specials', defaultThumb=thumb,
                                                        leafCount=mock.Mock(asInt=lambda: 1)))
        self.assertEqual(mli.getProperty('episode.count'), T(35057, '{} episode').format(1))
