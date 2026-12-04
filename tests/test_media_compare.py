"""
A media item equals another with its ratingKey; anything else - None most of all - isn't it. A play queue with no
current item yet (between a track starting and the queue catching up) has no previous or next item, rather than
raising.
"""

from kodienv import ENV

ENV.abort_requested = True
from plexnet import media, playqueue  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def item(key):
    obj = media.MediaItem.__new__(media.MediaItem)
    obj.ratingKey = key
    return obj


class Queue(playqueue.PlayQueue):
    def __init__(self, entries, current):
        self._entries, self._current = entries, current
        self.isRepeat = self.isRepeatOne = self.allowSkipNext = False

    def items(self):
        return self._entries

    def current(self):
        return self._current

    def isWindowed(self):
        # all of it held: no more on the server at either end
        return False


class MediaCompareTest(KodiTestCase):
    def test_an_item_is_not_none(self):
        self.assertFalse(item('1') == None)  # noqa: E711 - the comparison under test
        self.assertTrue(item('1') != None)  # noqa: E711
        self.assertNotIn(None, [item('1')])

    def test_the_same_ratingkey_is_the_same_item(self):
        self.assertEqual(item('1'), item('1'))
        self.assertNotEqual(item('1'), item('2'))

    def test_a_queue_with_no_current_item_has_no_neighbours(self):
        queue = Queue([item('1'), item('2')], None)
        self.assertFalse(queue.hasPrev())
        self.assertFalse(queue.hasNext())

    def test_a_queue_with_a_current_item(self):
        first, second = item('1'), item('2')
        self.assertTrue(Queue([first, second], second).hasPrev())
        self.assertFalse(Queue([first, second], first).hasPrev())
