from __future__ import absolute_import
import time
import select
import socket
import six
import os
import datetime

from kodi_six import xbmc
from requests.packages.urllib3 import HTTPConnectionPool, HTTPSConnectionPool
from requests.packages.urllib3.connection import HTTPConnection
from requests.packages.urllib3.poolmanager import PoolManager, proxy_from_url
from requests.packages.urllib3.exceptions import ConnectTimeoutError
try:
    from requests.packages.urllib3.connectionpool import VerifiedHTTPSConnection
except ImportError:
    # urllib3 >= 2.1.0
    from requests.packages.urllib3.connection import HTTPSConnection as VerifiedHTTPSConnection

from requests.adapters import HTTPAdapter, Retry
from requests.compat import urlparse
from requests_cache import CachedSession
import threading

from .util import cleanToken

#from six.moves.http_client import HTTPConnection
import errno

DEFAULT_POOLBLOCK = False
SSL_KEYWORDS = ('key_file', 'cert_file', 'cert_reqs', 'ca_certs',
                'ssl_version')

DEBUG_REQUESTS = False
TEMP_PATH = None

WIN_WSAEINVAL = 10022
WIN_EWOULDBLOCK = 10035
WIN_ECONNRESET = 10054
WIN_EISCONN = 10056
WIN_ENOTCONN = 10057
WIN_EHOSTUNREACH = 10065

MAX_RETRIES = 3
REQUESTS_CACHE_EXPIRY = 72


def ABORT_FLAG_FUNCTION():
    if STOP_RETRYING_REQUESTS and DEBUG_REQUESTS:
        xbmc.log('AsyncVerifiedHTTPSConnection: Abort flag set!', xbmc.LOGINFO)
    return STOP_RETRYING_REQUESTS


class CanceledException(Exception):
    pass


class TimeoutException(ConnectTimeoutError):
    pass


class AsyncTimeout(float):
    def __repr__(self):
        return '{0}({1})'.format(float(self), self.getConnectTimeout())

    def __str__(self):
        return repr(self)

    @classmethod
    def fromTimeout(cls, t):
        if isinstance(t, AsyncTimeout):
            return t

        try:
            return AsyncTimeout(float(t)) or DEFAULT_TIMEOUT
        except TypeError:
            return DEFAULT_TIMEOUT

    def setConnectTimeout(self, val):
        self._connectTimout = val
        return self

    def getConnectTimeout(self):
        if hasattr(self, '_connectTimout'):
            return self._connectTimout

        return self


DEFAULT_TIMEOUT = AsyncTimeout(5).setConnectTimeout(5)

class AsyncConnectionMixin:
    def __str__(self):
        return '{0}({1})'.format(self.__class__.__name__, self.identifier)

    def __repr__(self):
        return str(self)

    def _check_timeout(self):
        if time.time() > self.deadline:
            raise ConnectTimeoutError('connection timed out: {0}'.format(str(self)))

    def create_connection(self, address, timeout=None, source_address=None):
        """Connect to *address* and return the socket object.

        Convenience function.  Connect to *address* (a 2-tuple ``(host,
        port)``) and return the socket object.  Passing the optional
        *timeout* parameter will set the timeout on the socket instance
        before attempting to connect.  If no *timeout* is supplied, the
        global default timeout setting returned by :func:`getdefaulttimeout`
        is used.  If *source_address* is set it must be a tuple of (host, port)
        for the socket to bind as a source address before making the connection.
        An host of '' or port 0 tells the OS to use the default.
        """
        if DEBUG_REQUESTS:
            xbmc.log(
                '{3}.create_connection: {0} {1} {2}'.format(address, timeout, repr(timeout), self.__class__.__name__),
                xbmc.LOGINFO)
        timeout = AsyncTimeout.fromTimeout(timeout)
        self._timeout = timeout
        self.identifier = address

        host, port = address
        err = None
        for res in socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM):
            af, socktype, proto, canonname, sa = res
            sock = None
            try:
                sock = socket.socket(af, socktype, proto)
                sock.setblocking(False)  # this is obviously critical
                self.deadline = time.time() + timeout.getConnectTimeout()
                # sock.settimeout(timeout)

                if source_address:
                    sock.bind(source_address)
                for msg in self._connect(sock, sa):
                    if self._canceled or ABORT_FLAG_FUNCTION():
                        raise CanceledException('Request canceled: {0}'.format(str(self)))
                sock.setblocking(True)
                return sock

            except socket.error as _:
                err = _
                if sock is not None:
                    #sock.shutdown(socket.SHUT_RDWR)
                    sock.close()
            except BaseException:
                # cancelled or timed out: don't leak the half-open socket
                if sock is not None:
                    sock.close()
                raise

        if err is not None:
            raise err
        else:
            raise socket.error("getaddrinfo returns an empty list")

    def _connect(self, sock, sa):
        # Try at once, then wait until the socket is writable (connected or failed) instead of sleeping a
        # fixed 10 ms per round: a LAN connect completes in well under a millisecond. The wait is capped at
        # 50 ms so a cancel or abort is still noticed promptly.
        status = sock.connect_ex(sa)
        while not self._canceled and not ABORT_FLAG_FUNCTION():
            self._check_timeout()  # this should be done at the beginning of each loop
            if not status or status in (errno.EISCONN, WIN_EISCONN):
                break
            elif status in (errno.EINPROGRESS, errno.EALREADY, WIN_EWOULDBLOCK):
                # extend the deadline once at most, otherwise count towards our connect timeout
                if not self.deadline_extended:
                    self.deadline = time.time() + self._timeout.getConnectTimeout()
                    self.deadline_extended = True
                select.select([], [sock], [], 0.05)
            else:
                # an error status: retry at the old pace until the deadline, as before
                time.sleep(0.01)

            # elif status in (errno.EWOULDBLOCK, errno.EALREADY) or (os.name == 'nt' and status == errno.WSAEINVAL):
            #     pass
            yield
            status = sock.connect_ex(sa)

        if self._canceled or ABORT_FLAG_FUNCTION():
            if DEBUG_REQUESTS:
                xbmc.log('{1}._connect: Canceled: {0}'.format(self.identifier, self.__class__.__name__), xbmc.LOGINFO)
            raise CanceledException('Request canceled: {0}'.format(str(self)))

        error = sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
        if error:
            # TODO: determine when this case can actually happen
            raise socket.error((error,))

    def _new_conn(self):
        sock = self.create_connection(
            address=(self.host, self.port),
            timeout=self.timeout
        )

        return sock

    def cancel(self):
        self._canceled = True


class AsyncVerifiedHTTPSConnection(AsyncConnectionMixin, VerifiedHTTPSConnection):
    __slots__ = ("_canceled", "deadline", "deadline_extended", "identifier", "_timeout")

    def __init__(self, *args, **kwargs):
        super(AsyncVerifiedHTTPSConnection, self).__init__(*args, **kwargs)
        self._canceled = False
        self.deadline = 0
        self.identifier = None
        self.deadline_extended = False
        self._timeout = AsyncTimeout(DEFAULT_TIMEOUT)


class AsyncHTTPConnection(AsyncConnectionMixin, HTTPConnection):
    __slots__ = ("_canceled", "deadline", "deadline_extended", "identifier", "_timeout")

    def __init__(self, *args, **kwargs):
        super(AsyncHTTPConnection, self).__init__(*args, **kwargs)
        self._canceled = False
        self.deadline = 0
        self.identifier = None
        self.deadline_extended = False
        self._timeout = AsyncTimeout(DEFAULT_TIMEOUT)



class AsyncHTTPConnectionPool(HTTPConnectionPool):
    __slots__ = ("connections",)

    def __init__(self, *args, **kwargs):
        HTTPConnectionPool.__init__(self, *args, **kwargs)
        self.connections = []

    def _new_conn(self):
        """
        Return a fresh :class:`httplib.HTTPConnection`.
        """
        self.num_connections += 1

        extra_params = {}
        if six.PY2:
            extra_params['strict'] = self.strict

        conn = AsyncHTTPConnection(host=self.host, port=self.port, timeout=self.timeout.connect_timeout, **extra_params)

        # Backport fix LP #1412545
        if getattr(conn, '_tunnel_host', None):
            # TODO: Fix tunnel so it doesn't depend on self.sock state.
            conn._tunnel()
            # Mark this connection as not reusable
            conn.auto_open = 0

        self.connections.append(conn)

        return conn

    def cancel(self):
        for c in self.connections:
            c.cancel()


class AsyncHTTPSConnectionPool(HTTPSConnectionPool):
    __slots__ = ("connections",)

    def __init__(self, *args, **kwargs):
        HTTPSConnectionPool.__init__(self, *args, **kwargs)
        self.connections = []

    def _new_conn(self):
        """
        Return a fresh :class:`httplib.HTTPSConnection`.
        """
        self.num_connections += 1

        actual_host = self.host
        actual_port = self.port
        if self.proxy is not None:
            actual_host = self.proxy.host
            actual_port = self.proxy.port

        connection_class = AsyncVerifiedHTTPSConnection

        extra_params = {}
        if six.PY2:
            extra_params['strict'] = self.strict
        connection = connection_class(host=actual_host, port=actual_port, timeout=self.timeout.connect_timeout, **extra_params)

        self.connections.append(connection)

        try:
            return self._prepare_conn(connection)
        except AttributeError:
            # urllib3 2.1.0
            return connection

    def cancel(self):
        for c in self.connections:
            c.cancel()


pool_classes_by_scheme = {
    'http': AsyncHTTPConnectionPool,
    'https': AsyncHTTPSConnectionPool,
}


class AsyncPoolManager(PoolManager):
    def _new_pool(self, scheme, host, port, request_context=None):
        """
        Create a new :class:`ConnectionPool` based on host, port and scheme.

        This method is used to actually create the connection pools handed out
        by :meth:`connection_from_url` and companion methods. It is intended
        to be overridden for customization.
        """
        pool_cls = pool_classes_by_scheme[scheme]
        kwargs = self.connection_pool_kw
        if scheme == 'http':
            kwargs = self.connection_pool_kw.copy()
            for kw in SSL_KEYWORDS:
                kwargs.pop(kw, None)

        return pool_cls(host, port, **kwargs)


class AsyncHTTPAdapter(HTTPAdapter):
    def cancel(self):
        for c in self.connections:
            try:
                c.cancel()
            except:
                pass

    def init_poolmanager(self, connections, maxsize, block=DEFAULT_POOLBLOCK):
        """Initializes a urllib3 PoolManager. This method should not be called
        from user code, and is only exposed for use when subclassing the
        :class:`HTTPAdapter <requests.adapters.HTTPAdapter>`.

        :param connections: The number of urllib3 connection pools to cache.
        :param maxsize: The maximum number of connections to save in the pool.
        :param block: Block when no free connections are available.
        """
        # save these values for pickling
        self._pool_connections = connections
        self._pool_maxsize = maxsize
        self._pool_block = block

        self.poolmanager = AsyncPoolManager(num_pools=connections, maxsize=maxsize, block=block)
        self.connections = []

    def get_connection(self, url, proxies=None):
        """Returns a urllib3 connection for the given URL. This should not be
        called from user code, and is only exposed for use when subclassing the
        :class:`HTTPAdapter <requests.adapters.HTTPAdapter>`.

        :param url: The URL to connect to.
        :param proxies: (optional) A Requests-style dictionary of proxies used on this request.
        """
        proxies = proxies or {}
        proxy = proxies.get(urlparse(url.lower()).scheme)

        if proxy:
            proxy_headers = self.proxy_headers(proxy)

            if proxy not in self.proxy_manager:
                self.proxy_manager[proxy] = proxy_from_url(
                    proxy,
                    proxy_headers=proxy_headers,
                    num_pools=self._pool_connections,
                    maxsize=self._pool_maxsize,
                    block=self._pool_block
                )

            conn = self.proxy_manager[proxy].connection_from_url(url)
        else:
            # Only scheme should be lower case
            parsed = urlparse(url)
            url = parsed.geturl()
            conn = self.poolmanager.connection_from_url(url)

        self.connections.append(conn)
        return conn

STOP_RETRYING_REQUESTS = False


class StoppableRetry(Retry):
    def increment(self, *args, **kwargs):
        if STOP_RETRYING_REQUESTS:
            self.total = 0
        return super(StoppableRetry, self).increment(*args, **kwargs)


class Session(CachedSession):
    def __init__(self, *args, **kwargs):
        self._cacheState = threading.local()
        kwargs['cache_name'] = os.path.join(TEMP_PATH, "pm4k_requests_cache")
        kwargs['backend'] = "sqlite"
        kwargs['fast_save'] = True
        if REQUESTS_CACHE_EXPIRY:
            kwargs['expire_after'] = datetime.timedelta(hours=REQUESTS_CACHE_EXPIRY)
        CachedSession.__init__(self, *args, **kwargs)

        self.mount('https://', AsyncHTTPAdapter(max_retries=StoppableRetry(MAX_RETRIES)))
        self.mount('http://', AsyncHTTPAdapter(max_retries=StoppableRetry(MAX_RETRIES)))

    # Whether the cache is off for the request being made: request() sets it and CachedSession's send() and request()
    # read it, all on the requesting thread. Each thread its own, as a server's session is every thread's asking it:
    # shared, a request wanting the server's answer could have another's setting by the time it was sent, and be
    # answered from the cache. Off until a request on the thread says otherwise.
    @property
    def _is_cache_disabled(self):
        state = self.__dict__.get('_cacheState')
        return getattr(state, 'disabled', True)

    @_is_cache_disabled.setter
    def _is_cache_disabled(self, value):
        state = self.__dict__.get('_cacheState')
        if state is None:
            state = self._cacheState = threading.local()
        state.disabled = value

    def request(self, method, url, *args, **kwargs):
        self._is_cache_disabled = not kwargs.pop('with_cache', False)
        if DEBUG_REQUESTS:
            xbmc.log("Session.request: (cache enabled: %s) %s %s" % (not self._is_cache_disabled, method, cleanToken(url)),
                     xbmc.LOGINFO)
        return CachedSession.request(self, method, url, *args, **kwargs)

    def cancel(self):
        for v in self.adapters.values():
            v.close()
            v.cancel()
