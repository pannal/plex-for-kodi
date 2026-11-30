"""
A film without a library section (a Watchlist/Discover film) has no collection rows: both ways to a collection's
listing are in the film's section, so each row 404'd on /library/sections//all. Ported from Plex Uno d9ca0875.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import preplay  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Row(object):
    def __init__(self):
        self.cleared = False

    def reset(self):
        self.cleared = True


class NoSectionTest(KodiTestCase):
    def test_no_rows_and_no_request(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock(type='movie')
        win.video.collections.return_value = [mock.Mock(tag='Alien')]
        win.video.getLibrarySectionId.return_value = ''
        win.collectionListControls = [Row(), Row()]
        win.collectionPaginators = [None, None]
        props = {}
        win.setProperty = props.__setitem__
        win.fromWatchlist = True
        with mock.patch.object(preplay.plexobjects, 'listItems') as listItems:
            win.fillCollections()
        listItems.assert_not_called()
        win.video.server.query.assert_not_called()
        self.assertTrue(all(row.cleared for row in win.collectionListControls))
