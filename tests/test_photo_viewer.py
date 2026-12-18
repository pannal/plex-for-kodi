"""
The photo viewer (lib/windows/photos.py, PhotoWindow): a photo of its play queue full screen with its details (date,
camera, lens, size and orientation, exposure, format), the previous and next ones fetched alongside into a cache of
the last ten, and a video in the queue stepped over. Left and Right (or Previous and Next) move through the queue,
stopping at its ends; with the controls up the arrows move in them instead. Play starts a slideshow that moves on
each interval with the screensaver held off; rotate turns the photo a quarter at a time. The server hears which
photo is shown. Back hides the controls, then closes - clearing the cache. The server, the play queue and the
threads are stand-ins.
"""

import os
import tempfile
from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import busy, kodigui, photos, windowutils  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .home_fixture import NativeList, Value  # noqa: E402

Window = photos.PhotoWindow
BULLET = ' \N{BULLET} '


class Key:
    def __init__(self, action_id):
        self.action_id = action_id

    def __eq__(self, other):
        return self.action_id == other

    def getId(self):
        return self.action_id


LEFT, RIGHT = Key(xbmcgui.ACTION_MOVE_LEFT), Key(xbmcgui.ACTION_MOVE_RIGHT)
UP, BACK, PLAY = Key(xbmcgui.ACTION_MOVE_UP), Key(xbmcgui.ACTION_NAV_BACK), Key(xbmcgui.ACTION_PLAYER_PLAY)


class Date(str):
    def asDatetime(self, fmt=None):
        return '15 June 2024'


def photo(n, kind='photo', orientation='', file='/photos/{0}.JPG', container=''):
    media = SimpleNamespace(
        model='Camera X',
        lens='35mm',
        width=4000,
        height=3000,
        iso=200,
        aperture='f/2.8',
        exposure='1/250',
        container_=container,
        parts=[SimpleNamespace(orientation=orientation, file=file.format(n))],
    )
    return SimpleNamespace(
        type=kind,
        title='Photo {0}'.format(n),
        summary='Summary {0}'.format(n),
        ratingKey=str(n),
        key='/library/metadata/{0}'.format(n),
        guid='local://{0}'.format(n),
        url='/library/metadata/{0}'.format(n),
        duration=Value(''),
        container=SimpleNamespace(address='/playQueues/1'),
        originallyAvailableAt=Date(''),
        media=[media],
        softReload=mock.Mock(),
        getServer=lambda: 'server',
        server=SimpleNamespace(getImageTranscodeURL=lambda url, w, h: 'http://server/transcode?url=' + url),
        thumb=SimpleNamespace(asTranscodedImageURL=lambda w, h, **kw: 'http://server/thumb/{0}?{1}'.format(n, w)),
    )


class PlayQueue:
    def __init__(self, items, position=0):
        self.list, self.position = list(items), position
        self.isShuffled = self.isRepeat = False
        self.on, self.off, self.setShuffle, self.refresh = mock.Mock(), mock.Mock(), mock.Mock(), mock.Mock()
        self.repeats = []

    def items(self):
        return list(self.list)

    def current(self):
        return self.list[self.position]

    def getNext(self):
        return self.list[self.position + 1] if self.hasNext() else None

    def getPrev(self):
        return self.list[self.position - 1] if self.hasPrev() else None

    def hasNext(self):
        return self.position + 1 < len(self.list)

    def hasPrev(self):
        return self.position > 0

    def next(self):
        self.position += 1

    def prev(self):
        self.position -= 1

    def setRepeat(self, on):
        self.isRepeat = on
        self.repeats.append(on)


class PhotoPlayer:
    def __init__(self, item):
        self.item = item

    def build(self, item):
        return {'url': '/photo/' + item.ratingKey}


class PhotoTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = os.path.join(temp.name, 'photos')
        os.makedirs(self.temp)
        self.downloads, self.failing, self.threads, self.clock = [], set(), [], [1000.0]
        self.app = mock.Mock()
        for target, name, value in (
            (busy.BusyWindow, 'create', mock.Mock()),
            (kodigui.BaseWindow, 'doClose', lambda win, **kw: setattr(win, 'closed', True)),
            (kodigui.BaseWindow, 'onAction', lambda win, action: None),
            (photos, 'threading', SimpleNamespace(Thread=self.thread)),
            (photos.time, 'time', lambda: self.clock[0]),
            (photos.requests, 'get', self.get),
            (photos.plexplayer, 'PlexPhotoPlayer', PhotoPlayer),
            (plexapp.util, 'APP', self.app),
            (util, 'KODI_VERSION_MAJOR', 21),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def thread(self, target, name=None):
        """The photo loads at once; the slideshow is only noted."""
        self.threads.append(name)
        alive = []
        started = target if name == 'showphoto' else lambda: alive.append(True)
        return SimpleNamespace(start=started, is_alive=lambda: bool(alive))

    def get(self, url, **kwargs):
        self.downloads.append(url)
        if any(part in url for part in self.failing):
            raise IOError('unreachable')
        return SimpleNamespace(raise_for_status=lambda: None, content=b'image')

    def viewer(self, count=3, position=0, items=None):
        win = Window.__new__(Window)
        with mock.patch.object(kodigui.BaseWindow, '__init__', lambda win, *a, **kw: None):
            win.__init__(play_queue=PlayQueue(items or [photo(n) for n in range(1, count + 1)], position))
        win._closing, win.closed, win.props, win.focused = False, False, {}, []
        win.setProperty = win.props.__setitem__
        win.getProperty = lambda key: win.props.get(key, '')
        win.setFocusId = win.focused.append
        win.getFocusId = lambda: win.focused[-1] if win.focused else 0
        win.hasPanel = lambda: False
        win.tempFolder, win.imageControl, win.osdTimer = self.temp, mock.Mock(), mock.Mock()
        win.getControl = lambda control_id: NativeList(control_id)
        win.pqueueList = kodigui.ManagedControlList(win, Window.PQUEUE_LIST_ID, 14)
        win.getPlayQueue()
        self.win = win
        return win

    def title(self):
        return self.win.props.get('photo.title')

    def press(self, *keys):
        for key in keys:
            self.win.onAction(key)


class MoveTest(PhotoTestCase):
    def test_left_and_right_move_through_the_queue_stopping_at_its_ends(self):
        self.viewer()
        self.assertEqual(self.title(), 'Photo 1')

        self.press(RIGHT, RIGHT, RIGHT)
        self.assertEqual(self.title(), 'Photo 3')
        self.press(LEFT, Key(xbmcgui.ACTION_PREV_ITEM))
        self.assertEqual(self.title(), 'Photo 1')
        self.press(LEFT)
        self.assertEqual((self.title(), self.win.playQueue.position), ('Photo 1', 0))

    def test_the_buttons_and_the_next_and_previous_keys(self):
        self.viewer()

        self.win.onClick(Window.NEXT_BUTTON_ID)
        self.press(Key(xbmcgui.ACTION_NEXT_ITEM))
        self.assertEqual(self.title(), 'Photo 3')
        self.win.onClick(Window.PREV_BUTTON_ID)
        self.assertEqual(self.title(), 'Photo 2')

    def test_with_the_controls_up_the_arrows_move_in_them(self):
        self.viewer()
        self.win.props['OSD'] = '1'

        self.press(RIGHT)
        self.assertEqual(self.title(), 'Photo 1')

        self.win.focused.append(Window.PQUEUE_LIST_OVERLAY_BUTTON_ID)
        self.press(RIGHT)
        self.assertEqual(self.title(), 'Photo 2')

    def test_a_video_in_the_queue_is_stepped_over(self):
        self.viewer(items=[photo(1), photo(2, kind='clip'), photo(3)])

        self.press(RIGHT)

        self.assertEqual((self.title(), self.win.playQueue.position), ('Photo 3', 2))

    def test_the_ends_hide_their_buttons_and_focus_moves_off_them(self):
        self.viewer(count=2)
        self.assertEqual((self.win.props['hide.prev'], self.win.props['hide.next']), ('1', ''))
        self.assertEqual(self.win.focused[0], Window.NEXT_BUTTON_ID)

        self.press(RIGHT)
        self.assertEqual((self.win.props['hide.prev'], self.win.props['hide.next']), ('', '1'))
        self.assertEqual(self.win.focused[-1], Window.PREV_BUTTON_ID)

    def test_the_queue_strip_follows_the_photo(self):
        self.viewer()

        self.press(RIGHT, RIGHT)

        self.assertEqual(self.win.pqueueList.getSelectedPos(), 2)
        self.assertEqual(len(self.win.pqueueList), 3)


class DetailsTest(PhotoTestCase):
    def test_what_the_photo_was_taken_with(self):
        self.viewer(items=[photo(1, orientation='6')])

        props = self.win.props
        self.assertEqual(
            (props['photo.date'], props['camera.model'], props['camera.lens']), ('15 June 2024', 'Camera X', '35mm')
        )
        self.assertEqual(props['photo.dims'], '4000 x 3000' + BULLET + '6 Mo')
        self.assertEqual(props['camera.settings'], BULLET.join(['ISO 200', 'f/2.8', '1/250']))
        self.assertEqual(
            (props['photo.summary'], props['photo.container'], props['rotate']), ('Summary 1', 'jpeg', '0')
        )
        self.assertEqual(props['photo'], os.path.join(self.temp, os.listdir(self.temp)[0].split('_')[0]))
        self.assertTrue(props['background'].endswith('_bg'))

    def test_the_format_from_the_server_or_the_file(self):
        self.viewer(items=[photo(1, container='png'), photo(2, file='/photos/{0}.Heic')])
        self.assertEqual(self.win.props['photo.container'], 'png')

        self.press(RIGHT)
        self.assertEqual(self.win.props['photo.container'], 'heic')


class CacheTest(PhotoTestCase):
    def test_the_next_and_previous_fetched_alongside_once(self):
        self.viewer(position=1)
        self.assertEqual(len(self.downloads), 6)
        self.assertEqual([item.softReload.call_count for item in self.win.playQueue.list], [1, 1, 1])

        self.press(LEFT)
        self.assertEqual(len(self.downloads), 6)
        self.assertEqual(len(self.win.photoStack), 3)

    def test_the_next_photo_is_kept_first(self):
        self.viewer(position=1)

        self.assertIn('photo/3', self.win.photoStack[0][0] and self.downloads[2])
        self.assertTrue(os.path.exists(self.win.photoStack[0][0]))

    def test_only_the_last_ten_are_kept(self):
        self.viewer(count=14)

        self.press(*[RIGHT] * 13)

        self.assertEqual(len(self.win.photoStack), Window.PHOTO_STACK_SIZE)
        self.assertEqual(len(os.listdir(self.temp)), 2 * Window.PHOTO_STACK_SIZE)

    def test_a_photo_that_wont_load_isnt_shown(self):
        self.failing.add('photo/2')
        self.viewer()

        with mock.patch.object(util, 'ERROR') as error:
            self.press(RIGHT)

        self.assertEqual((self.title(), self.win.props['is.updating']), ('Photo 1', ''))
        error.assert_called()
        self.assertTrue(error.call_args.kwargs['notify'])


class SlideshowTest(PhotoTestCase):
    def test_play_and_pause(self):
        self.viewer()

        self.press(PLAY)
        self.press(PLAY)
        self.win.onClick(Window.PLAY_PAUSE_BUTTON_ID)

        self.assertEqual(self.threads.count('slideshow'), 1)
        self.assertEqual(self.win.props['playing'], '1')
        self.press(Key(xbmcgui.ACTION_PAUSE))
        self.assertEqual((self.win.props['playing'], self.win.slideshowRunning), ('', False))

    def test_it_moves_on_each_interval_with_the_screensaver_held_off(self):
        self.viewer()
        waits = []

        def wait(timeout):
            waits.append(timeout)
            self.clock[0] += 1
            return len(waits) > 3 * Window.SLIDESHOW_INTERVAL + 1

        with mock.patch.object(util, 'MONITOR', SimpleNamespace(waitForAbort=wait)):
            self.win.slideshow()

        self.assertEqual(self.title(), 'Photo 3')
        self.assertEqual(ENV.builtins, ['InhibitScreensaver(true)', 'InhibitScreensaver(false)'])

    def test_rotating_restarts_the_interval(self):
        self.viewer()
        self.clock[0] += 3

        self.win.onClick(Window.ROTATE_BUTTON_ID)

        self.assertEqual(self.win.slideshowNext, self.clock[0] + Window.SLIDESHOW_INTERVAL)


class RotateTest(PhotoTestCase):
    def test_a_quarter_turn_at_a_time(self):
        self.viewer()
        image = self.win.imageControl
        for angle, size in ((90, (1080, 1920)), (180, (1920, 1080)), (270, (1080, 1920)), (0, (1920, 1080))):
            with self.subTest(angle=angle):
                self.win.onClick(Window.ROTATE_BUTTON_ID)

                self.assertEqual(self.win.props['rotate'], str(angle))
                self.assertEqual((image.setWidth.call_args[0][0], image.setHeight.call_args[0][0]), size)
                self.assertEqual(image.setPosition.call_args[0], (420, -420) if angle in (90, 270) else (0, 0))

    def test_a_new_photo_is_shown_upright(self):
        self.viewer()
        self.win.onClick(Window.ROTATE_BUTTON_ID)

        self.press(RIGHT)

        self.assertEqual(self.win.props['rotate'], '0')


class QueueButtonsTest(PhotoTestCase):
    def test_repeat_and_shuffle(self):
        self.viewer()

        self.win.onClick(Window.REPEAT_BUTTON_ID)
        self.win.onClick(Window.REPEAT_BUTTON_ID)
        self.win.onClick(Window.SHUFFLE_BUTTON_ID)

        self.assertEqual(self.win.playQueue.repeats, [True, False])
        self.assertEqual(self.win.playQueue.refresh.call_args_list, [mock.call(force=True)] * 2)
        self.win.playQueue.setShuffle.assert_called_once_with()


class TimelineTest(PhotoTestCase):
    def test_the_server_hears_which_photo_is_shown(self):
        self.viewer()
        self.press(RIGHT)

        updates = self.app.nowplayingmanager.updatePlaybackState.call_args_list
        self.assertEqual(len(updates), 2)
        kind, data, state, time, queue = updates[-1][0]
        self.assertEqual(
            (kind, data['ratingKey'], data['containerKey'], state, queue),
            ('photo', '2', '/playQueues/1', 'paused', self.win.playQueue),
        )
        self.assertTrue(self.win.playQueue.refreshOnTimeline)

    def test_not_twice_unless_forced_nor_for_an_item_off_the_server(self):
        self.viewer()
        updates = self.app.nowplayingmanager.updatePlaybackState

        self.win.updateNowPlaying()
        self.assertEqual(updates.call_count, 1)
        self.win.playerObject.item = SimpleNamespace(ratingKey='', getServer=lambda: None)
        self.win.updateNowPlaying(force=True)
        self.assertEqual(updates.call_count, 1)


class CloseTest(PhotoTestCase):
    def test_back_hides_the_controls_then_closes_clearing_the_cache(self):
        self.viewer()
        self.win.props['OSD'] = '1'

        self.press(BACK)
        self.win.osdTimer.stop.assert_called_once_with(trigger=True)
        self.assertFalse(self.win.closed)

        del self.win.props['OSD']
        queue, timer = self.win.playQueue, self.win.osdTimer
        self.press(BACK)
        self.assertTrue(self.win.closed)
        self.assertFalse(os.path.exists(self.temp))
        queue.off.assert_any_call('change', self.win.updateProperties)
        timer.close.assert_called_once_with()

    def test_stop_closes_and_home_goes_home(self):
        self.viewer()
        self.press(Key(xbmcgui.ACTION_STOP))
        self.assertTrue(self.win.closed)

        self.viewer()
        with mock.patch.object(windowutils, 'HOME', SimpleNamespace(go_root=False)) as home:
            self.win.goHome('4', with_root=True)
        self.assertEqual((self.win.exitCommand, home.go_root, self.win.closed), ('HOME:4', True, True))

    def test_up_shows_or_hides_the_controls(self):
        self.viewer()
        self.win.props['OSD'] = '1'

        self.press(UP)
        self.win.osdTimer.reset.assert_called_with(init=False)
        self.win.focused.append(Window.OVERLAY_BUTTON_ID)
        self.press(UP)
        self.win.osdTimer.stop.assert_called_once_with(trigger=True)
