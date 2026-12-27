"""
Opening a connection waits for the socket, not a fixed sleep.

plexnet connects with a non-blocking socket so a request can be cancelled while it
connects. The wait loop used to sleep 10 ms before the first attempt and between
attempts, so every new connection cost at least 10-20 ms even to a server on the LAN,
and the sleeping threads kept waking the GIL while the UI thread worked.
"""

import gc
import socket
import threading
import time
import unittest
import warnings

from tests.base import ensure_plex_interface

ensure_plex_interface()

from plexnet import asyncadapter


class AsyncConnectTest(unittest.TestCase):
    def setUp(self):
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.bind(("127.0.0.1", 0))
        self.server.listen(64)
        self.port = self.server.getsockname()[1]

    def tearDown(self):
        self.server.close()

    def connection(self, port=None):
        return asyncadapter.AsyncHTTPConnection("127.0.0.1", port or self.port, timeout=5)

    def test_connecting_to_a_listening_port_takes_no_fixed_sleep(self):
        times = []
        for _ in range(20):
            start = time.perf_counter()
            sock = self.connection().create_connection(("127.0.0.1", self.port), timeout=5)
            times.append(time.perf_counter() - start)
            sock.close()
        times.sort()
        # the median connect is far below the old 10 ms floor
        self.assertLess(times[len(times) // 2], 0.005)

    def test_a_refused_port_still_fails(self):
        unused = socket.socket()
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
        unused.close()
        with self.assertRaises((socket.error, asyncadapter.ConnectTimeoutError)):
            self.connection(port).create_connection(("127.0.0.1", port), timeout=1)

    def test_failed_connects_close_their_socket(self):
        conn = asyncadapter.AsyncHTTPConnection("10.255.255.1", 80, timeout=10)
        threading.Timer(0.1, conn.cancel).start()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            with self.assertRaises((asyncadapter.CanceledException, socket.error)):
                conn.create_connection(("10.255.255.1", 80), timeout=10)
            gc.collect()
        self.assertEqual([str(w.message) for w in caught if issubclass(w.category, ResourceWarning)], [])

    def test_cancel_stops_a_pending_connect(self):
        # 10.255.255.1 is not routable: the connect stays in progress until cancelled
        conn = asyncadapter.AsyncHTTPConnection("10.255.255.1", 80, timeout=10)
        threading.Timer(0.2, conn.cancel).start()
        start = time.perf_counter()
        with self.assertRaises((asyncadapter.CanceledException, socket.error)):
            conn.create_connection(("10.255.255.1", 80), timeout=10)
        self.assertLess(time.perf_counter() - start, 1.0)
