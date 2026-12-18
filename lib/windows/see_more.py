# -*- coding: utf-8 -*-
"""
The Modern (2027) theme's "See more" grids (Plex Uno's): every item behind a Home row's See more pill, in that row's own tile,
under the row's title, with the grid's own caption lines (grid_labels.py). On collection.BoundedGridWindow: a plain grid
beside the sidebar, no sort or filter. A subclass per tile shape, each its own template (see_more.xml.tpl's children).

Such a list runs to hundreds, so it's the library grid's way: every position an empty tile at once (setup()), the items
fetched a chunk at a time, the first where focus starts and the rest as it moves (_requestAround()).
"""
from __future__ import absolute_import

import threading

from kodi_six import xbmcgui
from plexnet import plexobjects

from lib import util, version_groups
from lib.util import T
from . import collection
from . import credits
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


def _containerTotal(items):
    """Total item count reported by the server on a chunk's container, or 0 when absent."""
    container = getattr(items, 'container', None)
    if container is None and items:
        container = getattr(items[0], 'container', None)
    total = getattr(container, 'totalSize', None) if container is not None else None
    if not total:
        return 0
    try:
        return total.asInt() if hasattr(total, 'asInt') else int(total)
    except (TypeError, ValueError):
        return 0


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
        self._fallback = ''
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

    def _fallbackImage(self):
        kind = self.hub.items[0].TYPE if self.hub and self.hub.items else None
        return 'script.plex/thumb_fallbacks/{0}.png'.format(self.FALLBACKS.get(kind, 'movie'))

    def _placeholder(self, pos):
        mli = kodigui.ManagedListItem('')
        mli.setProperty('thumb.fallback', getattr(self, '_fallback', '') or self._fallbackImage())
        mli.setProperty('index', str(pos))
        return mli

    def setup(self):
        self.setProperty('grid.title', self.rowTitle)
        # no group buttons under the title (the credits grid's Cast / Crew)
        self.setBoolProperty('grid.groups', False)
        self.total = self.count()
        area = version_groups.area_for(self.hub, self.isResumeRow(getattr(self.hub, 'hubIdentifier', '')))
        self.versionPages = (version_groups.PagedCards(self.total)
                             if area and version_groups.enabled(self.hub.items, area) else None)
        self._fallback = self._fallbackImage()
        placeholders = [self._placeholder(pos) for pos in range(self.total)]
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
        if not self.total:
            return
        pages = getattr(self, 'versionPages', None)
        if pages:
            # a chunk being written (_fetchChunk()) can shorten positions
            with self._fillLock:
                if 0 <= pos < len(pages.positions):
                    pos = pages.positions[pos]
        for start in set(((pos // self.CHUNK_SIZE) * self.CHUNK_SIZE,
                          (min(pos + self.CHUNK_AHEAD, self.total - 1) // self.CHUNK_SIZE) * self.CHUNK_SIZE)):
            if start in self._requested or start >= self.total:
                continue
            self._requested.add(start)
            self.postpone_simple(self._fetchChunk, start)

    def _fetchChunk(self, start):
        """On a worker: the chunk at start, written into its placeholders."""
        try:
            # Always request a full CHUNK_SIZE so servers without an upfront total (e.g. Jellyfin
            # /Items/Latest) advance past their initial window and return every item for this chunk.
            items = plexobjects.listItems(self.hub.server, self.hub.key, offset=start, limit=self.CHUNK_SIZE)
            # episodes' panels in their season's colours (panel_colors.py), before they show; albums' after
            panel_colors.warm(items)
            panel_colors.warmLater(items)
        except Exception as e:
            util.DEBUG_LOG('See more: chunk {0} of {1} failed: {2}', start, self.hub.key, e)
            self._requested.discard(start)
            return
        container_total = _containerTotal(items)
        grew = False
        selected = None
        with self._fillLock:
            if container_total > self.total:
                pages = getattr(self, 'versionPages', None)
                first = len(pages.positions) if pages else self.total
                extra = [self._placeholder(pos) for pos in range(first, first + container_total - self.total)]
                if pages:
                    pages.entries.extend([None] * len(extra))
                self.gridControl.addItems(extra, preserve_selection=True)
                self.total = container_total
                grew = True
            pages = getattr(self, 'versionPages', None)
            if pages:
                visible = pages.update(start, items)
                if len(visible) != len(pages.entries) or len(visible) != len(self.gridControl):
                    items, start = visible, 0
                    # an earlier page can split a group again: the grid grows back as well as shrinks
                    size = len(self.gridControl)
                    if len(items) > size:
                        self.gridControl.addItems([self._placeholder(pos) for pos in range(size, len(items))],
                                                  preserve_selection=True)
                    for index in range(len(self.gridControl) - 1, len(items) - 1, -1):
                        self.gridControl.removeItem(index, reselect=False)
            for offset, obj in enumerate(items):
                pos = start + offset
                if pos >= self.total:
                    break
                if obj is not False:
                    if not pages or self.gridControl[pos].dataSource is not obj:
                        self.fillItem(self.gridControl[pos], obj)
                elif pages and self.gridControl[pos].dataSource is not None:
                    self.gridControl.replaceItem(pos, self._placeholder(pos))
            # the panel's first colours: the tile focus starts on, once its chunk is in
            selected = self.gridControl.getSelectedPos()
            if selected is not None and start <= selected < start + len(items) and items[selected - start] is not False:
                self.updatePanelFrom(items[selected - start])
        if grew and selected is not None:
            self._requestAround(selected)

    def fillItem(self, mli, obj):
        hide = obj.TYPE == 'episode' and self.noTitles and self.hideSpoilers(obj)
        lines = grid_labels.lines(self.base, obj, hide_title=hide)
        mli.dataSource = obj
        mli.setLabel(lines.line1)
        mli.setLabel2(lines.line2)
        mli.setProperty('line3', lines.line3)
        # a tile is refilled with another card when a group changes: no rating left from that one
        rating = lines.rating if lines.rating is not None else ('', '')
        mli.setProperty('rating.image', rating[0])
        mli.setProperty('rating', rating[1])
        self._applyThumb(mli, obj)
        if obj.TYPE == 'photo':
            mli.setProperty('is.photo', '1')
        if obj.TYPE in self.VIDEO_TYPES:
            # setWatchedInfo() only sets what is true: the tile's last card's tick and count would stay
            mli.setBoolProperty('watched', False)
            mli.setProperty('unwatched.count', '')
            mli.setBoolProperty('unwatched.count.large', False)
            self.setWatchedInfo(obj, mli)

    def _applyThumb(self, mli, obj):
        mli.setThumbnailImage(self.thumbFor(obj))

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
    """The 16:9 row's card, three to a row: a film, show, season or episode as its row draws it
    (SpoilersMixin.wideArt(), as HomeWindow._showHub() with_art), not its poster cropped to 16:9 (an episode's default
    thumb is its season's or show's poster); clips their own thumb, 16:9 already."""
    xmlFile = 'script-plex-see_more_ar16x9.xml'
    THUMB_DIM = util.scaleResolution(512, 288)
    ART_TYPES = ('movie', 'show', 'season', 'episode')
    FALLBACKS = dict(HubGridWindow.FALLBACKS, **{kind: 'movie16x9' for kind in ART_TYPES + ('clip',)})

    def _applyThumb(self, mli, obj):
        if obj.TYPE in self.ART_TYPES:
            image, opts = self.wideArt(obj, self.hub.hubIdentifier)
            mli.setThumbnailImage(image.asTranscodedImageURL(*self.THUMB_DIM, **opts))
            poster_fallback = self.wideArtPosterFallback(obj, image, self.hub.hubIdentifier)
            mli.setProperty(
                'thumb.poster_fallback',
                poster_fallback.asTranscodedImageURL(*self.THUMB_DIM) if poster_fallback else '',
            )
            return
        mli.setThumbnailImage(HubGridWindow.thumbFor(self, obj))
        mli.setProperty('thumb.poster_fallback', '')

    def thumbFor(self, obj):
        if obj.TYPE in self.ART_TYPES:
            # an empty path never falls back (util.standInThumb())
            image, opts = self.wideArt(obj, self.hub.hubIdentifier)
            return image.asTranscodedImageURL(*self.THUMB_DIM, **opts)
        return HubGridWindow.thumbFor(self, obj)


class GroupPaginator(collection.BoundedGridPaginator):
    """The group shown (CreditsGridWindow.groupItems), whole: it's in memory, and paging it - a boundary item at the
    60th, the next page loaded with the grid back at its top - reads as the grid wrapping round. The tile is all
    createListItem()'s - no watch state on top."""
    def __init__(self, control, parent_window, leaf_count):
        collection.BoundedGridPaginator.__init__(self, control, parent_window=parent_window, leaf_count=leaf_count)
        self.initialPageSize = max(leaf_count, 1)

    def getData(self, offset, amount):
        return self.parentWindow.groupItems[offset:offset + amount]

    def createListItem(self, data):
        return self.parentWindow.createListItem(data)

    def prepareListItem(self, data, mli):
        pass


class CreditsGridWindow(SeeMoreWindow):
    """A film's or show's every credit, Cast or Crew, from its Cast & Crew row's "See more" tile
    (RolesMixin.seeMoreCredits()): the list the row was filled from (credits.cachedForItem()), so nothing is asked
    for. Its tile is the row's own (includes/role_tile.xml.tpl); a button per group over the grid (see_more.xml.tpl's
    grouplist 910)."""
    xmlFile = 'script-plex-see_more_credits.xml'
    # the rows' own (preplay.py, subitems.py)
    ROLES_DIM = util.scaleResolution(334, 334)
    GROUP_BUTTON_IDS = (911, 912, 913, 914)

    def __init__(self, *args, **kwargs):
        SeeMoreWindow.__init__(self, *args, **kwargs)
        self.item = kwargs.get('item')
        # the group shown, an index
        self.group = 0
        self._groups = []
        self.groupItems = []

    def title(self):
        return u'{0}'.format(self.item.title or '')

    def setup(self):
        # the film's or show's own art, as the screen it came from shows it
        self.updateBackgroundFrom(self.item)
        self.setProperty('grid.title', self.title())
        itemCredits = credits.cachedForItem(self.item)
        groups = [(T(32419, 'Cast'), itemCredits.cast), (T(35166, 'Crew'), itemCredits.crew)]
        self._groups = [group for group in groups if group[1]][:len(self.GROUP_BUTTON_IDS)]
        self.setBoolProperty('grid.groups', bool(self._groups))
        self.showGroup(0)
        self.setFocusId(self.GRID_ID)

    def showGroup(self, index):
        """The group's items in the grid, from its first."""
        self.group = index
        self.labelGroupButtons()
        self.groupItems = self._groups[index][1] if self._groups else []
        self.paginator = GroupPaginator(self.gridControl, parent_window=self, leaf_count=len(self.groupItems))
        if not self.groupItems:
            self.gridControl.reset()
            return
        self.paginator.paginate()
        self.gridControl.selectItem(0)

    def labelGroupButtons(self):
        """"Cast (9)", the group shown in the sidebar's active orange, as the Filmography screen's type buttons are
        labelled; '' hides a button."""
        for i in range(len(self.GROUP_BUTTON_IDS)):
            label = ''
            if i < len(self._groups):
                label = u'{0} ({1})'.format(self._groups[i][0], len(self._groups[i][1]))
                if i == self.group:
                    label = u'[COLOR FFE5A00D]{0}[/COLOR]'.format(label)
            self.setProperty('group.{0}.label'.format(i), label)

    def createListItem(self, role):
        """The row's tile (RolesMixin.fillCreditsRow()): the name, and the character or job."""
        return kodigui.ManagedListItem(role.tag, role.role or util.TRANSLATED_ROLES[role.translated_role],
                                       thumbnailImage=role.thumb.asTranscodedImageURL(*self.ROLES_DIM),
                                       data_source=role)

    def itemMenu(self):
        """A credit has no item menu."""
        pass

    def itemClicked(self):
        """The person screen, as from the row (RolesMixin.roleClicked())."""
        mli = self.gridControl.getSelectedItem()
        if not mli or mli.dataSource is None:
            return
        self.processCommand(opener.open(mli.dataSource, context=self))

    def onClick(self, controlID):
        if controlID in self.GROUP_BUTTON_IDS:
            index = self.GROUP_BUTTON_IDS.index(controlID)
            if index < len(self._groups) and index != self.group:
                self.showGroup(index)
            return
        SeeMoreWindow.onClick(self, controlID)


def hubGridWindow(display_type, base):
    """The grid class for a row of this display type (HomeWindow.getHubDisplayType())."""
    if display_type == 'square':
        return SquareGridWindow
    if display_type == 'ar16x9':
        return Ar16x9GridWindow
    if base in grid_labels.THREE_LINE_ROWS:
        return Poster3GridWindow
    return PosterGridWindow
