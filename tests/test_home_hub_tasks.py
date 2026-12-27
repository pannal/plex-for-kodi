"""
Home's background work on its rows (lib/windows/home.py): a section's rows fetched from its server (and whether a
library is empty, for the Modern (2027) theme), a pinned item type's collections row, a row reloaded or extended by a page (all
of it, to wrap around a row), every section's rows catalogued for Manage Hubs, and the mapped libraries' paths checked
off the UI thread with one notification for all that are down. Each task is run as the background thread runs it;
servers and sections are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
import plexnet  # noqa: E402
from plexnet import plexapp, plexlibrary  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .home_fixture import Value  # noqa: E402

BadRequest = plexnet.exceptions.BadRequest


class Hub:
    """A row as the server lists it."""

    def __init__(self, identifier, title='', items=(), offset=0, size=None):
        self.hubIdentifier = identifier
        self.title = title
        self.items = [SimpleNamespace(type=kind) for kind in items]
        self.offset, self.size = Value(offset), Value(len(self.items) if size is None else size)
        self.reloaded, self.extended = [], []

    def getCleanHubIdentifier(self, is_home=False):
        return self.hubIdentifier

    def reload(self, limit=None):
        self.reloaded.append(limit)

    def extend(self, start=None, size=None):
        self.extended.append((start, size))
        return ['more-{0}'.format(start)]


class Server:
    def __init__(self, hubs=None, error=None):
        self.rows = hubs or {}
        self.error = error
        self.asked = []

    def hubs(self, key, count=None, section_ids=None):
        self.asked.append((key, count, section_ids))
        if self.error:
            raise self.error
        return self.rows.get(key, [])


class Library(plexlibrary.LibrarySection):
    """A library section (the type the empty-library check looks for) without the server's XML."""

    def __init__(self, key, server, total=0, title='Films', kind='movie'):
        self.__dict__.update(key=key, title=title, type=kind, _server=server, _total=total)

    @property
    def server(self):
        return self._server

    def all(self, start=0, size=0):
        return SimpleNamespace(totalSize=self._total)


class TaskTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.called = []
        for target, name, value in (
            (plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=object())),
            (home, 'panel_colors', mock.Mock()),
            (kodigui, 'themeShipsTemplates', lambda: True),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def callback(self, *args, **kwargs):
        self.called.append((args, kwargs))

    def ran(self, task):
        task.run()
        return self.called


class SectionHubsTest(TaskTestCase):
    def test_a_sections_rows(self):
        rows = [Hub('movie.recentlyadded', items=('movie',)), Hub('movie.inprogress')]
        server = Server({'3': rows})
        section = SimpleNamespace(key='3', title='Films', server=server)

        ((args, kwargs),) = self.ran(home.SectionHubsTask().setup(section, self.callback, ['3'], {'3': 1}))

        hubs = args[1]
        self.assertEqual((args[0], list(hubs), hubs.identifier, hubs.invalid), (section, rows, '3', False))
        self.assertEqual(kwargs, {'reselect_pos_dict': {'3': 1}})
        self.assertEqual(server.asked, [('3', home.HUB_PAGE_SIZE, ['3'])])

    def test_whether_a_library_is_empty(self):
        for total, empty in ((0, True), (12, False)):
            with self.subTest(total=total):
                self.called = []
                library = Library('3', Server({'3': []}), total=total)

                ((args, _),) = self.ran(home.SectionHubsTask().setup(library, self.callback))

                self.assertIs(args[1].libraryEmpty, empty)

    def test_a_failed_answer_leaves_the_rows_invalid(self):
        for error in (BadRequest('(404) not_found'), RuntimeError('connection reset')):
            with self.subTest(error=error):
                self.called = []
                section = SimpleNamespace(key='3', title='Films', server=Server(error=error))

                ((args, kwargs),) = self.ran(home.SectionHubsTask().setup(section, self.callback))

                self.assertEqual((list(args[1]), args[1].invalid, kwargs), ([], True, {}))

    def test_nothing_once_cancelled_or_signed_out(self):
        section = SimpleNamespace(key='3', title='Films', server=Server({'3': [Hub('movie.recentlyadded')]}))
        cancelled = home.SectionHubsTask().setup(section, self.callback)
        cancelled.cancel()
        self.ran(cancelled)
        with mock.patch.object(plexapp.SERVERMANAGER, 'selectedServer', None):
            self.ran(home.SectionHubsTask().setup(section, self.callback))

        self.assertEqual((self.called, section.server.asked), ([], []))


class PinnedTypeHubsTest(TaskTestCase):
    def section(self, items):
        collections = SimpleNamespace(items=items, set=lambda key, value: setattr(collections, key, value))
        self.patch_collections = mock.patch.object(plexlibrary, 'CollectionsHub', return_value=collections)
        self.patch_collections.start()
        self.addCleanup(self.patch_collections.stop)
        return SimpleNamespace(key='3:collection', title='Films', server=object(), librarySection='films'), collections

    def test_the_librarys_collections(self):
        section, collections = self.section(['a collection'])

        ((args, _),) = self.ran(home.PinnedTypeHubsTask().setup(section, self.callback))

        self.assertEqual((list(args[1]), args[1].identifier), ([collections], '3:collection'))
        self.assertEqual(collections.title, util.T(32490, 'Collections'))
        plexlibrary.CollectionsHub.assert_called_once_with('films')

    def test_no_collections_no_row(self):
        section, _ = self.section([])

        ((args, _),) = self.ran(home.PinnedTypeHubsTask().setup(section, self.callback))

        self.assertEqual(list(args[1]), [])

    def test_a_failure_leaves_it_invalid(self):
        section, _ = self.section([])
        plexlibrary.CollectionsHub.side_effect = BadRequest('(404) not_found')

        ((args, _),) = self.ran(home.PinnedTypeHubsTask().setup(section, self.callback))

        self.assertTrue(args[1].invalid)


class UpdateHubTest(TaskTestCase):
    def test_a_row_reloaded(self):
        hub = Hub('movie.recentlyadded', items=('movie',))

        ((args, kwargs),) = self.ran(home.UpdateHubTask().setup(hub, self.callback, reselect_pos=('42', 3)))

        self.assertEqual((args, kwargs, hub.reloaded), ((hub,), {'reselect_pos': ('42', 3)}, [home.HUB_PAGE_SIZE]))

    def test_a_row_the_server_no_longer_has(self):
        hub = Hub('movie.recentlyadded')
        hub.reload = mock.Mock(side_effect=BadRequest('(404) not_found'))

        self.assertEqual(self.ran(home.UpdateHubTask().setup(hub, self.callback)), [])


class ExtendHubTest(TaskTestCase):
    def test_the_next_page(self):
        hub = Hub('movie.recentlyadded', offset=0, size=24)

        ((args, kwargs),) = self.ran(home.ExtendHubTask().setup(hub, self.callback))

        self.assertEqual((args, kwargs), ((hub, ['more-24']), {'reselect_pos': None}))
        self.assertEqual(hub.extended, [(24, home.HUB_PAGE_SIZE)])

    def test_all_of_it_to_wrap_around(self):
        hub = Hub('movie.recentlyadded', offset=0, size=24)

        self.ran(home.ExtendHubTask().setup(hub, self.callback, reselect_pos=(None, -1)))

        self.assertEqual(hub.extended, [(24, util.addonSettings.hubsRrMax)])

    def test_cancelled_or_refused_says_so(self):
        cancelled_hubs = []
        hub = Hub('movie.recentlyadded', size=24)
        task = home.ExtendHubTask().setup(hub, self.callback, canceledCallback=cancelled_hubs.append)
        task.cancel()
        self.ran(task)
        refused = Hub('movie.inprogress', size=24)
        refused.extend = mock.Mock(side_effect=BadRequest('(404) not_found'))
        self.ran(home.ExtendHubTask().setup(refused, self.callback, canceledCallback=cancelled_hubs.append))

        self.assertEqual((cancelled_hubs, self.called, hub.extended), ([hub, refused], [], []))


class DiscoverHubsTest(TaskTestCase):
    def test_every_sections_rows_catalogued(self):
        home_rows = [Hub('home.continue', 'Continue Watching', items=('episode',)), Hub('playlists.audio')]
        film_rows = [Hub('movie.recentlyadded', 'Recently Added', items=('movie',)), Hub('album.recent', 'Albums')]
        broken = SimpleNamespace(key='9', title='Broken', type='show', server=Server(error=BadRequest('(404)')))
        sections = [
            SimpleNamespace(key=None, title='Home', type='home', server=Server({None: home_rows})),
            SimpleNamespace(key='3', title='Films', type='movie', server=Server({'3': film_rows})),
            broken,
        ]

        ((args, _),) = self.ran(home.DiscoverHubsTask().setup(sections, self.callback))

        hubs = args[0]
        self.assertEqual(list(hubs), ['home.continue', 'playlists.audio', '3:movie.recentlyadded', '3:album.recent'])
        self.assertEqual(
            [
                (h['title'], h['source_section_key'], h['source_section_title'], h['native_display'], h['item_count'])
                for h in hubs.values()
            ],
            [
                ('Continue Watching', None, 'Home', 'ar16x9', 1),
                (home.PLAYLIST_HUB_TITLES['playlists.audio'], None, 'Home', 'poster', 0),
                ('Recently Added', '3', 'Films', 'poster', 1),
                ('Albums', '3', 'Films', 'poster', 0),
            ],
        )

    def test_nothing_when_cancelled(self):
        task = home.DiscoverHubsTask().setup([], self.callback)
        task.cancel()

        self.assertEqual(self.ran(task), [])


class PathMappingProbeTest(TaskTestCase):
    def setUp(self):
        super().setUp()
        self.broken = {('Den', '/mnt/films')}
        self.pmm = mock.Mock()
        self.pmm.verifyMapping.side_effect = lambda server, path: path == '/mnt/films'
        self.pmm.isMappingBroken.side_effect = lambda server, path: (server, path) in self.broken
        self.pmm.claimNotification.return_value = True
        patcher = mock.patch.object(home, 'pmm', self.pmm)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_notification_for_every_root_down(self):
        self.broken.add(('Den', '/mnt/shows'))
        targets = [('Den', '/mnt/films', 'Films'), ('Den', '/mnt/shows', None), ('Den', '/mnt/music', 'Music')]

        self.ran(home.PathMappingProbeTask().setup(targets, self.callback))

        self.pmm.notify.assert_called_once_with(
            util.T(35037, 'Path mapping unavailable for: {}').format('Films / /mnt/shows')
        )
        self.assertEqual(self.called, [((), {})])

    def test_no_change_nothing_redrawn(self):
        self.broken = set()

        self.ran(home.PathMappingProbeTask().setup([('Den', '/mnt/music', 'Music')], self.callback))

        self.pmm.notify.assert_not_called()
        self.assertEqual(self.called, [])

    def test_already_announced_roots_arent_again(self):
        self.pmm.claimNotification.return_value = False

        self.ran(home.PathMappingProbeTask().setup([('Den', '/mnt/films', 'Films')], self.callback))

        self.pmm.notify.assert_not_called()
