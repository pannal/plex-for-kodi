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
from lib.windows import home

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
