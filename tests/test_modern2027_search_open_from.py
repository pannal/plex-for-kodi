"""
A Search card merged from copies of one title in two libraries (search.dedupeResults()) opens the copy picked for it;
its context menu lists the others - Open from: a row per version of each copy, its library and quality - and opens
the one chosen, that version chosen on it (copies.chooseFrom()). A card with one copy and one version has no such menu.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import copies, kodigui, search  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class Server(object):
    uuid = 'server-a'
    name = 'Animal'

    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''


def film(key, library, versions=()):
    elem = ElementTree.Element('Video', type='movie', ratingKey=key, title='Alien', guid='plex://movie/1',
                               librarySectionTitle=library)
    for height, bitrate in versions:
        ElementTree.SubElement(elem, 'Media', videoResolution=str(height), bitrate=str(bitrate), width='1920')
    return video.Movie(elem, server=Server())


class OpenFromTest(KodiTestCase):
    def setUp(self):
        super(OpenFromTest, self).setUp()
        ensure_plex_interface()

    def window(self, item):
        win = search.SearchDialog.__new__(search.SearchDialog)
        grid = mock.Mock()
        grid.getSelectedItem.return_value = kodigui.ManagedListItem('Alien', data_source=item)
        win.hubControls = [grid]
        win.openResult = mock.Mock()
        return win

    def test_the_other_copies_one_row_per_version(self):
        films, movies = film('1', 'Films', [(1080, 8000)]), film('2', 'Movies', [(2160, 40000), (1080, 9000)])
        merged = search.dedupeResults([type('H', (), {'type': 'movie', 'items': [films, movies]})()])
        item = merged[0].items[0]
        labels = [copies.copyLabel(copy, False, media) for copy, media in search.openFromEntries(item)]
        # the copy picked opens first: Movies', the better quality (copies.pickCopy()), a row for each version
        self.assertIs(item, movies)
        self.assertEqual([label.split(' ')[0] for label in labels], ['Movies', 'Movies', 'Films'])
        self.assertIn('2160p', labels[0])
        win = self.window(item)
        with mock.patch.object(copies, 'showOptionsDialog', return_value=2) as menu:
            self.assertTrue(win.openFrom())
        menu.assert_called_once()
        win.openResult.assert_called_once_with(films)

    def test_one_copy_one_version_has_no_menu(self):
        win = self.window(film('1', 'Films', [(1080, 8000)]))
        with mock.patch.object(copies, 'showOptionsDialog') as menu:
            self.assertFalse(win.openFrom())
        menu.assert_not_called()
