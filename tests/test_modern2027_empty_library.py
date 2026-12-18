"""
An empty library says so, and offers no tabs. Under the Modern (2027) theme a library's rows on Home with nothing in any of them
show the library grid's "This library is empty" message (Window.Property(library.empty)) - a library with anything in
it always has a Recently Added row with items. A library found empty there, or by its grid, is remembered: its tabs
row, with nothing to switch between, is hidden from the moment it opens next time, and comes back as soon as it shows
content (library.markSectionEmpty()). A failed fetch says nothing about the library and changes nothing.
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
