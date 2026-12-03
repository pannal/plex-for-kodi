"""
The show screen's runtime (pannal/plex-for-kodi PR #325 by Snuffpig). A matched show carries a typical episode's
length; an unmatched one (a PVR recording, say) has none and showed "0 seconds" though its episode has a length.
It now takes the first episode on deck that has one, else - unless it's a watchlist item - the show's first
episode's; with none anywhere, no runtime at all.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util
from lib.windows import subitems

from .base import KodiTestCase

HOUR = 3600000


class Value(str):
    def asInt(self):
        return int(self or 0)

    def asFloat(self):
        return float(self or 0)


def episode(duration):
    return SimpleNamespace(duration=Value(str(duration)), viewOffset=Value(''))  # not started: no viewOffset


def show(fixed=0, onDeck=(), leafCount=0, episodes=()):
    item = mock.MagicMock(type='show', onDeck=list(onDeck), leafCount=Value(str(leafCount)),
                          viewedLeafCount=Value('0'), isPlayed=False, unViewedLeafCount=leafCount)
    item.fixedDuration.return_value = fixed
    item.episodes.return_value = list(episodes)
    item.get.return_value = ''
    item.roles = None
    item.genres.return_value = []
    item.selectedAudioStream.return_value = None
    item.selectedSubtitleStream.return_value = None
    return item


class ShowDurationTest(KodiTestCase):
    def duration(self, item, fromWatchlist=False):
        win = subitems.ShowWindow.__new__(subitems.ShowWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and '1' or '')
        win.mediaItem = item
        win.fromWatchlist = fromWatchlist
        win.wl_availability = True
        win.progressImageControl = mock.Mock()
        for name in ('setSummary', 'updateBackgroundFrom', 'setSeasonCount', 'populateRatings'):
            setattr(win, name, mock.Mock())
        with mock.patch.object(subitems.util, 'clearLogoFrom', return_value=''):
            win.updateProperties()
        return win.props['duration']

    def test_a_matched_show_keeps_its_own(self):
        item = show(fixed=HOUR, onDeck=[episode(2 * HOUR)], leafCount=3, episodes=[episode(3 * HOUR)])
        self.assertEqual(self.duration(item), util.durationToText(HOUR))
        item.episodes.assert_not_called()

    def test_an_unmatched_show_takes_the_first_episode_on_deck_with_a_length(self):
        item = show(onDeck=[episode(0), episode(2 * HOUR)], leafCount=3, episodes=[episode(3 * HOUR)])
        self.assertEqual(self.duration(item), util.durationToText(2 * HOUR))
        item.episodes.assert_not_called()

    def test_with_nothing_on_deck_its_first_episode(self):
        item = show(leafCount=3, episodes=[episode(3 * HOUR)])
        self.assertEqual(self.duration(item), util.durationToText(3 * HOUR))
        item.episodes.assert_called_once_with(limit=1)

    def test_none_anywhere_shows_no_runtime(self):
        for item, fromWatchlist in ((show(leafCount=3, episodes=[episode(0)]), False),
                                    (show(), False),
                                    (show(leafCount=3, episodes=[episode(3 * HOUR)]), True)):
            with self.subTest(fromWatchlist=fromWatchlist):
                self.assertEqual(self.duration(item, fromWatchlist), '')
                if fromWatchlist or not item.leafCount.asInt():
                    item.episodes.assert_not_called()
