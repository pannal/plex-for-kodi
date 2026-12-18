"""
The Modern (2027) theme's backdrop dim while focus is down in a screen's rows (row.focused, includes/default_background.xml.tpl):
on once focus enters the rows (400-499), off back up at the buttons; written only when it changes.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import preplay, subitems  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class RowDimTest(KodiTestCase):
    def window(self, cls):
        win = cls.__new__(cls)
        win.writes = []
        win.setProperty = lambda key, value: win.writes.append((key, value))
        win.trackSidebarFocus = mock.Mock()
        win.relatedListControl = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        return win

    def dims(self, win, *controls):
        with mock.patch.object(preplay.xbmc, 'getCondVisibility', return_value=False), \
                mock.patch.object(subitems.xbmc, 'getCondVisibility', return_value=False):
            for cid in controls:
                win.onFocus(cid)
        return [value for key, value in win.writes if key == 'row.focused']

    def test_pre_play(self):
        self.assertEqual(self.dims(self.window(preplay.PrePlayWindow), 302, 401, 402, 301), ['1', ''])

    def test_the_artist_screen(self):
        win = self.window(subitems.ArtistWindow)
        self.assertEqual(self.dims(win, 301, 400, 401, 302), ['1', ''])
