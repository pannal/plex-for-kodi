"""
A stand-in for requests.Session: hands out canned responses in order and records every call, so jellynet tests
run without a network or a Jellyfin server.
"""

import json as json_lib

from .http_fakes import BaseResponse, BaseRoutedSession, BaseSession, call_entry


class FakeResponse(BaseResponse):
    def __init__(self, status=200, body=None, headers=None, raw=None):
        super().__init__(status, body, headers)
        self._raw = raw
        if raw is not None:
            self.text = raw if isinstance(raw, str) else raw.decode('utf-8', errors='replace')
            self.content = raw.encode('utf-8') if isinstance(raw, str) else raw
        elif body is not None:
            encoded = json_lib.dumps(body)
            self.text = encoded
            self.content = encoded.encode('utf-8')
        else:
            self.text = ''
            self.content = b''

    def json(self):
        if self._raw is not None or self._body is None:
            raise ValueError('no JSON body')
        return self._body


def problem(status, title='', detail='', headers=None):
    """An ASP.NET Core ProblemDetails response the way Jellyfin returns one."""
    body = {
        'type': f'https://tools.ietf.org/html/rfc9110#section-15.{status}',
        'title': title,
        'status': status,
    }
    if detail:
        body['detail'] = detail
    return FakeResponse(status, body, headers)


class FakeSession(BaseSession):
    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        self.calls.append(call_entry(method, url, params, json, headers, timeout))
        if not self.responses:
            raise AssertionError(f'unexpected request: {method} {url}')
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class RoutedSession(BaseRoutedSession):
    """
    A stand-in for requests.Session that answers by request instead of in order, for code that asks Jellyfin several
    things at once (Home's rows, the A-Z jump bar). Routes are keyed 'METHOD /path' (no query string). A route's
    answer is a FakeResponse, an exception to raise, a JSON body (answered 200), or a callable taking the request's
    params and returning one of those. An unrouted request fails the test.
    """

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        if not url.startswith(self.base_url):
            raise AssertionError(f'request outside the server: {method} {url}')
        path = url[len(self.base_url) :].partition('?')[0]
        self.record(method, path, url, dict(params or {}), json, headers, timeout)
        key = f'{method} {path}'
        if key not in self.routes:
            raise AssertionError(f'unexpected request: {key}')
        answer = self.routes[key]
        if callable(answer) and not isinstance(answer, FakeResponse):
            answer = answer(dict(params or {}))
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, FakeResponse):
            return answer
        return FakeResponse(200, answer)

    def asked(self, key):
        """The params of every request made to 'METHOD /path', in order."""
        method, _, path = key.partition(' ')
        return [call['params'] for call in self.calls if call['method'] == method and call['path'] == path]
