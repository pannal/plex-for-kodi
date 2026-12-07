"""
A skin reload with the add-on open (a skin update, or a manual reload) on stock Kodi 21: Kodi rebuilds our open windows'
controls from the XML and re-inits the active one, without the GUI.OnSkinLoaded notice the monitor waits for (Kodi 22
only). Lists came back empty, keys stopped working, and the freed control objects crashed Kodi on the next touch.
Every window now has a hidden list, 667 (base.xml.tpl), given one item at its first init; a re-init that finds it
empty, on the topmost window, restarts the add-on - once, whichever path notices first. Ported from Plex Uno 12d09394.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Window(kodigui.BaseWindow):
    def __init__(self):
        self.started = True
        self._marked = True
        self._winID = 10100
        self.inited = []

    def _onInit(self):
        self.inited.append(True)


class SkinReloadTest(KodiTestCase):
    def setUp(self):
        super(SkinReloadTest, self).setUp()
        windowutils._restartingForSkinReload = False
        self.addCleanup(setattr, windowutils, '_restartingForSkinReload', False)

    def reinit(self, marker_items, window_id=10100, dialog_id=9999):
        win = Window()
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=window_id), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=dialog_id), \
                mock.patch.object(kodigui.xbmc, 'getInfoLabel', return_value=marker_items), \
                mock.patch.object(windowutils, 'restartAfterSkinReload') as restart:
            win.onInit()
        return win, restart

    def test_an_emptied_marker_restarts_before_any_control_is_touched(self):
        win, restart = self.reinit('0')
        restart.assert_called_once()
        self.assertEqual(win.inited, [])

    def test_a_normal_return_carries_on(self):
        win, restart = self.reinit('1')
        restart.assert_not_called()
        self.assertEqual(win.inited, [True])

    def test_only_the_topmost_window_checks(self):
        for kwargs in ({'window_id': 10200}, {'dialog_id': 10300}):
            win, restart = self.reinit('0', **kwargs)
            restart.assert_not_called()

    def test_the_restart_happens_once(self):
        home = mock.Mock()
        with mock.patch.object(windowutils, 'HOME', home):
            windowutils.restartAfterSkinReload('one')
            windowutils.restartAfterSkinReload('two')
        self.assertEqual(home.closeOption, 'restart')
        home.doClose.assert_called_once_with()


class RestoreThemeTest(KodiTestCase):
    def restore(self, theme, target, xml='', home=None, current=10000):
        from lib import monitor, util
        with mock.patch.object(monitor, 'getSetting', return_value=theme), \
                mock.patch.object(kodigui.BaseFunctions, 'lastWinID', target), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=current), \
                mock.patch.object(monitor.xbmc, 'getInfoLabel', return_value=xml), \
                mock.patch.object(windowutils, 'HOME', home), mock.patch.object(util, 'reInitAddon'), \
                mock.patch.object(monitor.xbmc, 'executebuiltin') as execute:
            monitor.UtilityMonitor().onNotification(monitor.ADDON_ID, 'Other.RESTORE', '')
        return [call.args[0] for call in execute.call_args_list]

    def test_modern2027_duplicate_launch_during_startup_leaves_home_to_open(self):
        from types import SimpleNamespace
        home = SimpleNamespace(_winID=13009, _closing=False, finishedInit=False)
        bg = 'script-plex-background.xml'
        self.assertEqual(self.restore('modern-2027', None), [])
        self.assertEqual(self.restore('modern-2027', 13008, bg, home), [])
        home.finishedInit = True
        self.assertEqual(self.restore('modern-2027', 13008, bg, home, 13008), ['ReplaceWindow(13009)'])
        self.assertEqual(self.restore('modern-2027', 13008, bg, home, 13009), [])
        self.assertEqual(self.restore('modern-2027', 13010, 'script-plex-pre_play.xml', home), ['ReplaceWindow(13010)'])

    def test_other_themes_keep_their_saved_window_and_restart_paths(self):
        for theme in ('classic', 'modern', 'modern-dotted', 'modern-colored'):
            with self.subTest(theme=theme):
                self.assertEqual(self.restore(theme, 13008, 'script-plex-background.xml'), ['ReplaceWindow(13008)'])
                home = mock.Mock()
                self.restore(theme, None, home=home)
                home.doClose.assert_called_once_with()
