"""
A Discover film or show with the Watchlist off has no button in its row: its availability button comes from the
Watchlist's check, which doesn't run. Focus was left on the hidden Play, its label on its own cut off by the sidebar.
Under the Modern (2027) theme it opens on the summary now, or a show's seasons when it has none. Ported from Plex Uno 6a7f5b16 (its template part
was already in the Modern (2027) theme).
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import preplay, subitems, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def screen(cls, from_watchlist=True, wl_enabled=False, summary='A story.'):
    win = cls.__new__(cls)
    win.fromWatchlist = from_watchlist
    win.wl_enabled = wl_enabled
    win.getProperty = lambda key: summary if key == 'summary' else ''
    win.setFocusId = mock.Mock()
    return win


class FocusTest(KodiTestCase):
    def focused(self, win, modern2027=True):
        with mock.patch.object(windowutils.kodigui, 'waitForVisibility'), \
                mock.patch.object(windowutils.kodigui, 'themeShipsTemplates', return_value=modern2027):
            done = win.focusWithoutWatchlist(fallback=400)
        return done, win.setFocusId.call_args

    def test_the_summary(self):
        done, call = self.focused(screen(preplay.PrePlayWindow))
        self.assertTrue(done)
        self.assertEqual(call[0][0], windowutils.SUMMARY_BUTTON_ID)

    def test_a_show_without_summary_its_seasons(self):
        done, call = self.focused(screen(subitems.ShowWindow, summary=''))
        self.assertEqual(call[0][0], 400)

    def test_pm4ks_themes_keep_their_row(self):
        done, call = self.focused(screen(preplay.PrePlayWindow), modern2027=False)
        self.assertFalse(done)

    def test_with_the_watchlist_on_or_a_servers_item_nothing(self):
        for win in (screen(preplay.PrePlayWindow, wl_enabled=True), screen(preplay.PrePlayWindow, from_watchlist=False)):
            done, call = self.focused(win)
            self.assertFalse(done)
            self.assertIsNone(call)
