import os
import tempfile
from pathlib import Path
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from .base import KodiTestCase
from lib import kodi_util, service_runner, util
from lib.windows import home


class ExternalUpdateTest(KodiTestCase):
    def test_replacing_manifest_with_identical_version_bytes_and_timestamp_changes_id(self):
        with tempfile.TemporaryDirectory() as path, mock.patch.object(kodi_util.ADDON, 'getAddonInfo',
                side_effect=lambda key: path if key == 'path' else '1.0'):
            manifest = Path(path, 'addon.xml')
            replacement = Path(path, 'staged.xml')
            manifest.write_bytes(b'1')
            replacement.write_bytes(manifest.read_bytes())
            stat = manifest.stat()
            os.utime(replacement, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            original = kodi_util.installationId()
            self.assertTrue(original)
            self.assertEqual(original, kodi_util.installationId())
            replacement.replace(manifest)
            self.assertNotEqual(original, kodi_util.installationId())

    def test_reinstalled_service_only_signals_a_session_running_the_old_files(self):
        for running, installed, expected in [('old', 'new', 'old'), ('new', 'new', ''), ('', 'new', ''), ('old', '', '')]:
            with self.subTest(running=running, installed=installed), mock.patch.object(kodi_util, 'INSTALLATION_ID', installed):
                util.setGlobalProperty(kodi_util.SERVICE_STARTED_PROP, '1')
                util.setGlobalProperty('running.installation', running)
                util.setGlobalProperty('replaced.installation', '')
                with mock.patch.object(kodi_util.xbmc, 'executebuiltin') as start:
                    service_runner.main()
                self.assertEqual(util.getGlobalProperty('replaced.installation'), expected)
                start.assert_not_called()

    def test_close_after_real_playback_and_reopen_only_a_foreground_session(self):
        for foreground, expected in [(True, 'restart'), (False, 'update')]:
            with self.subTest(foreground=foreground), mock.patch.object(home, 'INSTALLATION_ID', 'old'), \
                    mock.patch.object(home.xbmc, 'Player') as player, mock.patch.object(home.player, 'PLAYER') as addon_player, \
                    mock.patch.object(util.MONITOR, 'abortRequested', return_value=False), \
                    mock.patch.object(home.plexapp.util.APP, 'trigger') as trigger, \
                    mock.patch.object(home.kodigui.BaseFunctions, 'lastWinID', 13001):
                win = home.HomeWindow.__new__(home.HomeWindow)
                win._closing = win._shuttingDown = False
                win.closeOption = None
                win._winID = 13001
                win.doClose = mock.Mock()
                util.setGlobalProperty('replaced.installation', 'old')
                util.setGlobalProperty('is_active', '1' if foreground else '')
                player.return_value.isPlaying.return_value = True
                addon_player.bgmPlaying = False
                self.assertFalse(win.closeForExternalUpdate())
                win.doClose.assert_not_called()
                player.return_value.isPlaying.return_value = False
                self.assertTrue(win.closeForExternalUpdate())
                self.assertEqual(win.closeOption, expected)
                trigger.assert_called_once_with('close.dialogs')
                self.assertFalse(win.closeForExternalUpdate())
                win.doClose.assert_called_once_with()

    def test_waits_while_another_screen_is_open_over_home(self):
        with mock.patch.object(home, 'INSTALLATION_ID', 'old'), mock.patch.object(home.xbmc, 'Player') as player, \
                mock.patch.object(util.MONITOR, 'abortRequested', return_value=False), \
                mock.patch.object(home.plexapp.util.APP, 'trigger') as trigger:
            win = home.HomeWindow.__new__(home.HomeWindow)
            win._closing = win._shuttingDown = False
            win.closeOption = None
            win._winID = 13001
            win.doClose = mock.Mock()
            player.return_value.isPlaying.return_value = False
            util.setGlobalProperty('replaced.installation', 'old')
            util.setGlobalProperty('is_active', '1')
            with mock.patch.object(home.kodigui.BaseFunctions, 'lastWinID', 13002):
                self.assertFalse(win.closeForExternalUpdate())
            win.doClose.assert_not_called()
            trigger.assert_not_called()
            self.assertEqual(util.getGlobalProperty('replaced.installation'), 'old')
            with mock.patch.object(home.kodigui.BaseFunctions, 'lastWinID', 13001):
                self.assertTrue(win.closeForExternalUpdate())
            win.doClose.assert_called_once_with()

    def test_new_session_ignores_old_signal_and_legacy_home_keeps_its_tick_behavior(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        util.setGlobalProperty('replaced.installation', 'old')
        with mock.patch.object(home, 'INSTALLATION_ID', 'new'):
            self.assertFalse(win.closeForExternalUpdate())
        win._shuttingDown = win.hasRail = False
        win.movingSection = True
        with mock.patch.object(win, 'closeForExternalUpdate') as check:
            win.tick()
        check.assert_not_called()
