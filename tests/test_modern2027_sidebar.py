"""
The Modern (2027) theme's sidebar on a screen other than Home (windowutils.SidebarMixin): Search, Home and Home's own sections
(what Home's section list shows, in its order), the screen's own section marked active; a click goes back to Home on
that section (Home swaps its rows in place), Search opens Search, the user button opens Home's user menu over the screen
(test_modern2027_user_menu_in_place.py) and the server button Home's server list. A screen whose template has no sidebar
(PM4K's own) does none of it.
"""

import os
import threading
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import home, windowutils  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase, make_engine  # noqa: E402

MOVIES = SimpleNamespace(key='1', title='Movies', type='movie')
SHOWS = SimpleNamespace(key='2', title='TV Shows', type='show')


class Screen(windowutils.SidebarMixin):
    def __init__(self, sidebar=True, section_key=None):
        self.controls = {windowutils.SIDEBAR_LIST_ID: mock.Mock()} if sidebar else {}
        self._section_key = section_key
        self._props = {}
        self.goRecommended = mock.Mock()
        self.goHome = mock.Mock()
        self.goHomeRoot = mock.Mock()
        self.searchButtonClicked = mock.Mock()

    def getControl(self, control_id):
        if control_id not in self.controls:
            raise RuntimeError('Non-Existent Control %d' % control_id)
        return self.controls[control_id]

    def setProperty(self, key, value):
        self._props[key] = value

    def getProperty(self, key):
        return self._props.get(key, '')

    def sidebarSectionKey(self):
        return self._section_key


def row(section, **props):
    """One of Home's section rows, with the properties Home's showSections() gave it."""
    mli = home.kodigui.ManagedListItem(getattr(section, 'title', ''), data_source=section)
    for key, value in props.items():
        mli.setProperty(key, value)
    return mli


def homeWindow():
    props = {'user.name': 'Jordan', 'user.avatar': 'http://avatar', 'server.name': 'NAS', 'server.icon': 'x.png'}
    return SimpleNamespace(sectionList=[row(s) for s in (home.home_section, MOVIES, SHOWS)],
                           getProperty=lambda key: props.get(key, ''))


class Modern2027SidebarTest(Modern2027TestCase, KodiTestCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(windowutils, 'HOME', homeWindow())
        patch.start()
        self.addCleanup(patch.stop)

    def items(self, screen):
        return screen.sidebarList.items

    def test_a_screen_without_the_sidebar_does_nothing(self):
        screen = Screen(sidebar=False)
        self.assertFalse(screen.setupSidebar())
        self.assertIsNone(screen.sidebarList)

    def test_search_home_and_homes_sections_with_this_screens_one_active(self):
        screen = Screen(section_key='2')
        self.assertTrue(screen.setupSidebar())
        items = self.items(screen)
        self.assertEqual([i.getLabel() for i in items], ['Search', 'Home', 'Movies', 'TV Shows'])
        self.assertEqual([i.getProperty('is.active') for i in items], ['', '', '', '1'])
        self.assertEqual(items[0].getProperty('is.search'), '1')
        self.assertEqual(items[1].getProperty('is.home'), '1')

    def test_path_mapped_libraries_show_homes_dots(self):
        # Home's rows carry the dots (showSections(): mapped, and the share down); this sidebar shows the same ones
        rows = [row(home.home_section), row(MOVIES, **{'is.mapped': '1'}),
                row(SHOWS, **{'is.mapped': '1', 'is.mapped.broken': '1'})]
        with mock.patch.object(windowutils.HOME, 'sectionList', rows):
            screen = Screen()
            screen.setupSidebar()
        items = self.items(screen)
        self.assertEqual([i.getProperty('is.mapped') for i in items], ['', '', '1', '1'])
        self.assertEqual([i.getProperty('is.mapped.broken') for i in items], ['', '', '', '1'])

    def test_the_user_and_server_come_from_home(self):
        screen = Screen()
        screen.setupSidebar()
        self.assertEqual((screen.getProperty('user.name'), screen.getProperty('server.name')), ('Jordan', 'NAS'))

    def test_clicks(self):
        screen = Screen(section_key='1')
        screen.setupSidebar()
        lst = screen.sidebarList
        for pos, expected in ((0, ('search',)), (1, ('home', None)), (3, ('home', '2'))):
            screen.goHome.reset_mock()
            screen.goHomeRoot.reset_mock()
            screen.searchButtonClicked.reset_mock()
            with self.subTest(pos=pos), mock.patch.object(type(lst), 'getSelectedItem',
                                                          return_value=self.items(screen)[pos]):
                self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_LIST_ID))
            if expected[0] == 'search':
                screen.searchButtonClicked.assert_called_once_with()
            elif expected[1] is None:
                screen.goHomeRoot.assert_called_once_with()  # Home's root, its own section
            else:
                screen.goRecommended.assert_called_once_with(expected[1], focus_sidebar=True)
        screen.goHome.reset_mock()
        # Home's user menu over the screen: an option Home runs goes back to it
        with mock.patch.object(windowutils.HOME, 'pickUserOption', create=True, return_value='switch'):
            self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_USER_BUTTON_ID))
        screen.goHome.assert_called_once_with('@user:switch')
        screen.goHome.reset_mock()
        self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_SERVER_BUTTON_ID))
        screen.goHome.assert_called_once_with('@server')
        self.assertFalse(screen.sidebarClicked(302))

    def test_up_from_server_selects_the_last_row_and_back_goes_home(self):
        screen = Screen(section_key='1')
        screen.setupSidebar()
        screen.getFocusId = lambda: windowutils.SIDEBAR_LIST_ID
        screen.trackSidebarFocus(windowutils.SIDEBAR_SERVER_BUTTON_ID)
        screen.trackSidebarFocus(windowutils.SIDEBAR_LIST_ID)
        self.assertEqual(screen.sidebarList.getSelectedPos(), 3)
        self.assertTrue(screen.backFromSidebar(windowutils.xbmcgui.ACTION_NAV_BACK))
        screen.goHomeRoot.assert_called_once()
        screen.getFocusId = lambda: 302
        self.assertFalse(screen.backFromSidebar(windowutils.xbmcgui.ACTION_NAV_BACK))

    def test_down_from_user_selects_the_first_row_while_left_from_content_keeps_selection(self):
        screen = Screen(section_key='1')
        screen.setupSidebar()
        # Starts on Movies (pos 2)
        self.assertEqual(screen.sidebarList.getSelectedPos(), 2)

        # Wrapping down past Server -> User -> sidebar list lands on the top item (0, Search)
        screen.trackSidebarFocus(windowutils.SIDEBAR_SERVER_BUTTON_ID)
        screen.trackSidebarFocus(windowutils.SIDEBAR_USER_BUTTON_ID)
        screen.trackSidebarFocus(windowutils.SIDEBAR_LIST_ID)
        self.assertEqual(screen.sidebarList.getSelectedPos(), 0)

        # Entering the sidebar from screen content keeps the list's current selection
        screen.sidebarList.selectItem(2)
        screen.trackSidebarFocus(302)
        screen.trackSidebarFocus(windowutils.SIDEBAR_LIST_ID)
        self.assertEqual(screen.sidebarList.getSelectedPos(), 2)
        windowutils.setSidebarFocus('')

    def test_sidebar_row_button_focus_click_and_back_and_library_ignores_sidebar_moves(self):
        screen = Screen(section_key='1')
        screen.setFocusId = mock.Mock()
        screen.setupSidebar()
        # First entry from content when Kodi defaults to 9500 redirects focus to the active row (9502, Movies)
        screen._previousSidebarFocus = 101
        screen.trackSidebarFocus(windowutils.SIDEBAR_ROW_BUTTON_BASE)
        screen.setFocusId.assert_called_once_with(windowutils.SIDEBAR_ROW_BUTTON_BASE + 2)
        self.assertEqual(screen.sidebarList.getSelectedPos(), 2)

        # Focus on row button 9502 (Movies) sets sidebar_focus='list' and updates selected pos
        screen.trackSidebarFocus(windowutils.SIDEBAR_ROW_BUTTON_BASE + 2)
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), 'list')
        self.assertEqual(screen.sidebarList.getSelectedPos(), 2)
        self.assertTrue(screen.sidebarHasFocus(windowutils.SIDEBAR_ROW_BUTTON_BASE + 2))

        # Back from a row button goes home
        screen.getFocusId = lambda: windowutils.SIDEBAR_ROW_BUTTON_BASE + 2
        self.assertTrue(screen.backFromSidebar(windowutils.xbmcgui.ACTION_NAV_BACK))
        screen.goHomeRoot.assert_called_once()

        # Click on row button 9503 (TV Shows) opens TV Shows even without prior selection
        screen.goRecommended.reset_mock()
        self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_ROW_BUTTON_BASE + 3))
        screen.goRecommended.assert_called_once_with('2', focus_sidebar=True)

        # Window properties reflect each populated row and clear unused slots
        self.assertEqual(screen.getProperty('sidebar.row.0.item'), '1')
        self.assertEqual(screen.getProperty('sidebar.row.0.label'), 'Search')
        self.assertEqual(screen.getProperty('sidebar.row.2.label'), 'Movies')
        self.assertEqual(screen.getProperty('sidebar.row.2.is.active'), '1')
        self.assertEqual(screen.getProperty('sidebar.row.4.item'), '')

        # LibraryWindow ignores MOVE_SET grid work while focus is in the sidebar
        from lib.windows import library
        lib_win = library.LibraryWindow.__new__(library.LibraryWindow)
        lib_win.goHomeAction = lambda a: False
        lib_win.backFromSidebar = lambda a: False
        lib_win.dragging = False
        lib_win.sidebarList = screen.sidebarList
        lib_win.getFocusId = lambda: windowutils.SIDEBAR_ROW_BUTTON_BASE + 1
        lib_win.showPanelControl = mock.Mock()
        lib_win.updateItem = mock.Mock()
        action = mock.Mock()
        action.getId.return_value = library.xbmcgui.ACTION_MOVE_DOWN
        with mock.patch.object(library.kodigui.MultiWindow, 'onAction'):
            lib_win.onAction(action)
        lib_win.showPanelControl.getSelectedPos.assert_not_called()

    def test_virtualized_sidebar_supports_over_40_items_scroll_and_selection(self):
        extra = [SimpleNamespace(key=str(i), title='Library {0}'.format(i), type='movie') for i in range(1, 56)]
        windowutils.HOME.sectionList = [
            home.kodigui.ManagedListItem('Home', data_source=home.home_section),
        ] + [
            home.kodigui.ManagedListItem(s.title, data_source=s) for s in extra
        ]
        # 57 total items on subscreen: Search + Home + 55 libraries
        screen = Screen(section_key='45')
        screen.setFocusId = mock.Mock()
        screen.setupSidebar()
        self.assertEqual(len(screen.sidebarList), 57)

        # Active section '45' (index 46: Search=0, Home=1, Library 45=46) is selected and visible in the viewport
        self.assertEqual(screen.sidebarList.getSelectedPos(), 46)
        self.assertEqual(screen.sidebarList.getSelectedItem().dataSource.key, '45')
        slot = screen.sidebarList.focusButtonId() - windowutils.SIDEBAR_ROW_BUTTON_BASE
        self.assertEqual(screen.getProperty('sidebar.row.{0}.label'.format(slot)), 'Library 45')
        self.assertEqual(screen.getProperty('sidebar.can_scroll_up'), '1')
        self.assertEqual(screen.getProperty('sidebar.can_scroll_down'), '1')

        # Clicking the focused slot opens Library 45, not item 40 or item `slot`
        screen.goRecommended.reset_mock()
        self.assertTrue(screen.sidebarClicked(windowutils.SIDEBAR_ROW_BUTTON_BASE + slot))
        screen.goRecommended.assert_called_once_with('45', focus_sidebar=True)

        # Scrolling down from the bottom slot reaches the very last library (index 56, key '55')
        last_slot = screen.sidebarList.visibleRows - 1
        screen.sidebarList.selectItem(55)
        screen.getFocusId = lambda: windowutils.SIDEBAR_ROW_BUTTON_BASE + last_slot
        self.assertEqual(screen.getProperty('sidebar.can_scroll_down'), '1')
        self.assertTrue(screen.backFromSidebar(windowutils.xbmcgui.ACTION_MOVE_DOWN))
        self.assertEqual(screen.sidebarList.getSelectedPos(), 56)
        self.assertEqual(screen.sidebarList.getSelectedItem().dataSource.key, '55')
        self.assertEqual(screen.getProperty('sidebar.can_scroll_down'), '')
        # At the real end, Down returns False so Kodi moves focus to the Server button
        self.assertFalse(screen.backFromSidebar(windowutils.xbmcgui.ACTION_MOVE_DOWN))

        # Scrolling up from slot 0 steps back to item 0 and clears can_scroll_up
        screen.sidebarList.selectItem(1)
        screen.getFocusId = lambda: windowutils.SIDEBAR_ROW_BUTTON_BASE
        screen.sidebarList.selectItem(20)
        # Ensure offset > 0, then move to top of current window and step up
        screen.sidebarList.selectItem(screen.sidebarList._scrollOffset)
        prev_pos = screen.sidebarList.getSelectedPos()
        self.assertTrue(screen.backFromSidebar(windowutils.xbmcgui.ACTION_MOVE_UP))
        self.assertEqual(screen.sidebarList.getSelectedPos(), prev_pos - 1)

        screen.sidebarList.selectItem(0)
        self.assertEqual(screen.getProperty('sidebar.can_scroll_up'), '')
        self.assertFalse(screen.backFromSidebar(windowutils.xbmcgui.ACTION_MOVE_UP))

    def test_sidebar_template_control_count_and_xml_size_stay_lean(self):
        target = self.mktemp()
        engine = make_engine(target)
        engine.apply('modern-2027', lambda *args: None)
        total_bytes = sum(
            os.path.getsize(os.path.join(target, name))
            for name in os.listdir(target)
            if name.endswith('.xml')
        )
        home_group = ET.parse(os.path.join(target, 'script-plex-home.xml')).find(".//control[@id='9000']")
        home_controls = len(list(home_group.iter('control')))
        self.assertLessEqual(home_controls, 200, 'Home sidebar control count too high: {}'.format(home_controls))
        self.assertLessEqual(total_bytes, 10 * 1024 * 1024, 'Generated XML too large: {}'.format(total_bytes))

    def test_an_items_library_key(self):
        self.assertEqual(windowutils.librarySectionKey(SimpleNamespace(librarySectionID=7)), '7')
        for item in (None, SimpleNamespace(), SimpleNamespace(librarySectionID='')):
            self.assertIsNone(windowutils.librarySectionKey(item))

    def test_focus_is_told_to_the_rows(self):
        screen = Screen()
        screen.trackSidebarFocus(windowutils.SIDEBAR_LIST_ID)
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), 'list')
        screen.trackSidebarFocus(windowutils.SIDEBAR_USER_BUTTON_ID)
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), 'other')
        screen.trackSidebarFocus(302)
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), '')

    def test_setup_sidebar_and_anchored_dialogs_clear_stale_sidebar_focus(self):
        from lib.windows import dialog, playersettings

        windowutils.setSidebarFocus('list')
        screen = Screen()
        screen.setupSidebar()
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), '')

        windowutils.setSidebarFocus('list')
        dialog.SelectDialog(
            'script-plex-settings_select_dialog.xml', '', 'Main', '1080i',
            heading='Choose action', options=[('a', 'A')], non_playback=True,
            anchor=(315, 660, 'top-left'),
        )
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), '')

        windowutils.setSidebarFocus('list')
        video = SimpleNamespace(mediaChoice=True)
        playersettings.VideoSettingsDialog(
            'script-plex-video_settings_dialog.xml', '', 'Main', '1080i',
            video=video, non_playback=True, anchor=(175, 660, 'top-left'),
        )
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), '')

    def test_sidebar_does_not_open_for_anchored_select_dialogs(self):
        target = self.mktemp()
        engine = make_engine(target)
        engine.apply('modern-2027', lambda *args: None)
        for name in ('script-plex-home.xml', 'script-plex-pre_play.xml', 'script-plex-episodes.xml'):
            with open(os.path.join(target, name), 'r', encoding='utf-8') as fp:
                xml_text = fp.read()
            sidebar_xml = ET.tostring(
                ET.fromstring(xml_text).find(".//control[@id='9000']"), encoding='unicode'
            )
            self.assertNotIn('script-plex-settings_select_dialog.xml', sidebar_xml, name)
            self.assertIn('script-plex-sidebar_menu.xml', sidebar_xml, name)
            self.assertIn('script-plex-user_menu.xml', sidebar_xml, name)


class HomeSidebarTest(KodiTestCase):
    def test_a_share_going_down_or_back_up_redraws_the_other_screens_sidebars(self):
        section = SimpleNamespace(title='Movies', mappingBroken=True)
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.lock = threading.RLock()
        win.sectionList = [row(home.home_section), row(section)]
        revision = win.sidebarRevision

        win.pathMappingProbeCallback()
        self.assertEqual(win.sectionList[1].getProperty('is.mapped.broken'), '1')
        self.assertEqual(win.sidebarRevision, revision + 1)

        win.pathMappingProbeCallback()  # unchanged: nothing to redraw
        self.assertEqual(win.sidebarRevision, revision + 1)

        section.mappingBroken = False
        win.pathMappingProbeCallback()
        self.assertEqual(win.sectionList[1].getProperty('is.mapped.broken'), '')
        self.assertEqual(win.sidebarRevision, revision + 2)

    def test_every_screens_rail_starts_at_the_top(self):
        # A fixedlist with a focus position keeps its first rows off the top when it has few, and a list
        # container triggers Kodi's CGUIBaseContainer hold-scroll accumulator (firing multiple click sounds
        # per visual move and stalling at the ends when Up/Down is held). A vertical grouplist of button
        # rows starts at the top whatever the count and steps 1:1 on held Up/Down while wrapping cleanly.
        target = self.mktemp()
        engine = make_engine(target)
        engine.apply('modern-2027', lambda *args: None)
        rails = {}
        for name in sorted(os.listdir(target)):
            if name.endswith('.xml'):
                group = ET.parse(os.path.join(target, name)).find(".//control[@id='9000']")
                if group is not None:
                    expected_id = '101' if name == 'script-plex-home.xml' else '9001'
                    rail = group.find(f"./control[@id='{expected_id}']")
                    rails[name] = (group, rail)
        self.assertIn('script-plex-pre_play.xml', rails)
        self.assertGreater(len(rails), 10)
        for name, (group, rail) in rails.items():
            with self.subTest(window=name):
                self.assertIsNotNone(rail)
                self.assertEqual(rail.get('type'), 'grouplist')
                # No list/fixedlist container inside the sidebar rail
                containers = [c for c in group.iter('control') if c.get('type') in ('list', 'fixedlist')]
                self.assertEqual(containers, [])
                # Search's row at the same height everywhere: Home's Search is a button above its list
                self.assertEqual(rail.findtext('posy'), '206' if name == 'script-plex-home.xml' else '118')
                # Button rows exist and chain vertically
                btn0 = rail.find(".//control[@type='button'][@id='9500']")
                btn1 = rail.find(".//control[@type='button'][@id='9501']")
                self.assertIsNotNone(btn0)
                self.assertIsNotNone(btn1)
                self.assertEqual(btn1.findtext('onup'), '9500')

    def test_sidebar_omits_legacy_server_iconmod_badges(self):
        # BUG-16: Home and all subscreens show the same clean server icon without 14x12 LAN/secure badges.
        target = self.mktemp()
        engine = make_engine(target)
        engine.apply('modern-2027', lambda *args: None)
        checked = 0
        for name in ('script-plex-home.xml', 'script-plex-pre_play.xml', 'script-plex-posters.xml'):
            with open(os.path.join(target, name), 'r', encoding='utf-8') as fp:
                xml_text = fp.read()
            self.assertNotIn('server.iconmod', xml_text, name)
            self.assertNotIn('server.iconmod2', xml_text, name)
            self.assertIn('menu.trigger', xml_text, name)
            self.assertIn('menu.accent_focus', xml_text, name)
            checked += 1
        self.assertEqual(checked, 3)

    def test_short_home_sidebar_has_only_selectable_sections(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.librarySettings = {}
        win.anyLibraryHidden = False
        win.sectionList = mock.Mock()
        win.setFocusId = mock.Mock()
        server = mock.Mock()
        server.library.sections.return_value = [MOVIES]
        server.playlists.return_value = []
        server.hasHubs.return_value = False
        manager = mock.Mock(selectedServer=server)
        manager.getWatchlistServer.return_value = None
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', manager), \
                mock.patch.object(home, 'pmm', SimpleNamespace(mapping={})):
            win.showSections()
        items = win.sectionList.addItems.call_args.args[0]
        self.assertEqual([item.dataSource for item in items], [home.home_section, MOVIES])

        self.assertEqual(items[0].iconImage, 'script.plex/home/type/home.png')

        win.sectionChanged = mock.Mock()
        win.setBoolProperty = mock.Mock()
        win._initialMovingSectionPos = None
        win.sectionMover(items[1], home.xbmcgui.ACTION_NAV_BACK)
        restored = win.sectionList.insertItem.call_args.args[1]
        self.assertEqual(restored.iconImage, items[0].iconImage)
        self.assertEqual(restored.getProperty('is.home'), '1')


    def test_watchlist_arrives_after_home_without_moving_the_cursor(self):
        from .test_managed_list_refresh import Window
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.lock = threading.RLock()
        win._shuttingDown = win._closing = False
        win.librarySettings = {'order': ['1', home.WATCHLIST_KEY, '2']}
        win.anyLibraryHidden = False
        win.sectionList = home.kodigui.ManagedControlList(Window(), 101, 7)
        win.setFocusId = mock.Mock()
        manager = mock.Mock()
        manager.selectedServer.library.sections.return_value = [MOVIES, SHOWS]
        manager.selectedServer.playlists.return_value = []
        manager.selectedServer.hasHubs.return_value = False
        section = mock.Mock(key=home.WATCHLIST_KEY, title='Watchlist')
        section.server.DEFER_HUBS = True
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', manager), \
                mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(ID='me', isOffline=False)), \
                mock.patch.object(home, 'watchlist_section', None), \
                mock.patch.object(home, 'pmm', SimpleNamespace(mapping={})), \
                mock.patch.object(home.backgroundthread.BGThreader, 'addTask') as queue, \
                mock.patch.object(home.WatchlistSectionTask, 'isCanceled', return_value=False), \
                mock.patch.object(home, 'loadWatchlistSection', return_value=section) as load:
            win.showSections()
            stale = queue.call_args.args[0]
            win.showSections()
            current = queue.call_args.args[0]
            load.assert_not_called()
            self.assertEqual([r.dataSource for r in win.sectionList], [home.home_section, MOVIES, SHOWS])
            win.sectionList.selectItem(2)
            stale.run()
            self.assertIsNone(home.watchlist_section)
            current.run()
            self.assertEqual([r.dataSource for r in win.sectionList], [home.home_section, MOVIES, section, SHOWS])
            self.assertIs(win.sectionList.getSelectedItem().dataSource, SHOWS)
            self.assertIs(home.watchlist_section, section)
            self.assertEqual(win.bottomItem, 3)


class HomeCommandsTest(KodiTestCase):
    def test_home_runs_a_user_option_and_opens_its_server_list(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.setFocusId = mock.Mock()
        win.doUserOption = mock.Mock()
        win.showServers = mock.Mock()
        win.processCommand('HOME:@user:switch')
        win.doUserOption.assert_called_once_with(force_option='switch')
        win.processCommand('HOME:@server')
        win.showServers.assert_called_once_with()
