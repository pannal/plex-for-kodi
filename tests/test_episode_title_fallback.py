"""
PVR recordings without EPG data (pannal/plex-for-kodi PR #314 by Snuffpig, upstream #282).

Plex stores such a recording's episode title as "", so it showed with no text - and, its art missing, as an invisible
card. An episode with a blank title takes its show's title, else its season's, else "Episode <n>". It's the episode's
title as everything reads it: item.title and item.get('title') alike (grid labels, search).

And a library's grid has a slot per item the server counted; a chunk with more items than that (as such libraries
return) stopped filling the grid at the first one past the end. The grid now grows to take them.
"""

import threading
import xml.etree.ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui, library

from .base import KodiTestCase, ensure_plex_interface


def episode(**attrib):
    ensure_plex_interface()
    from plexnet import video

    data = ET.Element('Video', dict({'type': 'episode', 'ratingKey': '9', 'key': '/library/metadata/9'}, **attrib))
    return video.Episode(data, initpath='/library/sections/2/all', server=mock.Mock())


class EpisodeTitleTest(KodiTestCase):
    def test_a_blank_title_falls_back(self):
        for attrib, title in (
                ({'title': '', 'grandparentTitle': 'Disordered Eating', 'parentTitle': 'Season 1', 'index': '3'},
                 'Disordered Eating'),
                ({'title': '  ', 'parentTitle': 'Season 1', 'index': '3'}, 'Season 1'),
                ({'title': '', 'index': '3'}, 'Episode 3'),
                ({'index': '3'}, 'Episode 3'),
                ({'title': ''}, '')):
            with self.subTest(**attrib):
                item = episode(**attrib)
                self.assertEqual(item.title, title)
                self.assertEqual(item.get('title'), title)

    def test_a_title_stays_its_own(self):
        item = episode(title='The Pilot', grandparentTitle='Show', index='1')
        self.assertEqual(item.title, 'The Pilot')
        self.assertEqual(item.get('title'), 'The Pilot')


class Panel(list):
    """The library grid: indexing past its end fails as Kodi's list control does."""
    def size(self):
        return len(self)

    def addItem(self, item):
        self.append(item)

    def __getitem__(self, pos):
        if not 0 <= pos < len(self):
            raise RuntimeError('CListControl::GetListItem - index out of bounds')
        return list.__getitem__(self, pos)


def items(kind, count):
    """Server items of a kind (plexnet's own, as a chunk brings them), each with its art."""
    ensure_plex_interface()
    from plexnet import audio, video

    server = mock.Mock()
    server.getImageTranscodeURL.return_value = 'http://pms/photo/:/transcode?url=thumb'
    cls, tag = {'episode': (video.Episode, 'Video'), 'album': (audio.Album, 'Directory'),
                'movie': (video.Movie, 'Video')}[kind]
    return [cls(ET.Element(tag, {'type': kind, 'ratingKey': str(n), 'key': f'/library/metadata/{n}',
                                 'title': f'Item {n}', 'index': '1', 'parentIndex': '1', 'thumb': f'/thumb/{n}',
                                 'art': f'/art/{n}', 'year': '2001', 'duration': '60000'}),
                initpath='/library/sections/2/all', server=server) for n in range(count)]


class GridBoundsTest(KodiTestCase):
    def chunk(self, itemType, section, chunk, slots=1):
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.showPanelControl = Panel(kodigui.ManagedListItem('') for _ in range(slots))
        win.lock = threading.Lock()
        win.closing = False
        win._listGeneration = None
        win.setBackground = mock.Mock()
        win.setBoolProperty = mock.Mock()
        win.section = mock.Mock(type=section, TYPE=section)
        win.sort = None
        with mock.patch.object(library, 'ITEM_TYPE', itemType), \
                mock.patch.object(library.kodigui, 'themeShipsTemplates', return_value=False):
            win._chunkCallback(chunk, 0)
        return win.showPanelControl

    def test_a_chunk_longer_than_the_grid_fills_every_item(self):
        for itemType, section, kind in (('episode', 'show', 'episode'), ('album', 'artist', 'album'),
                                        (None, 'movie', 'movie')):
            with self.subTest(itemType=itemType):
                chunk = items(kind, 3)
                panel = self.chunk(itemType, section, chunk)
                self.assertEqual(len(panel), 3)
                self.assertEqual([mli.getProperty('index') for mli in panel], ['0', '1', '2'])
                self.assertEqual([mli.dataSource for mli in panel], chunk)
