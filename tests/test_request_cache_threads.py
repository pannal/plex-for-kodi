"""
A server's cached session is every thread's asking that server, and whether a request may use the cache was the
session's: a request wanting the server's answer could have another thread's setting by the time it was sent, and be
answered from the cache ("Cache Plex data for" on). Each thread now has its own; one that has made no request has the
cache off. Ported from Plex Uno f991a373.
"""

import shutil
import tempfile
import threading
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import asyncadapter  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class CacheSettingPerThreadTest(KodiTestCase):
    def setUp(self):
        super(CacheSettingPerThreadTest, self).setUp()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        with mock.patch.object(asyncadapter, 'TEMP_PATH', folder):
            self.session = asyncadapter.Session()

    def test_a_request_is_sent_with_its_own_setting(self):
        import requests
        held, other_done, seen = threading.Event(), threading.Event(), {}

        def request(session, method, url, *args, **kwargs):
            if threading.current_thread().name == 'fresh':
                held.set()
                other_done.wait(5)
            seen[threading.current_thread().name] = session._is_cache_disabled
            response = mock.Mock(history=[], from_cache=False)
            response.request = requests.Request('GET', url).prepare()
            return response

        def fresh():
            self.session.request('GET', 'http://example.com/a')

        def cached():
            held.wait(5)
            self.session.request('GET', 'http://example.com/b', with_cache=True)
            other_done.set()

        with mock.patch('requests.Session.request', autospec=True, side_effect=request):
            threads = [threading.Thread(target=fresh, name='fresh'), threading.Thread(target=cached, name='cached')]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(5)
        self.assertEqual({'fresh': True, 'cached': False}, seen)

    def test_off_on_a_thread_that_has_made_no_request(self):
        self.session._is_cache_disabled = False
        seen = []
        thread = threading.Thread(target=lambda: seen.append(self.session._is_cache_disabled))
        thread.start()
        thread.join(5)
        self.assertEqual([True], seen)
