"""
A library view filtered by a genre (or director, actor...) shows the library's own items, not the Collections tab's
saved type - for that view only, so the library still opens on Collections. Ported from Plex Uno 1e03fe51.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import library  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class GenreWholeLibraryTest(KodiTestCase):
    def test_a_filtered_view_shows_the_librarys_own_type(self):
        section = SimpleNamespace(key='3', TYPE='movie', getServer=lambda: SimpleNamespace(uuid='server-a'))
        saved = {'3': {'ITEM_TYPE': 'collection'}}
        with mock.patch.object(library.LibrarySettings, '_readSettings', return_value=saved), \
                mock.patch.object(library.LibrarySettings, '_mutate') as mutate:
            settings = library.LibrarySettings(section)
            self.assertEqual(library.ITEM_TYPE, 'collection')
            settings.showWholeLibrary()
        self.assertEqual(library.ITEM_TYPE, 'movie')
        self.assertEqual(settings.getItemType(), 'movie')
        mutate.assert_not_called()
        self.assertEqual(util.getGlobalProperty('item.type'), 'movie')

    def test_another_saved_type_is_kept(self):
        section = SimpleNamespace(key='4', TYPE='show', getServer=lambda: SimpleNamespace(uuid='server-a'))
        with mock.patch.object(library.LibrarySettings, '_readSettings', return_value={'4': {'ITEM_TYPE': 'episode'}}):
            settings = library.LibrarySettings(section)
            settings.showWholeLibrary()
        self.assertEqual(library.ITEM_TYPE, 'episode')
