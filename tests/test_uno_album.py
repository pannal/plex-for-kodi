"""
The album screen in the uno theme: its header's meta line (album.meta: release date, then genres) and playing.here,
whether the music playing comes from this album's own queue - the rows' now-playing accent needs it as well as the
track's id, so a track of the album playing from Popular Tracks or a playlist isn't marked as playing here. The queue
says what it was built from (PlayQueue.sourcePath, from PMS's playQueueSourceURI).
"""

import datetime
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import playqueue  # noqa: E402
from lib import player  # noqa: E402
from lib.windows import tracks  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class QueueSourceTest(KodiTestCase):
    def test_a_path_as_the_queue_request_sends_it(self):
        self.assertEqual(playqueue.queueSourcePath('/library/sections/1/all?type=10&unwatchedLeaves=1'),
                         '/library/sections/1/all?sourceType=10&unwatched=1')
        self.assertEqual(playqueue.queueSourcePath('/library/metadata/5/children?x=1&type=10'),
                         '/library/metadata/5/children?x=1&sourceType=10')
        self.assertEqual(playqueue.queueSourcePath('/hubs/search?query=x&type=10'), '/hubs/search?query=x&type=10')

    def test_an_albums_children_are_the_album(self):
        self.assertTrue(playqueue.sameQueueSource('/library/metadata/5/children', '/library/metadata/5'))
        self.assertFalse(playqueue.sameQueueSource('/library/metadata/5', '/library/metadata/6'))
        self.assertFalse(playqueue.sameQueueSource('', '/library/metadata/6'))

    def test_what_a_queue_was_built_from(self):
        pq = playqueue.PlayQueue.__new__(playqueue.PlayQueue)
        pq.container = None
        self.assertEqual(pq.sourcePath, '')
        for uri, path in (('library://abc/directory/%2Flibrary%2Fmetadata%2F31785', '/library/metadata/31785'),
                          ('library://abc/item/%2Flibrary%2Fmetadata%2F31785', '/library/metadata/31785'),
                          ('library://abc/playlist/%2Fplaylists%2F9', '')):
            pq.container = {'playQueueSourceURI': uri}
            self.assertEqual(pq.sourcePath, path, uri)


class PlayingFromTest(KodiTestCase):
    def player(self, source, playing=True):
        p = player.PlexPlayer.__new__(player.PlexPlayer)
        p.handler = player.AudioPlayerHandler.__new__(player.AudioPlayerHandler)
        p.handler.playQueue = SimpleNamespace(sourcePath=source)
        p.isPlayingAudio = lambda: playing
        return p

    def test_the_album_queue_plays_from_the_album(self):
        self.assertTrue(self.player('/library/metadata/5').isPlayingAudioFrom('/library/metadata/5'))
        self.assertTrue(self.player('/library/metadata/5/children').isPlayingAudioFrom('/library/metadata/5'))

    def test_anything_else_does_not(self):
        self.assertFalse(self.player('/library/metadata/6').isPlayingAudioFrom('/library/metadata/5'))
        self.assertFalse(self.player('/library/metadata/5', playing=False).isPlayingAudioFrom('/library/metadata/5'))
        self.assertFalse(self.player('').isPlayingAudioFrom('/library/metadata/5'))


class V(str):
    def asDatetime(self, fmt=None):
        day = datetime.datetime.strptime(self, '%Y-%m-%d')
        return day.strftime(fmt) if fmt else day


class AlbumTest(KodiTestCase):
    def window(self, **album):
        win = tracks.AlbumWindow.__new__(tracks.AlbumWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        values = dict(ratingKey='5', year='1998', originallyAvailableAt=V('1998-03-16'),
                      genres=lambda: [SimpleNamespace(tag='Electronic'), SimpleNamespace(tag='Downtempo')])
        values.update(album)
        win.album = SimpleNamespace(**values)
        return win

    def test_its_meta_line(self):
        self.assertEqual(self.window().albumMetaLine(), u'16 Mar 1998 \u2022 Electronic \u2022 Downtempo')
        self.assertEqual(self.window(originallyAvailableAt=V('1998-01-01'), genres=lambda: []).albumMetaLine(), '1998')
        self.assertEqual(self.window(originallyAvailableAt=None, year='', genres=lambda: []).albumMetaLine(), '')

    def test_playing_here(self):
        win = self.window()
        with mock.patch.object(player.PLAYER, 'isPlayingAudioFrom', return_value=True) as playing:
            win.updatePlayingHere()
        playing.assert_called_once_with('/library/metadata/5')
        self.assertEqual(win.props['playing.here'], '1')
