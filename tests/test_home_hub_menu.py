"""
A row item's options menu on Home (lib/windows/home.py, hubMenu()): what it offers for the item and its row - hiding
the row (not Continue Watching's), adding a library's row to Home, marking played or unplayed, removing from Continue
Watching, starting over or resuming an item in progress (or visiting it, when OK resumes), going to the show or season,
clearing its cache - and what each choice does. The menu is answered by a stand-in for the dropdown.
"""

import json
from unittest import mock

from lib import util, version_progress
from lib.windows import home

from .home_fixture import FILMS, HOME, Hub, RowsTestCase, Value, film, rows

SEP = '-'


def video(n, kind='movie', watched=False, offset=0):
    item = film(n)
    item.TYPE = item.type = kind
    item.isWatched = item.isFullyWatched = item.isPlayed = watched
    item.index, item.parentIndex, item.grandparentTitle = Value('2'), Value('1'), 'A Show'
    item.viewedLeafCount = Value('0')
    item.viewOffset = Value(str(offset))
    item.in_progress = bool(offset)
    item.show = mock.Mock(return_value='the show')
    item.season = mock.Mock(return_value='the season')
    item.removeFromContinueWatching = mock.Mock()
    item.clearCache = mock.Mock()
    return item


class MenuTestCase(RowsTestCase):
    def setUp(self):
        super().setUp()
        self.answer = None
        self.dropdown = mock.patch.object(home.dropdown, 'showDropdown', side_effect=lambda options, **kw: self.answer)
        self.offered = self.dropdown.start()
        self.addCleanup(self.dropdown.stop)
        for target, name in ((home.opener, 'open'), (home.optionsdialog, 'show'), (home.CommonMixin, 'toggleWatched')):
            patcher = mock.patch.object(target, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.win.toggleWatched = mock.Mock()
        self.win._updateOnDeckHubs = mock.Mock()

    def show(self, section, hub):
        self.win.lastSection = section
        self.win.sectionHubs[section.key] = rows(hub, identifier=section.key)
        self.win.showHubs(section)
        self.win.props['hub.focus'] = '0'

    def options(self, answer=None):
        self.answer = answer and {'key': answer}
        self.win.hubMenu(400)
        options = self.offered.call_args.kwargs.get('options') or self.offered.call_args.args[0]
        return [option['key'] if option else SEP for option in options]


class OfferedTest(MenuTestCase):
    def test_a_library_rows_film(self):
        self.show(FILMS, Hub('movie.recentlyadded', 'Recently Added', [video(1)]))

        self.assertEqual(self.options(), ['disable_hub', 'add_to_home', SEP, 'mark_watched'])
        self.assertEqual(
            self.offered.call_args.args[0][0]['display'], util.T(33659, 'Disable Hub: {}').format('Recently Added')
        )

    def test_a_row_already_on_home_isnt_offered_again(self):
        self.win.hubSettings = {None: {'custom': True, 'hubs': [{'catalog_id': '3:movie.recentlyadded'}]}}
        self.show(FILMS, Hub('movie.recentlyadded', 'Recently Added', [video(1, watched=True)]))

        self.assertEqual(self.options(), ['disable_hub', SEP, 'mark_unwatched'])

    def test_watchlist_resume_row_cannot_dismiss_library_progress(self):
        hub = Hub('watchlist.continueWatching', 'Watchlist', [video(1)])
        self.assertTrue(self.win.isResumeRow(hub.hubIdentifier))
        self.assertFalse(self.win._canRemoveFromContinueWatching(hub, 'movie.inprogress'))

    def test_an_episode_in_continue_watching(self):
        self.show(HOME, Hub('continueWatching', 'Continue Watching', [video(1, 'episode', offset=600000)]))

        self.assertEqual(
            self.options(),
            [SEP, 'start_over', 'resume', 'mark_watched', SEP, 'remove_cw', SEP, 'to_show', 'to_season'],
        )

    def test_when_ok_resumes_visit_is_offered_instead(self):
        util.setSetting('home_inprogress_resume', True)
        util.setSetting('cache_requests', json.dumps(['items']))
        self.show(HOME, Hub('home.continue', 'Continue Watching', [video(1, offset=600000)]))

        self.assertEqual(
            self.options(), [SEP, 'start_over', 'to_item', 'mark_watched', SEP, 'remove_cw', 'cache_reset']
        )

    def test_nothing_without_a_row_or_on_the_see_more_tile(self):
        self.win.props['hub.focus'] = '0'
        self.win.hubMenu(400)
        self.show(HOME, Hub('home.movies.recent', 'Recently Added', [video(1)], more=True))
        self.natives[400].selected = 1
        self.win.hubMenu(400)

        self.offered.assert_not_called()

    def test_silo_next_up_row_offers_remove_from_continue_watching(self):
        for section, hub_id in ((HOME, 'silo.4.next_up'), (FILMS, 'silo.9.next_up')):
            with self.subTest(hub_id=hub_id):
                self.show(section, Hub(hub_id, 'Next Up', [video(1, 'episode')]))
                self.assertIn('remove_cw', self.options())

    def test_jellyfin_library_continue_watching_offers_remove(self):
        self.show(FILMS, Hub('jellyfin.lib1.continue_watching', 'Continue Watching', [video(1, 'movie', offset=600000)]))

        self.assertIn('remove_cw', self.options())

    def test_jellyfin_next_up_does_not_offer_remove(self):
        for section, hub_id in (
            (HOME, 'jellyfin.home.nextup'),
            (FILMS, 'jellyfin.lib1.next_up'),
            (HOME, 'silo..next_up'),
            (FILMS, 'jellyfin..continue_watching'),
        ):
            with self.subTest(hub_id=hub_id):
                self.show(section, Hub(hub_id, 'Next Up', [video(1, 'episode')]))
                self.assertNotIn('remove_cw', self.options())


class ChosenTest(MenuTestCase):
    def setUp(self):
        super().setUp()
        self.item = video(1, 'episode', offset=600000)
        self.row = Hub('movie.recentlyadded', 'Recently Added', [self.item, video(2)])
        self.show(FILMS, self.row)
        home.optionsdialog.show.return_value = 0  # Yes, where Home asks to confirm

    def test_hiding_the_row(self):
        self.options('disable_hub')

        self.assertTrue(self.win.isHubHidden('movie.recentlyadded', '3'))
        self.assertEqual(self.fetches(), [(home.SectionHubsTask, FILMS)])

    def test_adding_it_to_home_after_homes_own_rows(self):
        self.win.sectionHubs[None] = rows(Hub('home.continue', 'Continue Watching', [video(5)]))

        self.options('add_to_home')

        saved = json.loads(util.getSetting('hub.settings.ver-uuid.1', ''))
        self.assertEqual(
            [h['catalog_id'] for h in saved['__home__']['hubs']], ['home.continue', '3:movie.recentlyadded']
        )

    def test_marking_played_asks_first_when_set_to(self):
        util.setSetting('home_confirm_actions', True)
        home.optionsdialog.show.return_value = 1
        self.options('mark_watched')
        declined = self.win.toggleWatched.call_count
        home.optionsdialog.show.return_value = 0

        self.options('mark_watched')

        self.assertEqual(declined, 0)
        self.win.toggleWatched.assert_called_once_with(item=self.item, state=True)

    def test_marking_unplayed(self):
        self.options('mark_unwatched')

        home.CommonMixin.toggleWatched.assert_called_once_with(self.win, self.item, state=False, confirmed=True)
        self.win._updateOnDeckHubs.assert_called_once_with()

    def test_removing_from_continue_watching(self):
        self.options('remove_cw')

        self.item.removeFromContinueWatching.assert_called_once_with()
        self.win._updateOnDeckHubs.assert_called_once_with()

    def test_removing_a_position_the_provider_cleared_clears_the_local_resume_record(self):
        # Plex clears the position and reloads the item; the Kodi record of it would put it back (version_progress.cards())
        self.item.removeFromContinueWatching.side_effect = lambda: setattr(self.item, 'viewOffset', Value('0'))

        with mock.patch.object(version_progress, 'record') as record:
            self.options('remove_cw')

        record.assert_called_once_with(self.item, 0)

    def test_removing_a_position_the_provider_keeps_leaves_the_local_record(self):
        # Silo's dismissal only hides the card: the position stays, here too
        with mock.patch.object(version_progress, 'record') as record:
            self.options('remove_cw')

        record.assert_not_called()

    def test_opening(self):
        cases = [
            ('to_show', mock.call('the show', dialog_props=mock.ANY)),
            ('to_season', mock.call('the season', dialog_props=mock.ANY)),
            ('to_item', mock.call(self.item, dialog_props=mock.ANY)),
            ('start_over', mock.call(self.item, auto_play=True, start_over=True, dialog_props=mock.ANY)),
            ('resume', mock.call(self.item, auto_play=True, dialog_props=mock.ANY)),
        ]
        for choice, opened in cases:
            with self.subTest(choice=choice):
                home.opener.open.reset_mock()

                self.options(choice)

                self.assertEqual(home.opener.open.call_args_list, [opened])

    def test_gone_from_the_server_says_so(self):
        home.opener.open.return_value = 'NODATA'

        with mock.patch.object(util, 'ERROR') as error:
            self.options('to_show')

        self.assertEqual(error.call_args.kwargs.get('notify'), True)

    def test_clearing_its_cache(self):
        self.options('cache_reset')

        self.item.clearCache.assert_called_once_with()

    def test_nothing_chosen_nothing_done(self):
        self.options(None)

        self.assertEqual((home.opener.open.called, self.win.toggleWatched.called, self.queued), (False, False, []))
