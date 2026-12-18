"""
Drawing Home's rows (lib/windows/home.py, showHubs() and _showHub()): a section's rows fill the row slots in order - a
hidden row or one with nothing in it takes no slot - each slot named and given its tile shape, with an end tile that
loads the next page while the server has more; a section with nothing to show says so. Rows past their refresh
interval, deferred or for a pinned view are fetched in the background instead; a section whose fetch failed shows no
content. Fetched rows are sorted and drawn when their section is on screen; a reloaded or extended row is redrawn in
its slot, and the item that had focus is found again by its key, by its place, or by loading more of the row. Rows are
real ManagedControlLists over a stand-in for Kodi's list control.
"""

import time
from types import SimpleNamespace
from unittest import mock

from lib import backgroundthread, util
from lib.windows import home, kodigui

from . import home_fixture
from .home_fixture import FILMS, HOME, Hub, RowsTestCase, Value, film, rows


class DrawTest(RowsTestCase):
    def test_rows_fill_the_slots_in_order(self):
        recent = Hub('home.movies.recent', 'Recently Added', [film(1), film(2)])
        empty = Hub('home.television.recent', 'New Episodes')
        more = Hub('home.music.recent', 'New Music', [film(3)], more=True)
        self.win.sectionHubs[None] = rows(recent, empty, more)

        self.win.showHubs(HOME)

        p = self.win.props
        self.assertEqual([c.dataSource for c in self.win.hubControls], [recent, more, None])
        self.assertEqual((self.labels(0), self.labels(1)[:1], self.labels(2)), (['Film 1', 'Film 2'], ['Film 3'], []))
        self.assertEqual(self.win.hubControls[1][1].getProperty('is.end'), '1')
        self.assertEqual(
            [p['hub.400'], p['hub.401'], p['hub.display.400'], p['hub.display.401'], p['hub.display.402']],
            ['Recently Added', 'New Music', 'poster', 'square', ''],
        )
        self.assertEqual((p['no.content'], p['drawing'], self.win.lastHubs), ('', '', None))
        self.assertEqual(set(self.win.updateHubs), {'home.movies.recent', 'home.music.recent'})

    def test_a_hidden_row_gives_up_its_slot(self):
        recent = Hub('home.movies.recent', 'Recently Added', [film(1)])
        music = Hub('home.music.recent', 'New Music', [film(3)])
        self.win.sectionHubs[None] = rows(recent, music)
        self.win.hubSettings = {None: {'custom': True, 'hubs': [{'catalog_id': 'home.music.recent', 'order': 0}]}}

        self.win.showHubs(HOME)

        self.assertEqual([c.dataSource for c in self.win.hubControls], [music, None, None])

    def test_a_custom_setup_matching_none_of_the_rows_shows_none(self):
        self.win.sectionHubs[None] = rows(Hub('home.movies.recent', 'Recently Added', [film(1)]))
        self.win.hubSettings = {None: {'custom': True, 'hubs': [{'catalog_id': 'home.gone', 'order': 0}]}}

        self.win.showHubs(HOME)

        self.assertEqual(
            ([c.dataSource for c in self.win.hubControls], self.win.props['no.content']), ([None] * 3, '1')
        )

    def test_nothing_to_show_says_so(self):
        self.win.sectionHubs['3'] = rows(Hub('movie.recentlyadded', 'Recently Added'), identifier='3')

        self.win.showHubs(FILMS)

        self.assertEqual((self.win.props['no.content'], self.win.lastHubs), ('1', '3'))

    def test_a_random_row_is_marked_or_sorted(self):
        for linear, title, labels in (
            (False, 'Random Picks (Random)', ['Film 1']),
            (True, 'Random Picks', ['Film 9', 'Film 8']),
        ):
            with self.subTest(linear=linear):
                util.setSetting('hubs_linear', linear)
                picks = Hub('movie.random', 'Random Picks', [film(1)], random='1', key='/hubs/random')
                self.win.sectionHubs['3'] = rows(picks, identifier='3')

                self.win.showHubs(FILMS)

                self.assertEqual((self.win.props['hub.400'], self.labels(0)), (title, labels))


def image(name):
    return SimpleNamespace(asTranscodedImageURL=lambda w, h, **kwargs: 'image://' + name)


def episode(n, watched=False):
    """An episode whose own art is a still from it, as Jellyfin's and Silo's backdrops can be."""
    still = image('still-{0}'.format(n))
    return home_fixture.Item(
        type='episode',
        TYPE='episode',
        ratingKey=str(n),
        title='Episode {0}'.format(n),
        grandparentTitle='Andor',
        index=Value(str(n)),
        parentIndex=Value('1'),
        isWatched=watched,
        isPlayed=watched,
        art=still,
        defaultArt=still,
        thumb=still,
        grandparentArt=image('show-art'),
        defaultThumb=image('season-poster'),
        viewOffset=Value('0'),
        duration=Value('2700000'),
    )


class WideArtTest(RowsTestCase):
    def test_a_hidden_episodes_wide_tile_is_its_shows_art(self):
        # the default spoiler settings (settings.py): unwatched episodes, their images blurred; no genre exemptions.
        # The row's See more grid draws its tiles the same way (see_more.Ar16x9GridWindow).
        self.win.spoilerSetting, self.win.noImages, self.win.spoilersAllowedFor = (
            ['unwatched', 'blur_images', 'hide_summary'],
            True,
            (),
        )
        self.win.sectionHubs[None] = rows(Hub('home.videos.recent', 'New Episodes', [episode(1), episode(2, True)]))

        self.win.showHubs(HOME)

        self.assertEqual(
            (self.win.props['hub.display.400'], [mli.thumbnailImage for mli in self.win.hubControls[0]][:2]),
            ('ar16x9', ['image://show-art', 'image://still-2']),
        )


class FetchTest(RowsTestCase):
    def test_a_stale_section_is_fetched_again(self):
        stale = self.win.sectionHubs[None] = rows(Hub('home.movies.recent', 'Recently Added', [film(1)]))
        stale.lastUpdated = time.time() - home.HUBS_REFRESH_INTERVAL - 1

        self.win.showHubs(HOME)

        self.assertEqual(self.fetches(), [(home.SectionHubsTask, HOME)])
        self.assertEqual((self.win.sectionHubs[None], self.labels(0)), (None, []))
        self.win._refreshCrossSectionSources.assert_called_once_with(None)

    def test_a_pinned_view_fetches_its_collections(self):
        library = SimpleNamespace(key='3', type='movie', title='Films', server=FILMS.server)
        pinned = home.PinnedTypeSection(library, 'collection')
        self.win.sectionHubs[pinned.key] = rows(identifier=pinned.key)
        self.win.sectionHubs[pinned.key].lastUpdated = 0

        self.win.showHubs(pinned)

        self.assertEqual(self.fetches(), [(home.PinnedTypeHubsTask, pinned)])

    def test_deferred_rows_are_fetched_on_first_show(self):
        deferred = SimpleNamespace(key='7', type='movie', title='Clips', server=SimpleNamespace(DEFER_HUBS=True))

        self.win.showHubs(deferred)

        self.assertEqual((self.fetches(), self.win.props['loading.content']), ([(home.SectionHubsTask, deferred)], '1'))

    def test_a_failed_fetch_shows_no_content(self):
        failed = self.win.sectionHubs['3'] = rows(identifier='3')
        failed.invalid = True

        self.win.showHubs(FILMS)

        self.assertEqual((self.win.props['no.content'], self.fetches()), ('1', []))

    def test_a_section_still_coming_jumps_the_queue(self):
        home_task, films_task = SimpleNamespace(section=HOME), SimpleNamespace(section=FILMS)
        self.win.tasks = [home_task, films_task]

        self.win.showHubs(FILMS)
        library_says = self.win.props['no.content']
        self.win.showHubs(HOME)

        self.assertEqual(
            backgroundthread.BGThreader.moveToFront.call_args_list, [mock.call(films_task), mock.call(home_task)]
        )
        self.assertEqual((library_says, self.win.props['no.content']), ('1', ''))


class FetchedTest(RowsTestCase):
    def test_fetched_rows_are_sorted_and_drawn(self):
        recent = Hub('home.movies.recent', 'Recently Added', [film(1)])
        music = Hub('home.music.recent', 'New Music', [film(3)])
        self.win.hubSettings = {
            None: {
                'custom': True,
                'hubs': [
                    {'catalog_id': 'home.music.recent', 'order': 0},
                    {'catalog_id': 'home.movies.recent', 'order': 1},
                ],
            }
        }
        self.win.props['loading.content'] = '1'

        self.win.sectionHubsCallback(HOME, rows(recent, music))

        self.assertEqual(list(self.win.sectionHubs[None]), [music, recent])
        self.assertEqual([c.dataSource for c in self.win.hubControls], [music, recent, None])
        self.assertEqual(self.win.props['loading.content'], '')

    def test_a_library_off_screen_is_kept_not_drawn(self):
        self.win._pendingLibrarySections = 2

        self.win.sectionHubsCallback(FILMS, rows(Hub('movie.recentlyadded', 'Recently Added', [film(1)])))

        self.assertEqual((len(self.win.sectionHubs['3']), self.labels(0)), (1, []))
        self.assertEqual(self.win._pendingLibrarySections, 1)


class RedrawTest(RowsTestCase):
    def setUp(self):
        super().setUp()
        self.recent = Hub('home.movies.recent', 'Recently Added', [film(n) for n in (1, 2, 3, 4)])
        self.win.sectionHubs[None] = rows(self.recent)
        self.win.showHubs(HOME)

    def test_a_reloaded_row_is_redrawn_in_its_slot(self):
        self.recent.items = [film(5), film(1)]

        self.win.updateHubCallback(self.recent)

        self.assertEqual(self.labels(0), ['Film 5', 'Film 1'])

    def test_a_row_off_screen_or_unknown_is_left_alone(self):
        elsewhere = Hub('movie.recentlyadded', 'Recently Added', [film(7)])
        self.win.sectionHubs['3'] = rows(elsewhere, identifier='3')

        self.win.updateHubCallback(elsewhere)
        self.win.updateHubCallback(Hub('movie.genre', 'Genres', [film(8)]))

        self.assertEqual(self.labels(0), ['Film 1', 'Film 2', 'Film 3', 'Film 4'])

    def test_the_next_page_takes_the_see_more_tiles_place(self):
        paged = Hub('home.music.recent', 'New Music', [film(1), film(2)], more=True)
        self.win.sectionHubs[None] = rows(paged)
        self.win.showHubs(HOME)
        paged.more = Value('')

        self.win.extendHubCallback(paged, [film(3), film(4)])

        self.assertEqual((self.labels(0), self.selected(0)), (['Film 1', 'Film 2', 'Film 3', 'Film 4'], 2))

    def test_the_focused_item_is_found_again_by_its_key(self):
        self.recent.items = [film(5), film(1), film(2), film(3)]

        self.win.updateHubCallback(self.recent, reselect_pos=('2', 1))

        self.assertEqual(self.selected(0), 2)
        self.win.updateBackgroundFrom.assert_called_with(self.recent.items[2])

    def test_gone_its_place_is_kept_or_the_last_taken(self):
        for pos, at in ((2, 2), (9, 3)):
            with self.subTest(pos=pos):
                self.natives[400].selected = 0
                self.win.updateHubCallback(self.recent, reselect_pos=('99', pos))

                self.assertEqual(self.selected(0), at)

    def test_beyond_whats_loaded_more_is_loaded(self):
        self.recent.more = Value('1')

        self.win.updateHubCallback(self.recent, reselect_pos=('99', 30))

        ((hub, size, reselect),) = self.extends()
        loaded, page = len(self.recent.items), home.HUB_PAGE_SIZE
        # the fewest whole pages that reach the 31st item
        self.assertEqual((hub, reselect, size % page), (self.recent, ('99', 30), 0))
        self.assertTrue(loaded + size - page <= 30 < loaded + size, size)

    def test_wrapping_around_lands_on_the_last_item(self):
        self.recent.more = Value('1')

        self.win.updateHubCallback(self.recent, reselect_pos=(None, -1))

        self.assertEqual((self.selected(0), self.win._lastSelectedItem), (3, (400, 3)))


class RowStyleTest(RowsTestCase):
    """Jellyfin's and Silo's rows by the Row style setting (lib/row_style.py): each server's own shapes unless Plex's
    look is chosen; a new style redraws the rows Home holds, in place, fetching nothing."""

    def latest(self):
        # a mixed Jellyfin library's Latest row: wide in Jellyfin's own app (jellynet tags it cardShape)
        row = Hub('jellyfin.home.9.latest', 'Latest Everything', [film(1), film(2), film(3)])
        row.cardShape, row.type = 'ar16x9', 'movie'
        return row

    def shaped_film(self, n):
        item = film(n)
        item.defaultThumb = image('poster-{0}'.format(n))
        item.defaultArt = image('art-{0}'.format(n))
        item.art = item.defaultArt
        item.thumb = item.defaultThumb
        return item

    def paged_latest(self, total):
        """A wide Jellyfin row whose page 1 holds 10 items and whose reset() mirrors BaseHub.reset()."""
        items = [self.shaped_film(n) for n in range(1, 11)]
        row = Hub('jellyfin.home.9.latest', 'Latest Everything', items, more=total > 10)
        row.cardShape, row.type = 'ar16x9', 'movie'
        row.offset = Value('0')
        row.size = Value(str(len(items)))
        row._totalSize = total

        def reset():
            row.offset = Value('0')
            row.size = Value(str(len(row.items)))
            row.more = Value('1' if len(row.items) < total else '')

        row.reset = reset
        return row

    def loaded_items(self, slot):
        control = self.win.hubControls[slot]
        return [mli for mli in control.items if not mli.getProperty('is.end')]

    def test_the_servers_own_shapes_by_default(self):
        self.win.sectionHubs[None] = rows(self.latest())

        self.win.showHubs(HOME)

        self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')

    def test_a_new_style_redraws_the_rows_home_holds_without_fetching(self):
        held = self.win.sectionHubs[None] = rows(self.latest())
        self.win.lastSection = HOME
        self.win.showHubs(HOME)
        self.win.hubControls[0].selectItem(2)
        # even rows due a refresh: a shape needs no new data, and a slow or offline server mustn't hold the change up
        held.lastUpdated = time.time() - home.HUBS_REFRESH_INTERVAL - 1

        util.setSetting('row_style', 'plex')
        self.win.onRowStyleChanged()

        self.assertEqual(
            (self.win.props['hub.display.400'], self.labels(0), self.selected(0), self.fetches()),
            ('poster', ['Film 1', 'Film 2', 'Film 3'], 2, []),
        )
        self.assertIs(self.win.sectionHubs[None], held)

    def test_a_scrolled_row_keeps_its_loaded_pages_selection_and_more_without_fetching(self):
        for has_rail in (False, True):
            for total, expected_more in ((25, True), (15, False)):
                with self.subTest(has_rail=has_rail, total=total):
                    self.queued.clear()
                    util.setSetting('row_style', 'server')
                    self.win.hasRail = has_rail
                    self.win.markActiveSection = lambda section: None
                    self.win.showSectionTabs = lambda section: None
                    self.win.lastSection = HOME
                    self.win.lastFocusID = 400
                    self.win._anyItemAction = False
                    self.win._lastSelectedItem = None
                    row = self.paged_latest(total)
                    self.win.sectionHubs[None] = rows(row)
                    self.win.showHubs(HOME)

                    # Scroll past page 1: page 2 adds items 11..15 while row.items keeps only page 1 (10 items).
                    page2 = [self.shaped_film(n) for n in range(11, 16)]
                    row.offset = Value('10')
                    row.size = Value(str(len(page2)))
                    row.more = Value('1' if expected_more else '')
                    self.win.extendHubCallback(row, page2)
                    self.win.hubControls[0].selectItem(12)
                    self.win._lastSelectedItem = (400, 12)
                    self.win._anyItemAction = False

                    util.setSetting('row_style', 'plex')
                    self.win.onRowStyleChanged()

                    loaded = self.loaded_items(0)
                    self.assertEqual(self.win.props['hub.display.400'], 'poster')
                    self.assertEqual(len(loaded), 15)
                    self.assertEqual(
                        [mli.thumbnailImage for mli in loaded],
                        ['image://poster-{0}'.format(n) for n in range(1, 16)],
                    )
                    self.assertTrue(
                        all(
                            mli.getProperty('thumb.fallback') == 'script.plex/thumb_fallbacks/movie.png'
                            for mli in loaded
                        )
                    )
                    self.assertEqual((self.selected(0), self.win._lastSelectedItem), (12, (400, 12)))
                    self.assertEqual((row.more.asBool(), row.offset.asInt(), row.size.asInt()), (expected_more, 10, 5))
                    self.assertEqual(
                        bool(self.win.hubControls[0].items[-1].getProperty('is.end')),
                        expected_more,
                    )
                    self.assertEqual((self.fetches(), self.extends()), ([], []))

                    # Toggling back (even after user navigation set _anyItemAction) re-renders all 15 tiles wide.
                    self.win._anyItemAction = True
                    util.setSetting('row_style', 'server')
                    self.win.onRowStyleChanged()

                    loaded = self.loaded_items(0)
                    self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
                    self.assertEqual(len(loaded), 15)
                    self.assertEqual(
                        [mli.thumbnailImage for mli in loaded],
                        ['image://art-{0}'.format(n) for n in range(1, 16)],
                    )
                    self.assertTrue(
                        all(
                            mli.getProperty('thumb.fallback') == 'script.plex/thumb_fallbacks/movie16x9.png'
                            for mli in loaded
                        )
                    )
                    self.assertEqual((self.selected(0), self.win._lastSelectedItem), (12, (400, 12)))
                    self.assertEqual((row.more.asBool(), row.offset.asInt(), row.size.asInt()), (expected_more, 10, 5))
                    self.assertEqual((self.fetches(), self.extends()), ([], []))

    def test_a_row_style_redraw_keeps_a_page_already_in_flight(self):
        self.win.hasRail = True
        self.win.markActiveSection = lambda section: None
        self.win.showSectionTabs = lambda section: None
        util.setSetting('row_style', 'server')
        row = self.paged_latest(15)
        self.win.sectionHubs[None] = rows(row)
        self.win.showHubs(HOME)
        control = self.win.hubControls[0]

        def finish_fetch(start, size):
            row.more = Value('')
            util.setSetting('row_style', 'plex')
            self.win.onRowStyleChanged()
            return [self.shaped_film(n) for n in range(11, 16)]

        row.extend = finish_fetch
        self.win._loadHubPage(control, control.items[-1])
        with mock.patch.object(home.panel_colors, 'warm'), mock.patch.object(home.panel_colors, 'warmLater'):
            self.queued[-1].run()

        self.assertEqual(self.win.props['hub.display.400'], 'poster')
        self.assertEqual([mli.getLabel() for mli in self.loaded_items(0)], ['Film %d' % n for n in range(1, 16)])
        self.assertFalse(control.items[-1].getProperty('is.end'))

    def test_an_inactive_home_defers_the_redraw_until_reinit(self):
        self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = False
        self.win._goRootHoldUntil = 0
        self.win._applyTheme = False
        self.win._reloadOnReinit = False
        self.win._odHubsDirty = False
        self.win.go_root = False
        self.win.hubFocusIndexes = (0, 1, 2)
        self.win.lastFocusID = 400
        self.win.storeLastBG = mock.Mock()
        row = self.paged_latest(25)
        self.win.sectionHubs[None] = rows(row)
        self.win.showHubs(HOME)
        self.win.extendHubCallback(row, [self.shaped_film(n) for n in range(11, 16)])
        self.win.hubControls[0].selectItem(12)
        self.win.updateBackgroundFrom.reset_mock()
        self.win.storeLastBG.reset_mock()

        util.setSetting('row_style', 'plex')
        with mock.patch.object(kodigui.BaseFunctions, 'lastWinID', 13002):
            self.win.onRowStyleChanged()

        self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
        self.win.updateBackgroundFrom.assert_not_called()
        self.win.storeLastBG.assert_not_called()

        with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)):
            self.win.onReInit()

        loaded = self.loaded_items(0)
        self.assertEqual(self.win.props['hub.display.400'], 'poster')
        self.assertEqual(len(loaded), 15)
        self.assertEqual(self.selected(0), 12)
        self.assertEqual((self.fetches(), self.extends()), ([], []))
        self.win.storeLastBG.assert_called_once_with()

    def test_reinit_skips_extra_redraw_when_full_reload_or_section_switch_runs(self):
        home.plexapp.SERVERMANAGER.selectedServer.DEFER_HUBS = False
        for mode in ('reload', 'go_root_switch', 'sidebar_switch', 'section_list_switch'):
            with self.subTest(mode=mode):
                util.setSetting('row_style', 'server')
                self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = False
                self.win._goRootHoldUntil = 0
                self.win._applyTheme = False
                self.win._reloadOnReinit = mode == 'reload'
                self.win._recheckPD = False
                self.win._odHubsDirty = False
                self.win.go_root = mode == 'go_root_switch'
                self.win._sidebarReturnSection = '3' if mode == 'sidebar_switch' else None
                self.win.lastSection = FILMS if mode in ('go_root_switch', 'section_list_switch') else HOME
                self.win.lastFocusID = home.HomeWindow.SECTION_LIST_ID if mode == 'section_list_switch' else None
                self.win.sectionHubs[None] = rows(self.latest())
                self.win.sectionHubs['3'] = rows(self.latest(), identifier='3')
                self.win.showHubs(HOME)
                if mode == 'go_root_switch':
                    self.win.lastHubs = FILMS.key

                util.setSetting('row_style', 'plex')
                with mock.patch.object(kodigui.BaseFunctions, 'lastWinID', 13002):
                    self.win.onRowStyleChanged()

                self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
                self.win.serverRefresh = mock.Mock()
                self.win.cancelSectionChange = mock.Mock()
                self.win.setFocusId = mock.Mock()
                self.win.sectionList = mock.Mock()
                self.win.selectRecommended = mock.Mock()
                with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)), mock.patch.object(
                    self.win, 'showHubs', wraps=self.win.showHubs
                ) as show_hubs:
                    self.win.onReInit()

                redraw_calls = [call for call in show_hubs.call_args_list if call.kwargs.get('redraw')]
                self.assertEqual(redraw_calls, [])
                self.assertFalse(self.win._redrawRowStyleOnReinit)

    def test_reinit_redraws_on_same_section_go_root_and_sidebar_return(self):
        class Sections(list):
            def setSelectedItemByPos(self, pos):
                pass

            def selectItem(self, pos):
                pass

        home.plexapp.SERVERMANAGER.selectedServer.DEFER_HUBS = False
        for mode in ('go_root_same', 'sidebar_same'):
            with self.subTest(mode=mode):
                util.setSetting('row_style', 'server')
                self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = False
                self.win._goRootHoldUntil = 0
                self.win._applyTheme = False
                self.win._reloadOnReinit = False
                self.win._odHubsDirty = False
                self.win.go_root = mode == 'go_root_same'
                self.win._sidebarReturnSection = None if mode == 'go_root_same' else '3'
                section = HOME if mode == 'go_root_same' else FILMS
                row = self.latest()
                self.win.lastSection = section
                self.win.sectionHubs[section.key] = rows(row, identifier=section.key)
                self.win.showHubs(section)

                util.setSetting('row_style', 'plex')
                with mock.patch.object(kodigui.BaseFunctions, 'lastWinID', 13002):
                    self.win.onRowStyleChanged()

                self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
                self.win.cancelSectionChange = mock.Mock()
                self.win.setFocusId = mock.Mock()
                self.win.sectionList = Sections([SimpleNamespace(dataSource=section, pos=lambda: 0)])
                with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)):
                    self.win.onReInit()

                self.assertEqual(self.win.props['hub.display.400'], 'poster')
                self.assertFalse(self.win._redrawRowStyleOnReinit)

    def test_reinit_with_a_pending_reload_reloads_without_a_redraw(self):
        # a Row style change and a setting that reloads Home (HomeWindow.applyPendingReload()), both made off Home: the
        # reload draws the rows in the new style, so no redraw comes on top, whichever way Home is shown again
        class Sections(list):
            def setSelectedItemByPos(self, pos):
                pass

            def selectItem(self, pos):
                pass

        home.plexapp.SERVERMANAGER.selectedServer.DEFER_HUBS = False
        for mode in ('go_root_same', 'sidebar_same', 'back'):
            with self.subTest(mode=mode):
                util.setSetting('row_style', 'server')
                self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = False
                self.win._goRootHoldUntil = 0
                self.win._applyTheme = False
                self.win._reloadOnReinit = True
                self.win._recheckPD = False
                self.win._odHubsDirty = False
                self.win.go_root = mode == 'go_root_same'
                self.win._sidebarReturnSection = '3' if mode == 'sidebar_same' else None
                section = FILMS if mode == 'sidebar_same' else HOME
                self.win.lastSection = section
                self.win.lastFocusID = None
                self.win.sectionHubs[section.key] = rows(self.latest(), identifier=section.key)
                self.win.showHubs(section)

                util.setSetting('row_style', 'plex')
                with mock.patch.object(kodigui.BaseFunctions, 'lastWinID', 13002):
                    self.win.onRowStyleChanged()

                self.win.serverRefresh = mock.Mock(return_value=True)
                self.win.cancelSectionChange = mock.Mock()
                self.win.setFocusId = mock.Mock()
                self.win.selectRecommended = mock.Mock()
                self.win.sectionList = Sections([SimpleNamespace(dataSource=section, pos=lambda: 0)])
                with mock.patch.object(home.player, 'PLAYER', SimpleNamespace(bgmPlaying=False)), mock.patch.object(
                    self.win, 'showHubs', wraps=self.win.showHubs
                ) as show_hubs:
                    self.win.onReInit()

                self.win.serverRefresh.assert_called_once()
                self.assertEqual([call for call in show_hubs.call_args_list if call.kwargs.get('redraw')], [])
                self.assertFalse(self.win._redrawRowStyleOnReinit)
