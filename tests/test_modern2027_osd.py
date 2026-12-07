"""
The Modern (2027) theme's video player OSD (Plex Uno's, lib/windows/seekdialog_modern2027.py): the player opens it under the Modern (2027) theme
only; it keeps the server's now-playing callbacks while it's hidden between videos; its Settings dialog has Repeat,
Shuffle and one Kodi settings row in place of PM4K's OSD buttons and rows, and its Subtitles picker has Download
subtitles, Subtitle Delay and auto-sync. A seek that paused playback has the restarted stream play.
"""

import os
import weakref
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV
from PIL import Image, ImageOps

ENV.abort_requested = True
from plexnet.signalsmixin import SignalsMixin  # noqa: E402
from lib import player  # noqa: E402
from lib.util import T  # noqa: E402
from lib.windows import kodigui, playersettings, seekdialog, seekdialog_modern2027  # noqa: E402

from .base import KodiTestCase  # noqa: E402


MODERN_BUTTONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              'resources', 'skins', 'Main', 'media', 'script.plex', 'buttons', 'player', 'modern')


class TransportIconsTest(KodiTestCase):
    def test_previous_is_next_mirrored(self):
        # the OSD's Previous/Next pair (and the music player's, music_player_buttons.xml.tpl) is one icon facing both
        # ways, so the two show at the same size and in the same style as the row's other icons
        with Image.open(os.path.join(MODERN_BUTTONS, 'next.png')) as nxt, \
                Image.open(os.path.join(MODERN_BUTTONS, 'previous.png')) as prev:
            self.assertEqual(prev.size, nxt.size)
            self.assertEqual(prev.convert('RGBA').tobytes(), ImageOps.mirror(nxt.convert('RGBA')).tobytes())


class OpenTest(KodiTestCase):
    def test_modern2027_opens_its_osd(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            self.assertIs(player.seekDialogClass(), seekdialog_modern2027.Modern2027SeekDialog)

    def test_pm4k_keeps_its_own(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            self.assertIs(player.seekDialogClass(), seekdialog.SeekDialog)


class LifetimeTest(KodiTestCase):
    def setUp(self):
        super(LifetimeTest, self).setUp()
        from plexnet import plexapp
        from lib import util
        from tests.base import ensure_plex_interface
        ensure_plex_interface()
        for obj, name, value in ((plexapp.util, 'APP', SignalsMixin()),
                                 (plexapp, 'ACCOUNT', SimpleNamespace(hasPlexPass=lambda: False)),
                                 (player, 'PLAYER', SignalsMixin()),
                                 (util, 'MONITOR', SignalsMixin()),
                                 (kodigui.xbmcgui.WindowXMLDialog, 'setProperty', lambda *a, **k: None)):
            patcher = mock.patch.object(obj, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def dialog(self, server):
        handler = SimpleNamespace(player=SimpleNamespace(video=SimpleNamespace(server=server)),
                                  playlist=None, useAlternateSeek=False)
        return seekdialog_modern2027.Modern2027SeekDialog.create(show=False, handler=handler)

    def test_hidden_it_keeps_hearing_the_server_closed_for_good_it_doesnt(self):
        server = SignalsMixin()
        dialog = self.dialog(server)
        dialog.doClose(delete=False)
        self.assertTrue(server.has_signal('np:timelineResponse', dialog.timelineResponseCallback))
        dialog.doClose(delete=True)
        self.assertFalse(server.has_signal('np:timelineResponse', dialog.timelineResponseCallback))
        self.assertFalse(server.has_signal('np:streamTerminated', dialog.streamTerminatedCallback))

    def test_a_closed_dialog_is_collected(self):
        server = SignalsMixin()
        dialog = self.dialog(server)
        ref = weakref.ref(dialog)
        dialog.doClose(delete=True)
        del dialog
        import gc
        gc.collect()
        self.assertIsNone(ref())


class Parent(object):
    """The OSD, as its Settings dialog sees it."""
    MODERN2027_OSD = True
    _playerDebugActive = _playerNativePPIActive = False

    def __init__(self):
        self.player = SimpleNamespace(handler=SimpleNamespace(sessionID='s', playlist=None))
        self.handler = self.player.handler

    def getProperty(self, key):
        return ''

    def repeatMode(self):
        return 'off'

    def canShuffle(self):
        return True

    def isShuffled(self):
        return False


def settingsRows(parent):
    win = playersettings.VideoSettingsDialog.__new__(playersettings.VideoSettingsDialog)
    win.video = mock.MagicMock()
    win.video.mediaChoice.media.bitrate.asInt.return_value = 8000
    win.viaOSD = True
    win.nonPlayback = False
    win.parent = parent
    win.modern2027Osd = bool(getattr(parent, 'MODERN2027_OSD', False))
    win.shuffleAsked = win.vs10Asked = None
    win.getAudioAndSubtitleInfo = lambda: ('English', 'Off')
    shown = []
    win.settingsList = mock.MagicMock()
    win.settingsList.reset = lambda: None
    win.settingsList.addItems = shown.extend
    win.fitList = lambda rows: None
    win.setFocusId = lambda cid: None
    with mock.patch.object(playersettings.VideoSettingsDialog, 'qualityOverride', None):
        win.showSettings(True)
    return [mli.dataSource for mli in shown]


class SettingsTest(KodiTestCase):
    def test_the_modern2027_osds_rows(self):
        rows = settingsRows(Parent())
        self.assertEqual(rows[:3], ['audio', 'subs', 'quality'])
        self.assertIn('repeat', rows)
        self.assertIn('shuffle', rows)
        self.assertIn('kodi', rows)
        self.assertNotIn('download_subs', rows)
        self.assertNotIn('kodi_video', rows)

    def test_pm4ks_osd_keeps_its_rows(self):
        parent = Parent()
        parent.MODERN2027_OSD = False
        rows = settingsRows(parent)
        self.assertIn('download_subs', rows)
        self.assertIn('kodi_video', rows)
        self.assertNotIn('repeat', rows)


class Stream(SimpleNamespace):
    def getTitle(self, translate=None):
        return self.title


class SubtitlesTest(KodiTestCase):
    def video(self, selected=None):
        streams = [Stream(title='English', id=1), Stream(title='German', id=2)]
        video = mock.MagicMock()
        video.subtitleStreams = streams
        video.selectedSubtitleStream.return_value = selected
        video.hasSubtitles = video.hasSubtitle = selected is not None
        return video, streams

    def options(self, *args, **kwargs):
        with mock.patch.object(playersettings.util, 'getSetting', return_value=''), \
                mock.patch.object(playersettings.plexnet.util, 'ACCOUNT', SimpleNamespace(subtitlesForced=1)), \
                mock.patch.object(playersettings.xbmc, 'getCondVisibility', return_value=False):
            return playersettings.subtitleOptions(*args, **kwargs)

    def test_the_modern2027_osds_picker(self):
        video, streams = self.video(selected=None)
        video.selectedSubtitleStream.side_effect = [None, streams[0]]
        video.hasSubtitles = video.hasSubtitle = True
        options, idx = self.options(video, True, object())
        labels = [label for _choice, label in options]
        self.assertEqual(labels[0], T(32481, 'Off'))
        self.assertIn(T(33703, 'Download subtitles'), labels)
        self.assertIn(T(32406, 'Subtitle Delay'), labels)
        self.assertEqual(idx, 0)

    def test_pm4ks_picker_unchanged(self):
        video, streams = self.video(selected=None)
        options, idx = self.options(video)
        self.assertEqual([label for _choice, label in options], ['None', 'English', 'German'])
        self.assertIsNone(idx)


class SeekPlaysOnTest(KodiTestCase):
    def handler(self, unpause):
        patcher = mock.patch.object(player.SeekPlayerHandler, 'isDirectPlay', False)
        patcher.start()
        self.addCleanup(patcher.stop)
        handler = player.SeekPlayerHandler.__new__(player.SeekPlayerHandler)
        handler.unPauseAfterSeek = unpause
        handler.player = SimpleNamespace(playState='paused', STATE_PAUSED='paused', pauseAfterPlaybackStarted=False,
                                         _playVideo=mock.Mock())
        return handler

    def test_a_pause_for_the_seek_plays_on(self):
        handler = self.handler(True)
        handler.seek(60000)
        self.assertFalse(handler.player.pauseAfterPlaybackStarted)
        self.assertFalse(handler.unPauseAfterSeek)

    def test_a_real_pause_stays(self):
        handler = self.handler(False)
        handler.seek(60000)
        self.assertTrue(handler.player.pauseAfterPlaybackStarted)

class QueueBackTest(KodiTestCase):
    def test_back_from_the_queue_closes_the_overlay_before_playback_can_stop(self):
        from lib.windows import seekdialog_modern2027
        from kodi_six import xbmcgui
        win = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
        win.getFocusId = lambda: win.QUEUE_LIST_ID
        win._focusArrived = None
        win._ignoreInput = False
        win.resetTimeout = mock.Mock()
        win.hideOSD = mock.Mock()
        win.stop = mock.Mock()
        with mock.patch.object(seekdialog_modern2027.kodigui, 'forwardSelectDialogAction', return_value=False):
            win.onAction(xbmcgui.ACTION_NAV_BACK)
        win.hideOSD.assert_called_once_with()
        win.stop.assert_not_called()
