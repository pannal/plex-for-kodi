# coding=utf-8
"""The "Return to user selection on idle after" setting (idle_user_select)."""
from __future__ import absolute_import

import time
from types import SimpleNamespace
from unittest.mock import patch

from kodienv import ENV
ENV.abort_requested = True
import plexnet  # noqa: E402
from kodi_six import xbmc  # noqa: E402
from lib import backgroundthread, main, player, util  # noqa: E402
from lib.windows import background, home, kodigui, opener, photos, search, userselect, windowutils  # noqa: E402
from plexnet import plexapp  # noqa: E402
from plexnet.signalsmixin import SignalsMixin  # noqa: E402
from tests.base import KodiTestCase, ensure_plex_interface  # noqa: E402


def noop(*args, **kwargs):
    pass


class PatchMixin(object):
    def patch(self, obj, name, value):
        patcher = patch.object(obj, name, value)
        patcher.start()
        self.addCleanup(patcher.stop)


class IdleUserSelectTest(PatchMixin, KodiTestCase):
    TIMEOUT = 600

    def setUp(self):
        super(IdleUserSelectTest, self).setUp()
        ensure_plex_interface()
        self.events = []
        self.app = SignalsMixin()
        for signal in ('close.dialogs', 'close.windows'):
            self.app.on(signal, noop)
        self.app.trigger = self.recordTrigger(self.app.trigger)
        self.patch(plexapp.util, 'APP', self.app)
        self.patch(plexapp.util, 'LOCAL_MODE', False)
        self.account = SimpleNamespace(isOffline=False, homeUsers=[1, 2], isProtected=False)
        self.patch(plexapp, 'ACCOUNT', self.account)
        self.stops = []
        self.player = SimpleNamespace(bgmPlaying=False, stopAndWait=lambda **kw: self.stops.append(kw))
        self.patch(player, 'PLAYER', self.player)
        self.patch(util, 'MONITOR', SimpleNamespace(device_sleeping=False))
        # Home (or one of our windows above it) is what Kodi shows
        ENV.current_window_id = 13001
        self.patch(kodigui.BaseFunctions, 'lastWinID', 13001)
        self.patch(kodigui, 'LAST_BG_URL', 'http://last/bg')
        util.setGlobalProperty('is_active', '1')
        ENV.settings['idle_user_select'] = str(self.TIMEOUT)
        ENV.idle_time = self.TIMEOUT + 1
        self.win = self.homeWindow()

    def recordTrigger(self, trigger):
        def wrapped(signal, *args, **kwargs):
            self.events.append(signal)
            return trigger(signal, *args, **kwargs)
        return wrapped

    def homeWindow(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win._idleUserSelectPending = False
        # long enough ago that only Kodi's idle time decides
        win._idleActivitySince = time.time() - 10 * self.TIMEOUT
        win._restarting = False
        win._ignoreInput = False
        win._ignoreReInit = False
        win._shuttingDown = False
        win._ignoreTick = False
        win._updateSourceChanged = False
        win.movingSection = False
        win.lastSection = None
        win.closeOption = None
        win._winID = 13001
        win.isOpen = True
        win._closing = False
        win.backgrounds = []
        win.windowSetBackground = win.backgrounds.append
        return win

    def assertReturnedToUserSelection(self):
        self.assertEqual(self.win.closeOption, 'idle_switch')
        self.assertEqual(self.events, ['close.dialogs', 'close.windows'])
        self.assertIsNone(kodigui.LAST_BG_URL)
        self.assertEqual(self.win.backgrounds, [None])
        self.assertFalse(self.win.isOpen)
        # closing the windows above Home re-inits it; that mustn't touch anything any more
        self.assertTrue(self.win._ignoreReInit and self.win._restarting and self.win._shuttingDown)

    def assertStayed(self):
        self.assertIsNone(self.win.closeOption)
        self.assertEqual(self.events, [])
        self.assertTrue(self.win.isOpen)

    def test_home_starts_with_a_fresh_idle_state(self):
        for base in (kodigui.BaseWindow, home.SpoilersMixin):
            self.patch(base, '__init__', noop)
        self.patch(windowutils, 'HOME', None)
        win = home.HomeWindow()
        self.assertFalse(win._idleUserSelectPending)
        self.assertAlmostEqual(win._idleActivitySince, time.time(), delta=5)

    def test_setting_registered_and_off_by_default(self):
        self.assertEqual(util.DEFAULT_SETTINGS['idle_user_select'], 0)
        del ENV.settings['idle_user_select']
        self.assertEqual(util.getSetting('idle_user_select'), 0)
        ENV.idle_time = 100000
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_returns_to_user_selection_after_timeout(self):
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_not_before_timeout(self):
        ENV.idle_time = self.TIMEOUT - 1
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_fires_once(self):
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertEqual(self.events, ['close.dialogs', 'close.windows'])

    def test_reinit_while_closing_changes_nothing(self):
        self.assertTrue(self.win.checkIdleUserSelect())
        self.win.onReInit()
        self.assertIsNone(kodigui.LAST_BG_URL)
        self.assertEqual(self.win.closeOption, 'idle_switch')

    def test_playback_counts_as_activity(self):
        # Kodi's idle time keeps counting while something plays without input
        ENV.idle_time = 2 * 3600
        xbmc.Player.playing_video = True
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()
        self.assertAlmostEqual(self.win._idleActivitySince, time.time(), delta=5)

        # the end of a long film isn't idle time
        xbmc.Player.playing_video = False
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        self.win._idleActivitySince -= self.TIMEOUT
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_audio_playback_counts_as_activity(self):
        xbmc.Player.playing_audio = True
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_photo_slideshow_counts_as_activity(self):
        util.setGlobalProperty('slideshow_running', '1')
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_theme_music_is_not_activity_and_gets_stopped(self):
        xbmc.Player.playing_audio = True
        self.player.bgmPlaying = True
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()
        self.assertEqual(len(self.stops), 1)

    def test_theme_music_under_screensaver_waits_for_it(self):
        # stopping playback wakes the screensaver (and the TV over CEC)
        xbmc.Player.playing_audio = True
        self.player.bgmPlaying = True
        for condition in ('System.ScreenSaverActive', 'System.DPMSActive'):
            ENV.cond_visibility[condition] = True
            self.assertFalse(self.win.checkIdleUserSelect(), condition)
            self.assertStayed()
            self.assertEqual(self.stops, [])
            ENV.cond_visibility[condition] = False

        ENV.idle_time = 1
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_switches_under_kodis_own_screensaver(self):
        ENV.cond_visibility['System.ScreenSaverActive'] = True
        for mode in ('screensaver.xbmc.builtin.dim', 'screensaver.xbmc.builtin.black'):
            ENV.kodi_settings['screensaver.mode'] = mode
            self.assertFalse(self.win.idleUserSelectBlocked(), mode)
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_screensaver_forced_on_with_mode_none_switches(self):
        # ActivateScreensaver with the mode set to None: nothing is shown, so nothing can be woken
        ENV.cond_visibility['System.ScreenSaverActive'] = True
        ENV.kodi_settings['screensaver.mode'] = ''
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_unknown_screensaver_mode_defers(self):
        ENV.cond_visibility['System.ScreenSaverActive'] = True
        del ENV.kodi_settings['screensaver.mode']
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_addon_screensaver_starting_defers_until_it_is_gone(self):
        # its window shows up a moment after Kodi activates it; switching in between leaves it stuck on top
        ENV.cond_visibility['System.ScreenSaverActive'] = True
        ENV.kodi_settings['screensaver.mode'] = 'script.plexmod'
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        ENV.cond_visibility['System.ScreenSaverActive'] = False
        ENV.idle_time = 1
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_single_user_without_pin_has_nothing_to_select(self):
        self.account.homeUsers = [1]
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_single_user_with_pin_gets_the_pin_screen(self):
        self.account.homeUsers = [1]
        self.account.isProtected = True
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_offline_only_in_local_mode(self):
        self.account.isOffline = True
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        self.patch(plexapp.util, 'LOCAL_MODE', True)
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_minimized_is_left_alone(self):
        util.setGlobalProperty('is_active', '')
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_waking_or_restarting_is_left_alone(self):
        for attr, obj in (('_restarting', self.win), ('_ignoreInput', self.win), ('device_sleeping', util.MONITOR)):
            setattr(obj, attr, True)
            self.assertFalse(self.win.checkIdleUserSelect(), attr)
            self.assertStayed()
            setattr(obj, attr, False)
        self.assertTrue(self.win.checkIdleUserSelect())

    def test_already_closing_is_left_alone(self):
        # e.g. a skin reload sets 'restart' and closes Home once the skin is back
        self.win.closeOption = 'restart'
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertEqual(self.win.closeOption, 'restart')
        self.assertEqual(self.events, [])

    def test_modal_dialog_defers_until_closed(self):
        # ours or anyone's, e.g. a dialog based screensaver: nothing may be left on top of user selection
        ENV.current_dialog_id = 13005
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        # the key press that ended it reset Kodi's idle time; the switch still happens
        ENV.current_dialog_id = 9999
        ENV.idle_time = 1
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_foreign_window_defers_until_it_is_gone(self):
        # e.g. a screensaver add-on's own window; changing windows now would end it (and could wake the TV)
        ENV.current_window_id = 12900
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        ENV.current_window_id = 13001
        ENV.idle_time = 1
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_pending_switch_survives_playback(self):
        # e.g. Play picked in a menu that was left open: the lock still happens, once playback is over
        ENV.current_dialog_id = 13005
        self.assertFalse(self.win.checkIdleUserSelect())
        ENV.current_dialog_id = 9999
        ENV.idle_time = 1
        xbmc.Player.playing_video = True
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

        xbmc.Player.playing_video = False
        self.assertTrue(self.win.checkIdleUserSelect())
        self.assertReturnedToUserSelection()

    def test_turning_it_off_drops_a_pending_switch(self):
        ENV.current_dialog_id = 13005
        self.assertFalse(self.win.checkIdleUserSelect())
        ENV.current_dialog_id = 9999
        ENV.settings['idle_user_select'] = '0'
        self.assertFalse(self.win.checkIdleUserSelect())
        ENV.settings['idle_user_select'] = str(self.TIMEOUT)
        ENV.idle_time = 1
        self.assertFalse(self.win.checkIdleUserSelect())
        self.assertStayed()

    def test_tick_checks_while_screensaver_suppresses_updates(self):
        # the screensaver sets _ignoreTick; an idle box usually has it up
        self.win.lastSection = home.home_section
        self.win.sectionHubs = {}
        self.win._ignoreTick = True
        self.win.tick()
        self.assertReturnedToUserSelection()

    def test_tick_checks_while_moving_a_section(self):
        self.win.movingSection = True
        self.win.tick()
        self.assertReturnedToUserSelection()

    def test_tick_stops_after_the_switch(self):
        self.win.tick()
        self.win.closeOption = None
        self.win.tick()
        self.assertEqual(self.events, ['close.dialogs', 'close.windows'])

    def test_shutdown_skips_storing_the_background(self):
        self.patch(plexnet.asyncadapter, 'STOP_RETRYING_REQUESTS', False)
        stored = []
        self.win.storeLastBG = lambda: stored.append(True)
        self.win.unhookSignals = noop
        self.win.closeOption = 'idle_switch'
        self.win.shutdown()
        self.assertEqual(stored, [])

        self.win.closeOption = 'exit'
        self.win.shutdown()
        self.assertEqual(stored, [True])


class FakeHome(object):
    def __init__(self, closeOption):
        self.closeOption = closeOption

    def waitForOpen(self, **kwargs):
        return True

    def modal(self):
        pass


class MainIdleSwitchTest(PatchMixin, KodiTestCase):
    """lib.main's handling of the 'idle_switch' close option."""

    def setUp(self):
        super(MainIdleSwitchTest, self).setUp()
        ensure_plex_interface()
        self.account = SimpleNamespace(isOffline=False, isAuthenticated=True, homeUsers=[1, 2],
                                       isProtected=True, ID='u1', isSignedIn=True)
        self.background = SimpleNamespace(_winID=13000, calls=[])
        self.background.activate = lambda: self.background.calls.append('activate')
        self.background.show = lambda: self.background.calls.append('show')
        for obj, name, value in (
                (plexapp, 'ACCOUNT', self.account),
                (plexapp, 'SERVERMANAGER', SimpleNamespace(selectedServer=object())),
                (plexapp.util, 'LOCAL_MODE', False),
                (plexapp.util, 'APP', SimpleNamespace(preShutdown=noop, shutdown=noop)),
                (plexapp.util, 'INTERFACE', SimpleNamespace(shutdownCache=noop,
                                                             playbackManager=SimpleNamespace(deinit=noop))),
                (main, 'BACKGROUND', self.background),
                (main.plex, 'init', lambda local=False: True),
                (main.dcm, 'storeDataCache', noop), (main.dcm, 'deinit', noop),
                (player, 'shutdown', noop),
                (util, 'CRON', SimpleNamespace(stop=noop, cancelReceiver=noop)),
                (backgroundthread, 'BGThreader', SimpleNamespace(shutdown=noop)),
                (main, 'waitForThreads', noop),
                (main, 'exit_timer', SimpleNamespace(is_alive=lambda: False, start=noop)),
                (background, 'setBusy', noop), (background, 'setSplash', noop),
                (background, 'setShutdown', noop), (background, 'killMonitor', noop),
                (windowutils, 'shutdownHome', noop),
                (util, 'shutdown', noop),
                (util, 'MONITOR', SimpleNamespace(abortRequested=lambda: False, trigger=noop))):
            self.patch(obj, name, value)
        self.homes = []
        self.selections = 0

    def runMain(self, closeOptions, results):
        closeOptions, results = list(closeOptions), list(results)

        def create():
            self.homes.append(FakeHome(closeOptions.pop(0)))
            return self.homes[-1]

        def start(winID):
            self.selections += 1
            result = results.pop(0)
            return result() if callable(result) else result

        with patch.object(home.HomeWindow, 'create', staticmethod(create)), patch.object(userselect, 'start', start):
            main._main()

    def test_back_after_idle_does_not_restore_a_protected_user(self):
        self.runMain(['idle_switch'], ['cancel', None])
        self.assertEqual(self.selections, 2)
        self.assertFalse(self.account.isAuthenticated)
        self.assertEqual(len(self.homes), 1)

    def test_back_after_idle_restores_an_unprotected_user(self):
        self.account.isProtected = False
        self.runMain(['idle_switch', 'exit'], ['cancel'])
        self.assertEqual(self.selections, 1)
        self.assertTrue(self.account.isAuthenticated)
        self.assertEqual(len(self.homes), 2)

    def test_back_after_manual_switch_still_restores_a_protected_user(self):
        self.runMain(['switch', 'exit'], ['cancel'])
        self.assertTrue(self.account.isAuthenticated)
        self.assertEqual(len(self.homes), 2)

    def test_idle_switch_shows_the_background_without_waking_the_screensaver(self):
        # Home or Kodi's home can still be active here; the ReplaceWindow built-in would wake the screensaver
        ENV.current_window_id = 13001
        self.runMain(['idle_switch'], ['cancel', None])
        self.assertEqual(self.background.calls[0], 'show')
        self.assertNotIn('activate', self.background.calls)

    def test_idle_switch_activates_the_background_when_already_shown(self):
        ENV.current_window_id = 13000
        self.runMain(['idle_switch'], ['cancel', None])
        self.assertEqual(self.background.calls[0], 'activate')

    def test_a_later_manual_switch_restores_a_protected_user_again(self):
        def picked():
            # picking a user (with its PIN) authenticates
            self.account.isAuthenticated = True
            return True

        self.runMain(['idle_switch', 'switch', 'exit'], [picked, 'cancel'])
        self.assertTrue(self.account.isAuthenticated)
        self.assertEqual(len(self.homes), 3)

    def test_manual_switch_activates_the_background_as_before(self):
        ENV.current_window_id = 13001
        self.runMain(['switch', 'exit'], ['cancel'])
        self.assertEqual(self.background.calls[0], 'activate')
        self.assertNotIn('show', self.background.calls)


class SlideshowFlagTest(PatchMixin, KodiTestCase):
    """The photo slideshow flags itself, so the idle check sees it as activity."""

    def runSlideshow(self, nextRaises=False):
        win = photos.PhotoWindow.__new__(photos.PhotoWindow)
        win.slideshowNext = 1 if nextRaises else None
        win.resetSlideshowTimeout = noop
        seen = []

        def waitForAbort(timeout):
            seen.append(util.getGlobalProperty('slideshow_running'))
            if not nextRaises:
                win.slideshowRunning = False
            return False

        def failingNext():
            raise RuntimeError('next failed')

        win.next = failingNext
        self.patch(util, 'MONITOR', SimpleNamespace(waitForAbort=waitForAbort))
        if nextRaises:
            with self.assertRaises(RuntimeError):
                win.slideshow()
        else:
            win.slideshow()
        return seen

    def test_flagged_while_running(self):
        self.assertEqual(self.runSlideshow(), ['1'])
        self.assertEqual(util.getGlobalProperty('slideshow_running'), '')

    def test_flag_cleared_when_it_fails(self):
        self.assertEqual(self.runSlideshow(nextRaises=True), ['1'])
        self.assertEqual(util.getGlobalProperty('slideshow_running'), '')


class SearchResultReshowTest(PatchMixin, KodiTestCase):
    """Search comes back after a result window closes, but not over a Home that's closing."""

    def setUp(self):
        super(SearchResultReshowTest, self).setUp()
        ensure_plex_interface()
        self.app = SignalsMixin()
        self.patch(plexapp.util, 'APP', self.app)
        self.home = SimpleNamespace(closeOption=None)
        self.patch(windowutils, 'HOME', self.home)

    def clickResult(self, whileOpen=noop):
        win = search.SearchDialog.__new__(search.SearchDialog)
        win.exitCommand = None
        win.isActive = True
        win._closing = False
        win.isOpen = True
        item = SimpleNamespace(TYPE='movie', exists=lambda: True)
        control = SimpleNamespace(controlID=2100, getSelectedItem=lambda: SimpleNamespace(dataSource=item))
        win.hubControls = [control]
        win.edit = SimpleNamespace(getText=lambda: 'query')
        win.addToHistory = noop
        win.close = noop
        win.shows = []
        win.show = lambda: win.shows.append(True)

        def openResult(obj, **kwargs):
            whileOpen()
            # the result window got closed, without a command
            return ''

        with patch.object(opener, 'open', openResult):
            win.hubItemClicked(2100)
        return win

    def test_comes_back_after_the_result_closes(self):
        win = self.clickResult()
        self.assertEqual(win.shows, [True])
        self.assertTrue(win.isActive)

    def test_not_over_a_closing_home(self):
        def idleSwitch():
            self.home.closeOption = 'idle_switch'

        win = self.clickResult(idleSwitch)
        self.assertEqual(win.shows, [])
        self.assertFalse(win.isActive)
