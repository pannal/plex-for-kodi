"""
A video playlist resumes where its items were left (pannal/plex-for-kodi PR #321 by Snuffpig, upstream #304).

Back from playing an item, its progress is refreshed from the server, skipping the request cache; clicking it again
before that refresh has run refreshes it there and then. Either way it then offers (or, with assume_resume, does) a
resume. The playlist's own Play button resumes its first item too. Backing out of the resume menu leaves what was
playing, and the playlist's loading, alone.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import playlist

from .base import KodiTestCase

LEFT_AT = 181757


class Value(str):
    def asInt(self):
        return int(self or 0)


class Entry:
    """A playlist row: its video starts with a cached, older resume point (none); the server's is LEFT_AT."""
    def __init__(self, key, position, viewOffset='0'):
        self._position = position
        self.dataSource = SimpleNamespace(type='movie', ratingKey=key, key='/library/metadata/' + key,
                                          viewOffset=Value(viewOffset), clearCache=mock.Mock())
        self.dataSource.reload = mock.Mock(side_effect=self._fresh)

    def _fresh(self, **kwargs):
        if kwargs.get('skip_cache'):
            self.dataSource.viewOffset = Value(str(LEFT_AT))

    def pos(self):
        return self._position


class Rows(list):
    selected = 0

    def getSelectedItem(self):
        return self[self.selected]

    def getListItem(self, position):
        return self[position]

    def size(self):
        return len(self)


class Thread:
    """threading.Thread that only runs when the test says so: the refresh losing the race to the click's cleanup."""
    started: list = []  # noqa: RUF012 - every fake thread started, read by the test

    def __init__(self, target, args=()):
        self.target, self.args = target, args

    def start(self):
        Thread.started.append(self)


class PlaylistResumeTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        Thread.started = []
        self.assume = False
        self.choice = None
        self.played = []
        patches = [
            mock.patch.object(playlist.threading, 'Thread', Thread),
            mock.patch.object(playlist.player, 'PLAYER'),
            mock.patch.object(playlist.videoplayer, 'play', side_effect=self.play),
            mock.patch.object(playlist.dropdown, 'showDropdown', side_effect=self.dropdown),
            mock.patch.object(playlist.util, 'getSetting',
                              side_effect=lambda key, default=None: self.assume if key == 'assume_resume' else default),
            mock.patch.object(playlist.util.addonSettings, 'playlistVisitMedia', False),
            mock.patch.object(playlist.util.addonSettings, 'playlistMaxSize', 500),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.offered = None

    def play(self, play_queue=None, resume=None):
        self.played.append((self.window.playlist.setCurrent.call_args[0][0], resume))
        # what the player reports while the item plays (onVideoProgress())
        self.window.onVideoProgress(data=(None, None, 'm1', {'state': 'stopped'}))

    def dropdown(self, options, **kwargs):
        self.offered = [option['key'] for option in options]
        return next((option for option in options if option['key'] == self.choice), None)

    def screen(self, first='0'):
        win = playlist.PlaylistWindow.__new__(playlist.PlaylistWindow)
        win.playlist = mock.Mock(playlistType='video', leafCount=Value('2'))
        win.playlistListControl = Rows([Entry('m1', 0, first), Entry('m2', 1)])
        win.tasks = mock.Mock()
        win.isPlaying = False
        win.isOpen = True
        win.video_progress = {}
        win.updateListItem = mock.Mock()
        self.window = win
        return win

    def test_back_from_playing_an_item_its_progress_is_refreshed_skipping_the_cache(self):
        win = self.screen()
        win.playlistListClicked(resume=False, play=True)
        for thread in Thread.started:  # the refresh runs after the click has cleaned up
            thread.target(*thread.args)
        played = win.playlistListControl[0].dataSource
        played.reload.assert_called_with(skip_cache=True)
        self.assertEqual(played.viewOffset.asInt(), LEFT_AT)
        win.updateListItem.assert_called_with(0, played)

    def test_clicked_again_before_that_refresh_it_offers_to_resume(self):
        win = self.screen()
        win.video_progress = {'m1': {'state': 'stopped'}}  # played; the refresh hasn't run yet
        win.playlistListClicked()
        self.assertIn('resume', self.offered)
        self.assertEqual(self.played, [])
        # backing out of the menu: what was playing, and the playlist's loading, are left alone
        playlist.player.PLAYER.stop.assert_not_called()
        win.tasks.cancel.assert_not_called()

    def test_resume_chosen_resumes_it(self):
        win = self.screen()
        win.video_progress = {'m1': {'state': 'stopped'}}
        self.choice = 'resume'
        win.playlistListClicked()
        self.assertEqual(self.played, [(0, True)])

    def test_the_play_button_resumes_the_first_item(self):
        win = self.screen(first=str(LEFT_AT))
        win.playlistListClicked(no_item=True)
        self.assertIn('resume', self.offered)
        self.assertEqual(self.played, [])

        self.assume = True
        win.playlistListClicked(no_item=True)
        self.assertEqual(self.played, [(0, True)])

    def test_shuffle_or_an_unstarted_first_item_just_plays(self):
        win = self.screen()
        win.playlistListClicked(no_item=True)
        win.playlistListClicked(no_item=True, shuffle=True)
        self.assertIsNone(self.offered)
        self.assertEqual(self.played, [(0, None), (0, None)])
