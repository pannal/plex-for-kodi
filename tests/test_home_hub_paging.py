# coding=utf-8
"""
Paging through a hub row - lib/windows/home.py.

A row's first page comes with the list of hubs; the next ones come from the hub's key, a moment later. If the
server's list changes in between, asking for exactly the next position skips or repeats the item on the
boundary, so extending asks again for the end of the previous page and the row drops what it already shows.

See test_home_hubs for why abort_requested is set before the import.
"""

from __future__ import absolute_import, unicode_literals

try:
    from unittest import mock
except ImportError:  # py2
    import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import home, kodigui  # noqa: E402
from lib.windows.home import ExtendHubTask, HomeWindow, HUB_PAGE_SIZE  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Value(object):
    """Stands in for a PlexValue."""

    def __init__(self, value):
        self.value = value

    def asInt(self):
        return int(self.value or 0)

    def asBool(self):
        return bool(self.value)

    def __bool__(self):
        return bool(self.value)

    __nonzero__ = __bool__


class Film(object):
    type = 'movie'
    cachable = False

    def __init__(self, title, rating_key):
        self.title = title
        self.ratingKey = rating_key

    def get(self, name, default=None):
        return getattr(self, name, default)


class ServerList(object):
    """The server's list behind a hub's key, sliced the way X-Plex-Container-Start/-Size do."""

    def __init__(self, titles):
        self.films = [Film(t, str(i + 1)) for i, t in enumerate(titles)]

    def page(self, start, size):
        return self.films[start:start + size]


class Hub(object):
    hubIdentifier = 'movie.recentlyadded.1'
    title = 'Recently Added in Movies'
    is_watchlist = False

    def __init__(self, server, first_page):
        self.server = server
        self.items = list(first_page)
        self.offset = Value(0)
        self.size = Value(len(first_page))
        self.more = Value('1')
        self.requests = []

    def reset(self):
        self.offset = Value(0)
        self.size = Value(len(self.items))

    def extend(self, start=None, size=None):
        # what plexlibrary.Hub.extend keeps of a page
        self.requests.append((start, size))
        items = self.server.page(start, size)
        self.offset = Value(start)
        self.size = Value(len(items))
        self.more = Value(start + len(items) < len(self.server.films) and '1' or '')
        return items


class KodiList(object):
    """The part of xbmcgui.ControlList a hub row uses."""

    def __init__(self):
        self.listItems = []
        self.selected = 0

    def addItems(self, items):
        self.listItems.extend(items)

    def addItem(self, item):
        self.listItems.append(item)

    def getListItem(self, pos):
        return self.listItems[pos]

    def removeItem(self, pos):
        del self.listItems[pos]

    def size(self):
        return len(self.listItems)

    def selectItem(self, pos):
        self.selected = pos

    def getSelectedPosition(self):
        return self.selected


class Window(object):
    def __init__(self):
        self.control = KodiList()

    def getControl(self, control_id):
        return self.control


def homeWindow():
    win = HomeWindow.__new__(HomeWindow)
    win.hubControls = [kodigui.ManagedControlList(Window(), 400, 5)]
    win.lastFocusID = 400
    win._anyItemAction = True
    win.backgroundSet = True
    win.spoilerSetting = 'off'
    win.noTitles = False
    win.setProperty = lambda key, value: None
    win.createListItem = lambda obj, wide=False: kodigui.ManagedListItem(obj.title, data_source=obj)
    return win


def titles(control):
    """What the row shows, Kodi's side of it, with the end-of-row item as '+'."""
    return [li.getLabel() or '+' for li in control.control.listItems]


TOP_25 = ['film {0:02d}'.format(i) for i in range(1, 26)]


class HubPagingTest(KodiTestCase):
    def setUp(self):
        super(HubPagingTest, self).setUp()
        self.patches = [
            mock.patch.object(home.plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=True)),
            mock.patch.object(home.plexapp.util, 'INTERFACE', mock.Mock(getRCBaseKey=lambda: 'server')),
            mock.patch.object(home.util, 'getSetting', lambda *a, **k: None),
        ]
        for p in self.patches:
            p.start()
        self.win = homeWindow()
        self.row = self.win.hubControls[0]

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        super(HubPagingTest, self).tearDown()

    def show(self, hub):
        self.win._showHub(hub, identifier='movie.recentlyadded', index=0)

    def extend(self, hub):
        """What happens when the focus reaches the end of the row."""
        ExtendHubTask().setup(hub, self.extended).run()

    def extended(self, hub, items, reselect_pos=None):
        self.win._showHub(hub, hubitems=items, reselect_pos=reselect_pos, identifier='movie.recentlyadded',
                          index=0)

    def test_pages_follow_each_other_without_gaps_or_repeats(self):
        server = ServerList(TOP_25)
        hub = Hub(server, server.page(0, HUB_PAGE_SIZE))
        self.show(hub)
        self.assertEqual(TOP_25[:10] + ['+'], titles(self.row))

        self.extend(hub)
        self.assertEqual(TOP_25[:20] + ['+'], titles(self.row))

        self.extend(hub)
        self.assertEqual(TOP_25, titles(self.row))

    def test_an_item_gone_before_the_next_page_does_not_take_the_boundary_item_with_it(self):
        # the first page was read, then the 4th film left the list: the 11th moved up to 10th
        server = ServerList(TOP_25)
        hub = Hub(server, server.page(0, HUB_PAGE_SIZE))
        self.show(hub)
        del server.films[3]

        self.extend(hub)
        self.assertEqual(TOP_25[:20] + ['film 21', '+'], titles(self.row))

    def test_an_item_added_before_the_next_page_does_not_repeat_the_boundary_item(self):
        server = ServerList(TOP_25)
        hub = Hub(server, server.page(0, HUB_PAGE_SIZE))
        self.show(hub)
        server.films.insert(0, Film('new film', '99'))

        self.extend(hub)
        self.assertEqual(TOP_25[:19] + ['+'], titles(self.row))

    def test_a_last_page_with_nothing_new_ends_the_row(self):
        server = ServerList(TOP_25[:12])
        hub = Hub(server, server.page(0, HUB_PAGE_SIZE))
        self.show(hub)
        del server.films[10:]

        self.extend(hub)
        self.assertEqual(TOP_25[:10], titles(self.row))

    def test_a_short_first_page_is_not_asked_for_before_its_start(self):
        server = ServerList(TOP_25)
        hub = Hub(server, server.page(0, 3))
        self.show(hub)
        self.extend(hub)
        self.assertEqual([(0, 3 + HUB_PAGE_SIZE)], hub.requests)
        self.assertEqual(TOP_25[:13] + ['+'], titles(self.row))
