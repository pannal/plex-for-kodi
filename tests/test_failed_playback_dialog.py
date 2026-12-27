"""After a failed playback, Kodi's own "Playback failed" box stays until the viewer closes it.

The player window waits for it however long that takes. Closed under it, Kodi refuses to show the window Play was
pressed on again ("Activate of window ... refused because there are active modal dialogs") and leaves Home on top
of it (the rig, 2026-12-16: Search > pre-play > Play on a copy whose file was gone).
"""

import itertools
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import videoplayer  # noqa: E402
from .base import KodiTestCase  # noqa: E402


class FailedPlaybackDialogTest(KodiTestCase):
    def play(self, dialogs):
        window = mock.Mock(playbackFailed=True, exitCommand=None)
        waits = []
        with (
            mock.patch.object(videoplayer.VideoPlayerWindow, 'open', return_value=window),
            mock.patch.object(videoplayer.xbmcgui, 'getCurrentWindowDialogId', side_effect=lambda: next(dialogs)),
            mock.patch.object(videoplayer.util.MONITOR, 'waitFor', side_effect=lambda *a: waits.append(a) or False),
            mock.patch.object(videoplayer.player, 'PLAYER'),
        ):
            videoplayer.play(video=mock.Mock())
        return waits

    def test_the_window_waits_for_kodis_failure_dialog_however_long_it_stays(self):
        ten_seconds = int(videoplayer.util.MONITOR.waitAmount(10))
        dialogs = iter([12002] * (ten_seconds * 5) + [0] * 5)
        self.play(dialogs)
        # every check that still saw the dialog open came before play() returned
        self.assertEqual(next(dialogs), 0)

    def test_an_add_on_dialog_still_gets_ten_seconds(self):
        ten_seconds = int(videoplayer.util.MONITOR.waitAmount(10))
        waits = self.play(itertools.repeat(13050))
        self.assertLessEqual(len(waits), ten_seconds + 2)
