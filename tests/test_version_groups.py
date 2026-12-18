"""View-level version grouping, edition precedence and pagination."""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from plexnet import video
from lib import version_ranking as ranking
from lib.windows import search
from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film
from .test_modern2027_search_results import hub


class GroupTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='media')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', self.manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')

    def movie(self, key, edition='', **attrs):
        node = film(key, edition=edition)
        node.attrib.update(attrs)
        return video.Movie(node, server=self.server)

    def test_independent_screens_and_master_round_trip(self):
        from lib import version_groups as groups

        items = [self.movie('1'), self.movie('2')]
        for area in ['home', 'continue', 'search', 'person', 'watchlist']:
            ranking.save(self.server, {'ungrouped': [area]})
            self.assertEqual(groups.group(items, area), items)
            other = 'search' if area != 'search' else 'home'
            self.assertEqual(len(groups.group(items, other)), 1)
            ranking.save(self.server, {'ungrouped': ['master', area]})
            self.assertEqual(groups.group(items, other), items)
            self.assertEqual(groups.group(items, area), items)
            ranking.save(self.server, {'ungrouped': [area]})
            self.assertEqual(len(groups.group(items, other)), 1)
        ranking.save(self.server, {'ungrouped': ['continue']})
        self.assertTrue(ranking.enabled(self.server, 'movie'))
        self.assertEqual(len(search.dedupeResults([hub('movie', items)])[0].items), 1)
        self.assertEqual(groups.group(items, 'continue'), items)
        ranking.save(self.server, {'ungrouped': ['master']})
        self.assertEqual(search.dedupeResults([hub('movie', items)])[0].items, items)

    def test_named_editions_share_a_card_and_open_the_most_recent_resume(self):
        items = [
            self.movie('1', 'Black and white', lastViewedAt='10', viewOffset='20000'),
            self.movie('2', 'Colour', lastViewedAt='20', viewOffset='5000'),
        ]
        cards = search.dedupeResults([hub('movie', items)])[0].items
        self.assertEqual([card.ratingKey for card in cards], ['2'])
        self.assertEqual([i.editionTitle for i in search.copiesOf(cards[0])], ['Colour', 'Black and white'])

    def test_uncertain_curated_and_repeated_items_keep_order(self):
        from lib import version_groups as groups

        a, b = self.movie('1'), self.movie('2', 'Extended')
        for name in ('home.movies.collection.4', 'playlist', 'unclassified'):
            row = mock.Mock(hubIdentifier=name, is_watchlist=False, key='/hubs')
            self.assertEqual(groups.home(row, [a, b, a], False), [a, b, a])
        row = mock.Mock(hubIdentifier='home.movies.recentlyadded', key='/hubs', is_watchlist=False)
        self.assertEqual(len(groups.home(row, [a, b], False)), 1)
        other = self.movie('3', guid='plex://movie/z')
        self.assertEqual([i.ratingKey for i in groups.home(row, [b, other], False, extend=True)], ['3'])
        self.assertEqual(row.versionOffset, 4)

    def episode(self, key, season, number, server, series='show-1', section=None, **attrs):
        node = ET.Element(
            'Video',
            type='episode',
            ratingKey=key,
            key='/library/metadata/' + key,
            title='Episode',
            grandparentRatingKey='s' + key,
            parentIndex=str(season),
            index=str(number),
            librarySectionID=section or key,
            versionSeries=series,
            external_tvdb='%s-%d-%d' % (series, season, number),
        )
        node.attrib.update(attrs)
        ET.SubElement(ET.SubElement(node, 'Media', id='m' + key), 'Part', id='p' + key)
        return video.Episode(node, server=server)

    def test_next_up_offers_one_episode_per_show_across_copies(self):
        # the rig, 2026-12-16: after S1E2 played from one copy of a show, Jellyfin's Next Up listed S1E3 from that copy
        # and S1E2 from the other, whose watched state the server keeps apart
        from lib import version_groups as groups

        server = mock.Mock(uuid='media', sourceType='jellyfin')
        row = mock.Mock(hubIdentifier='jellyfin.home.nextup', key='/hubs', is_watchlist=False)
        latest = self.episode('3', 1, 3, server, section='a')
        behind = self.episode('12', 1, 2, server, section='b')
        other = self.episode('20', 1, 1, server, series='show-2')
        self.assertEqual(groups.home(row, [latest, behind, other], False), [latest, other])
        # a later page doesn't bring the other copy's episode back either
        self.assertEqual(groups.home(row, [latest], False), [latest])
        self.assertEqual(groups.home(row, [behind, other], False, extend=True), [other])
        # the same episode in both copies is still one card with both copies
        twin = self.episode('13', 1, 3, server, section='b')
        cards = groups.home(row, [latest, twin], False)
        self.assertEqual([len(groups.members(card)) for card in cards], [2])
        # with Home's grouping off, each copy keeps its own entry
        ranking.save(server, {'ungrouped': ['home']})
        self.assertEqual(groups.home(row, [latest, behind, other], False), [latest, behind, other])

    def test_home_keeps_conflicting_ids_on_later_pages_separate(self):
        from lib import version_groups as groups

        a, b, c = [self.movie(key, external_tmdb='5') for key in ('1', '2', '3')]
        b.set('external_imdb', 'tt1')
        c.set('external_imdb', 'tt2')
        row = mock.Mock(hubIdentifier='home.movies.recentlyadded', key='/hubs', is_watchlist=False)
        cards = groups.home(row, [a, b], False)
        self.assertEqual(groups.home(row, [c], False, extend=True), [c])
        self.assertEqual(cards[0].searchCopies, [a, b])

    def test_unchanged_pages_keep_their_cards(self):
        from lib import version_groups as groups

        pages = groups.PagedCards(4)
        first = pages.update(0, [self.movie('1'), self.movie('2')])[0]
        self.assertIs(pages.update(2, [self.movie('3', guid='plex://movie/b')])[0], first)

    def test_conflicts_and_profiles_never_change_the_opened_cut(self):
        from lib import version_groups as groups, version_state, version_sources

        a, b = self.movie('1', 'Original'), self.movie('2', 'Extended')
        version_state.remember(version_sources.sources(b)[0], True)
        self.assertEqual(groups.group([a, b], 'home')[0].ratingKey, '2')
        self.manager._currentUserID = 'next'
        self.assertEqual(len(groups.group([a, b], 'home')), 1)
        self.assertFalse(version_state.saved(b, 'Extended'))
        b.set('external_imdb', 'second')
        a.set('external_imdb', 'first')
        self.assertEqual(groups.group([a, b], 'home'), [a, b])

    def test_a_grid_grows_back_when_an_earlier_page_splits_a_group(self):
        from lib import version_groups as groups
        from .test_modern2027_see_more import gridWindow, hub as row

        def tmdb(key, imdb):
            return self.movie(key, guid='local://' + key, external_tmdb='t1', external_imdb=imdb)

        win = gridWindow(row(4))
        win.total = 4
        win.versionPages = groups.PagedCards(4)
        win.gridControl.addItems([win._placeholder(pos) for pos in range(4)])
        win.thumbFor = lambda obj: ''
        win.setWatchedInfo = mock.Mock()
        other, alone, c, d = tmdb('1', 'other'), self.movie('2', guid='local://2'), tmdb('3', 'same'), tmdb('4', 'same')
        with mock.patch('lib.windows.see_more.plexobjects.listItems', return_value=[c, d]):
            win._fetchChunk(2)
        self.assertEqual(len(win.gridControl), 3)
        # another title with their TMDb id comes first: neither copy can tell which group it joins, four cards again
        with mock.patch('lib.windows.see_more.plexobjects.listItems', return_value=[other, alone]):
            win._fetchChunk(0)
        self.assertEqual([mli.dataSource.ratingKey for mli in win.gridControl], ['1', '2', '3', '4'])

    def test_watchlist_keeps_server_offsets_when_pages_arrive_out_of_order(self):
        from lib import version_groups as groups

        page = groups.PagedCards(5)
        a, b = self.movie('1'), self.movie('2')
        z = self.movie('3', guid='plex://movie/z')
        page.update(2, [b, z])
        visible = page.update(0, [a, self.movie('4', guid='plex://movie/c')])
        self.assertEqual([i.ratingKey if i else None for i in visible], ['1', '4', '3', None])
        self.assertEqual(page.positions, [0, 1, 3, 4])
        self.assertEqual(len(search.copiesOf(visible[0])), 2)

    def test_ambiguous_named_cut_asks_once_without_changing_an_explicit_open(self):
        from lib import version_groups as groups

        a, b = self.movie('1', 'Original'), self.movie('2', 'Extended')
        with mock.patch('lib.windows.dialog.showOptionsDialog', return_value='Extended') as dialog:
            self.assertIs(groups.open_card(groups.group([a, b], 'home')[0]), b)
            self.assertIs(groups.open_card(groups.group([a, b], 'home')[0]), b)
            self.assertIs(groups.open_card(a), a)
            dialog.assert_called_once()
        card = groups.group([a, b], 'home')[0]
        self.manager._currentUserID = 'next'
        self.assertIsNone(groups.open_card(card))

    def test_filmography_later_page_adds_a_source_to_the_same_credit(self):
        from lib.windows.person import PersonWindow

        window = PersonWindow.__new__(PersonWindow)
        one = self.movie('1')
        resumed = self.movie('2', viewOffset='40')
        initial, credits = window.groupFilmographyByGuid([one, resumed])
        self.assertEqual(initial, [resumed])
        extra = self.movie('3')
        added, credits = window.groupFilmographyByGuid([extra], credits)
        self.assertEqual(added, [])
        self.assertEqual(len(credits[window.getItemGuid(resumed)]), 3)
        ranking.save(self.server, {'ungrouped': ['person']})
        self.assertEqual(window.groupFilmographyByGuid([one, resumed])[0], [one, resumed])

    def test_filmography_pages_by_the_servers_rows_not_its_cards(self):
        from lib.windows import person

        window = person.PersonWindow.__new__(person.PersonWindow)
        window.role = mock.Mock()
        window.tasks = set()
        window.filmographyOffset = 0
        rows = [self.movie('1'), self.movie('2')]
        window.filmographyAllItems = rows
        window.filmographyItems, window.filmographyByGuid = window.groupFilmographyByGuid(rows)
        self.assertEqual(len(window.filmographyItems), 1)
        with mock.patch.object(person, 'ExtendFilmographyTask') as task, \
                mock.patch.object(person.backgroundthread.BGThreader, 'addTask'):
            window.extendFilmography()
        self.assertEqual(task.return_value.setup.call_args.kwargs['start'], 2)

    def test_filmography_later_page_checks_a_hidden_copys_ids(self):
        from lib.windows.person import PersonWindow

        window = PersonWindow.__new__(PersonWindow)
        both = self.movie('1', guid='local://1', external_imdb='tt1', external_tmdb='5')
        # resumed, so it's the credit's card: it has the TMDb id only
        shown = self.movie('2', guid='local://2', external_tmdb='5', viewOffset='40')
        cards, credits = window.groupFilmographyByGuid([both, shown])
        self.assertEqual(cards, [shown])
        # the same TMDb id as the card, another IMDb id than the hidden copy: another film, as on one page
        other = self.movie('3', guid='local://3', external_imdb='tt2', external_tmdb='5')
        self.assertEqual(len(window.groupFilmographyByGuid([both, shown, other])[0]), 2)
        added, credits = window.groupFilmographyByGuid([other], credits)
        self.assertEqual(added, [other])
        self.assertEqual(len(credits[window.getItemGuid(shown)]), 2)

    def test_a_later_page_copy_updates_the_card_already_shown(self):
        from lib import version_groups as groups

        row = mock.Mock(hubIdentifier='movie.recentlyadded', key='/hubs/added', is_watchlist=False)
        shown = groups.home(row, [self.movie('1', duration='7200000')], False)
        later = self.movie('2', duration='7200000', viewOffset='40000', lastViewedAt='20')
        self.assertEqual(groups.home(row, [later], False, extend=True), [])
        # the card already on screen: its copies' newest progress, and Home told to redraw it
        self.assertEqual(shown[0].viewOffset.asInt(), 40000)
        self.assertEqual(row.versionChanged, [shown[0]])

    def test_a_manual_edition_choice_survives_the_order_of_copies_with_different_ids(self):
        from lib import version_groups as groups, version_sources, version_state

        a = self.movie('1', 'Original', guid='local://1', external_tmdb='5')
        b = self.movie('2', 'Extended', guid='local://2', external_tmdb='5', external_imdb='tt1')
        version_state.remember(version_sources.sources(b)[0], True)
        for order in ([a, b], [b, a]):
            self.assertEqual(groups.representative(order)[0].ratingKey, '2')
            self.assertEqual(groups.group(order, 'home')[0].ratingKey, '2')

    def test_a_page_that_repeats_a_row_does_not_duplicate_the_copy(self):
        from lib import version_groups as groups

        row = mock.Mock(hubIdentifier='movie.recentlyadded', key='/hubs/added', is_watchlist=False)
        a, b = self.movie('1'), self.movie('2')
        shown = groups.home(row, [a, b], False)
        groups.home(row, [b, self.movie('3', guid='plex://movie/z')], False, extend=True)
        self.assertEqual([copy.ratingKey for copy in shown[0].searchCopies], ['1', '2'])
        self.assertEqual(row.versionOffset, 4)

    def test_raw_offset_advances_for_pages_the_grouping_skips(self):
        from lib import version_groups as groups

        def seasons(count):
            return [mock.Mock(TYPE='season', server=self.server) for _ in range(count)]

        # a page of seasons only, after a grouped page and as the first page
        row = mock.Mock(hubIdentifier='jellyfin.home.favorites', key='/favorites', is_watchlist=False)
        groups.home(row, [self.movie(str(i), guid='plex://movie/%d' % i) for i in range(3)], False)
        page = seasons(4)
        self.assertEqual(groups.home(row, page, False, extend=True), page)
        self.assertEqual(row.versionOffset, 7)
        row = mock.Mock(hubIdentifier='jellyfin.home.favorites', key='/favorites', is_watchlist=False)
        groups.home(row, seasons(4), False)
        groups.home(row, [self.movie('1'), self.movie('2')], False, extend=True)
        self.assertEqual(row.versionOffset, 6)
        # grouping switched off after the row loaded
        row = mock.Mock(hubIdentifier='movie.recentlyadded', key='/hubs/added', is_watchlist=False)
        groups.home(row, [self.movie('1'), self.movie('2')], False)
        ranking.save(self.server, {'ungrouped': ['home']})
        page = [self.movie('3', guid='plex://movie/z'), self.movie('4', guid='plex://movie/y')]
        self.assertEqual(groups.home(row, page, False, extend=True), page)
        self.assertEqual(row.versionOffset, 4)

    def test_home_redraws_a_shown_card_a_later_page_changed(self):
        from lib.windows import home
        from .test_modern2027_see_more import HomePagingTest

        win, row = HomePagingTest.window(self, rail=True)
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        card = self.movie('1', duration='7200000', viewOffset='40000')
        tile = home.kodigui.ManagedListItem('', data_source=card)
        win.hubControls[0].items.insert(0, tile)

        def grouped(hub, items, resume, extend=False):
            hub.versionChanged = [card]
            return []

        with mock.patch.object(home.version_groups, 'home', side_effect=grouped), \
                mock.patch.object(win, '_loadHubPage'):
            win._showHub(row, hubitems=[self.movie('2')], index=0, with_progress=True)
        self.assertEqual(tile.getProperty('progress'), home.util.getProgressImage(card))
        self.assertTrue(tile.getProperty('progress'))

    def test_a_later_page_copy_that_becomes_the_representative_re_cards_the_shown_card(self):
        # ranking-m24: the card shown kept the first page's edition while opening it picked the later copy
        from lib import version_groups as groups

        row = mock.Mock(hubIdentifier='movie.recentlyadded', key='/hubs/added', is_watchlist=False)
        shown = groups.home(row, [self.movie('1', 'Original', duration='7200000')], False)
        later = self.movie('2', 'Extended', duration='7200000', viewOffset='40000', lastViewedAt='20')
        self.assertEqual(groups.home(row, [later], False, extend=True), [])
        card = shown[0]
        self.assertEqual((card.ratingKey, card.editionTitle, card.viewOffset.asInt()), ('2', 'Extended', 40000))
        self.assertIs(groups.open_card(card), later)
        self.assertEqual([copy.ratingKey for copy in card.searchCopies], ['2', '1'])
        self.assertEqual(row.versionRecarded, [card])

    def test_home_draws_a_re_carded_card_again(self):
        from lib.windows import home
        from .test_modern2027_see_more import HomePagingTest

        win, row = HomePagingTest.window(self, rail=True)
        row.more = mock.Mock()
        row.more.asBool.return_value = True
        card = self.movie('1', 'Extended', duration='7200000', viewOffset='40000')
        tile = home.kodigui.ManagedListItem('', data_source=card)
        control = win.hubControls[0]
        control.items.insert(0, tile)

        def grouped(hub, items, resume, extend=False):
            hub.versionRecarded = [card]
            return []

        with mock.patch.object(home.version_groups, 'home', side_effect=grouped), \
                mock.patch.object(win, '_loadHubPage'), \
                mock.patch.object(win, 'createListItem', side_effect=lambda obj, wide=False: home.kodigui.ManagedListItem(
                    'drawn', data_source=obj)):
            win._showHub(row, hubitems=[self.movie('2')], index=0, with_progress=True)
        pos, drawn = control.replaceItem.call_args[0]
        self.assertEqual(pos, 0)
        self.assertIs(drawn.dataSource, card)
        self.assertEqual(drawn.getProperty('progress'), home.util.getProgressImage(card))

    def test_distinct_same_library_entries_survive_a_provider_id_collision(self):
        from lib import version_groups as groups

        items = [self.movie('1', librarySectionID='A'), self.movie('2', librarySectionID='A')]
        self.assertEqual(groups.group(items, 'home'), items)
        self.server.sourceType = 'jellyfin'
        row = mock.Mock(hubIdentifier='jellyfin.home.A.latest', key='/jellyfin/home/latest/A', is_watchlist=False)
        self.assertEqual(groups.home(row, items, False), items)

    def test_jellyfin_cross_library_rows_are_grouped_and_per_library_rows_are_not(self):
        from lib import version_groups as groups

        expected = {
            'jellyfin.home.nextup': 'home',
            'jellyfin.home.favorites': 'home',
            'jellyfin.A.latest': None,
            'jellyfin.A.next_up': None,
            'jellyfin.home.A.latest': None,
        }
        areas = {
            identifier: groups.area_for(mock.Mock(hubIdentifier=identifier, key='', is_watchlist=False), False)
            for identifier in expected
        }
        self.assertEqual(areas, expected)

    def test_an_episode_file_picked_on_its_screen_is_saved_like_a_film_file(self):
        from lib import version_state
        from lib.windows import episodes

        node = film('1')
        node.set('type', 'episode')
        episode = video.Episode(node, server=self.server)
        window = mock.Mock(hasSeasonTabs=False)
        window.episodeListControl.getSelectedItem.return_value = mock.Mock(dataSource=episode)
        with (
            mock.patch.object(episodes.version_menu, 'choose', return_value=False),
            mock.patch.object(episodes.dropdown, 'showDropdown', return_value={'key': episode.media[0]}),
        ):
            episodes.EpisodesWindow.mediaButtonClicked(window)
        self.assertEqual(version_state.saved(episode, '').get('item'), '1')

    def test_search_dedupe_keeps_people_when_search_version_grouping_disabled(self):
        from xml.etree import ElementTree as ET
        from plexnet import plexobjects

        ranking.save(self.server, {'ungrouped': ['search']})
        p1 = plexobjects.PlexObject(
            ET.Element('Directory', type='tag', id='1', tag='Actor', tagKey='k1'), server=self.server
        )
        p2 = plexobjects.PlexObject(
            ET.Element('Directory', type='tag', id='2', tag='Actor', tagKey='k1'), server=self.server
        )
        movies = [self.movie('1'), self.movie('2')]
        rows = search.dedupeResults([hub('actor', [p1, p2]), hub('movie', movies)])
        self.assertEqual(len(rows[0].items), 1)
        self.assertEqual(rows[1].items, movies)

    def test_duplicate_only_pages_keep_a_usable_load_more_tile(self):
        from lib import version_groups
        from lib.windows import home
        from .home_fixture import RowsTestCase, Hub, HOME, Value, film, rows

        for rail, count in ((False, 1), (True, 5)):
            with self.subTest(rail=rail):
                case = RowsTestCase()
                case.setUp()
                self.addCleanup(case.doCleanups)
                win = case.win
                win.hasRail = rail
                win.markActiveSection = mock.Mock()
                row = Hub('home.movies.recent', 'Recent', [film(1)], more=True)
                win.sectionHubs[None] = rows(row)
                win.showHubs(HOME)
                control = win.hubControls[0]
                version_groups.home(row, [self.movie('1')], False)
                row.offset = Value('0')
                row.extend = lambda start, size: [self.movie(str(start + 1))]
                win._loadHubPage(control, control.items[-1])
                with mock.patch.object(home.panel_colors, 'warm'), mock.patch.object(home.panel_colors, 'warmLater'):
                    for i in range(count):
                        requests = [task for task in case.queued if isinstance(task, home.ExtendHubTask)]
                        requests[i].run()
                self.assertTrue(control.items[-1].getProperty('is.end'))
                win._loadHubPage(control, control.items[-1])
                self.assertEqual(len(case.extends()), count + 1)

    def test_silo_next_up_and_cloned_slots_and_empty_page_cap(self):
        from lib import version_groups as groups
        from lib.windows.home import HomeWindow

        silo_hub = mock.Mock(hubIdentifier='silo.1.next_up', key='/silo/next_up', is_watchlist=False)
        self.assertEqual(groups.area_for(silo_hub, False), 'home')

        a, b = self.movie('1'), self.movie('2')
        a.guids = [mock.Mock(id='imdb://tt1234567')]
        grouped = groups.card([a, b])
        self.assertEqual(grouped.guids, a.guids)

        win = HomeWindow.__new__(HomeWindow)
        win.hasRail = False
        win.isResumeRow = mock.Mock(return_value=False)
        win._loadHubPage = mock.Mock()
        row = mock.Mock(hubIdentifier='home.movies.recentlyadded', key='/hubs', is_watchlist=False)
        row.more.asBool.return_value = True
        groups.home(row, [a], False)
        control = mock.Mock()
        control.items = [mock.Mock(), mock.Mock()]
        control.size.return_value = 2
        win.hubControls = [control]
        for _ in range(7):
            win._showHub(row, hubitems=[b], index=0)
        self.assertEqual(win._loadHubPage.call_count, 4)
