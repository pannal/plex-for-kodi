"""
A video play queue's items are sent without the cast and crew lists and the like, which nothing reads from a queue's
items - half the size (497 kB to 230 kB for a 21-film window). Everything playback reads is still asked for, and
music queues are asked for whole. Ported from Plex Uno 85aa25a9.
"""

from kodienv import ENV

ENV.abort_requested = True
from plexnet import playqueue  # noqa: E402
from plexnet.playqueue import PlayOptions  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class QueueRequestOptionsTest(KodiTestCase):
    def setUp(self):
        super(QueueRequestOptionsTest, self).setUp()
        ensure_plex_interface()

    def params(self, queueType):
        queue = playqueue.PlayQueue.__new__(playqueue.PlayQueue)
        queue.type = queueType
        queue.options = PlayOptions()
        queue.requestedWindow = None
        asked = {}

        class Request(object):
            def addParam(self, key, value):
                asked[key] = value
        queue.addRequestOptions(Request())
        return asked

    def test_a_video_queue_leaves_out_the_cast_and_crew(self):
        excluded = self.params('video')['excludeElements'].split(',')
        self.assertIn('Role', excluded)
        for kept in ('Media', 'Chapter', 'Marker', 'Guid', 'Image', 'UltraBlurColors'):
            self.assertNotIn(kept, excluded)

    def test_a_music_queue_is_asked_for_whole(self):
        self.assertNotIn('excludeElements', self.params('audio'))
