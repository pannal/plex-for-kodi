# coding=utf-8
"""The library sort button must open its dropdown for every item type."""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest.mock import Mock, patch

from kodienv import ENV

ENV.abort_requested = True  # lets lib.player's monitor thread exit, see test_dropdown.py
from lib.windows import library  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class LibrarySortTest(KodiTestCase):
    def click_sort(self, section_type, item_type, sort='titleSort', choice=None):
        """Click the sort button, pick `choice` and return the window and the offered options."""
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.section = SimpleNamespace(TYPE=section_type)
        win.sort = sort
        win.sortDesc = False
        win.librarySettings = Mock()
        win.getBoolProperty = Mock(return_value=False)
        win.setProperty = Mock()
        win.sortShowPanel = Mock()

        def pick(options, *args, **kwargs):
            self.options = options
            return next((o for o in options if o['type'] == choice), None)

        with patch.object(library, 'ITEM_TYPE', item_type), \
                patch.object(library.dropdown, 'showDropdown', side_effect=pick):
            win.sortButtonClicked()
        return win, self.options

    def test_sort_button_opens_for_every_music_view(self):
        for item_type in ('artist', 'album', 'collection', 'track'):
            with self.subTest(item_type=item_type):
                _, options = self.click_sort('artist', item_type)
                self.assertTrue(all(o['title'] and o['display'] for o in options))

    def test_albums_can_be_sorted_by_artist(self):
        win, _ = self.click_sort('artist', 'album', choice='artist.titleSort')

        self.assertEqual(win.sort, 'artist.titleSort')
        self.assertFalse(win.sortDesc)
        win.setProperty.assert_called_once_with('sort.display', 'By Artist')
        win.sortShowPanel.assert_called_once_with('artist.titleSort', True)
