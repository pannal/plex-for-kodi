# coding=utf-8
"""
Callers of async plex.tv / PMS requests that get a failed answer: an error status, or (once
requests always answer) no response at all.

A failed play queue request used to leave waitForInitialization() spinning until canceled, failed
home users crashed on None, and plex.tv failing with nothing cached stripped every plex.tv
connection (and its token) from the servers already known. Ported from Plex Uno f61f33f2.
"""

from __future__ import absolute_import

import requests
from kodienv import ENV

ENV.abort_requested = True
from plexnet import (
    http,
    myplexaccount,
    myplexmanager,
    nowplayingmanager,
    playqueue,
    plexapp,
    plexrequest,
    plexresult,
    plexserver,
)
from plexnet import util as pnUtil  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

try:
    from unittest import mock
except ImportError:
    import mock

UUID = "50c3d0b05067c152d84935cdea0ac8af7fc31d06"


def failed_result(server=None, path="/"):
    result = plexresult.PlexServerResult(server, path)
    result.setResponse(None)
    return result


class FailingCallersTest(KodiTestCase):
    """Callers that only ever saw error statuses before, and now also see connection failures."""

    def setUp(self):
        KodiTestCase.setUp(self)
        ensure_plex_interface()

    def test_successive_xml_reads_reuse_transport_without_reusing_request_headers(self):
        server = plexserver.createPlexServerForName(UUID, "Oscar")
        sent = []

        def transport():
            session = mock.Mock(headers={})

            def get(url, **kwargs):
                sent.append((session, session.headers.get('X-Example')))
                return mock.Mock(status_code=200, content=b'<MediaContainer />')

            session.get.side_effect = get
            return session

        with mock.patch.object(server, 'buildUrl', return_value='http://127.0.0.1/library'), \
                mock.patch.object(http.asyncadapter, 'Session', side_effect=transport):
            first = plexrequest.PlexRequest(server, '/library')
            first.addHeader('X-Example', 'first')
            self.assertEqual(first.getPostWithTimeout().content, b'<MediaContainer />')
            with mock.patch.object(first, 'removeAsPending'):
                first.cancel()
            second = plexrequest.PlexRequest(server, '/library')
            self.assertEqual(second.getPostWithTimeout().content, b'<MediaContainer />')

        self.assertIs(sent[0][0], sent[1][0])
        sent[0][0].cancel.assert_not_called()
        self.assertEqual([value for _, value in sent], ['first', None])

    def test_a_failed_play_queue_request_ends_the_wait(self):
        pq = playqueue.PlayQueue(plexserver.createPlexServerForName(UUID, "Oscar"), "audio")
        ctx = http.RequestContext()
        ctx.requestType = "create"
        pq.onResponse(None, failed_result(), ctx)
        self.assertTrue(pq.failed)
        # returns at once instead of spinning on responded
        self.assertFalse(pq.waitForInitialization())

    def test_failed_home_users_keep_the_known_list(self):
        account = myplexaccount.MyPlexAccount()
        account.homeUsers = ["kept"]
        account.onHomeUsersUpdateResponse(None, failed_result(), None)
        self.assertEqual(["kept"], account.homeUsers)

    def test_playback_timeline_wait_ends_on_success_failure_and_cancel(self):
        class Server:
            buildUrl = mock.Mock(return_value='http://127.0.0.1/:/timeline')
            getToken = mock.Mock(return_value='')
            trigger = mock.Mock()

        for outcome in ('success', 'connection error', 'cancel'):
            with self.subTest(outcome=outcome):
                app = plexapp.App()
                manager = app.nowplayingmanager
                session = mock.Mock()
                if outcome == 'connection error':
                    session.get.side_effect = requests.ConnectionError('network down')
                else:
                    session.get.return_value = mock.Mock(status_code=200, content=b'<MediaContainer />')
                start = mock.Mock()
                with mock.patch.object(pnUtil, 'APP', app), \
                        mock.patch.object(http.asyncadapter, 'Session', return_value=session), \
                        mock.patch.object(http.threadutils, 'KillableThread', return_value=start) as thread:
                    item = pnUtil.AttributeDict(ratingKey='item', duration=10_000)
                    manager.updatePlaybackState('video', item, 'playing', 1000, server=Server())
                    kwargs = thread.call_args.kwargs
                    if outcome == 'cancel':
                        kwargs['kwargs']['context'].request.cancel()
                    else:
                        kwargs['target'](*kwargs['args'], **kwargs['kwargs'])

                with mock.patch.object(nowplayingmanager.time, 'sleep') as sleep:
                    manager.waitForTimelines(0.01)
                sleep.assert_not_called()

    def test_no_resources_and_no_cache_keeps_the_known_servers(self):
        manager = myplexmanager.MyPlexManager()
        servers = mock.Mock()
        with mock.patch.object(pnUtil.INTERFACE, "getRegistry", return_value=None), \
                mock.patch.object(plexapp, "SERVERMANAGER", servers):
            manager.onResourcesResponse(None, failed_result(), None)
        servers.resourcesUnavailable.assert_called_once_with()
        servers.updateFromConnectionType.assert_not_called()
