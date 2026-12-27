"""
Home's section tabs in the Modern (2027) theme (includes/section_tabs.xml.tpl over Home's rows, 320): on a library section's
rows - Recommended, Home itself - then Library, the grid, Collections and Categories where the section has them, as the
library grid's own tabs. None on Home's root or a pinned view, nor in PM4K's own template.
"""

import threading
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.util import T  # noqa: E402
from lib.windows import genres, home, library, opener, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Tabs(list):
    selected = None

    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)

    def getSelectedItem(self):
        return self.selected

    def selectItem(self, pos):
        self.selected = self[pos]


def section(kind='movie', key='7'):
    return SimpleNamespace(key=key, TYPE=kind, type=kind, title='Films')


def window():
    win = home.HomeWindow.__new__(home.HomeWindow)
    win.lastFocusID = None
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.tabList = Tabs()
    win.processCommand = mock.Mock()
    win._ignoreInput = False
    return win


class HomeTabsTest(KodiTestCase):
    def test_a_library_sections_tabs(self):
        win = window()
        win.showSectionTabs(section())
        labels = [T(35407, 'Recommended'), T(35408, 'Library'), T(32490, 'Collections'), T(34102, 'Categories')]
        self.assertEqual([mli.getLabel() for mli in win.tabList], labels)
        self.assertEqual([mli.getProperty('current') for mli in win.tabList], ['1', '', '', ''])
        self.assertEqual(win.props['hide.section_tabs'], '')

    def test_leaving_each_header_parks_the_cursor_on_its_open_view(self):
        for tab_id, active, count in [(320, i, 4) for i in range(4)] + [(205, 0, 9), (205, 8, 9)]:
            with self.subTest(tab_id=tab_id, active=active):
                tabs = Tabs()
                for pos in range(count):
                    tab = library.kodigui.ManagedListItem(str(pos))
                    tab.setBoolProperty('current', pos == active)
                    tabs.append(tab)
                hovered = (active + 1) % count
                tabs.selectItem(hovered)
                for previous, focus in [(400, tab_id), (tab_id, tab_id), (tab_id, 7401), (7401, tab_id)]:
                    self.assertFalse(windowutils.restoreActiveTabOnLeave(tabs, tab_id, previous, focus))
                    self.assertIs(tabs.selected, tabs[hovered])
                self.assertTrue(windowutils.restoreActiveTabOnLeave(tabs, tab_id, tab_id, 400))
                self.assertIs(tabs.selected, tabs[active])

    def test_built_once_per_section(self):
        win = window()
        films = section()
        win.showSectionTabs(films)
        win.tabList.selected = win.tabList[2]
        win.showSectionTabs(films)  # a refresh of the same rows
        self.assertIs(win.tabList.selected, win.tabList[2])
        win.showSectionTabs(section(kind='show', key='8'))
        self.assertIs(win.tabList.selected, win.tabList[0])

    def test_return_to_recommended_focuses_the_tab_without_opening_the_rail_or_grid(self):
        win = window()
        films = section()
        win.lastSection = films
        win.lastHubs = films.key
        win.showSectionTabs(films)
        win.tabList.selectItem(2)
        item = SimpleNamespace(dataSource=films, pos=lambda: 1)
        win.sectionList = mock.MagicMock()
        win.sectionList.__iter__.return_value = [item]
        win.cancelSectionChange = mock.Mock()
        win.setHubFocus = mock.Mock()
        win.setFocusId = mock.Mock()
        with mock.patch.object(opener, 'sectionClicked') as grid:
            win.selectRecommended(films.key)
        win.setFocusId.assert_called_once_with(320)
        self.assertEqual(win.lastFocusID, 320)
        self.assertEqual(win.tabList.selected.getProperty('content.mode'), 'recommended')
        grid.assert_not_called()

    def test_related_sidebar_selects_the_destination_when_home_reactivates(self):
        win = window()
        old_section = section(kind='show', key='8')
        films = section()
        win.lastSection, win.lastHubs = old_section, old_section.key
        win.sectionList = mock.MagicMock()
        win.sectionList.__iter__.return_value = [SimpleNamespace(dataSource=films, pos=lambda: 1)]
        win.cancelSectionChange = win.setHubFocus = mock.Mock()
        win.setFocusId = mock.Mock()
        win._sectionReallyChanged = mock.Mock()
        win.show = mock.Mock()
        child = windowutils.GoHomeMixin()
        child.closeWithCommand = mock.Mock()
        events = mock.Mock()
        for obj, name in ((win._sectionReallyChanged, 'select'), (win.setFocusId, 'focus'),
                          (child.closeWithCommand, 'close'), (win.show, 'show')):
            events.attach_mock(obj, name)
        with mock.patch.object(windowutils, 'HOME', win):
            child.goRecommended(films.key, focus_sidebar=True)
        self.assertEqual(events.mock_calls, [mock.call.close('HOME'), mock.call.show()])
        self.assertEqual(win._sidebarReturnSection, films.key)
        win._shuttingDown = win._closing = win._ignoreReInit = win._applyTheme = win._reloadOnReinit = False
        win._odHubsDirty = False
        with mock.patch.object(home.player.PLAYER, 'bgmPlaying', False):
            win.onReInit()
        self.assertIsNone(win._sidebarReturnSection)
        self.assertEqual(events.mock_calls[-2:], [mock.call.select(films), mock.call.focus(win.SECTION_LIST_ID)])
        self.assertEqual(win.lastFocusID, win.SECTION_LIST_ID)

    def test_none_on_homes_root(self):
        # Home's own section and Playlists, as Home has them: not libraries, so no TYPE
        for virtual in (home.home_section, home.playlists_section):
            win = window()
            win.showSectionTabs(virtual)
            self.assertEqual(list(win.tabList), [])
            self.assertEqual(win.props['hide.section_tabs'], '1')

    def test_a_failure_before_the_draw_leaves_the_rows_shown(self):
        """The Modern (2027) Home hides its rows while 'drawing' is set (Window.Property(drawing)): whatever fails on the way to
        the draw, showHubs() clears it again."""
        win = window()
        win.lock = threading.RLock()
        win.hasRail = True
        win.markActiveSection = mock.Mock()
        win.showSectionTabs = mock.Mock(side_effect=RuntimeError('tabs'))
        win._showHubs = mock.Mock()
        with self.assertRaises(RuntimeError):
            win.showHubs(section())
        self.assertEqual(win.props['drawing'], '')

    def test_pm4ks_template_has_none(self):
        win = window()
        win.tabList = None
        win.showSectionTabs(section())  # nothing to fill, nothing raised

    def click(self, win, mode):
        win.tabList.selected = next(m for m in win.tabList if m.getProperty('content.mode') == mode)
        win.onClick(320)

    def test_what_each_tab_does(self):
        win = window()
        win._sectionChangeLock = threading.Lock()
        win.lock = threading.RLock()
        win.sectionChangeTimeout = 12.0
        films = section()
        win.showSectionTabs(films)
        with mock.patch.object(opener, 'sectionClicked', return_value='grid') as grid, \
                mock.patch.object(opener, 'handleOpen', return_value='genres') as opened:
            self.click(win, 'recommended')
            win.processCommand.assert_not_called()
            self.click(win, 'library')
            self.assertIsNone(win.sectionChangeTimeout)
            self.assertIs(win.lastSection, films)
            grid.assert_called_with(films, item_type=films.TYPE)
            self.click(win, 'collections')
            grid.assert_called_with(films, item_type='collection')
            self.click(win, 'categories')
            self.assertIs(opened.call_args[0][0], genres.GenreBrowserWindow)
        self.assertEqual([c[0][0] for c in win.processCommand.call_args_list], ['grid', 'grid', 'genres'])


class OpenAsCollectionsTest(KodiTestCase):
    def test_the_grid_opens_in_the_type_asked_for(self):
        films = SimpleNamespace(key='7', TYPE='movie', get={}.get, server=SimpleNamespace(uuid='u'))
        with mock.patch.object(opener, 'handleOpen'):
            opener.sectionClicked(films, item_type='collection')
            self.assertEqual(library.ITEM_TYPE, 'collection')
            opener.sectionClicked(films)
            self.assertEqual(library.ITEM_TYPE, 'movie')
