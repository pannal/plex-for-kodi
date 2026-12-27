# coding=utf-8
"""
The socket loop a watch-together room's socket (silonet.room.RoomSocket, jellynet.syncplay.SyncPlaySocket) shares: send
a frame while connected, and keep reconnecting - backing off after a failed connection, a moment after a dropped one -
until the socket is stopped or ends for good. Neutral: each package imports it, never the other.
"""

import json


class SocketLoop:
    """Mixin for a socket class. It supplies send() and run(); the class supplies the log function (log, from its
    package), what to call itself on the log (name), _connect() (a socket, or None) and _listen(sock), and holds
    _lock, _sock, _stopped, ended and wait."""

    name = 'socket'
    log = None

    def send(self, message):
        """Send a JSON frame while connected; False when not or when the send fails (the frame is dropped)."""
        with self._lock:
            sock = self._sock
        if sock is None:
            return False
        try:
            sock.send(json.dumps(message))
            return True
        except OSError:
            return False

    def run(self):
        failures = 0
        while not self._stopped.is_set() and self.ended is None:
            sock = self._connect()
            if sock is None:
                if self.ended is None and not self._stopped.is_set():
                    failures += 1
                    self.wait(min(30, 2**failures))
                continue
            failures = 0
            self._listen(sock)
            if self.ended is None and not self._stopped.is_set():
                self.wait(1)
        self.log(f'{self.name} ended: {self.ended or "stopped"}')
