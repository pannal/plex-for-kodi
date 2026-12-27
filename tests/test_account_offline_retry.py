# coding=utf-8
"""
The account going offline (plex.tv answering unexpectedly, or not at all) and coming back.

Offline used to last the session: nothing asked plex.tv again before the next start or sign-in, and
the Watchlist - its sidebar entry and every screen's Add/Remove buttons - stayed off with no word of
why. plex.tv is now asked again with a backoff while the account is offline; its answer brings the
Watchlist back ('account:online'), and an item screen shown again sets its watchlist up afresh.

Any 4xx used to sign out, a 429 or a 408 too. Only a 401 or a 403 does now - and never the retry's,
which would sign out under a screen in use. Ported from Plex Uno 404e8e8a.
"""

from __future__ import absolute_import

import contextlib
import time

import requests
from kodienv import ENV

ENV.abort_requested = True
from plexnet import http, myplexaccount, plexapp  # noqa: E402
from plexnet import util as pnUtil  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from lib.windows import home  # noqa: E402
from lib.windows.mixins import watchlist  # noqa: E402

try:
    from unittest import mock
except ImportError:
    import mock

class FakeTimer(object):
    """A plexnet timer that never runs by itself: delay in seconds, canceled once cancel() is called."""
    def __init__(self, delay_ms):
        self.delay = delay_ms // 1000
        self.canceled = False
        self.function = None

    def cancel(self):
        self.canceled = True


ACCOUNT_XML = ('<user id="1" title="Viewer" username="viewer" email="viewer@example.invalid" thumb="http://t/a?x=1" '
               'authenticationToken="not-a-real-token"><profile_settings/></user>')


def response(status):
    resp = mock.Mock()
    resp.isSuccess.return_value = 200 <= status < 300
    resp.getStatus.return_value = status
    if resp.isSuccess.return_value:
        from xml.etree import ElementTree
        resp.getBodyXml.return_value = ElementTree.fromstring(ACCOUNT_XML)
    return resp


def context(background=False):
    ctx = http.RequestContext()
    ctx.background = background
    return ctx


class AccountTestCase(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        ensure_plex_interface()
        self.account = myplexaccount.MyPlexAccount()
        self.account.ID = "1"
        self.account.authToken = "not-a-real-token"
        self.account.isSignedIn = True
        # a known home: no home user fetch on success
        self.account.homeUsers = [myplexaccount.HomeUser({"id": "1", "title": "Viewer"})]
        self.account.lastHomeUserUpdate = time.time()
        self.timers = []
        self.triggered = []

        def createTimer(delay_ms, function, **kw):
            timer = FakeTimer(delay_ms)
            timer.function = function
            self.timers.append(timer)
            return timer

        for patcher in (mock.patch.object(plexapp, "createTimer", createTimer),
                        mock.patch.object(pnUtil.APP, "addTimer"),
                        mock.patch.object(pnUtil.APP, "clearInitializer"),
                        mock.patch.object(pnUtil.APP, "trigger",
                                          side_effect=lambda signal, **kw: self.triggered.append(signal)),
                        mock.patch.object(pnUtil, "LOCAL_MODE", False),
                        mock.patch.object(pnUtil, "MANAGER", mock.Mock(), create=True),
                        mock.patch.object(plexapp, "refreshResources"),
                        mock.patch.object(self.account, "saveState"),
                        mock.patch.object(self.account, "signOut")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def answer(self, status, background=False):
        self.account.onAccountResponse(None, response(status), context(background))

    def fire(self):
        """The pending retry's timer going off."""
        timer = self.account.offlineRetry
        self.assertIsNotNone(timer)
        with mock.patch.object(self.account, "verifyAccount") as verify:
            timer.function()
        return verify


class OfflineRetryTest(AccountTestCase):
    def test_an_unexpected_answer_goes_offline_and_asks_again_later(self):
        self.answer(503)
        self.assertTrue(self.account.isOffline)
        self.assertEqual([30], [t.delay for t in self.timers])

    def test_no_answer_at_all_too(self):
        self.answer(0)
        self.assertTrue(self.account.isOffline)
        self.assertEqual(1, len(self.timers))

    def test_the_retry_asks_in_the_background_and_backs_off(self):
        self.answer(503)
        for expected in (60, 300, 300):
            verify = self.fire()
            verify.assert_called_once_with(background=True)
            self.answer(503, background=True)
            self.assertEqual(expected, self.timers[-1].delay)

    def test_a_connection_failure_schedules_the_next_offline_retry(self):
        self.answer(503)
        failed = mock.Mock()
        failed.get.side_effect = requests.ConnectionError('network down')
        with mock.patch.object(plexapp, 'ACCOUNT', self.account), \
                mock.patch.object(http.asyncadapter, 'Session', return_value=failed), \
                mock.patch.object(http.threadutils, 'KillableThread',
                                  side_effect=lambda target, args, kwargs, name:
                                  mock.Mock(start=lambda: target(*args, **kwargs))):
            self.account.offlineRetry.function()
        self.assertEqual([30, 60], [timer.delay for timer in self.timers])

    def test_one_retry_at_a_time(self):
        self.answer(503)
        # Offline Mode in the user menu, failing while the retry waits
        self.answer(503)
        self.assertEqual(1, len(self.timers))

    def test_the_retry_drops_a_switch_flag_left_from_an_offline_switch(self):
        self.answer(503)
        self.account.switchUser = True
        self.fire()
        self.assertFalse(self.account.switchUser)

    def test_back_online_says_so_and_stops_asking(self):
        self.answer(503)
        timer = self.account.offlineRetry
        self.fire()
        self.answer(200, background=True)
        self.assertFalse(self.account.isOffline)
        self.assertIn("account:online", self.triggered)
        self.assertNotIn("change:user", self.triggered)
        self.assertTrue(timer.canceled or self.account.offlineRetry is None)
        self.assertEqual(0, self.account.offlineRetryStep)

    def test_an_answer_when_never_offline_says_nothing(self):
        self.answer(200)
        self.assertNotIn("account:online", self.triggered)

    def test_not_in_local_mode(self):
        with mock.patch.object(pnUtil, "LOCAL_MODE", True):
            self.answer(503)
        self.assertEqual([], self.timers)

    def test_not_without_a_token(self):
        self.account.authToken = None
        self.answer(503)
        self.assertEqual([], self.timers)

    def test_a_timer_going_off_in_local_mode_asks_nothing(self):
        self.answer(503)
        with mock.patch.object(pnUtil, "LOCAL_MODE", True):
            verify = self.fire()
        verify.assert_not_called()

    def test_cancel_stops_the_retry(self):
        self.answer(503)
        self.fire()
        self.answer(503, background=True)
        timer = self.account.offlineRetry
        self.account.cancelOfflineRetry()
        self.assertTrue(timer.canceled)


class SignOutTest(AccountTestCase):
    def test_a_refused_token_signs_out(self):
        for status in (401, 403, 422):
            self.account.signOut.reset_mock()
            self.answer(status)
            self.account.signOut.assert_called_once_with(True)

    def test_other_4xx_go_offline_instead(self):
        for status in (404, 408, 429):
            self.account.isOffline = False
            self.account.cancelOfflineRetry()
            self.answer(status)
            self.account.signOut.assert_not_called()
            self.assertTrue(self.account.isOffline, status)

    def test_the_retry_never_signs_out(self):
        for status in (401, 422):
            self.account.isOffline = False
            self.account.cancelOfflineRetry()
            self.account.signOut.reset_mock()
            self.answer(503)
            self.fire()
            self.answer(status, background=True)
            self.account.signOut.assert_not_called()
            self.assertTrue(self.account.isOffline)
            # nor keeps asking with a token plex.tv refuses
            self.assertIsNone(self.account.offlineRetry)

    def test_successful_sign_in_clears_expired_flag(self):
        self.account.isExpired = True
        self.answer(200)
        self.assertFalse(self.account.isExpired)


class OnAccountOnlineTest(KodiTestCase):
    def test_home_rebuilds_its_sidebar_when_shown_again(self):
        # UM4K's sidebar is Home's (showSections()): marked dirty, it's rebuilt as Home is shown again
        # (onReInit() -> serverRefresh()), the Watchlist entry with it
        win = mock.Mock()
        home.HomeWindow.onAccountOnline(win, account=None)
        win.setDirty.assert_called_once_with()

    def test_home_reloads_live_on_tick_after_coming_back_online(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._shuttingDown = False
        win.hasRail = False
        win.movingSection = False
        win._updateSourceChanged = False
        win._checkingForExit = False
        win._closing = False
        win._ignoreTick = False
        win.lastSection = None
        win.service_responder = mock.Mock(return_value=False)
        win.setDirty = mock.Mock()
        win.applyPendingReload = mock.Mock(return_value=True)

        win.onAccountOnline()
        win.setDirty.assert_called_once_with()
        self.assertTrue(win._accountOnlineRefresh)

        with mock.patch.object(home.HomeWindow, "is_active", new_callable=mock.PropertyMock, return_value=True), \
                mock.patch.object(home.xbmcgui, "getCurrentWindowDialogId", return_value=9999), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock(selectedServer=mock.Mock())):
            win.tick()
        win.applyPendingReload.assert_called_once_with()
        self.assertFalse(win._accountOnlineRefresh)


class OfflineRecoveryBehaviorTest(KodiTestCase):
    def setUp(self):
        super(OfflineRecoveryBehaviorTest, self).setUp()
        ensure_plex_interface()
        self.account = myplexaccount.MyPlexAccount()
        self.account.ID = "1"
        self.account.authToken = "not-a-real-token"
        self.account.isOffline = True
        self.account.isSignedIn = False
        patcher = mock.patch.object(plexapp, "ACCOUNT", self.account)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_refresh_account_while_offline_uses_verify_with_full_timeout(self):
        started = []

        def fake_start(request, context, body=None, contentType=None):
            started.append((request.path, context.timeout, context.background, body))
            return True

        with mock.patch.object(pnUtil.APP, "startRequest", side_effect=fake_start):
            self.account.refreshAccount()

        self.assertEqual(len(started), 1)
        path, timeout, bg, body = started[0]
        self.assertEqual(path, "/users/account")
        self.assertEqual(timeout, pnUtil.PLEXTV_TIMEOUT)
        self.assertFalse(bg)
        self.assertIsNone(body)

    def test_validate_token_while_offline_does_not_force_one_second_timeout(self):
        started = []

        def fake_start(request, context, body=None, contentType=None):
            started.append(context.timeout)
            return True

        with mock.patch.object(pnUtil.APP, "startRequest", side_effect=fake_start):
            self.account.validateToken("not-a-real-token", False)

        self.assertEqual(started, [pnUtil.PLEXTV_TIMEOUT])

    def test_expired_signout_clears_offline_and_triggers_session_ended(self):
        triggered = []
        with mock.patch.object(pnUtil.APP, "trigger", side_effect=lambda sig, **kw: triggered.append(sig)), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(self.account, "saveState"):
            self.account.signOut(expired=True)

        self.assertFalse(self.account.isOffline)
        self.assertFalse(self.account.isSignedIn)
        self.assertFalse(self.account.isAuthenticated)
        self.assertTrue(self.account.isExpired)
        self.assertIn("account:session_ended", triggered)

    def test_manual_signout_clears_offline_without_session_ended(self):
        self.account.isAuthenticated = True
        triggered = []
        with mock.patch.object(pnUtil.APP, "trigger", side_effect=lambda sig, **kw: triggered.append(sig)), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(self.account, "saveState"):
            self.account.signOut(expired=False)

        self.assertFalse(self.account.isOffline)
        self.assertFalse(self.account.isAuthenticated)
        self.assertNotIn("account:session_ended", triggered)

    def test_signout_clears_authentication_so_relinked_protected_account_requires_pin(self):
        from xml.etree import ElementTree

        self.account.isAuthenticated = True
        self.account.isProtected = False
        with mock.patch.object(pnUtil.APP, "trigger"), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(self.account, "saveState"):
            self.account.signOut(expired=True)

        self.assertFalse(self.account.isAuthenticated)
        self.assertFalse(self.account.isProtected)

        protected_resp = mock.Mock()
        protected_resp.isSuccess.return_value = True
        protected_resp.getStatus.return_value = 200
        protected_resp.getBodyXml.return_value = ElementTree.fromstring(
            '<user id="2" title="Protected" username="prot" email="prot@example.invalid" '
            'pin="1234" authenticationToken="new-tok"><profile_settings/></user>'
        )
        with mock.patch.object(pnUtil.APP, "clearInitializer"), \
                mock.patch.object(pnUtil.APP, "trigger"), \
                mock.patch.object(pnUtil, "MANAGER", mock.Mock(), create=True), \
                mock.patch.object(plexapp, "refreshResources"), \
                mock.patch.object(self.account, "saveState"), \
                mock.patch.object(self.account, "updateHomeUsers"):
            self.account.onAccountResponse(None, protected_resp, context(background=False))

        self.assertTrue(self.account.isProtected)
        self.assertFalse(self.account.isAuthenticated)

    def test_unauthorized_while_offline_does_not_emit_online_or_duplicate_change_user(self):
        self.account.isOffline = True
        self.account.isAuthenticated = True
        triggered = []
        with mock.patch.object(pnUtil.APP, "clearInitializer"), \
                mock.patch.object(pnUtil.APP, "trigger", side_effect=lambda sig, **kw: triggered.append(sig)), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(self.account, "saveState"):
            self.account.onAccountResponse(None, response(401), context(background=False))

        self.assertIsNone(self.account.authToken)
        self.assertFalse(self.account.isSignedIn)
        self.assertFalse(self.account.isOffline)
        self.assertFalse(self.account.isAuthenticated)
        self.assertTrue(self.account.isExpired)
        self.assertIn("account:session_ended", triggered)
        self.assertNotIn("account:online", triggered)
        self.assertEqual(triggered.count("change:user"), 1)

    def test_set_admin_by_chu_reads_raw_admin_attribute_when_isAdmin_missing(self):
        self.account.isAdmin = False
        self.account.homeUsers = [myplexaccount.HomeUser({"id": "1", "admin": "1", "title": "Owner"})]
        self.account.setAdminByCHU()
        self.assertTrue(self.account.isAdmin)

    def test_plex_init_timeout_enters_offline_mode_with_retry(self):
        from lib import plex

        fake_account = mock.Mock(
            ID="1",
            authToken="not-a-real-token",
            isSignedIn=False,
            isOffline=False,
            isAuthenticated=False,
            isProtected=False,
        )

        class TimedOutEvent(object):
            def __init__(self, *args, **kwargs):
                self.timed_out = True

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with mock.patch.object(plex.PLEX_INTERFACE, "prepareCache"), \
                mock.patch.object(plex, "CallbackEvent", TimedOutEvent), \
                mock.patch.object(plexapp, "init"), \
                mock.patch.object(plexapp, "ACCOUNT", fake_account), \
                mock.patch.object(plex.asyncadapter, "MAX_RETRIES", 1):
            self.assertTrue(plex.init(local=False))

        self.assertTrue(fake_account.isOffline)
        self.assertTrue(fake_account.isAuthenticated)
        fake_account.scheduleOfflineRetry.assert_called_once_with()

    def test_plex_init_retries_authorize_when_validate_token_clears_token(self):
        from lib import plex

        fake_account = mock.Mock(
            ID=None,
            authToken=None,
            isSignedIn=False,
            isOffline=False,
            isAuthenticated=False,
            isProtected=False,
            isExpired=False,
        )

        class ImmediateEvent(object):
            def __init__(self, *args, **kwargs):
                self.timed_out = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def reject_token(token, **kw):
            fake_account.authToken = None
            fake_account.isExpired = True

        fake_account.validateToken.side_effect = reject_token

        with mock.patch.object(plex.PLEX_INTERFACE, "prepareCache"), \
                mock.patch.object(plex, "CallbackEvent", ImmediateEvent), \
                mock.patch.object(plexapp, "init"), \
                mock.patch.object(plexapp, "ACCOUNT", fake_account), \
                mock.patch.object(plex, "authorize", side_effect=["rejected-tok", None]) as auth_mock:
            self.assertFalse(plex.init(local=False))

        self.assertEqual(auth_mock.call_count, 2)

    def test_home_hook_signals_closes_when_account_expired_before_home_opened(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._shuttingDown = False
        win.closeOption = None
        win.hasRail = False
        win.doClose = mock.Mock()
        expired_account = mock.Mock(isExpired=True)

        with mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(plexapp, "ACCOUNT", expired_account), \
                mock.patch.object(pnUtil, "LOCAL_MODE", False), \
                mock.patch.object(pnUtil, "APP", mock.Mock()), \
                mock.patch.object(home.player, "PLAYER", mock.Mock()), \
                mock.patch.object(home.util, "MONITOR", mock.Mock()):
            win.hookSignals()

        self.assertEqual(win.closeOption, "session_ended")
        win.doClose.assert_called_once_with()

    def test_main_reauthenticates_without_starting_exit_timer_when_expired_before_home(self):
        from lib import main as app_main

        fake_account = mock.Mock(
            ID=None,
            isOffline=False,
            isAuthenticated=True,
            isProtected=False,
            isSignedIn=False,
            isExpired=True,
            homeUsers=[],
        )
        fake_sm = mock.Mock(selectedServer=None)
        fake_timer = mock.Mock(is_alive=mock.Mock(return_value=False))
        fake_bg = mock.Mock(_winID=10000)

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(app_main.util.MONITOR, "abortRequested", return_value=False))
            start_mock = stack.enter_context(
                mock.patch.object(app_main.providers, "start", side_effect=[True, False])
            )
            stack.enter_context(mock.patch.object(app_main, "BACKGROUND", fake_bg))
            stack.enter_context(mock.patch.object(app_main, "background", mock.Mock()))
            stack.enter_context(mock.patch.object(app_main, "exit_timer", fake_timer))
            stack.enter_context(
                mock.patch.object(app_main.plex, "CallbackEvent", return_value=mock.Mock(wait=mock.Mock()))
            )
            home_create = stack.enter_context(mock.patch.object(app_main.home.HomeWindow, "create"))
            stack.enter_context(mock.patch.object(app_main.windowutils, "shutdownHome"))
            stack.enter_context(mock.patch.object(plexapp, "ACCOUNT", fake_account))
            stack.enter_context(mock.patch.object(plexapp, "SERVERMANAGER", fake_sm))
            stack.enter_context(mock.patch.object(pnUtil, "LOCAL_MODE", False))
            stack.enter_context(mock.patch.object(app_main, "waitForThreads"))
            stack.enter_context(mock.patch.object(app_main.dcm, "storeDataCache"))
            stack.enter_context(mock.patch.object(app_main.dcm, "deinit"))
            stack.enter_context(mock.patch.object(app_main.player, "shutdown"))
            stack.enter_context(mock.patch.object(app_main.playback_sync, "shutdown"))
            stack.enter_context(mock.patch.object(app_main.util, "CRON", mock.Mock()))
            stack.enter_context(mock.patch.object(app_main.backgroundthread.BGThreader, "shutdown"))
            stack.enter_context(mock.patch.object(app_main.util, "shutdown"))
            stack.enter_context(mock.patch.object(pnUtil, "INTERFACE", mock.Mock()))
            stack.enter_context(mock.patch.object(pnUtil, "APP", mock.Mock()))
            app_main._main()

        self.assertEqual(start_mock.call_count, 2)
        home_create.assert_not_called()
        fake_timer.start.assert_not_called()

    def test_replacement_token_entering_offline_mode_clears_previous_expiry(self):
        with mock.patch.object(pnUtil.APP, "clearInitializer"), \
                mock.patch.object(pnUtil.APP, "trigger"), \
                mock.patch.object(plexapp, "SERVERMANAGER", mock.Mock()), \
                mock.patch.object(self.account, "saveState"):
            self.account.onAccountResponse(None, response(422), context(background=False))

        self.assertTrue(self.account.isExpired)
        self.assertIsNone(self.account.authToken)

        with mock.patch.object(pnUtil.APP, "startRequest") as start_req, \
                mock.patch.object(pnUtil.APP, "clearInitializer"), \
                mock.patch.object(pnUtil.APP, "trigger"), \
                mock.patch.object(self.account, "scheduleOfflineRetry"):
            self.account.validateToken("replacement-token", force_resource_refresh=True)
            self.assertFalse(self.account.isExpired)
            (_, req_ctx, _), _ = start_req.call_args
            self.account.onAccountResponse(None, response(503), req_ctx)

        self.assertEqual(self.account.authToken, "replacement-token")
        self.assertTrue(self.account.isOffline)
        self.assertFalse(self.account.isExpired)

    def test_legacy_home_options_list_fits_all_plex_user_menu_rows(self):
        import xml.etree.ElementTree as ET
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data
        from .base import make_engine

        engine = make_engine(self.mktemp())
        engine.prepare_loader([engine.custom_template_dir, engine.template_dir])
        data = prepare_template_data("modern-colored", TEMPLATE_CONTEXTS)
        xml = engine.compile("script-plex-home.xml.tpl", data)
        root = ET.fromstring(xml)
        lst = root.find(".//control[@id='250']")
        self.assertIsNotNone(lst)
        self.assertGreaterEqual(float(lst.findtext("height")), 594.0)


class Screen(watchlist.WatchlistUtilsMixin):
    def __init__(self):
        super(Screen, self).__init__()
        self.props = {}

    def setBoolProperty(self, key, value):
        self.props[key] = bool(value)


class WatchlistReinitTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        self.pnAccount = mock.Mock(isOffline=True)
        for patcher in (mock.patch.object(watchlist.pnUtil, "ACCOUNT", self.pnAccount, create=True),
                        mock.patch.object(watchlist.util, "getUserSetting", return_value=True)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.item = mock.Mock(guid="plex://show/abc")

    def test_a_screen_opened_offline_gets_its_buttons_when_shown_again_online(self):
        screen = Screen()
        self.assertFalse(screen.watchlist_setup(self.item))
        self.assertFalse(screen.props["watchlist_enabled"])
        self.pnAccount.isOffline = False
        self.assertTrue(screen.watchlist_reinit(self.item))
        self.assertTrue(screen.props["watchlist_enabled"])

    def test_already_on_it_isnt_news(self):
        self.pnAccount.isOffline = False
        screen = Screen()
        screen.watchlist_setup(self.item)
        self.assertFalse(screen.watchlist_reinit(self.item))

    def test_going_offline_meanwhile_hides_them(self):
        self.pnAccount.isOffline = False
        screen = Screen()
        screen.watchlist_setup(self.item)
        self.pnAccount.isOffline = True
        screen.watchlist_reinit(self.item)
        self.assertFalse(screen.props["watchlist_enabled"])

    def test_a_screen_that_never_set_it_up_stays_without(self):
        # an artist's: ShowWindow's onReInit(), never its watchlist_setup()
        self.pnAccount.isOffline = False
        screen = Screen()
        self.assertFalse(screen.watchlist_reinit(self.item))
        self.assertNotIn("watchlist_enabled", screen.props)

class SwitchConfirmationTest(AccountTestCase):
    def attempt(self, result):
        switch = mock.Mock()
        switch.postToStringWithTimeout.return_value = b'<user authenticationToken="candidate"/>'
        verify = mock.Mock(path='/users/account')
        verify.getPostWithTimeout.return_value = result
        with mock.patch.object(myplexaccount.myplexrequest, 'MyPlexRequest', side_effect=[switch, verify]), \
                mock.patch.object(self.account, 'cacheLocalUser') as cache, \
                mock.patch.object(self.account, 'fetchServerTokens', return_value={}), \
                mock.patch.object(self.account, 'refreshSubscription'), \
                mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock()):
            ok = self.account.switchHomeUser('2', silent=True)
        verify.addHeader.assert_called_with('X-Plex-Token', 'candidate')
        verify.server.buildUrl.assert_called_once_with('/users/account', includeToken=False)
        self.assertEqual(cache.called, ok)
        return ok

    def test_timeout_keeps_the_current_profile_and_token(self):
        self.assertFalse(self.attempt(None))
        self.assertEqual((self.account.ID, self.account.authToken), ('1', 'not-a-real-token'))
        self.assertFalse(self.account.isOffline)
        self.assertNotIn('change:user', self.triggered)

    def test_only_the_requested_verified_identity_is_committed(self):
        res = requests.Response()
        res.status_code = 200
        res.encoding = 'utf-8'
        res._content_consumed = True
        res._content = ACCOUNT_XML.encode()
        self.assertFalse(self.attempt(res))
        res._content = ACCOUNT_XML.replace('id="1"', 'id="2"').replace('not-a-real-token', 'candidate').encode()
        self.assertTrue(self.attempt(res))
        self.assertEqual((self.account.ID, self.account.authToken), ('2', 'candidate'))
        self.assertIn('change:user', self.triggered)
