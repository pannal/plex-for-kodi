"""
A stand-in for requests.Session: hands out canned responses in order and records every call, so silonet tests
run without a network or a Silo server.
"""

import threading

from requests.structures import CaseInsensitiveDict


class FakeResponse:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code = status
        self._body = body
        self.headers = CaseInsensitiveDict(headers or {})
        if body is not None and 'Content-Type' not in self.headers:
            self.headers['Content-Type'] = 'application/problem+json' if status >= 400 else 'application/json'
        self.content = b'' if body is None else b'{}'

    def json(self):
        if self._body is None:
            raise ValueError('no body')
        return self._body

    def iter_content(self, size):
        for offset in range(0, len(self.content), size):
            yield self.content[offset : offset + size]

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()


def problem(status, name, detail='', headers=None):
    """A Problem Details response the way Silo sends one: the type's last path segment names the problem."""
    body = {
        'type': 'https://siloserver.org/problems/' + name,
        'title': name.replace('_', ' '),
        'status': status,
        'detail': detail,
        'instance': 'urn:silo:request:test',
    }
    return FakeResponse(status, body, headers)


class FakeSession:
    def __init__(self, *responses, routes=None):
        self.responses = list(responses)
        self.routes = routes or {}
        self.calls = []
        self.closed = False

    def close(self):
        self.closed = True

    def queue(self, *responses):
        self.responses.extend(responses)

    def put(self, url, **kwargs):  # plexnet passes requests' session methods along (method=server.session.put)
        return self.request('PUT', url, **kwargs)

    def request(self, method, url, params=None, json=None, headers=None, timeout=None, **options):
        self.calls.append(
            {
                'method': method,
                'url': url,
                'params': params,
                'json': json,
                'headers': dict(headers or {}),
                'timeout': timeout,
                **options,
            }
        )
        if url in self.routes:
            response = self.routes[url]
            return response() if callable(response) else response
        if not self.responses:
            raise AssertionError(f'unexpected request: {method} {url}')
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class RoutedSession:
    """
    A stand-in for requests.Session that answers by request rather than in order, for code that asks for several
    things at once (Home's rows) or pages through a listing. Routes are keyed 'METHOD /path' (no query string). A
    route's answer is a FakeResponse, an exception to raise, a JSON body (answered 200; None answers 204), or a
    callable taking the request's params and returning one of those. An unrouted request fails the test.
    """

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

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        path = url[len(self.base_url) :] if url.startswith(self.base_url) else url
        path = path.partition('?')[0]
        with self._lock:
            self.calls.append(
                {
                    'method': method,
                    'path': path,
                    'url': url,
                    'params': params,
                    'json': json,
                    'headers': dict(headers or {}),
                    'timeout': timeout,
                }
            )
        key = f'{method} {path}'
        if key not in self.routes:
            raise AssertionError(f'unexpected request: {key}')
        answer = self.routes[key]
        if callable(answer):
            answer = answer(params)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, FakeResponse):
            return answer
        return FakeResponse(204) if answer is None else FakeResponse(200, answer)

    def asked(self, key):
        """The params of every request to 'METHOD /path', in order."""
        return [c['params'] for c in self.calls if f"{c['method']} {c['path']}" == key]

    def sent(self, key):
        """The JSON body of every request to 'METHOD /path', in order."""
        return [c['json'] for c in self.calls if f"{c['method']} {c['path']}" == key]
