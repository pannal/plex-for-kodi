"""
The Modern (2027) theme's library views from Plex Uno: an Other Videos section's grid in 16:9 tiles, three to a row, its only
view (library.Ar16x9Window), and a music section's list view in the Artist screen's track rows
(library.TrackListWindow). PM4K's themes keep PM4K's views.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui, library, opener  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def section(kind='movie', agent='tv.plex.agents.movie'):
    return SimpleNamespace(TYPE=kind, type=kind, get=lambda key, default=None: agent if key == 'agent' else default)


class ViewsTest(KodiTestCase):
    def views(self, sec, modern2027=True):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=modern2027):
            return library.viewsFor(sec)

    def test_other_videos_have_the_16x9_grid_alone(self):
        self.assertIs(self.views(section(agent='tv.plex.agents.none')), library.VIEWS_AR16X9)
        self.assertEqual(library.VIEWS_AR16X9['all'], (library.Ar16x9Window,))

    def test_music_has_the_track_list(self):
        self.assertIs(self.views(section('artist')), library.VIEWS_SQUARE_MUSIC)
        self.assertIs(library.VIEWS_SQUARE_MUSIC['list'], library.TrackListWindow)

    def test_modern_cycles_each_distinct_movie_layout_and_reads_old_preferences(self):
        views = self.views(section('movie'))
        self.assertEqual(views['all'], (library.PostersWindow, library.PostersSmallWindow, library.ListView16x9Window))
        for key in ('panel2', 'panel3', 'panel4'):
            self.assertIs(views[key], library.PostersSmallWindow)

    def test_changing_the_modern_movie_view_preserves_the_legacy_choice(self):
        sec = SimpleNamespace(key='3', server=SimpleNamespace(uuid='u'))
        keys = {'viewtype.u.3': 'panel4', 'theme': 'modern-2027'}
        with mock.patch.object(library.util, 'getSetting', side_effect=keys.get):
            self.assertEqual(library.savedViewType(sec), 'panel4')
            keys[library.viewSettingKey(sec)] = 'list'
            keys['theme'] = 'modern-2027-compact'
            self.assertEqual(library.savedViewType(sec), 'list')
            keys['theme'] = 'modern'
            self.assertEqual(library.savedViewType(sec), 'panel4')
            self.assertEqual(library.viewSettingKey(sec), 'viewtype.u.3')

    def test_modern_video_list_shows_wide_art_and_scrolls_the_selected_title(self):
        from .test_modern2027_home_cover import render
        for theme in ('modern-2027', 'modern-2027-compact'):
            with self.subTest(theme=theme):
                view = render(theme, 'listview-16x9')
                art = '$INFO[Container(101).ListItem.Property(art)]'
                self.assertTrue(any(node.text == art for node in view.iter('texture')))
                detail = [c for c in view.iter('control') if c.findtext('label') == '[B]$INFO[Container(101).ListItem.Label][/B]']
                self.assertTrue(detail and all(c.findtext('scroll') == 'true' for c in detail))
                selected = view.find(".//control[@id='101']/focusedlayout")
                titles = [c for c in selected.iter('control') if 'ListItem.Label]' in c.findtext('label', '')]
                self.assertTrue(titles and all(c.findtext('scroll') == 'Control.HasFocus(101)' for c in titles))

    def test_photo_views(self):
        self.assertIs(self.views(section('photo')), library.VIEWS_SQUARE)

    def test_pm4k_themes_keep_pm4ks(self):
        self.assertIs(self.views(section(agent='tv.plex.agents.none'), modern2027=False), library.VIEWS_POSTER)
        self.assertIs(self.views(section('artist'), modern2027=False), library.VIEWS_SQUARE)

    def test_opening_a_section_uses_them(self):
        sec = SimpleNamespace(TYPE='movie', type='movie', key='3', server=SimpleNamespace(uuid='u'),
                              get=lambda key, default=None: 'tv.plex.agents.none' if key == 'agent' else default)
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(opener, 'handleOpen', return_value='') as handled:
            opener.sectionClicked(sec)
        self.assertEqual(handled.call_args[1]['windows'], (library.Ar16x9Window,))
        self.assertIs(handled.call_args[1]['default_window'], None)


class Mli(object):
    def __init__(self):
        self.props = {}

    def setProperty(self, key, value):
        self.props[key] = value


class TrackRowTest(KodiTestCase):
    def test_a_track(self):
        track = SimpleNamespace(TYPE='track', title='Teardrop', grandparentTitle='Massive Attack',
                                duration=SimpleNamespace(asInt=lambda: 330000))
        mli = Mli()
        library.setTrackRow(mli, track)
        self.assertEqual((mli.props['track.title'], mli.props['track.artist']), ('Teardrop', 'Massive Attack'))
        self.assertTrue(mli.props['track.duration'])

    def test_an_album_in_the_list(self):
        album = SimpleNamespace(TYPE='album', title='Mezzanine', parentTitle='Massive Attack', defaultTitle='Mezzanine')
        mli = Mli()
        library.setTrackRow(mli, album)
        self.assertEqual((mli.props['track.title'], mli.props['track.artist'], mli.props['track.duration']),
                         ('Mezzanine', 'Massive Attack', ''))


class WideThumbTest(KodiTestCase):
    class Art(str):
        def asTranscodedImageURL(self, w, h, **kw):
            return '{0}@{1}x{2}'.format(self, w, h)

    def test_a_film_shows_its_art(self):
        film = SimpleNamespace(TYPE='movie', defaultArt=self.Art('/art'), defaultThumb=self.Art('/thumb'))
        self.assertTrue(library.wideThumb(film).startswith('/art@'))
        film.defaultArt = self.Art('')
        self.assertTrue(library.wideThumb(film).startswith('/thumb@'))


class ChunkTest(KodiTestCase):
    """The library grid's chunks fill what the Modern (2027) views read."""

    def window(self, sec):
        import threading
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.section = sec
        win.sort = 'titleSort'
        win.lock = threading.Lock()
        win.closing = False
        win.setBackground = mock.Mock()
        win.showPanelControl = [mock.MagicMock()]
        win._current = None
        win.setBoolProperty = mock.Mock()
        return win

    def item(self, **attrs):
        obj = mock.MagicMock(**attrs)
        obj.get.return_value = ''
        obj.isDirectory.return_value = True
        return obj

    def fill(self, win, obj, item_type):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(library, 'ITEM_TYPE', item_type), \
                mock.patch.object(library.util, 'getProgressImage', return_value=''):
            win._chunkCallback([obj], 0)
        return win.showPanelControl[0]

    def test_an_other_videos_film_gets_its_art(self):
        film = self.item(TYPE='movie', defaultTitle='Home video')
        sec = section(agent='tv.plex.agents.none')
        mli = self.fill(self.window(sec), film, 'movie')
        film.defaultArt.asTranscodedImageURL.assert_any_call(*library.THUMB_WIDE_DIM)
        mli.setThumbnailImage.assert_called_once_with(film.defaultArt.asTranscodedImageURL.return_value)

    def test_a_tracks_row(self):
        track = self.item(TYPE='track', title='Teardrop', grandparentTitle='Massive Attack', parentTitle='Mezzanine')
        track.duration.asInt.return_value = 330000
        mli = self.fill(self.window(section('artist')), track, 'track')
        mli.setProperty.assert_any_call('track.title', 'Teardrop')
        mli.setProperty.assert_any_call('track.artist', 'Massive Attack')
