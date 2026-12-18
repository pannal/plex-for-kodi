from __future__ import absolute_import
import threading
from xml.etree import ElementTree

from . import plexserver
from . import plexresult
from . import http
from . import util


class PlexRequest(http.HttpRequest):
    def __init__(self, server, path, method=None):
        server = server or plexserver.dummyPlexServer()

        http.HttpRequest.__init__(self, server.buildUrl(path, includeToken=True), method)

        self.server = server
        self.path = path
        self._transportLock = threading.RLock()
        self._usingTransport = False

        util.addPlexHeaders(self, server.getToken())

    def _withRequestSession(self, send, *args, **kwargs):
        # A lease is exclusive. Cancelling this request can still interrupt its own sockets.
        if not isinstance(self.server, plexserver.PlexServer):
            return send(*args, **kwargs)
        with self._transportLock:
            if self._cancel:
                return None
            original = self.session
            session = self.server._takeRequestSession()
            session.headers = original.headers.copy()
            session.verify = original.verify
            self.session = session
            self.currentResponse = None
            self._usingTransport = True
        reusable = False
        try:
            result = send(*args, **kwargs)
            if self.currentResponse is not None and not self._cancel:
                _ = self.currentResponse.content  # Drain the XML body so Requests can reuse its socket.
                self.currentResponse.close()
                reusable = True
            return result
        finally:
            with self._transportLock:
                self.session = original
                self._usingTransport = False
                session.headers.clear()
                session.cookies.clear()
                self.server._returnRequestSession(session, reusable and not self._cancel)

    def getPostWithTimeout(self, timeout=http.DEFAULT_TIMEOUT, body=None):
        return self._withRequestSession(super().getPostWithTimeout, timeout, body)

    def _startAsync(self, *args, **kwargs):
        return self._withRequestSession(super()._startAsync, *args, **kwargs)

    def cancel(self):
        if not isinstance(self.server, plexserver.PlexServer):
            return super().cancel()
        with self._transportLock:
            self._cancel = True
            if self._usingTransport:
                self.session.cancel()
                self.killSocket()
        self.removeAsPending()

    def onResponse(self, event, context):
        if context.get('completionCallback'):
            result = plexresult.PlexResult(self.server, self.path)
            result.setResponse(event)
            context['completionCallback'](self, result, context)

    def doRequestWithTimeout(self, timeout=10, postBody=None):
        # non async request/response
        if postBody:
            data = ElementTree.fromstring(self.postToStringWithTimeout(postBody, timeout))
        else:
            data = ElementTree.fromstring(self.getToStringWithTimeout(timeout))

        response = plexresult.PlexResult(self.server, self.path)
        response.setResponse(self.event)
        response.parseFakeXMLResponse(data)

        return response


class PlexServerRequest(PlexRequest):
    def onResponse(self, event, context):
        if context.get('completionCallback'):
            result = plexresult.PlexServerResult(self.server, self.path)
            result.setResponse(event)
            context['completionCallback'](self, result, context)
