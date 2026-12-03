"""
A small WebSocket client (RFC 6455) for the watch-together rooms: Silo's room socket (decision D26), Jellyfin's
/socket (SyncPlay) and Plex's syncplay relay. Kodi's Python has none, and the add-on bundles no library for it. Text
frames only, which is all the rooms use; frames out are masked, pings are answered, a close ends the connection.
Credentials travel in an upgrade header or a subprotocol, never the URL, and are never logged.
"""

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
TEXT, BINARY, CLOSE, PING, PONG, CONTINUATION = 0x1, 0x2, 0x8, 0x9, 0xA, 0x0
MAX_HEADER = 65536  # bytes of upgrade response read at most
MAX_MESSAGE = 16 * 1024 * 1024  # a message this long ends the connection


class HandshakeError(Exception):
    """The server refused the upgrade (status: its HTTP status) or answered it wrongly (status None)."""

    def __init__(self, message, status=None, body=''):
        super().__init__(message)
        self.status, self.body = status, body


def _headerLine(name, value):
    name, value = str(name), str(value)
    if any(c in name + value for c in '\r\n'):
        raise ValueError('invalid control character in WebSocket header')
    return f'{name}: {value}'


class WebSocket:
    """protocols: the subprotocols offered, in order; the server must choose the first (a later one may carry a
    credential, as Silo's ticket does). headers: extra upgrade headers (Jellyfin's Authorization, the relay's Origin)."""

    def __init__(self, url, headers=None, protocols=None, timeout=10, connect=socket.create_connection):
        self.url, self.timeout, self._connect = url, timeout, connect
        self.headers = dict(headers or {})
        self.protocols = list(protocols or ())
        self.protocol = None
        self.closeCode = None
        self._sock = None
        self._buffer = b''
        self._send = threading.Lock()
        self._closed = False

    def open(self):
        parts = urlsplit(self.url)
        secure = parts.scheme == 'wss'
        host = parts.hostname
        if not host:
            raise HandshakeError('no host to connect to')
        port = parts.port or (443 if secure else 80)
        sock = self._connect((host, port), timeout=self.timeout)
        try:
            if secure:
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=host)
            self._sock = sock
            key = base64.b64encode(os.urandom(16)).decode()
            path = (parts.path or '/') + ('?' + parts.query if parts.query else '')
            default = (secure and port == 443) or (not secure and port == 80)
            # an IPv6 address goes in brackets, as in the URL (RFC 7230, section 5.4)
            hostName = f'[{host}]' if ':' in host else host
            lines = [
                f'GET {path} HTTP/1.1',
                'Host: ' + (hostName if default else f'{hostName}:{port}'),
                'Upgrade: websocket',
                'Connection: Upgrade',
                'Sec-WebSocket-Key: ' + key,
                'Sec-WebSocket-Version: 13',
            ]
            if self.protocols:
                lines.append('Sec-WebSocket-Protocol: ' + ', '.join(self.protocols))
            lines += [_headerLine(name, value) for name, value in self.headers.items()]
            sock.sendall(('\r\n'.join(lines) + '\r\n\r\n').encode())
            status, headers, body = self._response()
            if status != 101:
                raise HandshakeError(f'upgrade refused: {status}', status, body)
            expected = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            chosen = headers.get('sec-websocket-protocol')
            if headers.get('sec-websocket-accept') != expected or (self.protocols and chosen != self.protocols[0]):
                raise HandshakeError('upgrade answered wrongly')
        except BaseException:
            # no upgrade: no open socket left behind
            self._closed = True
            sock.close()
            raise
        self.protocol = chosen
        sock.settimeout(None)
        return self

    def _response(self):
        data = b''
        while b'\r\n\r\n' not in data:
            chunk = self._sock.recv(4096)
            if not chunk or len(data) > MAX_HEADER:
                raise HandshakeError('upgrade answer cut short')
            data += chunk
        head, _, rest = data.partition(b'\r\n\r\n')
        lines = head.decode('latin-1').split('\r\n')
        try:
            status = int(lines[0].split(' ', 2)[1])
        except (IndexError, ValueError):
            raise HandshakeError('upgrade answer unreadable')
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(':')
            headers[name.strip().lower()] = value.strip()
        self._buffer = rest
        return status, headers, rest.decode('utf-8', 'replace')

    def send(self, text):
        self._frame(TEXT, text.encode('utf-8'))

    def _frame(self, opcode, payload):
        if self._sock is None:
            raise OSError('WebSocket is not open')
        head = bytes([0x80 | opcode])
        n = len(payload)
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack('!H', n)
        else:
            head += bytes([0x80 | 127]) + struct.pack('!Q', n)
        mask = os.urandom(4)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._send:
            self._sock.sendall(head + mask + masked)

    def _exact(self, n):
        while len(self._buffer) < n:
            chunk = self._sock.recv(max(4096, n - len(self._buffer)))
            if not chunk:
                raise EOFError
            self._buffer += chunk
        data, self._buffer = self._buffer[:n], self._buffer[n:]
        return data

    def _readFrame(self):
        b0, b1 = self._exact(2)
        n = b1 & 0x7F
        if n == 126:
            n = struct.unpack('!H', self._exact(2))[0]
        elif n == 127:
            n = struct.unpack('!Q', self._exact(8))[0]
        if n > MAX_MESSAGE:
            raise EOFError
        mask = self._exact(4) if b1 & 0x80 else None
        payload = self._exact(n)
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        return bool(b0 & 0x80), b0 & 0x0F, payload

    def receive(self):
        """The next text message; None once the connection has ended (a close, or the socket dropped)."""
        message, kind = b'', None
        try:
            while True:
                fin, opcode, payload = self._readFrame()
                if opcode == PING:
                    self._frame(PONG, payload)
                    continue
                if opcode == PONG:
                    continue
                if opcode == CLOSE:
                    self.closeCode = struct.unpack('!H', payload[:2])[0] if len(payload) >= 2 else 1005
                    self.close()
                    return None
                if opcode in (TEXT, BINARY):
                    message, kind = payload, opcode
                elif opcode == CONTINUATION:
                    message += payload
                if len(message) > MAX_MESSAGE:
                    raise EOFError
                if fin and kind == TEXT:
                    return message.decode('utf-8', 'replace')
                if fin:
                    message, kind = b'', None  # binary: no room sends it
        except (EOFError, OSError, ValueError):
            self.close(send=False)
            return None

    def close(self, code=1000, send=True):
        if self._closed or self._sock is None:
            return
        self._closed = True
        if send:
            try:
                self._frame(CLOSE, struct.pack('!H', code))
            except OSError:
                pass
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self._sock.close()
        except OSError:
            pass
