"""
Home on Jellyfin: server.hubs() answers Continue Watching, Next Up and one Latest row per library in the order the
user set in Jellyfin's own Home settings (DisplayPreferences homesection0-9), leaving out libraries the user hid,
then Favorites (decision D19); each row's See more pages through /jellyfin/home/<row>.
"""

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import episode, jid, make_server, movie, page, series, user_data, view

FILMS, TV, KIDS, MUSIC, BOXSETS = jid(90), jid(91), jid(92), jid(93), jid(94)
VIEWS = page(
    [
        view(FILMS, 'Films', 'movies'),
        view(TV, 'TV', 'tvshows'),
        view(KIDS, 'Kids', 'movies'),
        view(MUSIC, 'Music', 'music'),
        view(BOXSETS, 'Collections', 'boxsets'),
    ]
)


def home_server(**overrides):
    routes = {
        'GET /DisplayPreferences/usersettings': {'CustomPrefs': {}},
        'GET /Users/Me': {'Configuration': {}},
        'GET /UserViews': VIEWS,
        'GET /UserItems/Resume': page([movie(jid(1), 'Half watched')]),
        'GET /Shows/NextUp': page([episode(jid(2), jid(3), jid(4), 1)]),
        'GET /Items/Latest': lambda params: [movie(jid(500 + int(params['parentId'], 16)), 'New')],
        'GET /Items': page([series(jid(5), 'Loved show', UserData=user_data(favorite=True))]),
    }
    routes.update(overrides)
    return make_server(routes)


class HomeRowsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def titles(self, server, **kwargs):
        return [hub.title for hub in server.hubs(**kwargs)]

    def test_the_default_order(self):
        server, _ = home_server()

        self.assertEqual(
            self.titles(server),
            ['Continue Watching', 'Next Up', 'Latest Films', 'Latest TV', 'Latest Kids', 'Favorites'],
        )

    def test_the_users_own_order(self):
        prefs = {
            'CustomPrefs': {
                'homesection0': 'latestmedia',
                'homesection1': 'smalllibrarytiles',
                'homesection2': 'NextUp',
                'homesection3': 'resumevideo',
                'homesection4': 'nextup',
            }
        }
        server, _ = home_server(**{'GET /DisplayPreferences/usersettings': prefs})

        self.assertEqual(
            self.titles(server),
            ['Latest Films', 'Latest TV', 'Latest Kids', 'Next Up', 'Continue Watching', 'Favorites'],
        )

    def test_sections_left_off_are_not_asked_for(self):
        prefs = {'CustomPrefs': {'homesection0': 'nextup', 'homesection1': 'none'}}
        server, session = home_server(**{'GET /DisplayPreferences/usersettings': prefs})

        self.assertEqual(self.titles(server), ['Next Up', 'Favorites'])
        self.assertEqual((session.asked('GET /UserItems/Resume'), session.asked('GET /Items/Latest')), ([], []))

    def test_unreadable_settings_fall_back_to_the_default_order(self):
        for answer in (problem(500, 'Internal Server Error'), {'CustomPrefs': None}, {'CustomPrefs': {'x': 'y'}}):
            with self.subTest(answer=answer):
                server, _ = home_server(**{'GET /DisplayPreferences/usersettings': answer})
                self.assertEqual(self.titles(server)[:2], ['Continue Watching', 'Next Up'])

    def test_latest_rows_follow_the_users_library_order_and_hidden_libraries(self):
        config = {
            'OrderedViews': [KIDS, FILMS.upper(), '', KIDS],
            'LatestItemsExcludes': [TV.upper()],
            'MyMediaExcludes': [],
        }
        server, _ = home_server(**{'GET /Users/Me': {'Configuration': config}})

        self.assertEqual([t for t in self.titles(server) if t.startswith('Latest')], ['Latest Kids', 'Latest Films'])

    def test_latest_rows_without_the_users_settings(self):
        server, _ = home_server(**{'GET /Users/Me': problem(500, 'Internal Server Error')})

        self.assertEqual(
            [t for t in self.titles(server) if t.startswith('Latest')], ['Latest Films', 'Latest TV', 'Latest Kids']
        )

    def test_no_libraries_means_no_latest_rows(self):
        server, _ = home_server(**{'GET /UserViews': problem(500, 'Internal Server Error')})

        self.assertEqual(self.titles(server), ['Continue Watching', 'Next Up', 'Favorites'])

    def test_row_identity_and_see_more_keys(self):
        server, _ = home_server()

        hubs = server.hubs(count=1)

        self.assertEqual(
            [(h.hubIdentifier, h.key) for h in hubs[:3]],
            [
                ('continueWatching', '/jellyfin/home/resume'),
                ('jellyfin.home.nextup', '/jellyfin/home/nextup'),
                (f'jellyfin.home.{FILMS}.latest', f'/jellyfin/home/latest/{FILMS}'),
            ],
        )
        self.assertEqual(str(hubs[2].get('more')), '1')

    def test_continue_watching_takes_its_own_count(self):
        server, session = home_server()

        server.hubs(count=12, continue_watching_count=40)

        self.assertEqual(session.asked('GET /UserItems/Resume')[0]['limit'], 40)
        self.assertEqual(session.asked('GET /Shows/NextUp')[0]['limit'], 12)
        self.assertEqual(session.asked('GET /Items')[0]['limit'], 12)

    def test_a_row_with_more_than_it_shows(self):
        server, _ = home_server(**{'GET /UserItems/Resume': page([movie(jid(1))], total=25)})

        hub = server.hubs()[0]

        self.assertEqual((len(hub.items), hub.totalSize, str(hub.get('more'))), (1, 25, '1'))

    def test_a_failing_row_is_left_out(self):
        server, _ = home_server(**{'GET /Shows/NextUp': problem(500, 'Internal Server Error')})

        self.assertNotIn('Next Up', self.titles(server))

    def test_empty_rows_are_left_out(self):
        server, _ = home_server(**{'GET /UserItems/Resume': page([]), 'GET /Items/Latest': [], 'GET /Items': page([])})

        self.assertEqual(self.titles(server), ['Next Up'])

    def test_a_refused_session_gives_no_home(self):
        server, _ = home_server(**{'GET /UserItems/Resume': problem(401, 'Unauthorized')})

        self.assertEqual(server.hubs(), [])

    def test_favorites_learn_the_favorite_state(self):
        server, session = home_server()
        server.hubs()

        class Item:
            ratingKey = jid(5)

        self.assertTrue(server.isFavorite(Item()))
        self.assertEqual(session.asked(f'GET /UserItems/{jid(5)}/UserData'), [])


class HomeSeeMoreTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_continue_watching_pages(self):
        server, session = make_server({'GET /UserItems/Resume': page([movie(jid(1))], total=30)})

        root = server.query('/jellyfin/home/resume?X-Plex-Container-Start=20&X-Plex-Container-Size=10')

        self.assertEqual((root.get('totalSize'), root.get('offset'), len(root)), ('30', '20', 1))
        asked = session.asked('GET /UserItems/Resume')[0]
        self.assertEqual((asked['startIndex'], asked['limit'], asked['mediaTypes']), (20, 10, 'Video'))

    def test_next_up_counts_only(self):
        server, session = make_server({'GET /Shows/NextUp': page([], total=11)})

        root = server.query('/jellyfin/home/nextup', limit=0)

        self.assertEqual(root.get('totalSize'), '11')
        self.assertEqual(session.asked('GET /Shows/NextUp')[0]['limit'], 0)

    def test_latest_slices_one_long_list(self):
        server, session = make_server({'GET /Items/Latest': [movie(jid(100 + n), f'New {n}') for n in range(30)]})

        root = server.query(f'/jellyfin/home/latest/{FILMS}', offset=25, limit=10)

        self.assertEqual([e.get('title') for e in root], [f'New {n}' for n in range(25, 30)])
        self.assertEqual(root.get('totalSize'), '30')
        asked = session.asked('GET /Items/Latest')[0]
        self.assertEqual((asked['parentId'], asked['limit']), (FILMS, 100))

    def test_favorites_row_key_pages_the_favorites(self):
        server, session = make_server({'GET /Items': page([movie(jid(1))], total=3)})

        root = server.query('/jellyfin/home/favorites', offset=0, limit=1)

        self.assertEqual((len(root), root.get('totalSize')), (1, '3'))
        self.assertEqual(session.asked('GET /Items')[0]['isFavorite'], 'true')

    def test_an_unknown_row_is_empty(self):
        server, session = make_server()

        for path in ('/jellyfin/home/mystery', f'/jellyfin/home/latest/{FILMS}/more', '/jellyfin/home/resume/x'):
            with self.subTest(path=path):
                self.assertEqual(len(server.query(path)), 0)
        self.assertEqual(session.calls, [])
