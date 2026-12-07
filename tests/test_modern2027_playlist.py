"""
The playlist screen in the Modern (2027) theme: its hero (cover with the playlist type's stand-in, the count and runtime line,
"Smart playlist", the summary) and its rows' art by shape - a square for a track, a film's poster, 16:9 for the rest -
with playlist.mixed once a video playlist has shown both a poster and 16:9 art, so its rows' text lines up.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import busy  # noqa: E402
from lib.windows import kodigui  # noqa: E402
from lib.windows import playlist  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Art(str):
    def asTranscodedImageURL(self, w, h, **kw):
        return '{0}@{1}x{2}'.format(self, w, h)


class Value(str):
    def asBool(self):
        return self == '1'

    def asInt(self):
        return int(self or 0)


class Item(object):
    def __init__(self, **values):
        self.__dict__.update(values)
        self.label = self.label2 = self.thumb = None
        self.props = {}
        self.dataSource = None

    def setLabel(self, label):
        self.label = label

    def setLabel2(self, label):
        self.label2 = label

    def setThumbnailImage(self, thumb):
        self.thumb = thumb

    def setProperty(self, key, value):
        self.props[key] = value


class Video(SimpleNamespace):
    def get(self, key, default=None):
        return getattr(self, key, default)


def video(kind, key):
    return Video(type=kind, ratingKey=key, title=kind, defaultTitle=kind, year='2001', parentIndex='1',
                 index='2', grandparentTitle='Show', thumb=Art('/thumb/' + key), art=Art('/art/' + key),
                 duration=Value('60000'), isWatched=False, isFullyWatched=False, isPlayed=False,
                 viewOffset=Value('0'))


class PlaylistTest(KodiTestCase):
    def window(self, **values):
        win = playlist.PlaylistWindow.__new__(playlist.PlaylistWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.seenPoster = win.seenWide = False
        data = dict(composite=Art('/composite'), smart=Value('0'), playlistType='video', title='Mine',
                    duration=Value('5580000'), leafCount=Value('2'), summary='')
        data.update(values)
        win.playlist = mock.MagicMock(**{k: v for k, v in data.items() if k != 'summary'})
        win.playlist.get = lambda key, default=None: data.get(key, getattr(win.playlist, key, default))
        return win

    def test_its_hero(self):
        win = self.window(smart=Value('1'), summary='A list.')
        win.setProperties()
        self.assertEqual(win.props['playlist.thumb'], '/composite@%dx%d' % playlist.PlaylistWindow.ALBUM_THUMB_DIM)
        self.assertEqual(win.props['playlist.thumb.fallback'], 'script.plex/thumb_fallbacks/movie16x9.png')
        self.assertEqual(win.props['playlist.meta'], util.T(35159, 'Smart playlist'))
        self.assertEqual(win.props['summary'], 'A list.')
        self.assertEqual(win.props['playlist.mixed'], '')

    def test_the_colour_panel_alone(self):
        win = self.window()
        win.started = True
        win.getControl = lambda cid: mock.Mock()
        win.playlist.ratingKey = '9'
        win.playlist.ultraBlurColors = None
        win._setPanelCorners = mock.Mock()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            win.setProperties()
        win._setPanelCorners.assert_called_once_with(util.backgroundPanelCorners(None, seed='9'))
        self.assertEqual(win.props['background'], '')

    def test_a_music_playlist_without_a_cover(self):
        win = self.window(composite=Art(''), playlistType='audio')
        win.setProperties()
        self.assertEqual(win.props['playlist.thumb.fallback'], 'script.plex/thumb_fallbacks/music.png')
        self.assertTrue(win.props['playlist.thumb'].endswith('thumb_fallbacks/music.png'))
        self.assertNotEqual(win.props['playlist.thumb'], 'script.plex/thumb_fallbacks/music.png')
        self.assertEqual(win.props['playlist.meta'], '')

    def test_its_count_and_runtime(self):
        win = self.window(playlistType='audio')
        win.playlist.items.return_value = [1, 2]
        win.playlist.__len__.return_value = 2
        # a page as listItems() gives it: each item knows its container, which has the playlist's total
        win.playlist.extend.return_value = [mock.Mock(**{'container.totalSize.asInt.return_value': 2}) for _ in 'ab']
        win.playlistListControl = mock.Mock()
        win.updateListItem = lambda idx, pi, mli=None: mli
        win.trigger = mock.Mock()
        with mock.patch.object(busy.BusyWindow, 'create'):
            win.fillPlaylist()
        self.assertEqual(win.props['playlist.subtitle'], util.playlistSubtitle('audio', 2, 5580000))

    def test_rows_by_art_shape(self):
        win = self.window()
        film, episode = Item(), Item()
        win.updateListItem(0, video('movie', '7'), film)
        self.assertEqual(film.props['poster'], '/thumb/7@%dx%d' % playlist.PlaylistWindow.LI_POSTER_THUMB_DIM)
        self.assertEqual(film.props['thumb.fallback'], 'script.plex/thumb_fallbacks/movie.png')
        self.assertNotIn('playlist.mixed', win.props)
        win.updateListItem(1, video('episode', '8'), episode)
        self.assertNotIn('poster', episode.props)
        self.assertEqual(episode.props['thumb.fallback'], 'script.plex/thumb_fallbacks/movie16x9.png')
        self.assertEqual(win.props['playlist.mixed'], '1')

    def test_films_alone_are_not_mixed(self):
        win = self.window()
        for key in ('7', '9'):
            win.updateListItem(0, video('movie', key), Item())
        self.assertNotIn('playlist.mixed', win.props)
