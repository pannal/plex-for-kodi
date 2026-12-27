# coding=utf-8
"""
Restoring the add-on after Kodi jumped to its own Home screen (10000): Kodi cleared its window history stack, so
RESTORE's ReplaceWindow(<child>) leaves no parent window underneath in Kodi's history. Pressing Back on a child
window with dismissOnClose (PrePlayWindow, EpisodesWindow) or a plain BaseWindow (SettingsWindow) calls Kodi's
WindowXML.close() -> PreviousWindow(), which falls back to Kodi Home (10000) and leaves BaseFunctions.lastWinID
pointing at the destroyed child window. Every subsequent launch then ReplaceWindow()s a dead ID and does nothing.
"""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import monitor as monitor_module  # noqa: E402
from lib import util  # noqa: E402
from lib.kodi_util import ADDON_ID  # noqa: E402
from lib.windows import kodigui, windowutils  # noqa: E402
from lib.windows import settings  # noqa: E402,F401

from .base import KodiTestCase  # noqa: E402


class DismissingChild(kodigui.ControlledWindow):
    dismissOnClose = True
    windowId = -1


class PlainChild(kodigui.BaseWindow):
    windowId = -1


class FakeHomeWindow(kodigui.BaseWindow):
    windowId = -1
    isRootWindow = True


def init_window(cls, win_id, parent_last_id=None):
    if parent_last_id is not None:
        kodigui.BaseFunctions.lastWinID = parent_last_id
    win = cls()
    ENV.current_window_id = win_id
    win._onInit()
    return win


class RestoreAfterHomeCloseTest(KodiTestCase):
    def setUp(self):
        super(RestoreAfterHomeCloseTest, self).setUp()
        self.saved_last_win_id = kodigui.BaseFunctions.lastWinID
        self.addCleanup(setattr, kodigui.BaseFunctions, 'lastWinID', self.saved_last_win_id)
        kodigui.BaseFunctions.lastWinID = None
        self.home = mock.Mock(_winID=13001, _closing=False, finishedInit=True, go_root=False)
        patcher = mock.patch.object(windowutils, 'HOME', self.home)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_dismiss_restores_home_when_kodi_falls_back_to_kodi_home(self):
        child = init_window(DismissingChild, 13002, parent_last_id=13001)

        def kodi_close(*_args):
            ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.dismiss()

        self.home.show.assert_called_once_with()
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_dismiss_restores_non_home_parent_when_two_levels_deep(self):
        child = init_window(DismissingChild, 13003, parent_last_id=13002)

        def kodi_close(*_args):
            ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.dismiss()

        self.home.show.assert_not_called()
        self.assertEqual(ENV.builtins, ['ReplaceWindow(13002)'])
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13002)

    def test_dismiss_does_not_reopen_parent_when_kodi_history_already_returned_to_it(self):
        child = init_window(DismissingChild, 13002, parent_last_id=13001)

        def kodi_close(*_args):
            ENV.current_window_id = 13001

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.dismiss()

        self.home.show.assert_not_called()
        self.assertEqual(ENV.builtins, [])
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_dismiss_does_not_pull_user_back_when_window_was_not_active(self):
        child = init_window(DismissingChild, 13002, parent_last_id=13001)
        ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close'):
            child.dismiss()

        self.home.show.assert_not_called()
        self.assertEqual(ENV.builtins, [])
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_plain_base_window_do_close_recovers_from_kodi_home_fallback(self):
        child = init_window(PlainChild, 13002, parent_last_id=13001)

        def kodi_close(*_args):
            ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.doClose()

        self.home.show.assert_called_once_with()
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_go_home_and_close_signal_and_home_close_do_not_trigger_fallback_restore(self):
        with self.subTest('go_home'):
            child = init_window(PlainChild, 13002, parent_last_id=13001)
            child.exitCommand = 'HOME'

            def kodi_close(*_args):
                ENV.current_window_id = 10000

            with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
                child.doClose()
            self.home.show.assert_not_called()

        with self.subTest('close_signal'):
            child = init_window(PlainChild, 13002, parent_last_id=13001)

            def kodi_close(*_args):
                ENV.current_window_id = 10000

            with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
                child.onCloseSignal()
            self.home.show.assert_not_called()

        with self.subTest('home_window_closing'):
            home_win = init_window(FakeHomeWindow, 13001)

            def kodi_close(*_args):
                ENV.current_window_id = 10000

            with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
                home_win.doClose()
            self.home.show.assert_not_called()
            self.assertEqual(ENV.builtins, [])

    def test_subclass_of_a_root_window_keeps_no_parent(self):
        class RenamedHome(FakeHomeWindow):
            pass

        home_win = init_window(RenamedHome, 13001, parent_last_id=13005)
        self.assertIsNone(home_win._parentWinID)
        self.assertIsNone(home_win._parentRestoreTarget())

    def test_closing_child_does_not_clobber_newer_last_win_id(self):
        child = init_window(DismissingChild, 13002, parent_last_id=13001)
        kodigui.BaseFunctions.lastWinID = 13005

        child.doClose()

        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13005)

    def test_modal_return_releases_dead_child_last_win_id_even_without_do_close(self):
        child = init_window(PlainChild, 13002, parent_last_id=13001)
        with mock.patch.object(child, 'doModal'):
            child.modal()

        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_dismiss_falls_back_to_live_home_when_non_home_parent_is_gone(self):
        ENV.window_props[13001]['xmlfile'] = 'script-plex-home.xml'
        ENV.window_props[13002].pop('xmlfile', None)
        child = init_window(DismissingChild, 13003, parent_last_id=13002)

        def kodi_close(*_args):
            ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.dismiss()

        self.home.show.assert_called_once_with()
        self.assertEqual(ENV.builtins, [])
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_dismiss_falls_back_to_live_home_when_parent_is_background_window(self):
        ENV.window_props[13001]['xmlfile'] = 'script-plex-home.xml'
        ENV.window_props[13002]['xmlfile'] = 'script-plex-background.xml'
        child = init_window(DismissingChild, 13003, parent_last_id=13002)

        def kodi_close(*_args):
            ENV.current_window_id = 10000

        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'close', side_effect=kodi_close):
            child.dismiss()

        self.home.show.assert_called_once_with()
        self.assertEqual(ENV.builtins, [])
        self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)


class MonitorRestoreDeadWindowTest(KodiTestCase):
    def setUp(self):
        super(MonitorRestoreDeadWindowTest, self).setUp()
        self.saved_last_win_id = kodigui.BaseFunctions.lastWinID
        self.addCleanup(setattr, kodigui.BaseFunctions, 'lastWinID', self.saved_last_win_id)
        self.monitor = monitor_module.UtilityMonitor()

    def test_restore_falls_back_to_live_home_when_last_window_is_gone(self):
        for theme in ('modern-2027', 'modern-colored'):
            with self.subTest(theme=theme):
                ENV.builtins.clear()
                ENV.current_window_id = 10000
                ENV.window_props[13001]['xmlfile'] = 'script-plex-home.xml'
                ENV.window_props[13002].pop('xmlfile', None)
                home = SimpleNamespace(_winID=13001, _closing=False, finishedInit=True)
                kodigui.BaseFunctions.lastWinID = 13002

                with mock.patch.object(monitor_module, 'getSetting', return_value=theme), \
                        mock.patch.object(windowutils, 'HOME', home), \
                        mock.patch.object(util, 'reInitAddon'):
                    self.monitor.onNotification(ADDON_ID, '{0}.RESTORE'.format(ADDON_ID), '{}')

                self.assertEqual(ENV.builtins, ['ReplaceWindow(13001)'])
                self.assertEqual(kodigui.BaseFunctions.lastWinID, 13001)

    def test_restore_keeps_live_child_window_when_it_still_exists(self):
        for theme in ('modern-2027', 'modern-colored'):
            with self.subTest(theme=theme):
                ENV.builtins.clear()
                ENV.current_window_id = 10000
                ENV.window_props[13001]['xmlfile'] = 'script-plex-home.xml'
                ENV.window_props[13002]['xmlfile'] = 'script-plex-pre_play.xml'
                home = SimpleNamespace(_winID=13001, _closing=False, finishedInit=True)
                kodigui.BaseFunctions.lastWinID = 13002

                with mock.patch.object(monitor_module, 'getSetting', return_value=theme), \
                        mock.patch.object(windowutils, 'HOME', home), \
                        mock.patch.object(util, 'reInitAddon'):
                    self.monitor.onNotification(ADDON_ID, '{0}.RESTORE'.format(ADDON_ID), '{}')

                self.assertEqual(ENV.builtins, ['ReplaceWindow(13002)'])
                self.assertEqual(kodigui.BaseFunctions.lastWinID, 13002)
