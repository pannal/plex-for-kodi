"""
Skins can tell the playback OSD apart from a lone skip button (pannal/plex-for-kodi PR #315 by Snuffpig, fixes #302).
`script.plex.osd_active` is set both while the OSD is open and while a standalone Skip Intro/Credits button shows (so
CoreELEC drops Dolby Vision L5 letterboxing around it); skins that showed codec badges off it flashed them at every
skip button. `script.plex.show_osd` now follows the OSD alone. Both clear when the player's dialog closes, the
PM4K theme's included.
"""

import json
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet.signalsmixin import SignalsMixin

from lib import player, util
from lib.windows import kodigui, seekdialog, seekdialog_modern2027

from .base import KodiTestCase
from .test_osd import BUTTON_LABEL, PICTURE_LABEL, button
from .test_seekdialog_markers import RecordingDialog


def flags():
    return util.getGlobalProperty('show_osd'), util.getGlobalProperty('osd_active')


class PM4KDialogTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        # no geometry for the skip button's picture: the lone button keeps osd_active set
        ENV.infolabels[PICTURE_LABEL] = ''
        ENV.infolabels[BUTTON_LABEL] = json.dumps(button())
        self.d = RecordingDialog()
        self.d.player.position = 1493
        self.d.tick()
        self.assertTrue(self.d.getProperty('show.markerSkip'))

    def test_a_lone_skip_button_is_not_the_osd(self):
        self.assertEqual(flags(), ('', '1'))

    def test_show_osd_follows_the_osd_alone(self):
        with mock.patch.object(self.d, 'osdVisible', lambda: bool(self.d.getProperty('show.OSD'))):
            self.d.showOSD(focusButton=False)
            self.assertEqual(flags(), ('1', '1'))
            self.d.hideOSD()
            self.assertEqual(flags(), ('', '1'))

    def test_closing_clears_both(self):
        self.d.showOSD(focusButton=False)
        self.assertEqual(flags(), ('1', '1'))
        self.d.hideOSD(closing=True)
        self.assertEqual(flags(), ('', ''))

    def test_its_close_clears_both(self):
        self.d.showOSD(focusButton=False)
        self.assertEqual(flags(), ('1', '1'))
        with mock.patch.object(self.d, 'killTimeKeeper'), \
                mock.patch.object(seekdialog.kodigui.BaseDialog, 'doClose'):  # a dialog Kodi never opened
            seekdialog.SeekDialog.doClose(self.d)
        self.assertEqual(flags(), ('', ''))


class Modern2027DialogTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        from plexnet import plexapp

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
        handler = SimpleNamespace(player=SimpleNamespace(video=SimpleNamespace(server=SignalsMixin())),
                                  playlist=None, useAlternateSeek=False)
        self.d = seekdialog_modern2027.Modern2027SeekDialog.create(show=False, handler=handler)
        util.setGlobalProperty('show_osd', '1')
        util.setGlobalProperty('osd_active', '1')

    def test_closing_clears_both(self):
        self.d.hideOSD(closing=True)
        self.assertEqual(flags(), ('', ''))

    def test_its_close_clears_both(self):
        self.d.doClose(delete=True)
        self.assertEqual(flags(), ('', ''))
