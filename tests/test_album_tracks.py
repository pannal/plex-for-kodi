"""
The album screen's tracks (lib/windows/tracks.py, AlbumWindow): numbered with their lengths, a multi-disc album split
under DISC headers that focus steps over. Up and Down on a track's options button move along the tracks; Next and
Previous go through the albums it was opened from (or the artist's), wrapping at the ends. A track plays in the
music player in its album; Shuffle plays the album shuffled. The options menus: a track marked played or unplayed;
for the album, Play Next while music plays, then Go to Artist and Go to its library - each placed by the row it was
opened from. The server, the player and the menus are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import busy, dropdown, kodigui, musicplayer, opener, tracks  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .home_fixture import NativeList, Value  # noqa: E402

TRACKS = tracks.AlbumWindow.TRACKS_LIST_ID
OPTIONS_GROUP = 'ControlGroup({0}).HasFocus(0)'.format(tracks.AlbumWindow.OPTIONS_GROUP_ID)


class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def __eq__(self, other):
        return self.action_id == other

    def getId(self):
        return self.action_id


UP, DOWN = Key(xbmcgui.ACTION_MOVE_UP), Key(xbmcgui.ACTION_MOVE_DOWN)


def track(key, index, disc=1, seconds=245, watched=False):
    return SimpleNamespace(
        ratingKey=str(key),
        title='Track {0}'.format(key),
        index=index,
        parentIndex=Value(str(disc)),
        duration=Value(str(seconds * 1000)),
        isWatched=watched,
        markWatched=mock.Mock(),
        markUnwatched=mock.Mock(),
    )


class Album(SimpleNamespace):
    def __init__(self, key, songs=(), albums=()):
        super().__init__(
            ratingKey=str(key),
            title='Album {0}'.format(key),
            parentTitle='The Band',
            parentRatingKey='900',
            songs=list(songs),
            albums=albums,
            reload=mock.Mock(),
        )

    def tracks(self):
        return self.songs

    def artist(self):
        return SimpleNamespace(albums=lambda: self.albums)

    def getLibrarySectionTitle(self):
        return 'Music'

    def getLibrarySectionId(self):
        return '3'


class AlbumTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.passed_on, self.opened, self.closed = [], [], []
        for target, name, value in (
            (busy.BusyWindow, 'create', mock.Mock()),
            (kodigui.ControlledWindow, 'onAction', lambda win, action: self.passed_on.append(action.getId())),
            (util, 'MONITOR', mock.Mock()),
            (kodigui.ControlledWindow, 'doClose', lambda win, **kw: self.closed.append(win)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def screen(self, album, parent_list=None):
        win = tracks.AlbumWindow.__new__(tracks.AlbumWindow)
        win.album, win.parentList, win.albums, win.exitCommand = album, parent_list, None, None
        win.focused = TRACKS
        win.getFocusId = lambda: win.focused
        win.setFocusId = lambda control_id: setattr(win, 'focused', control_id)
        win.setup = mock.Mock()
        win.openWindow = lambda cls, **kw: self.opened.append((cls, kw))
        win.goHome = mock.Mock()
        self.native = NativeList(TRACKS)
        win.getControl = lambda control_id: self.native
        win.trackListControl = kodigui.ManagedControlList(win, TRACKS, 5)
        win.fillTracks()
        self.win = win
        return win

    def rows(self, prop='track.number'):
        return [(item.label, item.getProperty(prop)) for item in self.win.trackListControl]


class ListTest(AlbumTestCase):
    def test_numbered_with_their_lengths(self):
        self.screen(Album(1, [track(11, 1, seconds=245), track(12, 2, seconds=3725)]))

        self.assertEqual(self.rows(), [('Track 11', '1'), ('Track 12', '2')])
        self.assertEqual(self.rows('track.duration'), [('Track 11', '4:05'), ('Track 12', '1:02:05')])
        self.assertEqual(self.rows('number'), [('Track 11', '01'), ('Track 12', '02')])
        self.assertEqual([item.getProperty('is.footer') for item in self.win.trackListControl], ['', '1'])

    def test_a_multi_disc_album_under_disc_headers(self):
        self.screen(Album(1, [track(11, 1), track(12, 2), track(21, 1, disc=2), track(31, 1, disc=3)]))

        self.assertEqual(
            [label for label, _ in self.rows()],
            ['DISC 1', 'Track 11', 'Track 12', 'DISC 2', 'Track 21', 'DISC 3', 'Track 31'],
        )
        self.assertEqual(
            [i.getProperty('is.header') + i.getProperty('is.footer') for i in self.win.trackListControl],
            ['1', '', '1', '1', '1', '1', '1'],
        )
        self.assertEqual(self.rows('index')[1:3], [('Track 11', '0'), ('Track 12', '1')])

    def test_focus_steps_over_a_header(self):
        self.screen(Album(1, [track(11, 1), track(21, 1, disc=2)]))
        for position, key, builtin in ((0, UP, 'Action(up)'), (2, DOWN, 'Action(down)'), (1, DOWN, None)):
            with self.subTest(position=position):
                ENV.builtins.clear()
                self.native.selected = position

                self.win.onAction(key)

                self.assertEqual(ENV.builtins, [builtin] if builtin else [])


class OptionsButtonTest(AlbumTestCase):
    def test_up_and_down_move_along_the_tracks(self):
        self.screen(Album(1, [track(11, 1), track(12, 2), track(13, 3)]))
        self.native.selected, self.win.focused = 1, self.win.LIST_OPTIONS_BUTTON_ID

        self.win.onAction(DOWN)
        self.assertEqual((self.native.selected, self.win.focused), (2, TRACKS))

        self.win.focused = self.win.LIST_OPTIONS_BUTTON_ID
        self.win.onAction(DOWN)  # the last track: nowhere to go
        self.win.onAction(UP)
        self.assertEqual(self.native.selected, 1)
        self.assertEqual(self.passed_on, [])

    def test_the_menu_key_goes_to_the_albums_buttons(self):
        self.screen(Album(1, [track(11, 1)]))

        self.win.onAction(Key(xbmcgui.ACTION_CONTEXT_MENU))
        self.assertEqual((self.win.focused, self.passed_on), (self.win.OPTIONS_GROUP_ID, []))

        ENV.cond_visibility[OPTIONS_GROUP] = True
        self.win.onAction(Key(xbmcgui.ACTION_CONTEXT_MENU))
        self.assertEqual(self.passed_on, [xbmcgui.ACTION_CONTEXT_MENU])


class AlbumsTest(AlbumTestCase):
    def test_next_and_previous_through_the_list_it_came_from_wrapping(self):
        albums = [Album(n) for n in (1, 2, 3)]
        parent = kodigui.ManagedControlList(SimpleNamespace(getControl=lambda cid: NativeList(cid)), 50, 5)
        parent.addItems([kodigui.ManagedListItem(a.title, data_source=a) for a in albums])
        self.screen(albums[2], parent_list=parent)

        self.win.onAction(Key(xbmcgui.ACTION_NEXT_ITEM))
        self.assertIs(self.win.album, albums[0])
        self.win.onAction(Key(xbmcgui.ACTION_PREV_ITEM))
        self.win.onAction(Key(xbmcgui.ACTION_PREV_ITEM))
        self.assertIs(self.win.album, albums[1])
        self.assertEqual(self.win.setup.call_count, 3)

    def test_or_through_the_artists_albums(self):
        albums = []
        albums.extend(Album(n, albums=albums) for n in (1, 2))
        self.screen(albums[0])

        self.win.onAction(Key(xbmcgui.ACTION_PREV_ITEM))
        self.assertIs(self.win.album, albums[1])
        self.win.onAction(Key(xbmcgui.ACTION_NEXT_ITEM))
        self.assertIs(self.win.album, albums[0])

    def test_the_paging_keys_only_from_the_albums_buttons(self):
        albums = []
        albums.extend(Album(n, albums=albums) for n in (1, 2))
        self.screen(albums[0])

        self.win.onAction(Key(xbmcgui.ACTION_LAST_PAGE))
        self.assertIs(self.win.album, albums[0])
        ENV.cond_visibility['ControlGroup(300).HasFocus(0)'] = True
        self.win.onAction(Key(xbmcgui.ACTION_LAST_PAGE))
        self.assertIs(self.win.album, albums[1])
        self.win.onAction(Key(xbmcgui.ACTION_FIRST_PAGE))
        self.assertIs(self.win.album, albums[0])

    def test_an_album_no_longer_listed_stays(self):
        album = Album(1, albums=[Album(2)])
        self.screen(album)

        self.win.onAction(Key(xbmcgui.ACTION_NEXT_ITEM))

        self.assertIs(self.win.album, album)
        self.win.setup.assert_not_called()


class PlayTest(AlbumTestCase):
    def test_a_track_plays_in_its_album(self):
        album = Album(1, [track(11, 1), track(12, 2)])
        self.screen(album)
        self.native.selected = 1

        self.win.onClick(TRACKS)

        self.assertEqual(self.opened, [(musicplayer.MusicPlayerWindow, {'track': album.songs[1], 'album': album})])

    def test_shuffle_plays_the_album_shuffled(self):
        made = []

        class LocalPlaylist:
            def __init__(self, items, server):
                self.items, self.server = items, server
                made.append(self)

            def current(self):
                return self.items[0]

        album = Album(7, [track(11, 1)])
        album.all, album.getServer = (lambda: album.songs), (lambda: 'server')
        self.screen(album)
        with mock.patch.object(tracks.playlist, 'LocalPlaylist', LocalPlaylist):
            self.win.onClick(self.win.SHUFFLE_BUTTON_ID)

        self.assertEqual((made[0].startShuffled, made[0].sourcePath), (True, '/library/metadata/7'))
        self.assertEqual(self.opened, [(musicplayer.MusicPlayerWindow, {'track': album.songs[0], 'playlist': made[0]})])


class MenuTest(AlbumTestCase):
    def menu(self, answer, control=None):
        with mock.patch.object(dropdown, 'showDropdown', return_value=answer and {'key': answer}) as shown:
            self.win.onClick(control or self.win.OPTIONS_BUTTON_ID)
        options, pos = shown.call_args[0]
        return [o['key'] if o else None for o in options], pos, shown.call_args[1]

    def test_a_track_marked_played_or_unplayed(self):
        album = Album(1, [track(11, 1), track(12, 2, watched=True)])
        self.screen(album)

        keys, _, _ = self.menu('mark_watched', self.win.LIST_OPTIONS_BUTTON_ID)
        self.assertEqual(keys, ['mark_watched'])
        album.songs[0].markWatched.assert_called_once_with()

        self.native.selected = 1
        keys, _, _ = self.menu('mark_unwatched', self.win.LIST_OPTIONS_BUTTON_ID)
        self.assertEqual(keys, ['mark_unwatched'])
        album.songs[1].markUnwatched.assert_called_once_with()
        self.assertEqual(album.reload.call_count, 2)
        self.assertEqual(self.win.trackListControl[1].getProperty('watched'), '1')
        self.assertEqual(util.MONITOR.watchStatusChanged.call_count, 2)

    def test_a_tracks_menu_opens_by_its_row(self):
        self.screen(Album(1, [track(11, 1)]))
        for row, pos, bottom in ((2, (1490, 167 + 200), False), (8, (1490, 312 + 800), True)):
            with self.subTest(row=row):
                ENV.infolabels['Container({0}).Position'.format(TRACKS)] = str(row)

                _, at, kwargs = self.menu(None, self.win.LIST_OPTIONS_BUTTON_ID)

                self.assertEqual((at, kwargs['pos_is_bottom'], kwargs['set_dropdown_prop']), (pos, bottom, True))

    def test_the_albums_menu(self):
        self.screen(Album(1, [track(11, 1)]))
        keys, pos, kwargs = self.menu(None)
        self.assertEqual((keys, pos, kwargs['pos_is_bottom']), (['to_artist', 'to_section'], (460, 1106), True))

        ENV.cond_visibility['Player.HasAudio + MusicPlayer.HasNext'] = True
        keys, _, _ = self.menu('play_next')
        self.assertEqual(keys, ['play_next', None, 'to_artist', 'to_section'])
        self.assertEqual(ENV.builtins, ['PlayerControl(Next)'])

    def test_go_to_the_artist_or_the_library(self):
        self.screen(Album(1, [track(11, 1)]))
        with mock.patch.object(opener, 'open', return_value='HOME:3') as opened:
            self.menu('to_artist')
        opened.assert_called_once_with('900')
        self.assertEqual((self.win.exitCommand, self.closed), ('HOME:3', [self.win]))

        self.menu('to_section')
        self.win.goHome.assert_called_with('3')
