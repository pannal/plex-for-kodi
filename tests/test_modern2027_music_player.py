"""
The music player and play queue in the Modern (2027) theme: the cover (cover.url, the playing track's, set on each track start
and never cleared, so a skip doesn't flash the stand-in through) and the queue's rows (track.title, track.artist as
"Artist \u2022 Album", thumb.fallback).
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402
from lib import util  # noqa: E402
from lib.windows import currentplaylist  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Thumb(str):
    def asTranscodedImageURL(self, w, h, **kw):
        return '{0}@{1}x{2}'.format(self, w, h)


class PlayerWindowTest(KodiTestCase):
    def window(self):
        win = currentplaylist.CurrentPlaylistWindow.__new__(currentplaylist.CurrentPlaylistWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.setDuration = mock.Mock()
        return win

    def test_the_cover(self):
        win = self.window()
        win._setPanelCorners = mock.Mock()
        win.updateFromTrack(SimpleNamespace(defaultThumb=Thumb('/t'), get=lambda key: None))
        self.assertEqual(win.props['cover.url'], '/t@640x640')
        win.updateFromTrack(SimpleNamespace(defaultThumb=Thumb(''), get=lambda key: None))
        self.assertEqual(win.props['cover.url'], 'script.plex/thumb_fallbacks/music.png')

    def test_the_colour_panel_from_the_track(self):
        win = self.window()
        win._setPanelCorners = mock.Mock()
        track = SimpleNamespace(defaultThumb=Thumb('/t'), ultraBlurColors={'topLeft': '102030'},
                                get=lambda key: {'parentRatingKey': '8'}.get(key))
        win.updateFromTrack(track)
        win._setPanelCorners.assert_called_once_with(util.backgroundPanelCorners({'topLeft': '102030'}, seed='8'))

    def test_no_track_keeps_the_cover(self):
        win = self.window()
        win.props['cover.url'] = '/t@640x640'
        with mock.patch.object(player.PLAYER, 'currentTrack', return_value=None):
            win.updateFromTrack()
        self.assertEqual(win.props['cover.url'], '/t@640x640')

    def test_a_track_starting_or_changing(self):
        for callback in ('onAudioStarted', 'onAudioChanged'):
            win = self.window()
            playing = SimpleNamespace(defaultThumb=Thumb('/n'), get=lambda key: None)
            win._setPanelCorners = mock.Mock()
            with mock.patch.object(player.PLAYER, 'currentTrack', return_value=playing):
                getattr(win, callback)()
            self.assertEqual(win.props['cover.url'], '/n@640x640', callback)

    def test_a_queue_row(self):
        win = self.window()
        mli = win.createListItem({'title': 'Song', 'artist': ['Band'], 'album': 'Record', 'thumbnail': '',
                                  'duration': 61, 'comment': 'PLEX-5:x', 'playcount': 1, 'track': 1, 'file': 'f'}, 1)
        self.assertEqual(mli.getProperty('track.title'), 'Song')
        self.assertEqual(mli.getProperty('track.artist'), u'Band \u2022 Record')
        self.assertEqual(mli.getLabel2(), 'Band / Record')
        self.assertEqual(mli.getProperty('thumb.fallback'), 'script.plex/thumb_fallbacks/music.png')
