"""
The video player screen and its post-play page (lib/windows/videoplayer.py). Starting playback: another video player
is stopped first (the screen gives up if it won't stop), background music is stopped, then the play queue or the
video plays in this screen's session; a refused or failed start closes the screen. After an item: what plays next
(the play queue's next item, or an episode's Up Next), the page's titles, dates and art (an unwatched episode's
spoilers hidden), and the auto-play countdown - not when it's off, the TV is in standby or after two hours without a
key press (passout protection), and it clicks Next when it runs out. Keys and clicks on the page, playing on (resume
or from the beginning), and the session's events. The window, the player and the clock are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402
from plexnet import util as pnUtil  # noqa: E402
from plexnet.serverdecision import DecisionFailure  # noqa: E402

from lib import util  # noqa: E402
from lib.util import T  # noqa: E402
from lib.windows import busy, kodigui, videoplayer  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase  # noqa: E402

W = videoplayer.VideoPlayerWindow
BULLET = ' \N{BULLET} '


class Value(str):
    def asInt(self):
        return int(self or 0)

    def asDatetime(self, fmt):
        return 'Sept 01, 2026'


class Act(int):
    def getId(self):
        return int(self)


BACK, MENU, STOP = Act(xbmcgui.ACTION_NAV_BACK), Act(xbmcgui.ACTION_CONTEXT_MENU), Act(xbmcgui.ACTION_STOP)
PLAY, NEXT, PREV = Act(xbmcgui.ACTION_PLAYER_PLAY), Act(xbmcgui.ACTION_NEXT_ITEM), Act(xbmcgui.ACTION_PREV_ITEM)


def image(name):
    return SimpleNamespace(asTranscodedImageURL=lambda w, h, **kw: 'image://{0}'.format(name))


def episode(index, offset=0, **kw):
    values = dict(
        type='episode',
        title='Episode {0}'.format(index),
        grandparentTitle='A Show',
        parentIndex=Value('1'),
        index=Value(str(index)),
        summary='What happens.',
        duration=Value('2580000'),
        viewOffset=Value(str(offset)),
        originallyAvailableAt=Value('2026-09-01'),
        art=image('art'),
        thumb=image('thumb-{0}'.format(index)),
        defaultArt=image('art'),
        ratingKey=str(index),
        reload=mock.Mock(),
        postPlay=mock.Mock(return_value={}),
    )
    values.update(kw)
    return SimpleNamespace(**values)


def film(title, **kw):
    values = dict(
        type='movie',
        title=title,
        year='1999',
        summary='A film.',
        duration=Value('7200000'),
        viewOffset=Value('0'),
        art=image('art'),
        defaultArt=image(title),
        postPlay=mock.Mock(return_value={}),
    )
    values.update(kw)
    return SimpleNamespace(**values)


class Player:
    """lib.player's PLAYER: what it is playing, and what it was asked to play."""

    def __init__(self):
        self.video_playing, self.audio_playing = [], []
        self.bgmPlaying = self.bgmStarting = False
        self.BGMTask, self.handler = None, None
        self.played = []
        self.stopAndWait = mock.Mock(side_effect=self.stopped)
        self.refuse = None

    def isPlayingVideo(self):
        return self.video_playing.pop(0) if self.video_playing else False

    def isPlayingAudio(self):
        return bool(self.audio_playing)

    def stopped(self):
        self.audio_playing, self.bgmPlaying = [], False

    def playVideoPlaylist(self, queue, **kw):
        if self.refuse:
            raise self.refuse
        self.played.append(('queue', queue, kw))

    def playVideo(self, video, **kw):
        if self.refuse:
            raise self.refuse
        self.played.append(('video', video, kw))


class PostPlayTestCase(KodiTestCase):
    def wait(self, timeout=None):
        """Kodi's waitForAbort(): a second passes per wait, and Kodi quits after 200 of them."""
        self.waits += 1
        self.clock[0] += 1
        return self.waits > 200

    def thread(self, target):
        return SimpleNamespace(start=lambda: self.threads.append(target))

    def setUp(self):
        super().setUp()
        self.player = Player()
        self.clock = [1000.0]
        self.threads = []
        self.waits = 0
        self.monitor = SimpleNamespace(tv_standby=False, waitForAbort=self.wait)
        for target, name, value in (
            (videoplayer.player, 'PLAYER', self.player),
            (videoplayer.util, 'MONITOR', self.monitor),
            (videoplayer, 'time', SimpleNamespace(time=lambda: self.clock[0])),
            (videoplayer, 'threading', SimpleNamespace(Thread=self.thread)),
            (busy.BusyWindow, 'create', mock.Mock()),
            (kodigui.ControlledWindow, 'doClose', mock.Mock()),
            (kodigui.ControlledWindow, 'onAction', mock.Mock()),
            (pnUtil, 'ACCOUNT', SimpleNamespace(ID='1')),
            (util.addonSettings, 'postplayTimeout', 16),
            (util.addonSettings, 'fastBack', False),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = self.win = W.__new__(W)
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.getProperty = lambda key: win.props.get(key, '')
        win.playQueue = win.video = win.prev = win.next = win.playlist = win.handler = None
        win.resume = win.handleBGM = win.postPlayMode = win.earlyAbortRequested = win.postPlayInitialized = False
        win.aborted = True
        win.timeout, win.sessionID, win.lastFocusID, win.lastNonOptionsFocusID = None, 'session', None, None
        win.lastItem = None
        win.passoutProtection = self.clock[0] + videoplayer.PASSOUT_PROTECTION_DURATION_SECONDS
        win._noSpoilers, win.noTitles, win.noResumeImages = 'off', False, False
        win.onDeckListControl, win.relatedListControl, win.rolesListControl = mock.Mock(), mock.Mock(), None
        for name in (
            'windowSetBackground',
            '_setPanelCorners',
            'goHome',
            'openItem',
            'showAudioPlayer',
            'searchButtonClicked',
            'roleClicked',
            'setFocusId',
        ):
            setattr(win, name, mock.Mock())
        self.focus = None
        win.getFocusId = lambda: self.focus


class StartTest(PostPlayTestCase):
    def setUp(self):
        super().setUp()
        self.win.doClose = mock.Mock()
        self.win.video = film('Heat')

    def test_the_play_queue_or_the_video_plays_in_this_session(self):
        heat = self.win.video
        queue = SimpleNamespace(current=lambda: heat)
        self.win.play(resume=True)
        self.win.video, self.win.playQueue = None, queue
        self.win.play()

        self.assertEqual(
            self.player.played,
            [
                ('video', heat, dict(resume=True, force_update=True, session_id='session', handler=None)),
                ('queue', queue, dict(resume=False, session_id='session', handler=None)),
            ],
        )
        self.assertFalse(self.player.startingVideoPlayback)

    def test_another_video_player_is_stopped_first(self):
        self.player.video_playing = [True, True, False]
        active = [[{'playerid': 1}], [{'playerid': 1}], []]
        rpc = SimpleNamespace(Player=SimpleNamespace(GetActivePlayers=lambda: active.pop(0) if active else []))
        with mock.patch.object(videoplayer.kodijsonrpc, 'rpc', rpc):
            self.win.play()

        self.assertTrue(ENV.builtin_called('PlayerControl(Stop)'))
        self.assertEqual(len(self.player.played), 1)

    def test_a_player_that_wont_stop_closes_the_screen(self):
        self.player.isPlayingVideo = lambda: True
        rpc = SimpleNamespace(Player=SimpleNamespace(GetActivePlayers=lambda: [{'playerid': 1}]))
        with mock.patch.object(videoplayer.kodijsonrpc, 'rpc', rpc), mock.patch.object(
            util, 'showNotification'
        ) as notified:
            self.win.play()

        self.assertEqual((self.player.played, self.win.doClose.call_count), ([], 1))
        notified.assert_called_once()

    def test_background_music_is_stopped_first(self):
        self.win.handleBGM = True
        self.player.bgmPlaying, self.player.audio_playing = True, [True]

        self.win.play()

        self.player.stopAndWait.assert_called()
        self.assertEqual(len(self.player.played), 1)

    def test_a_refused_or_failed_start_closes_the_screen(self):
        for error in (DecisionFailure(1, 'no'), RuntimeError('boom')):
            with self.subTest(error=error):
                self.win.doClose.reset_mock()
                self.player.refuse = error

                self.win.play()

                self.win.doClose.assert_called_once_with()
                self.assertFalse(self.player.startingVideoPlayback)


class NextTest(PostPlayTestCase):
    def test_the_play_queues_next_item(self):
        self.win.prev, upcoming = episode(2), episode(3)
        self.win.playlist = SimpleNamespace(current=lambda: upcoming)

        self.win.getHubs()

        self.assertEqual((self.win.next, self.win.props['has.next']), (upcoming, '1'))

    def test_an_episodes_up_next(self):
        upnext = episode(3)
        hub = SimpleNamespace(items=[episode(1), upnext])
        self.win.prev = episode(2, postPlay=mock.Mock(return_value={'tv.upnext': hub}))
        self.win.playlist = SimpleNamespace(current=lambda: self.win.prev)

        self.win.getHubs()

        self.assertIs(self.win.next, upnext)

    def test_a_film_alone_has_nothing_next(self):
        self.win.prev = film('Heat')

        self.win.getHubs()

        self.assertEqual((self.win.next, self.win.props.get('has.next')), (None, None))

    def test_no_answer_closes_the_page(self):
        self.win.doClose = mock.Mock()
        self.win.prev = film('Heat', postPlay=mock.Mock(side_effect=RuntimeError('gone')))

        self.win.getHubs()

        self.win.doClose.assert_called_once_with()


class InfoTest(PostPlayTestCase):
    def test_an_episode_and_the_next(self):
        self.win.prev, self.win.next = episode(2), episode(3)

        self.win.setInfo()

        p = self.win.props
        self.assertEqual(
            [p['info.title'], p['info.summary'], p['next.title'], p['next.subtitle'], p['next.thumb'], p['prev.title']],
            [
                'Episode 3',
                'What happens.',
                'A Show',
                T(32303, 'Season').format('1') + BULLET + T(32304, 'Episode').format('3'),
                'image://thumb-3',
                'A Show',
            ],
        )
        self.assertEqual(
            (p['related.header'], p['info.duration']), (T(32306, 'Related Shows'), util.durationToText(2580000))
        )

    def test_an_unwatched_episodes_spoilers_are_hidden(self):
        self.win.prev, self.win.next = episode(2), episode(3)
        self.win.hideSpoilers = mock.Mock(return_value='unwatched')
        self.win.getThumbnailOpts = mock.Mock(return_value={})
        self.win.noTitles = True

        self.win.setInfo()

        self.assertEqual(
            (self.win.props['info.title'], self.win.props['info.summary']),
            (T(32310, 'S').format('1') + BULLET + T(32311, 'E').format('3'), T(33008, '')),
        )

    def test_a_film(self):
        self.win.prev, self.win.next = film('Heat'), film('Ronin', year='1998')

        self.win.setInfo()

        p = self.win.props
        self.assertEqual(
            [p['next.title'], p['next.subtitle'], p['next.thumb'], p['prev.title'], p['related.header']],
            ['Ronin', '1998', 'image://Ronin', 'Heat', T(32404, 'Related Movies')],
        )


class PageTest(PostPlayTestCase):
    def setUp(self):
        super().setUp()
        for name in ('RelatedPaginator', 'OnDeckPaginator'):
            patcher = mock.patch.object(videoplayer, name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.win.setPostPlayBackground = mock.Mock()
        self.win.fillOnDeck, self.win.fillRelated = mock.Mock(), mock.Mock(return_value=True)

    def test_focus_on_next_and_the_countdown_starts(self):
        upcoming = episode(3, relatedCount='4', sectionOnDeckCount='2')
        playlist = SimpleNamespace(current=lambda: upcoming)

        self.win.postPlay(video=episode(2, relatedCount='4', sectionOnDeckCount='2'), playlist=playlist)

        self.win.setFocusId.assert_called_with(W.NEXT_BUTTON_ID)
        self.assertEqual((self.win.props['post.play'], self.win.postPlayInitialized, len(self.threads)), ('1', True, 1))
        upcoming.reload.assert_called_once()

    def test_stopped_by_hand_no_countdown(self):
        upcoming = episode(3, relatedCount='0', sectionOnDeckCount='0')
        playlist = SimpleNamespace(current=lambda: upcoming)

        self.win.postPlay(
            video=episode(2, relatedCount='0', sectionOnDeckCount='0'), playlist=playlist, stoppedManually=True
        )

        self.win.setFocusId.assert_called_with(W.NEXT_BUTTON_ID)
        self.assertEqual(self.threads, [])

    def test_nothing_next_focus_on_what_played(self):
        self.win.postPlay(video=film('Heat', relatedCount='0', sectionOnDeckCount='0'))

        self.win.setFocusId.assert_called_with(W.PREV_BUTTON_ID)
        self.assertEqual(self.threads, [])


class CountdownTest(PostPlayTestCase):
    def setUp(self):
        super().setUp()
        self.win.prev, self.win.next = episode(2), episode(3)

    def test_runs_out_and_clicks_next(self):
        self.win.startTimer()
        (countdown,) = self.threads
        ticks = iter([1000.0, 1010.0, 1017.0])
        seen = []

        def wait(timeout=None):
            self.clock[0] = next(ticks)
            seen.append(self.win.props.get('countdown'))
            return False

        self.monitor.waitForAbort = wait
        countdown()

        self.assertEqual(seen[1:], ['0', '9'])
        self.assertEqual((self.win.timeout, self.win.props['countdown']), (None, ''))
        self.assertTrue(ENV.builtin_called('SendClick(,{0})'.format(W.NEXT_BUTTON_ID)))

    def test_the_seconds_left_count_down(self):
        # the Modern (2027) theme shows these after "Playing Next"; 'countdown' is the classic theme's ring frame (0-15, rising)
        self.win.startTimer()
        (countdown,) = self.threads
        ticks = iter([1000.0, 1001.0, 1010.0, 1015.5, 1017.0])
        seen = []

        def wait(timeout=None):
            self.clock[0] = next(ticks)
            seen.append(self.win.props.get('countdown.seconds'))
            return False

        self.monitor.waitForAbort = wait
        countdown()

        self.assertEqual(seen[1:], ['16', '15', '6', '1'])
        self.assertEqual(self.win.props['countdown.seconds'], '')

    def test_cancelling_it_clears_the_seconds_left(self):
        self.win.startTimer()
        (countdown,) = self.threads
        seen = []

        def wait(timeout=None):
            seen.append(self.win.props.get('countdown.seconds'))
            if len(seen) == 2:
                self.win.cancelTimer()
            return False

        self.monitor.waitForAbort = wait
        countdown()

        self.assertEqual(seen[1], '16')
        self.assertEqual((self.win.timeout, self.win.props['countdown.seconds']), (None, ''))

    def test_tv_in_standby_cancels_it(self):
        self.win.startTimer()
        self.monitor.tv_standby = True

        self.threads[0]()

        self.assertEqual((self.win.timeout, ENV.builtins), (None, []))

    def test_when_no_countdown_starts(self):
        cases = [
            ('off', lambda: util.setSetting('post_play_auto.1', False)),
            ('standby', lambda: setattr(self.monitor, 'tv_standby', True)),
            ('nothing next', lambda: setattr(self.win, 'next', None)),
            ('passout', lambda: setattr(self.win, 'passoutProtection', self.clock[0] - 1)),
        ]
        for name, arrange in cases:
            with self.subTest(name=name):
                self.setUp()
                arrange()

                self.win.startTimer()

                self.assertEqual((self.threads, self.win.timeout), ([], None))

    def test_passout_protection_spares_a_short_video(self):
        self.win.passoutProtection = self.clock[0] - 1
        self.win.prev = episode(2, duration=Value('600000'))

        self.win.startTimer()

        self.assertEqual((len(self.threads), self.win.timeout), (1, self.clock[0] + 16))


class PageKeysTest(PostPlayTestCase):
    def setUp(self):
        super().setUp()
        self.win.postPlayMode = True
        self.win.doClose, self.win.playVideo = mock.Mock(), mock.Mock()
        self.win.timeout = 2000.0
        self.monitor.tv_standby = True

    def test_any_key_stops_the_countdown_and_counts_as_watching(self):
        self.clock[0] = 5000.0

        self.win.onAction(Act(xbmcgui.ACTION_MOVE_UP))

        self.assertEqual((self.win.timeout, self.monitor.tv_standby), (None, False))
        self.assertEqual(self.win.passoutProtection, 5000.0 + videoplayer.PASSOUT_PROTECTION_DURATION_SECONDS)

    def test_playing_keys(self):
        for action, expected in ((PLAY, mock.call()), (NEXT, mock.call()), (PREV, mock.call(prev=True))):
            with self.subTest(action=action):
                self.win.playVideo.reset_mock()

                self.win.onAction(action)

                self.assertEqual(self.win.playVideo.call_args_list, [expected])

    def test_back_goes_to_the_buttons_then_closes(self):
        self.win.lastFocusID = W.RELATED_LIST_ID
        self.win.onAction(BACK)
        ENV.cond_visibility['ControlGroup(200).HasFocus(0)'] = True
        self.win.onAction(MENU)
        self.win.onAction(BACK)
        self.win.onAction(STOP)

        self.assertEqual(
            self.win.setFocusId.call_args_list, [mock.call(W.OPTIONS_GROUP_ID), mock.call(W.RELATED_LIST_ID)]
        )
        self.assertEqual(self.win.doClose.call_count, 2)

    def test_while_playing_back_or_stop_ask_to_abort(self):
        self.win.postPlayMode = False

        self.win.onAction(STOP)

        self.assertTrue(self.win.earlyAbortRequested)
        self.win.playerPlaybackStarted()
        self.win.doClose.assert_called_once_with()

    def test_clicks(self):
        cases = [
            (W.HOME_BUTTON_ID, 'goHome', mock.call()),
            (W.ONDECK_LIST_ID, 'openItem', mock.call(self.win.onDeckListControl)),
            (W.RELATED_LIST_ID, 'openItem', mock.call(self.win.relatedListControl)),
            (W.PREV_BUTTON_ID, 'playVideo', mock.call(prev=True)),
            (W.PLAYER_STATUS_BUTTON_ID, 'showAudioPlayer', mock.call()),
            (W.SEARCH_BUTTON_ID, 'searchButtonClicked', mock.call()),
        ]
        for control, name, expected in cases:
            with self.subTest(name=name):
                getattr(self.win, name).reset_mock()

                self.win.onClick(control)

                self.assertEqual(getattr(self.win, name).call_args_list, [expected])

    def test_next_while_counting_down_only_stops_the_countdown(self):
        with mock.patch.object(util.addonSettings, 'postplayCancel', True):
            self.win.onClick(W.NEXT_BUTTON_ID)
            counting = self.win.playVideo.call_count
            self.win.onClick(W.NEXT_BUTTON_ID)

        self.assertEqual((counting, self.win.playVideo.call_count), (0, 1))


class PlayOnTest(PostPlayTestCase):
    def setUp(self):
        super().setUp()
        self.win.play = mock.Mock()
        self.win.prev = episode(2)
        self.win.playlist = mock.Mock()
        self.answer = None
        patcher = mock.patch.object(videoplayer.dropdown, 'showDropdown', side_effect=lambda **kw: self.answer)
        self.asked = patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_item_in_progress_asks_resume_or_beginning(self):
        self.win.next = episode(3, offset=600000)
        for answer, resume in (({'key': 'resume'}, True), ({'key': 'play'}, False)):
            with self.subTest(answer=answer):
                self.win.play.reset_mock()
                self.answer = answer

                self.win.playVideo()

                self.win.play.assert_called_once_with(handler=None, resume=resume)
                self.assertIs(self.win.video, self.win.next)

    def test_asked_and_dismissed_nothing_plays(self):
        self.win.next = episode(3, offset=600000)

        self.win.playVideo()

        self.win.play.assert_not_called()

    def test_previous_moves_the_queue_back(self):
        self.win.next = episode(3)

        self.win.playVideo(prev=True)

        self.win.playlist.prev.assert_called_once_with()
        self.assertIs(self.win.video, self.win.prev)
        self.asked.assert_not_called()

    def test_a_play_queue_without_a_next_item_plays_on(self):
        self.win.playVideo()

        self.assertEqual((self.win.playQueue, self.win.video, self.win.aborted), (self.win.playlist, None, False))
        self.win.play.assert_called_once_with(handler=None, resume=False)

    def test_nothing_to_play(self):
        self.win.playlist = None

        self.win.playVideo()

        self.win.play.assert_not_called()


class SessionTest(PostPlayTestCase):
    def test_only_this_sessions_end_closes_it(self):
        self.win.doClose = mock.Mock()

        self.win.sessionEnded(session_id='another')
        self.win.sessionEnded(session_id='session')

        self.win.doClose.assert_called_once_with()

    def test_its_video_window_closing_clears_the_items_cache(self):
        video = mock.Mock()

        self.win.videoWindowClosed(session_id='another', video=video)
        self.win.videoWindowClosed(session_id='session', video=video)

        video.clearCache.assert_called_once_with()

    def test_closing_after_an_abort_stops_playback(self):
        self.win.earlyAbortRequested = True
        self.player.video_playing = [True]
        self.player.close, self.player.stop = mock.Mock(), mock.Mock()
        self.player.handler = mock.Mock()

        self.win.doClose()

        self.player.stop.assert_called_once_with()
        self.assertTrue(self.player.handler.stoppedManually)
        self.player.handler.sessionEnded.assert_called_once_with()
