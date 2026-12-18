"""
The parts jellynet_fakes and silonet_fakes share: stand-ins for requests' Response and Session that hand out canned
answers and record every call, so the backend tests run without a network or a server.
"""

import threading

from requests.structures import CaseInsensitiveDict


class BaseResponse:
    """A response with a status, an optional JSON body and headers; a body with no Content-Type gets a JSON one."""

    def __init__(self, status, body, headers):
        self.status_code = status
        self._body = body
        self.headers = CaseInsensitiveDict(headers or {})
        if body is not None and 'Content-Type' not in self.headers:
            self.headers['Content-Type'] = 'application/problem+json' if status >= 400 else 'application/json'


def call_entry(method, url, params, json, headers, timeout, **extra):
    """What a fake session records for one request."""
    return {
        'method': method,
        'url': url,
        'params': params,
        'json': json,
        'headers': dict(headers or {}),
        'timeout': timeout,
        **extra,
    }


class BaseSession:
    """Answers in order from the queued responses and records each call; request() is the backend's."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.closed = False

    def close(self):
        self.closed = True

    def queue(self, *responses):
        self.responses.extend(responses)

    def put(self, url, **kwargs):  # plexnet passes requests' session methods along (method=server.session.put)
        return self.request('PUT', url, **kwargs)


class BaseRoutedSession:
    """Answers by request instead of in order; routes are keyed 'METHOD /path' (no query string). request() is the backend's."""

    def __init__(self, base_url, routes=None):
        self.base_url = base_url.rstrip('/')
        self.routes = dict(routes or {})
        self.calls = []
        self.closed = False
        self._lock = threading.Lock()

    def close(self):
        self.closed = True

    def put(self, url, **kwargs):
        return self.request('PUT', url, **kwargs)

    def record(self, method, path, url, params, json, headers, timeout):
        with self._lock:
            self.calls.append(call_entry(method, url, params, json, headers, timeout, path=path))
