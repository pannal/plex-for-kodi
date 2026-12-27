"""
The OSD hide-delay (pannal/plex-for-kodi PR #323 by Snuffpig, upstream #280): it was greyed out whenever Auto seek
was off (a dependency that belonged to the auto-seek delay under it) and couldn't go below a second. It stands on its
own now, and 0 keeps the OSD up until it's dismissed - in PM4K's player and the Modern (2027) theme's.
"""

import os
import time
import xml.etree.ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import seekdialog, seekdialog_modern2027

from . import REPO_ROOT
from .base import KodiTestCase
from .test_seekdialog_markers import RecordingDialog


class Modern2027RecordingDialog(seekdialog_modern2027.Modern2027SeekDialog, RecordingDialog):
    def __init__(self):
        RecordingDialog.__init__(self)
        self._delayedSeekTimeout = None
        self._scan = None
        self._seekPaused = False
        self._seekPausedAt = None
        self.resumeSeekBehindPause = False
        self.timeKeeper = None
        for name in ('syncRows', 'startPreviews', 'syncTimeKeeper', 'updateCurrent'):
            setattr(self, name, mock.Mock())
        self.displayMarkers = mock.Mock(return_value=False)


class OsdHideDelayTest(KodiTestCase):
    def test_the_setting_stands_on_its_own_and_goes_down_to_0(self):
        root = ET.parse(os.path.join(REPO_ROOT, 'resources', 'settings.xml')).getroot()
        setting = root.find(".//setting[@id='osd_hide_delay']")
        self.assertEqual(setting.findtext('constraints/minimum'), '0')
        self.assertIsNone(setting.find('dependencies'))

    def test_0_sets_no_hide_time(self):
        d = seekdialog.SeekDialog.__new__(seekdialog.SeekDialog)
        for delay, fast, wait in ((0, False, None), (0, True, 0.5), (4, False, 4), (4, True, 0.5)):
            with self.subTest(delay=delay, fast=fast):
                d._hideDelay = delay
                before = time.time()
                d.resetTimeout(fast=fast)
                if wait is None:
                    self.assertIsNone(d.timeout)
                else:
                    self.assertAlmostEqual(d.timeout - before, wait, delta=0.2)

    def test_with_no_hide_time_the_osd_stays_up(self):
        for cls in (RecordingDialog, Modern2027RecordingDialog):
            for timeout, closes in ((None, False), (time.time() - 1, True)):
                with self.subTest(cls=cls.__name__, timeout=timeout), \
                        mock.patch.object(seekdialog.xbmc, 'executebuiltin') as builtin, \
                        mock.patch.object(seekdialog_modern2027.xbmc, 'executebuiltin', builtin):
                    d = cls()
                    d.osd = True
                    d.timeout = timeout
                    d.hideOSD = mock.Mock()
                    d.tick()
                    closed = mock.call('Dialog.Close(videoosd,true)') in builtin.call_args_list
                    self.assertEqual(closed, closes)
