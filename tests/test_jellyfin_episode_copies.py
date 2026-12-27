"""Episode identity must survive opening either Jellyfin library."""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from jellynet import detail, home
from plexnet import video
from lib import version_groups, version_progress, version_sources, version_state
from .base import KodiTestCase, ensure_plex_interface
from .jellynet_items import episode, jid, make_server, media_source, page, series, video_stream, view


class JellyfinCopiesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.manager = mock.Mock(_currentUserID='viewer')
        self.enterContext(mock.patch.object(ensure_plex_interface(), 'playbackManager', self.manager))

    def jelly(self, other_order='Aired', lookup=True, order='Aired'):
        shows = self.shows = [series(jid(i), ProviderIds={'Tvdb': '100'}, DisplayOrder=order) for i in (10, 20)]
        shows[1]['DisplayOrder'] = other_order
        eps = [
            episode(
                jid(i + 1),
                jid(i),
                jid(i + 2),
                1,
                ProviderIds={'Tvdb': '101'},
                MediaSources=[media_source(str(i), [video_stream(0)])],
            )
            for i in (10, 20)
        ]

        def items(params):
            if 'ids' in params:
                rows = shows if lookup and params.get('includeItemTypes') == 'Series' else eps
                return page([e for e in rows if e['Id'] in params['ids']])
            if params['includeItemTypes'] == 'Series':
                return page([shows[0] if params['parentId'] == jid(1) else shows[1]])
            return page([e for e in eps if e['SeriesId'] == params['parentId']])

        server, _ = make_server(
            {
                'GET /UserViews': page([view(jid(i), 'TV' + str(i), 'tvshows') for i in (1, 2)]),
                'GET /Items': items,
                'GET /Shows/NextUp': page(eps),
                **{f'GET /Shows/{jid(i)}/Episodes': page([e for e in eps if e['SeriesId'] == jid(i)]) for i in (10, 20)},
            }
        )
        self.manager._currentServerUUID = server.uuid
        return server, eps

    def test_next_up_checks_display_order_without_opening_an_episode(self):
        for order, expected in [('Aired', 1), ('DVD', 2), ('', 2)]:
            with self.subTest(order=order):
                server, _ = self.jelly(order)
                hub = home._nextUpHub(server.client, 10)
                rows = [video.Episode(e, server=server) for e in hub]
                self.assertEqual(len(version_groups.split(rows)), expected)

    def test_a_cancelled_index_read_is_not_kept_as_complete(self):
        from jellynet import discovery_index

        shows = [series(jid(i), ProviderIds={'Tvdb': str(i)}) for i in (10, 20)]

        def items(params):
            start = int(params['startIndex'])
            return page(shows[start : start + 1], total=2)

        server, _ = make_server({'GET /Items': items})
        self.manager._currentServerUUID = server.uuid
        show = video.Show(detail.detailElement(shows[0]), server=server)
        # cancelled after the first page, live again by the time the read returns: a lookup's stale() isn't one-way
        answers = iter([False, False, True, False])
        discovery_index.index(show, 'Series', {jid(1): 'TV'}, lambda: next(answers, False))
        rows = discovery_index.index(show, 'Series', {jid(1): 'TV'}, lambda: False)
        self.assertEqual(sorted(rows), [jid(10), jid(20)])

    def test_a_listed_episode_takes_the_series_key_full_discovery_gives(self):
        from jellynet import discovery_index

        for order in ('Aired', ''):  # '' is Jellyfin's default order, sent like any other (DtoService)
            with self.subTest(order=order):
                server, eps = self.jelly(other_order=order, order=order)
                opened = video.Episode(detail.detailElement(eps[0]), server=server)
                version_sources.discover(opened)
                # a list showing only the other library's copy, from the index that discovery published
                listed = video.Episode(detail.detailElement(eps[1]), server=server)
                discovery_index.bind_cached([listed], version_sources.compatible)
                self.assertEqual(listed.get('versionSeries'), opened.versionSeries)
                hub = home._nextUpHub(server.client, 10)
                self.assertEqual({e.get('versionSeries') for e in hub}, {opened.versionSeries})

    def test_see_more_groups_listed_episodes_that_arrive_in_separate_chunks(self):
        server, eps = self.jelly()
        version_sources.discover(video.Episode(detail.detailElement(eps[0]), server=server))
        listed = [video.Episode(detail.detailElement(e), server=server) for e in eps]
        pages = version_groups.PagedCards(2)
        self.assertEqual(len(pages.update(0, listed[:1])), 2)
        shown = pages.update(1, listed[1:])
        self.assertEqual(len(shown), 1)
        self.assertEqual(len(shown[0].searchCopies), 2)
        # the same two rows in the other order group alike
        again = version_groups.PagedCards(2)
        again.update(1, [video.Episode(detail.detailElement(eps[1]), server=server)])
        self.assertEqual(len(again.update(0, [video.Episode(detail.detailElement(eps[0]), server=server)])), 1)

    def test_a_listed_episode_without_provider_ids_still_finds_the_verified_copy(self):
        server, eps = self.jelly()
        bare = {key: value for key, value in eps[0].items() if key != 'ProviderIds'}
        opened = video.Episode(detail.detailElement(bare), server=server)
        # the discovery index verified the other library's episode by the IDs it lists
        found = version_sources.discover(opened)
        self.assertEqual(sorted({str(s.item.ratingKey) for s in found}), sorted([eps[0]['Id'], eps[1]['Id']]))

    def test_a_series_choice_made_on_either_copy_reaches_its_episodes(self):
        from lib import version_tv
        from lib.windows import kodigui, version_show

        server, eps = self.jelly()

        def choose(dto, picked):
            show = video.Show(detail.detailElement(dto), server=server)
            window = mock.Mock(mediaItem=show, fromWatchlist=False, tasks=[], _writeGuard=kodigui.WriteGuard())
            version_show.load(window)
            window.postpone_simple.call_args.args[0]()
            window.subItemListControl.getSelectedItem.return_value = None
            with mock.patch.object(version_show, 'showOptionsDialog', return_value=picked):
                version_show.choose(window)

        episode = video.Episode(detail.detailElement(eps[0]), server=server)
        version_sources.discover(episode)  # its series key: the lowest copy's ID
        choose(self.shows[0], 0)
        self.assertTrue(version_tv.preferences(episode))
        # Automatic on the other library's copy of the show
        choose(self.shows[1], ('auto', '*'))
        self.assertEqual(version_tv.preferences(episode), [])

    def test_next_up_reads_a_choice_saved_under_a_series_earlier_key(self):
        server, eps = self.jelly()
        b = video.Episode(detail.detailElement(eps[1]), server=server)
        b.versionSeries = str(b.grandparentRatingKey)
        b.versionShowOrder = 'Aired'
        old = version_sources.sources(b)[0]
        version_state.remember(old, True)  # keyed by its own library's series, as earlier lookups did
        hub = home._nextUpHub(server.client, 10)
        row = next(video.Episode(e, server=server) for e in hub if e.get('ratingKey') == str(b.ratingKey))
        self.assertEqual(row.versionSeries, jid(10))
        self.assertEqual(version_state.saved(row, old.edition_id).get('item'), str(b.ratingKey))

    def test_legacy_choice_is_read_only_for_verified_series_and_can_be_cleared(self):
        server, eps = self.jelly()
        a, b = [video.Episode(detail.detailElement(e), server=server) for e in eps]
        b.versionSeries = str(b.grandparentRatingKey)
        b.versionShowOrder = 'Aired'
        old = version_sources.sources(b)[0]
        version_state.remember(old, True)
        choices = version_sources.discover(a)
        self.assertEqual(version_state.saved(a, old.edition_id).get('item'), str(b.ratingKey))
        self.manager._currentUserID = 'someone else'
        self.assertFalse(version_state.saved(a, old.edition_id))
        self.manager._currentUserID = 'viewer'
        version_state.remember(choices[0], False)
        self.assertFalse(version_state.saved(a, old.edition_id))

    def test_next_up_groups_verified_jellyfin_episode_copies(self):
        server, eps = self.jelly(lookup=False)
        hub = home._nextUpHub(server.client, 10)
        rows = [video.Episode(e, server=server) for e in hub]
        self.assertEqual(len(version_groups.split(rows)), 2)
        self.assertEqual(len(version_sources.discover(video.Episode(detail.detailElement(eps[0]), server=server))), 2)
        cards = version_groups.home(
            mock.Mock(hubIdentifier=hub.get('hubIdentifier'), key=hub.get('key'), is_watchlist=False),
            rows,
            False,
        )
        self.assertEqual(hub.get('hubIdentifier'), 'jellyfin.home.nextup')
        self.assertEqual(len(cards), 1)

    def test_jellyfin_manual_pick_survives_opening_the_other_library(self):
        server, eps = self.jelly()
        a, b = [video.Episode(detail.detailElement(e), server=server) for e in eps]
        one = version_sources.discover(a)
        self.assertEqual(len(one), 2)
        version_state.remember(one[0], True)
        two = version_sources.discover(b)
        self.assertEqual(len(two), 2)
        saved = version_state.saved(b, two[0].edition_id)
        self.assertEqual(saved.get('item'), str(a.ratingKey))

    def test_jellyfin_resume_survives_opening_the_other_library(self):
        server, eps = self.jelly()
        a, b = [video.Episode(detail.detailElement(e), server=server) for e in eps]
        one = version_sources.discover(a)
        self.assertEqual(len(one), 2)
        version_progress.record(one[1].item, 90000)
        repeat = version_sources.discover(video.Episode(detail.detailElement(eps[0]), server=server))
        version_progress.reconcile(repeat)
        self.assertEqual(repeat[1].item.viewOffset.asInt(), 90000)
        two = version_sources.discover(b)
        self.assertEqual(len(two), 2)
        version_progress.reconcile(two)
        self.assertEqual(b.viewOffset.asInt(), 90000)
