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

from .base import KodiTestCase, Server, ensure_plex_interface  # noqa: E402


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


class OpenOnceTest(OpenFromTest):
    """settings-m12: Open from opens the picked version for that visit; the viewer's saved choices stay as they were."""

    def setUp(self):
        super(OpenOnceTest, self).setUp()
        import os
        import tempfile

        from lib.playback_utils import PlaybackManager

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        manager = PlaybackManager.__new__(PlaybackManager)
        manager.dataPath = os.path.join(folder.name, 'settings.json')
        manager.setServerUUID(Server())
        manager.setUserID(mock.Mock(ID='viewer'), reallyChanged=True)
        manager._data = manager.load()
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)

    def movie(self):
        elem = ElementTree.Element('Video', type='movie', ratingKey='7', key='/library/metadata/7', title='Alien',
                                   guid='plex://movie/1', librarySectionTitle='Films')
        for media_id, height in (('hd', 1080), ('uhd', 2160)):
            media = ElementTree.SubElement(elem, 'Media', id=media_id, videoResolution=str(height), width='1920')
            ElementTree.SubElement(media, 'Part', id='part-' + media_id, key='/parts/' + media_id)
        return video.Movie(elem, server=Server())

    def test_the_picked_version_opens_once_and_no_choice_is_saved(self):
        from lib import version_state
        from plexnet import versions

        seen = []

        def page(item):
            # the detail page holds its own object of the item and begins its version selection
            shown = self.movie()
            versions.begin_selection(shown)
            seen.append((versions.requested(shown) or {}).get('media'))

        win = self.window(self.movie())
        win.openResult = mock.Mock(side_effect=page)
        with mock.patch.object(copies, 'showOptionsDialog', return_value=1):
            self.assertTrue(win.openFrom())
        self.assertEqual(seen, ['uhd'])
        later = self.movie()
        versions.begin_selection(later)
        self.assertIsNone(versions.requested(later))
        self.assertEqual(version_state.saved(later, ''), {})
