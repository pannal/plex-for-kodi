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

from .base import KodiTestCase  # noqa: E402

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
        labels = [o[1] for o in shown['options'] if o[0] is not dialog.GROUP]
        self.assertIn(T(33034, 'Library settings'), labels)
        self.assertIn(T(33028, 'Hide library'), labels)
        # Move is the picker's: PM4K's Left/Right mover was made for its horizontal bar
        self.assertNotIn(T(33039, 'Move'), labels)
        # no heading row first or last, none twice in a row
        kinds = [o[0] is dialog.GROUP for o in shown['options']]
        self.assertFalse(kinds[0] or kinds[-1])
        self.assertNotIn((True, True), list(zip(kinds, kinds[1:])))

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
                         (home.HomeWindow.HUB_SHOWN, False, {'buttons': '1', 'nomove': ''}))
        self.assertEqual((hidden['indicator'], hidden['indicator_dim'], hidden['properties']),
                         (home.HomeWindow.HUB_HIDDEN, True, {'buttons': '1', 'nomove': '1'}))
        self.assertFalse(shown.get('has_submenu'))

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
