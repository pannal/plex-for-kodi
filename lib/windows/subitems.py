from __future__ import absolute_import

import gc

from kodi_six import xbmc
from kodi_six import xbmcgui
from plexnet import playlist, util as pnUtil, plexapp, plexlibrary

from lib import metadata, version_tv
from lib import player
from lib import util
from lib.util import T
from lib.language_util import getNativeLanguages
from . import busy
from . import dropdown
from . import episodes, version_menu, version_show
from . import info
from . import kodigui
from . import musicplayer
from . import opener
from . import pagination
from . import panel_colors
from . import playbacksettings
from . import search
from . import tracks
from . import videoplayer
from . import windowutils
from .mixins.seasons import SeasonsMixin
from .mixins.delete_media import DeleteMediaMixin
from .mixins.ratings import RatingsMixin
from .mixins.playbackbtn import PlaybackBtnMixin
from .mixins.watchlist import WatchlistUtilsMixin
from .mixins.thememusic import ThemeMusicMixin
from .mixins.roles import RolesMixin
from .mixins.common import CommonMixin
from .mixins.tasks import TasksMixin


class RelatedPaginator(pagination.BaseRelatedPaginator):
    def getData(self, offset, amount):
        return self.parentWindow.mediaItem.getRelated(offset=offset, limit=amount)


class RelatedRowPaginator(pagination.ContinuousRowMixin, RelatedPaginator):
    pass


class ShowWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin, SeasonsMixin,
                 DeleteMediaMixin, RatingsMixin, RolesMixin, PlaybackBtnMixin, WatchlistUtilsMixin, ThemeMusicMixin,
                 CommonMixin, TasksMixin, playbacksettings.PlaybackSettingsMixin):
    xmlFile = 'script-plex-seasons.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    EXTRA_DIM = util.scaleResolution(329, 185)
    RELATED_DIM = util.scaleResolution(268, 402)
    ROLES_DIM = util.scaleResolution(334, 334)
    CLEAR_LOGO_DIM = util.scaleResolution(560, 68)

    SUB_ITEM_LIST_ID = 400

    ROLES_LIST_ID = 401
    EXTRA_LIST_ID = 402
    RELATED_LIST_ID = 403

    def handleBack(self):
        return self.backToRowStartOrRetract()

    def backResetRows(self):
        # the season posters (SUB_ITEM_LIST_ID) are this screen's own content: Back from them leaves at once
        return {self.ROLES_LIST_ID: self.rolesListControl,
                self.EXTRA_LIST_ID: self.extraListControl,
                self.RELATED_LIST_ID: self.relatedListControl}

    # the Modern (2027) theme's season tabs over the screen (fillSeasonTabs())
    SEASON_TABS_LIST_ID = 205
    seasonTabsControl = None

    OPTIONS_GROUP_ID = 200

    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202
    PLAYER_STATUS_BUTTON_ID = 204

    PROGRESS_IMAGE_ID = 250

    MAIN_BUTTON_GROUP_ID = 300
    INFO_BUTTON_ID = 301
    PLAY_BUTTON_ID = 302
    SHUFFLE_BUTTON_ID = 303
    OPTIONS_BUTTON_ID = 304

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        SeasonsMixin.__init__(*args, **kwargs)
        DeleteMediaMixin.__init__(*args, **kwargs)
        PlaybackBtnMixin.__init__(self, *args, **kwargs)
        WatchlistUtilsMixin.__init__(self)
        ThemeMusicMixin.__init__(self)
        TasksMixin.__init__(self)
        self.mediaItem = kwargs.get('media_item')
        self.parentList = kwargs.get('parent_list')
        self.cameFrom = kwargs.get('came_from')
        self.fromWatchlist = kwargs.get('from_watchlist', False)
        self.isExternal = kwargs.get('external_item', False)
        self.directlyFromWatchlist = kwargs.get('directly_from_watchlist')
        self.is_watchlisted = kwargs.get('is_watchlisted')
        self.mediaItems = None
        self.exitCommand = None
        self.lastFocusID = None
        self.lastNonOptionsFocusID = None
        self.manuallySelectedSeason = False
        self.initialized = False
        self.relatedPaginator = None
        self.useBGM = False

    def doClose(self, **kw):
        self.relatedPaginator = None
        kodigui.ControlledWindow.doClose(self)
        TasksMixin.doClose(self)

    def onFirstInit(self):
        if windowutils.hasControl(self, 9221):
            self.setupArtworkHeader()
        self.dismissOnClose = self.setupSidebar()
        self.setupSummary()
        self.focusPlayButton()
        self.subItemListControl = kodigui.ManagedControlList(self, self.SUB_ITEM_LIST_ID, 5)
        self.rolesListControl = kodigui.ManagedControlList(self, self.ROLES_LIST_ID, 5)
        self.extraListControl = kodigui.ManagedControlList(self, self.EXTRA_LIST_ID, 5)
        self.relatedListControl = kodigui.ManagedControlList(self, self.RELATED_LIST_ID, 5)
        if windowutils.hasControl(self, self.SEASON_TABS_LIST_ID):
            self.seasonTabsControl = kodigui.ManagedControlList(self, self.SEASON_TABS_LIST_ID, 5)

        self.progressImageControl = self.getControl(self.PROGRESS_IMAGE_ID)

        self.setup()
        self.initialized = True
        self.themeMusicInit(self.mediaItem)

    def onReInit(self):
        PlaybackBtnMixin.onReInit(self)
        # the account may have come back online meanwhile; its watchlisted state is asked for below
        self.watchlist_reinit(self.mediaItem)
        self.wl_auto_remove(self.mediaItem)
        self.checkIsWatchlisted(self.mediaItem)
        self.themeMusicReinit(self.mediaItem)

    def setup(self):
        if self.isExternal:
            # fixme, multiple? choice?
            self.mediaItem.related_source = "more-from-credits"
        self.mediaItem.reload(includeExtras=1, includeExtrasCount=10, includeOnDeck=1)
        cls = RelatedRowPaginator if pagination.continuousRows(self.fromWatchlist) else RelatedPaginator
        self.relatedPaginator = cls(self.relatedListControl, leaf_count=int(self.mediaItem.relatedCount),
                                    parent_window=self)

        self.watchlist_setup(self.mediaItem)
        if self.fromWatchlist:
            self.watchlistItemAvailable(self.mediaItem, shortcut_watchlisted=self.directlyFromWatchlist)
        if not self.directlyFromWatchlist:
            self.checkIsWatchlisted(self.mediaItem)
        else:
            self.setBoolProperty("is_watchlisted", self.is_watchlisted)

        self.updateProperties()
        # a Discover show with the Watchlist off: no button in the row - the summary, else the seasons
        self.focusWithoutWatchlist(fallback=self.SUB_ITEM_LIST_ID)
        self.setBoolProperty("initialized", True)
        version_show.load(self)
        self.batch_simple([(self.fill, None, None),
                           (self.fillExtras, None, None),
                           (self.fillRelated, None, None),
                           (self.fillRoles, None, None)])

    def updateProperties(self):
        self.setProperty('title', self.mediaItem.title)
        tall_logo = self.sidebarList is not None
        logo_size = util.scaleResolution(722, 162) if tall_logo else self.CLEAR_LOGO_DIM
        self.setProperty('clear.logo', util.clearLogoFrom(self.mediaItem, *logo_size, allow_tall=tall_logo))
        self.setSummary(self.mediaItem.summary)
        self.setProperty('thumb', self.mediaItem.defaultThumb.asTranscodedImageURL(*self.THUMB_DIMS[self.mediaItem.type]['main.thumb']))
        self.updateBackgroundFrom(self.mediaItem)
        duration = self.mediaItem.fixedDuration()
        if not duration:
            for v in (self.mediaItem.onDeck or ()):
                duration = v.duration.asInt()
                if duration:
                    break
        if not duration and not self.fromWatchlist and self.mediaItem.leafCount.asInt() > 0:
            eps = self.mediaItem.episodes(limit=1)
            if eps:
                duration = eps[0].duration.asInt()
        self.setProperty('duration', duration and util.durationToText(duration) or '')
        self.setProperty('info', '')
        self.setProperty('date', self.mediaItem.year)
        if self.seasonTabsControl is not None:
            self.setProperty('content.rating', util.classificationLabel(getattr(self.mediaItem, 'contentRating', '')))
        self.setSeasonCount()
        self.setBoolProperty('disable_playback', self.fromWatchlist)
        # Plex's "played" (every episode played): a re-watch in progress keeps the tick
        if not self.mediaItem.isPlayed:
            self.setProperty('unwatched.count', str(self.mediaItem.unViewedLeafCount) or '')
            self.setBoolProperty('unwatched.count.large', self.mediaItem.unViewedLeafCount > 999)
        else:
            self.setBoolProperty('watched', self.mediaItem.isPlayed)

        self.setProperty('extras.header', T(32305, 'Extras'))
        self.setProperty('related.header', T(32306, 'Related Shows') if not self.fromWatchlist else T(34018, 'Related Media'))

        if self.mediaItem.creator:
            self.setProperty('directors', u'{0}    {1}'.format(T(32418, 'Creator').upper(), self.mediaItem.creator))
        elif self.mediaItem.studio:
            self.setProperty('directors', u'{0}    {1}'.format(T(32386, 'Studio').upper(), self.mediaItem.studio))

        cast = self.mediaItem.roles and u' / '.join([r.tag for r in self.mediaItem.roles()][:5]) or ''
        castLabel = T(32419, 'Cast').upper()
        self.setProperty('writers', cast and u'{0}    {1}'.format(castLabel, cast) or '')

        genres = [g.tag for g in self.mediaItem.genres()][:3]
        self.setProperty('info', u' / '.join(genres))
        self.setProperty('genres.short', u', '.join(genres[:2]))
        # a show's edition, the Modern (2027) meta row's pill
        self.setProperty('edition', u'{0}'.format(self.mediaItem.get('editionTitle') or ''))

        if self.fromWatchlist and not self.wl_availability:
            self.setProperty('wl_server_availability_verbose',
                             util.cleanLeadingZeros(self.mediaItem.originallyAvailableAt.asDatetime('%B %d, %Y')))

        self.populateRatings(self.mediaItem, self)

        sas = self.mediaItem.selectedAudioStream()
        self.setProperty('audio', sas and sas.getTitle() or 'None')

        sss = self.mediaItem.selectedSubtitleStream(
            forced_subtitles_override=util.getSetting("forced_subtitles_override") and pnUtil.ACCOUNT.subtitlesForced == 0,
            deselect_subtitles=getNativeLanguages(util.getSetting("disable_subtitle_languages") or []))
        self.setProperty('subtitles', sss and sss.getTitle() or 'None')

        leafcount = self.mediaItem.leafCount.asFloat()
        if leafcount:
            viewed = self.mediaItem.viewedLeafCount.asInt()
            has_ondeck_progress = False
            for v in self.mediaItem.onDeck:
                if v.viewOffset.asInt():
                    has_ondeck_progress = True
                    break
            if has_ondeck_progress and viewed == int(leafcount):
                viewed -= 1
            wBase = viewed / leafcount
            for v in self.mediaItem.onDeck:
                if v.viewOffset:
                    wBase += v.viewOffset.asInt() / v.duration.asFloat() / leafcount

            # if we have _any_ progress, display it as the smallest step
            wBase = 0 < wBase < 0.01 and 0.01 or wBase
            width = (int(wBase * util.hscalei(self.width))) or 1
            self.progressImageControl.setWidth(width)

    def focusPlayButton(self, extended=False):
        if extended:
            self.setFocusId(self.wl_play_button_id)
            return
        try:
            if not self.getFocusId() == self.PLAY_BUTTON_ID:
                self.setFocusId(self.PLAY_BUTTON_ID)
        except (SystemError, RuntimeError):
            self.setFocusId(self.PLAY_BUTTON_ID)

    def onAction(self, action):
        if self.backFromSidebar(action):
            return
        try:
            if (action == xbmcgui.ACTION_CONTEXT_MENU and self.getFocusId() == self.PLAY_BUTTON_ID
                    and (self.sidebarList is not None or self.getProperty('show.versions'))):
                self.showPlayChoices(shuffle=True, multiple=bool(self.getProperty('show.versions')))
                return
            controlID = self.getFocusId()

            if not controlID and self.lastFocusID and not action == xbmcgui.ACTION_MOUSE_MOVE:
                self.setFocusId(self.lastFocusID)

            if controlID == self.SUB_ITEM_LIST_ID and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                self.manuallySelectedSeason = True

            elif action == xbmcgui.ACTION_CONTEXT_MENU:
                if controlID == self.SUB_ITEM_LIST_ID and not self.isExternal:
                    self.optionsButtonClicked(from_item=True)
                    return
                elif not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)):
                    self.lastNonOptionsFocusID = self.lastFocusID
                    self.setFocusId(self.OPTIONS_GROUP_ID)
                    return
                else:
                    if self.lastNonOptionsFocusID:
                        self.setFocusId(self.lastNonOptionsFocusID)
                        self.lastNonOptionsFocusID = None
                        return

            elif controlID == self.SUB_ITEM_LIST_ID and self.isWatchedAction(action):
                item = self.subItemListControl.getSelectedItem()
                if not item.dataSource:
                    return

                self.toggleWatched(item.dataSource)
                return

            elif action == xbmcgui.ACTION_NAV_BACK:
                if self.handleBack():
                    return

            elif action == xbmcgui.ACTION_CONTEXT_MENU:
                if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(
                        self.OPTIONS_GROUP_ID)) and self.getProperty('on.extras'):
                    self.setFocusId(self.OPTIONS_GROUP_ID)
                    return

            if action == xbmcgui.ACTION_LAST_PAGE and xbmc.getCondVisibility('ControlGroup(300).HasFocus(0)'):
                next(self)
            elif action == xbmcgui.ACTION_NEXT_ITEM:
                self.setFocusId(300)
                next(self)
            elif action == xbmcgui.ACTION_FIRST_PAGE and xbmc.getCondVisibility('ControlGroup(300).HasFocus(0)'):
                self.prev()
            elif action == xbmcgui.ACTION_PREV_ITEM:
                self.setFocusId(300)
                self.prev()
            elif self.isWatchedAction(action) and xbmc.getCondVisibility('ControlGroup({}).HasFocus(0)'.format(self.MAIN_BUTTON_GROUP_ID)):
                self.toggleWatched(self.mediaItem)
                return

            if action == xbmcgui.ACTION_MOVE_UP and (controlID == self.SUB_ITEM_LIST_ID or
                    self.INFO_BUTTON_ID <= controlID <= self.OPTIONS_BUTTON_ID):
                self.updateBackgroundFrom(self.mediaItem)

            if controlID == self.RELATED_LIST_ID:
                if self.relatedPaginator and self.relatedPaginator.boundaryHit:
                    self.relatedPaginator.paginate()
                    return
                elif action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                    self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)

        except:
            util.ERROR()

        kodigui.ControlledWindow.onAction(self, action)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == self.SUB_ITEM_LIST_ID:
            mli = self.subItemListControl.getSelectedItem()
            if mli:
                self.seasonClicked(mli)
        elif controlID == self.SEASON_TABS_LIST_ID:
            self.seasonTabClicked()
        elif controlID == version_menu.BUTTON:
            self.mediaButtonClicked()
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID == self.EXTRA_LIST_ID:
            self.openItem(self.extraListControl)
        elif controlID == self.RELATED_LIST_ID:
            self.openItem(self.relatedListControl)
        elif controlID == self.ROLES_LIST_ID:
            if not self.roleClicked():
                return
        elif controlID == self.INFO_BUTTON_ID:
            self.infoButtonClicked()
        elif controlID == self.PLAY_BUTTON_ID:
            self.playButtonClicked()
        elif controlID in self.WL_RELEVANT_BTNS and self.fromWatchlist and self.wl_availability:
            self.wl_item_opener(self.mediaItem, self.openItem)
        elif controlID in self.WL_BTN_STATE_BTNS:
            is_watchlisted = self.toggleWatchlist(self.mediaItem)
            self.waitAndSetFocus(self.WL_BTN_STATE_WATCHLISTED if is_watchlisted else self.WL_BTN_STATE_NOT_WATCHLISTED)
        elif controlID == self.SHUFFLE_BUTTON_ID:
            self.shuffleButtonClicked()
        elif controlID == windowutils.SUMMARY_BUTTON_ID:
            self.showFullSummary(self.mediaItem.title)
        elif controlID == self.OPTIONS_BUTTON_ID:
            self.optionsButtonClicked()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()

    def onFocus(self, controlID):
        windowutils.restoreActiveTabOnLeave(self.seasonTabsControl, self.SEASON_TABS_LIST_ID, self._previousSidebarFocus, controlID)
        self.trackSidebarFocus(controlID)
        if self.sidebarHasFocus(controlID):
            return
        self.lastFocusID = controlID
        self.setRowFocused(399 < controlID < 500)

        if 399 < controlID < 500:
            self.setProperty('hub.focus', str(self.hubFocusTier(controlID)))

            if controlID == self.RELATED_LIST_ID:
                self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)

        if (self.seasonTabsControl is not None or self.hasSummaryButton) and not (399 < controlID < 500):
            self.setProperty('hub.focus', '0')
            self.setProperty('on.extras', '')
            return

        if xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + ControlGroup(300).HasFocus(0)'):
            self.setProperty('on.extras', '')
        elif xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + !ControlGroup(300).HasFocus(0)'):
            self.setProperty('on.extras', '1')

    def hubFocusTier(self, controlID):
        """hub.focus for a row's list: the row's place from the top, which the template's slides key on - from 1 at
        the season row in the Modern (2027) theme's template (the one with season tabs), from 0 in PM4K's."""
        return controlID - (399 if self.seasonTabsControl is not None else 400)

    def toggleWatched(self, item, state=None, **kw):
        watched = super(ShowWindow, self).toggleWatched(item, state=state, **kw)
        if watched is None:
            return

        if watched:
            self.wl_auto_remove(self.mediaItem)
            self.checkIsWatchlisted(self.mediaItem)
        self.updateItems()
        self.updateProperties()
        util.MONITOR.watchStatusChanged()

    def getMediaItems(self):
        return False

    def next(self):
        if not self._next():
            return
        self.setup()

    __next__ = next

    @busy.dialog()
    def _next(self):
        if self.parentList:
            mli = self.parentList.getListItemByDataSource(self.mediaItem)
            if not mli:
                return False

            pos = mli.pos() + 1
            if not self.parentList.positionIsValid(pos):
                pos = 0

            self.mediaItem = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getMediaItems():
                return False

            if self.mediaItem not in self.mediaItems:
                return False

            pos = self.mediaItems.index(self.mediaItem)
            pos += 1
            if pos >= len(self.mediaItems):
                pos = 0

            self.mediaItem = self.mediaItems[pos]

        return True

    def prev(self):
        if not self._prev():
            return
        self.setup()

    @busy.dialog()
    def _prev(self):
        if self.parentList:
            mli = self.parentList.getListItemByDataSource(self.mediaItem)
            if not mli:
                return False

            pos = mli.pos() - 1
            if pos < 0:
                pos = self.parentList.size() - 1

            self.mediaItem = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getMediaItems():
                return False

            if self.mediaItem not in self.mediaItems:
                return False

            pos = self.mediaItems.index(self.mediaItem)
            pos -= 1
            if pos < 0:
                pos = len(self.mediaItems) - 1

            self.mediaItem = self.mediaItems[pos]

        return True

    def sidebarSectionKey(self):
        return windowutils.librarySectionKey(getattr(self, 'mediaItem', None))

    def searchButtonClicked(self):
        self.processCommand(search.dialog(self, section_id=self.mediaItem.getLibrarySectionId() or None))

    def openItem(self, control=None, item=None, inherit_from_watchlist=True, server=None, is_watchlisted=False, **kw):
        if not item:
            mli = control.getSelectedItem()
            if not mli:
                return
            item = mli.dataSource

        self.processCommand(opener.open(item, from_watchlist=self.fromWatchlist if inherit_from_watchlist else False,
                                        server=server, is_watchlisted=is_watchlisted, **kw))

    def setSeasonCount(self):
        """season.count, the Modern (2027) theme's header line: "3 Seasons"."""
        count = self.mediaItem.childCount
        words = (T(34006, '{} season') if int(count or 0) == 1 else T(34003, '{} seasons')).format(count).split(' ')
        words[-1] = words[-1].capitalize()
        self.setProperty('season.count', ' '.join(words))

    def fillSeasonTabs(self):
        """The Modern (2027) theme's season tabs: this screen's own (Show, marked current), then a tab per season in the row."""
        if self.seasonTabsControl is None:
            return
        items = [kodigui.ManagedListItem(T(35058, 'Show'))]
        items[0].setBoolProperty('current', True)
        items += [kodigui.ManagedListItem(mli.dataSource.title or '', data_source=mli.dataSource)
                  for mli in self.subItemListControl if mli.dataSource]
        windowutils.prepareSeasonTabPages(items)
        self.seasonTabsControl.reset()
        self.seasonTabsControl.addItems(items)

    def seasonTabClicked(self):
        """A season's tab opens it as its poster in the season row does; the Show tab is this screen."""
        tab = self.seasonTabsControl.getSelectedItem()
        if not tab or not tab.dataSource:
            return
        for mli in self.subItemListControl:
            if mli.dataSource is tab.dataSource:
                self.seasonClicked(mli)
                return

    MODERN_ACTION_ROW_IDS = (302, 326, 2302, 2303, 2304, 2305, 308, 309, 303, 304)

    def actionRowAnchor(self, control_id, fallback=None):
        if not kodigui.themeShipsTemplates():
            return None
        has_logo = bool(self.getProperty('clear.logo'))
        origin_y = util.vscalei(508) if has_logo else util.vscalei(472)
        return kodigui.anchorBelowControl(
            self,
            control_id,
            origin=(105, origin_y),
            siblings=self.MODERN_ACTION_ROW_IDS,
            default_width=70,
            default_height=util.vscalei(51),
            inset_x=8,
            inset_y=util.vscalei(10),
            offset_y=8,
            align='top-left',
            fallback=fallback,
        )

    def mediaButtonClicked(self):
        version_show.choose(self)

    def seasonClicked(self, mli):
        if not self.fromWatchlist:
            self.subItemListClicked(mli)
        elif self.wl_availability:
            self.wl_item_opener(mli.dataSource, self.openItem)
        else:
            self.openItem(item=mli.dataSource, inherit_from_watchlist=False)

    def subItemListClicked(self, mli=None):
        mli = mli or self.subItemListControl.getSelectedItem()
        if not mli:
            return

        update = False

        w = None
        if self.mediaItem.type == 'show':
            w = episodes.EpisodesWindow.open(season=mli.dataSource, show=self.mediaItem,
                                             parent_list=self.subItemListControl, from_watchlist=self.fromWatchlist,
                                             directly_from_watchlist=self.directlyFromWatchlist,
                                             is_watchlisted=self.is_watchlisted)
            update = True
        elif self.mediaItem.type == 'artist':
            w = tracks.AlbumWindow.open(album=mli.dataSource, parent_list=self.subItemListControl)

        if not mli:
            return

        if not mli.dataSource.exists():
            self.subItemListControl.removeItem(mli.pos())

        if not self.subItemListControl.size():
            self.closeWithCommand(w.exitCommand)
            del w
            gc.collect(2)
            return

        if update:
            if mli and mli.dataSource:
                mli.setProperty('unwatched.count', not mli.dataSource.isWatched and str(mli.dataSource.unViewedLeafCount) or '')
            self.mediaItem.reload(includeRelated=1, includeRelatedCount=10, includeExtras=1, includeExtrasCount=10)
            self.updateProperties()

        try:
            self.processCommand(w.exitCommand)
        finally:
            del w
            gc.collect(2)

    def infoButtonClicked(self):
        fallback = 'script.plex/thumb_fallbacks/{0}.png'.format(self.mediaItem.type == 'show' and 'show' or 'music')
        genres = u' / '.join([g.tag for g in util.removeDups(self.mediaItem.genres())][:6])

        w = info.InfoWindow.open(
            title=self.mediaItem.title,
            sub_title=genres,
            thumb=self.mediaItem.defaultThumb,
            thumb_fallback=fallback,
            info=self.mediaItem.summary,
            background=self.getProperty('background'),
            is_square=bool(isinstance(self, ArtistWindow)),
            video=self.mediaItem
        )
        del w
        util.garbageCollect()

    def playButtonClicked(self, shuffle=False):
        if self.playBtnClicked:
            return

        items = self.mediaItem.all(unwatched=True)
        if self.mediaItem.type == 'show':
            items = version_tv.queue(self.mediaItem, items, unwatched=True)
        if not shuffle and self.mediaItem.type == 'show':
            items = playlist.reorder_with_specials(
                items, mode=util.getSetting('tv_specials_order', 'default')
            )
        pl = playlist.LocalPlaylist(items, self.mediaItem.getServer())
        pl.versionQueue = self.mediaItem.type == 'show'
        resume = False
        if not shuffle and self.mediaItem.type == 'show':
            resume = self.getNextShowEp(pl, items, self.mediaItem.title)
            if resume is None:
                return

        self.playBtnClicked = True
        pl.shuffle(shuffle, first=True)
        videoplayer.play(play_queue=pl, resume=resume, bgm=self.useBGM)

    def shuffleButtonClicked(self):
        self.playButtonClicked(shuffle=True)

    def optionsButtonClicked(self, from_item=None):
        options = []
        if xbmc.getCondVisibility('Player.HasAudio + MusicPlayer.HasNext'):
            options.append({'key': 'play_next', 'display': 'Play Next'})

        item = self.mediaItem
        if from_item:
            sel = self.subItemListControl.getSelectedItem()
            if sel.dataSource:
                item = sel.dataSource

        if not item:
            return

        if item.type != 'artist':
            if item.isWatched:
                options.append({'key': 'mark_unwatched', 'display': T(32318, 'Mark Unplayed')})
            else:
                options.append({'key': 'mark_watched', 'display': T(32319, 'Mark Played')})

            if item.type == "show":
                if options:
                    options.append(dropdown.SEPARATOR)

                options.append({'key': 'playback_settings', 'display': T(32925, 'Playback Settings')})
                if plexapp.ACCOUNT.isAdmin and item.server.allowsMediaDeletion:
                    options.append(dropdown.SEPARATOR)
                    if plexapp.ACCOUNT.isAdmin:
                        options.append({'key': 'refresh', 'display': T(33719, 'Refresh metadata')})
                    options.append({'key': 'delete', 'display': T(32322, 'Delete')})
            elif item.type == "season":
                if plexapp.ACCOUNT.isAdmin and item.server.allowsMediaDeletion:
                    options.append(dropdown.SEPARATOR)
                    if plexapp.ACCOUNT.isAdmin:
                        options.append({'key': 'refresh', 'display': T(33719, 'Refresh metadata')})
                    options.append({'key': 'delete', 'display': T(32975, 'Delete Season')})

        # if xbmc.getCondVisibility('Player.HasAudio') and self.section.TYPE == 'artist':
        #     options.append({'key': 'add_to_queue', 'display': 'Add To Queue'})

        # if False:
        #     options.append({'key': 'add_to_playlist', 'display': 'Add To Playlist'})

        section_title = self.mediaItem.getLibrarySectionTitle()
        if section_title:
            options.append(dropdown.SEPARATOR)
            options.append({'key': 'to_section', 'display': u'Go to {0}'.format(section_title)})

        if 'items' in util.getSetting('cache_requests'):
            options.append({'key': 'cache_reset', 'display': T(33728, "Clear cache for item")})

        pos = None
        anchor = self.actionRowAnchor(
            self.OPTIONS_BUTTON_ID,
            fallback=(245, util.vscalei(580), 'top-left'),
        )
        if self.seasonTabsControl is not None or self.hasSummaryButton:
            choice = dropdown.showDetailMenu(options, anchor=anchor)
        else:
            pos = (880, 618)
            if from_item:
                viewPos = self.subItemListControl.getViewPosition()
                optsLen = len(list(filter(None, options)))
                # dropDown handles any overlap with the right window boundary so we don't need to care here
                pos = ((((viewPos + 1) * 218) - 100), 460 if optsLen < 7 else 460 - 66 * (optsLen - 6))

            choice = dropdown.showDropdown(options, pos, close_direction='left')
        if not choice:
            return

        if choice['key'] == 'play_next':
            xbmc.executebuiltin('PlayerControl(Next)')
        elif choice['key'] == 'mark_watched':
            self.toggleWatched(item, state=True)
        elif choice['key'] == 'mark_unwatched':
            self.toggleWatched(item, state=False)
        elif choice['key'] == 'to_section':
            self.cameFrom = "library"
            section = plexlibrary.LibrarySection.fromFilter(self.mediaItem)
            self.processCommand(opener.sectionClicked(section,
                                                      came_from=self.mediaItem.ratingKey)
                                )
        elif choice['key'] == 'playback_settings':
            self.playbackSettings(self.mediaItem, pos, anchor=anchor if pos is None else None)
        elif choice['key'] == 'delete':
            if self.delete(item):
                # cheap way of requesting a home hub refresh because of major deletion
                util.MONITOR.watchStatusChanged()
                if item == self.mediaItem:
                    self.dismiss(force=True)
                else:
                    self.initialized = False
                    self.setBoolProperty("initialized", False)
                    self.setup()
                    self.initialized = True
                    self.setFocusId(self.PLAY_BUTTON_ID)
        elif choice['key'] == 'refresh':
            item.refresh()
            self.updateItems()
            self.updateProperties()

        elif choice["key"] == "cache_reset":
            try:
                util.DEBUG_LOG('Clearing requests cache for {}...', item)
                item.clearCache()
                self.updateItems()
                self.updateProperties()
            except Exception as e:
                util.DEBUG_LOG("Couldn't clear cache: {}", e)

    def getRoleItemDDPosition(self, *args, **kwargs):
        y = 980
        if xbmc.getCondVisibility('Control.IsVisible(500)'):
            y += 380
        if xbmc.getCondVisibility('!String.IsEmpty(Window.Property(on.extras))'):
            y -= 200
        if xbmc.getCondVisibility('Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible(500)'):
            y -= 650

        return super(ShowWindow, self).getRoleItemDDPosition(y=y, container_id="401")

    def updateItems(self):
        self.fill(update=True)

    def createListItem(self, obj):
        mli = kodigui.ManagedListItem(
            obj.title or '',
            thumbnailImage=obj.defaultThumb.asTranscodedImageURL(*self.THUMB_DIMS[self.mediaItem.type]['item.thumb']),
            data_source=obj
        )
        return mli

    @busy.dialog()
    def fill(self, update=False):
        self.fillSeasons(self.mediaItem, update=update, do_focus=not self.manuallySelectedSeason)
        self.fillSeasonTabs()

    def fillExtras(self):
        items = []
        idx = 0

        if not self.mediaItem.extras:
            self.extraListControl.reset()
            return False

        for extra in self.mediaItem.extras():
            mli = kodigui.ManagedListItem(
                extra.title or '',
                metadata.EXTRA_MAP.get(extra.extraType.asInt(), ''),
                thumbnailImage=extra.thumb.asTranscodedImageURL(*self.EXTRA_DIM),
                data_source=extra
            )

            if mli:
                mli.setProperty('index', str(idx))
                mli.setProperty(
                    'thumb.fallback', 'script.plex/thumb_fallbacks/{0}.png'.format(extra.type in ('show', 'season', 'episode') and 'show' or 'movie')
                )
                items.append(mli)
                idx += 1

        if not items:
            return False

        self.extraListControl.reset()
        self.extraListControl.addItems(items)
        return True

    def fillRelated(self):
        if not self.relatedPaginator.leafCount:
            self.relatedListControl.reset()
            return

        items = self.relatedPaginator.paginate()

        if not items:
            return False

        return True

    def creditsItem(self):
        return self.mediaItem

    def fillRoles(self):
        if kodigui.themeShipsTemplates():
            # Discover's whole list, the first 20 and See more (RolesMixin.fillCreditsRow())
            return self.fillCreditsRow()
        items = []
        idx = 0
        if not self.mediaItem.roles:
            self.rolesListControl.reset()
            return

        roles = self.mediaItem.combined_roles if util.getUserSetting('show_directors', True) else self.mediaItem.roles

        for role in roles:
            mli = kodigui.ManagedListItem(role.tag, role.role or util.TRANSLATED_ROLES[role.translated_role],
                                          thumbnailImage=role.thumb.asTranscodedImageURL(*self.ROLES_DIM),
                                          data_source=role)
            mli.setProperty('index', str(idx))
            items.append(mli)
            idx += 1

        self.rolesListControl.reset()
        self.rolesListControl.addItems(items)
        return True


class ArtistWindow(ShowWindow):
    xmlFile = 'script-plex-artist.xml'

    SUB_ITEM_LIST_ID = 400
    EXTRA_LIST_ID = None
    ROLES_LIST_ID = None
    RELATED_LIST_ID = 401
    POPULAR_TRACKS_LIST_ID = 402

    # the Modern (2027) theme's rows under Albums, one per album type: (Artist attribute, list id, header property, string)
    ALBUM_TYPE_ROWS = (
        ('liveAlbums', 404, 'live_albums.header', 35066, 'Live Albums'),
        ('compilationAlbums', 405, 'compilation_albums.header', 35067, 'Compilations'),
        ('singleAlbums', 406, 'single_albums.header', 35068, 'Singles & EPs'),
        ('soundtrackAlbums', 407, 'soundtrack_albums.header', 35069, 'Soundtracks'),
        ('demoAlbums', 408, 'demo_albums.header', 35070, 'Demos'),
        ('remixAlbums', 409, 'remix_albums.header', 35071, 'Remixes'),
    )
    # hub.focus by row, top to bottom, in the Modern (2027) theme (its rows' slides key on it): Popular Tracks comes first
    HUB_FOCUS_TIERS = {402: 1, 400: 2, 404: 3, 405: 4, 406: 5, 407: 6, 408: 7, 409: 8, 401: 9}

    hasTypeRows = False  # the template has Popular Tracks and a row per album type (the Modern (2027) theme)
    MODERN_ACTION_ROW_IDS = (302, 303, 304)

    def actionRowAnchor(self, control_id, fallback=None):
        if not kodigui.themeShipsTemplates():
            return None
        return kodigui.anchorBelowControl(
            self,
            control_id,
            origin=(115, util.vscalei(508)),
            siblings=self.MODERN_ACTION_ROW_IDS,
            default_width=70,
            default_height=util.vscalei(51),
            inset_x=8,
            inset_y=util.vscalei(10),
            offset_y=8,
            align='top-left',
            fallback=fallback,
        )

    def backResetRows(self):
        # no Roles or Extras here; the albums are one row among others, not the screen's main selection
        rows = {self.SUB_ITEM_LIST_ID: self.subItemListControl,
                self.RELATED_LIST_ID: self.relatedListControl}
        if self.hasTypeRows:
            rows[self.POPULAR_TRACKS_LIST_ID] = self.popularTracksListControl
            rows.update(self.albumTypeListControls)
        return rows

    def onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.setupSummary()
        self.subItemListControl = kodigui.ManagedControlList(self, self.SUB_ITEM_LIST_ID, 5)
        self.relatedListControl = kodigui.ManagedControlList(self, self.RELATED_LIST_ID, 5)
        self.hasTypeRows = windowutils.hasControl(self, self.POPULAR_TRACKS_LIST_ID)
        if self.hasTypeRows:
            self.popularTracksListControl = kodigui.ManagedControlList(self, self.POPULAR_TRACKS_LIST_ID, 5)
            self.albumTypeListControls = dict((cid, kodigui.ManagedControlList(self, cid, 5))
                                              for _attr, cid, _header, _string, _default in self.ALBUM_TYPE_ROWS)
            player.PLAYER.on('started.audio', self.updatePopularPlayingHere)

        self.setup()
        self.initialized = True

        self.setFocusId(self.PLAY_BUTTON_ID)

    def onReInit(self):
        ShowWindow.onReInit(self)
        if self.hasTypeRows:
            self.updatePopularPlayingHere()

    def doClose(self, **kw):
        if self.hasTypeRows:
            player.PLAYER.off('started.audio', self.updatePopularPlayingHere)
        ShowWindow.doClose(self, **kw)

    def onClick(self, controlID):
        if self.hasTypeRows:
            if controlID == self.POPULAR_TRACKS_LIST_ID:
                return self.popularTrackClicked()
            if controlID in self.albumTypeListControls:
                return self.albumListClicked(self.albumTypeListControls[controlID])
        ShowWindow.onClick(self, controlID)

    def hubFocusTier(self, controlID):
        if self.hasTypeRows:
            return self.HUB_FOCUS_TIERS.get(controlID, 0)
        return ShowWindow.hubFocusTier(self, controlID)

    def setup(self):
        self.relatedPaginator = RelatedPaginator(self.relatedListControl, leaf_count=int(self.mediaItem.relatedCount),
                                                 parent_window=self)
        self.updateProperties()
        self.fill()
        self.fillRelated()
        if self.hasTypeRows:
            self.fillTypeRows()
            self.updatePopularPlayingHere()
        # the albums' covers' colours (panel_colors.py), ready for the Album screens they open
        rows = [self.subItemListControl] + list(getattr(self, 'albumTypeListControls', {}).values())
        panel_colors.warmLater([mli.dataSource for control in rows for mli in control if mli.dataSource is not None])

    def playButtonClicked(self, shuffle=False):
        pl = playlist.LocalPlaylist(self.mediaItem.all(), self.mediaItem.getServer(), self.mediaItem)
        pl.startShuffled = shuffle
        self.processCommand(opener.handleOpen(musicplayer.MusicPlayerWindow, track=pl.current(), playlist=pl))

    def popularTrackClicked(self):
        """Plays the Popular Tracks from the one picked, as a list built from the artist's popular tracks listing."""
        mli = self.popularTracksListControl.getSelectedItem()
        if not mli:
            return
        pl = playlist.LocalPlaylist(list(self.mediaItem.popularTracks), self.mediaItem.getServer())
        pl.sourcePath = self.mediaItem.popularTracksKey or ''
        self.processCommand(opener.handleOpen(musicplayer.MusicPlayerWindow, track=mli.dataSource, playlist=pl))

    def updatePopularPlayingHere(self, *args, **kwargs):
        """popular.playing.here: the music playing comes from the Popular Tracks. The Modern (2027) theme's rows need it as well
        as the track's id, so a popular track playing from its album isn't marked as playing here."""
        self.setBoolProperty('popular.playing.here', player.PLAYER.isPlayingAudioFrom(self.mediaItem.popularTracksKey))

    def albumListClicked(self, control):
        mli = control.getSelectedItem()
        if not mli:
            return
        tracks.AlbumWindow.open(album=mli.dataSource, parent_list=control)
        if not mli.dataSource.exists():
            control.removeItem(mli.pos())

    def updateProperties(self):
        self.setSummary(self.mediaItem.summary)
        self.setProperty('thumb', self.mediaItem.defaultThumb.asTranscodedImageURL(*self.THUMB_DIMS[self.mediaItem.type]['main.thumb']))
        self.setProperty('related.header', T(32960, 'Similar Artists'))
        if self.hasTypeRows:
            self.setProperty('popular_tracks.header', T(35065, 'Popular Tracks'))
            self.setProperty('albums.header', T(35072, 'Albums'))
            for _attr, _cid, header, string, default in self.ALBUM_TYPE_ROWS:
                self.setProperty(header, T(string, default))
        self.updateBackgroundFrom(self.mediaItem)

    @busy.dialog()
    def fill(self):
        if self.hasTypeRows:
            # the other album types get their own rows (fillTypeRows())
            self.mediaItem.reload(includeRelated=1, includeRelatedCount=20, includePopularLeaves=1)
            albums = self.mediaItem.albums()
        else:
            self.mediaItem.reload(includeRelated=1, includeRelatedCount=20)
            albums = self.mediaItem.albums() + list(self.mediaItem.otherAlbums)
        # again from the full artist: one from the music grid comes without its biography
        self.setSummary(self.mediaItem.summary)
        self.setProperty('artist.title', self.mediaItem.title)
        genres = u' / '.join([g.tag for g in util.removeDups(self.mediaItem.genres())][:6])
        self.setProperty('artist.genre', genres)
        # the Modern (2027) theme's rows keep the server's order (fillAlbumRow()); PM4K's one row merges every type, by year
        self.fillAlbumRow(self.subItemListControl, albums, by_year=not self.hasTypeRows)

    def fillAlbumRow(self, control, albums, by_year=False):
        """by_year: sorted by year. Otherwise the server's order: the library's own "How to sort the albums for
        artists" (albumSort - newest first, oldest first or by name), which /children honours; a local sort overrode
        it."""
        items = []
        idx = 0
        for album in (sorted(albums, key=lambda x: x.year) if by_year else albums):
            mli = self.createListItem(album)
            if mli:
                mli.setProperty('index', str(idx))
                mli.setProperty('year', album.year)
                mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/music.png')
                items.append(mli)
                idx += 1

        control.reset()
        control.addItems(items)

    def fillTypeRows(self):
        """The Modern (2027) theme's rows: one per album type, and the Popular Tracks, each with its album under it."""
        for attr, cid, _header, _string, _default in self.ALBUM_TYPE_ROWS:
            self.fillAlbumRow(self.albumTypeListControls[cid], getattr(self.mediaItem, attr))

        items = []
        for idx, track in enumerate(self.mediaItem.popularTracks):
            mli = kodigui.ManagedListItem(track.title or '', data_source=track)
            mli.setProperty('index', str(idx))
            mli.setProperty('track.ID', track.ratingKey)
            mli.setProperty('track.album', track.parentTitle or '')
            mli.setProperty('track.duration', util.simplifiedTimeDisplay(track.duration.asInt()))
            items.append(mli)

        self.popularTracksListControl.reset()
        self.popularTracksListControl.addItems(items)
