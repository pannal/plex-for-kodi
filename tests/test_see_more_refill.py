"""
When a group changes, a grid tile is refilled with another card. The tile showed the first card's watched tick and
unwatched count; the new card has to start clean.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import kodigui  # noqa: E402

from . import test_modern2027_see_more  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from .test_version_sources import film  # noqa: E402


class RefillTest(KodiTestCase):
    def movie(self, key, **attrs):
        node = film(key, guid='plex://movie/' + key)
        node.attrib.update(attrs)
        return video.Movie(node, server=mock.Mock(uuid='media', sourceType='plex'))

    def test_a_refilled_tile_drops_the_old_cards_watched_state(self):
        ensure_plex_interface()
        win = test_modern2027_see_more.gridWindow(test_modern2027_see_more.hub(1))
        win.thumbFor = lambda obj: ''
        tile = kodigui.ManagedListItem('', data_source=None)
        win.fillItem(tile, self.movie('1', viewCount='1'))
        self.assertEqual(tile.getProperty('watched'), '1')
        tile.setProperty('unwatched.count', '5')
        tile.setProperty('unwatched.count.large', '1')

        win.fillItem(tile, self.movie('2'))
        self.assertEqual(tile.getProperty('watched'), '')
        self.assertEqual(tile.getProperty('unwatched.count'), '')
        self.assertEqual(tile.getProperty('unwatched.count.large'), '')
