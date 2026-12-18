"""
Starting a long audio playlist (pannal/plex-for-kodi PR #318 by Snuffpig): every track's Kodi item was built before
the first note - a Plex request each for tracks not yet loaded, about 40 ms a track on a low-powered box. A local
playlist now builds the tracks up to the chosen one, starts, and adds the rest in the background, in order, then says
the queue changed. One track that fails to load is skipped, not the rest; a newer playback (or Kodi closing) stops
the fill. A server queue, or one Kodi shuffles, is still built whole first: those need every track in place.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player

from .base import KodiTestCase


class Thread:
    """threading.Thread run only when the test says so: the fill after playback has started."""

    def __init__(self, target, args=(), name=None):
        self.target, self.args = target, args
        self.daemon = False

    def start(self):
        PlaylistStartTest.started.append(self)

    def run(self):
        self.target(*self.args)


def playlist(count, remote=False, shuffled=False):
    tracks = [SimpleNamespace(ratingKey=str(n)) for n in range(count)]
    return SimpleNamespace(items=lambda: tracks, isRemote=remote, startShuffled=shuffled, sourcePath='',
                           ratingKey='pl')


class Kodi:
    """Kodi's music playlist: the urls added, in order."""

    def __init__(self):
        self.urls = []

    def add(self, url, li=None, index=-1):
        self.urls.append(url)

    def clear(self):
        self.urls = []

    def shuffle(self):
        pass

    def size(self):
        return len(self.urls)


class PlaylistStartTest(KodiTestCase):
    started: list = []  # noqa: RUF012 - the fill threads started, read by the tests

    def setUp(self):
        super().setUp()
        PlaylistStartTest.started = []
        self.kodi = Kodi()
        self.p = player.PlexPlayer.__new__(player.PlexPlayer)
        self.p.bgmPlaying = False
        self.p.stopAndWait = mock.Mock()
        self.p.trigger = mock.Mock()
        self.atPlay = None
        def play(plist, startpos=-1, **kwargs):
            self.atPlay = (list(self.kodi.urls), startpos)
        self.p.play = play
        self.p.createTrackListItem = mock.Mock(side_effect=self.build)
        self.failing = ()
        for patch in (mock.patch.object(player.threading, 'Thread', Thread),
                      mock.patch.object(player, 'AudioPlayerHandler'),
                      mock.patch.object(player.plexplayer, 'PlexAudioPlayer'),
                      mock.patch.object(player.xbmc, 'PlayList', return_value=self.kodi),
                      mock.patch.object(player.xbmc, 'executebuiltin')):
            patch.start()
            self.addCleanup(patch.stop)

    def build(self, track, fanart=None, index=0):
        if track.ratingKey in self.failing:
            raise RuntimeError('Plex hiccup')
        return f'track/{track.ratingKey}#{index}', None

    def fill(self):
        for thread in PlaylistStartTest.started:
            thread.run()

    def test_it_starts_after_the_chosen_track_and_queues_the_rest(self):
        self.p.playAudioPlaylist(playlist(50), startpos=4)
        self.assertEqual(self.atPlay, ([f'track/{n}#{n + 1}' for n in range(5)], 4))
        self.fill()
        self.assertEqual(self.kodi.urls, [f'track/{n}#{n + 1}' for n in range(50)])
        self.p.trigger.assert_called_with('playlist.changed')

    def test_from_the_top_it_starts_after_the_first(self):
        self.p.playAudioPlaylist(playlist(3))
        self.assertEqual(self.atPlay[0], ['track/0#1'])
        self.fill()
        self.assertEqual(len(self.kodi.urls), 3)

    def test_a_server_queue_or_a_kodi_shuffle_is_built_whole_first(self):
        for remote, shuffled in ((True, False), (False, True)):
            with self.subTest(remote=remote, shuffled=shuffled):
                PlaylistStartTest.started = []
                self.p.playAudioPlaylist(playlist(20, remote=remote, shuffled=shuffled), startpos=2)
                self.assertEqual(len(self.atPlay[0]), 20)
                self.assertEqual(PlaylistStartTest.started, [])

    def test_a_track_that_fails_is_skipped_not_the_rest(self):
        self.failing = ('7',)
        self.p.playAudioPlaylist(playlist(10))
        self.fill()
        self.assertEqual(len(self.kodi.urls), 9)
        self.assertNotIn('7', [url.split('/')[1].split('#')[0] for url in self.kodi.urls])

    def test_a_newer_playback_stops_the_fill(self):
        self.p.playAudioPlaylist(playlist(10))
        self.p.handler = object()  # another playback started meanwhile
        self.fill()
        self.assertEqual(len(self.kodi.urls), 1)
