"""A Watchlist card of several editions asks which one to open before the title page does."""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib import version_groups
from lib.windows import library
from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film


class WatchlistEditionOpenTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        manager = mock.Mock(_currentUserID='viewer', _currentServerUUID='media')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')

    def movie(self, key, edition):
        return video.Movie(film(key, edition=edition), server=self.server)

    def window(self, data_source):
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.section = SimpleNamespace(TYPE='movies_shows')
        mli = mock.Mock(dataSource=data_source)
        win.showPanelControl = mock.Mock()
        win.showPanelControl.getSelectedItem.return_value = mli
        win._listGeneration = 0
        win._closeSignalled = False
        win.subOptionCache = {}
        win.processCommand = mock.Mock()
        win.updateUnwatchedAndProgress = mock.Mock()
        return win

    def test_clicking_a_card_of_different_editions_asks_which_to_open(self):
        original, extended = self.movie('1', 'Original'), self.movie('2', 'Extended')
        card = version_groups.group([original, extended], 'watchlist')[0]
        win = self.window(card)
        with mock.patch('lib.windows.dialog.showOptionsDialog', return_value='Extended') as ask, mock.patch.object(
            library.opener, 'handleOpen'
        ) as opened:
            win.showPanelClicked()
        ask.assert_called_once()
        self.assertIs(opened.call_args.kwargs['video'], extended)

    def test_cancelling_the_edition_prompt_opens_nothing(self):
        card = version_groups.group([self.movie('1', 'Original'), self.movie('2', 'Extended')], 'watchlist')[0]
        win = self.window(card)
        with mock.patch('lib.windows.dialog.showOptionsDialog', return_value=None), mock.patch.object(
            library.opener, 'handleOpen'
        ) as opened:
            win.showPanelClicked()
        opened.assert_not_called()

    def test_an_ordinary_watchlist_item_opens_as_before(self):
        item = self.movie('1', '')
        win = self.window(item)
        with mock.patch.object(library.opener, 'handleOpen') as opened:
            win.showPanelClicked()
        self.assertIs(opened.call_args.kwargs['video'], item)
