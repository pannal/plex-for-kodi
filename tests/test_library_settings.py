"""
Every library section's view settings (item type, sort, filters) for a server share one saved blob
(library.settings.<server>). Each write re-reads the blob and changes only its own field, so a library screen that
loaded the settings earlier can't put back what another screen changed since. A screen without a section writes
nothing.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import library  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Section(object):
    def __init__(self, key, uuid='the-server'):
        self.key = key
        self.uuid = uuid

    def getServer(self):
        return self


def music():
    return library.LibrarySettings(Section('10'))


class LibrarySettingsTest(KodiTestCase):
    def setUp(self):
        super(LibrarySettingsTest, self).setUp()
        util.setSetting('library.settings.the-server', '')
        patcher = mock.patch.object(library, 'ITEM_TYPE', 'artist')  # the last section's type, before any opened
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_older_screen_does_not_undo_a_newer_choice(self):
        older = music()
        music().setItemType('track')
        current = music()
        current.setItemType('album')
        older.setSetting('sort', 'titleSort')
        self.assertEqual(music().getItemType(), 'album')

    def test_sections_keep_their_own_settings(self):
        music().setItemType('album')
        movies = library.LibrarySettings(Section('22'))
        movies.setItemType('movie')
        self.assertEqual(music().getItemType(), 'album')
        self.assertEqual(movies.getItemType(), 'movie')

    def test_a_screen_without_a_section_writes_nothing(self):
        music().setItemType('album')
        library.LibrarySettings('the-server').setSetting('sort', 'titleSort')
        self.assertEqual(music().getItemType(), 'album')
