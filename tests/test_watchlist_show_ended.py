"""
Watchlist auto-remove keeps a show on until it has ended and all of it is watched. Catching up on a show still airing
took it off as soon as every episode on the server was played. A show comes off only once Discover says it's ended (no
isContinuingSeries) and the server holds at least the episodes Discover lists outside the specials (season 0). Discover
not answering keeps it on. A film is unaffected.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from lib.windows.mixins import watchlist  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Discover(object):
    def __init__(self, continuing=False, seasons=(('1', 10), ('2', 8)), fail=False):
        self.continuing, self.seasons, self.fail = continuing, seasons, fail

    def query(self, path):
        if self.fail:
            raise IOError('no answer')
        root = ElementTree.Element('MediaContainer')
        if path.endswith('/children'):
            for index, count in self.seasons:
                ElementTree.SubElement(root, 'Directory', index=index, leafCount=str(count))
        else:
            attrib = {'isContinuingSeries': '1'} if self.continuing else {}
            ElementTree.SubElement(root, 'Directory', **attrib)
        return root


def season(index, count):
    return mock.Mock(index=mock.Mock(asInt=lambda: index), leafCount=mock.Mock(asInt=lambda: count))


def show(have=((0, 2), (1, 10), (2, 8))):
    ref = mock.Mock(TYPE='show', guid='plex://show/5d9c', ratingKey='7')
    ref.seasons.return_value = [season(i, n) for i, n in have]
    return ref


class ShowFinishedTest(KodiTestCase):
    def finished(self, ref, discover):
        manager = mock.Mock(getDiscoverServer=lambda: discover)
        with mock.patch.object(watchlist.pnUtil, 'SERVERMANAGER', manager, create=True):
            return watchlist.showFinished(ref)

    def test_ended_and_every_episode_here(self):
        self.assertTrue(self.finished(show(), Discover()))

    def test_still_airing_stays(self):
        self.assertFalse(self.finished(show(), Discover(continuing=True)))

    def test_episodes_the_server_hasnt_got_stay(self):
        self.assertFalse(self.finished(show(have=((1, 10), (2, 5))), Discover()))

    def test_specials_dont_count(self):
        self.assertTrue(self.finished(show(have=((1, 10), (2, 8))), Discover(seasons=(('0', 4), ('1', 10), ('2', 8)))))

    def test_discover_not_answering_keeps_it_on(self):
        self.assertFalse(self.finished(show(), Discover(fail=True)))

    def test_a_film_or_a_show_without_a_plex_guid_is_not_held(self):
        self.assertTrue(self.finished(mock.Mock(TYPE='movie'), Discover(fail=True)))
        self.assertTrue(self.finished(mock.Mock(TYPE='show', guid='local://7'), Discover(fail=True)))


class AutoRemoveTest(KodiTestCase):
    def test_a_watched_airing_show_stays_on(self):
        ref = mock.Mock(TYPE='show', guid='plex://show/5d9c', isFullyWatched=True)
        with mock.patch.object(watchlist.util, 'getUserSetting', return_value=True), \
                mock.patch.object(watchlist.pnUtil, 'ACCOUNT', mock.Mock(isOffline=False), create=True), \
                mock.patch.object(watchlist, 'showFinished', return_value=False), \
                mock.patch.object(watchlist, 'removeFromWatchlistBlind') as remove:
            watchlist.autoRemoveFromWatchlist(ref, fully_watched=True)
        remove.assert_not_called()

    def test_a_watched_ended_show_comes_off(self):
        ref = mock.Mock(TYPE='show', guid='plex://show/5d9c', isFullyWatched=True)
        with mock.patch.object(watchlist.util, 'getUserSetting', return_value=True), \
                mock.patch.object(watchlist.pnUtil, 'ACCOUNT', mock.Mock(isOffline=False), create=True), \
                mock.patch.object(watchlist, 'showFinished', return_value=True), \
                mock.patch.object(watchlist, 'removeFromWatchlistBlind') as remove:
            watchlist.autoRemoveFromWatchlist(ref, fully_watched=True)
        remove.assert_called_once_with(ref.guid, ref)
