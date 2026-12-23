# coding=utf-8
from __future__ import absolute_import

import os

from kodi_six import xbmc
from kodi_six import xbmcgui
from plexnet import plexplayer, media, plexobjects, util as pnUtil, plexapp, plexlibrary, playlist, playqueue

from lib import metadata
from lib import version_ranking, version_sources
from lib import player
from lib import util
from lib.util import T
from lib.language_util import getNativeLanguages
from . import busy
from . import copies
from . import dropdown
from . import grid_labels
from . import info
from . import kodigui
from . import opener
from . import optionsdialog
from . import pagination
from . import playersettings
from . import search
from . import videoplayer
from . import version_menu
from . import watchtogether
from . import windowutils
from .mixins.ratings import RatingsMixin
from .mixins.playbackbtn import PlaybackBtnMixin
from .mixins.thememusic import ThemeMusicMixin
from .mixins.watchlist import WatchlistUtilsMixin, autoRemoveFromWatchlist
from .mixins.roles import RolesMixin
from .mixins.common import CommonMixin
from .mixins.tasks import TasksMixin
from .mixins.playbackreturn import PlaybackReturnMixin

VIDEO_RELOAD_KW = dict(includeExtras=1, includeExtrasCount=10, includeChapters=1, includeReviews=1)


def yearLine(item):
    """A row tile's second line under PM4K's themes: the bare year."""
    return str(item.year) if item.year else ''


class RelatedPaginator(pagination.BaseRelatedPaginator):
    # the tiles' second line
    yearLine = staticmethod(yearLine)

    def getData(self, offset, amount):
        return self.parentWindow.video.getRelated(offset=offset, limit=amount)

    def createListItem(self, rel):
        return kodigui.ManagedListItem(
            rel.title or '',
            self.yearLine(rel),
            thumbnailImage=rel.defaultThumb.asTranscodedImageURL(*self.parentWindow.RELATED_DIM),
            data_source=rel
        )


class CollectionPaginator(pagination.BaseRelatedPaginator):
    initialPageSize = 10
    pageSize = 8
    orphans = 4
    thumbFallback = 'script.plex/thumb_fallbacks/movie.png'
    # the tiles' second line
    yearLine = staticmethod(yearLine)

    def setup(self, server, path):
        self._server = server
        self._path = path
        return self

    @property
    def initialPage(self):
        data = self.getData(self.offset, self.initialPageSize)
        if data:
            self._lastAmount = self._currentAmount
            self._currentAmount = len(data)
            return data

    def getData(self, offset, amount):
        items = plexobjects.listItems(self._server, self._path, offset=offset, limit=amount)
        if not self.leafCount:
            self.leafCount = int(items.totalSize or 0) or len(items)
        return items

    def createListItem(self, item):
        return kodigui.ManagedListItem(
            item.title or '',
            self.yearLine(item),
            thumbnailImage=item.defaultThumb.asTranscodedImageURL(*self.parentWindow.RELATED_DIM),
            data_source=item
        )

    def prepareListItem(self, item, mli):
        mli.setProperty('unwatched', not item.isWatched and '1' or '')
        mli.setBoolProperty('watched', item.isPlayed)
        mli.setProperty('progress', util.getProgressImage(item))


class RelatedRowPaginator(pagination.ContinuousRowMixin, RelatedPaginator):
    yearLine = staticmethod(grid_labels.editionLine)


class CollectionRowPaginator(pagination.ContinuousRowMixin, CollectionPaginator):
    yearLine = staticmethod(grid_labels.editionLine)


class PrePlayWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin, RatingsMixin,
                    PlaybackBtnMixin, ThemeMusicMixin, RolesMixin, CommonMixin, WatchlistUtilsMixin, TasksMixin,
                    PlaybackReturnMixin):
    xmlFile = 'script-plex-pre_play.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    supportsAutoPlay = True
    # back-out of preplay can leave the window lingering on the stack until a parent
    # re-activate; actively dismiss it on NAV_BACK (see ControlledWindow.onAction)
    dismissOnClose = True

    THUMB_POSTER_DIM = util.scaleResolution(347, 518)
    RELATED_DIM = util.scaleResolution(268, 402)
    EXTRA_DIM = util.scaleResolution(329, 185)
    ROLES_DIM = util.scaleResolution(334, 334)
    PREVIEW_DIM = util.scaleResolution(343, 193)
    CLEAR_LOGO_DIM = util.scaleResolution(560, 68)

    ROLES_LIST_ID = 400
    REVIEWS_LIST_ID = 401
    EXTRA_LIST_ID = 402
    RELATED_LIST_ID = 403
    COLLECTION_LIST_IDS = [404, 405, 406]

    OPTIONS_GROUP_ID = 200
    PROGRESS_IMAGE_ID = 250

    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202

    MAIN_BUTTON_GROUP_ID = 300
    INFO_BUTTON_ID = 304
    PLAY_BUTTON_ID = 302
    # the Modern (2027) theme splits Play into these two for a part-watched video (in.progress, setProgressProperties())
    RESUME_BUTTON_ID = 305
    RESTART_BUTTON_ID = 307
    hasResumeButtons = False  # set in onFirstInit() from the template
    TRAILER_BUTTON_ID = 303
    STREAM_SETTINGS_BUTTON_ID = 325
    SETTINGS_BUTTON_ID = 305
    OPTIONS_BUTTON_ID = 306
    MEDIA_BUTTON_ID = 307

    POSSIBLE_PLAY_BUTTON_IDS = [302, 2302, 2303, 2304, 2305]

    PLAYER_STATUS_BUTTON_ID = 204

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        PlaybackBtnMixin.__init__(self)
        WatchlistUtilsMixin.__init__(self)
        TasksMixin.__init__(self)
        PlaybackReturnMixin.__init__(self)
        self._progressHooked = False
        self.video = kwargs.get('video')
        self.parentList = kwargs.get('parent_list')
        self.fromWatchlist = kwargs.get('from_watchlist', False)
        self.isExternal = kwargs.get('external_item', False)
        self.directlyFromWatchlist = kwargs.get('directly_from_watchlist')
        self.is_watchlisted = kwargs.get('is_watchlisted', False)
        self.startOver = kwargs.get('start_over')
        self.videos = None
        self.exitCommand = None
        self.trailer = None
        self.lastFocusID = None
        self.lastNonOptionsFocusID = None
        self.initialized = False
        self.relatedPaginator = None
        self.collectionPaginators = [None, None, None]
        self.openedWithAutoPlay = False
        self.fromPlayback = False
        self._watchlistPlaybackScope = None
        self.useBGM = False

    def doClose(self, **kw):
        self.invalidatePlaybackReturn(closed=True)
        self._removeProgressHook()
        self.relatedPaginator = None
        TasksMixin.doClose(self)
        kodigui.ControlledWindow.doClose(self)

    def onFirstInit(self):
        if windowutils.hasControl(self, 9221):
            self.setupArtworkHeader()
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.setupSummary()
        self._setupProgressHook()
        self.extraListControl = kodigui.ManagedControlList(self, self.EXTRA_LIST_ID, 5)
        self.relatedListControl = kodigui.ManagedControlList(self, self.RELATED_LIST_ID, 5)
        self.rolesListControl = kodigui.ManagedControlList(self, self.ROLES_LIST_ID, 5)
        self.reviewsListControl = kodigui.ManagedControlList(self, self.REVIEWS_LIST_ID, 5)
        self.collectionListControls = [kodigui.ManagedControlList(self, lid, 5) for lid in self.COLLECTION_LIST_IDS]
        self.setBoolProperty("is_watchlisted", self.is_watchlisted)

        self.progressImageControl = self.getControl(self.PROGRESS_IMAGE_ID)
        # without them (PM4K's own template): Play and its In Progress menu
        self.hasResumeButtons = windowutils.hasControl(self, self.RESUME_BUTTON_ID)
        self.setup()
        self.initialized = True

        if not util.getSetting("slow_connection") and not self.openedWithAutoPlay:
            self.themeMusicInit(self.video, locations=[os.path.dirname(s.part.file) for s in self.video.videoStreams])

    def doAutoPlay(self, blind=False):
        # First reload the video to get all the other info
        self.video.reload(checkFiles=1, **VIDEO_RELOAD_KW)
        selected = version_menu.direct(self.video, restart=bool(self.startOver))
        if selected is None:
            return False
        self.video = selected
        self.openedWithAutoPlay = True
        return self.playVideo(from_auto_play=True)

    @busy.dialog()
    def onReInit(self):
        PlaybackBtnMixin.onReInit(self)
        self.themeMusicReinit(self.video)
        if self.fromPlayback:
            self.fromPlayback = False
            self.applyPlaybackProgress(self.video)
            self.refreshInfo(from_reinit=True)
            self.initialized = True
            state = self._returnProgress.get(str(self.video.ratingKey))
            self.startPlaybackReturn([(self.video, dict(checkFiles=1, **VIDEO_RELOAD_KW))],
                                     completed=(str(self.video.ratingKey),) if state is True else (),
                                     watchlist_ref=self.video)
            return
        self.initialized = False
        if util.getSetting("slow_connection"):
            self.progressImageControl.setWidth(1)
            self.setProperty('remainingTime', T(32914, "Loading"))
        self.video.reload(checkFiles=1, fromMediaChoice=self.video.mediaChoice is not None, skip_cache=True, **VIDEO_RELOAD_KW)
        # the account may have come back online meanwhile; its watchlisted state is asked for below
        self.watchlist_reinit(self.video)
        removed_from_wl = False
        if self.fromPlayback:
            removed_from_wl = self.wl_auto_remove(self.video)
        self.fromPlayback = False
        self.refreshInfo(from_reinit=True)

        if not removed_from_wl:
            self.checkIsWatchlisted(self.video)
        self.initialized = True

    def onBlindClose(self):
        self._removeProgressHook()
        if self.fromPlayback and self.openedWithAutoPlay and not self.started:
            from lib import playback_sync
            scope = (playback_sync.accountScope(), str(self.video.server.uuid), str(self.video.ratingKey),
                     playback_sync.readRevision(self.video.server))
            self.applyPlaybackProgress(self.video)
            with self._returnLock:
                complete = (self._watchlistPlaybackScope == scope
                            and self._returnProgress.get(str(self.video.ratingKey)) is True)
                self._watchlistPlaybackScope = None
            autoRemoveFromWatchlist(self.video, fully_watched=complete)

    def _setupProgressHook(self):
        if not self._progressHooked:
            player.PLAYER.on('video.progress', self.onVideoProgress)
            self._progressHooked = True

    def _removeProgressHook(self):
        if self._progressHooked:
            player.PLAYER.off('video.progress', self.onVideoProgress)
            self._progressHooked = False

    def onVideoProgress(self, data=None, **kwargs):
        video = player.PLAYER.video
        if (data and video and not self._returnClosed and str(data[2]) == str(self.video.ratingKey)
                and str(video.server.uuid) == str(self.video.server.uuid)):
            self.storePlaybackProgress(self.video, data[3])

    def onPlaybackReturnMetadata(self, data):
        if str(self.video.ratingKey) in data:
            self.refreshInfo(from_reinit=True)

    def refreshInfo(self, from_reinit=False):
        generation = self._returnGeneration
        oldFocusId = self.getFocusId()

        util.setGlobalProperty('hide.resume', '' if self.video.viewOffset.asInt() else '1')
        # skip setting background when coming from reinit (other window) if we've focused something other than main
        self.setInfo(skip_bg=from_reinit and not (self.PLAY_BUTTON_ID <= oldFocusId <= self.MEDIA_BUTTON_ID))

        if not from_reinit:
            show_reviews = util.getSetting('show_reviews1')
            if show_reviews:
                if "watched" in show_reviews and "unwatched" not in show_reviews:
                    self.fillReviews()

            self.fillRelated()
        xbmc.sleep(100)

        # Kodi sleep pumps callbacks, including Back and a new playback request.
        if (self._closing or self._returnClosed or generation != self._returnGeneration
                or not self.is_current_window):
            return
        # any of the play buttons: a resumed-then-finished video goes from Resume/Restart back to Play
        playButtons = ((self.PLAY_BUTTON_ID, self.RESUME_BUTTON_ID, self.RESTART_BUTTON_ID) if self.hasResumeButtons
                       else (self.PLAY_BUTTON_ID,))
        if oldFocusId in playButtons:
            self.focusPlayButton()

    def onAction(self, action):
        if self.backFromSidebar(action):
            return
        try:
            controlID = self.getFocusId()

            if (not controlID and self.hasResumeButtons and self.initialized and not self.fromWatchlist
                    and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT,
                                   xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN)):
                self.focusPlayButton()
                return
            if not controlID and self.lastFocusID and not action == xbmcgui.ACTION_MOUSE_MOVE:
                self.setFocusId(self.lastFocusID)

            if action == xbmcgui.ACTION_CONTEXT_MENU:
                if self.hasResumeButtons and controlID in (self.PLAY_BUTTON_ID, self.RESUME_BUTTON_ID, self.RESTART_BUTTON_ID):
                    self.showPlayChoices(in_progress=controlID != self.PLAY_BUTTON_ID, streams=True,
                                         multiple=bool(self.getProperty('media.multiple')))
                    return
                if controlID == self.PLAY_BUTTON_ID:
                    if version_menu.valid(self) and self.getProperty('media.multiple'):
                        # no Resume and Restart buttons here: this menu is where a resume point offers them
                        play = [(T(32316, 'Resume'), lambda: self.playVideo(resume=True)),
                                (T(32317, 'Play from beginning'), lambda: self.playVideo(resume=False))] \
                            if self.video.viewOffset.asInt() else None
                        self.showPlayChoices(streams=True, multiple=True, play=play)
                        return
                    self.playVideo(force_resume_menu=True)
                    return

                if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)):
                    self.lastNonOptionsFocusID = self.lastFocusID
                    self.setFocusId(self.OPTIONS_GROUP_ID)
                    return
                else:
                    if self.lastNonOptionsFocusID:
                        self.setFocusId(self.lastNonOptionsFocusID)
                        self.lastNonOptionsFocusID = None
                        return

            elif action == xbmcgui.ACTION_NAV_BACK:
                if self.handleBack():
                    return

            elif self.isWatchedAction(action) and xbmc.getCondVisibility('ControlGroup({}).HasFocus(0)'.format(self.MAIN_BUTTON_GROUP_ID)):
                self.toggleWatched(self.video)
                return

            elif action == xbmcgui.ACTION_LAST_PAGE and xbmc.getCondVisibility('ControlGroup({}).HasFocus(0)'.format(self.MAIN_BUTTON_GROUP_ID)):
                next(self)
            elif action == xbmcgui.ACTION_NEXT_ITEM:
                self.setFocusId(300)
                next(self)
            elif action == xbmcgui.ACTION_FIRST_PAGE and xbmc.getCondVisibility('ControlGroup({}).HasFocus(0)'.format(self.MAIN_BUTTON_GROUP_ID)):
                self.prev()
            elif action == xbmcgui.ACTION_PREV_ITEM:
                self.setFocusId(300)
                self.prev()

            elif action == xbmcgui.ACTION_MOVE_UP and controlID in (self.REVIEWS_LIST_ID,
                                                                    self.ROLES_LIST_ID,
                                                                    self.EXTRA_LIST_ID):
                self.updateBackgroundFrom(self.video)

            if controlID == self.RELATED_LIST_ID:
                if self.relatedPaginator.boundaryHit:
                    self.relatedPaginator.paginate()
                    return
                elif action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                    self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)

            if controlID in self.COLLECTION_LIST_IDS:
                idx = self.COLLECTION_LIST_IDS.index(controlID)
                paginator = self.collectionPaginators[idx]
                if paginator and paginator.boundaryHit:
                    paginator.paginate()
                    return
        except:
            util.ERROR()

        kodigui.ControlledWindow.onAction(self, action)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == self.EXTRA_LIST_ID:
            self.openItem(self.extraListControl)
        elif controlID == self.RELATED_LIST_ID:
            self.openItem(self.relatedListControl)
        elif controlID in self.COLLECTION_LIST_IDS:
            self.openItem(self.collectionListControls[self.COLLECTION_LIST_IDS.index(controlID)])
        elif controlID == self.ROLES_LIST_ID:
            if not self.roleClicked():
                return
        elif controlID == self.PLAY_BUTTON_ID:
            self.playVideo()
        # 305 and 307 are Resume and Restart only under the Modern (2027) theme: PM4K's themes have Settings and Media there
        elif self.hasResumeButtons and controlID == self.RESUME_BUTTON_ID:
            self.playVideo(resume=True)
        elif self.hasResumeButtons and controlID == self.RESTART_BUTTON_ID:
            self.playVideo(resume=False)
        elif controlID in self.WL_RELEVANT_BTNS and self.fromWatchlist and self.wl_availability:
            self.wl_item_opener(self.video, self.openItem)
        elif controlID in self.WL_BTN_STATE_BTNS:
            is_watchlisted = self.toggleWatchlist(self.video)
            self.waitAndSetFocus(self.WL_BTN_STATE_WATCHLISTED if is_watchlisted else self.WL_BTN_STATE_NOT_WATCHLISTED)
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID == self.INFO_BUTTON_ID:
            self.infoButtonClicked()
        elif controlID == self.SETTINGS_BUTTON_ID or (self.hasResumeButtons and controlID == self.STREAM_SETTINGS_BUTTON_ID):
            self.settingsButtonClicked()
        elif controlID == self.TRAILER_BUTTON_ID:
            self.openItem(item=self.trailer)
        elif controlID == windowutils.SUMMARY_BUTTON_ID:
            self.showFullSummary(self.video.title)
        elif controlID == self.OPTIONS_BUTTON_ID:
            self.optionsButtonClicked()
        elif controlID in (self.MEDIA_BUTTON_ID, version_menu.BUTTON):
            self.mediaButtonClicked()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()

    def onFocus(self, controlID):
        self.trackSidebarFocus(controlID)
        if self.sidebarHasFocus(controlID):
            return  # Keep the detail row and scroll position while the rail has focus.
        self.lastFocusID = controlID
        self.setRowFocused(399 < controlID < 500)

        if 399 < controlID < 500:
            self.setProperty('hub.focus', str(controlID - 400))

            if controlID == self.RELATED_LIST_ID:
                self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)

        if self.hasResumeButtons and not (399 < controlID < 500):
            self.setProperty('hub.focus', '0')
            self.setProperty('on.extras', '')
            return

        if xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + ControlGroup(300).HasFocus(0)'):
            self.setProperty('on.extras', '')
        elif xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + !ControlGroup(300).HasFocus(0)'):
            self.setProperty('on.extras', '1')

    def toggleWatched(self, item, state=None, **kw):
        watched = super(PrePlayWindow, self).toggleWatched(item, state=state, **kw)
        if watched is None:
            return

        if watched:
            self.wl_auto_remove(self.video)
            self.checkIsWatchlisted(self.video)
        self.refreshInfo()
        util.MONITOR.watchStatusChanged()

    def sidebarSectionKey(self):
        return windowutils.librarySectionKey(getattr(self, 'video', None))

    def searchButtonClicked(self):
        self.processCommand(search.dialog(self, section_id=self.video.getLibrarySectionId() or None))

    MODERN_ACTION_ROW_IDS = (304, 302, 305, 307, 326, 2302, 2303, 2304, 2305, 303, 308, 309, 325, 306)

    def actionRowAnchor(self, control_id, fallback=None):
        if not kodigui.themeShipsTemplates():
            return None
        return kodigui.anchorBelowControl(
            self,
            control_id,
            origin=(105, util.vscalei(585)),
            siblings=self.MODERN_ACTION_ROW_IDS,
            default_width=70,
            default_height=util.vscalei(51),
            inset_x=8,
            inset_y=util.vscalei(10),
            offset_y=8,
            align='top-left',
            fallback=fallback,
        )

    def settingsButtonClicked(self):
        if not self.video.mediaChoice:
            playerObject = plexplayer.PlexPlayer(self.video)
            playerObject.build()
        anchor = self.actionRowAnchor(
            self.STREAM_SETTINGS_BUTTON_ID,
            fallback=(175, util.vscalei(660), 'top-left'),
        )
        playersettings.showDialog(video=self.video, non_playback=True, anchor=anchor)
        self.setAudioAndSubtitleInfo()

    def infoButtonClicked(self):
        if kodigui.themeShipsTemplates():
            # the Modern (2027) theme's media details popup: the screen behind shows the rest
            info.showMediaDetails(self.video)
            return
        opener.handleOpen(
            info.InfoWindow,
            title=self.video.defaultTitle,
            sub_title=self.getProperty('info'),
            thumb=self.video.type == 'episode' and self.video.thumb or self.video.defaultThumb,
            thumb_fallback='script.plex/thumb_fallbacks/{0}.png'.format(self.video.type == 'episode' and 'show' or 'movie'),
            info=self.video.summary,
            background=self.getProperty('background'),
            is_16x9=self.video.type == 'episode',
            video=self.video
        )

    def optionsButtonClicked(self):
        options = []

        inProgress = self.video.viewOffset.asInt()
        if not self.video.isWatched or inProgress:
            options.append({'key': 'mark_watched', 'display': T(32319, 'Mark Played')})
        if self.video.isWatched or inProgress:
            options.append({'key': 'mark_unwatched', 'display': T(32318, 'Mark Unplayed')})

        options.append(dropdown.SEPARATOR)

        if self.video.type == 'episode':
            options.append({'key': 'to_season', 'display': T(32400, 'Go to Season')})
            options.append({'key': 'to_show', 'display': T(32323, 'Go to Show')})

        if self.video.type in ('episode', 'movie'):
            section_title = self.video.getLibrarySectionTitle()
            if section_title:
                options.append({'key': 'to_section', 'display': T(32324, u'Go to {0}').format(section_title)})

        if watchtogether.offers(self.video):
            options.append({'key': 'watch_together', 'display': T(35260, 'Watch together')})

        if plexapp.ACCOUNT.isAdmin:
            options.append(dropdown.SEPARATOR)
            options.append({'key': 'refresh', 'display': T(33719, 'Refresh metadata')})

            if self.video.server.allowsMediaDeletion:
                options.append({'key': 'delete', 'display': T(32322, 'Delete')})

        if 'items' in util.getSetting('cache_requests'):
            options.append({'key': 'cache_reset', 'display': T(33728, "Clear cache for item")})
        # if xbmc.getCondVisibility('Player.HasAudio') and self.section.TYPE == 'artist':
        #     options.append({'key': 'add_to_queue', 'display': 'Add To Queue'})

        # if False:
        #     options.append({'key': 'add_to_playlist', 'display': 'Add To Playlist'})
        if self.hasResumeButtons:
            anchor = self.actionRowAnchor(
                self.OPTIONS_BUTTON_ID,
                fallback=(315, util.vscalei(660), 'top-left'),
            )
            choice = dropdown.showDetailMenu(options, anchor=anchor)
        else:
            x = 880
            if not util.getGlobalProperty('hide.resume'):
                x += 106
            if self.getProperty('trailer.button'):
                x += 106
            pos = (x, 618)
            choice = dropdown.showDropdown(options, pos, close_direction='left')
        if not choice:
            return

        if choice['key'] == 'play_next':
            xbmc.executebuiltin('PlayerControl(Next)')
        elif choice['key'] == 'mark_watched':
            self.toggleWatched(self.video, state=True, **VIDEO_RELOAD_KW)
        elif choice['key'] == 'mark_unwatched':
            self.toggleWatched(self.video, state=False, **VIDEO_RELOAD_KW)
        elif choice['key'] == 'to_season':
            self.processCommand(opener.open(self.video.parentRatingKey))
        elif choice['key'] == 'to_show':
            self.processCommand(opener.open(self.video.grandparentRatingKey))
        elif choice['key'] == 'to_section':
            self.cameFrom = "library"
            section = plexlibrary.LibrarySection.fromFilter(self.video)
            self.processCommand(opener.sectionClicked(section,
                                                      came_from=self.video.ratingKey)
                                )
        elif choice['key'] == 'watch_together':
            watchtogether.start(self.video, self)
        elif choice['key'] == 'delete':
            self.delete()
        elif choice['key'] == 'refresh':
            self.video.refresh()
            self.video.reload(checkFiles=1, **VIDEO_RELOAD_KW)
            self.refreshInfo()
        elif choice["key"] == "cache_reset":
            try:
                util.DEBUG_LOG('Clearing requests cache for {}...', self.video)
                self.video.clearCache()
                self.video.reload(checkFiles=1, **VIDEO_RELOAD_KW)
                self.refreshInfo()
            except Exception as e:
                util.DEBUG_LOG("Couldn't clear cache: {}", e)

    def mediaButtonClicked(self):
        if version_menu.choose(self):
            return
        options = []
        for version in self.video.media:
            ind = ''
            if self.video.mediaChoice and version.id == self.video.mediaChoice.media.id:
                ind = 'script.plex/home/device/check.png'
            options.append({'key': version, 'display': version.versionString(), 'indicator': ind})
        heading = T(32450, 'Choose Version')
        if self.hasResumeButtons:
            anchor = self.actionRowAnchor(
                version_menu.BUTTON,
                fallback=(315, util.vscalei(660), 'top-left'),
            )
            choice = dropdown.showDetailMenu(options, heading=heading, anchor=anchor)
        else:
            choice = dropdown.showDropdown(options, header=heading, with_indicator=True)
        if not choice:
            return False

        copies.chooseVersion(self.video, choice['key'])
        self.setInfo()

    def delete(self):
        button = optionsdialog.show(
            T(32326, 'Really delete?'),
            T(33035, "Delete {}: {}?").format(type(self.video).__name__, self.video.defaultTitle),
            T(32328, 'Yes'),
            T(32329, 'No')
        )

        if button != 0:
            return

        if self._delete():
            self.dismiss()
        else:
            util.messageDialog(T(32330, 'Message'), T(32331, 'There was a problem while attempting to delete the media.'))

    @busy.dialog()
    def _delete(self):
        success = self.video.delete()
        util.LOG('Media DELETE: {0} - {1}', self.video, success and 'SUCCESS' or 'FAILED')
        return success

    def getVideos(self):
        if not self.videos:
            if self.video.TYPE == 'episode':
                self.videos = self.video.show().episodes()

        if not self.videos:
            return False

        return True

    def next(self):
        self.invalidatePlaybackReturn(clear_progress=True)
        if not self._next():
            return
        self.setup()

    __next__ = next

    @busy.dialog()
    def _next(self):
        if self.parentList:
            origin = getattr(self, 'versionOrigin', None) or self.video
            mli = self.parentList.getListItemByDataSource(origin)
            if not mli:
                return False

            pos = mli.pos() + 1
            if not self.parentList.positionIsValid(pos):
                pos = 0

            self.video = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getVideos():
                return False

            if self.video not in self.videos:
                return False

            pos = self.videos.index(self.video)
            pos += 1
            if pos >= len(self.videos):
                pos = 0

            self.video = self.videos[pos]

        return True

    def prev(self):
        self.invalidatePlaybackReturn(clear_progress=True)
        if not self._prev():
            return
        self.setup()

    @busy.dialog()
    def _prev(self):
        if self.parentList:
            origin = getattr(self, 'versionOrigin', None) or self.video
            mli = self.parentList.getListItemByDataSource(origin)
            if not mli:
                return False

            pos = mli.pos() - 1
            if pos < 0:
                pos = self.parentList.size() - 1

            self.video = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getVideos():
                return False

            if self.video not in self.videos:
                return False

            pos = self.videos.index(self.video)
            pos -= 1
            if pos < 0:
                pos = len(self.videos) - 1

            self.video = self.videos[pos]

        return True

    def resumeChoice(self, from_auto_play=False, force_resume_menu=False, resume=None):
        """Whether playback resumes: True or False, or None when the user backed out of the In Progress menu.
        resume: the choice already made (the Modern (2027) theme's Resume and Restart buttons), so nothing is asked."""
        if resume is not None:
            return bool(resume and self.video.viewOffset.asInt())

        resume = False
        if self.video.viewOffset.asInt() and not self.startOver:
            if not util.getSetting('assume_resume') or force_resume_menu:
                resume_anchor = None
                if self.hasResumeButtons:
                    resume_anchor = self.actionRowAnchor(
                        self.RESUME_BUTTON_ID if self.video.viewOffset.asInt() else self.PLAY_BUTTON_ID
                    )
                choice = dropdown.showResumeMenu(
                    self.video.viewOffset.asInt(), self.hasResumeButtons or (from_auto_play and kodigui.themeShipsTemplates()),
                    (660, 441), dialog_props=self.dialogProps if from_auto_play else None, anchor=resume_anchor)

                if not choice:
                    return None

                if choice['key'] == 'resume':
                    resume = True
            else:
                resume = True
        return resume

    def playVideo(self, from_auto_play=False, force_resume_menu=False, resume=None):
        if self.playBtnClicked:
            return
        # Play holds the film and its resume decision while it prepares and plays them: a lookup finishing meanwhile
        # leaves both alone (version_menu.load()), and looks again once Play lets go, cancelled or played
        self.playBtnClicked = self.versionHeld = True
        started = False
        try:
            started = self._playVideo(from_auto_play, force_resume_menu, resume)
            return started
        finally:
            self.versionHeld = False
            if not started or from_auto_play:
                self.playBtnClicked = False
            if vars(self).pop('versionDeferred', False):
                version_menu.load(self, same_visit=True)

    def _playVideo(self, from_auto_play, force_resume_menu, resume):
        if not version_menu.ready(self, restart=resume is False or self.startOver):
            return
        # read first: a Play that stops here must not leave the answer for the next file of this item
        confirmed = vars(self.video).pop('versionConfirmed', None)
        if not self.video.available():
            util.messageDialog(T(32312, 'Unavailable'), T(32313, 'This item is currently unavailable.'))
            return

        if resume is None and not self.startOver:
            resume = confirmed
        resume = self.resumeChoice(from_auto_play, force_resume_menu, resume)
        if resume is None:
            return

        self.fromPlayback = True
        self.invalidatePlaybackReturn(clear_progress=True)
        from lib import playback_sync
        self._watchlistPlaybackScope = (playback_sync.accountScope(), str(self.video.server.uuid),
                                       str(self.video.ratingKey), playback_sync.readRevision(self.video.server))
        self._setupProgressHook()

        preRoll = util.getUserSetting('preplay_preroll', False)
        preRollFirst = util.getUserSetting('preplay_preroll_first', True)
        trailers = 5 - util.getUserSetting('preplay_trailers', 5)
        # play playqueue if necessary (trailer preplay or plex told us to preplay something)
        if not resume:
            if preRoll or trailers:
                pq = playqueue.createPlayQueueForItem(self.video, use_async=False, method="POST",
                                                          extrasPrefixCount=trailers)

                _items = [item for item in pq.items if item.get('type') == 'clip']
                for item in _items:
                    item.isExtra = True

                if preRoll and preRollFirst and trailers:
                    items = []
                    # move prerolls to the front
                    for item in reversed(_items):
                        if not item.get('subtype'):
                            # pre-roll detected
                            items.insert(0, item)
                    for item in _items:
                        if item.get('subtype') == 'trailer':
                            items.append(item)
                else:
                    # use server pq as is, but filter out prerolls if not wanted
                    items = list(filter(lambda x: x.get('subtype') == "trailer", _items)) if not preRoll else _items

                items.append(self.video)

                pl = playlist.LocalPlaylist(items, self.video.getServer())
                self.processCommand(
                    videoplayer.play(play_queue=pl, bgm=self.useBGM))
                return True

        self.processCommand(videoplayer.play(video=self.video, resume=resume, bgm=self.useBGM))
        return True

    def openItem(self, control=None, item=None, inherit_from_watchlist=True, server=None, is_watchlisted=False, **kw):
        if not item:
            mli = control.getSelectedItem()
            if not mli:
                return
            item = mli.dataSource

        self.processCommand(opener.open(item, from_watchlist=self.fromWatchlist if inherit_from_watchlist else False,
                                        server=server, is_watchlisted=is_watchlisted, **kw))

    def focusPlayButton(self, extended=False):
        if extended:
            self.setFocusId(self.wl_play_button_id)
            return
        # Resume, not Play, for a part-watched video when the theme splits Play (in.progress hides Play there)
        button_id = self.PLAY_BUTTON_ID
        if self.hasResumeButtons and self.getProperty('in.progress'):
            button_id = self.RESUME_BUTTON_ID
        try:
            if not self.getFocusId() == button_id:
                if button_id != self.PLAY_BUTTON_ID:
                    # its <visible> follows a property just set: Kodi may not have shown it yet
                    kodigui.waitForVisibility(button_id, amount=0.25)
                self.setFocusId(button_id)
        except (SystemError, RuntimeError):
            util.ERROR()
            self.setFocusId(button_id)

    def setup(self):
        self.loadVideoDetails()
        if self.hasResumeButtons:
            # The row is visible now and the loading dialog has released remote focus.
            if not self.fromWatchlist:
                self.focusPlayButton()
            else:
                self.focusWithoutWatchlist(fallback=self.ROLES_LIST_ID)

    @busy.dialog()
    def loadVideoDetails(self):
        if not self.hasResumeButtons:
            self.focusPlayButton()
        self.watchlist_setup(self.video)

        util.DEBUG_LOG('PrePlay: Showing video info: {0}', self.video)
        if self.video.type == 'episode':
            self.setProperty('preview.yes', '1')
        elif self.video.type == 'movie':
            self.setProperty('preview.no', '1')

        if self.isExternal:
            # fixme, multiple? choice?
            self.video.related_source = "more-from-credits"
        self.video.reload(checkFiles=1, **VIDEO_RELOAD_KW)
        try:
            cls = RelatedRowPaginator if pagination.continuousRows(self.fromWatchlist) else RelatedPaginator
            self.relatedPaginator = cls(self.relatedListControl, leaf_count=int(self.video.relatedCount),
                                        parent_window=self)
        except ValueError:
            raise util.NoDataException

        if self.fromWatchlist:
            self.watchlistItemAvailable(self.video, shortcut_watchlisted=self.directlyFromWatchlist)
        if not self.directlyFromWatchlist:
            self.checkIsWatchlisted(self.video)

        if not self.fromWatchlist and self.video.TYPE == 'movie' and len(self.video.media) > 1:
            version_ranking.apply_automatic(version_sources.sources(self.video))
        self.setInfo()
        if not self.fromWatchlist:
            version_menu.load(self)
        self.setBoolProperty("initialized", True)
        if not self.hasResumeButtons:
            self.focusWithoutWatchlist(fallback=self.ROLES_LIST_ID)
        self.batch_simple([(self.fillRoles, None, None),
                           (self.fillReviews, None, None),
                           (self.fillExtras, None, None),
                           (self.fillRelated, None, None),
                           (self.fillCollections, None, None)])

    def handleBack(self):
        return self.backToRowStartOrRetract()

    def backResetRows(self):
        rows = {self.ROLES_LIST_ID: self.rolesListControl,
                self.REVIEWS_LIST_ID: self.reviewsListControl,
                self.EXTRA_LIST_ID: self.extraListControl,
                self.RELATED_LIST_ID: self.relatedListControl}
        rows.update(zip(self.COLLECTION_LIST_IDS, self.collectionListControls))
        return rows

    def setProgressProperties(self):
        """in.progress and resume.timeleft: the Modern (2027) theme's Resume ("50m left") and Restart in place of Play for a
        part-watched video. Cleared otherwise, so the previous video's never show. An offset without a duration keeps
        Play, which resumes it anyway (playVideo())."""
        view_offset = self.video.viewOffset.asInt()
        duration = self.video.duration.asInt()
        in_progress = bool(view_offset and duration) and not self.fromWatchlist
        self.setBoolProperty('in.progress', in_progress)
        self.setProperty('resume.timeleft', in_progress and T(33615, "{time} left").format(
            time=util.remainingTimeToShortText(duration - view_offset)) or '')

    def setInfo(self, skip_bg=False):
        if not skip_bg:
            self.updateBackgroundFrom(self.video)
        self.setProperty('title', self.video.title)
        tall_logo = self.hasResumeButtons
        logo_size = util.scaleResolution(722, 162) if tall_logo else self.CLEAR_LOGO_DIM
        self.setProperty('clear.logo', util.clearLogoFrom(self.video, *logo_size, allow_tall=tall_logo))
        self.setProperty('duration', self.video.duration and util.durationToText(self.video.duration.asInt()))
        self.setSummary(self.video.summary.strip().replace('\t', ' '))
        self.setProperty('unwatched', not self.video.isWatched and '1' or '')
        self.setBoolProperty('watched', self.video.isPlayed)
        self.setBoolProperty('disable_playback', self.fromWatchlist)
        self.setProgressProperties()

        directors = u' / '.join([d.tag for d in self.video.directors()][:3])
        directorsLabel = len(self.video.directors) > 1 and T(32401, u'DIRECTORS').upper() or T(32383, u'DIRECTOR').upper()
        self.setProperty('directors', directors and u'{0}    {1}'.format(directorsLabel, directors) or '')
        writers = u' / '.join([r.tag for r in self.video.writers()][:3])
        writersLabel = len(self.video.writers) > 1 and T(32403, u'WRITERS').upper() or T(32402, u'WRITER').upper()
        self.setProperty('writers',
                         writers and u'{0}{1}    {2}'.format(directors and '    ' or '', writersLabel, writers) or '')

        # fixme: can this ever happen?
        if self.video.type == 'episode':
            self.setProperty('genres.short', '')
            self.setProperty('content.rating', '')
            self.setProperty('thumb', self.video.defaultThumb.asTranscodedImageURL(*self.THUMB_POSTER_DIM))
            self.setProperty('preview', self.video.thumb.asTranscodedImageURL(*self.PREVIEW_DIM))
            self.setProperty('info', u'{0} {1}'.format(T(32303, 'Season').format(self.video.parentIndex), T(32304, 'Episode').format(self.video.index)))
            self.setProperty('date', util.cleanLeadingZeros(self.video.originallyAvailableAt.asDatetime('%B %d, %Y')))
            self.setProperty('related.header', T(32306, 'Related Shows'))
        elif self.video.type == 'movie':
            self.setProperty('title', self.video.defaultTitle)
            self.setProperty('preview', '')
            self.setProperty('thumb', self.video.thumb.asTranscodedImageURL(*self.THUMB_POSTER_DIM))
            genres = [g.tag for g in self.video.genres()][:3]
            self.setProperty('info', u' / '.join(genres))
            self.setProperty('genres.short', u', '.join(genres[:2]))
            self.setProperty('date', self.video.year)
            if self.fromWatchlist and not self.wl_availability:
                self.setProperty('wl_server_availability_verbose', util.cleanLeadingZeros(self.video.originallyAvailableAt.asDatetime('%B %d, %Y')))
            self.setProperty('content.rating', util.classificationLabel(self.video.contentRating) if self.hasResumeButtons else self.video.contentRating.split('/', 1)[-1])

            cast = u' / '.join([r.tag for r in self.video.roles()][:5])
            castLabel = 'CAST'
            self.setProperty('cast', cast and u'{0}    {1}'.format(castLabel, cast) or '')
            self.setProperty('related.header', T(32404, 'Related Movies') if not self.fromWatchlist else T(34018, 'Related Media'))

        if self.fromWatchlist:
            self.setProperty('studios', u' / '.join([r.tag for r in self.video.studios()][:2]))

        else:
            self.setProperty('video.res', self.video.resolutionString())
            self.setProperty('audio.codec', self.video.audioCodecString())
            self.setProperty('video.codec', self.video.videoCodecString())
            self.setProperty('video.rendering', self.video.videoCodecRendering)
            self.setProperty('audio.channels', self.video.audioChannelsString(metadata.apiTranslate))
            available = sum(1 for version in self.video.media() if version.isAccessible())
            choices = getattr(self, 'versionChoices', ())
            more = len(choices) > 1 and any(source.item is self.video for source in choices)
            # a failed version lookup keeps the button, to retry it (version_menu.show_button())
            retry = version_menu.valid(self) and (self.versionLookup.failed or self.versionMissing)
            self.setBoolProperty('media.multiple', available > 1 or more or retry)

        self.populateRatings(self.video, self)
        # a film's edition ("Director's Cut"), the Modern (2027) meta row's pill; written empty too, as next and previous reuse
        # this window
        self.setProperty('edition', u'{0}'.format(self.video.get('editionTitle') or ''))

        if not self.fromWatchlist:
            self.setAudioAndSubtitleInfo()

            self.setProperty('unavailable', all(not v.isAccessible() for v in self.video.media()) and '1' or '')

            if self.video.viewOffset.asInt() and self.video.duration.asInt():
                width = self.video.viewOffset.asInt() and (1 + int((self.video.viewOffset.asInt() / self.video.duration.asFloat()) * util.hscalei(self.width))) or 1
                self.progressImageControl.setWidth(width)
            else:
                self.progressImageControl.setWidth(1)

            if self.video.viewOffset.asInt():
                self.setProperty('remainingTime', T(33615, "{time} left").format(time=self.video.remainingTimeString))
            else:
                self.setProperty('remainingTime', '')

    def setAudioAndSubtitleInfo(self):
        # discover external audio files for mapped direct play
        if util.getSetting('use_external_audio', False) and hasattr(type(self.video), 'discoverExternalAudioStreams'):
            self.video.discoverExternalAudioStreams()

        sas = self.video.selectedAudioStream()

        if sas:
            if len(self.video.audioStreams) > 1:
                self.setProperty(
                    'audio', sas and u'{0} \u2022 {1} {2}'.format(sas.getTitle(metadata.apiTranslate),
                                                                  len(self.video.audioStreams) - 1, T(32307, 'More'))
                    or T(32309, 'None')
                )
            else:
                self.setProperty('audio', sas and sas.getTitle(metadata.apiTranslate) or T(32309, 'None'))
        else:
            self.setProperty('audio', '')

        sss = self.video.selectedSubtitleStream(
            forced_subtitles_override=util.getSetting("forced_subtitles_override") and pnUtil.ACCOUNT.subtitlesForced == 0,
            deselect_subtitles=getNativeLanguages(util.getSetting("disable_subtitle_languages") or []))
        if sss:
            if len(self.video.subtitleStreams) > 1:
                self.setProperty(
                    'subtitles', u'{0} \u2022 {1} {2}'.format(sss.getTitle(metadata.apiTranslate), len(self.video.subtitleStreams) - 1, T(32307, 'More'))
                )
            else:
                self.setProperty('subtitles', sss.getTitle(metadata.apiTranslate))
        else:
            if self.video.subtitleStreams:
                self.setProperty('subtitles', u'{0} \u2022 {1} {2}'.format(T(32309, 'None'), len(self.video.subtitleStreams), T(32308, 'Available')))
            else:
                self.setProperty('subtitles', T(32309, u'None'))

    def createListItem(self, obj):
        mli = kodigui.ManagedListItem(obj.title or '', thumbnailImage=obj.thumb.asTranscodedImageURL(*self.EXTRA_DIM), data_source=obj)
        return mli

    def fillExtras(self):
        items = []
        idx = 0

        if not self.video.extras:
            if self.fromWatchlist:
                self.video.fetchExternalExtras()

            if not self.video.extras:
                self.extraListControl.reset()
                return False

        for extra in self.video.extras:
            if not self.trailer and extra.extraType.asInt() == media.METADATA_RELATED_TRAILER:
                self.trailer = extra
                self.setProperty('trailer.button', '1')
                continue

            mli = self.createListItem(extra)
            if mli:
                mli.setProperty('index', str(idx))
                mli.setProperty(
                    'thumb.fallback', 'script.plex/thumb_fallbacks/{0}.png'.format(extra.type in ('show', 'season', 'episode') and 'show' or 'movie')
                )
                mli.setProperty('extra.duration', extra.duration and util.simplifiedTimeDisplay(extra.duration.asInt()))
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
            return False

        items = self.relatedPaginator.paginate()

        if not items:
            return False

        return True

    def fillCollections(self):
        section_id = self.video.getLibrarySectionId()
        # Both ways to a collection's listing below are in the film's library section, so none without one: a
        # Watchlist (Discover) film's every row 404'd on '/library/sections//all'.
        collections = self.video.collections() if (self.video.type == 'movie' and self.video.collections
                                                   and section_id) else []

        # Fetch the section's collection metadata items to get their proper keys,
        # which respect the sort order set in Plex (Custom / Alphabetical / Release Date).
        # The id on a movie's <Collection> tag is a tag ID, not a metadata ratingKey,
        # so we can't use it directly — match by title instead.
        col_key_map = {}  # title → key (e.g. "/library/metadata/12345/children")
        try:
            # no collections, no request
            col_items = collections and plexobjects.listItems(
                self.video.server,
                '/library/sections/{0}/collections'.format(section_id)
            ) or []
            for col_item in col_items:
                title = str(col_item.title)
                key = str(col_item.key)
                if title and key:
                    col_key_map[title] = key
        except Exception:
            util.ERROR()

        rowCls = CollectionRowPaginator if pagination.continuousRows(self.fromWatchlist) else CollectionPaginator
        for i, list_control in enumerate(self.collectionListControls):
            if i >= len(collections):
                list_control.reset()
                self.setProperty('collection.header.{0}'.format(i), '')
                self.collectionPaginators[i] = None
                continue

            collection = collections[i]
            tag = str(collection.tag)
            if tag in col_key_map:
                path = col_key_map[tag]
            else:
                # Fallback: filter-based path. Works but ignores custom sort order.
                path = '/library/sections/{0}/all?type=1&{1}'.format(section_id, collection.filter)

            paginator = rowCls(list_control, parent_window=self, leaf_count=0)
            paginator.setup(self.video.server, path)
            try:
                paginator.paginate()
            except Exception:
                util.ERROR()
                list_control.reset()
                self.setProperty('collection.header.{0}'.format(i), '')
                self.collectionPaginators[i] = None
                continue

            self.collectionPaginators[i] = paginator
            self.setProperty('collection.header.{0}'.format(i), collection.tag)

    def creditsItem(self):
        return self.video

    def fillRoles(self):
        if kodigui.themeShipsTemplates():
            # Discover's whole list, the first 20 and See more (RolesMixin.fillCreditsRow())
            return self.fillCreditsRow()
        items = []
        idx = 0

        if not self.video.roles:
            self.rolesListControl.reset()
            return False

        roles = self.video.combined_roles if util.getUserSetting('show_directors', True) else self.video.roles

        for role in roles:
            mli = kodigui.ManagedListItem(role.tag, role.role or util.TRANSLATED_ROLES[role.translated_role],
                                          thumbnailImage=role.thumb.asTranscodedImageURL(*self.ROLES_DIM),
                                          data_source=role)
            mli.setProperty('index', str(idx))
            items.append(mli)
            idx += 1

        if not items:
            return False

        self.rolesListControl.reset()
        self.rolesListControl.addItems(items)
        return True

    def fillReviews(self):
        items = []
        idx = 0

        show_reviews = util.getSetting('show_reviews1')
        fully_watched = self.video.isFullyWatched

        if (not show_reviews or not self.video.reviews or
                ("unwatched" not in show_reviews and not fully_watched) or
                ("watched" not in show_reviews and fully_watched)):
            self.reviewsListControl.reset()
            return False

        for review in self.video.reviews():
            mli = kodigui.ManagedListItem(review.source, review.tag, thumbnailImage=review.ratingImage())
            mli.setProperty('index', str(idx))
            mli.setProperty('text', review.text)
            items.append(mli)
            idx += 1

        if not items:
            return False

        self.reviewsListControl.reset()
        self.reviewsListControl.addItems(items)
        return True

class PrePlayWindowWL(PrePlayWindow):
    xmlFile = 'script-plex-pre_play-wl.xml'
