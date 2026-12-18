"""
Window fixes from Plex Uno f940da0e that UM4K's PM4K windows needed too:
- the photo viewer's Home button goes Home; it only closed, back to the Photos section;
- post-play: opening an item from its rows closes the window, which clears its paginators, and the same key press
  then reached onAction() and raised on relatedPaginator.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402

from lib.windows import photos, videoplayer  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class PhotoHomeTest(KodiTestCase):
    def test_home_goes_home(self):
        win = photos.PhotoWindow.__new__(photos.PhotoWindow)
        win.exitCommand = None
        win.doClose = mock.Mock()
        with mock.patch.object(photos.windowutils, 'HOME', mock.Mock()):
            win.goHome()
        self.assertEqual(win.exitCommand, 'HOME')
        win.doClose.assert_called_once_with()


class PostPlayClosedTest(KodiTestCase):
    def test_a_key_after_the_window_closed_does_nothing(self):
        win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
        win.postPlayMode = True
        win._closing = True
        win.relatedPaginator = win.onDeckPaginator = None
        win.getFocusId = lambda: videoplayer.VideoPlayerWindow.RELATED_LIST_ID
        win.cancelTimer = win.resetPassoutProtection = lambda: None
        action = mock.Mock()
        action.__eq__ = lambda self, other: False
        action.getId = lambda: xbmcgui.ACTION_MOVE_LEFT
        with mock.patch.object(videoplayer.util, 'ERROR') as error, \
                mock.patch.object(videoplayer.kodigui.ControlledWindow, 'onAction'):
            win.onAction(action)
        error.assert_not_called()
