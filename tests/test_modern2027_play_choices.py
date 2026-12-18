from unittest import mock

from .base import KodiTestCase
from .test_modern2027_home import Act
from lib.windows import collection, dropdown, episodes, playlist, preplay, subitems, tracks
from kodi_six import xbmcgui


class PlayChoicesTest(KodiTestCase):
    def prepare(self, cls, button):
        win = cls.__new__(cls)
        win.getFocusId = lambda: button
        win.onClick = mock.Mock()
        win.sidebarList = []
        win.hasResumeButtons = win.hasSeasonTabs = win.initialized = win.currentItemLoaded = True
        win.debouncing = False
        win.isWatchedAction = lambda action: False
        win.episodeListControl = mock.Mock()
        win.episodeListControl.getSelectedItem.return_value.getProperty.side_effect = lambda prop: '1' if prop == 'media.multiple' else ''
        win.getProperty = lambda prop: '1' if prop == 'media.multiple' else ''
        win.settingsButtonClicked = mock.Mock()
        win.mediaButtonClicked = mock.Mock()
        return win

    def menu(self, win, select=None):
        def choose(rows, **kwargs):
            return next((row for row in rows if row['display'] == select), None)
        with mock.patch.object(dropdown, 'showDetailMenu', side_effect=choose) as menu:
            win.onAction(Act(xbmcgui.ACTION_CONTEXT_MENU))
        return [row['display'] for row in menu.call_args.args[0]]

    def test_movie_and_episode_play_offer_stream_settings_without_starting_playback(self):
        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow):
            with self.subTest(cls=cls):
                win = self.prepare(cls, cls.PLAY_BUTTON_ID)
                self.assertEqual(self.menu(win), ['Play', 'Choose Version', 'Media settings'])
                self.menu(win, 'Choose Version')
                win.mediaButtonClicked.assert_called_once_with()
                self.menu(win, 'Media settings')
                win.settingsButtonClicked.assert_called_once_with()
                win.onClick.assert_not_called()

    def test_holding_resume_or_restart_waits_for_an_explicit_choice(self):
        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow):
            for button in (cls.RESUME_BUTTON_ID, cls.RESTART_BUTTON_ID):
                with self.subTest(cls=cls, button=button):
                    win = self.prepare(cls, button)
                    self.assertEqual(self.menu(win)[:2], ['Resume', 'Play from beginning'])
                    win.onClick.assert_not_called()
                    self.menu(win, 'Play from beginning')
                    win.onClick.assert_called_once_with(cls.RESTART_BUTTON_ID)

    def test_group_play_buttons_offer_play_and_shuffle(self):
        for cls in (subitems.ShowWindow, subitems.ArtistWindow, tracks.AlbumWindow,
                    playlist.PlaylistWindow, collection.CollectionWindow):
            with self.subTest(cls=cls):
                win = self.prepare(cls, cls.PLAY_BUTTON_ID)
                self.assertEqual(self.menu(win), ['Play', 'Shuffle'])
                win.onClick.assert_not_called()
                self.menu(win, 'Shuffle')
                win.onClick.assert_called_once_with(cls.SHUFFLE_BUTTON_ID)

    def test_legacy_play_still_uses_the_resume_prompt(self):
        win = self.prepare(preplay.PrePlayWindow, preplay.PrePlayWindow.PLAY_BUTTON_ID)
        win.hasResumeButtons = False
        win.playVideo = mock.Mock()
        with mock.patch.object(dropdown, 'showDropdown') as menu:
            win.onAction(Act(xbmcgui.ACTION_CONTEXT_MENU))
        menu.assert_not_called()
        win.playVideo.assert_called_once_with(force_resume_menu=True)

    def test_choosing_the_second_file_updates_the_movie_or_episode(self):
        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow):
            with self.subTest(cls=cls):
                win = self.prepare(cls, cls.RESUME_BUTTON_ID)
                del win.mediaButtonClicked
                # files with a part each: a remembered choice is recorded per file (copies.chooseVersion())
                media = [mock.Mock(id='hd', parts=[mock.Mock()]), mock.Mock(id='uhd', parts=[mock.Mock()])]
                video = mock.Mock(media=media)
                video.mediaChoice.media = media[0]
                win.video = video
                win.episodeListControl.getSelectedItem.return_value.dataSource = video
                win.setInfo = win.setPostReloadItemInfo = mock.Mock()

                def choose(rows, **kwargs):
                    if kwargs.get('heading') == 'Choose Version':
                        self.assertTrue(rows[0]['indicator'])
                        self.assertFalse(rows[1]['indicator'])
                        return rows[1]
                    return next(row for row in rows if row['display'] == 'Choose Version')

                with mock.patch.object(dropdown, 'showDetailMenu', side_effect=choose), \
                        mock.patch('lib.version_state.remember') as recorded, \
                        mock.patch.object(preplay.pnUtil.INTERFACE, 'playbackManager') as remember:
                    # the manager keeps choices for its own server's items only (versions.manager_for())
                    remember._currentServerUUID = video.server.uuid
                    win.onAction(Act(xbmcgui.ACTION_CONTEXT_MENU))
                video.setMediaChoice.assert_called_once_with(media[1])
                remember.assert_called_once_with(video, key='media_version', value='uhd')
                self.assertIs(recorded.call_args.args[0].media, media[1])
                win.onClick.assert_not_called()
