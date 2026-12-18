"""
A HomeWindow drawing real rows without Kodi: three row slots (ManagedControlLists over a stand-in for Kodi's list
control), rows and films as the server would list them, Home and a film library, and the background queue recorded
instead of run. Shared by the Home row tests.
"""

import threading
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from lib import backgroundthread, util  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

SLOTS = 3


class Value(str):
    def asInt(self):
        return int(self or 0)

    def asFloat(self):
        return float(self or 0)

    def asBool(self):
        return self not in ('', '0')


class NativeList:
    """Kodi's list control: its items and which is selected."""

    def __init__(self, control_id):
        self.controlID, self.items, self.selected = control_id, [], 0

    def getId(self):
        return self.controlID

    def addItems(self, items):
        self.items.extend(items)

    def addItem(self, item):
        self.items.append(item)

    def removeItem(self, pos):
        del self.items[pos]

    def reset(self):
        self.items, self.selected = [], 0

    def getSelectedPosition(self):
        return self.selected

    def selectItem(self, pos):
        self.selected = pos

    def getListItem(self, pos):
        return self.items[pos]


class Item(SimpleNamespace):
    cachable = False

    def get(self, key, default=None):
        return getattr(self, key, default)


def film(n):
    image = SimpleNamespace(asTranscodedImageURL=lambda w, h, **kw: 'image://film-{0}'.format(n))
    return Item(
        type='movie',
        ratingKey=str(n),
        title='Film {0}'.format(n),
        defaultTitle='Film {0}'.format(n),
        year=Value('2001'),
        defaultThumb=image,
        defaultArt=image,
        art=image,
        thumb=image,
        isWatched=False,
        isPlayed=False,
        viewOffset=Value('0'),
        duration=Value('6000000'),
    )


class Hub:
    def __init__(self, identifier, title, items=(), more=False, random='', key=None):
        self.hubIdentifier, self.title, self.items = identifier, title, list(items)
        self.more, self.random, self.key = Value('1' if more else ''), random, key
        self.size = Value(len(self.items))
        self.is_watchlist = False

    def getCleanHubIdentifier(self, is_home=False):
        return self.hubIdentifier

    def reset(self):
        pass

    def extend(self, start=0, size=None):
        return [film(n) for n in (9, 8)]

    def __repr__(self):
        return self.hubIdentifier


HOME = SimpleNamespace(key=None, type='home', title='Home', server=SimpleNamespace(DEFER_HUBS=False))
FILMS = SimpleNamespace(key='3', type='movie', title='Films', server=SimpleNamespace(DEFER_HUBS=False))


def rows(*hubs, identifier=None):
    listed = home.HubsList(hubs).init()
    listed.identifier = identifier
    return listed


class RowsTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.queued = []
        for target, name, value in (
            (
                plexapp,
                'SERVERMANAGER',
                SimpleNamespace(selectedServer=SimpleNamespace(hasHubs=lambda: True, uuid='server-uuid')),
            ),
            (backgroundthread.BGThreader, 'addTask', self.queued.append),
            (backgroundthread.BGThreader, 'moveToFront', mock.Mock()),
            (plexapp, 'ACCOUNT', SimpleNamespace(ID='1')),
            (util, 'HUB_ITEM_STATES', {}),
            (kodigui.BaseFunctions, 'lastWinID', 13001),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win._winID = 13001
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.getProperty = lambda key: win.props.get(key, '')
        self.natives = {400 + i: NativeList(400 + i) for i in range(SLOTS)}
        win.getControl = self.natives.__getitem__
        win.hubControls = [kodigui.ManagedControlList(win, 400 + i, 5) for i in range(SLOTS)]
        win.lock = threading.RLock()
        win.tasks, win.sectionHubs, win.hubSettings, win.allSections, win.availableHubs = [], {}, {}, {}, {}
        win.updateHubs, win.lastFocusID, win._anyItemAction, win.backgroundSet = {}, None, False, False
        win._noSpoilers, win.noTitles, win.noResumeImages = 'off', False, False
        win.hasRail = win.hasHero = False
        win._lastSelectedItem, win.lastSection, win.wantedSections = None, HOME, None
        win.sectionList = [SimpleNamespace(dataSource=HOME), SimpleNamespace(dataSource=FILMS)]
        win.updateBackgroundFrom = mock.Mock(return_value=False)
        win.storeLastBG = lambda: None
        win.getFocusId = lambda: 0
        win._refreshCrossSectionSources = mock.Mock()

    def labels(self, slot):
        return [mli.getLabel() for mli in self.win.hubControls[slot]]

    def selected(self, slot):
        return self.natives[400 + slot].selected

    def fetches(self):
        return [(type(task), task.section) for task in self.queued if hasattr(task, 'section')]

    def extends(self):
        return [
            (task.hub, task.size, task.reselect_pos) for task in self.queued if isinstance(task, home.ExtendHubTask)
        ]
