"""
After deleting a film or an episode (pannal/plex-for-kodi PR #327 by Snuffpig), the screen often stayed on the deleted
item instead of going back:

- a screen closed by the code, not by Back, only flagged itself closed: its Kodi window stayed on the stack;
- the deleted item's cached answers stayed, so the episodes screen put it straight back, selected;
- deleting a show from its own screen rebuilt that screen instead of leaving it;
- Home updated the row of the item it came back from before it noticed it was gone.

Deleting now clears the item's cache; a screen the code closes after a delete is dismissed as Back dismisses it; the
episodes screen forgets the deleted episode and leaves once its season is empty; a show's screen leaves when the
show itself is deleted; Home doesn't update a deleted item's row.
"""

import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui

from lib.windows import busy, episodes, home, kodigui, preplay, subitems

from .base import KodiTestCase, ensure_plex_interface


class Back:
    def __init__(self, actionId):
        self.actionId = actionId

    def getId(self):
        return self.actionId

    def __eq__(self, other):
        return self.actionId == (other.getId() if isinstance(other, Back) else other)

    def __hash__(self):
        return hash(self.actionId)


class DismissTest(KodiTestCase):
    def window(self, cls=kodigui.ControlledWindow, optedIn=True):
        win = cls.__new__(cls)
        win.dismissOnClose = optedIn
        win.doClose = mock.Mock()
        return win

    def test_an_opted_in_window_is_dismissed_from_kodi(self):
        for optedIn, force, dismissed in ((True, False, True), (False, False, False), (False, True, True)):
            with self.subTest(optedIn=optedIn, force=force), \
                    mock.patch.object(xbmcgui.WindowXML, 'close', create=True) as close:
                win = self.window(optedIn=optedIn)
                win.dismiss(force=force)
                win.doClose.assert_called_once_with()
                self.assertEqual(close.called, dismissed)

    def test_back_dismisses_as_before(self):
        with mock.patch.object(xbmcgui.WindowXML, 'close', create=True) as close:
            win = self.window()
            win.onAction(Back(xbmcgui.ACTION_NAV_BACK))
        win.doClose.assert_called_once_with()
        close.assert_called_once_with(win)

    def test_back_after_opening_a_related_show_releases_its_native_window(self):
        for sidebar in (True, False):
            with self.subTest(sidebar=sidebar), \
                    mock.patch.object(kodigui, 'ManagedControlList'), \
                    mock.patch.object(xbmcgui.WindowXML, 'close', create=True) as close:
                win = mock.MagicMock(spec=subitems.ShowWindow)
                win.getControl = mock.Mock()
                win.setupSidebar.return_value = sidebar
                win.mediaItem = mock.Mock()
                win.backFromSidebar.return_value = False
                win.handleBack.return_value = False
                win.getFocusId.return_value = subitems.ShowWindow.PLAY_BUTTON_ID
                win.isWatchedAction.return_value = False
                win.dismiss.side_effect = lambda: kodigui.ControlledWindow.dismiss(win)
                subitems.ShowWindow.onFirstInit(win)
                subitems.ShowWindow.onAction(win, Back(xbmcgui.ACTION_NAV_BACK))
                win.doClose.assert_called_once_with()
                self.assertEqual(close.call_args_list, [mock.call(win)] if sidebar else [])


class MediaDeleteTest(KodiTestCase):
    def test_a_deleted_item_loses_its_cached_answers(self):
        ensure_plex_interface()
        from plexnet import plexrequest, video

        for ok in (True, False):
            with self.subTest(ok=ok), mock.patch.object(plexrequest, 'PlexRequest') as request:
                request.return_value.wasOK.return_value = ok
                item = video.Movie(ET.Element('Video', {'type': 'movie', 'ratingKey': '7',
                                                        'key': '/library/metadata/7'}),
                                   initpath='/library/metadata/7', server=mock.Mock())
                item.clearCache = mock.Mock()
                self.assertEqual(item.delete(), ok)
                self.assertEqual(item.clearCache.called, ok)


class PrePlayDeleteTest(KodiTestCase):
    def test_a_deleted_film_leaves_its_screen(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.MagicMock()
        win._delete = mock.Mock(return_value=True)
        win.dismiss = mock.Mock()
        win.doClose = mock.Mock()
        with mock.patch.object(preplay.optionsdialog, 'show', return_value=0):
            win.delete()
        win.dismiss.assert_called_once_with()


class Rows(list):
    def getSelectedItem(self):
        return self[0] if self else None

    def removeItem(self, pos):
        del self[pos]

    def size(self):
        return len(self)


def episode(key):
    item = mock.MagicMock(ratingKey=key, isWatched=False)
    item.viewOffset.asInt.return_value = 0
    item.delete.return_value = True
    item.server.allowsMediaDeletion = True
    return item


class EpisodesDeleteTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(busy.BusyWindow, 'create')  # _delete() shows the busy spinner
        patch.start()
        self.addCleanup(patch.stop)

    def window(self, keys=('e1', 'e2'), leafCount=2, reload=None):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.episodeListControl = Rows(mock.Mock(dataSource=episode(k), pos=mock.Mock(return_value=n),
                                                getProperty=mock.Mock(return_value=''))
                                      for n, k in enumerate(keys))
        win.season = mock.MagicMock(leafCount=str(leafCount), isWatched=False)
        win.season.leafCount = SimpleNamespace(asInt=lambda: leafCount, __int__=None)
        win.season.reload.side_effect = reload
        win.show_ = mock.MagicMock()
        win.dismiss = mock.Mock()
        win.doClose = mock.Mock()
        win.closing = False
        return win

    def test_the_last_episode_deleted_leaves_the_screen(self):
        win = self.window(keys=('e1',), leafCount=0)
        self.assertTrue(win._delete())
        win.dismiss.assert_called_once_with()

    def test_a_season_that_is_gone_or_empty_leaves_the_screen(self):
        for reload, leafCount in ((Exception('404'), 1), (None, 0)):
            with self.subTest(reload=reload, leafCount=leafCount):
                win = self.window(leafCount=leafCount, reload=reload)
                self.assertTrue(win._delete())
                win.dismiss.assert_called_once_with()

    def test_episodes_left_keep_the_screen(self):
        win = self.window(leafCount=1)
        self.assertTrue(win._delete())
        win.dismiss.assert_not_called()

    def chosen(self, win, deleted):
        win.delete = mock.Mock(return_value=deleted)
        win.fillEpisodes = mock.Mock()
        deletedEpisode = win.episodeListControl[0].dataSource
        win.episode = deletedEpisode
        win.episodesPaginator = mock.Mock(_currentEpisode=deletedEpisode, versionRows=None)  # the server's own season
        win.season.leafCount = '1'
        with mock.patch.object(episodes.dropdown, 'showDropdown', return_value={'key': 'delete'}), \
                mock.patch.object(episodes.watchtogether, 'offers', return_value=False), \
                mock.patch.object(episodes.plexapp, 'ACCOUNT', mock.Mock(isAdmin=True)):
            win.optionsButtonClicked()
        return win

    def test_after_a_delete_it_forgets_the_episode_and_refills(self):
        win = self.chosen(self.window(), deleted=True)
        self.assertIsNone(win.episode)
        win.episodesPaginator.setEpisode.assert_called_once_with(None)
        self.assertEqual(win.episodesPaginator.leafCount, 1)
        win.fillEpisodes.assert_called_once_with()

    def test_no_delete_or_a_closing_screen_refills_nothing(self):
        win = self.chosen(self.window(), deleted=None)
        win.fillEpisodes.assert_not_called()
        closing = self.window()
        closing.closing = True
        self.chosen(closing, deleted=True).fillEpisodes.assert_not_called()


class ShowDeleteTest(KodiTestCase):
    def window(self):
        win = subitems.ShowWindow.__new__(subitems.ShowWindow)
        win.mediaItem = mock.MagicMock()
        win.delete = mock.Mock(return_value=True)
        win.dismiss = mock.Mock()
        win.setup = mock.Mock()
        win.setBoolProperty = mock.Mock()
        win.setFocusId = mock.Mock()
        return win

    def choose(self, win, item):
        with mock.patch.object(subitems.dropdown, 'showDropdown', return_value={'key': 'delete'}), \
                mock.patch.object(subitems.plexapp, 'ACCOUNT', mock.Mock(isAdmin=True)), \
                mock.patch.object(subitems.util.MONITOR, 'watchStatusChanged'):
            win.optionsButtonClicked(from_item=item is not win.mediaItem and item)

    def test_deleting_the_show_leaves_its_screen(self):
        win = self.window()
        win.subItemListControl = mock.Mock(getSelectedItem=mock.Mock(return_value=None))
        self.choose(win, win.mediaItem)
        win.dismiss.assert_called_once_with(force=True)
        win.setup.assert_not_called()


class HomeDeletedRowTest(KodiTestCase):
    def test_a_deleted_items_row_is_not_updated(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        item = mock.MagicMock(deleted=True, is_watchlist=False, in_progress=False, TYPE='movie')
        item.exists.return_value = False
        mli = mock.MagicMock(dataSource=item)
        mli.getProperty.return_value = ''
        control = mock.Mock(getSelectedItem=mock.Mock(return_value=mli))
        win.hubControls = [control]
        win._restarting = False
        win.updateListItem = mock.Mock()
        win.processCommand = mock.Mock()  # what the closed item's screen asked Home to do next
        with mock.patch.object(home.opener, 'open', return_value=None), \
                mock.patch.object(home.util, 'getSetting', return_value=False):
            win.hubItemClicked(400)
        win.updateListItem.assert_not_called()
