"""
Next on a playlist's last item, or Previous on its first (pannal/plex-for-kodi PR #320 by Snuffpig, upstream #311).

Both told the server playback had stopped and stopped sending it progress before anything checked there was an item
to go to: nothing came next, the rest of the video went unreported, and its resume point stayed where Next was
pressed. Next and Previous - keys and buttons, PM4K's player and the Modern (2027) theme's - now do nothing at the ends. If an
advance is still declined (the handler's next() or prev() answers False), the dialog and the timelines are restored.
A stop while waiting for a next item that never comes, and the end of the session, clear the wait.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui

from lib import player as libplayer
from lib.windows import seekdialog, seekdialog_modern2027

from .base import KodiTestCase, ensure_plex_interface
from .test_playback_transitions import Dialog, Playback


class Action:
    """Kodi's Action compares equal to its ID."""

    def __init__(self, actionId):
        self.actionId = actionId

    def getId(self):
        return self.actionId

    def getButtonCode(self):
        return 0

    def __eq__(self, other):
        return self.actionId == (other.getId() if isinstance(other, Action) else other)

    def __hash__(self):
        return hash(self.actionId)


def playlist(pos, count=2):
    ensure_plex_interface()
    from plexnet import playlist as plexPlaylist

    items = plexPlaylist.LocalPlaylist([SimpleNamespace(ratingKey=str(n)) for n in range(count)], mock.Mock())
    items.pos = pos
    return items


class Reporting(Dialog):
    """The harness dialog, its stop timeline as the real one: it stops the progress reports."""

    timeKeeper = None

    def sendTimeline(self, **kwargs):
        self.handler.ignoreTimelines = True


class HandlerTest(KodiTestCase):
    def test_has_next_and_has_prev_answer_without_moving(self):
        handler = Playback().handler
        for pos, hasNext, hasPrev in ((0, True, False), (1, False, True)):
            with self.subTest(pos=pos):
                handler.playlist = playlist(pos)
                self.assertEqual((handler.hasNext(), handler.hasPrev()), (hasNext, hasPrev))
                self.assertEqual(handler.playlist.pos, pos)
        handler.playlist = playlist(0, count=1)
        self.assertEqual((handler.hasNext(), handler.hasPrev()), (False, False))
        handler.playlist = None
        self.assertEqual((handler.hasNext(), handler.hasPrev()), (False, False))
        handler.playlist = playlist(0)
        handler.terminated = True
        self.assertEqual((handler.hasNext(), handler.hasPrev()), (False, False))

    def test_a_declined_advance_restores_the_dialog_and_the_reports(self):
        for action, pos in (('next', 1), ('prev', 0)):
            with self.subTest(action):
                p = Playback()
                p.playerObject = None
                handler = p.handler
                handler.playlist = playlist(pos)
                dialog = handler.dialog = Reporting(handler)
                dialog.prepareNewPlayback(queuing_next=action == 'next', ignore_tick=True, ignore_input=True)
                self.assertTrue(handler.ignoreTimelines)
                p.playerAction(action)
                self.assertEqual((handler.queuingNext, handler.queuingSpecific, handler.ignoreTimelines),
                                 (False, False, False))
                self.assertEqual((dialog._ignoreTick, dialog._ignoreInput), (False, False))

    def test_a_cancelled_version_choice_keeps_the_playing_item(self):
        from plexnet.serverdecision import DecisionFailure
        from lib import version_tv

        for action, pos in (('next', 0), ('prev', 1), ('playAt', 0)):
            with self.subTest(action):
                p = Playback()
                p.bgmPlaying = False
                playing = p.playerObject = object()
                handler = p.handler
                handler.playlist = playlist(pos, count=3)
                # a TV queue resolves each episode's file first; Back on its "saved version unavailable" picker
                handler.playlist.versionQueue = True
                dialog = handler.dialog = Reporting(handler)
                dialog.syncTimeKeeper = mock.Mock()  # the item playing on keeps its time keeper
                if action != 'playAt':
                    dialog.prepareNewPlayback(queuing_next=action == 'next', ignore_tick=True, ignore_input=True)
                cancelled = DecisionFailure('cancelled', 'Playback cancelled')
                with mock.patch.object(version_tv, 'prepare', side_effect=cancelled):
                    p.playerAction(action, **({'pos': 2} if action == 'playAt' else {}))
                self.assertEqual(handler.playlist.pos, pos)
                self.assertIs(p.playerObject, playing)
                self.assertIs(handler.seeking, handler.NO_SEEK)
                self.assertEqual((handler.queuingNext, handler.queuingSpecific, handler.ignoreTimelines),
                                 (False, False, False))
                self.assertEqual((dialog._ignoreTick, dialog._ignoreInput), (False, False))

    def test_a_stop_while_waiting_for_a_next_item_that_never_comes_ends_the_wait(self):
        p = Playback()
        p.video = SimpleNamespace(clearCache=lambda: None, isExtra=False)
        handler = p.handler
        handler.playlist = playlist(1)
        handler.queuingNext = True
        handler.onPlayBackStopped()
        self.assertFalse(handler.queuingNext)

    def test_the_session_ending_ends_the_wait(self):
        handler = Playback().handler
        handler.queuingNext = handler.queuingSpecific = True
        handler.sessionEnded()
        self.assertEqual((handler.queuingNext, handler.queuingSpecific), (False, False))


class SeekDialogTest(KodiTestCase):
    CLASSES = (seekdialog.SeekDialog, seekdialog_modern2027.Modern2027SeekDialog)

    def dialog(self, cls, pos):
        d = cls.__new__(cls)
        d.__dict__.update(
            _ignoreInput=False,
            _ignoreTick=False,
            _lastAction=None,
            idleTime=None,
            _seeking=False,
            _applyingSeek=False,
            _playerNativePPIActive=False,
            _playerDebugActive=False,
            _currentMarker=None,
            _focusArrived=None,
            _handledClickAt=None,
            timeKeeper=None,
        )
        d.handler = SimpleNamespace(playlist=playlist(pos), terminated=False, queuingNext=False,
                                    queuingSpecific=False, ignoreTimelines=False)
        d.handler.hasNext = lambda: libplayer.SeekPlayerHandler.hasNext(d.handler)
        d.handler.hasPrev = lambda: libplayer.SeekPlayerHandler.hasPrev(d.handler)
        d.handler.player = mock.Mock()
        for name in ('resetTimeout', 'hideOSD', 'showOSD', 'setFocusId', 'setProperty', 'resetAutoSeekTimer'):
            setattr(d, name, mock.Mock())
        d.sendTimeline = mock.Mock()
        d.getProperty = mock.Mock(return_value='')
        d.getFocusId = mock.Mock(return_value=0)
        d.osdVisible = mock.Mock(return_value=True)
        d.scanAction = mock.Mock(return_value=False)
        return d

    def assertAdvances(self, d, action):
        d.handler.player.trigger.assert_called_once_with('action', action=action)
        d.sendTimeline.assert_called()

    def assertStays(self, d):
        d.handler.player.trigger.assert_not_called()
        d.sendTimeline.assert_not_called()
        self.assertEqual((d.handler.queuingNext, d._ignoreTick), (False, False))

    def test_the_next_and_previous_keys(self):
        for cls in self.CLASSES:
            for key, action, end, middle in ((xbmcgui.ACTION_NEXT_ITEM, 'next', 1, 0),
                                             (xbmcgui.ACTION_PREV_ITEM, 'prev', 0, 1)):
                with self.subTest(cls=cls.__name__, action=action), \
                        mock.patch.object(seekdialog.kodigui.BaseDialog, 'onAction'):
                    d = self.dialog(cls, end)
                    d.onAction(Action(key))
                    self.assertStays(d)
                    d = self.dialog(cls, middle)
                    d.onAction(Action(key))
                    self.assertAdvances(d, action)

    def test_the_next_and_previous_buttons(self):
        cls = seekdialog.SeekDialog  # the Modern (2027) theme's player has none: its queue row plays an item (playAt)
        for button, action, end, middle in ((cls.NEXT_BUTTON_ID, 'next', 1, 0), (cls.PREV_BUTTON_ID, 'prev', 0, 1)):
            with self.subTest(action=action):
                d = self.dialog(cls, end)
                d.onClick(button)
                self.assertStays(d)
                d = self.dialog(cls, middle)
                d.onClick(button)
                self.assertAdvances(d, action)
