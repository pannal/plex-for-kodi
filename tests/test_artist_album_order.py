"""
The Modern (2027) theme's artist screen keeps the server's album order - the library's own "How to sort the albums for artists"
(newest first, oldest first or by name), which /children honours. Sorting by year overrode that choice. PM4K's
themes merge every album type into one row and keep sorting it by year. Ported from Plex Uno 4df86dd9.
"""

from types import SimpleNamespace

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui, subitems  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Row(list):
    def reset(self):
        del self[:]

    def addItems(self, items):
        self.extend(items)


def window():
    win = subitems.ArtistWindow.__new__(subitems.ArtistWindow)
    win.createListItem = lambda album: kodigui.ManagedListItem(album.title, data_source=album)
    return win


ALBUMS = [SimpleNamespace(title='Newest', year='2020'), SimpleNamespace(title='Oldest', year='1999')]


class AlbumOrderTest(KodiTestCase):
    def test_the_servers_order(self):
        row = Row()
        window().fillAlbumRow(row, ALBUMS)
        self.assertEqual([m.getLabel() for m in row], ['Newest', 'Oldest'])

    def test_by_year_where_asked(self):
        row = Row()
        window().fillAlbumRow(row, ALBUMS, by_year=True)
        self.assertEqual([m.getLabel() for m in row], ['Oldest', 'Newest'])
