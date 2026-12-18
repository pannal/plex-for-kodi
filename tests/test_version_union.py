"""A generated series list may fill gaps only from a verified edition and episode order."""

from unittest import mock
from xml.etree import ElementTree as ET
from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib import version_tv, version_ranking
from lib.windows import version_show
from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film


class UnionTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.server = mock.Mock(sourceType='plex', uuid='tv')
        self.show = self.series('a')
        self.other = self.series('b')

    def series(self, key):
        return video.Show(
            ET.Element(
                'Directory',
                type='show',
                guid='plex://show/g',
                ratingKey=key,
                librarySectionID=key,
                librarySectionTitle='Library ' + key,
            ),
            server=self.server,
        )

    def episode(self, show, n, season=1, identity=None, end=None):
        node = film(str(show.ratingKey) + str(n), identity or 'plex://episode/' + str(n))
        node.attrib.update(
            type='episode',
            grandparentRatingKey=str(show.ratingKey),
            parentIndex=str(season),
            index=str(n),
            librarySectionID=str(show.ratingKey),
        )
        node[0].set('videoResolution', '4k' if show is self.other else '1080')
        if end:
            node.set('indexEnd', str(end))
        return video.Episode(node, server=self.server)

    def test_season_preference_stays_with_its_show_edition_and_order(self):
        from lib import version_sources

        manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='tv')
        self.show.set('editionTitle', 'Broadcast')
        self.show.set('episodeOrdering', 'aired')
        first = self.episode(self.show, 1)
        version_tv.attach(self.show, [(self.show, [first])])
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            version_tv.prefer(version_sources.sources(first)[0])
            for edition, order, expected in (
                ('Broadcast', 'aired', True),
                ('Extended', 'aired', False),
                ('Broadcast', 'dvd', False),
            ):
                with self.subTest(edition=edition, order=order):
                    self.other.set('editionTitle', edition)
                    self.other.set('episodeOrdering', order)
                    next_episode = self.episode(self.other, 2)
                    version_tv.attach(self.other, [(self.other, [next_episode])])
                    self.assertEqual(bool(version_tv.preferences(next_episode)), expected)

    def test_picking_another_series_edition_does_not_overwrite_the_original_preference(self):
        from plexnet import versions

        manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='tv')
        self.other.set('editionTitle', 'Extended')
        first, second = self.episode(self.show, 1), self.episode(self.other, 1)
        entries = [(self.show, [first]), (self.other, [second])]
        version_tv.attach(self.show, entries)
        version_tv.attach(self.other, [entries[1]])
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_show, 'showOptionsDialog', side_effect=[0, 1]),
        ):
            window = mock.Mock(mediaItem=self.show, showVersions=(versions.scope(self.show), entries, False))
            window.subItemListControl.getSelectedItem.return_value = None
            version_show.choose(window)
            version_show.choose(window)
            window.openItem.assert_called_once_with(item=self.other)
            self.assertEqual(version_tv.preferences(first)[0]['library'], 'a')
            self.assertEqual(version_tv.preferences(second)[0]['library'], 'b')

    def test_picker_identifies_an_alternate_order_before_opening_it(self):
        from plexnet import versions

        self.show.set('episodeOrdering', 'aired')
        self.other.set('episodeOrdering', 'dvd')
        entries = [(show, [self.episode(show, 1)]) for show in (self.show, self.other)]
        window = mock.Mock(mediaItem=self.show, showVersions=(versions.scope(self.show), entries, False))
        window.subItemListControl.getSelectedItem.return_value = None
        with mock.patch.object(version_show, 'showOptionsDialog', return_value=1) as dialog:
            version_show.choose(window)
            labels = str(dialog.call_args.args[1])
            self.assertIn('aired', labels)
            self.assertIn('dvd', labels)
            window.openItem.assert_called_once_with(item=self.other)

    def test_continue_watching_keeps_conflicting_episode_ranges_separate(self):
        from lib import version_groups

        def row(show, number=1, end=None):
            ep = self.episode(show, number, identity='plex://episode/shared', end=end)
            ep.set('grandparentGuid', 'plex://show/shared')
            return ep

        first = row(self.show)
        self.assertEqual(len(version_groups.group([first, row(self.other)], 'continue')), 1)
        for conflict in (row(self.other, 2), row(self.other, end=2)):
            self.assertEqual(version_groups.group([first, conflict], 'continue'), [first, conflict])

    def test_same_episode_number_in_another_order_keeps_its_own_file_and_progress(self):
        from lib import version_progress, version_sources, version_state

        manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='tv')
        self.show.set('episodeOrdering', 'aired')
        self.other.set('episodeOrdering', 'dvd')
        first, other = self.episode(self.show, 1), self.episode(self.other, 1)
        version_tv.attach(self.show, [(self.show, [first])])
        version_tv.attach(self.other, [(self.other, [other])])
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            version_state.remember(version_sources.sources(first)[0], True)
            version_progress.record(first, 90000)
            self.assertTrue(version_state.saved(first, ''))
            self.assertEqual(version_progress.local(first, '')['offset'], 90000)
            self.assertFalse(version_state.saved(other, ''))
            self.assertFalse(version_progress.local(other, ''))

    def test_shared_episode_id_cannot_transfer_resume_to_double_episode(self):
        from lib import version_progress

        manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='tv')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            first = self.episode(self.show, 1)
            single = self.episode(self.other, 1)
            double = self.episode(self.other, 1, end=2)
            for item in (first, single, double):
                item.set('grandparentGuid', 'plex://show/shared')
            version_progress.record(first, 90000)
            self.assertEqual(version_progress.local(single, '')['offset'], 90000)
            self.assertFalse(version_progress.local(double, ''))

    def test_jellyfin_episode_listing_preserves_external_ids_for_gaps(self):
        from jellynet import detail
        from .jellynet_items import episode, jid, make_server, page, series

        def listing(series_id, numbers):
            def reply(params):
                ids = 'ProviderIds' in params['fields'].split(',')
                return page(
                    [
                        episode(
                            jid(series_id + n),
                            jid(series_id),
                            jid(series_id + 5),
                            n,
                            ProviderIds={'Tvdb': str(100 + n)} if ids else {},
                        )
                        for n in numbers
                    ]
                )

            return reply

        server, _ = make_server(
            {
                f'GET /Shows/{jid(10)}/Episodes': listing(10, [1, 3]),
                f'GET /Shows/{jid(20)}/Episodes': listing(20, [1, 2, 3]),
            }
        )
        shows = [
            video.Show(detail.detailElement(series(jid(i), ProviderIds={'Tvdb': '100'})), server=server)
            for i in (10, 20)
        ]
        version_tv.attach(shows[0], [(show, show.all()) for show in shows])
        self.assertEqual([ep.index.asInt() for ep in version_tv.season_items(shows[0], 1)], [1, 2, 3])

    def test_duplicate_gap_does_not_prove_matching_order(self):
        original = [self.episode(self.show, 1)]
        extra = self.episode(self.other, 2)
        self.assertEqual(version_tv.fill_gaps(original, [extra, extra]), original)

    def test_gap_filling_rejects_different_anchor_or_inserted_edition(self):
        for anchor, extra in [('Extended', 'Extended'), ('Original', 'Extended')]:
            first = self.episode(self.show, 1)
            first.set('editionTitle', 'Original')
            copy, missing = [self.episode(self.other, n) for n in (1, 2)]
            copy.set('editionTitle', anchor)
            missing.set('editionTitle', extra)
            version_tv.attach(self.show, [(self.show, [first]), (self.other, [copy, missing])])
            self.assertEqual(version_tv.season_items(self.show, 1), [first])

    def test_reload_after_library_disappears_discards_previous_union(self):
        original = (self.show, [self.episode(self.show, 1)])
        second = (self.other, [self.episode(self.other, 1), self.episode(self.other, 2)])
        version_tv.attach(self.show, [original, second])
        version_tv.attach(self.show, [original])
        self.assertIsNone(version_tv.season_items(self.show, 1))

    def test_show_queue_includes_a_gap_even_if_the_source_season_was_watched(self):
        old = self.episode(self.show, 1)
        old.set('viewCount', 1)
        next_season = self.episode(self.show, 3, season=2)
        extra = self.episode(self.other, 2)
        version_tv.attach(
            self.show, [(self.show, [old, next_season]), (self.other, [self.episode(self.other, 1), extra])]
        )
        self.assertEqual(version_tv.season_items(self.show, 1), [old, extra])
        self.assertFalse(extra.isWatched)
        queue = version_tv.queue(self.show, [next_season], unwatched=True)
        self.assertEqual([e.ratingKey for e in queue], ['b2', 'a3'])
        self.assertEqual(version_tv.queue(self.show, [next_season]), [next_season])

    def test_a_deleted_episode_leaves_the_merged_season(self):
        from lib.windows import busy, episodes
        from .test_delete_dismiss import Rows

        version_tv.attach(
            self.show,
            [
                (self.show, [self.episode(self.show, 1), self.episode(self.show, 3)]),
                (self.other, [self.episode(self.other, 1), self.episode(self.other, 2)]),
            ],
        )
        gap = version_tv.season_items(self.show, '1')[1]
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.episodeListControl = Rows(
            [mock.Mock(dataSource=gap, pos=mock.Mock(return_value=0), getProperty=mock.Mock(return_value='')), None]
        )
        win.season = mock.MagicMock()
        win.season.leafCount.asInt.return_value = 2
        win.show_ = self.show
        with mock.patch.object(busy.BusyWindow, 'create'), mock.patch.object(gap, 'delete', return_value=True):
            self.assertTrue(win._delete())
        # the paginator's next page (EpisodesPaginator.getData()) doesn't bring it back
        self.assertEqual([i.ratingKey for i in version_tv.season_items(self.show, '1')], ['a1', 'a3'])

    def test_an_unwatched_queue_keeps_a_gap_in_progress_and_skips_one_finished_here(self):
        from lib import version_progress

        started, finished = self.episode(self.other, 2), self.episode(self.other, 3)
        started.set('viewOffset', 600000)
        for ep in (started, finished):
            ep.set('duration', 1800000)
        manager = mock.Mock(_currentServerUUID='tv', _currentUserID='viewer')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            version_tv.attach(
                self.show,
                [
                    (self.show, [self.episode(self.show, 1), self.episode(self.show, 4)]),
                    (self.other, [self.episode(self.other, 1), started, finished]),
                ],
            )
            # played to the end in this show's window: its listing row still says unwatched
            version_progress.record(finished, True)
            finished.set('viewCount', 0)
            queue = version_tv.queue(self.show, [self.episode(self.show, 4)], unwatched=True)
        self.assertEqual([e.ratingKey for e in queue], ['b2', 'a4'])

    def test_a_single_library_show_queue_uses_the_shows_saved_preference(self):
        from lib import version_state

        self.show.set('episodeOrdering', 'tvdbDvd')
        wanted = {'resolution': '4k'}
        manager = mock.Mock(_currentServerUUID='tv', _currentUserID='viewer')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            # saved on the show screen: keyed by the show's edition and episode order
            version_state.put(self.show, 'tv', version_tv.preference_key(self.show, '*'), wanted)
            queue = version_tv.queue(self.show, [self.episode(self.show, 1)])
            self.assertEqual(version_tv.preferences(queue[0]), [wanted])

    def test_missing_episode_from_verified_matching_order_in_both_list_and_queue(self):
        opening = [self.episode(self.show, n) for n in (1, 3)]
        second = [self.episode(self.other, n) for n in (1, 2)]
        entries = [(self.show, opening), (self.other, second)]
        version_tv.attach(self.show, entries)
        self.assertEqual([i.ratingKey for i in version_tv.season_items(self.show, '1')], ['a1', 'b2', 'a3'])
        self.assertEqual([i.ratingKey for i in version_tv.queue(self.show, opening)], ['a1', 'b2', 'a3'])
        self.assertIn('4K available for 2 of 3 episodes', str(version_show.options(entries, '1')))
        version_ranking.save(self.server, {'ungrouped': ['show']})
        self.assertIsNone(version_tv.season_items(self.show, '1'))
        self.assertEqual(version_tv.queue(self.show, opening), opening)

    def test_alternate_orders_editions_specials_and_double_episodes_do_not_fill_a_false_gap(self):
        first = [self.episode(self.show, 1), self.episode(self.show, 3, end=4)]
        same = self.episode(self.other, 1)
        for candidate in (
            [self.episode(self.other, 2, '1', 'plex://episode/1')],
            [same, self.episode(self.other, 4)],
            [same, self.episode(self.other, 2, 0)],
            [same, self.episode(self.other, 2, identity='local://whatever')],
        ):
            version_tv.attach(self.show, [(self.show, first), (self.other, candidate)])
            self.assertEqual(version_tv.queue(self.show, first), first)
        self.other.set('editionTitle', 'Alternate')
        version_tv.attach(self.show, [(self.show, first), (self.other, [same, self.episode(self.other, 2)])])
        self.assertEqual(version_tv.queue(self.show, first), first)

    def test_cross_show_episode_ids_alone_are_insufficient_for_play_next(self):
        from lib import version_sources

        self.server.sourceType = 'jellyfin'
        first = self.episode(self.show, 1)
        second = self.episode(self.other, 1)
        self.assertFalse(version_sources.same_episode(first, second))
        version_tv.attach(self.show, [(self.show, [first]), (self.other, [second])])
        self.assertTrue(version_sources.same_episode(first, second))
        second.set('indexEnd', 2)
        self.assertFalse(version_sources.same_episode(first, second))

    def test_paginator_uses_the_same_gap_as_generated_queues(self):
        from lib.windows.episodes import EpisodesPaginator

        version_tv.attach(
            self.show,
            [
                (self.show, [self.episode(self.show, 1), self.episode(self.show, 3)]),
                (self.other, [self.episode(self.other, 1), self.episode(self.other, 2)]),
            ],
        )
        season = mock.Mock(index='1')
        pager = EpisodesPaginator(mock.Mock(), parent_window=mock.Mock(show_=self.show, season=season), leaf_count=2)
        self.assertEqual(pager.leafCount, 3)
        self.assertEqual([row.ratingKey for row in pager.getData(1, 2)], ['b2', 'a3'])
        season.episodes.assert_not_called()

    def test_paging_keeps_the_season_it_was_counted_from(self):
        from lib.windows.episodes import EpisodesPaginator

        season = mock.Mock(index='1')
        own = [self.episode(self.show, 1), self.episode(self.show, 3)]
        season.episodes.side_effect = lambda offset, limit: own[offset : offset + limit]
        # the screen opened before discovery found the other library's copy: the server's own season, counted
        pager = EpisodesPaginator(mock.Mock(), parent_window=mock.Mock(show_=self.show, season=season), leaf_count=2)
        version_tv.attach(self.show, [(self.show, own), (self.other, [self.episode(self.other, n) for n in (1, 2)])])
        self.assertEqual(pager.getData(0, pager.leafCount), own)

    def test_plex_detail_checks_parent_editions_before_accepting_episode_guids(self):
        from lib import version_sources
        from .test_version_sources import response

        a = self.episode(self.show, 1)
        b = self.episode(self.other, 1)

        def find():
            self.server.query.side_effect = [response(b.data), response(self.show.data, self.other.data)]
            with mock.patch.object(version_sources, 'plex_matches', return_value=['a1', 'b1']):
                return [s.item.ratingKey for s in version_sources.discover(a)]

        self.assertEqual(find(), ['a1', 'b1'])
        self.other.data.set('editionTitle', 'Different order')
        self.assertEqual(find(), ['a1'])

    def gap_in_a_fresh_queue(self, unwatched):
        version_tv.attach(
            self.show,
            [
                (self.show, [self.episode(self.show, 1), self.episode(self.show, 3)]),
                (self.other, [self.episode(self.other, 1), self.episode(self.other, 2)]),
            ],
        )
        self.assertEqual([e.ratingKey for e in version_tv.season_items(self.show, '1')], ['a1', 'b2', 'a3'])
        # the library gained episode 2 after the show opened
        fresh = [self.episode(self.show, n) for n in (1, 2, 3)]
        return [e.ratingKey for e in version_tv.queue(self.show, fresh, unwatched=unwatched)]

    def test_an_episode_added_after_discovery_is_not_queued_beside_the_cached_gap_copy(self):
        self.assertEqual(self.gap_in_a_fresh_queue(unwatched=True), ['a1', 'a2', 'a3'])
        self.assertEqual(self.gap_in_a_fresh_queue(unwatched=False), ['a1', 'a2', 'a3'])

    def test_one_identity_at_two_new_episode_numbers_rejects_the_candidate_listing(self):
        original = [self.episode(self.show, 1), self.episode(self.show, 3)]
        extra = [self.episode(self.other, 1), self.episode(self.other, 2, identity='plex://episode/9')]
        extra.append(self.episode(self.other, 4, identity='plex://episode/9'))
        version_tv.attach(self.show, [(self.show, original), (self.other, extra)])
        self.assertEqual([e.ratingKey for e in version_tv.season_items(self.show, '1')], ['a1', 'a3'])

    def test_a_manual_pick_from_another_library_is_not_reported_as_the_preferred_one_unavailable(self):
        from lib import version_sources, version_state
        from lib.windows import version_menu

        first, copy = self.episode(self.show, 1), self.episode(self.other, 1)
        for ep in (first, copy):
            version_sources.bind_series(ep, self.show)
        manager = mock.Mock(_currentServerUUID='tv', _currentUserID='viewer')
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_menu, 'direct', return_value=copy),
            mock.patch('lib.util.showNotification') as notice,
        ):
            version_state.put(first, 'tv', version_tv.preference_key(first, '1'), {'library': 'a'})
            version_tv.resolve(first)
            self.assertEqual(notice.call_count, 1)  # the automatic fallback is told
            version_state.remember(version_sources.sources(copy)[0], True)
            version_tv.resolve(first)
        self.assertEqual(notice.call_count, 1)  # the viewer's own pick is not
