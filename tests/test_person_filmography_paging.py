"""
The person screen's filmography pages in from the server: its next page starts after the server's rows already
received, with Grouping off as with it on, and a later page's copy of a title already shown updates that title's card.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from plexnet import video

from lib import version_ranking as ranking
from lib.windows import person

from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film


class FakeList(list):
    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)

    def replaceItem(self, pos, mli):
        self[pos] = mli

    def removeItem(self, pos):
        del self[pos]

    def size(self):
        return len(self)

    def selectItem(self, pos):
        self.selected = pos


class FilmographyPagingTest(KodiTestCase):
    def setUp(self):
        super(FilmographyPagingTest, self).setUp()
        self.manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='media')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', self.manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')
        self.server.name = 'media'

    def movie(self, key, **attrs):
        node = film(key, **{k: attrs.pop(k) for k in ('guid', 'edition') if k in attrs})
        node.attrib.update(attrs)
        return video.Movie(node, server=self.server)

    def window(self):
        win = person.PersonWindow.__new__(person.PersonWindow)
        win.role = mock.Mock()
        win.tasks = mock.Mock()
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.setBoolProperty = win.setProperty
        win.modern2027Layout = True
        win.filmographyListControl = FakeList()
        win.filmographyAllItems = []
        win.filmographyItems = []
        win.filmographyByGuid = {}
        win.filmographyOffset = 0
        return win

    def titles(self, count, start=0):
        return [self.movie(str(start + i), guid='plex://movie/{0}'.format(start + i)) for i in range(count)]

    def nextStart(self, win):
        with mock.patch.object(person, 'ExtendFilmographyTask') as task, mock.patch.object(
            person.backgroundthread.BGThreader, 'addTask'
        ):
            win.extendFilmography()
        return task.return_value.setup.call_args.kwargs['start']

    def test_ungrouped_pages_keep_counting_the_servers_rows(self):
        ranking.save(self.server, {'ungrouped': ['person']})
        win = self.window()
        win.onFilmography({'items': self.titles(10), 'more': True, 'totalSize': 30})
        win.onFilmographyExtended({'items': self.titles(10, 10), 'more': True, 'totalSize': 30})
        self.assertEqual(len(win.filmographyAllItems), 20)
        self.assertEqual(len(win.filmographyItems), 20)
        self.assertEqual(self.nextStart(win), 20)

    def test_a_later_pages_copy_updates_the_card_shown(self):
        win = self.window()
        first = self.movie('1')
        win.onFilmography({'items': [first], 'more': True, 'totalSize': 2})
        self.assertEqual(win.filmographyListControl[0].getProperty('copies'), 'media')
        win.onFilmographyExtended({'items': [self.movie('2')], 'more': False, 'totalSize': 2})
        self.assertEqual([mli.dataSource for mli in win.filmographyListControl], [first])
        self.assertEqual(win.filmographyListControl[0].getProperty('copies'), 'media + 1')

    def test_a_later_pages_resumed_copy_gives_the_card_its_progress(self):
        win = self.window()
        first = self.movie('1', duration='7200000')
        win.onFilmography({'items': [first], 'more': True, 'totalSize': 2})
        before = win.filmographyListControl[0].getProperty('progress')
        resumed = self.movie('2', duration='7200000', viewOffset='3600000', lastViewedAt='20')
        win.onFilmographyExtended({'items': [resumed], 'more': False, 'totalSize': 2})
        self.assertEqual(first.viewOffset.asInt(), 3600000)
        self.assertNotEqual(win.filmographyListControl[0].getProperty('progress'), before)
