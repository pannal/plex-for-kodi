"""
The Modern (2027) theme's Collection and folder screens (Plex Uno's, lib/windows/collection.py) and its item menu
(lib/windows/itemmenu.py): a collection opens in a screen of its own - its title or clear logo, summary, a meta line,
Play/Shuffle and its members in a grid beside the sidebar - and a folder in a grid of its own; the menu key on a grid
tile gives Mark Played/Unplayed, Play/Shuffle or Go to. PM4K's themes keep the library grid for both.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import menu_colors, util  # noqa: E402
from lib.windows import collection, dialog, itemmenu, kodigui, library, opener, preplay  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase  # noqa: E402

BULLET = u' \u2022 '


class Value(str):
    def asInt(self):
        return int(self or 0)


class Item(object):
    """A Plex item as the grids see it: TYPE, attributes, get() of its XML."""

    def __init__(self, TYPE, directory=False, **data):
        self.TYPE = TYPE
        self.data = data
        self.directory = directory
        for key, value in data.items():
            setattr(self, key, value)

    def get(self, key, default=None):
        value = self.data.get(key, default)
        return Value(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else value

    def isDirectory(self):
        return self.directory

    def exists(self):
        return True


class Tile(object):
    def __init__(self):
        self.props = {}
        self.label = self.label2 = self.thumb = ''
        self.dataSource = None

    def setLabel(self, value):
        self.label = value

    def setLabel2(self, value):
        self.label2 = value

    def setThumbnailImage(self, value):
        self.thumb = value

    def setProperty(self, key, value):
        self.props[key] = value

    def setBoolProperty(self, key, value):
        self.props[key] = value and '1' or ''

    def getProperty(self, key):
        return self.props.get(key, '')


class OpenTest(KodiTestCase):
    def test_modern2027_opens_the_collection_screen(self):
        coll = Item('collection', key='/library/collections/5')
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(opener, 'handleOpen', return_value='') as handled:
            opener.collectionClicked(coll)
        self.assertIs(handled.call_args[0][0], collection.CollectionWindow)
        self.assertIs(handled.call_args[1]['collection'], coll)

    def test_pm4k_opens_the_library_grid(self):
        coll = Item('collection', key='/library/collections/5')
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False), \
                mock.patch.object(opener, 'sectionClicked', return_value='') as section:
            opener.collectionClicked(coll)
        section.assert_called_once_with(coll)


def collectionWindow(coll):
    win = collection.CollectionWindow.__new__(collection.CollectionWindow)
    win.collection = coll
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and '1' or '')
    return win


class CollectionScreenTest(Modern2027TestCase, KodiTestCase):
    def collection(self, **data):
        values = dict(title='Alien', summary='Four films.', childCount=4, minYear='1979', maxYear='1997',
                      subtype='movie', art='/art')
        values.update(data)
        return Item('collection', **values)

    def test_its_meta_line(self):
        win = collectionWindow(self.collection())
        self.assertEqual(win.metaLine(4), u'4 movies' + BULLET + '1979-1997')
        self.assertEqual(collectionWindow(self.collection(maxYear='1979')).metaLine(1), '1 movie')
        self.assertEqual(collectionWindow(self.collection(subtype='show', minYear='')).metaLine(2), '2 shows')

    def setUpWindow(self, coll):
        win = collectionWindow(coll)
        win.gridControl = mock.Mock()
        win.updateBackgroundFrom = mock.Mock()
        win.setFocusId = mock.Mock()
        return win

    def test_setup(self):
        win = self.setUpWindow(self.collection())
        with mock.patch.object(collection, 'CollectionPaginator') as paginator, \
                mock.patch.object(collection.util, 'clearLogoFrom', return_value=''), \
                mock.patch.object(itemmenu, 'collectionPlayable', return_value=True):
            win.setup()
        self.assertEqual((win.props['collection.title'], win.props['collection.meta']),
                         ('Alien', u'4 movies' + BULLET + '1979-1997'))
        self.assertEqual(win.props['hero.no_art'], '')
        paginator.return_value.paginate.assert_called_once_with()
        win.updateBackgroundFrom.assert_called_once_with(win.collection)
        win.setFocusId.assert_called_once_with(win.GRID_ID)

    def test_no_art_hides_the_hero_box(self):
        win = self.setUpWindow(self.collection(art=''))
        with mock.patch.object(collection, 'CollectionPaginator'), \
                mock.patch.object(collection.util, 'clearLogoFrom', return_value=''), \
                mock.patch.object(itemmenu, 'collectionPlayable', return_value=True):
            win.setup()
        self.assertEqual(win.props['hero.no_art'], '1')

    def test_members_are_fetched_a_page_at_a_time(self):
        coll = self.collection()
        coll.all = mock.Mock(return_value=['a'])
        win = collectionWindow(coll)
        paginator = collection.CollectionPaginator.__new__(collection.CollectionPaginator)
        paginator.parentWindow = win
        self.assertEqual(paginator.getData(60, 60), ['a'])
        coll.all.assert_called_once_with(60, 60)


class Thumb(str):
    def asTranscodedImageURL(self, w, h, **kw):
        return '{0}@{1}x{2}'.format(self, w, h)


class TileTest(Modern2027TestCase, KodiTestCase):
    def window(self):
        return collection.CollectionWindow.__new__(collection.CollectionWindow)

    def test_a_films_tile(self):
        film = Item('movie', title='Blade Runner', defaultTitle='Blade Runner', editionTitle='The Final Cut',
                    year='1982', duration='7020000')
        film.defaultThumb = Thumb('/t')
        film.fixedDuration = lambda: 7020000
        tile = Tile()
        self.window().setItemInfo(film, tile)
        self.assertEqual(tile.label, 'Blade Runner')
        self.assertEqual(tile.props['year'], u'The Final Cut' + BULLET + '1982')
        self.assertTrue(tile.thumb.startswith('/t@'))
        self.assertTrue(tile.label2)

    def test_an_empty_collection_has_its_stand_in(self):
        coll = Item('collection', directory=True, defaultTitle='Empty', childCount='0',
                    thumb='/library/collections/9/composite/1')
        tile = Tile()
        self.window().setItemInfo(coll, tile)
        self.assertIn('thumb_fallbacks/movie.png', tile.thumb)
        self.assertEqual(tile.props['year'], '')

    def test_watch_state(self):
        show = Item('show', isPlayed=False, unViewedLeafCount=3)
        tile = Tile()
        with mock.patch.object(collection.util, 'getProgressImage', return_value=''):
            self.window().setWatchedInfo(show, tile)
        self.assertEqual(tile.props['unwatched.count'], '3')
        movie = Item('movie', isPlayed=True)
        tile = Tile()
        with mock.patch.object(collection.util, 'getProgressImage', return_value=''):
            self.window().setWatchedInfo(movie, tile)
        self.assertEqual(tile.props['watched'], '1')


class ClickTest(Modern2027TestCase, KodiTestCase):
    def click(self, data, win=None):
        win = win or collectionWindow(Item('collection'))
        win.gridControl = mock.Mock()
        win.gridControl.getSelectedItem.return_value = SimpleNamespace(dataSource=data)
        win.openWindow = mock.Mock()
        win.openItem = mock.Mock()
        win.itemClicked()
        return win

    def test_a_nested_collection(self):
        inner = Item('collection')
        win = self.click(inner)
        self.assertEqual(win.openWindow.call_args[0][0], collection.CollectionWindow)
        self.assertIs(win.openWindow.call_args[1]['collection'], inner)

    def test_a_show_opens_as_every_show_does(self):
        show = Item('show', directory=True)
        win = self.click(show)
        win.openItem.assert_called_once_with(show, parent_list=win.gridControl)

    def test_music_members_open_through_the_item_opener(self):
        for kind in ('album', 'artist', 'track'):
            with self.subTest(kind=kind):
                member = Item(kind, directory=kind != 'track')
                win = self.click(member)
                win.openItem.assert_called_once_with(member, parent_list=win.gridControl)
                win.openWindow.assert_not_called()

    def test_a_film(self):
        film = Item('movie')
        win = self.click(film)
        self.assertEqual(win.openWindow.call_args[0][0], preplay.PrePlayWindow)

    def test_a_folder_in_a_folder(self):
        section = SimpleNamespace(TYPE='movie', get=lambda key, default=None: None)
        win = collection.SubDirWindow.__new__(collection.SubDirWindow)
        win.section = section
        folder = Item('Directory', directory=True, key='/library/sections/1/folder?parent=2', title='Extras')
        with mock.patch.object(collection, 'buildSubDirSection', return_value='sub') as built:
            self.click(folder, win)
        built.assert_called_once_with(section, folder)
        self.assertEqual(win.openWindow.call_args[0][0], collection.SubDirWindow)
        self.assertEqual(win.openWindow.call_args[1]['section'], 'sub')


class FolderRoutingTest(KodiTestCase):
    def section(self, agent=''):
        return SimpleNamespace(TYPE='movie', get=lambda key, default=None: agent if key == 'agent' else default)

    def test_other_videos_get_the_16x9_folder(self):
        self.assertIs(collection.subDirWindowFor(self.section('tv.plex.agents.none')), collection.SubDirAr16x9Window)
        self.assertIs(collection.subDirWindowFor(self.section('tv.plex.agents.movie')), collection.SubDirWindow)

    def test_the_library_grid_opens_a_folder_in_it_under_modern2027(self):
        section = SimpleNamespace(TYPE='movie', get=lambda key, default=None: default)
        folder = Item('movie', directory=True, key='/library/sections/1/folder?parent=2', title='Extras')
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.section = section
        win.showPanelControl = mock.Mock()
        win.showPanelControl.getSelectedItem.return_value = SimpleNamespace(dataSource=folder)
        win._listGeneration = 0
        win._current = None
        win._closeSignalled = False
        win.processCommand = mock.Mock()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(collection, 'buildSubDirSection', return_value='sub'), \
                mock.patch.object(library.opener, 'handleOpen', return_value='') as handled:
            win.showPanelClicked()
        self.assertIs(handled.call_args[0][0], collection.SubDirWindow)
        self.assertEqual(handled.call_args[1]['section'], 'sub')


class ItemMenuTest(KodiTestCase):
    def mli(self, data, watched=False):
        tile = Tile()
        tile.dataSource = data
        if watched:
            tile.props['watched'] = '1'
        return tile

    def keys(self, data, **kw):
        return [key for key, _label in itemmenu.options(self.mli(data, **kw))]

    def test_a_film(self):
        film = Item('movie', isFullyWatched=False, isWatched=False)
        self.assertEqual(self.keys(film), ['mark_watched'])
        film = Item('movie', isFullyWatched=True, isWatched=True)
        self.assertEqual(self.keys(film, watched=True), ['mark_unwatched'])

    def test_an_episode_goes_to_its_show(self):
        ep = Item('episode', isFullyWatched=False, isWatched=False)
        self.assertEqual(self.keys(ep), ['mark_watched', 'to_show'])

    def test_on_the_watchlist(self):
        film = Item('movie', isFullyWatched=False, isWatched=False)
        self.assertEqual([k for k, _ in itemmenu.options(self.mli(film), watchlist=True)], ['remove_from_watchlist'])

    def test_an_album_plays_and_goes_to_its_artist(self):
        self.assertEqual(self.keys(Item('album')), ['play', 'shuffle', 'to_artist'])

    def test_a_track(self):
        self.assertEqual(self.keys(Item('track')), ['to_album', 'to_artist'])

    def test_an_empty_collection_has_nothing(self):
        self.assertEqual(self.keys(Item('collection', childCount='0')), [])

    def test_go_to_artist_opens_it(self):
        album = Item('album', parentRatingKey='12')
        album.getServer = lambda: 'server'
        win = mock.Mock()
        with mock.patch.object(opener, 'open', return_value='') as opened:
            self.assertTrue(itemmenu.run(win, self.mli(album), 'to_artist'))
        opened.assert_called_once_with('12', server='server')

    def test_the_heading(self):
        ep = Item('episode', grandparentTitle='Seinfeld', defaultTitle='The Pen', index='3', parentIndex='3')
        self.assertEqual(itemmenu.heading(ep), u'Seinfeld (S3' + BULLET + 'E3)')
        film = Item('movie', defaultTitle='Alien', year='1979')
        self.assertEqual(itemmenu.heading(film), 'Alien (1979)')

    def test_choose_inherits_dynamic_select_dialog_palette(self):
        film = Item('movie', defaultTitle='Alien', year='1979')
        tile = self.mli(film)
        win = SimpleNamespace(carriedProps={'carried': '1'})
        rows = [('mark_watched', 'Mark Played')]
        kodigui.setActivePanelColors(('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C'))
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        captured = {}

        def fake_open(**kwargs):
            dlg = dialog.SelectDialog('script-plex-settings_select_dialog.xml', '', 'Main', '1080i', **kwargs)
            dlg._props = {}
            dlg.setProperty = lambda k, v: dlg._props.__setitem__(k, v)
            dlg.getProperty = lambda k: dlg._props.get(k, '')
            dlg.applyMenuPalette()
            captured['dlg'] = dlg
            captured['kwargs'] = kwargs
            dlg.choice = 'mark_watched'
            return dlg

        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.BaseDialog, 'windowId', 13001, create=True), \
                mock.patch.object(dialog.SelectDialog, 'open', side_effect=fake_open):
            choice = itemmenu.choose(tile, rows, win)

        self.assertEqual(choice, 'mark_watched')
        self.assertIs(captured['kwargs']['non_playback'], True)
        self.assertIs(captured['kwargs']['menu'], True)
        self.assertEqual(captured['kwargs']['dialog_props'], {'carried': '1'})
        self.assertIs(captured['dlg'].neutralPalette, False)
        self.assertTrue(captured['dlg'].getProperty('menu.surface').startswith('E6'))
        self.assertNotEqual(captured['dlg'].getProperty('menu.surface'), menu_colors.NEUTRAL_PALETTE['menu.surface'])


class GridMenuTest(Modern2027TestCase, KodiTestCase):
    """The menu key on a collection's tile."""

    def window(self, data):
        win = collectionWindow(Item('collection'))
        mli = Tile()
        mli.dataSource = data
        win.gridControl = mock.Mock()
        win.gridControl.getSelectedItem.return_value = mli
        return win, mli

    def test_mark_played(self):
        film = Item('movie', isFullyWatched=False, isWatched=False, isPlayed=False)
        win, mli = self.window(film)
        win.toggleWatched = mock.Mock(return_value=True)
        with mock.patch.object(itemmenu, 'choose', return_value='mark_watched'), \
                mock.patch.object(collection, 'autoRemoveFromWatchlist') as removed, \
                mock.patch.object(collection.util, 'getProgressImage', return_value=''), \
                mock.patch.object(collection.util.MONITOR, 'watchStatusChanged'):
            win.itemMenu()
        win.toggleWatched.assert_called_once_with(film, state=True)
        removed.assert_called_once_with(film)

    def test_nothing_for_a_folder(self):
        win, _mli = self.window(Item('Directory', directory=True))
        with mock.patch.object(itemmenu, 'choose') as chosen:
            win.itemMenu()
        chosen.assert_not_called()


class LibraryGridMenuTest(Modern2027TestCase, KodiTestCase):
    """The library grid's menu key under the Modern (2027) theme: the same item menu."""

    def test_an_album_on_the_library_grid(self):
        album = Item('album')
        mli = Tile()
        mli.dataSource = album
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        win.showPanelControl = mock.Mock()
        win.showPanelControl.getSelectedItem.return_value = mli
        win.section = SimpleNamespace(TYPE='artist')
        with mock.patch.object(itemmenu, 'choose', return_value='play') as chosen, \
                mock.patch.object(itemmenu, 'run') as ran:
            self.assertTrue(win.itemOptions())
        self.assertEqual([k for k, _ in chosen.call_args[0][1]], ['play', 'shuffle', 'to_artist'])
        ran.assert_called_once_with(win, mli, 'play')
