"""
Play from beginning on Home opens the item with Play already chosen. The shortcut that picks the version must not ask
whether to resume when the picked file's runtime differs from the file with saved progress: that is a question the user
has answered, and dismissing it cancelled the Restart.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402
from lib import version_sources, version_state  # noqa: E402
from lib.windows import episodes, preplay, version_menu  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from .test_version_sources import film  # noqa: E402


class RestartShortcutTest(KodiTestCase):
    def setUp(self):
        super(RestartShortcutTest, self).setUp()
        manager = mock.Mock(_currentServerUUID='media', _currentUserID='viewer')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')
        self.original = self.movie('a', 900000, 20)
        self.other = self.movie('b', duration=7700000)
        version_state.remember(version_sources.sources(self.other)[0], True)

    def movie(self, key, offset=0, when=0, duration=7200000):
        node = film(key)
        node.attrib.update(duration=str(duration), viewOffset=str(offset), lastViewedAt=str(when))
        return video.Movie(node, server=self.server)

    def direct(self, **kw):
        with mock.patch.object(version_sources, 'copies', return_value=[self.other]), mock.patch.object(
            version_menu, 'showOptionsDialog', return_value=None
        ) as dialog:
            return version_menu.direct(self.original, **kw), dialog

    def test_resume_asks_when_the_runtimes_differ(self):
        choice, dialog = self.direct()
        self.assertIsNone(choice)
        dialog.assert_called_once()

    def test_restart_does_not_ask(self):
        choice, dialog = self.direct(restart=True)
        self.assertIs(choice, self.other)
        dialog.assert_not_called()


class RestartIntentTest(KodiTestCase):
    def test_the_screens_pass_play_from_beginning_to_the_shortcut(self):
        for window, attr in ((preplay.PrePlayWindow, 'video'), (episodes.EpisodesWindow, 'initialEpisode')):
            for start_over, expected in ((True, True), (None, False)):
                host = mock.MagicMock()
                host.startOver = start_over
                with mock.patch.object(version_menu, 'direct', return_value=None) as direct:
                    window.doAutoPlay(host)
                direct.assert_called_once_with(getattr(host, attr), restart=expected)
