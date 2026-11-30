# -*- coding: utf-8 -*-
"""
The uno theme's "See more" grids (Plex Uno's): every item behind a Home row's See more pill, in that row's own tile,
under the row's title, with the grid's own caption lines (grid_labels.py). On collection.BoundedGridWindow: a plain grid
beside the sidebar, no sort or filter. A subclass per tile shape, each its own template (see_more.xml.tpl's children).

Such a list runs to hundreds, so it's the library grid's way: every position an empty tile at once (setup()), the items
fetched a chunk at a time, the first where focus starts and the rest as it moves (_requestAround()). A screen's own
poster row (Related, a collection: pagination.RowMaxMixin) opens the poster grid the same way (openRowGrid()).
"""
from __future__ import absolute_import

import threading

from kodi_six import xbmcgui
from plexnet import plexobjects

from lib import util
from . import collection
from . import grid_labels
from . import kodigui
from . import opener
from . import panel_colors
from .mixins.spoilers import SpoilersMixin
from .mixins.tasks import TasksMixin


class SeeMoreWindow(collection.BoundedGridWindow, TasksMixin):
    """A See more grid: its title over the grid (grid.title), and Back from down the grid goes to its first tile
    before it leaves, as the library grid's does."""
    # the background is the colour panel from the focused tile (HubGridWindow), not its art
    BACKGROUND_FOLLOWS_FOCUS = False

    def __init__(self, *args, **kwargs):
        collection.BoundedGridWindow.__init__(self, *args, **kwargs)
        TasksMixin.__init__(self)

    def title(self):
        raise NotImplementedError

    def backToFirst(self):
        """Back while down the grid: to its first tile, True; False at the first, or off the grid."""
        if self.getFocusId() != self.GRID_ID or not self.gridControl:
            return False
        if not self.gridControl.getSelectedPos():
            return False
        self.gridControl.selectItem(0)
        return True

    def onAction(self, action):
        if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU) and self.backToFirst():
            return
        collection.BoundedGridWindow.onAction(self, action)

    def doClose(self):
        TasksMixin.doClose(self)
        collection.BoundedGridWindow.doClose(self)


class HubGridWindow(SeeMoreWindow, SpoilersMixin):
    """A Home row's every item, from its See more pill (HomeWindow.openSeeMore()): the row's whole list from the
    server, in the row's tile shape."""
    CHUNK_SIZE = 60
    # how far past the focused item a chunk is asked for: two rows of six, so the next screenful is there first
    CHUNK_AHEAD = 12
    # the rows' own (HomeWindow.THUMB_POSTER_DIM / THUMB_SQUARE_DIM)
    THUMB_DIM = util.scaleResolution(240, 360)
    FALLBACKS = {
        'movie': 'movie', 'clip': 'movie', 'show': 'show', 'season': 'show', 'episode': 'show',
        'album': 'music', 'artist': 'music', 'track': 'music', 'photo': 'photo', 'playlist': 'movie',
        'collection': 'movie',
    }
    VIDEO_TYPES = ('movie', 'clip', 'show', 'season', 'episode')

    def __init__(self, *args, **kwargs):
        SeeMoreWindow.__init__(self, *args, **kwargs)
        SpoilersMixin.__init__(self)
        self.hub = kwargs.get('hub')
        self.rowTitle = kwargs.get('title') or self.hub.title or ''
        self.base = grid_labels.baseIdentifier(self.hub)
        self.sectionId = kwargs.get('section_id')
        self.total = 0
        self._requested = set()
        self._fillLock = threading.Lock()

    def title(self):
        return self.rowTitle

    def count(self):
        """How many the grid holds: the list's own total (a size-0 request), else what the row holds."""
        try:
            data = self.hub.server.query(self.hub.key, limit=0)
        except Exception as e:
            util.DEBUG_LOG('See more: no count for {0}: {1}', self.hub.key, e)
            return len(self.hub.items)
        total = data.attrib.get('totalSize') if data is not None else None
        return int(total) if total is not None else len(self.hub.items)

    def setup(self):
        self.setProperty('grid.title', self.rowTitle)
        # no group buttons under the title (the credits grid's Cast / Crew)
        self.setBoolProperty('grid.groups', False)
        self.total = self.count()
        kind = self.hub.items[0].TYPE if self.hub.items else None
        fallback = 'script.plex/thumb_fallbacks/{0}.png'.format(self.FALLBACKS.get(kind, 'movie'))
        placeholders = []
        for pos in range(self.total):
            mli = kodigui.ManagedListItem('')
            mli.setProperty('thumb.fallback', fallback)
            mli.setProperty('index', str(pos))
            placeholders.append(mli)
        self.gridControl.reset()
        if not placeholders:
            return
        self.gridControl.addItems(placeholders)
        self.gridControl.selectItem(0)
        self.setFocusId(self.GRID_ID)
        self._requestAround(0)

    def backToFirst(self):
        if SeeMoreWindow.backToFirst(self):
            # the first tiles' chunk, if Back comes from far down
            self._requestAround(0)
            return True
        return False

    def onAction(self, action):
        SeeMoreWindow.onAction(self, action)
        if self.gridControl and self.getFocusId() == self.GRID_ID and action.getId() in collection.MOVE_SET:
            mli = self.gridControl.getSelectedItem()
            pos = self.gridControl.getSelectedPos()
            if mli and pos is not None:
                self._requestAround(pos)
                # `is not None`: an unopened playlist is falsy
                if mli.dataSource is not None:
                    self.updatePanelFrom(mli.dataSource)

    def _requestAround(self, pos):
        for start in set(((pos // self.CHUNK_SIZE) * self.CHUNK_SIZE,
                          (min(pos + self.CHUNK_AHEAD, self.total - 1) // self.CHUNK_SIZE) * self.CHUNK_SIZE)):
            if start in self._requested or start >= self.total:
                continue
            self._requested.add(start)
            self.postpone_simple(self._fetchChunk, start)

    def _fetchChunk(self, start):
        """On a worker: the chunk at start, written into its placeholders."""
        size = min(self.CHUNK_SIZE, self.total - start)
        try:
            items = plexobjects.listItems(self.hub.server, self.hub.key, offset=start, limit=size)
            # episodes' panels in their season's colours (panel_colors.py), before they show; albums' after
            panel_colors.warm(items)
            panel_colors.warmLater(items)
        except Exception as e:
            util.DEBUG_LOG('See more: chunk {0} of {1} failed: {2}', start, self.hub.key, e)
            self._requested.discard(start)
            return
        with self._fillLock:
            for offset, obj in enumerate(items):
                pos = start + offset
                if pos >= self.total:
                    break
                self.fillItem(self.gridControl[pos], obj)
            # the panel's first colours: the tile focus starts on, once its chunk is in
            selected = self.gridControl.getSelectedPos()
            if selected is not None and start <= selected < start + len(items):
                self.updatePanelFrom(items[selected - start])

    def fillItem(self, mli, obj):
        hide = obj.TYPE == 'episode' and self.noTitles and self.hideSpoilers(obj)
        lines = grid_labels.lines(self.base, obj, hide_title=hide)
        mli.dataSource = obj
        mli.setLabel(lines.line1)
        mli.setLabel2(lines.line2)
        mli.setProperty('line3', lines.line3)
        if lines.rating is not None:
            mli.setProperty('rating.image', lines.rating[0])
            mli.setProperty('rating', lines.rating[1])
        mli.setThumbnailImage(self.thumbFor(obj))
        if obj.TYPE == 'photo':
            mli.setProperty('is.photo', '1')
        if obj.TYPE in self.VIDEO_TYPES:
            self.setWatchedInfo(obj, mli)

    def thumbFor(self, obj):
        w, h = self.THUMB_DIM
        if obj.TYPE == 'playlist':
            fallback = 'script.plex/thumb_fallbacks/{0}.png'.format(
                obj.playlistType == 'audio' and 'music' or 'movie')
            return obj.buildComposite(width=w, height=h, media='thumb') or util.standInThumb(fallback)
        if obj.TYPE == 'collection':
            return collection.BoundedGridWindow.thumbFor(self, obj)
        return obj.defaultThumb.asTranscodedImageURL(w, h)

    def itemClicked(self):
        """Opens the tile as its row does (HomeWindow.hubItemClicked(): opener.open())."""
        mli = self.gridControl.getSelectedItem()
        if not mli or mli.dataSource is None:
            return
        self.processCommand(opener.open(mli.dataSource))


class PosterGridWindow(HubGridWindow):
    xmlFile = 'script-plex-see_more_poster.xml'


class Poster3GridWindow(HubGridWindow):
    """The poster grid of three caption lines (episode rows: grid_labels.THREE_LINE_ROWS)."""
    xmlFile = 'script-plex-see_more_poster3.xml'


class SquareGridWindow(HubGridWindow):
    xmlFile = 'script-plex-see_more_square.xml'
    THUMB_DIM = util.scaleResolution(240, 240)


class Ar16x9GridWindow(HubGridWindow):
    """The 16:9 row's card, three to a row: a film shows its art, as in the row; episodes and clips their own thumb,
    16:9 already."""
    xmlFile = 'script-plex-see_more_ar16x9.xml'
    THUMB_DIM = util.scaleResolution(512, 288)
    FALLBACKS = dict(HubGridWindow.FALLBACKS, movie='movie16x9', clip='movie16x9')

    def thumbFor(self, obj):
        if obj.TYPE == 'movie':
            # an empty path never falls back (util.standInThumb())
            return (obj.defaultArt or obj.defaultThumb).asTranscodedImageURL(*self.THUMB_DIM)
        return HubGridWindow.thumbFor(self, obj)


class RowList(object):
    """A screen's own poster row (pre-play's Related and collections, the show and episodes screens' Related:
    pagination.RowMaxMixin) as the hub PosterGridWindow takes: its listing (key, on server), the title its row shows
    and the items it holds (the fallback art is the first's type). No hubIdentifier, so the grid's captions are each
    item type's own (grid_labels)."""
    hubIdentifier = ''

    def __init__(self, server, key, title, items):
        self.server = server
        self.key = key
        self.title = title
        self.items = items


def openRowGrid(window, server, key, title, control):
    """A poster row's "See more" (is.more): its whole list in the poster grid, under the row's title. control: the
    row's list, for the items it holds."""
    items = [mli.dataSource for mli in control if mli.dataSource is not None]
    window.openWindow(PosterGridWindow, hub=RowList(server, key, title, items), title=title)


def hubGridWindow(display_type, base):
    """The grid class for a row of this display type (HomeWindow.getHubDisplayType())."""
    if display_type == 'square':
        return SquareGridWindow
    if display_type == 'ar16x9':
        return Ar16x9GridWindow
    if base in grid_labels.THREE_LINE_ROWS:
        return Poster3GridWindow
    return PosterGridWindow
