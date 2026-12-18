"""
Browsing a Jellyfin library: /library/sections from GET /UserViews, the grid (/library/sections/<id>/all) with PM4K's
sorts and filters turned into GET /Items parameters, filter choices, the A-Z jump bar, the Collections tab, each
library's Recommended rows and their See more pages, admin refreshes, watched-state changes, and the answer for a path
nothing maps.
"""

from jellynet import library
from kodienv import ENV

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import (
    boxset,
    episode,
    grouped_latest,
    jid,
    make_server,
    mixed_library_latest,
    movie,
    page,
    series,
    view,
)

FILMS, TV, BOXSETS, MIXED, MUSIC = jid(90), jid(91), jid(92), jid(93), jid(94)
VIEWS = page(
    [
        view(FILMS, 'Films', 'movies', ImageTags={'Primary': 'films-tag'}),
        view(TV, 'TV', 'tvshows'),
        view(BOXSETS, 'Collections', 'boxsets'),
        view(MIXED, 'Everything'),
        view(MUSIC, 'Music', 'music'),
        {'Name': 'No id'},
    ]
)


def library_server(routes=None, version='12.4.0'):
    all_routes = {'GET /UserViews': VIEWS}
    all_routes.update(routes or {})
    server, session = make_server(all_routes, version=version)
    server.query('/library/sections')
    return server, session


class SectionsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_video_libraries_become_sections(self):
        server, _ = make_server({'GET /UserViews': VIEWS})

        root = server.query('/library/sections')

        self.assertEqual(
            [(d.get('key'), d.get('title'), d.get('type'), d.get('mixed')) for d in root],
            [
                (FILMS, 'Films', 'movie', None),
                (TV, 'TV', 'show', None),
                (BOXSETS, 'Collections', 'movie', None),
                (MIXED, 'Everything', 'movie', '1'),
            ],
        )
        self.assertEqual(root[0].get('thumb'), f'/Items/{FILMS}/Images/Primary?tag=films-tag')

    def test_section_info_names_the_library(self):
        server, session = make_server({'GET /UserViews': VIEWS})

        root = server.query(f'/library/sections/{TV}')
        server.query(f'/library/sections/{TV}')

        self.assertEqual((root.get('title1'), root.get('type'), root.get('librarySectionID')), ('TV', 'show', TV))
        self.assertEqual(len(session.asked('GET /UserViews')), 1)

    def test_section_info_for_an_unknown_library_is_bare(self):
        server, _ = make_server({'GET /UserViews': problem(500, 'Internal Server Error')})

        root = server.query(f'/library/sections/{jid(99)}')

        self.assertEqual((root.get('librarySectionID'), root.get('title1')), (jid(99), None))


class GridTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def grid(self, path, section=FILMS, items=None, total=None, version='12.4.0', **kwargs):
        server, session = library_server({'GET /Items': page(items or [movie(jid(1))], total=total)}, version=version)
        root = server.query(f'/library/sections/{section}/{path}', **kwargs)
        return root, session.asked('GET /Items')

    def test_a_film_grid_page(self):
        root, asked = self.grid('all?type=1&X-Plex-Container-Start=50&X-Plex-Container-Size=25', total=120)

        self.assertEqual((root.get('totalSize'), root.get('offset')), ('120', '50'))
        self.assertEqual(root[0].get('librarySectionID'), FILMS)
        params = asked[0]
        expected = {
            'parentId': FILMS,
            'recursive': 'true',
            'includeItemTypes': 'Movie',
            'startIndex': 50,
            'limit': 25,
            'enableUserData': 'true',
            'enableTotalRecordCount': 'true',
        }
        self.assertEqual({key: params.get(key) for key in expected}, expected)

    def test_the_library_type_decides_the_items_asked(self):
        cases = [
            (TV, 'all', 'Series'),
            (TV, 'all?type=4', 'Episode'),
            (FILMS, 'all?type=1,18', 'Movie'),
            (MIXED, 'all?type=1', 'Movie,Series'),
            (MIXED, 'all', 'Movie,Series'),
        ]
        for section, path, expected in cases:
            with self.subTest(section=section, path=path):
                _, asked = self.grid(path, section=section)
                self.assertEqual(asked[0]['includeItemTypes'], expected)

    def test_sorts(self):
        cases = [
            ('titleSort', ('SortName', 'Ascending')),
            ('titleSort:desc', ('SortName', 'Descending')),
            ('addedAt', ('DateCreated', 'Descending')),
            ('addedAt:asc', ('DateCreated', 'Ascending')),
            ('show.titleSort:asc', ('SeriesSortName', 'Ascending')),
            ('audienceRating:desc,titleSort', ('CommunityRating', 'Descending')),
            ('random', ('Random', 'Descending')),
            ('nonsense:asc', (None, None)),
        ]
        for sort, expected in cases:
            with self.subTest(sort=sort):
                _, asked = self.grid(f'all?sort={sort}')
                self.assertEqual((asked[0].get('sortBy'), asked[0].get('sortOrder')), expected)

    def test_filters(self):
        cases = [
            ('genre=Drama', {'genres': 'Drama'}),
            ('year=1999', {'years': '1999'}),
            ('contentRating=PG', {'officialRatings': 'PG'}),
            ('label=Kids', {'tags': 'Kids'}),
            ('unwatched=1', {'isPlayed': 'false'}),
            ('show.unwatchedLeaves=1', {'isPlayed': 'false'}),
            ('favorite=1', {'isFavorite': 'true'}),
            ('unwatched=0', {'isPlayed': None}),
        ]
        for query, expected in cases:
            with self.subTest(query=query):
                _, asked = self.grid(f'all?{query}')
                self.assertEqual({key: asked[0].get(key) for key in expected}, expected)

    def test_a_count_only_page_asks_for_no_items(self):
        root, asked = self.grid('all?X-Plex-Container-Size=0', items=[], total=812)

        self.assertEqual((len(root), root.get('totalSize')), (0, '812'))
        self.assertEqual(asked[0]['limit'], 0)
        self.assertNotIn('fields', asked[0])

    def test_a_collections_library_lists_its_collections(self):
        root, asked = self.grid('all', section=BOXSETS, items=[boxset(jid(70))])

        self.assertEqual((root[0].get('type'), root[0].get('subtype')), ('collection', 'movie'))
        self.assertEqual((asked[0]['includeItemTypes'], asked[0]['parentId']), ('BoxSet', BOXSETS))

    def test_the_collections_tab_on_jellyfin_12_lists_the_librarys_own(self):
        root, asked = self.grid('collections', section=TV, items=[boxset(jid(70))])

        self.assertEqual(asked[0]['parentId'], TV)
        self.assertEqual(root[0].get('subtype'), 'show')

    def test_the_collections_tab_on_jellyfin_10_11_lists_every_collection(self):
        _, asked = self.grid('all?type=18', section=TV, items=[boxset(jid(70))], version='10.11.5')

        self.assertNotIn('parentId', asked[0])
        self.assertEqual(asked[0]['includeItemTypes'], 'BoxSet')

    def test_a_failing_grid_answers_nothing(self):
        server, _ = library_server({'GET /Items': problem(500, 'Internal Server Error')})

        self.assertIsNone(server.query(f'/library/sections/{FILMS}/all'))


class SortsAndFiltersTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_the_sorts_offered(self):
        server, _ = library_server()

        root = server.query(f'/library/sections/{FILMS}/sorts')

        keys = [(d.get('key'), d.get('defaultDirection')) for d in root]
        self.assertEqual(keys[:3], [('titleSort', 'asc'), ('addedAt', 'desc'), ('originallyAvailableAt', 'desc')])
        self.assertIn(('random', 'desc'), keys)

    def test_the_filters_offered(self):
        server, _ = library_server()

        root = server.query(f'/library/sections/{FILMS}/filters')

        self.assertEqual(
            [(d.get('filter'), d.get('filterType')) for d in root],
            [
                ('unwatched', 'boolean'),
                ('favorite', 'boolean'),
                ('genre', 'string'),
                ('year', 'integer'),
                ('contentRating', 'string'),
                ('label', 'string'),
            ],
        )
        self.assertEqual(root[2].get('key'), f'/library/sections/{FILMS}/genre')

    def test_filter_choices(self):
        filters2 = {'Genres': [{'Name': 'Drama', 'Id': jid(1)}, {'Name': 'Comedy', 'Id': jid(2)}], 'Tags': ['Kids']}
        legacy = {'OfficialRatings': ['PG', 'R'], 'Years': [1999, 2024], 'Tags': ['Old tag']}
        cases = [
            ('genre', ['Drama', 'Comedy'], 'GET /Items/Filters2'),
            ('label', ['Kids'], 'GET /Items/Filters2'),
            ('contentRating', ['PG', 'R'], 'GET /Items/Filters'),
            ('year', ['1999', '2024'], 'GET /Items/Filters'),
        ]
        for key, expected, route in cases:
            with self.subTest(key=key):
                server, session = library_server({'GET /Items/Filters2': filters2, 'GET /Items/Filters': legacy})
                root = server.query(f'/library/sections/{FILMS}/{key}')
                self.assertEqual([(d.get('key'), d.get('title')) for d in root], [(v, v) for v in expected])
                asked = session.asked(route)[0]
                self.assertEqual((asked['parentId'], asked['includeItemTypes']), (FILMS, 'Movie'))

    def test_labels_fall_back_to_the_legacy_filters(self):
        server, _ = library_server({'GET /Items/Filters2': {'Tags': []}, 'GET /Items/Filters': {'Tags': ['Old tag']}})

        root = server.query(f'/library/sections/{FILMS}/label')

        self.assertEqual([d.get('title') for d in root], ['Old tag'])


class JumpBarTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    @staticmethod
    def counts(params):
        """52 titles: 2 starting with a digit, then 2 per letter, but none under Q."""
        letter = params.get('nameLessThan')
        if letter is None:
            return {'TotalRecordCount': 52, 'Items': []}
        before = 2 + 2 * (ord(letter) - ord('A'))
        if letter > 'Q':
            before -= 2
        return {'TotalRecordCount': before, 'Items': []}

    def test_counts_per_letter(self):
        server, session = library_server({'GET /Items': self.counts})

        root = server.query(f'/library/sections/{FILMS}/firstCharacter?type=1')

        buckets = [(d.get('key'), d.get('size')) for d in root]
        self.assertEqual(buckets[0], ('#', '2'))
        self.assertNotIn('Q', [key for key, _ in buckets])
        self.assertEqual(buckets[-1], ('Z', '2'))
        self.assertEqual(sum(int(size) for _, size in buckets), 52)
        self.assertTrue(all(p['limit'] == 0 for p in session.asked('GET /Items')))

    def test_a_descending_sort_reverses_the_bar(self):
        server, _ = library_server({'GET /Items': self.counts})

        root = server.query(f'/library/sections/{FILMS}/firstCharacter?sort=titleSort:desc')

        self.assertEqual(root[0].get('key'), 'Z')
        self.assertEqual(root[len(root) - 1].get('key'), '#')

    def test_counts_are_kept_per_library_and_filter(self):
        server, session = library_server({'GET /Items': self.counts})

        server.query(f'/library/sections/{FILMS}/firstCharacter')
        server.query(f'/library/sections/{FILMS}/firstCharacter?sort=titleSort:desc')
        asked_once = len(session.asked('GET /Items'))
        server.query(f'/library/sections/{FILMS}/firstCharacter?unwatched=1')

        self.assertEqual(asked_once, 27)
        self.assertEqual(len(session.asked('GET /Items')), 54)
        self.assertEqual(session.asked('GET /Items')[-1]['isPlayed'], 'false')

    def test_an_empty_library_has_no_bar(self):
        server, session = library_server({'GET /Items': page([], total=0)})

        root = server.query(f'/library/sections/{FILMS}/firstCharacter')

        self.assertEqual((len(root), len(session.asked('GET /Items'))), (0, 1))

    def test_the_collections_tab_has_no_bar(self):
        server, session = library_server()

        root = server.query(f'/library/sections/{FILMS}/firstCharacter?type=18')

        self.assertEqual((len(root), session.asked('GET /Items')), (0, []))


class RecommendedRowsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def rows_server(self, resume=None, next_up=None, latest=None):
        return library_server(
            {
                'GET /UserItems/Resume': resume if resume is not None else page([movie(jid(1), 'Half watched')]),
                'GET /Shows/NextUp': next_up if next_up is not None else page([episode(jid(2), jid(3), jid(4), 1)]),
                'GET /Items/Latest': latest if latest is not None else [movie(jid(5), 'New')],
            }
        )

    def test_a_film_library_has_continue_watching_and_recently_added(self):
        latest = [movie(jid(5), 'New'), movie(jid(6), 'Newer')]
        server, session = self.rows_server(latest=lambda params: latest[: params['limit']])

        root = server.query(f'/hubs/sections/{FILMS}?count=1')

        self.assertEqual(
            [(h.get('hubIdentifier'), h.get('title'), h.get('key'), h.get('more')) for h in root],
            [
                (
                    f'jellyfin.{FILMS}.continue_watching',
                    'Continue Watching',
                    f'/hubs/jellyfin/library/{FILMS}/continue_watching',
                    '0',
                ),
                (f'jellyfin.{FILMS}.latest', 'Recently Added', f'/hubs/jellyfin/library/{FILMS}/latest', '1'),
            ],
        )
        self.assertEqual(session.asked('GET /Shows/NextUp'), [])
        # the window the row's See more pages through, one past it: is there more?
        self.assertEqual(session.asked('GET /Items/Latest')[0]['limit'], 101)

    def test_a_recently_added_row_longer_than_its_page_keeps_paging(self):
        latest = [movie(jid(100 + n), f'New {n}') for n in range(15)]
        server, _ = self.rows_server(latest=lambda params: latest[: params['limit']])

        hub = next(h for h in server.hubs(section=FILMS, count=10) if h.title == 'Recently Added')
        hub.reset()  # Home reads more again from the row's size and totalSize when it shows the row

        self.assertEqual((len(hub.items), hub.more.asBool()), (10, True))

    def test_a_mixed_librarys_recently_added_keeps_paging_when_jellyfin_groups_it_short(self):
        server, _ = self.rows_server(latest=grouped_latest(mixed_library_latest()))

        hub = next(h for h in server.hubs(section=FILMS, count=10) if h.title == 'Recently Added')
        hub.reset()

        self.assertEqual((len(hub.items), hub.more.asBool()), (10, True))

    def test_a_show_library_adds_next_up(self):
        server, _ = self.rows_server()

        root = server.query(f'/hubs/sections/{TV}')

        self.assertEqual([h.get('title') for h in root], ['Continue Watching', 'Next Up', 'Recently Added'])

    def test_rows_name_the_shape_jellyfins_own_app_gives_them(self):
        # jellyfin-web's Suggestions tabs: resume and next up backdrop, latest films portrait, a show library's latest
        # episodes backdrop (Home's "Server's own" row style, lib/row_style.py)
        server, _ = self.rows_server()

        shapes = {
            library: [(h.get('title'), h.get('cardShape')) for h in server.query(f'/hubs/sections/{library}')]
            for library in (FILMS, TV)
        }

        self.assertEqual(
            shapes,
            {
                FILMS: [('Continue Watching', 'ar16x9'), ('Recently Added', 'poster')],
                TV: [('Continue Watching', 'ar16x9'), ('Next Up', 'ar16x9'), ('Recently Added', 'ar16x9')],
            },
        )

    def test_music_library_recently_added_is_square(self):
        from jellynet import library as jf_library

        server, _ = self.rows_server(resume=page([]))

        rows = jf_library.libraryRows(server.client, MUSIC, collection_type='music')

        self.assertEqual([(h.get('title'), h.get('cardShape')) for h in rows], [('Recently Added', 'square')])

    def test_more_marks_a_row_with_more_than_it_shows(self):
        server, _ = self.rows_server(resume=page([movie(jid(1))], total=9))

        root = server.query(f'/hubs/sections/{FILMS}')

        self.assertEqual((root[0].get('totalSize'), root[0].get('more')), ('9', '1'))

    def test_a_collections_library_only_has_recently_added(self):
        server, session = self.rows_server()

        root = server.query(f'/hubs/sections/{BOXSETS}')

        self.assertEqual([h.get('title') for h in root], ['Recently Added'])
        self.assertEqual(session.asked('GET /UserItems/Resume'), [])

    def test_a_failing_row_is_left_out(self):
        server, _ = self.rows_server(resume=problem(500, 'Internal Server Error'))

        root = server.query(f'/hubs/sections/{TV}')

        self.assertEqual([h.get('title') for h in root], ['Next Up', 'Recently Added'])

    def test_empty_rows_are_left_out(self):
        server, _ = self.rows_server(resume=page([]), next_up=page([]), latest=[])

        self.assertEqual(len(server.query(f'/hubs/sections/{TV}')), 0)

    def test_the_library_rows_become_plex_hubs(self):
        server, _ = self.rows_server()

        hubs = server.hubs(section=TV, count=5)

        self.assertEqual([hub.title for hub in hubs], ['Continue Watching', 'Next Up', 'Recently Added'])

    def test_a_refused_session_gives_no_library_hubs(self):
        server, _ = self.rows_server(resume=problem(401, 'Unauthorized'))

        self.assertEqual(server.hubs(section=TV), [])


class SeeMoreTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_continue_watching_pages(self):
        server, session = make_server({'GET /UserItems/Resume': page([movie(jid(1))], total=30)})

        root = server.query(
            f'/hubs/jellyfin/library/{FILMS}/continue_watching?X-Plex-Container-Start=10' '&X-Plex-Container-Size=10'
        )

        self.assertEqual((root.get('totalSize'), root.get('offset')), ('30', '10'))
        asked = session.asked('GET /UserItems/Resume')[0]
        self.assertEqual(
            (asked['parentId'], asked['mediaTypes'], asked['startIndex'], asked['limit']), (FILMS, 'Video', 10, 10)
        )

    def test_next_up_without_a_window_asks_for_the_whole_row(self):
        server, session = make_server({'GET /Shows/NextUp': page([movie(jid(1))], total=1)})

        root = server.query(f'/hubs/jellyfin/library/{TV}/next_up')

        self.assertEqual((root.get('totalSize'), root.get('offset'), len(root)), ('1', '0', 1))
        self.assertEqual(
            session.asked('GET /Shows/NextUp')[0],
            {
                'parentId': TV,
                'enableTotalRecordCount': 'true',
                'fields': library.GRID_FIELDS,
                'enableUserData': 'true',
            },
        )

    def test_next_up_counts_only(self):
        server, session = make_server({'GET /Shows/NextUp': page([], total=7)})

        root = server.query(f'/hubs/jellyfin/library/{TV}/next_up?X-Plex-Container-Size=0')

        self.assertEqual(root.get('totalSize'), '7')
        self.assertEqual(session.asked('GET /Shows/NextUp')[0]['limit'], 0)

    def test_recently_added_slices_one_long_list(self):
        latest = [movie(jid(100 + n), f'New {n}') for n in range(120)]
        server, session = make_server({'GET /Items/Latest': latest})

        root = server.query(
            f'/hubs/jellyfin/library/{FILMS}/latest?X-Plex-Container-Start=100' '&X-Plex-Container-Size=30'
        )

        self.assertEqual([e.get('title') for e in root][:2], ['New 100', 'New 101'])
        self.assertEqual((len(root), root.get('totalSize')), (20, '120'))
        self.assertEqual(session.asked('GET /Items/Latest')[0]['limit'], 131)  # the page's end and one more

    def test_recently_added_pages_past_a_hundred_titles(self):
        latest = [movie(jid(100 + n), f'New {n}') for n in range(125)]
        server, _ = make_server({'GET /Items/Latest': lambda params: latest[: params['limit']]})
        path = f'/hubs/jellyfin/library/{FILMS}/latest?X-Plex-Container-Start={{}}&X-Plex-Container-Size=10'

        pages = [server.query(path.format(start)) for start in (90, 100, 120)]

        # Home asks for the next page while offset + size < totalSize (BaseHub.reset())
        self.assertEqual(
            [
                (len(p), p[0].get('title'), int(p.get('totalSize')) > start + 10)
                for p, start in zip(pages, (90, 100, 120))
            ],
            [(10, 'New 90', True), (10, 'New 100', True), (5, 'New 120', False)],
        )

    def test_recently_added_counts_only_without_extra_fields(self):
        mixed = [
            movie(jid(101), 'Film'),
            episode(jid(102), jid(103), jid(104), 1),
            {'Type': 'MusicVideo', 'Id': jid(105), 'Name': 'Clip'},
            {'Type': 'Series', 'Id': None, 'Name': 'Missing id'},
        ]
        server, session = make_server({'GET /Items/Latest': mixed})

        count_root = server.query(f'/hubs/jellyfin/library/{FILMS}/latest?X-Plex-Container-Size=0')
        page_root = server.query(
            f'/hubs/jellyfin/library/{FILMS}/latest?X-Plex-Container-Start=0&X-Plex-Container-Size=1'
        )

        self.assertEqual((len(count_root), count_root.get('totalSize')), (0, '2'))
        self.assertEqual(count_root.get('totalSize'), page_root.get('totalSize'))
        asked_count, asked_page = session.asked('GET /Items/Latest')
        self.assertEqual(
            (asked_count['parentId'], asked_count['groupItems'], asked_count['limit']), (FILMS, 'true', 101)
        )
        self.assertNotIn('fields', asked_count)
        self.assertEqual(asked_count['enableUserData'], 'false')
        self.assertIn('fields', asked_page)
        self.assertEqual(asked_page['enableUserData'], 'true')

    def test_an_unknown_row_is_empty(self):
        server, session = make_server()

        root = server.query(f'/hubs/jellyfin/library/{FILMS}/mystery')

        self.assertEqual((len(root), session.calls), (0, []))


class ActionsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_watched_state_routes(self):
        item = jid(1)
        cases = [
            ('/:/scrobble?key=' + item, ('POST', f'/UserPlayedItems/{item}', None)),
            ('/:/unscrobble?ratingKey=' + item, ('DELETE', f'/UserPlayedItems/{item}', None)),
            (
                '/actions/removeFromContinueWatching?ratingKey=' + item,
                ('POST', f'/UserItems/{item}/UserData', {'PlaybackPositionTicks': 0}),
            ),
            (
                f'/:/progress?key={item}&time=754000&state=stopped',
                ('POST', f'/UserItems/{item}/UserData', {'PlaybackPositionTicks': 7_540_000_000}),
            ),
        ]
        for path, expected in cases:
            with self.subTest(path=path):
                method, route, _ = expected
                server, session = make_server({f'{method} {route}': None})
                root = server.query(path)
                self.assertEqual(len(root), 0)
                call = session.calls[0]
                self.assertEqual((call['method'], call['path'], call['json']), expected)

    def test_watched_state_takes_the_item_from_keyword_arguments(self):
        server, session = make_server({f'POST /UserPlayedItems/{jid(1)}': None})

        server.query('/:/scrobble', method='PUT', key=jid(1))

        self.assertEqual(session.calls[0]['path'], f'/UserPlayedItems/{jid(1)}')

    def test_watched_state_without_an_item_asks_nothing(self):
        server, session = make_server()

        server.query('/:/scrobble')

        self.assertEqual(session.calls, [])

    def test_refreshes(self):
        server, session = make_server(
            {'POST /Library/Refresh': None, f'POST /Items/{FILMS}/Refresh': None, f'POST /Items/{jid(1)}/Refresh': None}
        )

        server.query('/library/sections/all/refresh')
        server.query(f'/library/sections/{FILMS}/refresh')
        server.query(f'/library/metadata/{jid(1)}/refresh')

        self.assertEqual(
            [c['path'] for c in session.calls],
            ['/Library/Refresh', f'/Items/{FILMS}/Refresh', f'/Items/{jid(1)}/Refresh'],
        )
        self.assertEqual(session.calls[1]['params']['replaceAllMetadata'], 'false')

    def test_a_path_nothing_maps_is_empty_and_logged_once(self):
        server, session = make_server()

        first = server.query('/playlists/all?type=15')
        second = server.query('/playlists/all')

        self.assertEqual((len(first), len(second), session.calls), (0, 0, []))
        self.assertEqual(sum('not mapped yet: /playlists/all' in message for message, _ in ENV.log_lines), 1)

    def test_favorites_page(self):
        server, session = make_server({'GET /Items': page([movie(jid(1)), series(jid(2))], total=2)})

        root = server.query('/jellyfin/favorites')

        self.assertEqual([e.get('type') for e in root], ['movie', 'show'])
        asked = session.asked('GET /Items')[0]
        self.assertEqual((asked['isFavorite'], asked['includeItemTypes']), ('true', 'Movie,Series,Season,Episode'))
