# coding=utf-8
"""A play queue takes the last shuffle state asked for, even when asked again before the server answered the first."""

from __future__ import absolute_import

from unittest import mock

from plexnet import playqueue, util as pnUtil

from .base import KodiTestCase, ensure_plex_interface


class PendingShuffleTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        ensure_plex_interface()
        self.sent = []
        app = mock.Mock()
        app.startRequest.side_effect = lambda request, context: self.sent.append((request.path, context))
        patcher = mock.patch.object(pnUtil, 'APP', app)
        patcher.start()
        self.addCleanup(patcher.stop)
        server = mock.Mock()
        server.buildUrl.side_effect = lambda path, includeToken=False: 'http://plex' + path
        self.queue = playqueue.PlayQueue(server, 'video')
        self.queue.id = 7

        def onResponse(queue, request, response, context):
            queue.isShuffled = self.answerWith

        # the server's answer sets the queue's state; the rest of the response is not what is tested
        patcher = mock.patch.object(playqueue.PlayQueue, 'onResponse', onResponse)
        patcher.start()
        self.addCleanup(patcher.stop)

    def answer(self, shuffled):
        """The server answers the oldest request not yet answered with the queue's new shuffle state."""
        _, context = self.sent[self._answered]
        self._answered += 1

        self.answerWith = shuffled
        context.completionCallback.func(None, None, context)

    _answered = 0

    def paths(self):
        return [path.rsplit('/', 1)[-1] for path, _ in self.sent]

    def test_a_second_ask_before_the_answer_goes_out_after_it(self):
        self.queue.setShuffle(True)
        self.queue.setShuffle(False)
        self.assertEqual(self.paths(), ['shuffle'])

        self.answer(True)
        self.assertEqual(self.paths(), ['shuffle', 'unshuffle'])

        self.answer(False)
        self.assertFalse(self.queue.isShuffled)

    def test_only_the_last_of_several_asks_goes_out(self):
        for state in (True, False, True):
            self.queue.setShuffle(state)
        self.answer(True)
        self.assertEqual(self.paths(), ['shuffle'])

    def test_an_ask_for_the_state_the_answer_brings_sends_nothing_more(self):
        self.queue.setShuffle(True)
        self.queue.setShuffle(False)
        self.queue.setShuffle(True)
        self.answer(True)
        self.assertEqual(self.paths(), ['shuffle'])

    def test_a_new_ask_after_the_answer_goes_straight_out(self):
        self.queue.setShuffle(True)
        self.answer(True)
        self.queue.setShuffle(False)
        self.assertEqual(self.paths(), ['shuffle', 'unshuffle'])

    def test_asking_for_the_state_it_has_sends_nothing(self):
        self.queue.setShuffle(False)
        self.assertEqual(self.sent, [])
