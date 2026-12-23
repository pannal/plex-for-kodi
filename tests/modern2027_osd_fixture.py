"""
A real modern-2027-theme video OSD (lib/windows/seekdialog_modern2027.py), built as the player builds it but never shown, with a
player and a playback handler that record what the OSD asks of them. Kodi's info labels and visibility conditions
come from the kodistubs environment (ENV).
"""

import time
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV
from plexnet import plexapp, plexobjects
from plexnet.signalsmixin import SignalsMixin

from lib import player as playerModule
from lib import util
from lib.windows import kodigui, seekdialog, seekdialog_modern2027

WINDOW_ID = 0x10000 + 13001  # the id Kodi gives the OSD, as tests/test_osd.py has it

from .base import ensure_plex_interface

PLAYING, PAUSED, STOPPED = 'playing', 'paused', 'stopped'
OSD_VISIBLE = 'Control.IsVisible(801)'


class Player:
    """The player as the OSD sees it: its state, its position (seconds) and what it was told to do."""

    STATE_PLAYING, STATE_PAUSED, STATE_STOPPED = PLAYING, PAUSED, STOPPED

    def __init__(self, size=4_000_000_000):
        self.playState = PLAYING
        self.position = 0.0
        self.isExternal = False
        part = SimpleNamespace(id=5, duration=SimpleNamespace(asInt=lambda: 1_600_000))
        self.playerObject = SimpleNamespace(
            startOffset=0,
            media=SimpleNamespace(parts=[part]),
            # the server's preview picture at an offset, until the preview index is downloaded
            getBifUrl=lambda offset: 'http://pms.invalid/library/parts/5/indexes/sd/{0}'.format(offset),
        )
        self.video = SimpleNamespace(
            server=SignalsMixin(), mediaChoice=SimpleNamespace(part=SimpleNamespace(size=size))
        )
        self.told = []

    def getTime(self):
        return self.position

    def pause(self):
        self.told.append('pause')
        self.playState = PAUSED if self.playState == PLAYING else PLAYING

    def control(self, command):
        self.told.append(command)
        self.playState = {'play': PLAYING, 'pause': PAUSED}.get(command, self.playState)

    def stop(self):
        self.told.append('stop')

    def stopAndWait(self):
        self.told.append('stopAndWait')

    def trigger(self, signal, **kwargs):
        self.told.append((signal, kwargs))


class Action:
    """A key press as Kodi hands it over: compares equal to its action ID."""

    def __init__(self, action_id, button=0):
        self.action_id = action_id
        self.button = button

    def getId(self):
        return self.action_id

    def getButtonCode(self):
        return self.button

    def __eq__(self, other):
        return self.action_id == (other.getId() if isinstance(other, Action) else other)

    # Kodi 22 RC1 routes Action inequality through the equality handler as well.
    __ne__ = __eq__

    def __hash__(self):
        return hash(self.action_id)


def marker(kind, start, end, final=False, ident=1):
    """A marker as the server lists it on a video."""
    attrs = {
        'id': str(ident),
        'type': kind,
        'startTimeOffset': str(start),
        'endTimeOffset': str(end),
        'final': '1' if final else '0',
    }
    return plexobjects.PlexObject(ElementTree.Element('Marker', attrs))


class Control:
    """A bar, cap or picture control: where it was put and how full it was set."""

    def __init__(self, y=0):
        self.y = y
        self.position = None
        self.width = None
        self.percents = []

    def getY(self):
        return self.y

    def setPosition(self, x, y):
        self.position = (x, y)

    def setWidth(self, width):
        self.width = width

    def setPercent(self, percent):
        self.percents.append(percent)


class Row:
    """A card row (kodigui.ManagedControlList) as the OSD fills it."""

    def __init__(self):
        self.items = []

    def reset(self):
        self.items = []

    def addItems(self, items):
        self.items.extend(items)


class Clock:
    """time, as the OSD's modules see it: time() is now, the rest is the real module's."""

    def __init__(self, now=1_000_000.0):
        self.now = now

    def time(self):
        return self.now

    def monotonic(self):
        return self.now

    def __getattr__(self, name):
        return getattr(time, name)


class Playlist(SignalsMixin):
    """A play queue as the OSD sees it: whether there's a next item, its repeat and shuffle, what it was told."""

    def __init__(self, has_next=True):
        super().__init__()
        self.next = has_next
        self.isRepeat = self.isRepeatOne = self.isShuffled = False
        self.setRepeat, self.setShuffle, self.refresh = mock.Mock(), mock.Mock(), mock.Mock()

    def hasNext(self):
        return self.next


def handler(player, duration=1_600_000, playlist=None):
    return SimpleNamespace(
        player=player,
        playlist=playlist,
        useAlternateSeek=False,
        pausedForSeek=False,
        seekBackTo=None,
        seekBackToDone=False,
        seekOnStart=None,
        waitingForSOS=False,
        stoppedManually=False,
        endedManually=False,
        queuingNext=False,
        unPauseAfterSeek=False,
        ignoreTimelines=False,
        currentDuration=lambda: duration,
        hasNext=mock.Mock(return_value=False),
        hasPrev=mock.Mock(return_value=False),
        seek=mock.Mock(),
        updateNowPlaying=mock.Mock(),
    )


class OsdTestMixin:
    """For a KodiTestCase: self.osd(...) builds the OSD; self.player and self.handler are what it plays through."""

    def setUpOsd(self):
        ensure_plex_interface()
        app = SignalsMixin()
        app.nowplayingmanager = mock.Mock()
        for target, name, value in (
            (plexapp.util, 'APP', app),
            # syncTimeKeeper()'s once-a-second timer: never a real thread here
            (plexapp.util, 'RepeatingCounterTimer', mock.Mock(side_effect=lambda *a, **k: mock.Mock(ticks=0))),
            (plexapp, 'ACCOUNT', SimpleNamespace(hasPlexPass=lambda: True)),
            (playerModule, 'PLAYER', SignalsMixin()),
            (util, 'MONITOR', mock.Mock(tv_standby=False)),
            # the native window's id, which the stubs only set once Kodi shows it
            (kodigui.xbmcgui.Window, 'windowId', WINDOW_ID),
            # Kodi's own handling of an action the OSD passes on
            (kodigui.xbmcgui.Window, 'onAction', lambda window, action: self.passedOn.append(action.getId())),
        ):
            self.patch(target, name, value)
        self.passedOn = []

    def patch(self, target, name, value):
        patcher = mock.patch.object(target, name, value, create=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def osd(self, duration=1_600_000, playlist=None, **player):
        self.player = Player(**player)
        self.handler = handler(self.player, duration, playlist)
        dialog = seekdialog_modern2027.Modern2027SeekDialog.create(show=False, handler=self.handler)
        dialog._winID = WINDOW_ID
        self.addCleanup(dialog.doClose, delete=True)
        return dialog

    def showing(self, visible=True):
        ENV.cond_visibility[OSD_VISIBLE] = visible

    def ready(self, dialog):
        """What onFirstInit() gives the OSD once Kodi shows it: its bar controls, and initialized."""
        dialog.seekbarControl, dialog.positionControl, dialog.cacheControl = Control(), Control(), Control()
        dialog._barWidths = {}
        dialog._barCaps = {dialog.positionControl: Control(), dialog.cacheControl: Control()}
        dialog.bifImageControl, dialog.selectionIndicator = Control(y=700), Control(y=990)
        dialog._markerY, dialog._bifY = 990, 700
        # the card rows: the chapters' and the play queue's
        dialog.bigSeekControl, dialog.queueControl = Row(), Row()
        dialog.initialized = True
        return dialog

    def clock(self, now=1_000_000.0):
        """Stops the OSD's clock at now; move it on with clock.now."""
        clock = Clock(now)
        self.patch(seekdialog_modern2027, 'time', clock)
        self.patch(seekdialog, 'time', clock)
        return clock
