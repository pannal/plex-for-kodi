"""
Back always closes the show screen, even while it is still loading.

EpisodesWindow.onAction() waits up to 4 s for the screen to finish loading on the
first action and drops every action that arrives while it waits ("debouncing"). A Back
pressed in that window was lost: the screen stayed open and the user had to press
Back again (seen on the test box after a cold start and intermittently after).
"""

from unittest.mock import Mock, patch

from kodienv import ENV

ENV.abort_requested = True
import xbmcgui

from lib import util
from lib.windows import episodes

from .base import KodiTestCase, ensure_plex_interface

ensure_plex_interface()


class EpisodesBackTest(KodiTestCase):
    def window(self, initialized=False, loaded=False, debouncing=False):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.debouncing = debouncing
        win.initialized = initialized
        win.currentItemLoaded = loaded
        win.lastFocusID = None
        win.getFocusId = Mock(return_value=301)
        win.doClose = Mock()
        return win

    def test_back_while_another_action_waits_closes(self):
        win = self.window(debouncing=True)
        win.onAction(xbmcgui.ACTION_NAV_BACK)
        win.doClose.assert_called_once_with()

    def test_back_before_loading_finished_closes_without_waiting(self):
        win = self.window()
        with patch.object(util.MONITOR, "waitFor") as wait_for:
            win.onAction(xbmcgui.ACTION_PREVIOUS_MENU)
        win.doClose.assert_called_once_with()
        wait_for.assert_not_called()
