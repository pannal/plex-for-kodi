"""
The classic theme has no Resume and Restart buttons: Play's context menu is where a video with a resume point offers
"Play from beginning". With several versions that menu was the version menu, whose Play resumes at once under
"Assume resume", so the choice to start over was gone.
"""

from functools import partial
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmc, xbmcgui  # noqa: E402

from lib.util import T  # noqa: E402
from lib.windows import dropdown, episodes, preplay, version_menu, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class ClassicPlayMenuTest(KodiTestCase):
    def open_menu(self, window, host, pick=None):
        """Context-menu on Play: the labels the version menu offers, after picking entry pick (or none)."""
        host.showPlayChoices = partial(windowutils.SidebarMixin.showPlayChoices, host)
        host.backFromSidebar.return_value = False
        host.getProperty.return_value = '1'
        shown = []

        def menu(options, **kw):
            shown.extend(o['display'] for o in options)
            return {'key': pick} if pick is not None else None

        with mock.patch.object(dropdown, 'showDetailMenu', side_effect=menu), mock.patch.object(
            version_menu, 'valid', return_value=True
        ), mock.patch.object(xbmc, 'getCondVisibility', return_value=False):
            window.onAction(host, xbmcgui.ACTION_CONTEXT_MENU)
        return shown

    def movie_host(self, offset):
        host = mock.MagicMock()
        host.PLAY_BUTTON_ID = preplay.PrePlayWindow.PLAY_BUTTON_ID
        host.getFocusId.return_value = host.PLAY_BUTTON_ID
        host.hasResumeButtons = False
        host.video.viewOffset.asInt.return_value = offset
        return host

    def episode_host(self, offset):
        host = mock.MagicMock()
        host.PLAY_BUTTON_ID = episodes.EpisodesWindow.PLAY_BUTTON_ID
        host.getFocusId.return_value = host.PLAY_BUTTON_ID + 1000
        host.hasSeasonTabs = False
        host.debouncing = False
        host.initialized = True
        host.episodeListControl.getSelectedItem.return_value.dataSource.viewOffset.asInt.return_value = offset
        return host

    def test_a_movie_with_a_resume_point_offers_resume_and_restart(self):
        host = self.movie_host(600000)
        shown = self.open_menu(preplay.PrePlayWindow, host, pick=1)
        self.assertEqual(shown[:2], [T(32316, 'Resume'), T(32317, 'Play from beginning')])
        host.playVideo.assert_called_once_with(resume=False)

    def test_a_movie_without_one_keeps_play(self):
        shown = self.open_menu(preplay.PrePlayWindow, self.movie_host(0))
        self.assertEqual(shown[0], T(33020, 'Play'))

    def test_an_episode_with_a_resume_point_offers_resume_and_restart(self):
        host = self.episode_host(600000)
        shown = self.open_menu(episodes.EpisodesWindow, host, pick=1)
        self.assertEqual(shown[:2], [T(32316, 'Resume'), T(32317, 'Play from beginning')])
        host.playButtonClicked.assert_called_once_with(start_over=True)

    def test_an_episode_without_one_keeps_play(self):
        shown = self.open_menu(episodes.EpisodesWindow, self.episode_host(0))
        self.assertEqual(shown[0], T(33020, 'Play'))
