"""
The Modern (2027) theme's library management, Plex Uno's look on PM4K's own settings: the Libraries picker (a card list of what
Home shows, in its order, then what it hides - a row's pin is whether Home shows it, Move its place), Manage Hubs as a
card list (a row's tile shows or hides it, Move places a shown one), and a section's menu beside the sidebar rather
than PM4K's dropdown. PM4K's own template keeps its dropdowns.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.util import T  # noqa: E402
from lib.windows import dialog, dropdown, home  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402

CARD = dropdown.CardListDialog


class Item(SimpleNamespace):
    def getProperty(self, key):
        return self.props.get(key, '')


def library(key, title, kind='movie'):
    return SimpleNamespace(key=key, title=title, type=kind, TYPE=kind)


class Rows(list):
    """A dropdown's options list, as the callbacks see it."""
    pos = 0

    def getSelectedPos(self):
        return self.pos


def window(shown, hidden=(), settings=None, rail=True):
    win = home.HomeWindow.__new__(home.HomeWindow)
    win.hasRail = rail
    win.sectionList = [Item(dataSource=home.home_section, props={'item': '1'})] + \
        [Item(dataSource=s, props={'item': '1'}) for s in shown]
    # the server's own order: by key here
    win.allSections = dict((str(s.key), s) for s in sorted(list(shown) + list(hidden), key=lambda s: s.key)
                           if s.key not in ('playlists', home.WATCHLIST_KEY))
    win.librarySettings = settings if settings is not None else {}
    for s in hidden:
        win.librarySettings.setdefault(s.key, {})['show'] = False
    win.saveLibrarySettings = mock.Mock()
    win.lastSection = home.home_section
    win.hubControls = None
    return win


def choose(win, option, column):
    chosen = dict(option, column=column)
    return win._onLibraryPickerChoice(Rows(), SimpleNamespace(dataSource=chosen))


def libraryRows(options):
    return [(o['display'], o['indicator'], o['properties'].get('nomove', ''))
            for o in options if o and o.get('key') == 'library']


FILMS = library('1', 'Films')
SHOWS = library('2', 'TV', 'show')
MUSIC = library('3', 'Music', 'artist')
PINNED, UNPINNED = home.HomeWindow.LIBRARY_PINNED, home.HomeWindow.LIBRARY_UNPINNED


class LibraryPickerRowsTest(KodiTestCase):
    def test_shown_in_homes_order_then_the_hidden(self):
        win = window([SHOWS, home.playlists_section, FILMS], hidden=[MUSIC],
                     settings={'order': ['2', 'playlists', '1']})
        win._openLibraryPicker()
        options = win._libraryPickerOptions()
        self.assertEqual(libraryRows(options), [('TV', PINNED, ''), (T(32333, 'Playlists'), PINNED, ''),
                                                ('Films', PINNED, ''), ('Music', UNPINNED, '1')])
        # Libraries Picker keeps pin icons rather than toggle sliders
        for opt in options:
            if opt and opt.get('key') == 'library':
                self.assertNotIn('toggle', opt['properties'])
        # the hidden ones below the first separator: the dropdown's move bound
        self.assertIsNone(options[3])

    def test_reset_order_only_with_an_order(self):
        win = window([FILMS, SHOWS])
        win._openLibraryPicker()
        self.assertNotIn('reset_order', [o and o['key'] for o in win._libraryPickerOptions()])
        win = window([SHOWS, FILMS], settings={'order': ['2', '1']})
        win._openLibraryPicker()
        self.assertEqual(win._libraryPickerOptions()[-1]['key'], 'reset_order')

    def test_a_pinned_view_follows_its_library_and_isnt_a_row(self):
        view = home.PinnedTypeSection.__new__(home.PinnedTypeSection)
        win = window([FILMS])
        win.sectionList.append(Item(dataSource=view, props={'item': '1'}))
        win._openLibraryPicker()
        self.assertEqual([r[0] for r in libraryRows(win._libraryPickerOptions())], ['Films'])


class LibraryPickerChoiceTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.win = window([FILMS, SHOWS], hidden=[MUSIC])
        self.win._openLibraryPicker()

    def row(self, title):
        return next(o for o in self.win._libraryPickerOptions() if o and o.get('display') == title)

    def test_unpinning_hides_it_from_home(self):
        result = choose(self.win, self.row('TV'), CARD.PIN)
        self.assertFalse(self.win.librarySettings['2']['show'])
        self.assertEqual(result[0], 'rebuild')
        self.assertEqual(libraryRows(result[1])[-2:], [('TV', UNPINNED, '1'), ('Music', UNPINNED, '1')])

    def test_pinning_shows_it_at_the_end(self):
        result = choose(self.win, self.row('Music'), CARD.PIN)
        self.assertTrue(self.win.librarySettings['3']['show'])
        self.assertEqual([r[0] for r in libraryRows(result[1])], ['Films', 'TV', 'Music'])

    def test_move_on_a_shown_row_picks_it_up(self):
        self.assertEqual(choose(self.win, self.row('TV'), CARD.MOVE), 'enter_move_mode')

    def test_a_hidden_row_neither_moves_nor_opens(self):
        self.assertIsNone(choose(self.win, self.row('Music'), CARD.MOVE))
        self.assertIsNone(choose(self.win, self.row('Music'), CARD.OPEN))

    def test_open_closes_on_its_library(self):
        self.assertEqual(choose(self.win, self.row('TV'), CARD.OPEN), 'close')
        self.assertIs(self.win._pickerOpen, SHOWS)

    def test_a_move_is_homes_order(self):
        tv = SimpleNamespace(dataSource=self.row('TV'))
        self.win._onLibraryPickerMove('confirm', tv, 1, 0)
        self.assertEqual([r[0] for r in libraryRows(self.win._libraryPickerOptions())], ['TV', 'Films', 'Music'])
        self.assertTrue(self.win._pickerChanged)
        self.win._closeLibraryPicker()
        self.assertEqual(self.win.librarySettings['order'], ['2', '1'])
        self.win.saveLibrarySettings.assert_called_once_with()

    def test_a_cancelled_move_changes_nothing(self):
        tv = SimpleNamespace(dataSource=self.row('TV'))
        self.win._onLibraryPickerMove('cancel', tv, 1, 1)
        self.assertFalse(self.win._pickerChanged)

    def test_reset_order(self):
        win = window([SHOWS, FILMS], settings={'order': ['2', '1']})
        win._openLibraryPicker()
        reset = win._libraryPickerOptions()[-1]
        result = win._onLibraryPickerChoice(Rows(), SimpleNamespace(dataSource=dict(reset, column=CARD.OPEN)))
        self.assertNotIn('order', win.librarySettings)
        self.assertEqual([r[0] for r in libraryRows(result[1])], ['Films', 'TV'])

    def test_a_pin_with_an_order_keeps_home_in_the_pickers_order(self):
        win = window([SHOWS, FILMS], hidden=[MUSIC], settings={'order': ['2', '1']})
        win._openLibraryPicker()
        music = next(o for o in win._libraryPickerOptions() if o and o.get('display') == 'Music')
        choose(win, music, CARD.PIN)
        win._closeLibraryPicker()
        self.assertEqual(win.librarySettings['order'], ['2', '1', '3'])


class LibraryPickerOpenTest(KodiTestCase):
    def test_library_picker_constructs_with_the_move_column(self):
        with mock.patch.object(CARD, 'setProperty'):
            dialog = CARD(CARD.xmlFile, CARD.path, CARD.theme, CARD.res, options=[{'display': 'Movies'}])
        self.assertEqual(dialog.columns, (CARD.OPEN, CARD.PIN, CARD.MOVE))

    def test_closing_unchanged_shows_nothing_new(self):
        win = window([FILMS])
        with mock.patch.object(dropdown, 'showDropdown') as shown:
            self.assertIsNone(win.showLibraryPicker())
        kwargs = shown.call_args[1]
        self.assertIs(kwargs['dialog_class'], CARD)
        self.assertEqual(kwargs['header'], T(33722, 'Libraries'))
        win.saveLibrarySettings.assert_not_called()

    def test_a_change_refreshes_home(self):
        win = window([FILMS, SHOWS])

        def unpin(options, **kwargs):
            tv = next(o for o in options if o and o.get('display') == 'TV')
            kwargs['options_callback'](Rows(), SimpleNamespace(dataSource=dict(tv, column=CARD.PIN)))

        with mock.patch.object(dropdown, 'showDropdown', side_effect=unpin):
            self.assertIs(win.showLibraryPicker(), home.home_section)
        win.saveLibrarySettings.assert_called_once_with()

    def test_an_opened_library_is_what_home_shows(self):
        win = window([FILMS, SHOWS])

        def open_(options, **kwargs):
            tv = next(o for o in options if o and o.get('display') == 'TV')
            kwargs['options_callback'](Rows(), SimpleNamespace(dataSource=dict(tv, column=CARD.OPEN)))

        with mock.patch.object(dropdown, 'showDropdown', side_effect=open_):
            self.assertIs(win.showLibraryPicker(), SHOWS)

    def test_settings_emptied_are_saved_too(self):
        """Reset order with nothing else set left {}: PM4K saved nothing, so the order came back next start."""
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.librarySettings = {}
        server = SimpleNamespace(uuid='0123456789abcdef')
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=server)), \
                mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(ID='7')), \
                mock.patch.object(home.util, 'setSetting') as saved:
            win.saveLibrarySettings()
        saved.assert_called_once_with('home.settings.89abcdef.7', '{}')


class SectionMenuTest(KodiTestCase):
    """A section's menu beside the sidebar (dialog.SidebarMenuDialog) under the Modern (2027) theme; PM4K's dropdown otherwise."""

    def menu(self, win, item, picked=None):
        win.sectionList = Rows([item])
        win.sectionList.getSelectedItem = lambda: item
        win.hubControls = None
        shown = {}

        def show(heading, options, **kwargs):
            shown.update(heading=heading, options=options, **kwargs)
            return picked

        with mock.patch.object(dialog, 'showOptionsDialog', side_effect=show), \
                mock.patch.object(dropdown, 'showDropdown') as pm4k, \
                mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)), \
                mock.patch.object(home.util, 'getSetting', return_value=''):
            result = win.sectionMenu()
        return shown, pm4k, result

    def test_a_librarys_menu_beside_the_sidebar(self):
        films = library('1', 'Films')
        films.locations = []
        win = window([films])
        win.sectionPinnedTypes = lambda section: ()
        shown, pm4k, _ = self.menu(win, Item(dataSource=films, props={'item': '1'}))
        pm4k.assert_not_called()
        self.assertIs(shown['cls'], dialog.SidebarMenuDialog)
        self.assertTrue(shown['beside_sidebar'])
        by_label = {o[1]: (o[3] if len(o) > 3 else {}) for o in shown['options'] if o[0] is not dialog.GROUP}
        self.assertEqual(by_label[T(33034, 'Library settings')].get('more'), '1')
        self.assertEqual(by_label[T(34080, 'Manage Hubs')].get('more'), '1')
        self.assertEqual(by_label[T(35451, 'Pin collections bar')].get('toggle'), '1')
        self.assertEqual(by_label[T(35451, 'Pin collections bar')].get('checked'), '')
        self.assertEqual(by_label[T(35450, 'Show in sidebar')].get('toggle'), '1')
        self.assertEqual(by_label[T(35450, 'Show in sidebar')].get('checked'), '1')
        # Move is the picker's: PM4K's Left/Right mover was made for its horizontal bar
        self.assertNotIn(T(33039, 'Move'), by_label)
        # no heading row first or last, none twice in a row
        kinds = [o[0] is dialog.GROUP for o in shown['options']]
        self.assertFalse(kinds[0] or kinds[-1])
        self.assertNotIn((True, True), list(zip(kinds, kinds[1:])))

    def test_pin_collections_toggle_flips_both_ways(self):
        films = library('1', 'Films')
        films.locations = []
        for initially_pinned in (False, True):
            with self.subTest(initially_pinned=initially_pinned):
                win = window([films])
                pinned = ('collection',) if initially_pinned else ()
                win.sectionPinnedTypes = lambda section, pinned=pinned: pinned
                win.setSectionPinned = mock.Mock()
                item = Item(dataSource=films, props={'item': '1'})
                win.sectionList = Rows([item])
                win.sectionList.getSelectedItem = lambda item=item: item
                win.hubControls = None
                captured = {}

                def pick_pin(heading, options, captured=captured, **kw):
                    captured['options'] = options
                    return next(o[0] for o in options if o[1] == T(35451, 'Pin collections bar'))

                with mock.patch.object(dialog, 'showOptionsDialog', side_effect=pick_pin), \
                        mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)), \
                        mock.patch.object(home.util, 'getSetting', return_value=''):
                    result = win.sectionMenu()
                row = next(o for o in captured['options'] if o[1] == T(35451, 'Pin collections bar'))
                self.assertEqual(row[3].get('toggle'), '1')
                self.assertEqual(row[3].get('checked'), '1' if initially_pinned else '')
                win.setSectionPinned.assert_called_once_with(films, 'collection', not initially_pinned)
                self.assertIs(result, films)

    def test_show_in_sidebar_toggle_hides_library(self):
        films = library('1', 'Films')
        films.locations = []
        win = window([films])
        win.sectionPinnedTypes = lambda section: ()
        home_item = Item(dataSource=home.home_section, props={'item': '1'})
        films_item = Item(dataSource=films, props={'item': '1'})
        win.sectionList = Rows([home_item, films_item])
        win.sectionList.getSelectedItem = lambda: films_item
        win.sectionList.prev = lambda: 0
        win.hubControls = None

        def pick_show(heading, options, **kw):
            return next(o[0] for o in options if o[1] == T(35450, 'Show in sidebar'))

        with mock.patch.object(dialog, 'showOptionsDialog', side_effect=pick_show), \
                mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)), \
                mock.patch.object(home.util, 'getSetting', return_value=''):
            result = win.sectionMenu()
        self.assertFalse(win.librarySettings['1']['show'])
        win.saveLibrarySettings.assert_called_once_with()
        self.assertIs(result, home.home_section)

    def test_homes_menu_has_libraries_not_show_library(self):
        win = window([FILMS], hidden=[MUSIC], settings={'order': ['1']})
        with mock.patch.object(home.plexapp, 'SERVERMANAGER',
                               SimpleNamespace(selectedServer=SimpleNamespace(library=SimpleNamespace(
                                   sections=lambda: [FILMS, MUSIC])))):
            shown, pm4k, _ = self.menu(win, Item(dataSource=home.home_section, props={'item': '1'}))
        labels = [o[1] for o in shown['options'] if o[0] is not dialog.GROUP]
        self.assertEqual(labels[0], T(33034, 'Library settings'))
        self.assertNotIn(T(33029, 'Show library: {}').format('Music'), labels)
        self.assertNotIn(T(33040, 'Reset library order'), labels)

    def test_libraries_opens_the_picker(self):
        films = library('1', 'Films')
        films.locations = []
        win = window([films])
        win.sectionPinnedTypes = lambda section: ()
        win.showLibraryPicker = mock.Mock(return_value=films)
        item = Item(dataSource=films, props={'item': '1'})
        with mock.patch.object(dialog, 'showOptionsDialog') as show:
            show.side_effect = lambda heading, options, **kw: next(o[0] for o in options
                                                                   if o[1] == T(33034, 'Library settings'))
            win.sectionList = Rows([item])
            win.sectionList.getSelectedItem = lambda: item
            win.hubControls = None
            with mock.patch.object(home.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)), \
                    mock.patch.object(home.util, 'getSetting', return_value=''):
                self.assertIs(win.sectionMenu(), films)

    def test_pm4k_keeps_its_dropdown(self):
        films = library('1', 'Films')
        films.locations = []
        win = window([films], rail=False)
        win.sectionPinnedTypes = lambda section: ()
        shown, pm4k, _ = self.menu(win, Item(dataSource=films, props={'item': '1'}))
        self.assertEqual(shown, {})
        labels = [o['display'] for o in pm4k.call_args[0][0] if o]
        self.assertIn(T(33039, 'Move'), labels)
        self.assertNotIn(T(33722, 'Libraries'), labels)


class ManageHubsCardsTest(KodiTestCase):
    """Manage Hubs under the Modern (2027) theme: a card list, its tile showing or hiding a row, Move placing a shown one."""

    def window(self, rail=True):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = rail
        win._hubCards = rail
        win.hubSettings = {'1': {'custom': True, 'hubs': [{'catalog_id': '1:movie.recent', 'order': 0}]}}
        win.availableHubs = {
            '1:movie.recent': {'title': 'Recently Added', 'identifier': 'movie.recent', 'source_section_key': '1',
                               'source_section_title': 'Films'},
            '1:movie.genre': {'title': 'Genres', 'identifier': 'movie.genre', 'source_section_key': '1',
                              'source_section_title': 'Films'},
        }
        win.sectionHubs = {}
        win.saveHubSettings = mock.Mock()
        win._managingHubsForSection = '1'
        win._managingHubsForSectionTitle = 'Films'
        win.lastSection = SimpleNamespace(key='1')
        return win

    def rows(self, win):
        return [o for o in win._buildHubSettingsOptions('1', 'Films') if o and o.get('key') == 'toggle_hub']

    def test_card_rows(self):
        shown, hidden = self.rows(self.window())
        self.assertEqual((shown['indicator'], shown['indicator_dim'], shown['properties']),
                         (home.HomeWindow.HUB_SHOWN, False,
                          {'buttons': '1', 'toggle': '1', 'checked': '1', 'nomove': ''}))
        self.assertEqual((hidden['indicator'], hidden['indicator_dim'], hidden['properties']),
                         (home.HomeWindow.HUB_HIDDEN, True,
                          {'buttons': '1', 'toggle': '1', 'checked': '', 'nomove': '1'}))
        self.assertFalse(shown.get('has_submenu'))

    def test_a_refresh_moves_the_sliders_too(self):
        win = self.window()
        rows = []
        for row in self.rows(win):
            mli = mock.Mock(dataSource=dict(row))
            mli.props = dict(row['properties'])
            mli.setProperty.side_effect = mli.props.__setitem__
            rows.append(mli)
        win.hubSettings['1']['hubs'] = [{'catalog_id': '1:movie.genre', 'order': 0}]
        win._refreshHubSettingsDialog(rows, '1')
        self.assertEqual([(m.props['checked'], m.props['nomove']) for m in rows], [('', '1'), ('1', '')])

    def test_pm4ks_rows_unchanged(self):
        shown, hidden = self.rows(self.window(rail=False))
        self.assertEqual(shown['indicator'], 'script.plex/indicators/circle-19.png')
        self.assertTrue(shown['has_submenu'])
        self.assertNotIn('properties', shown)

    def pick(self, win, row, column):
        return win.onHubSettingToggle(Rows(), SimpleNamespace(dataSource=dict(row, column=column)))

    def test_the_tile_hides_a_shown_row(self):
        win = self.window()
        result = self.pick(win, self.rows(win)[0], CARD.PIN)
        self.assertEqual(win.hubSettings['1']['hubs'], [])
        self.assertEqual(result[0], 'rebuild')

    def test_the_tile_shows_a_hidden_row(self):
        win = self.window()
        self.pick(win, self.rows(win)[1], CARD.PIN)
        self.assertEqual([h['catalog_id'] for h in win.hubSettings['1']['hubs']], ['1:movie.recent', '1:movie.genre'])

    def test_move_picks_up_a_shown_row_only(self):
        win = self.window()
        self.assertEqual(self.pick(win, self.rows(win)[0], CARD.MOVE), 'enter_move_mode')
        self.assertIsNone(self.pick(win, self.rows(win)[1], CARD.MOVE))

    def test_opened_as_a_card_list(self):
        win = self.window()
        win._discoverHubsSync = mock.Mock()
        win.hubControls = None
        with mock.patch.object(dropdown, 'showDropdown') as shown:
            win.showHubSettingsDialog(SimpleNamespace(key='1', title='Films'))
        kwargs = shown.call_args[1]
        self.assertIs(kwargs['dialog_class'], CARD)
        self.assertEqual(kwargs['columns'], (CARD.PIN, CARD.MOVE))
        self.assertIsNone(kwargs.get('suboption_callback'))


class CardListModernChromeTest(KodiTestCase):
    def test_modern2027_card_list_template_uses_translucent_chrome_and_toggles(self):
        import os
        import xml.etree.ElementTree as ET

        target = self.mktemp()
        make_engine(target).apply('modern-2027', lambda *args: None)
        xml_path = os.path.join(target, 'script-plex-card_list.xml')
        with open(xml_path, 'r', encoding='utf-8') as fp:
            text = fp.read()
        root = ET.fromstring(text)

        # No 4D000000 full-screen dim and no boxy 99111111 unfocused cards
        self.assertNotIn('4D000000', text)
        self.assertNotIn('99111111', text)

        backdrop = root.find(".//control[@id='111']")
        border = root.find(".//control[@id='112']")
        self.assertIsNotNone(backdrop)
        self.assertIsNotNone(border)
        self.assertEqual(backdrop.findtext('texture'), 'script.plex/menu/panel-fill-15.png')
        self.assertEqual(backdrop.findtext('colordiffuse'), '$INFO[Window(10000).Property(script.plex.menu.surface)]')
        self.assertEqual(border.findtext('texture'), 'script.plex/menu/panel-border-15.png')
        self.assertEqual(border.findtext('colordiffuse'), '$INFO[Window(10000).Property(script.plex.menu.border)]')

        # Toggle slider, pin icon fallback, focused row pill, move arrows, and column focus preserved
        for expected in (
            'script.plex/menu/row-focus-10.png',
            'script.plex/menu/row-border-10.png',
            'script.plex/menu/toggle-track.png',
            'script.plex/menu/toggle-track-border.png',
            'script.plex/menu/toggle-knob.png',
            '$INFO[Window(10000).Property(script.plex.menu.focus)]',
            '$INFO[Window(10000).Property(script.plex.menu.focus_border)]',
            '$INFO[Window(10000).Property(script.plex.menu.accent)]',
            '$INFO[Window(10000).Property(script.plex.menu.accent_focus)]',
            '!String.IsEmpty(ListItem.Property(toggle))',
            'String.IsEmpty(ListItem.Property(toggle))',
            '$INFO[ListItem.Thumb]',
            'script.plex/indicators/move.png',
            'Window.Property(picker.column)',
        ):
            self.assertIn(expected, text)

        # Base legacy template stays untouched for PM4K themes
        legacy = self.mktemp()
        make_engine(legacy).apply('modern', lambda *args: None)
        with open(os.path.join(legacy, 'script-plex-card_list.xml'), 'r', encoding='utf-8') as fp:
            legacy_text = fp.read()
        self.assertIn('4D000000', legacy_text)
        self.assertIn('F2111111', legacy_text)

    def test_card_list_on_first_init_applies_menu_palette_and_resizes_border(self):
        from lib import menu_colors, util
        from lib.windows import kodigui

        dlg = CARD.__new__(CARD)
        dlg.columns = (CARD.PIN, CARD.MOVE)
        dlg.props = {}
        dlg.setProperty = lambda k, v: dlg.props.__setitem__(k, v)
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())

        with mock.patch.object(dropdown.DropdownHeaderDialog, 'onFirstInit'), \
                mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.onFirstInit()

        for key in menu_colors.KEYS:
            self.assertIn(key, dlg.props)
        expected_h = util.vscalei(CARD.FRAME_HEIGHT)
        controls[111].setHeight.assert_called_once_with(expected_h)
        controls[112].setHeight.assert_called_once_with(expected_h)
        controls[110].setHeight.assert_called_once_with(expected_h + util.vscalei(80))

        # Legacy PM4K themes never probe control 112 (avoids Kodi log warnings)
        legacy_dlg = CARD.__new__(CARD)
        legacy_dlg.columns = (CARD.PIN, CARD.MOVE)
        legacy_dlg.props = {}
        legacy_dlg.setProperty = lambda k, v: legacy_dlg.props.__setitem__(k, v)
        legacy_controls = {}
        legacy_dlg.getControl = lambda cid: legacy_controls.setdefault(cid, mock.Mock())
        with mock.patch.object(dropdown.DropdownHeaderDialog, 'onFirstInit'), \
                mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            legacy_dlg.onFirstInit()
        self.assertNotIn(112, legacy_controls)
