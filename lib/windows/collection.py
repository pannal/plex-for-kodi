# -*- coding: utf-8 -*-
"""
The Modern (2027) theme's Collection and folder screens (Plex Uno's): a bounded grid beside the sidebar - a collection's members
under its title or clear logo, summary, meta line and Play/Shuffle (CollectionWindow), or a folder's contents
(SubDirWindow; SubDirAr16x9Window for an Other Videos section's, in its 16:9 tiles). No sort, filter or view type: those
are the library grid's. PM4K's themes open both in the library grid (opener.collectionClicked(),
LibraryWindow.showPanelClicked()).
"""
from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import util
from lib.util import T
from . import info
from . import itemmenu
from . import kodigui
from . import pagination
from . import panel_colors
from . import preplay
from . import windowutils
from .mixins.common import CommonMixin
from .mixins.watchlist import autoRemoveFromWatchlist

# moves that can land the grid's selection on a paginator boundary item
MOVE_SET = frozenset((
    xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN,
    xbmcgui.ACTION_PAGE_UP, xbmcgui.ACTION_PAGE_DOWN,
))

# the library poster grid's tile
THUMB_DIM = util.scaleResolution(268, 402)
# the collection's clear logo, in the hero overlay's box
CLEAR_LOGO_DIM = util.scaleResolution(722, 162)


def isOtherVideos(section):
    """An Other Videos section: the movie type with no metadata agent (tv.plex.agents.none; com.plexapp.agents.none
    before it), its items films only in name - clips, home videos. Its folders show its 16:9 tiles."""
    return (section is not None and section.TYPE == 'movie'
            and '.agents.none' in (section.get('agent') or ''))


def memberType(collection):
    """What a collection holds: its own subtype (movie/show/artist...), the listing's viewGroup only as a fallback."""
    container = getattr(collection, 'container', None)
    return collection.get('subtype') or (container is not None and container.viewGroup) or ''


def collectionCountText(count, kind):
    """How many a collection holds, in its library's word ("12 movies", "1 show"); "items" for any other kind."""
    if kind == 'movie':
        text = T(35196, '{} movie') if count == 1 else T(35197, '{} movies')
    elif kind == 'show':
        text = T(35198, '{} show') if count == 1 else T(35199, '{} shows')
    else:
        text = T(35158, '{} item') if count == 1 else T(35055, '{0} items')
    return text.format(count)


def editionLine(item):
    """A tile's year line, the item's edition before it when it has one: "The Final Cut \u2022 1982"."""
    parts = [u'{0}'.format(part) for part in (item.get('editionTitle'), item.get('year')) if part]
    return u' \u2022 '.join(parts)


def hasNoPicture(collection):
    """An empty collection with no poster of its own: its thumb is the composite of its members, which the server
    answers 404 for when there are none."""
    return collection.get('childCount') == '0' and '/composite/' in (collection.get('thumb') or '')


class BoundedGridPaginator(pagination.MCLPaginator):
    """One bounded listing a page at a time, its items ready to show (getData())."""
    initialPageSize = 60
    pageSize = 60
    orphans = 12

    def createListItem(self, data):
        mli = super(BoundedGridPaginator, self).createListItem(data)
        self.parentWindow.setItemInfo(data, mli)
        return mli

    def prepareListItem(self, data, mli):
        self.parentWindow.setWatchedInfo(data, mli)


class CollectionPaginator(BoundedGridPaginator):
    def getData(self, offset, amount):
        items = self.parentWindow.collection.all(offset, amount)
        # a collection can hold episodes: their panels in their season's colours (panel_colors.py); albums in
        # their covers', after
        panel_colors.warm(items)
        panel_colors.warmLater(items)
        return items


class BoundedGridWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin, CommonMixin):
    """A grid of a collection's members or a folder's contents beside the sidebar: select opens a tile, the menu key
    its item menu (itemmenu.py)."""
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080
    dismissOnClose = True

    # whether the background follows the focused tile (a folder's: nothing else owns the screen; a collection's: no,
    # it's the collection's own)
    BACKGROUND_FOLLOWS_FOCUS = True

    GRID_ID = 101
    # the Collection screen's summary box and its Play/Shuffle (script-plex-collection.xml.tpl)
    SUMMARY_BUTTON_ID = 350
    PLAY_BUTTON_ID = 301
    SHUFFLE_BUTTON_ID = 302

    THUMB_DIM = THUMB_DIM

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        self.gridControl = None
        self.paginator = None
        self.sectionId = None

    def onFirstInit(self):
        self.setupSidebar()
        self.gridControl = kodigui.ManagedControlList(self, self.GRID_ID, 5)
        self.setup()

    def sidebarSectionKey(self):
        return self.sectionId

    def onAction(self, action):
        if self.backFromSidebar(action):
            return
        try:
            if action == xbmcgui.ACTION_CONTEXT_MENU and self.sidebarList is not None and self.getFocusId() == self.PLAY_BUTTON_ID:
                self.showPlayChoices(shuffle=True)
                return
            controlID = self.getFocusId()
            if controlID == self.GRID_ID:
                if action == xbmcgui.ACTION_CONTEXT_MENU:
                    self.itemMenu()
                    return
                if self.isWatchedAction(action):
                    mli = self.gridControl.getSelectedItem()
                    if mli and mli.dataSource is not None and mli.dataSource.TYPE in itemmenu.VIDEO_TYPES:
                        self.markWatched(mli)
                    return
                if action.getId() in MOVE_SET:
                    if self.paginator and self.paginator.boundaryHit:
                        self.paginator.paginate()
                    if self.BACKGROUND_FOLLOWS_FOCUS:
                        mli = self.gridControl.getSelectedItem()
                        if mli and mli.dataSource is not None:
                            self.updateBackgroundFrom(mli.dataSource)
        except Exception:
            util.ERROR()
        kodigui.ControlledWindow.onAction(self, action)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.GRID_ID:
            self.itemClicked()
        elif controlID == self.SUMMARY_BUTTON_ID:
            self.summaryButtonClicked()
        elif controlID in (self.PLAY_BUTTON_ID, self.SHUFFLE_BUTTON_ID):
            self.playButtonClicked(shuffle=controlID == self.SHUFFLE_BUTTON_ID)

    def onFocus(self, controlID):
        self.trackSidebarFocus(controlID)

    def setup(self):
        raise NotImplementedError

    def summaryButtonClicked(self):
        pass

    def playButtonClicked(self, shuffle=False):
        pass

    def itemMenu(self):
        """The menu key's item menu (itemmenu.py): Mark Played/Unplayed for a film or show, Play/Shuffle for a
        collection; nothing for a folder."""
        mli = self.gridControl.getSelectedItem()
        if not mli or mli.dataSource is None:
            return
        rows = itemmenu.options(mli)
        if not rows:
            return
        choice = itemmenu.choose(mli, rows, self)
        if choice in ('mark_watched', 'mark_unwatched'):
            self.markWatched(mli, state=choice == 'mark_watched')
        elif choice:
            itemmenu.run(self, mli, choice)

    def markWatched(self, mli, state=None):
        """Marked (CommonMixin.toggleWatched(): asked first for a show or season when the setting's on; flipped when
        state is None), then its tile redrawn - and off the Watchlist once fully watched, as the library grid's."""
        data = mli.dataSource
        watched = self.toggleWatched(data, state=state)
        if watched is None:
            return
        if watched:
            autoRemoveFromWatchlist(data)
        # setWatchedInfo() only sets: what it no longer sets goes first
        mli.setProperty('watched', '')
        mli.setProperty('unwatched.count', '')
        self.setWatchedInfo(data, mli)
        util.MONITOR.watchStatusChanged()

    def createListItem(self, data):
        return kodigui.ManagedListItem('', data_source=data)

    def thumbFor(self, data):
        if data.TYPE == 'collection':
            # a collection without a poster of its own shows its members' composite; an empty one its stand-in
            if hasNoPicture(data):
                return util.standInThumb('script.plex/thumb_fallbacks/movie.png')
            return data.artCompositeURL(*self.THUMB_DIM)
        return data.defaultThumb.asTranscodedImageURL(*self.THUMB_DIM)

    def setItemInfo(self, data, mli):
        """What the templates read of a tile: its title, the year line (edition first), its thumb and a duration."""
        # a film's bare title: its edition is on the line under it
        mli.setLabel(data.title if data.TYPE == 'movie' else data.defaultTitle)
        mli.setProperty('year', data.TYPE != 'collection' and editionLine(data) or '')
        mli.setThumbnailImage(self.thumbFor(data))
        if not data.isDirectory() and data.get('duration').asInt():
            mli.setLabel2(util.durationToText(data.fixedDuration()))

    def setWatchedInfo(self, data, mli):
        # TYPE, not isDirectory(): shows and seasons are directory-shaped too, and do want their unwatched count
        if data.TYPE == 'Directory':
            return
        if not data.isPlayed:
            if data.TYPE in ('show', 'season'):
                mli.setProperty('unwatched.count', str(data.unViewedLeafCount))
                mli.setBoolProperty('unwatched.count.large', data.unViewedLeafCount > 999)
        else:
            mli.setBoolProperty('watched', '1')
        mli.setProperty('progress', util.getProgressImage(data))

    def itemClicked(self):
        """Typed members can also be Directory elements. Plain folders have TYPE 'Directory'."""
        mli = self.gridControl.getSelectedItem()
        if not mli or mli.dataSource is None:
            return
        data = mli.dataSource
        if data.TYPE == 'collection':
            self.openWindow(CollectionWindow, collection=data)
        elif data.TYPE == 'Directory':
            self.openDirectory(data)
        elif data.TYPE == 'movie':
            self.openWindow(preplay.PrePlayWindow, video=data, parent_list=self.gridControl)
        else:
            self.openItem(data, parent_list=self.gridControl)

    def openDirectory(self, data):
        """A collection's members are never plain folders; SubDirWindow opens its subfolders."""
        pass


class CollectionWindow(BoundedGridWindow):
    xmlFile = 'script-plex-collection.xml'
    BACKGROUND_FOLLOWS_FOCUS = False

    def __init__(self, *args, **kwargs):
        BoundedGridWindow.__init__(self, *args, **kwargs)
        self.collection = kwargs.get('collection')
        self.sectionId = self.collection.getLibrarySectionId()

    def summaryButtonClicked(self):
        info.showSummary(self.collection.title, self.collection.get('summary'))

    def playButtonClicked(self, shuffle=False):
        itemmenu.playItem(self, self.collection, shuffle=shuffle)

    def metaLine(self, count):
        """"<n> movies", then after a bullet the members' years "minYear-maxYear" when they span more than one."""
        parts = [collectionCountText(count, memberType(self.collection))]
        min_year = self.collection.get('minYear')
        max_year = self.collection.get('maxYear')
        if min_year and max_year and min_year != max_year:
            parts.append(u'{0}-{1}'.format(min_year, max_year))
        return u' \u2022 '.join(parts)

    def setup(self):
        self.setProperty('collection.title', self.collection.title)
        self.setProperty('collection.summary', util.summaryForBox(self.collection.get('summary')))
        self.setProperty('clear.logo', util.clearLogoFrom(self.collection, *CLEAR_LOGO_DIM, allow_tall=self.sidebarList is not None))
        self.updateBackgroundFrom(self.collection)
        # no art: no hero box, rather than the last screen's art left in it
        self.setBoolProperty('hero.no_art', not self.collection.get('art'))

        leafCount = self.collection.get('childCount').asInt()
        self.setProperty('collection.meta', self.metaLine(leafCount))
        self.setBoolProperty('collection.playable', itemmenu.collectionPlayable(self.collection))

        self.paginator = CollectionPaginator(self.gridControl, parent_window=self, leaf_count=leafCount)
        self.paginator.paginate()
        self.gridControl.selectItem(0)
        self.setFocusId(self.GRID_ID)


def buildSubDirSection(section, datasource):
    """The folder as a section of its own, from the section it was reached from, as PM4K's library grid builds it
    (LibraryWindow.showPanelClicked())."""
    cls = section.__class__
    newSection = cls(section.data, section.initpath, section.server, section.container)
    sectionId = newSection.key
    if not sectionId.isdigit():
        sectionId = newSection.getLibrarySectionId()
    newSection.set('librarySectionID', sectionId)
    newSection.key = datasource.key
    newSection.title = datasource.title
    return newSection


class SubDirPaginator(BoundedGridPaginator):
    def getData(self, offset, amount):
        items = self.parentWindow.section.folder(offset, amount, subDir=True)
        panel_colors.warm(items)
        return items


class SubDirWindow(BoundedGridWindow):
    xmlFile = 'script-plex-subdir.xml'

    def __init__(self, *args, **kwargs):
        BoundedGridWindow.__init__(self, *args, **kwargs)
        self.section = kwargs.get('section')
        self.sectionId = self.section.getLibrarySectionId()

    def setup(self):
        leafCount = self.section.folder(0, 0, subDir=True).totalSize.asInt()
        self.paginator = SubDirPaginator(self.gridControl, parent_window=self, leaf_count=leafCount)
        self.paginator.paginate()
        self.gridControl.selectItem(0)
        self.setFocusId(self.GRID_ID)
        # no item of its own: the background from the first tile, then the focused one (onAction())
        mli = self.gridControl.getSelectedItem()
        if mli and mli.dataSource is not None:
            self.updateBackgroundFrom(mli.dataSource)

    def openDirectory(self, data):
        self.openWindow(subDirWindowFor(self.section), section=buildSubDirSection(self.section, data))


class SubDirAr16x9Window(SubDirWindow):
    """A folder of an Other Videos section, in its 16:9 tiles, three to a row."""
    xmlFile = 'script-plex-subdir-ar16x9.xml'
    THUMB_DIM = util.scaleResolution(512, 288)

    def thumbFor(self, data):
        if data.TYPE == 'movie':
            # its art, or its thumb, a frame too
            return (data.defaultArt or data.defaultThumb).asTranscodedImageURL(*self.THUMB_DIM)
        return SubDirWindow.thumbFor(self, data)


def subDirWindowFor(section):
    """The folder screen for a folder of this section: Other Videos' 16:9 one, or the poster one."""
    return SubDirAr16x9Window if isOtherVideos(section) else SubDirWindow
