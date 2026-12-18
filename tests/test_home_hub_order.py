"""
Which rows Home and each library show, and in what order (lib/windows/home.py, Manage Hubs): saved per server and
user, Home's under "__home__"; with no custom setup every row the server lists shows in its order, a custom one shows
its rows first in the order set; Continue Watching's two modes map onto each other; a row is moved, hidden, or the
section reset; a first change starts the custom setup from the rows on screen. Also which tile shape a row gets.
"""

import json
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402

SETTING = 'hub.settings.0123abcd.1'


class Hub:
    def __init__(self, identifier, title='', items=(), kind=None, shape=None):
        self.hubIdentifier = identifier
        self.title = title
        self.items = [SimpleNamespace(type=item) for item in items]
        if kind:
            self.type = kind
        if shape:
            self.cardShape = shape  # a Jellyfin or Silo row's own shape (lib/row_style.py)

    def getCleanHubIdentifier(self, is_home=False):
        return self.hubIdentifier

    def __repr__(self):
        return self.hubIdentifier


def custom(*catalog_ids):
    return {'custom': True, 'hubs': [{'catalog_id': c, 'order': i} for i, c in enumerate(catalog_ids)]}


class OrderTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        for target, name, value in (
            (plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=SimpleNamespace(uuid='server-uuid-0123abcd'))),
            (plexapp, 'ACCOUNT', SimpleNamespace(ID='1')),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win.hubSettings, win.sectionHubs, win.availableHubs = {}, {}, {}
        win.allSections = {'3': SimpleNamespace(title='Films', type='movie')}
        win._hubCards = False

    def saved(self):
        return json.loads(util.getSetting(SETTING, '') or '{}')

    def order(self, key):
        return [h['catalog_id'] for h in self.win.hubSettings[key]['hubs']]


class SavedTest(OrderTestCase):
    def test_saved_per_server_and_user_homes_under_its_own_key(self):
        self.win.hubSettings = {None: custom('home.continue'), '3': custom('3:movie.recentlyadded')}

        self.win.saveHubSettings()
        self.win.hubSettings = None
        self.win.loadHubSettings()

        self.assertEqual(set(self.saved()), {'__home__', '3'})
        self.assertEqual(self.win.hubSettings, {None: custom('home.continue'), '3': custom('3:movie.recentlyadded')})

    def test_an_old_version_key_or_nothing_saved(self):
        for stored, expected in (
            (json.dumps({'_version': 2, '__home__': custom('home.ondeck')}), {None: custom('home.ondeck')}),
            ('', {}),
            ('not json', {}),
        ):
            with self.subTest(stored=stored):
                util.setSetting(SETTING, stored)

                self.win.loadHubSettings()

                self.assertEqual(self.win.hubSettings, expected)


class ShownTest(OrderTestCase):
    def test_without_a_custom_setup_every_row_shows(self):
        self.assertEqual(
            (self.win.isHubHidden('movie.recentlyadded', '3'), self.win.getEnabledHubsForSection('3')), (False, None)
        )

    def test_a_custom_setup_shows_only_its_rows(self):
        self.win.hubSettings = {'3': custom('3:movie.recentlyadded'), None: custom('home.continue')}

        self.assertEqual(
            [
                self.win.isHubHidden('movie.recentlyadded', 3),
                self.win.isHubHidden('movie.inprogress', 3),
                self.win.isHubHidden('home.continue'),
                self.win.isHubHidden('movie.recentlyadded', 7),
            ],
            [False, True, False, False],
        )

    def test_continue_watchings_two_modes_map_onto_each_other(self):
        cases = [
            (True, custom('home.ondeck'), 'continueWatching', False),
            (True, custom('home.music.recent'), 'continueWatching', True),
            (False, custom('continueWatching'), 'home.continue', False),
            (False, custom('continueWatching'), 'home.ondeck', False),
        ]
        for combined, setup, row, hidden in cases:
            with self.subTest(combined=combined, row=row):
                util.setSetting('hubs_use_new_continue_watching', combined)
                self.win.hubSettings = {None: setup}

                self.assertEqual(self.win.isHubHidden(row), hidden)


class SortTest(OrderTestCase):
    def test_the_set_order_first_then_the_servers(self):
        hubs = [Hub('movie.inprogress'), Hub('movie.recentlyadded'), Hub('movie.genre'), Hub('movie.toprated')]
        self.win.hubSettings = {'3': custom('3:movie.toprated', '3:movie.recentlyadded')}

        ordered = self.win.sortHubsByUserOrder(hubs, section_key=3)

        self.assertEqual(
            [h.hubIdentifier for h in ordered],
            ['movie.toprated', 'movie.recentlyadded', 'movie.inprogress', 'movie.genre'],
        )

    def test_continue_watching_keeps_its_place_across_modes(self):
        hubs = [Hub('home.music.recent'), Hub('home.ondeck'), Hub('home.continue')]
        self.win.hubSettings = {None: custom('home.music.recent', 'continueWatching')}
        util.setSetting('hubs_use_new_continue_watching', False)

        ordered = self.win.sortHubsByUserOrder(hubs, is_home=True)

        self.assertEqual([h.hubIdentifier for h in ordered], ['home.music.recent', 'home.continue', 'home.ondeck'])

    def test_without_a_custom_setup_the_servers_order(self):
        hubs = [Hub('b'), Hub('a')]

        self.assertEqual(self.win.sortHubsByUserOrder(hubs, section_key=3), hubs)


class ChangeTest(OrderTestCase):
    def setUp(self):
        super().setUp()
        self.win.sectionHubs = {
            '3': [
                Hub('movie.inprogress', 'Continue Watching', ('movie',)),
                Hub('movie.genre', 'Genres'),
                Hub('episode.recent', '', ('episode',)),
            ],
        }

    def test_a_first_change_starts_from_the_rows_on_screen(self):
        self.assertTrue(self.win._ensureCustomConfigExists('3'))
        again = self.win._ensureCustomConfigExists('3')

        self.assertEqual((again, self.order('3')), (False, ['3:movie.inprogress', '3:movie.genre', '3:episode.recent']))
        self.assertEqual(
            [(h['title'], h['source_section_title'], h['native_display']) for h in self.win.availableHubs.values()],
            [
                ('Continue Watching', 'Films', 'poster'),
                ('Genres', 'Films', 'poster'),
                ('episode.recent', 'Films', 'ar16x9'),
            ],
        )
        self.assertEqual(self.saved()['3']['custom'], True)
        self.assertTrue(self.win._hubsSettingsChanged)

    def test_moving_up_and_down(self):
        self.win._ensureCustomConfigExists('3')

        self.win._moveHubInOrder('3:movie.genre', '3', -1)
        moved_up = self.order('3')
        self.win._moveHubInOrder('3:movie.genre', '3', -1)
        self.win._moveHubInOrder('3:episode.recent', '3', 1)

        self.assertEqual(moved_up, ['3:movie.genre', '3:movie.inprogress', '3:episode.recent'])
        self.assertEqual(self.order('3'), moved_up)
        self.assertEqual([h['order'] for h in self.win.hubSettings['3']['hubs']], [0, 1, 2])
        self.assertEqual(self.saved()['3']['hubs'][0]['catalog_id'], '3:movie.genre')

    def test_which_way_a_row_can_move(self):
        before = self.win._canMoveHub('3:movie.genre', '3')
        self.win._ensureCustomConfigExists('3')

        self.assertEqual(
            [before]
            + [self.win._canMoveHub(c, '3') for c in ('3:movie.inprogress', '3:movie.genre', '3:episode.recent', 'x')],
            [(True, True), (False, True), (True, True), (True, False), (False, False)],
        )

    def test_moving_to_a_place(self):
        self.win._ensureCustomConfigExists('3')

        self.win._moveHubToPosition('3:movie.inprogress', '3', 0, 2, None)
        # from or to past the end: nothing moves
        self.win._moveHubToPosition('3:movie.inprogress', '3', 0, 9, None)
        self.win._moveHubToPosition('3:movie.inprogress', '3', 3, 0, None)

        self.assertEqual(self.order('3'), ['3:movie.genre', '3:episode.recent', '3:movie.inprogress'])

    def test_hiding_a_row(self):
        self.win._ensureCustomConfigExists('3')

        self.win._disableHub('3:movie.genre', '3')

        self.assertEqual(self.order('3'), ['3:movie.inprogress', '3:episode.recent'])
        self.assertEqual([h['order'] for h in self.saved()['3']['hubs']], [0, 1])
        self.assertTrue(self.win.isHubHidden('movie.genre', '3'))

    def test_resetting_a_section(self):
        self.win._ensureCustomConfigExists('3')

        self.win.resetSectionHubs('3')

        self.assertEqual((self.win.hubSettings, self.saved()), ({}, {}))


class MoveModeTest(OrderTestCase):
    """Manage Hubs' Move: each step reorders, OK saves, Back puts the saved order back."""

    def setUp(self):
        super().setUp()
        self.win.hubSettings = {'3': custom('3:a', '3:b', '3:c')}
        self.win.availableHubs = {
            c: {'title': c[2:].upper(), 'source_section_title': 'Films', 'source_section_key': '3', 'identifier': c[2:]}
            for c in ('3:a', '3:b', '3:c', '3:d')
        }
        self.options = [
            kodigui.ManagedListItem(c, data_source={'key': 'toggle_hub', 'catalog_id': c, 'hub_info': info})
            for c, info in self.win.availableHubs.items()
        ]
        self.win.saveHubSettings()
        self.win._movingHubSectionKey, self.win._movingHubCatalogId = '3', '3:a'
        self.win._movingHubOptionsList = self.options

    def test_steps_then_ok_saves_and_numbers_the_rows(self):
        self.win._onHubMoveCallback('move', None, 0, 1)
        self.win._onHubMoveCallback('move', None, 1, 2)
        self.win._onHubMoveCallback('confirm', None, 2, 2)

        self.assertEqual([h['catalog_id'] for h in self.saved()['3']['hubs']], ['3:b', '3:c', '3:a'])
        self.assertEqual(
            [mli.getLabel() for mli in self.options], ['3. A [Films]', '1. B [Films]', '2. C [Films]', 'D [Films]']
        )
        self.assertEqual(
            [mli.getProperty('indicator') for mli in self.options],
            ['script.plex/indicators/circle-19.png'] * 3 + [''],
        )
        self.assertIsNone(self.win._movingHubCatalogId)

    def test_back_puts_the_saved_order_back(self):
        self.win._onHubMoveCallback('move', None, 0, 2)

        self.win._onHubMoveCallback('cancel', None, 2, 0)

        self.assertEqual(self.order('3'), ['3:a', '3:b', '3:c'])
        self.assertEqual(self.options[0].getLabel(), '1. A [Films]')

    def test_moving_then_confirm_clears_just_entered_flag_and_persists_with_stale_or_unloaded_section(self):
        # 1. DropdownDialog: pressing Down clears _justEnteredMoveMode so the very next SELECT confirms
        from lib.windows import dropdown
        from kodi_six import xbmcgui

        dlg = dropdown.DropdownDialog.__new__(dropdown.DropdownDialog)
        dlg.options = [{'catalog_id': '3:a'}, {'catalog_id': '3:b'}, {'catalog_id': '3:c'}]
        dlg.optionsList = mock.Mock()
        items = [kodigui.ManagedListItem(c, data_source={'catalog_id': c}) for c in ('3:a', '3:b', '3:c')]
        dlg.optionsList.items = items
        dlg.optionsList.size.return_value = 3
        dlg.optionsList.getManagedItemPosition.side_effect = lambda m: items.index(m)
        dlg.optionsList.moveItem.side_effect = lambda m, dst: items.insert(dst, items.pop(items.index(m)))
        dlg.optionsList.selectItem = mock.Mock()
        dlg.getFocusId = lambda: dlg.OPTIONS_LIST_ID
        dlg.setProperty = mock.Mock()
        dlg.moveUpperBound = 3
        dlg.movingItem = None
        dlg.initialMovingPos = None
        dlg._justEnteredMoveMode = False
        events = []
        dlg.moveModeCallback = lambda *a: events.append(a)

        dlg.enterMoveMode(items[0], skip_first_select=True)
        # User moves down without a duplicate ACTION_SELECT_ITEM having fired after onClick
        dlg.onAction(xbmcgui.ACTION_MOVE_DOWN)
        # First SELECT after moving MUST confirm (not be swallowed by _justEnteredMoveMode!)
        dlg.onAction(xbmcgui.ACTION_SELECT_ITEM)
        self.assertIsNone(dlg.movingItem)
        self.assertEqual([e[0] for e in events], ['move', 'confirm'])

        # 2. _ensureCustomConfigExists on an unloaded library section must not create an empty hubs list
        self.win.hubSettings = {}
        self.win.sectionHubs = {}
        created = self.win._ensureCustomConfigExists('3', optionsList=self.options[:3])
        self.assertTrue(created)
        self.assertEqual([h['catalog_id'] for h in self.win.hubSettings['3']['hubs']], ['3:a', '3:b', '3:c'])

        # 3. _moveHubToPosition with a stale non-displayed hub in config still reorders visible hubs accurately
        self.win.hubSettings['3'] = custom('3:stale', '3:a', '3:b', '3:c')
        reordered_list = [self.options[1], self.options[0], self.options[2], self.options[3]]
        for idx, mli in enumerate(reordered_list):
            mli.dataSource['enabled'] = idx < 3
        self.win._moveHubToPosition('3:a', '3', 0, 1, reordered_list)
        self.assertEqual([h['catalog_id'] for h in self.win.hubSettings['3']['hubs'][:3]], ['3:b', '3:a', '3:c'])

    def test_silo_and_jellyfin_home_continue_watching_not_replaced_with_plex_split_hubs(self):
        # When continueWatching is in availableHubs (Silo / Jellyfin), opening Manage Hubs with
        # hubs_use_new_continue_watching=False must NOT replace it with ghost home.continue / home.ondeck entries.
        self.win.hubSettings = {None: custom('continueWatching', 'silo.4.next_up', 'silo.7.recent')}
        self.win.availableHubs = {
            'continueWatching': {'title': 'Continue Watching', 'identifier': 'continueWatching',
                                 'source_section_key': None, 'source_section_title': 'Home'},
            'silo.4.next_up': {'title': 'Next Up', 'identifier': 'silo.4.next_up',
                               'source_section_key': None, 'source_section_title': 'Home'},
            'silo.7.recent': {'title': 'Recently Added', 'identifier': 'silo.7.recent',
                              'source_section_key': None, 'source_section_title': 'Home'},
        }
        self.win.sectionHubs = {}
        self.win.hasRail = True
        self.win.lastSection = None
        section = SimpleNamespace(key=None, title='Home')
        with (
            mock.patch.object(home.HomeWindow, 'carriedProps', new_callable=mock.PropertyMock, return_value={}),
            mock.patch.object(home.util, 'getSetting', return_value=False),
            mock.patch.object(home.dropdown, 'showDropdown', return_value=None),
        ):
            self.win.showHubSettingsDialog(section)
        self.assertEqual(
            [h['catalog_id'] for h in self.win.hubSettings[None]['hubs']],
            ['continueWatching', 'silo.4.next_up', 'silo.7.recent'],
        )


class DefaultShownTest(OrderTestCase):
    def test_without_a_custom_setup_a_sections_own_rows_are_on(self):
        rows = {
            None: {'source_section_key': None, 'title': 'Continue Watching', 'source_section_title': 'Home'},
            '3': {'source_section_key': '3', 'title': 'Recently Added', 'source_section_title': 'Films'},
        }
        options = [
            kodigui.ManagedListItem('', data_source={'key': 'toggle_hub', 'catalog_id': str(k), 'hub_info': v})
            for k, v in rows.items()
        ]
        self.win._hubCards = True

        self.win._refreshHubSettingsDialog(options, '3')

        self.assertEqual(
            [(mli.dataSource['enabled'], mli.getProperty('indicator'), mli.getProperty('nomove')) for mli in options],
            [(False, self.win.HUB_HIDDEN, '1'), (True, self.win.HUB_SHOWN, '')],
        )


class TileShapeTest(OrderTestCase):
    def test_a_rows_shape(self):
        cases = [
            ('continueWatching', Hub('continueWatching', items=('episode',)), 'poster'),
            ('home.continue', Hub('home.continue'), 'ar16x9'),
            ('music.recent', Hub('music.recent'), 'square'),
            ('recentlyAddedAlbums', Hub('x'), 'square'),
            ('newest.clips', Hub('x'), 'ar16x9'),
            ('custom.row', Hub('x', kind='photo'), 'square'),
            ('custom.row', Hub('x', items=('episode',)), 'ar16x9'),
            ('custom.row', Hub('x', items=('movie',)), 'poster'),
            (None, None, 'poster'),
        ]
        for identifier, hub, shape in cases:
            with self.subTest(identifier=identifier):
                self.assertEqual(self.win.getHubDisplayType(hub, identifier), shape)

    def test_how_a_row_is_drawn(self):
        cases = [
            ('home.trending-for-you', Hub('x'), dict(with_progress=False, ar16x9=False)),
            ('tv.ondeck', Hub('x', items=('episode',)), dict(with_progress=True, ar16x9=False)),
            ('playlists.video', Hub('x'), dict(ar16x9=True, with_art=True)),
            ('hub.video.recent', Hub('x'), dict(ar16x9=True, with_art=True)),
            ('tv.recentlyadded', Hub('x', items=('episode',)), dict(ar16x9=False)),
            ('custom.row', Hub('x', items=('clip',)), dict(ar16x9=True, with_art=True)),
        ]
        for identifier, hub, expected in cases:
            with self.subTest(identifier=identifier):
                flags = self.win.getHubRenderFlags(hub, identifier)
                self.assertEqual({key: flags[key] for key in expected}, expected)

    def test_inferred_from_the_first_item(self):
        self.assertEqual(
            [home.HomeWindow.inferDisplayType(Hub('x', items=kinds)) for kinds in ((), ('track',), ('season',))],
            ['poster', 'square', 'poster'],
        )


class RowStyleTest(OrderTestCase):
    """Jellyfin's and Silo's rows by the Row style setting: the server's own look by default, Plex's when chosen."""

    # (identifier, row) as jellynet and silonet send them: each names the shape the server's own app gives it
    CONTINUE = ('continueWatching', Hub('continueWatching', items=('episode',), kind='episode', shape='ar16x9'))
    NEXT_UP = ('jellyfin.home.nextup', Hub('jellyfin.home.nextup', items=('episode',), kind='episode', shape='ar16x9'))
    LATEST = (
        'silo.2.recently_added',
        Hub('silo.2.recently_added', items=('episode', 'show'), kind='mixed', shape='poster'),
    )
    MIXED = ('jellyfin.home.9.latest', Hub('jellyfin.home.9.latest', items=('movie',), kind='movie', shape='ar16x9'))
    ALBUMS = ('jellyfin.5.latest', Hub('jellyfin.5.latest', items=('album',), kind='album', shape='square'))

    def shapes(self, *rows):
        return [self.win.getHubDisplayType(hub, identifier) for identifier, hub in rows]

    def wide(self, *rows):
        return [
            (flags['ar16x9'], flags['with_art'])
            for flags in (self.win.getHubRenderFlags(hub, identifier) for identifier, hub in rows)
        ]

    def test_the_servers_own_look_by_default(self):
        rows = (self.CONTINUE, self.NEXT_UP, self.LATEST, self.MIXED, self.ALBUMS)

        self.assertEqual(self.shapes(*rows), ['ar16x9', 'ar16x9', 'poster', 'ar16x9', 'square'])
        self.assertEqual(self.wide(*rows), [(True, True), (True, True), (False, False), (True, True), (False, False)])

    def test_plexs_look_when_chosen(self):
        ENV.settings['row_style'] = 'plex'
        rows = (self.CONTINUE, self.NEXT_UP, self.LATEST, self.MIXED, self.ALBUMS)

        self.assertEqual(self.shapes(*rows), ['poster', 'poster', 'poster', 'poster', 'square'])
        self.assertEqual(self.wide(*rows), [(False, False)] * 5)

    def test_plex_rows_keep_their_shapes(self):
        rows = (
            ('continueWatching', Hub('continueWatching', items=('episode',))),
            ('home.continue', Hub('home.continue')),
        )
        for style in ('plex', 'server'):
            with self.subTest(style=style):
                ENV.settings['row_style'] = style
                self.assertEqual(self.shapes(*rows), ['poster', 'ar16x9'])
