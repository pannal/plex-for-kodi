"""
The add-on's Kodi monitor (lib/monitor.py, UtilityMonitor): Kodi's notifications and what they set off. The device
sleeping runs the "action on sleep" (quit, reboot, CEC standby...) and waking clears it; the TV going to standby (or
another CEC source taking over) is noted until it comes back; Kodi quitting stops playback and closes Home; Kodi
asking the add-on to come back to the front re-activates its last window, or restarts the add-on when there's none to
go back to - except under the Modern (2027) themes while its first window is still opening. The screensaver can stop
playback - and then comes straight back on - or send the library back to Home; Home itself can be brought back over
every other window. Kodi, Home and the player are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import monitor as monitor_module  # noqa: E402
from lib import util  # noqa: E402
from lib.kodi_util import ADDON_ID  # noqa: E402
from lib.windows import kodigui, windowutils  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does
from plexnet import plexapp  # noqa: E402

from .base import KodiTestCase  # noqa: E402

KODI = 'xbmc'
CLASSIC = 'modern-colored'


class MonitorTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.video_playing = False
        util.setSetting('onss_library_back_home', False)  # its default depends on the device
        self.player = SimpleNamespace(isPlayingVideo=lambda: self.video_playing, stop=mock.Mock())
        self.home = mock.Mock(_winID=None, closeOption=None, go_root=False)
        for target, name, value in (
            (monitor_module.xbmc, 'Player', lambda: self.player),
            (monitor_module.xbmc, 'restart', mock.Mock()),
            (windowutils, 'HOME', self.home),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.monitor = monitor_module.UtilityMonitor()
        self.signals = []
        for signal in (
            'system.sleep',
            'system.wakeup',
            'tv.standby',
            'system.exit',
            'screensaver.activated',
            'screensaver.deactivated',
            'library.back_home',
        ):
            self.monitor.on(signal, lambda signal=signal, **kw: self.signals.append(signal))

    def notify(self, method, sender=KODI, data=''):
        self.monitor.onNotification(sender, method, data)


class SleepTest(MonitorTestCase):
    def test_the_action_on_sleep(self):
        for action, builtin in (
            ('quit', 'Quit'),
            ('cecstandby', 'CECStandby'),
            ('hibernate', 'Hibernate'),
            ('suspend', 'Suspend'),
            ('logoff', 'System.LogOff'),
        ):
            with self.subTest(action=action):
                ENV.builtins.clear()
                util.setSetting('action_on_sleep', action)

                self.notify('System.OnSleep')

                self.assertEqual(ENV.builtins[-1:], [builtin])
        self.assertTrue(self.monitor.device_sleeping)

    def test_reboot_or_nothing(self):
        util.setSetting('action_on_sleep', 'reboot')
        self.notify('System.OnSleep')
        util.setSetting('action_on_sleep', 'none')
        self.notify('System.OnSleep')

        monitor_module.xbmc.restart.assert_called_once_with()
        self.assertEqual(self.signals, ['system.sleep', 'system.sleep'])

    def test_waking_clears_sleep_and_tv_standby(self):
        self.monitor.device_sleeping = self.monitor.tv_standby = True

        self.notify('System.OnWake')

        self.assertEqual((self.monitor.device_sleeping, self.monitor.tv_standby), (False, False))
        self.assertEqual(self.signals, ['system.wakeup'])

    def test_volume_changes_are_ignored(self):
        self.notify('Application.OnVolumeChanged', data='{"volume": 50}')

        self.assertEqual((self.signals, self.monitor.device_sleeping), ([], False))


class TVStandbyTest(MonitorTestCase):
    def test_the_tv_going_away_and_coming_back(self):
        for method in ('Other.OnTVStandby', 'Other.OnCECSourceDeactivated'):
            with self.subTest(method=method):
                self.monitor.tv_standby = False

                self.notify(method)

                self.assertTrue(self.monitor.tv_standby)
        self.notify('Other.OnCECSourceActivated')

        self.assertEqual((self.monitor.tv_standby, self.signals), (False, ['tv.standby', 'tv.standby']))


class QuitTest(MonitorTestCase):
    def test_kodi_quitting_stops_playback_and_closes_home(self):
        self.video_playing = True

        self.notify('System.OnQuit')

        self.player.stop.assert_called_once_with()
        self.assertEqual((self.home.closeOption, self.signals), ('kodi_exit', ['system.exit']))
        self.home.doClose.assert_called_once_with()


class RestoreTest(MonitorTestCase):
    def restore(self, last_window):
        with mock.patch.object(kodigui.BaseFunctions, 'lastWinID', last_window), mock.patch(
            'lib.util.reInitAddon'
        ) as reinit:
            self.notify('{0}.RESTORE'.format(ADDON_ID), sender=ADDON_ID)
        return reinit

    def test_back_to_its_last_window(self):
        util.setGlobalProperty('is_active', '')

        reinit = self.restore(13010)

        reinit.assert_called_once_with()
        self.assertEqual((ENV.builtins, util.getGlobalProperty('is_active')), (['ReplaceWindow(13010)'], '1'))
        self.home.doClose.assert_not_called()

    def test_nothing_to_go_back_to_restarts_it(self):
        for theme, last_window in ((CLASSIC, None), (CLASSIC, 10000), (util.DEF_THEME, 10000)):
            with self.subTest(theme=theme, last_window=last_window):
                util.setSetting('theme', theme)
                self.home.doClose.reset_mock()

                reinit = self.restore(last_window)

                self.home.doClose.assert_called_once_with()
                reinit.assert_not_called()

    def test_under_the_modern_2027_themes_a_relaunch_while_it_starts_is_ignored(self):
        for theme in util.MODERN_2027_THEMES:
            with self.subTest(theme=theme):
                util.setSetting('theme', theme)

                reinit = self.restore(None)

                self.home.doClose.assert_not_called()
                reinit.assert_not_called()
                self.assertEqual(ENV.builtins, [])

    def test_without_home_it_is_stopped_and_run_again(self):
        util.setSetting('theme', CLASSIC)
        self.home.doClose.side_effect = RuntimeError('never started')

        self.restore(None)

        self.assertEqual(ENV.builtins, ['StopScript({0})'.format(ADDON_ID), 'RunScript({0})'.format(ADDON_ID)])


class ScreensaverTest(MonitorTestCase):
    def test_it_stops_playback_and_comes_straight_back_on(self):
        util.setSetting('player_stop_on_screensaver', True)
        self.video_playing = True

        self.monitor.onScreensaverActivated()
        self.monitor.onScreensaverDeactivated()  # stopping playback ended it
        self.monitor.onScreensaverActivated()  # back on

        self.player.stop.assert_called_once_with()
        self.assertEqual(ENV.builtins, ['activatescreensaver'])
        self.assertEqual((self.signals, self.monitor.ignore_ssevent), (['screensaver.activated'], False))

    def test_with_nothing_playing_it_just_says_so(self):
        util.setSetting('player_stop_on_screensaver', True)

        self.monitor.onScreensaverActivated()
        self.monitor.onScreensaverDeactivated()

        self.assertEqual((ENV.builtins, self.signals), ([], ['screensaver.activated', 'screensaver.deactivated']))

    def test_back_to_home_from_a_library(self):
        util.setSetting('onss_library_back_home', True)

        self.monitor.onScreensaverActivated()

        self.assertEqual(self.signals, ['library.back_home', 'screensaver.activated'])


class HomeTest(MonitorTestCase):
    def test_home_comes_back_once_the_other_windows_have_closed(self):
        self.home._winID = 10010
        windows = iter([13001, 13002, 10010])
        app = mock.Mock()
        with mock.patch.object(plexapp.util, 'APP', app), mock.patch.object(
            kodigui.xbmcgui, 'getCurrentWindowId', lambda: next(windows)
        ), mock.patch.object(self.monitor, 'waitFor') as waited:
            self.monitor.actionHome()

        self.assertEqual(app.trigger.call_args_list, [mock.call('close.windows'), mock.call('close.dialogs')])
        self.assertEqual((self.home.go_root, waited.call_count), (True, 2))
        self.home.show.assert_called_once_with()

    def test_stop_only_when_a_video_plays(self):
        stopped_idle = self.monitor.actionStop()
        self.video_playing = True

        self.assertEqual((stopped_idle, self.monitor.actionStop()), (False, True))
        self.player.stop.assert_called_once_with()
