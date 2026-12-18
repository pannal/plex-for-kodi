"""
A search from inside a library (its grid, or a show or film in it) stays in that library: Plex's /hubs/search narrows
to one library by contentDirectoryID - it ignores sectionId, which was sent. Only a library's own id narrows it;
Playlists, the Watchlist and a collection pass keys that aren't libraries and search everything.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexserver  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

EMPTY = '<MediaContainer size="0"></MediaContainer>'


def searched(section):
    server = plexserver.PlexServer.__new__(plexserver.PlexServer)
    server.currentHubs = None
    server.query = mock.Mock(return_value=ElementTree.fromstring(EMPTY))
    with mock.patch.object(plexserver.util.INTERFACE, 'getPreference', return_value=False):
        server.hubs(count=10, search_query='Alien', section=section)
    return server.query.call_args[1]['params']


class SearchInLibraryTest(KodiTestCase):
    def setUp(self):
        super(SearchInLibraryTest, self).setUp()
        ensure_plex_interface()

    def test_a_library_narrows_the_search(self):
        params = searched('7')
        self.assertEqual(params.get('contentDirectoryID'), '7')
        self.assertNotIn('sectionId', params)

    def test_what_isnt_a_library_searches_everything(self):
        for key in ('playlists', '/library/sections/watchlist', '/library/collections/12/children', None):
            params = searched(key)
            self.assertNotIn('contentDirectoryID', params, key)
            self.assertNotIn('sectionId', params, key)
