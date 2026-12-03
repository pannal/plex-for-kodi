"""
With "Debug requests" on, request lines go to Kodi's log with their tokens masked (X-Plex-Token=****): the request
session's own line, urllib3's request lines, and the cached-URL bookkeeping lines (and a failed cache delete's).
"""

import logging
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import asyncadapter, plexobjects, util as pnUtil  # noqa: E402
from lib import logging as kodilog  # noqa: E402

from .base import KodiTestCase  # noqa: E402

URL = 'https://1-2-3-4.abc.plex.direct:32400/library/sections?X-Plex-Token=not-a-real-token&a=1'


class RequestLogTest(KodiTestCase):
    def test_the_sessions_request_line(self):
        session = asyncadapter.Session.__new__(asyncadapter.Session)
        with mock.patch.object(asyncadapter, 'DEBUG_REQUESTS', True), \
                mock.patch.object(asyncadapter.CachedSession, 'request'), \
                mock.patch.object(asyncadapter.xbmc, 'log') as log:
            asyncadapter.Session.request(session, 'GET', URL)
        line = log.call_args[0][0]
        self.assertNotIn('not-a-real-token', line)
        self.assertIn('X-Plex-Token=****', line)

    def test_urllib3s_request_lines(self):
        with mock.patch.object(kodilog, 'log') as log:
            handler = kodilog.logUrllib3(pnUtil.cleanToken)
            try:
                logging.getLogger('urllib3.connectionpool').debug('"GET %s HTTP/1.1" 200 512', URL)
            finally:
                logger = logging.getLogger('urllib3')
                logger.removeHandler(handler)
                logger.setLevel(logging.NOTSET)
        line = log.call_args[0][0]
        self.assertNotIn('not-a-real-token', line)
        self.assertIn('X-Plex-Token=****', line)

    def test_clearing_cached_urls(self):
        session = mock.Mock()
        session.cache.delete_url.side_effect = ValueError('gone')
        with mock.patch.object(pnUtil, 'DEBUG_REQUESTS', True), \
                mock.patch.object(asyncadapter, 'Session', return_value=session), \
                mock.patch.object(pnUtil, 'DEBUG_LOG') as debug, mock.patch.object(pnUtil, 'LOG') as log, \
                mock.patch.object(pnUtil, 'INTERFACE', mock.Mock()):
            plexobjects.PlexObject._clearCache(object(), [], [URL])
        lines = [str(debug.call_args)] + [str(c) for c in log.call_args_list]
        self.assertEqual(len(lines), 2)
        for line in lines:
            self.assertNotIn('not-a-real-token', line)

    def test_urllib3_removes_quick_connect_secrets(self):
        with mock.patch.object(kodilog, 'log') as log:
            logger = logging.getLogger('urllib3')
            level = logger.level
            handler = kodilog.logUrllib3(pnUtil.cleanToken)
            try:
                logger.debug('"GET /QuickConnect/Connect?Secret=sample%2Bvalue HTTP/1.1" 200 25')
            finally:
                logger.removeHandler(handler)
                logger.setLevel(level)
        line = log.call_args[0][0]
        self.assertNotIn('sample', line)
        self.assertIn('Secret=**** HTTP/1.1', line)
