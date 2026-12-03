"""
plexnet.watchtogether.RelayLink: the Plex Watch Together relay connection the session supervisor runs on - the
add-on's own WebSocket client (lib/ws.py) read on a thread of its own: the upgrade to wss://<syncplayHost>:<port>/ws
with Plex Web's Origin and no credentials, JSON out, every text frame in, and one on_close however it ends.
"""

import json
import queue
import threading

from plexnet import watchtogether

from lib import ws

from .base import KodiTestCase


class FakeSocket:
    """lib.ws.WebSocket as the relay link uses it: frames in from a queue, frames out recorded."""

    def __init__(self, url, headers=None, protocols=None, refuse=None):
        self.url, self.headers, self.protocols, self.refuse = url, headers, protocols, refuse
        self.inbox = queue.Queue()
        self.sent = []
        self.closed = threading.Event()

    def open(self):
        if self.refuse:
            raise self.refuse
        return self

    def receive(self):
        return self.inbox.get(timeout=5)

    def send(self, text):
        if self.closed.is_set():
            raise OSError('closed')
        self.sent.append(json.loads(text))

    def close(self, code=1000, send=True):
        self.closed.set()
        self.inbox.put(None)


class RelayLinkTest(KodiTestCase):
    def link(self, refuse=None, on_message=None):
        self.events = []
        self.ended = threading.Event()
        self.sockets = []

        def factory(url, headers=None, protocols=None):
            sock = FakeSocket(url, headers, protocols, refuse)
            self.sockets.append(sock)
            return sock

        def on_close(reason):
            self.events.append(('close', reason))
            self.ended.set()

        link = watchtogether.RelayLink(
            'pop-fra00.syncplay.plex.services',
            7776,
            lambda: self.events.append(('open',)),
            on_message or (lambda text: self.events.append(('message', text))),
            on_close,
            socket_factory=factory,
        )
        self.addCleanup(link.close)
        return link

    def socket(self):
        """The link's socket, once its thread has made it."""
        for _ in range(500):
            if self.sockets:
                return self.sockets[0]
            threading.Event().wait(0.01)
        self.fail('the link made no socket')

    def test_the_upgrade_goes_to_the_rooms_relay_with_plex_webs_origin_and_no_credentials(self):
        link = self.link()
        link.start()
        link.close()
        self.assertTrue(self.ended.wait(5))

        sock = self.sockets[0]
        self.assertEqual(sock.url, 'wss://pop-fra00.syncplay.plex.services:7776/ws')
        self.assertEqual(sock.headers, {'Origin': 'https://app.plex.tv'})
        self.assertFalse(sock.protocols)

    def test_frames_in_reach_on_message_after_on_open_then_one_close(self):
        link = self.link()
        link.start()
        sock = self.socket()
        sock.inbox.put('{"Hello": {}}')
        sock.inbox.put('{"List": {}}')
        sock.inbox.put(None)  # the relay closed it

        self.assertTrue(self.ended.wait(5))
        self.assertEqual(
            self.events,
            [('open',), ('message', '{"Hello": {}}'), ('message', '{"List": {}}'), ('close', 'closed by the relay')],
        )

    def test_a_refused_upgrade_closes_without_opening(self):
        link = self.link(refuse=ws.HandshakeError('upgrade refused: 502', 502))
        link.start()

        self.assertTrue(self.ended.wait(5))
        self.assertEqual(self.events, [('close', 'connect failed (HandshakeError)')])

    def test_send_goes_out_as_json(self):
        link = self.link()
        opened = threading.Event()
        link.on_open = opened.set
        link.start()
        self.assertTrue(opened.wait(5))

        link.send({'List': {}})

        self.assertEqual(self.sockets[0].sent, [{'List': {}}])

    def test_a_send_before_the_upgrade_fails(self):
        with self.assertRaises(OSError):
            self.link().send({'List': {}})

    def test_a_failed_send_ends_the_link(self):
        link = self.link()
        opened = threading.Event()
        link.on_open = opened.set
        link.start()
        self.assertTrue(opened.wait(5))
        self.sockets[0].closed.set()  # the connection died under us

        with self.assertRaises(OSError):
            link.send({'List': {}})

        self.assertTrue(self.ended.wait(5))

    def test_a_failing_callback_ends_the_link(self):
        def boom(text):
            raise ValueError('bad frame')

        link = self.link(on_message=boom)
        link.start()
        self.socket().inbox.put('{}')

        self.assertTrue(self.ended.wait(5))
        self.assertEqual(self.events[-1], ('close', 'callback failed (ValueError)'))
        self.assertTrue(self.sockets[0].closed.is_set())
