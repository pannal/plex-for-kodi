"""
The library grid in the Modern (2027) theme (themes/modern-2027/library.xml.tpl, library_posters.xml.tpl): the sort button's direction
(sort.icon), the letter scrubber shown when the fill gave it letters (script.plex.sort.alpha), and the tabs over the
grid - Recommended, back on Home on this section; Library, this grid; and where the section has them, Collections and
Categories (includes/section_tabs.xml.tpl). PM4K's own templates have no tabs: nothing is built for them.
"""

from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import genres, kodigui, library, windowutils  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase  # noqa: E402


def window(kind='movie', tabs=True):
    win = library.LibraryWindow.__new__(library.LibraryWindow)
    win._current = None  # no view window: MultiWindow looks a missing attribute up on it
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.getProperty = lambda key: win.props.get(key, '')
    win.setBoolProperty = lambda key, value: win.setProperty(key, value and '1' or '')  # the view window's
    win.section = SimpleNamespace(key='7', TYPE=kind, title='Films')
    controls = {library.LibraryWindow.TAB_LIST_ID: mock.Mock()} if tabs else {}

    def getControl(control_id):
        if control_id not in controls:
            raise RuntimeError('Non-Existent Control %d' % control_id)
        return controls[control_id]
    win.getControl = getControl
    win.goHome = mock.Mock()
    win.goRecommended = mock.Mock()
    win.browseGenres = mock.Mock()
    win.switchItemType = mock.Mock()
    return win


class SortTest(KodiTestCase):
    def test_the_sort_buttons_direction(self):
        win = window()
        for desc, icon in ((True, 'desc'), (False, 'asc')):
            win.sortDesc = desc
            win.updateSortIcon()
            self.assertEqual(win.props['sort.icon'], icon)

    def test_the_scrubber_shows_when_the_fill_gave_it_letters(self):
        win = window()
        win.keyListControl = mock.Mock()
        win.setKeyListItems([kodigui.ManagedListItem('A')])
        self.assertEqual(util.getGlobalProperty('sort.alpha'), '1')
        win.keyListControl.addItems.assert_called_once()
        win.setKeyListItems([])
        self.assertEqual(util.getGlobalProperty('sort.alpha'), '')


class GridScrollTest(KodiTestCase):
    def test_the_scrubber_moves_once_per_letter_and_follows_the_next_letter(self):
        win = window()
        win.dragging = False
        win.lastItem = None
        win.POSTERS_PANEL_ID, win.SCROLLBAR_ID = 101, 102
        win.getFocusId = lambda: win.POSTERS_PANEL_ID
        win.requestChunk = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        win.onItemChanged = mock.Mock()
        win.keyListControl = mock.Mock()
        win.keyListControl.getSelectedPosition.return_value = 0
        win.keyListControl.selectItem.side_effect = (
            lambda pos: setattr(win.keyListControl.getSelectedPosition, 'return_value', pos)
        )
        win.keyItems = {'K': SimpleNamespace(pos=lambda: 11), 'L': SimpleNamespace(pos=lambda: 12)}
        win.showPanelControl = mock.Mock()
        action = SimpleNamespace(getId=lambda: xbmcgui.ACTION_MOVE_DOWN)

        with mock.patch.object(kodigui.MultiWindow, 'onAction'), \
                mock.patch.object(util, 'setGlobalProperty', wraps=util.setGlobalProperty) as write:
            for pos, key in enumerate(('K', 'K', 'L'), start=50):
                mli = SimpleNamespace(pos=lambda pos=pos: pos, dataSource=object(),
                                      getProperty=lambda name, key=key: key)
                win.showPanelControl.getSelectedItem.return_value = mli
                win.showPanelControl.getSelectedPos.return_value = pos
                win.showPanelControl.getItemByPos.return_value = mli
                win.onAction(action)
                self.assertEqual(key, util.getGlobalProperty('key'))

        self.assertEqual([mock.call('key', 'K'), mock.call('key', 'L')], write.call_args_list)
        self.assertEqual([mock.call(11), mock.call(12)], win.keyListControl.selectItem.call_args_list)
        self.assertEqual([mock.call(50), mock.call(51), mock.call(52)], win.requestChunk.call_args_list)


class LibraryOpenTest(KodiTestCase):
    def test_the_grid_requests_page_one_before_binding_placeholders(self):
        win = window()
        win.section.type = 'movie'
        win.section.all = mock.Mock(return_value=SimpleNamespace(totalSize=library.plexobjects.PlexValue(2)))
        win.sort = 'addedAt'
        win.subDir = win.closing = False
        win._listGeneration = 0
        win.lock = library.threading.Lock()
        win.boolFilters = {}
        win.tasks = library.backgroundthread.Tasks()
        win.showPanelControl = mock.Mock()
        win.keyListControl = mock.Mock()
        win.setFocusId = mock.Mock()
        win.POSTERS_PANEL_ID = 101
        win.getFilterOpts = win.getSortOpts = lambda: None
        win.sectionFoundEmpty = mock.Mock()
        win.setKeyListItems = mock.Mock()
        events = []
        win.showPanelControl.addItems.side_effect = lambda items: events.append(('bind', len(items)))

        worker = library.backgroundthread.BGThreader

        def schedule(tasks):
            for task in tasks:
                if isinstance(task, library.ChunkRequestTask):
                    events.append(('request', task.start))
                else:
                    task._run()

        with mock.patch.object(library.busy.BusyWindow, 'create'), \
                mock.patch.object(library, 'ITEM_TYPE', None), \
                mock.patch.object(worker, 'addTasksToFront', side_effect=schedule), \
                mock.patch.object(worker, 'working', create=True, return_value=False) as shared_queue:
            win._fillShows()

        self.assertEqual(events[:2], [('request', 0), ('bind', 2)])
        shared_queue.assert_not_called()

    def test_modern_tv_grid_fills_visible_posters_before_the_rest_of_the_page(self):
        win = window('show')
        win.section.type = 'show'
        win.section.all = mock.Mock(return_value=SimpleNamespace(totalSize=library.plexobjects.PlexValue(526)))
        win.sectionFoundEmpty = win.setKeyListItems = win.setFocusId = mock.Mock()
        win.keyListControl = win.showPanelControl = mock.Mock()
        win.sidebarList = mock.Mock()
        win.getFilterOpts = win.getSortOpts = lambda: None
        win.sort, win.boolFilters = 'addedAt', {}
        win.subDir = win.closing = False
        win._listGeneration = 0
        win.lock = library.threading.Lock()
        win.tasks = library.backgroundthread.Tasks()
        win._chunkCallback = mock.Mock()
        scheduled = []
        with mock.patch.object(library, 'ITEM_TYPE', 'show'), mock.patch.object(library.busy.BusyWindow, 'create'), \
                mock.patch.object(library.backgroundthread.BGThreader, 'addTasksToFront', side_effect=scheduled.extend):
            win._fillShows()
            first = scheduled[0]
            self.assertEqual((first.start, first.size), (0, 24))
            page = list(range(24))
            first.callback(page, 0)
            win._chunkCallback.assert_called_once_with(page, 0, generation=win._listGeneration)
            tail = next(task for task in scheduled if task.start == 24)
            self.assertEqual(tail.start + tail.size, win.CHUNK_SIZE)
            win._cancelGridTasks()
            count = len(scheduled)
            first.callback(page, 0)
            self.assertEqual(len(scheduled), count)


class TabsTest(Modern2027TestCase, KodiTestCase):
    def tabs(self, win):
        return [(m.getProperty('content.mode'), m.getProperty('current')) for m in win.tabList.items]

    def test_empty_collections_keep_the_section_tabs_reachable(self):
        win = window()
        win.section.type = 'movie'
        win.section.all = mock.Mock(return_value=SimpleNamespace(totalSize=library.plexobjects.PlexValue(0)))
        win.section.jumpList = mock.Mock()
        win.sort = 'titleSort'
        win.subDir = win.filter = None
        win.boolFilters = {}
        win._listGeneration = 0
        win.POSTERS_PANEL_ID = 101
        win.sidebarList = mock.Mock()
        win.librarySettings = mock.Mock()
        win.librarySettings.getItemType.return_value = 'collection'
        win.getFilterOpts = win.getSortOpts = lambda: None
        win.sortDisplay = lambda: 'Title'
        win._cancelGridTasks = win.setTitle = win.updateFilterDisplay = mock.Mock()
        win.sectionFoundEmpty = mock.Mock()
        win.setFocusId = mock.Mock()
        win.fill = win._fillShows

        with mock.patch.object(library, 'ITEM_TYPE', 'collection'), mock.patch.object(library.busy.BusyWindow, 'create'):
            win.setupSectionTabs()
            with mock.patch.object(kodigui, 'ManagedControlList'):
                win.doRefill()
            self.assertEqual(win.props['no.content.filtered'], '1')
            self.assertEqual(win.props['content.filling'], '')
            win.setFocusId.assert_called_once_with(win.TAB_LIST_ID)
            win.section.jumpList.assert_not_called()
            win.sectionFoundEmpty.assert_not_called()
            self.click(win, 'library')
            win.switchItemType.assert_called_once_with('movie')

    def test_each_kind_of_library_gets_its_tabs(self):
        for kind, modes in (('movie', ['recommended', 'library', 'collections', 'categories']),
                            ('show', ['recommended', 'library', 'collections', 'categories']),
                            ('artist', ['recommended', 'library', 'collections']),
                            ('photo', ['recommended', 'library'])):
            win = window(kind)
            with self.subTest(kind=kind), mock.patch.object(library, 'ITEM_TYPE', None):
                win.setupSectionTabs()
                self.assertEqual([mode for mode, _ in self.tabs(win)], modes)
                self.assertEqual(win.props['hide.section_tabs'], '')

    def test_the_active_tab(self):
        for item_type, active in ((None, 'library'), ('collection', 'collections'), ('episode', 'library')):
            win = window('show')
            with self.subTest(item_type=item_type), mock.patch.object(library, 'ITEM_TYPE', item_type):
                win.setupSectionTabs()
                self.assertEqual([mode for mode, current in self.tabs(win) if current], [active])

    def test_no_tabs_for_other_sections_or_templates(self):
        win = window('playlist')
        win.setupSectionTabs()
        self.assertEqual(win.props['hide.section_tabs'], '1')
        win = window(tabs=False)
        win.setupSectionTabs()
        self.assertIsNone(win.tabList)
        self.assertNotIn('hide.section_tabs', win.props)

    def click(self, win, mode):
        mli = next(m for m in win.tabList.items if m.getProperty('content.mode') == mode)
        with mock.patch.object(type(win.tabList), 'getSelectedItem', return_value=mli):
            win.onClick(library.LibraryWindow.TAB_LIST_ID)

    def test_what_each_tab_does(self):
        with mock.patch.object(library, 'ITEM_TYPE', None):
            win = window()
            win.setupSectionTabs()
            self.click(win, 'recommended')
            win.goRecommended.assert_called_once_with('7')
            self.click(win, 'categories')
            win.browseGenres.assert_called_once_with()
            self.click(win, 'library')
            win.switchItemType.assert_not_called()
            self.click(win, 'collections')
            win.switchItemType.assert_called_once_with('collection')
        with mock.patch.object(library, 'ITEM_TYPE', 'collection'):
            win = window()
            win.setupSectionTabs()
            self.click(win, 'library')
            win.switchItemType.assert_called_once_with('movie')


class AlbumTilesTest(KodiTestCase):
    def test_an_album_tile_has_its_title_and_artist(self):
        win = window(kind='artist')
        win.section.type = 'artist'
        win.closing = False
        win.lock = mock.MagicMock()
        win.setBackground = mock.Mock()
        tile = kodigui.ManagedListItem()
        win.showPanelControl = [tile]
        thumb = mock.Mock(asTranscodedImageURL=lambda *a: '/thumb')
        album = SimpleNamespace(TYPE='album', parentTitle='Band', title='Record', defaultTitle='Record',
                                year='1999', summary='', defaultThumb=thumb)
        with mock.patch.object(library, 'ITEM_TYPE', 'album'):
            win._chunkCallback([album], 0)
        self.assertEqual(tile.getProperty('album.title'), 'Record')
        self.assertEqual(tile.getProperty('album.artist'), 'Band')
        self.assertEqual(tile.getLabel(), 'Band\nRecord')  # PM4K's own templates' two lines


class GenresTest(KodiTestCase):
    """The genres screen (Categories) in the Modern (2027) theme: the library shell's rail and tabs, with Categories active."""

    def window(self):
        win = genres.GenreBrowserWindow.__new__(genres.GenreBrowserWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.setBoolProperty = lambda key, value: win.setProperty(key, value and '1' or '')
        win.section = SimpleNamespace(key='7', title='Films', TYPE='movie')
        win.goHome = mock.Mock()
        win.processCommand = mock.Mock()
        return win

    def test_its_rail_and_categories_tab(self):
        win = self.window()
        self.assertEqual(win.sidebarSectionKey(), '7')
        controls = {windowutils.SIDEBAR_LIST_ID: mock.Mock(), genres.GenreBrowserWindow.TAB_LIST_ID: mock.Mock()}
        win.getControl = lambda control_id: controls[control_id]
        win.setupSectionTabs()
        self.assertEqual(win.props['hide.section_tabs'], '')
        self.assertEqual([m.getProperty('content.mode') for m in win.tabList if m.getProperty('current')], ['categories'])
        # Home's user menu over the screen: an option Home runs goes back to it
        user_menu = SimpleNamespace(pickUserOption=mock.Mock(return_value='switch'), _applyTheme=False)
        with mock.patch.object(windowutils, 'HOME', user_menu):
            win.onClick(windowutils.SIDEBAR_USER_BUTTON_ID)
        win.goHome.assert_called_once_with('@user:switch')

    def test_legacy_categories_open_the_original_grid(self):
        for theme in ('classic', 'modern', 'modern-colored', 'modern-dotted'):
            with self.subTest(theme=theme):
                util.setSetting('theme', theme)
                win = self.window()
                win.getControl = mock.Mock()
                win.setupSectionTabs()
                win.getControl.assert_not_called()
                self.assertIsNone(win.tabList)
                item = SimpleNamespace(dataSource=SimpleNamespace(key='?genre=1', title='Comedy'))
                win.genreListControl = mock.Mock(getSelectedItem=lambda: item)
                with mock.patch.object(genres.opener, 'sectionClicked', return_value='') as opened:
                    win.genreClicked()
                self.assertEqual(set(opened.call_args.kwargs), {'filter_'})

    def test_filtered_results_use_categories_and_return_tab_choices_to_the_parent(self):
        win = window()
        win.fromCategories = True
        win.closeWithCommand = mock.Mock()
        win.doClose = mock.Mock()
        win.setupSectionTabs()
        self.assertEqual([m.getProperty('content.mode') for m in win.tabList if m.getProperty('current')], ['categories'])
        for item in win.tabList:
            mode = item.getProperty('content.mode')
            with mock.patch.object(type(win.tabList), 'getSelectedItem', return_value=item):
                win.sectionTabClicked()
            if mode == 'recommended':
                win.goRecommended.assert_called_once_with(win.section.key)
            elif mode == 'categories':
                win.doClose.assert_called_once_with()
            else:
                win.closeWithCommand.assert_called_with(mode)

    def test_its_rails_search(self):
        win = self.window()
        with mock.patch.object(genres.search, 'dialog', return_value='HOME') as dialog:
            win.searchButtonClicked()
        dialog.assert_called_once_with(win, section_id='7')
        win.processCommand.assert_called_once_with('HOME')
