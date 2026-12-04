"""
The artist screen in the Modern (2027) theme: Popular Tracks (each with its album under it, played as a list of those tracks
and marked as playing only when the music plays from that list), then Albums and a row per album type (live,
compilations, singles, soundtracks, demos, remixes), then Similar Artists. hub.focus follows those rows top to bottom,
which its slides key on. PM4K's own template keeps one row of every album, by year.
"""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import audio  # noqa: E402
from lib import player  # noqa: E402
from lib.windows import kodigui  # noqa: E402
from lib.windows import subitems  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

POPULAR_KEY = '/library/sections/1/all?artist.id=3&amp;type=10&amp;sort=ratingCount:desc'
ARTIST = """<MediaContainer><Directory ratingKey="3" key="/library/metadata/3/children" type="artist" title="Band">
  <Related>
    <Hub hubIdentifier="artist.albums.live" size="1">
      <Directory ratingKey="11" key="/library/metadata/11/children" type="album" title="Live" year="1999"/>
    </Hub>
    <Hub hubIdentifier="artist.albums.compilation" size="2">
      <Directory ratingKey="13" key="/library/metadata/13/children" type="album" title="Best II" year="2009"/>
      <Directory ratingKey="12" key="/library/metadata/12/children" type="album" title="Best" year="2005"/>
    </Hub>
  </Related>
  <PopularLeaves key="%s">
    <Track ratingKey="21" key="/library/metadata/21" title="Hit" parentTitle="Live" duration="200000"/>
    <Track ratingKey="22" key="/library/metadata/22" title="Other" parentTitle="" duration="61000"/>
  </PopularLeaves>
</Directory></MediaContainer>""" % POPULAR_KEY


def artist(xml=ARTIST):
    ensure_plex_interface()
    return audio.Artist(ET.fromstring(xml).find('Directory'), initpath='/library/metadata/3', server=mock.Mock())


class Rows(object):
    def __init__(self):
        self.items = []
        self.selected = None

    def reset(self):
        self.items = []

    def addItems(self, items):
        self.items.extend(items)

    def getSelectedItem(self):
        return self.selected

    def size(self):
        return len(self.items)

    def titles(self):
        return [mli.dataSource.title for mli in self.items]


class ArtistParseTest(KodiTestCase):
    def test_album_types_and_popular_tracks(self):
        band = artist()
        self.assertEqual([a.title for a in band.liveAlbums], ['Live'])
        self.assertEqual([a.title for a in band.compilationAlbums], ['Best II', 'Best'])
        self.assertEqual(list(band.singleAlbums), [])
        self.assertEqual(sorted(str(a.title) for a in band.otherAlbums), ['Best', 'Best II', 'Live'])
        self.assertEqual([t.title for t in band.popularTracks], ['Hit', 'Other'])
        self.assertEqual(band.popularTracksKey, POPULAR_KEY.replace('&amp;', '&'))

    def test_an_artist_without_them(self):
        band = artist(ARTIST.split('<Related>')[0] + '</Directory></MediaContainer>')
        self.assertEqual(list(band.popularTracks), [])
        self.assertIsNone(band.popularTracksKey)


class ArtistWindowTest(KodiTestCase):
    def window(self, rows=True):
        win = subitems.ArtistWindow.__new__(subitems.ArtistWindow)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.mediaItem = artist()
        win.mediaItem.reload = mock.Mock()
        win.mediaItem.albums = lambda: [audio.Album(ET.fromstring('<Directory ratingKey="%s" key="/k" type="album" '
                                                                  'title="%s" year="%s"/>' % a), server=mock.Mock())
                                        for a in (('31', 'Second', '2001'), ('30', 'First', '1990'))]
        win.createListItem = lambda obj: kodigui.ManagedListItem(obj.title, data_source=obj)
        win.subItemListControl = Rows()
        win.hasTypeRows = rows
        if rows:
            win.popularTracksListControl = Rows()
            win.albumTypeListControls = {cid: Rows() for _a, cid, _h, _s, _d in win.ALBUM_TYPE_ROWS}
        return win

    def fill(self, win):
        with mock.patch('lib.windows.busy.BusyWindow.create'):
            win.fill()
        if win.hasTypeRows:
            win.fillTypeRows()

    def test_its_rows(self):
        win = self.window()
        self.fill(win)
        win.mediaItem.reload.assert_called_once_with(includeRelated=1, includeRelatedCount=20, includePopularLeaves=1)
        # the server's order (the library's own album sort, Plex Uno 4df86dd9), not by year
        self.assertEqual(win.subItemListControl.titles(), ['Second', 'First'])
        rows = win.albumTypeListControls
        self.assertEqual(rows[404].titles(), ['Live'])
        self.assertEqual(rows[405].titles(), ['Best II', 'Best'])
        self.assertEqual(rows[406].items, [])
        popular = win.popularTracksListControl.items
        self.assertEqual([mli.getLabel() for mli in popular], ['Hit', 'Other'])
        self.assertEqual([mli.getProperty('track.album') for mli in popular], ['Live', ''])
        self.assertEqual(popular[0].getProperty('track.ID'), '21')
        self.assertEqual(popular[0].getProperty('track.duration'), '3:20')

    def test_pm4ks_one_row(self):
        win = self.window(rows=False)
        self.fill(win)
        win.mediaItem.reload.assert_called_once_with(includeRelated=1, includeRelatedCount=20)
        self.assertEqual(win.subItemListControl.titles(), ['First', 'Live', 'Second', 'Best', 'Best II'])

    def test_row_headers(self):
        win = self.window()
        win.updateBackgroundFrom = mock.Mock()
        with mock.patch.object(audio.Artist, 'defaultThumb', new_callable=mock.PropertyMock):
            win.updateProperties()
        self.assertEqual(win.props['popular_tracks.header'], 'Popular Tracks')
        self.assertEqual(win.props['albums.header'], 'Albums')
        self.assertEqual(win.props['live_albums.header'], 'Live Albums')
        self.assertEqual(win.props['remix_albums.header'], 'Remixes')

    def test_hub_focus_follows_the_rows(self):
        win = self.window()
        win.lastFocusID = None
        win.trackSidebarFocus = mock.Mock()
        tiers = {}
        with mock.patch('lib.windows.subitems.xbmc.getCondVisibility', return_value=False):
            for cid in (402, 400, 404, 409):
                win.onFocus(cid)
                tiers[cid] = win.props['hub.focus']
        self.assertEqual(tiers, {402: '1', 400: '2', 404: '3', 409: '8'})
        pm4k = self.window(rows=False)
        pm4k.lastFocusID = None
        pm4k.trackSidebarFocus = mock.Mock()
        with mock.patch('lib.windows.subitems.xbmc.getCondVisibility', return_value=False):
            pm4k.onFocus(400)
        self.assertEqual(pm4k.props['hub.focus'], '0')

    def test_a_popular_track_plays_the_popular_tracks(self):
        win = self.window()
        self.fill(win)
        win.popularTracksListControl.selected = win.popularTracksListControl.items[1]
        win.processCommand = mock.Mock()
        with mock.patch('lib.windows.opener.handleOpen') as handleOpen:
            win.onClick(402)
        kwargs = handleOpen.call_args[1]
        self.assertEqual(kwargs['track'].title, 'Other')
        self.assertEqual([t.title for t in kwargs['playlist'].items()], ['Hit', 'Other'])
        self.assertEqual(kwargs['playlist'].sourcePath, win.mediaItem.popularTracksKey)

    def test_popular_playing_here(self):
        win = self.window()
        with mock.patch.object(player.PLAYER, 'isPlayingAudioFrom', return_value=True) as playing:
            win.updatePopularPlayingHere()
        playing.assert_called_once_with(win.mediaItem.popularTracksKey)
        self.assertEqual(win.props['popular.playing.here'], '1')

    def test_an_album_type_row_opens_its_album(self):
        win = self.window()
        self.fill(win)
        row = win.albumTypeListControls[405]
        row.selected = row.items[0]
        with mock.patch('lib.windows.tracks.AlbumWindow.open') as opened:
            win.onClick(405)
        self.assertEqual(opened.call_args[1]['album'].title, 'Best II')
        self.assertIs(opened.call_args[1]['parent_list'], row)
