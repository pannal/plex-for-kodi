"""
An empty library says so and offers no tabs. PM4K's Home checks the library's item count even when the server
returns zero recommended rows. A library found empty on Home or in its grid is remembered: its tabs stay hidden
until it has content again (library.markSectionEmpty()). A failed count leaves the remembered state alone.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import home, library  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def section(key='1', uuid='server-a', kind='movie'):
    return SimpleNamespace(key=key, TYPE=kind, server=SimpleNamespace(uuid=uuid))


class Props(dict):
    def setProperty(self, key, value):
        self[key] = value

    def setBoolProperty(self, key, value):
        self[key] = value and '1' or ''


class RememberedTest(KodiTestCase):
    def setUp(self):
        super(RememberedTest, self).setUp()
        library._emptySections.clear()

    def test_an_empty_library_has_no_tabs_until_it_has_content(self):
        films = section()
        self.assertTrue(library.sectionTabModes(films))
        self.assertTrue(library.markSectionEmpty(films, True))
        self.assertEqual(library.sectionTabModes(films), ())
        self.assertFalse(library.markSectionEmpty(films, True))
        self.assertTrue(library.markSectionEmpty(films, False))
        self.assertTrue(library.sectionTabModes(films))

    def test_each_servers_library_is_its_own(self):
        library.markSectionEmpty(section(uuid='server-a'), True)
        self.assertTrue(library.sectionTabModes(section(uuid='server-b')))


class HomeRowsTest(KodiTestCase):
    def setUp(self):
        super(HomeRowsTest, self).setUp()
        library._emptySections.clear()

    def window(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        props = Props()
        win.setProperty = props.setProperty
        win.setBoolProperty = props.setBoolProperty
        win.props = props
        win.tabList = mock.Mock()
        win._tabsSection = None
        return win

    def test_empty_rows_say_so_and_drop_the_tabs(self):
        win, films = self.window(), section()
        win.showSectionTabs(films)
        self.assertEqual(win.props['hide.section_tabs'], '')
        win.showLibraryEmpty(films, True)
        self.assertEqual(win.props['library.empty'], '1')
        self.assertEqual(win.props['hide.section_tabs'], '1')

    def test_rows_with_content_bring_the_tabs_back(self):
        win, films = self.window(), section()
        library.markSectionEmpty(films, True)
        win.showSectionTabs(films)
        self.assertEqual(win.props['hide.section_tabs'], '1')
        win.showLibraryEmpty(films, False)
        self.assertEqual(win.props['library.empty'], '')
        self.assertEqual(win.props['hide.section_tabs'], '')

    def test_home_uses_the_item_count_when_there_are_no_recommended_rows(self):
        from plexnet import plexlibrary

        for count in (0, 9):
            with self.subTest(count=count):
                win = self.window()
                win.hasRail = True
                win.clearHubs = mock.Mock()
                win.getCombinedHubsForSection = mock.Mock(return_value=[])
                win.storeLastBG = mock.Mock()
                win.hubControls, win.tasks = [], []
                films = mock.Mock(spec=plexlibrary.MovieSection, key='1', title='Films', TYPE='movie', type='movie')
                films.server = mock.Mock(uuid='server-a', DEFER_HUBS=True)
                films.server.hubs.return_value = []
                films.all.return_value = SimpleNamespace(totalSize=count)

                def display(section, hubs, win=win, **kwargs):
                    win.sectionHubs = {section.key: hubs}
                    win._showHubs(section=section)

                manager = SimpleNamespace(selectedServer=films.server)
                with mock.patch.object(home.plexapp, 'SERVERMANAGER', manager), \
                        mock.patch.object(home.kodigui, 'themeShipsTemplates', return_value=True):
                    home.SectionHubsTask().setup(films, display).run()
                self.assertEqual(win.props.get('library.empty'), '1' if count == 0 else '')
                self.assertEqual(library.sectionTabModes(films) == (), count == 0)


class CountFailureTest(KodiTestCase):
    def test_a_failed_count_keeps_the_rows_it_came_with(self):
        import requests
        from plexnet import plexlibrary

        films = mock.Mock(spec=plexlibrary.MovieSection, key='1', title='Films', TYPE='movie', type='movie')
        films.server = mock.Mock(uuid='server-a', DEFER_HUBS=True)
        films.server.hubs.return_value = []
        films.all.side_effect = requests.exceptions.ConnectionError('timed out')
        shown = []
        manager = SimpleNamespace(selectedServer=films.server)
        with mock.patch.object(home.plexapp, 'SERVERMANAGER', manager), \
                mock.patch.object(home.kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(home.util, 'ERROR') as error:
            home.SectionHubsTask().setup(films, lambda section, hubs, **kwargs: shown.append(hubs)).run()

        self.assertEqual(len(shown), 1)
        self.assertFalse(shown[0].invalid)
        self.assertIsNone(shown[0].libraryEmpty)
        error.assert_not_called()
