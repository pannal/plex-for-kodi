"""Jellyfin copy lookups: conflicting IDs stay apart, a failed or cancelled lookup leaves nothing behind."""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from jellynet import detail, discovery_index, home
from plexnet import video
from lib import version_groups, version_sources
from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import FakeResponse
from .jellynet_items import episode, jid, make_server, media_source, movie, page, series, view

LAYOUT = ('', 'Aired')


def row(**ids):
    return (ids, 'section', LAYOUT)


class CopyFixesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.manager = mock.Mock(_currentUserID='viewer')
        self.enterContext(mock.patch.object(ensure_plex_interface(), 'playbackManager', self.manager))

    def movies(self, second='tt2'):
        rows = [
            movie(jid(i), ProviderIds=ids, MediaSources=[media_source(str(i), [])])
            for i, ids in (
                (10, {'Tmdb': '42'}),
                (20, {'Tmdb': '42', 'Imdb': 'tt1'}),
                (30, {'Tmdb': '42', 'Imdb': second}),
            )
        ]

        def items(params):
            if 'ids' in params:
                return page([m for m in rows if m['Id'] in params['ids']])
            return page(rows)

        server, _ = make_server({'GET /UserViews': page([view(jid(1), 'Movies', 'movies')]), 'GET /Items': items})
        self.manager._currentServerUUID = server.uuid
        return server, rows

    def shows(self, count=3, orders=None, tvdb=None):
        shows = [
            series(
                jid(10 * (i + 1)),
                ProviderIds={'Tvdb': (tvdb or ['100'] * count)[i]},
                DisplayOrder=(orders or ['Aired'] * count)[i],
            )
            for i in range(count)
        ]
        eps = [
            episode(
                jid(s['Id'] and int(s['Id'], 16) + 1),
                s['Id'],
                jid(int(s['Id'], 16) + 2),
                1,
                ProviderIds={'Tvdb': '101'},
                MediaSources=[media_source(str(int(s['Id'], 16)), [])],
            )
            for s in shows
        ]
        self.nextup = eps

        def items(params):
            if 'ids' in params:
                rows = shows if params.get('includeItemTypes') == 'Series' else eps
                return page([r for r in rows if r['Id'] in params['ids']])
            if params['includeItemTypes'] == 'Series':
                return page([shows[int(params['parentId'], 16) - 1]])
            return page([e for e in eps if e['SeriesId'] == params['parentId']])

        server, _ = make_server(
            {
                'GET /UserViews': page([view(jid(i + 1), 'TV' + str(i), 'tvshows') for i in range(count)]),
                'GET /Items': items,
                'GET /Shows/NextUp': lambda params: page(self.nextup),
            }
        )
        self.manager._currentServerUUID = server.uuid
        return server, eps

    def test_a_sparse_show_does_not_give_two_conflicting_shows_one_key(self):
        shows = {'1': row(tmdb='5'), '2': row(tmdb='5', imdb='x'), '3': row(tmdb='5', imdb='y')}
        for opened in shows:
            with self.subTest(opened=opened):
                self.assertEqual(discovery_index.series_keys(shows, opened, version_sources.compatible), ())

    def test_shows_that_agree_share_one_key_whichever_is_opened(self):
        shows = {'1': row(tmdb='5'), '2': row(tmdb='5', imdb='x'), '3': row(tmdb='5', imdb='x')}
        for opened in shows:
            with self.subTest(opened=opened):
                keys = discovery_index.series_keys(shows, opened, version_sources.compatible)
                self.assertEqual(keys, ('1', '2', '3'))

    def test_movies_with_conflicting_ids_are_not_offered_as_copies_of_a_sparse_one(self):
        server, rows = self.movies()
        opened = video.Movie(detail.detailElement(rows[0]), server=server)
        self.assertEqual(len(version_sources.discover(opened)), 1)

    def test_movies_whose_ids_agree_are_still_copies_of_a_sparse_one(self):
        server, rows = self.movies(second='tt1')
        opened = video.Movie(detail.detailElement(rows[0]), server=server)
        self.assertEqual(len(version_sources.discover(opened)), 3)

    def test_episodes_of_shows_with_another_episode_order_are_not_copies(self):
        server, eps = self.shows(count=2, orders=['Aired', 'DVD'])
        opened = video.Episode(detail.detailElement(eps[0]), server=server)
        self.assertEqual(len(version_sources.discover(opened)), 1)

    def test_an_index_that_stops_short_of_its_total_is_not_kept(self):
        listed = [series(jid(i), ProviderIds={'Tvdb': str(i)}) for i in (10, 20, 30)]
        state = {'up': False}

        def items(params):
            start = int(params['startIndex'])
            if state['up']:
                return page(listed[start:], total=3)
            return page(listed[:2], total=3) if start == 0 else FakeResponse(204)

        server, _ = make_server({'GET /Items': items})
        self.manager._currentServerUUID = server.uuid
        show = video.Show(detail.detailElement(listed[0]), server=server)
        with self.assertRaises(ConnectionError):
            discovery_index.index(show, 'Series', {jid(1): 'TV'}, lambda: False)
        state['up'] = True
        rows = discovery_index.index(show, 'Series', {jid(1): 'TV'}, lambda: False)
        self.assertEqual(sorted(rows), [jid(10), jid(20), jid(30)])

    def test_an_empty_library_is_still_a_complete_index(self):
        server, _ = make_server({'GET /Items': page([])})
        self.manager._currentServerUUID = server.uuid
        show = video.Show(detail.detailElement(series(jid(10))), server=server)
        self.assertEqual(discovery_index.index(show, 'Series', {jid(1): 'TV'}, lambda: False), {})

    def test_a_lookup_cancelled_during_its_last_request_changes_nothing(self):
        server, rows = self.movies(second='tt1')
        opened = video.Movie(detail.detailElement(rows[0]), server=server)
        state = {'cancelled': False}
        route = server.client.session.routes['GET /Items']

        def items(params):
            answer = route(params)
            state['cancelled'] = state['cancelled'] or 'ids' in params
            return answer

        server.client.session.routes['GET /Items'] = items
        with mock.patch.object(server, '_rememberItem') as remember:
            found = discovery_index.matches(
                opened, version_sources.external_ids(opened), lambda: state['cancelled'], version_sources.compatible
            )
        self.assertEqual(found, [])
        remember.assert_not_called()

    def test_next_up_skips_a_null_row(self):
        server, eps = self.shows(count=1)
        self.nextup = [eps[0], None]
        hub = home._nextUpHub(server.client, 10)
        self.assertEqual(len(hub), 1)
        answer = home.rowItems(server.client, 'nextup')
        self.assertEqual(len(answer), 1)

    def test_next_up_links_copies_of_a_show_that_list_different_episodes(self):
        # the rig, 2026-12-16: each copy of a show lists its own next episode, which shares no ID with the other's
        for tvdb, linked in ((['100', '100'], {jid(10)}), (['100', '200'], {''})):
            with self.subTest(tvdb=tvdb):
                server, eps = self.shows(count=2, tvdb=tvdb)
                eps[1].update(IndexNumber=2, ProviderIds={'Tvdb': '102'})
                hub = home._nextUpHub(server.client, 10)
                rows = [video.Episode(e, server=server) for e in hub]
                self.assertEqual({str(r.get('versionSeries') or '') for r in rows}, linked)

    def test_a_next_up_page_missing_the_lowest_copy_uses_the_key_discovery_gave(self):
        server, eps = self.shows()
        version_sources.discover(video.Episode(detail.detailElement(eps[0]), server=server))  # publishes the index
        self.nextup = eps[1:]  # its page shows two of the three copies
        hub = home._nextUpHub(server.client, 10)
        rows = [video.Episode(e, server=server) for e in hub]
        self.assertEqual({r.get('versionSeries') for r in rows}, {jid(20)})
        version_groups.split(rows)
        self.assertEqual({r.get('versionSeries') for r in rows}, {jid(10)})
        self.assertEqual({r.get('versionSeriesAliases') for r in rows}, {(jid(20), jid(30))})
