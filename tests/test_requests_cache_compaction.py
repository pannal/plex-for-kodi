"""
The requests cache (plexnet's asyncadapter.Session: a SQLite file in Kodi's temp folder) drops the responses a change
makes stale: PlexObject._clearCache() when Home refreshes a hub whose items changed, and the playback return's worker
(lib/playback_sync.py). A VACUUM after each of those rewrote the whole file, on the thread refreshing Home. The freed
pages are reused by later responses instead, and PlexInterface.shutdownCache() compacts the file when at least a quarter
of it is free.
"""

import datetime
import os
import shutil
import sqlite3
import tempfile
from types import SimpleNamespace
from unittest import mock

import requests
from kodienv import ENV

ENV.abort_requested = True
from plexnet import asyncadapter, plexobjects  # noqa: E402
from requests_cache.backends.sqlite import DbCache  # noqa: E402

from lib import plex, util  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def response(url, size):
    r = requests.Response()
    r._content, r._content_consumed, r.status_code, r.url = b'x' * size, True, 200, url
    return r


class RequestsCacheTest(KodiTestCase):
    def setUp(self):
        folder = tempfile.mkdtemp(prefix='um4k-cache-')
        self.addCleanup(shutil.rmtree, folder, True)
        self.cache = DbCache(os.path.join(folder, 'requests'), fast_save=True)
        self.path = os.path.join(folder, 'requests.sqlite')
        self.urls = ['http://server/library/metadata/{0}'.format(i) for i in range(20)]
        # Naive UTC, as requests_cache keeps it
        saved = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        for url in self.urls:
            self.cache.responses[self.cache._url_to_key(url)] = (response(url, 64 * 1024), saved)
        session = SimpleNamespace(cache=self.cache, remove_expired_responses=lambda: None)
        for patcher in (mock.patch.object(asyncadapter, 'Session', return_value=session),
                        mock.patch.object(plexobjects.util, 'INTERFACE', SimpleNamespace(getRCBaseKey=lambda: 'base')),
                        mock.patch.object(plexobjects.util, 'CACHED_PLEX_URLS', {'base': {'movie_1': self.urls[:2]}})):
            patcher.start()
            self.addCleanup(patcher.stop)

    def readable(self):
        found = []
        for url in self.urls:
            try:
                found.append(self.cache.responses[self.cache._url_to_key(url)][0].url == url)
            except KeyError:
                found.append(False)
        return found

    def freePages(self):
        con = sqlite3.connect(self.path)
        try:
            return con.execute('PRAGMA freelist_count').fetchone()[0]
        finally:
            con.close()

    def shutdown(self):
        with mock.patch.object(util, 'getSetting', return_value=True):  # persist_requests_cache
            plex.PlexInterface.shutdownCache(None)

    def test_a_change_drops_its_responses_and_leaves_the_file_as_it_is(self):
        size = os.path.getsize(self.path)
        plexobjects.PlexObject._clearCache(None, ['movie_1'], self.urls[:12])
        self.assertEqual(self.readable(), [False] * 12 + [True] * 8)
        self.assertEqual(plexobjects.util.CACHED_PLEX_URLS, {'base': {}})
        self.assertEqual(os.path.getsize(self.path), size)
        self.assertGreater(self.freePages(), 0)

    def test_shutdown_compacts_a_file_that_is_a_quarter_free(self):
        for url in self.urls[:12]:
            self.cache.delete_url(url)
        size = os.path.getsize(self.path)
        self.shutdown()
        self.assertLess(os.path.getsize(self.path), size)
        self.assertEqual(self.freePages(), 0)
        self.assertEqual(self.readable(), [False] * 12 + [True] * 8)
        self.assertTrue(self.cache.other['last_shutdown_successful'])

    def test_shutdown_leaves_a_file_that_is_mostly_in_use(self):
        for url in self.urls[:2]:
            self.cache.delete_url(url)
        size = os.path.getsize(self.path)
        self.shutdown()
        self.assertGreaterEqual(os.path.getsize(self.path), size)
        self.assertEqual(self.readable(), [False] * 2 + [True] * 18)
        self.assertTrue(self.cache.other['last_shutdown_successful'])
