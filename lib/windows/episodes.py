# coding=utf-8
from __future__ import absolute_import

import requests.exceptions
import copy
from kodi_six import xbmc
from kodi_six import xbmcgui
from collections import OrderedDict

from plexnet import plexapp, playlist, plexplayer, plexlibrary, util as pnUtil, plexobjects
from plexnet import versions

from lib import backgroundthread
from lib import metadata
from lib import player
from lib import playback_sync, version_tv
from lib import util
from lib.util import T
from lib.language_util import getNativeLanguages
from . import busy
from . import copies
from . import dropdown, version_menu
from . import info
from . import kodigui
from . import opener
from . import optionsdialog
from . import pagination
from . import playbacksettings
from . import playersettings
from . import search
from . import videoplayer
from . import watchtogether
from . import windowutils
from .mixins.seasons import SeasonsMixin
from .mixins.spoilers import SpoilersMixin
from .mixins.playbackbtn import PlaybackBtnMixin
from .mixins.thememusic import ThemeMusicMixin
from .mixins.watchlist import WatchlistUtilsMixin, autoRemoveFromWatchlist
from .mixins.ratings import RatingsMixin
from .mixins.roles import RolesMixin
from .mixins.common import CommonMixin
from .mixins.tasks import TasksMixin
from .mixins.playbackreturn import PlaybackReturnMixin

VIDEO_RELOAD_KW = dict(includeExtras=1, includeExtrasCount=10, includeChapters=1)


class EpisodesReloadTask(backgroundthread.Task):
    def setup(self, episodes, callback, set_item_info=False):
        self.episodes = episodes
        self.callback = callback
        self.setItemInfo = set_item_info
        return self

    def run(self):
        if self.isCanceled():
            return

        if not plexapp.SERVERMANAGER.selectedServer:
            # Could happen during sign-out for instance
            return

        epLen = len(self.episodes)
        if not epLen:
            return

        try:
            if epLen == 1:
                ep, prog = self.episodes[0]
                ep.reload(checkFiles=1, includeChapters=1, fromMediaChoice=ep.mediaChoice is not None)
            elif epLen > 1:
                # fetch data for all episodes in one go
                epMap = {str(ep.ratingKey): ep for ep, _ in self.episodes}
                data = plexobjects.listItems(self.episodes[0][0].server, '/library/metadata/{0}'.format(",".join(list(e.ratingKey for e, _ in self.episodes))), return_data=True,
                                             checkFiles=1, includeChapters=1, includeMarkers=1)
                rl_cnt = 0
                for d in data:
                    if self.isCanceled():
                        # the screen closed: don't spend the next screen's CPU on these
                        return
                    ep = epMap.get(d.attrib.get("ratingKey"), None)
                    if ep:
                        ep.reload(checkFiles=1, includeChapters=1, fromMediaChoice=ep.mediaChoice is not None, data=d)
                        rl_cnt += 1
                util.DEBUG_LOG("EpisodesReloadTask: Reloaded data for {}/{} items", rl_cnt, len(self.episodes))
            else:
                return

            if self.isCanceled():
                return
            self.callback(self, self.episodes, set_item_info=self.setItemInfo)
        except (requests.exceptions.RequestException, IndexError):
            raise util.NoDataException
        except:
            util.ERROR()


class EpisodesPaginator(pagination.MCLPaginator):
    thumbFallback = 'script.plex/thumb_fallbacks/show.png'
    _currentEpisode = None
    versionRows = None
    seasonKey = None

    def __init__(self, control, parent_window, **kwargs):
        # a season merged with other libraries' copies (version_tv.season_items()): its count and its pages come from
        # one snapshot, so a season that discovery publishes later can't page rows the count doesn't cover
        season = getattr(parent_window, 'season', None)
        self.versionRows = version_tv.season_items(parent_window.show_, season.index) if season else None
        self.seasonKey = getattr(season, 'ratingKey', None)
        super(EpisodesPaginator, self).__init__(control, parent_window, **kwargs)
        if self.versionRows is not None:
            self.leafCount = len(self.versionRows)

    def reset(self):
        super(EpisodesPaginator, self).reset()
        self._currentEpisode = None

    def getData(self, offset, amount):
        if self.versionRows is not None:
            return self.versionRows[offset:offset + amount]
        return (self.parentWindow.season or self.parentWindow.show_).episodes(offset=offset, limit=amount)

    def createListItem(self, data):
        original = self.parentWindow.episode
        if original is not None and data is not original and data == original and data.server is original.server:
            requested = versions.requested(original)
            if requested:
                data.versionScope = versions.scope(data)
                if not versions.manager_for(data):
                    data.manualVersion = requested
                selected = versions.resolve(data, requested)
                if selected:
                    versions.select(data, selected)
        mli = super(EpisodesPaginator, self).createListItem(data)
        self.parentWindow.setItemInfo(data, mli)
        return mli

    def prepareListItem(self, data, mli):
        mli.setBoolProperty('watched', mli.dataSource.isPlayed)
        if not mli.dataSource.isWatched:
            mli.setProperty('unwatched.count', str(mli.dataSource.unViewedLeafCount))
            mli.setBoolProperty('unwatched.count.large', mli.dataSource.unViewedLeafCount.asInt() > 999)
            mli.setProperty('unwatched', '1')
        mli.setProperty('progress', util.getProgressImage(mli.dataSource))

    def setEpisode(self, ep):
        self._currentEpisode = ep

    @property
    def initialPage(self):
        episode = self.parentWindow.episode
        offset = 0
        amount = self.initialPageSize
        if episode:
            self.setEpisode(episode)
            # try cutting the query short while not querying all episodes, to find the slice with the currently
            # selected episode in it
            episodes = []
            _amount = self.initialPageSize + self.orphans
            epSeasonIndex = int(episode.index or 1) - 1  # .index is 1-based
            if _amount < self.leafCount:
                _amount = self.initialPageSize * 2
                notFound = False
                while episode not in episodes:
                    offset = int(max(0, epSeasonIndex - _amount / 2))
                    episodes = self.getData(offset, int(_amount))

                    if _amount >= self.leafCount:
                        # ep not found?
                        notFound = True
                        break

                    # in case the episode wasn't found inside the slice, increase the slice's size
                    _amount *= 2

                if notFound:
                    # search conservatively
                    util.DEBUG_LOG("Episode not found with intelligent index-based search, re-trying conservatively")
                    _amount = self.initialPageSize * 2
                    offset = 0
                    episodes = self.getData(offset, int(_amount))
                    while episode not in episodes:
                        offset = _amount
                        episodes = self.getData(offset, int(_amount))

                        if _amount >= self.leafCount:
                            break

                        _amount *= 2
            else:
                # shortcut for short seasons
                episodes = self.getData(offset, int(_amount))

        else:
            return super(EpisodesPaginator, self).initialPage

        episodeFound = episode and episode in episodes
        if episodeFound:
            if self.initialPageSize + self.orphans < self.leafCount:
                # slice around the episode
                # Clamp the left side dynamically based on the item index and how many items are left in the season.
                # The episodes list might be longer than our limit, because the season doesn't necessarily have all the
                # episodes in it and we're basing the initial load on the current episode's index, which is the actual
                # index of the episode in the season, not what's physically there. To find the episode, we're
                # dynamically increasing the window size above. Re-clamp to :amount:, adding slack to both sides if
                # the remaining episodes would fit inside half of :amount:.
                tmpEpIdx = episodes.index(episode)
                leftBoundary = self.initialPageSize - len(episodes[tmpEpIdx:tmpEpIdx + self.orphans])

                left = max(tmpEpIdx - leftBoundary, 0)
                offset += left
                epsLeft = self.leafCount - offset
                # avoid short pages on the right end
                if epsLeft <= self.initialPageSize + self.orphans:
                    amount = epsLeft

                # avoid short pages on the left end
                if offset < self.orphans and amount + offset < self.initialPageSize + self.orphans:
                    amount += offset
                    left = 0
                    offset = 0

                episodes = episodes[left:left + amount]

        self.offset = offset
        self._currentAmount = len(episodes)

        return episodes

    def selectItem(self, amount, more_left=False, more_right=False, items=None):
        if not super(EpisodesPaginator, self).selectItem(amount, more_left):
            if (self._currentEpisode and items) and self._currentEpisode in items:
                self.control.selectItem(items.index(self._currentEpisode) + (1 if more_left else 0))


class ContinuousEpisodesPaginator(pagination.ContinuousRowMixin, EpisodesPaginator):
    initialPageSize = EpisodesPaginator.initialPageSize
    PREFETCH_DISTANCE = initialPageSize

    @property
    def initialPage(self):
        episode = self.parentWindow.episode
        if not self.leafCount:
            return super(ContinuousEpisodesPaginator, self).initialPage
        if not episode:
            self.offset = 0
            return self.getData(0, min(self.leafCount, self.PREFETCH_DISTANCE + 1))
        self.setEpisode(episode)
        size = self.initialPageSize * 2
        number = int(episode.index or 1)
        last = (self.leafCount - 1) // size
        page = min(last, max(0, number - 1) // size)
        low, high = 0, last
        checked = set()
        remaining = iter(range(last + 1))
        # Episode numbers can have gaps. Probe sorted seasons by number, then search any
        # remaining pages for providers with a custom order. Keep only one response at a time.
        for _ in range(last + 1):
            checked.add(page)
            start = page * size
            rows = self.getData(start, size) or []
            if episode in rows:
                absolute = start + rows.index(episode)
                # Leave space to move in both directions before the row needs another page.
                first = max(0, absolute - self.PREFETCH_DISTANCE)
                end = min(self.leafCount, absolute + self.PREFETCH_DISTANCE + 1)
                if start <= first and end <= start + len(rows):
                    self.offset = first
                    return rows[first - start : end - start]
                expanded = self.getData(first, end - first) or []
                if episode in expanded:
                    self.offset = first
                    return expanded
                # The server may have returned an empty or short page. Keep the episode we already found.
                self.offset = start
                return rows
            if rows and number < int(rows[0].index or 0):
                high = page - 1
            elif rows and number > int(rows[-1].index or 0):
                low = page + 1
            else:
                low, high = 1, 0
            page = (low + high) // 2
            if low > high or page in checked:
                page = next((p for p in remaining if p not in checked), None)
                if page is None:
                    break
        self.offset = 0
        return self.getData(0, min(self.leafCount, self.PREFETCH_DISTANCE + 1))

    def pageLoaded(self, cards):
        # Publish navigable cards first. The same worker enriches the page in one batch;
        # stream metadata and chapter lookups must not hold up the next episode thumbnail.
        def apply(task, episodes, set_item_info=False):
            for card in cards:
                if card and self.parentWindow.episodesPaginator is self:
                    self.parentWindow._reloadItem(card)
        if cards:
            EpisodesReloadTask().setup([(card.dataSource, False) for card in cards], apply).run()

    def wrap(self, mli, last_mli, action):
        if self._pendingPage is not None or mli is not last_mli:
            return
        pos = self.control.getSelectedPos()
        end = self.offset + self._currentAmount
        if action == xbmcgui.ACTION_MOVE_RIGHT and end == self.leafCount and pos == self._currentAmount - 1:
            target = 0
        elif action == xbmcgui.ACTION_MOVE_LEFT and self.offset == 0 and pos == 0:
            target = self.leafCount - 1
        else:
            return
        if self.offset <= target < end:
            self.control.selectItem(target - self.offset)
            return
        offset = max(0, target - self.pageSize + 1)
        data = self.getData(offset, self.pageSize)
        if not data:
            return
        self.offset = offset
        items = self.populate(data)
        self.control.selectItem(target - self.offset)
        return items


class RelatedPaginator(pagination.BaseRelatedPaginator):
    def getData(self, offset, amount):
        return self.parentWindow.show_.getRelated(offset=offset, limit=amount)


class RelatedRowPaginator(pagination.ContinuousRowMixin, RelatedPaginator):
    pass


class RedirectToEpisode(Exception):
    episode = None
    season = None
    select_episode = True

    def __init__(self, episode, season=None, select_episode=True):
        self.episode = episode
        self.season = season
        self.select_episode = select_episode


def close_safe(func):
    def inner(obj, *args, **kwargs):
        try:
            return func(obj, *args, **kwargs)
        except:
            if obj.closing:
                return
            raise
    return inner


VIDEO_PROGRESS = OrderedDict()


def clearVideoProgress(item):
    """Don't replay an older playback event over an explicit manual watch action."""
    key = str(item.ratingKey)
    for show_key, seasons in list(VIDEO_PROGRESS.items()):
        if item.TYPE == 'show' and str(show_key) == key:
            del VIDEO_PROGRESS[show_key]
            continue
        for season_key, items in list(seasons.items()):
            if item.TYPE == 'season' and str(season_key) == key:
                del seasons[season_key]
            elif item.TYPE == 'episode':
                items.pop(key, None)
                if not items:
                    del seasons[season_key]
        if not seasons:
            del VIDEO_PROGRESS[show_key]


class EpisodesWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin, SeasonsMixin,
                     RatingsMixin, SpoilersMixin,
                     RolesMixin, PlaybackBtnMixin, ThemeMusicMixin, WatchlistUtilsMixin, CommonMixin, TasksMixin,
                     playbacksettings.PlaybackSettingsMixin, PlaybackReturnMixin):
    xmlFile = 'script-plex-episodes.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    supportsAutoPlay = True
    dismissOnClose = True

    THUMB_AR16X9_DIM = util.scaleResolution(657, 393)
    POSTER_DIM = util.scaleResolution(420, 630)
    RELATED_DIM = util.scaleResolution(268, 402)
    EXTRA_DIM = util.scaleResolution(329, 185)
    ROLES_DIM = util.scaleResolution(334, 334)
    CLEAR_LOGO_DIM = util.scaleResolution(560, 68)

    LIST_OPTIONS_BUTTON_ID = 111

    EPISODE_LIST_ID = 400
    SEASONS_LIST_ID = 401
    ROLES_LIST_ID = 402
    EXTRA_LIST_ID = 403
    RELATED_LIST_ID = 404

    # Back from the extras rows retracts to the episode row, not the button row below it; a further Back leaves
    BACK_RETRACT_ID = EPISODE_LIST_ID

    def handleBack(self):
        return self.backToRowStartOrRetract()

    def backResetRows(self):
        # the episode row's selection is what the screen shows, and the seasons row marks the season shown
        return {self.ROLES_LIST_ID: self.rolesListControl,
                self.EXTRA_LIST_ID: self.extraListControl,
                self.RELATED_LIST_ID: self.relatedListControl}

    # the Modern (2027) theme's season tabs, in place of PM4K's row of the other seasons (useSeasonTabs())
    SEASON_TABS_LIST_ID = 205
    resumeMenuOpen = False
    hasSeasonTabs = False

    OPTIONS_GROUP_ID = 200

    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202
    PLAYER_STATUS_BUTTON_ID = 204

    PROGRESS_IMAGE_ID = 250

    MAIN_BUTTON_GROUP_ID = 300
    PLAY_BUTTON_ID = 301
    PLAY_BUTTON_DISABLED_ID = 306
    SHUFFLE_BUTTON_ID = 302
    OPTIONS_BUTTON_ID = 303
    INFO_BUTTON_ID = 304
    SETTINGS_BUTTON_ID = 305
    # the Modern (2027) theme's Resume and Restart, in place of Play for a part-watched episode;
    # 318/319, the ids its media info pills (310-322) leave free
    RESUME_BUTTON_ID = 318
    RESTART_BUTTON_ID = 319
    # off until __init__ decides (the Modern (2027) theme): PM4K's row
    modern2027Buttons = False
    MEDIA_BUTTON_ID = 307

    SEASONS_CONTROL_ATTR = "seasonsListControl"

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        SpoilersMixin.__init__(self, *args, **kwargs)
        PlaybackBtnMixin.__init__(self, *args, **kwargs)
        WatchlistUtilsMixin.__init__(self)
        TasksMixin.__init__(self)
        PlaybackReturnMixin.__init__(self)
        self.episode = None
        self.reset(kwargs.get('episode'), kwargs.get('season'), kwargs.get('show'))
        self.parentList = kwargs.get('parentList')
        self.cameFrom = kwargs.get('came_from')
        self.fromWatchlist = kwargs.get('from_watchlist')
        # the Modern (2027) theme's button row (Resume/Restart)
        self.modern2027Buttons = kodigui.themeShipsTemplates()
        self.directlyFromWatchlist = kwargs.get('directly_from_watchlist')
        self.is_watchlisted = kwargs.get('is_watchlisted', False)
        self.startOver = kwargs.get('start_over')
        self.debouncing = False

    def reset(self, episode, season=None, show=None):
        self.invalidatePlaybackReturn(clear_progress=True)
        self._playbackReturning = False
        self._returnRefreshFailed = False
        self.episode = episode
        self.initialEpisode = episode
        self.season = season if season is not None else self.episode.season()
        try:
            self.show_ = show or (self.episode or self.season).show().reload(includeExtras=1, includeExtrasCount=10,
                                                                             includeOnDeck=1)
        except IndexError:
            raise util.NoDataException

        self.initialized = False
        self.closing = False
        self.parentList = None
        self.episodesPaginator = None
        self.relatedPaginator = None
        self.seasons = None
        self.manuallySelected = False
        self.manuallySelectedSeason = False
        self.hadUserInteraction = False
        self.currentItemLoaded = False
        self.lastItem = None
        self.lastFocusID = None
        self.lastNonOptionsFocusID = None
        self.openedWithAutoPlay = False
        self._watchlistPlayback = None
        self._hookedPlayer = None
        self.useBGM = False
        self.debouncing = False
        PlaybackBtnMixin.reset(self)

    @busy.dialog(delay_time=1.0)
    def doClose(self, **kw):
        if self.closing:
            util.LOG("Episodes: Already closing")
            return
        self.closing = True
        self.invalidatePlaybackReturn(closed=True)
        self.episodesPaginator = None
        self.relatedPaginator = None
        TasksMixin.doClose(self)
        self._remove_hooks()
        kodigui.ControlledWindow.doClose(self)
        #super(EpisodesWindow, self).doClose(**kw)

    def onBlindClose(self):
        self._remove_hooks()
        self.invalidatePlaybackReturn(closed=True)
        if self.openedWithAutoPlay and not self.started:
            with self._returnLock:
                state = self._watchlistPlayback
                complete = (state is not None and state['changed']
                            and state['scope'] == self.watchlistPlaybackScope()
                            and all(viewed and not offset for viewed, offset in state['episodes'].values()))
                self._watchlistPlayback = None
            autoRemoveFromWatchlist(self.show_, fully_watched=bool(complete))

    def watchlistPlaybackScope(self):
        return (playback_sync.accountScope(), str(self.show_.server.uuid), str(self.show_.ratingKey),
                playback_sync.readRevision(self.show_.server))

    def snapshotWatchlistPlayback(self, items):
        # The playlist already contains every episode. Copy primitives before
        # playback reloads/mutates its models; session events replace their state.
        with self._returnLock:
            self._watchlistPlayback = None
            try:
                items = list(items)
                states = {str(item.ratingKey): (item.viewCount.asInt() > 0, item.viewOffset.asInt()) for item in items}
                count = self.show_.leafCount.asInt()
                valid = (count > 0 and len(states) == len(items) == count
                         and all(item.TYPE == 'episode' and item.ratingKey
                                 and str(item.grandparentRatingKey) == str(self.show_.ratingKey)
                                 and str(item.server.uuid) == str(self.show_.server.uuid) for item in items))
            except (ValueError, TypeError, AttributeError):
                # Unknown progress disables automatic removal, never playback.
                return
            if valid:
                self._watchlistPlayback = dict(scope=self.watchlistPlaybackScope(), episodes=states, changed=False)

    @busy.dialog(delay_time=2.5)
    def _onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.episodeListControl = kodigui.ManagedControlList(self, self.EPISODE_LIST_ID, 5)
        self.progressImageControl = self.getControl(self.PROGRESS_IMAGE_ID)

        self.useSeasonTabs()
        self.seasonsListControl = kodigui.ManagedControlList(self, self.SEASONS_LIST_ID, 5)
        self.rolesListControl = kodigui.ManagedControlList(self, self.ROLES_LIST_ID, 5)
        self.extraListControl = kodigui.ManagedControlList(self, self.EXTRA_LIST_ID, 5)
        self.relatedListControl = kodigui.ManagedControlList(self, self.RELATED_LIST_ID, 5)

        VIDEO_PROGRESS.clear()

        if not self.openedWithAutoPlay:
            # we may have set up the hooks before
            self._setup_hooks()

        if self.show_ and not util.getSetting("slow_connection") and \
                (not self.cameFrom or self.cameFrom not in (self.show_.ratingKey, "postplay")) and \
                not self.openedWithAutoPlay:
            self.themeMusicInit(self.show_)

        self._setup()
        self.postSetup(select_play_button=False)

    def doAutoPlay(self, blind=False):
        # First reload the video to get all the other info
        self.initialEpisode.reload(checkFiles=1, **VIDEO_RELOAD_KW)
        self.autoplayOrigin = self.initialEpisode
        selected = version_menu.direct(self.initialEpisode, restart=bool(self.startOver))
        if selected is None:
            return False
        self.initialEpisode = selected

        # We're not hitting onFirstInit when autoplaying from home, setup hooks here, so we can grab video progress
        self._setup_hooks()
        self.openedWithAutoPlay = True
        return self.playButtonClicked(force_episode=self.initialEpisode, from_auto_play=True, start_over=self.startOver)

    def onFirstInit(self):
        if windowutils.hasControl(self, 9221):
            self.setupArtworkHeader()
        self._onFirstInit()

        self.openedWithAutoPlay = False

    @busy.dialog()
    def onReInit(self):
        progress = copy.deepcopy(VIDEO_PROGRESS.get(self.show_.ratingKey, {}))
        self._playbackReturning = bool(progress)
        self._returnCompleted = tuple(str(key) for season in progress.values()
                                      for key, state in season.items() if state is True)
        self._returnCacheKeys = tuple('episode_{}'.format(key) for season in progress.values() for key in season)
        self._returnCacheKeys += tuple('season_{}'.format(key) for key in progress)
        self._returnParents = {str(key): (str(self.show_.ratingKey), str(season_key))
                               for season_key, items in progress.items() for key in items}
        try:
            self._reinit()
        finally:
            self._playbackReturning = False

    def _reinit(self):
        self.playBtnClicked = False
        self.themeMusicReinit(self.show_)
        # asked for now if the watchlist has just come on (the account back online): checkIsWatchlisted() further
        # down isn't always reached
        if self.watchlist_reinit(self.show_):
            self.checkIsWatchlisted(self.show_)
        if not self.tasks:
            self.tasks = backgroundthread.Tasks()

        vp = None
        if self.show_.ratingKey in VIDEO_PROGRESS:
            # access progress data for current show only
            vp = copy.deepcopy(VIDEO_PROGRESS[self.show_.ratingKey]).get(self.season.ratingKey, {})

        if (self.manuallySelected and not VIDEO_PROGRESS) or self.cameFrom in ("info", "show", "library"):
            if self.cameFrom in ("info", "show", "library"):
                self.cameFrom = None
                return
            util.DEBUG_LOG("Episodes: ReInit: Not doing anything, as we've previously manually selected "
                           "this item and don't have progress")
            return

        self.manuallySelected = False
        util.DEBUG_LOG("Episodes: {}: Got progress info: {}, came from: {}".format(
            self.episode and self.episode.ratingKey or None, VIDEO_PROGRESS, self.cameFrom))
        try:
            self.selectEpisode(from_reinit=True)
        except RedirectToEpisode as redirect:
            if self._playbackReturning:
                # A different season is an actual view load; persist completion
                # separately before rebuilding the old page and its controls.
                self.startPlaybackReturn([(self.show_, dict(checkFiles=1, **VIDEO_RELOAD_KW))],
                                         completed=self._returnCompleted, watchlist_ref=self.show_)
            if redirect.select_episode:
                util.DEBUG_LOG("Got episode progress for a different season, redirecting")
            self.episodeListControl.reset()
            self.relatedListControl.reset()
            self.reset(episode=redirect.episode if redirect.select_episode else None, season=redirect.season)
            self.hadUserInteraction = True
            self._setup(from_redirect=True)
            self.postSetup()
            return
        except AttributeError:
            raise util.NoDataException

        if self.cameFrom == "info":
            self.cameFrom = None

        # keep progress data if we've been opened from another view, as parent views might need the updates as well
        if not self.cameFrom:
            VIDEO_PROGRESS.clear()

        mli = self.episodeListControl.getSelectedItem()
        if not mli or not self.episodesPaginator:
            return

        if not self._playbackReturning:
            self.checkIsWatchlisted(self.show_)

        if vp and not self._playbackReturning:
            self.show_.reload(checkFiles=1, **VIDEO_RELOAD_KW)
            self.wl_auto_remove(self.show_)

        reload_items = [mli]
        skip_progress_for = None
        if vp:
            skip_progress_for = []
            break_next = False
            for m in self.episodeListControl:
                # pagination boundary
                if not m.dataSource:
                    continue

                if m.dataSource.ratingKey in vp or break_next:
                    reload_items.append(m)
                    if not break_next:
                        skip_progress_for.append(m.dataSource.ratingKey)
                        del vp[m.dataSource.ratingKey]
                    else:
                        break
                if not vp:
                    # for multi-episode videos reload the next one after this progress event as well
                    break_next = True

        reload_items = list(set(reload_items))
        #select_episode = reload_items and reload_items[-1] or mli

        #self.episodesPaginator.setEpisode(select_episode.dataSource)
        if not reload_items:
            self.selectPlayButton()
        self.reloadItems(items=reload_items, with_progress=True, skip_progress_for=skip_progress_for,
                         set_item_info=True)
        if not self._playbackReturning:
            self.postpone_simple(self.fillEpisodeSeasons, self.show_, update=True)

    def postSetup(self, select_play_button=True):
        self.checkForHeaderFocus(xbmcgui.ACTION_MOVE_DOWN, initial=True)
        if not self.hadUserInteraction and select_play_button:
            self.selectPlayButton()
        self.initialized = True

    def selectPlayButton(self):
        """Where a season opens, once its selected episode has loaded: Play, or the Modern (2027) theme's episode list (its
        button row a Down away below it). Never once the user has moved."""
        if self.closing or self.resumeMenuOpen:
            return

        if self.hasSeasonTabs and not self.initialized:
            if not self.hadUserInteraction and self.episodeListControl.getSelectedItem():
                kodigui.waitForVisibility(self.EPISODE_LIST_ID, amount=2)
                if not self.hadUserInteraction and not self.resumeMenuOpen:
                    self.setCondFocusId(self.EPISODE_LIST_ID)
            return

        if not self.fromWatchlist:
            selected = self.episodeListControl.getSelectedItem()
            if selected:
                if self.modern2027Buttons:
                    if not self.hadUserInteraction:
                        self.setCondFocusId(self.EPISODE_LIST_ID)
                    return
                set_focus = self.getPlayButtonID(selected, base=not self.currentItemLoaded
                                                 and self.PLAY_BUTTON_DISABLED_ID or None)
                if self.getFocusId() == set_focus or self.hadUserInteraction:
                    return

                kodigui.waitForVisibility(set_focus, amount=2)
                if xbmc.getCondVisibility('Control.IsVisible({0})'.format(set_focus)):
                    self.setCondFocusId(set_focus)
                else:
                    # never visible in time (a slow reload): focus forced onto it anyway is refused by Kodi, which
                    # left the window with no focused control at all - the episode list instead
                    util.DEBUG_LOG("Episodes: Play button {0} never became visible, focusing the episode list", set_focus)
                    self.setCondFocusId(self.EPISODE_LIST_ID)

    @busy.dialog()
    def setup(self):
        self._setup()

    def _setup_hooks(self):
        self._remove_hooks()
        self._hookedPlayer = player.PLAYER
        self._hookedPlayer.on('new.video', self.onNewVideo)
        self._hookedPlayer.on('video.progress', self.onVideoProgress)

    def _remove_hooks(self):
        hooked = getattr(self, '_hookedPlayer', None)
        self._hookedPlayer = None
        if hooked is not None:
            hooked.off('new.video', self.onNewVideo)
            hooked.off('video.progress', self.onVideoProgress)

    def _setup(self, from_redirect=False):
        (self.season or self.show_).reload(checkFiles=1, **VIDEO_RELOAD_KW)

        # Next/Previous Season: a paginator keeps its season's rows and count, so the new season needs its own
        if self.episodesPaginator and self.episodesPaginator.seasonKey != getattr(self.season, 'ratingKey', None):
            self.episodesPaginator = None

        if not self.episodesPaginator:
            cls = ContinuousEpisodesPaginator if pagination.continuousRows(self.fromWatchlist) else EpisodesPaginator
            size = int(self.season.leafCount) if self.season else 0
            # a merged season counts its own rows (EpisodesPaginator.versionRows)
            self.episodesPaginator = cls(self.episodeListControl, leaf_count=size, parent_window=self)

        if not self.relatedPaginator:
            cls = RelatedRowPaginator if pagination.continuousRows(self.fromWatchlist) else RelatedPaginator
            self.relatedPaginator = cls(self.relatedListControl, leaf_count=int(self.show_.relatedCount),
                                        parent_window=self)

        self.watchlist_setup(self.show_)
        self.updateProperties()
        self.setBoolProperty("initialized", True)
        self.fillEpisodes(from_redirect=from_redirect)

        # postpone less important tasks
        self.batch_simple([
            (self.fillEpisodeSeasons, (self.show_,), None),
            (self.fillExtras, None, None),
            (self.fillRelated, None, None),
            (self.fillRoles, None, None),
        ])

        if not self.directlyFromWatchlist:
            self.checkIsWatchlisted(self.show_)

    @close_safe
    def selectEpisode(self, from_reinit=False):
        util.DEBUG_LOG("SelectEpisode called: {}, {}, {}, {}, {}, {}", from_reinit, self.episode, self.season,
                       self.show_, VIDEO_PROGRESS, self.cameFrom)
        if not self.episodesPaginator:
            return

        had_progress_data = False
        progress_data_left = None
        progress_data = None
        if self.show_.ratingKey in VIDEO_PROGRESS:
            # access progress data for current show only
            progress_data = copy.deepcopy(VIDEO_PROGRESS[self.show_.ratingKey])

        set_main_progress_to = None
        selected_new = False

        last_mli_seen = None
        progress_for_last_mli = False

        mli = self.episodeListControl[0]

        if progress_data or not self.season.isFullyWatched:
            if progress_data:
                # check for progress data in current season
                progress_data_left = progress_data.pop(self.season.ratingKey, None)
                had_progress_data = bool(progress_data_left)

            for mli in self.episodeListControl:
                # pagination boundary
                if not mli.dataSource:
                    continue

                is_last_mli = self.episodeListControl.isLastItem(mli)

                just_fully_watched = False

                if progress_data_left and mli.dataSource:
                    progress = progress_data_left.pop(mli.dataSource.ratingKey, False)
                    progress_for_last_mli = progress and is_last_mli

                    # progress can be False (no entry), a number (progress), or True (fully watched just now)
                    # select it if it's not watched or in progress
                    if progress:
                        if progress is True:
                            # ep was just watched
                            just_fully_watched = True
                            mli.setProperty('unwatched', '')
                            mli.setProperty('watched', '1')
                            mli.setProperty('progress', '')
                            mli.setProperty('unwatched.count', '')
                            mli.setProperty('unwatched.count.large', '')
                            mli.dataSource.set('viewCount', mli.dataSource.get('viewCount', 0).asInt() + 1)
                            mli.dataSource.set('viewOffset', 0)
                            if not self._playbackReturning:
                                mli.dataSource.markWatched()
                            self.setUserItemInfo(mli, fully_watched=True)

                        elif progress > 60000:
                            # ep has progress - the tick stays if it was played before (a re-watch)
                            mli.setProperty('watched', mli.dataSource.isPlayed and '1' or '')
                            mli.setProperty('progress', util.getProgressImage(mli.dataSource, view_offset=progress))
                            mli.dataSource.set('viewOffset', progress)
                            self.setUserItemInfo(mli, watched=True)
                            set_main_progress_to = progress

                        elif progress <= 60000:
                            # reset progress as we might've had progress before
                            mli.setProperty('progress', '')
                            mli.dataSource.set('viewOffset', '')
                            self.setUserItemInfo(mli)
                            set_main_progress_to = 0

                        if self._playbackReturning:
                            self.storePlaybackProgress(mli.dataSource, progress)
                        else:
                            mli.dataSource.clearCache()

                        if self.noRatings:
                            self.populateRatings(mli.dataSource, mli, hide_ratings=self.hideSpoilers(mli.dataSource))

                    # after immediately updating the watched state, if we still have data left, continue
                    if progress is True and progress_data_left:
                        continue

                last_mli_seen = mli

                # first condition: we select self.episode if we've got no progress data, or we haven't watched it just now.
                # second condition: we've just come from playback with progress upon reinit. select the next available
                # episode that's either unwatched or in progress. if we're at the last item in the list, select it as well.
                # third condition: select the next unwatched episode if we don't have self.episode and didn't have any
                # player progress, which happens when being called without an episode (season view, show view).
                if (mli.dataSource == self.episode and not just_fully_watched and not progress_data_left) or \
                   (had_progress_data and not progress_data_left and ((not just_fully_watched
                    and not mli.dataSource.isFullyWatched) or (just_fully_watched and is_last_mli))) or \
                   ((not had_progress_data or not from_reinit) and not self.episode and not mli.dataSource.isFullyWatched):
                    #if self.episodeListControl.getSelectedPosition() < mli.pos():
                    self.episodeListControl.selectItem(mli.pos())

                    tries = 0
                    while self.episodeListControl.getSelectedPos() != mli.pos() and tries < util.MONITOR.waitAmount(4, interval=0.05):
                        util.MONITOR.waitFor(0.05)
                        self.episodeListControl.selectItem(mli.pos())
                        tries += 1

                    self.episodesPaginator.setEpisode(self.episode or mli.dataSource)
                    self.lastItem = mli
                    selected_new = mli
                    if just_fully_watched:
                        set_main_progress_to = 0

                    # this is a little counter-intuitive - None is actually valid here, and if set to None, setProgress will
                    # use the actual item progress, not ours
                    self.setProgress(mli, view_offset=set_main_progress_to)
                    break
            else:
                # no matching episode found
                mli = self.episodeListControl.getSelectedItem()
                self.setProgress(mli, view_offset=0)
        elif self.season.isFullyWatched and not self.episode:
            self.episodeListControl.selectItem(mli.pos())
            self.episodesPaginator.setEpisode(mli.dataSource)
            self.lastItem = mli

        if from_reinit and had_progress_data:
            # we had progress data for our current season and still have progress data for the current TV show
            if progress_data:
                # we've probably watched something in the next season
                ns = progress_data[list(progress_data.keys())[-1]]
                key = '/library/metadata/{0}'.format(list(ns.keys())[-1])
                ep = plexapp.SERVERMANAGER.selectedServer.getObject(key)
                if ep.parentIndex != self.season.index and ep.grandparentRatingKey == self.show_.ratingKey:
                    util.LOG("Progress data left for TV show, going to season of "
                             "remaining episode with progress data: {}", ep)
                    raise RedirectToEpisode(ep)
            elif progress_for_last_mli and last_mli_seen.dataSource.isFullyWatched and self.getSeasons():
                # check if we need to go to the next season
                remaining_seasons = self.seasons[self.seasons.index(self.season)+1:]
                if remaining_seasons:
                    season = remaining_seasons[0]
                    VIDEO_PROGRESS.clear()
                    util.LOG("Season watched, going to next season: {}", season)
                    raise RedirectToEpisode(season.episodes()[0], season=season, select_episode=False)

        if selected_new:
            #self.setProperty('hub.focus', "0")
            #self.setProperty('on.extras', '')
            self.lastFocusID = None
            if not from_reinit:
                self.currentItemLoaded = False
            util.MONITOR.waitFor(0.05)

        self.episode = None

    def onAction(self, action):
        if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU) and getattr(self, '_closing', False):
            self.dismiss()
            return
        if self.backFromSidebar(action):
            return
        try:
            if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU) and \
                    (self.debouncing or (not self.initialized and not self.currentItemLoaded)):
                # Back always closes, even while the screen is still loading: the wait below drops every
                # action that arrives during it, which lost Back presses
                self.dismiss()
                return

            if self.debouncing:
                util.DEBUG_LOG("Already waiting to work on previous input, debouncing.")
                return

            controlID = self.getFocusId()

            if not self.initialized and not self.currentItemLoaded:
                tries = 0
                self.debouncing = True
                while not self.initialized and not self.currentItemLoaded and tries < util.MONITOR.waitAmount(4):
                    util.MONITOR.waitFor()
                    tries += 1
                self.debouncing = False

            if not controlID and self.lastFocusID and not action == xbmcgui.ACTION_MOUSE_MOVE:
                self.setCondFocusId(self.lastFocusID)

            if action == xbmcgui.ACTION_LAST_PAGE and xbmc.getCondVisibility('ControlGroup(300).HasFocus(0)'):
                next(self)
            elif action == xbmcgui.ACTION_NEXT_ITEM:
                next(self)
            elif action == xbmcgui.ACTION_FIRST_PAGE and xbmc.getCondVisibility('ControlGroup(300).HasFocus(0)'):
                self.prev()
            elif action == xbmcgui.ACTION_PREV_ITEM:
                self.prev()

            if (action in (xbmcgui.ACTION_MOVE_DOWN, xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT)
                    or (self.hasSeasonTabs and action == xbmcgui.ACTION_MOVE_UP)):
                self.hadUserInteraction = True

            if action == xbmcgui.ACTION_MOVE_UP and controlID in (self.EPISODE_LIST_ID, self.SEASONS_LIST_ID):
                self.updateBackgroundFrom((self.season or self.show_ or self.season.show()))

            if controlID == self.SEASONS_LIST_ID and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                self.manuallySelectedSeason = True

            elif controlID == self.EPISODE_LIST_ID:
                if self.checkForHeaderFocus(action):
                    return
                elif self.isWatchedAction(action):
                    mli = self.episodeListControl.getSelectedItem()
                    if not mli or mli.getProperty("is.boundary"):
                        return
                    self.toggleWatched(mli)
                    self.selectEpisode()
                    return
                elif action == xbmcgui.ACTION_CONTEXT_MENU:
                    self.optionsButtonClicked(from_item=True)
                    return

            elif controlID == self.RELATED_LIST_ID:
                if self.relatedPaginator and self.relatedPaginator.boundaryHit:
                    self.relatedPaginator.paginate()
                    return
                elif action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                    self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)

            elif self.isWatchedAction(action) and xbmc.getCondVisibility('ControlGroup({}).HasFocus(0)'.format(self.MAIN_BUTTON_GROUP_ID)):
                mli = self.episodeListControl.getSelectedItem()
                if not mli or mli.getProperty("is.boundary"):
                    return

                self.toggleWatched(mli)
                self.selectEpisode()
                return

            if controlID == self.LIST_OPTIONS_BUTTON_ID and self.checkOptionsAction(action):
                return
            elif action == xbmcgui.ACTION_CONTEXT_MENU:
                if self.hasSeasonTabs and controlID in (self.PLAY_BUTTON_ID, self.RESUME_BUTTON_ID, self.RESTART_BUTTON_ID):
                    item = self.episodeListControl.getSelectedItem()
                    if item:
                        self.showPlayChoices(in_progress=controlID != self.PLAY_BUTTON_ID,
                                             streams=not item.getProperty('is.boundary'),
                                             multiple=bool(item.getProperty('media.multiple')))
                    return
                if controlID == self.PLAY_BUTTON_ID + 1000 and version_menu.valid(self):
                    item = self.episodeListControl.getSelectedItem()
                    # no Resume and Restart buttons here: this menu is where a resume point offers them
                    play = [(T(32316, 'Resume'), lambda: self.playButtonClicked(resume_now=True)),
                            (T(32317, 'Play from beginning'), lambda: self.playButtonClicked(start_over=True))] \
                        if item and item.dataSource and item.dataSource.viewOffset.asInt() else None
                    self.showPlayChoices(multiple=True, streams=True, play=play)
                    return
                if controlID in (self.PLAY_BUTTON_ID, self.PLAY_BUTTON_ID + 1000) and util.getSetting('assume_resume'):
                    self.playButtonClicked(force_resume_menu=True)
                    return

                if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)):
                    self.lastNonOptionsFocusID = self.lastFocusID
                    self.setFocusId(self.OPTIONS_GROUP_ID)
                    return
                else:
                    if self.lastNonOptionsFocusID:
                        self.setCondFocusId(self.lastNonOptionsFocusID)
                        self.lastNonOptionsFocusID = None
                        return

            elif action == xbmcgui.ACTION_NAV_BACK:
                if self.handleBack():
                    return

            if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                self.dismiss()
                return
        except:
            util.ERROR()

        kodigui.ControlledWindow.onAction(self, action)

    def onNewVideo(self, video=None, **kwargs):
        if not video or self._returnClosed:
            return

        if not video.type == 'episode':
            return

        util.DEBUG_LOG('Updating selected episode: {0}', video)
        self.episode = video

        return True

    def onVideoProgress(self, data=None, **kwargs):
        if not data or self._returnClosed:
            return

        util.DEBUG_LOG("Storing video progress data: {}", data)
        gprk, prk, rk, state = data
        with self._returnLock:
            tracked = self._watchlistPlayback
            video = player.PLAYER.video
            if (tracked is not None and str(gprk) == str(self.show_.ratingKey) and video is not None
                    and str(video.server.uuid) == str(self.show_.server.uuid) and str(video.ratingKey) == str(rk)):
                key = str(rk)
                if key not in tracked['episodes']:
                    self._watchlistPlayback = None
                else:
                    viewed, offset = tracked['episodes'][key]
                    tracked['episodes'][key] = (True, 0) if state is True else (viewed, state if state > 60000 else 0)
                    tracked['changed'] = True
        if gprk not in VIDEO_PROGRESS:
            VIDEO_PROGRESS[gprk] = OrderedDict()

        if prk not in VIDEO_PROGRESS[gprk]:
            VIDEO_PROGRESS[gprk][prk] = OrderedDict()

        VIDEO_PROGRESS[gprk][prk][rk] = state

    def onBGMStarted(self, **kwargs):
        #self.playBtnClicked = True
        pass

    def checkOptionsAction(self, action):
        if action == xbmcgui.ACTION_MOVE_UP:
            mli = self.episodeListControl.getSelectedItem()
            if not mli or mli.getProperty("is.boundary"):
                return False
            pos = mli.pos() - 1
            if self.episodeListControl.positionIsValid(pos):
                self.setCondFocusId(self.EPISODE_LIST_ID)
                self.episodeListControl.selectItem(pos)
            return True
        elif action == xbmcgui.ACTION_MOVE_DOWN:
            mli = self.episodeListControl.getSelectedItem()
            if not mli or mli.getProperty("is.boundary"):
                return False
            pos = mli.pos() + 1
            if self.episodeListControl.positionIsValid(pos):
                self.setCondFocusId(self.EPISODE_LIST_ID)
                self.episodeListControl.selectItem(pos)
            return True

        return False

    def useSeasonTabs(self):
        """The Modern (2027) theme's season tabs (205) stand in for PM4K's row of the other seasons (401): the seasons list is
        whichever the template has."""
        if windowutils.hasControl(self, self.SEASON_TABS_LIST_ID):
            self.hasSeasonTabs = True
            self.SEASONS_LIST_ID = self.SEASON_TABS_LIST_ID

    def fillEpisodeSeasons(self, show, update=False, seasons=None):
        if self.hasSeasonTabs:
            if seasons is None:
                seasons = show.seasons()
            self.fillSeasonTabs(seasons or [], preserve_selection=update and self.manuallySelectedSeason)
        else:
            self.fillSeasons(show, seasonsFilter=lambda rows: len(rows) > 1, selectSeason=self.season,
                             update=update, do_focus=not update or not self.manuallySelectedSeason, seasons=seasons)

    def fillSeasonTabs(self, seasons, preserve_selection=False):
        """Build the Show tab and season tabs, keeping the open season marked on refresh."""
        if not seasons and getattr(self.season, 'TYPE', None) == 'season':
            seasons = [self.season]
        items = []
        current = 0
        if seasons:
            items.append(kodigui.ManagedListItem(T(35058, 'Show')))
            selected = self.seasonsListControl.getSelectedItem() if preserve_selection else None
            # Plex can return the show itself as the episode's parent for a flattened single season.
            active_key = seasons[0].ratingKey if len(seasons) == 1 else self.season.ratingKey
            target = getattr(selected.dataSource, 'ratingKey', None) if selected else active_key
            for season in seasons:
                mli = kodigui.ManagedListItem(season.title or '', data_source=season)
                if season.ratingKey == active_key:
                    mli.setBoolProperty('current', True)
                if season.ratingKey == target:
                    current = len(items)
                items.append(mli)
        windowutils.prepareSeasonTabPages(items)
        self.seasonsListControl.reset()
        self.seasonsListControl.addItems(items)
        if items:
            self.seasonsListControl.setSelectedItemByPos(current)

    def goToShow(self):
        """The show's screen, from the Modern (2027) theme's Show tab."""
        self.cameFrom = "show"
        self.processCommand(opener.open(self.show_.ratingKey, came_from=self.season.ratingKey,
                                        server=self.show_.server))

    def episodeSummaryClicked(self):
        """The Modern (2027) theme's summary popup: the selected episode's summary (as shown, so spoiler settings apply), under
        the show's title and the episode's."""
        mli = self.episodeListControl.getSelectedItem()
        if not mli:
            return
        from . import info
        info.showSummary(self.show_.title, mli.getProperty('summary'), subtitle=mli.getProperty('title'))

    def sidebarSectionKey(self):
        return windowutils.librarySectionKey(getattr(self, 'show_', None))

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == windowutils.SUMMARY_BUTTON_ID:
            self.episodeSummaryClicked()
        elif controlID == self.EPISODE_LIST_ID:
            self.episodeListClicked()
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID in (self.PLAY_BUTTON_ID, self.PLAY_BUTTON_ID+1000):
            self.playButtonClicked()
        elif controlID == self.RESUME_BUTTON_ID:
            self.playButtonClicked(resume_now=True)
        elif controlID == self.RESTART_BUTTON_ID:
            self.playButtonClicked(start_over=True)
        elif controlID in (self.SHUFFLE_BUTTON_ID, self.SHUFFLE_BUTTON_ID+1000):
            self.shuffleButtonClicked()
        elif controlID in (self.OPTIONS_BUTTON_ID, self.OPTIONS_BUTTON_ID+1000):
            self.optionsButtonClicked()
        elif controlID in (self.SETTINGS_BUTTON_ID, self.SETTINGS_BUTTON_ID+1000):
            self.settingsButtonClicked()
        elif controlID in (self.MEDIA_BUTTON_ID + 1000, version_menu.BUTTON):
            self.mediaButtonClicked()
        elif controlID in (self.INFO_BUTTON_ID, self.INFO_BUTTON_ID+1000):
            self.infoButtonClicked()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()
        elif controlID == self.SEASONS_LIST_ID:
            if self.fromWatchlist and not self.hasSeasonTabs:
                return
            mli = self.seasonsListControl.getSelectedItem()
            if not mli:
                return
            season = mli.dataSource
            if self.hasSeasonTabs and season is not None and mli.getProperty('current'):
                self.setCondFocusId(self.EPISODE_LIST_ID)
            elif self.fromWatchlist:
                self.processCommand(opener.open(season if season is not None else self.show_,
                                                from_watchlist=True, is_watchlisted=self.is_watchlisted,
                                                directly_from_watchlist=self.directlyFromWatchlist))
            elif season is None:
                self.goToShow()
            elif season != self.season:
                self.openItem(self.seasonsListControl, came_from=self.season.parentRatingKey)
            else:
                self.setCondFocusId(self.EPISODE_LIST_ID)
        elif controlID == self.ROLES_LIST_ID:
            if self.fromWatchlist:
                return
            if not self.roleClicked():
                return
        elif controlID == self.EXTRA_LIST_ID:
            self.openItem(self.extraListControl)
        elif controlID == self.RELATED_LIST_ID:
            self.openItem(self.relatedListControl)

    def onFocus(self, controlID):
        if self.hasSeasonTabs and windowutils.restoreActiveTabOnLeave(
                self.seasonsListControl, self.SEASON_TABS_LIST_ID, self._previousSidebarFocus, controlID):
            self.manuallySelectedSeason = False
        self.trackSidebarFocus(controlID)
        if self.sidebarHasFocus(controlID):
            return
        self.lastFocusID = controlID
        # the Modern (2027) theme's dim below the episodes (the episode row is this screen's own content)
        self.setRowFocused(401 < controlID < 500)

        # we allow hidden focus on the play button when we're in multiple video files mode. in that case focus the
        # correct play button after the hidden one has been focused
        if not self.hasSeasonTabs and controlID == self.PLAY_BUTTON_ID and xbmc.getCondVisibility(
                '!String.IsEmpty(Container(400).ListItem.Property(media.multiple))'):
            self.setCondFocusId(self.PLAY_BUTTON_ID + 1000)
            return

        if self.hasSeasonTabs:
            lower_row = controlID in (self.ROLES_LIST_ID, self.EXTRA_LIST_ID, self.RELATED_LIST_ID)
            self.setProperty('hub.focus', str(controlID - 400) if lower_row else '0')
            self.setProperty('on.extras', '1' if lower_row else '')
            if controlID == self.RELATED_LIST_ID:
                self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)
            return

        if 399 < controlID < 500:
            self.setProperty('hub.focus', str(controlID - 400))
            if controlID == self.RELATED_LIST_ID:
                self.updateBackgroundFrom(self.relatedListControl.getSelectedItem().dataSource)
        if xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + [ControlGroup(300).HasFocus(0) | ControlGroup(1300).HasFocus(0)]'):
            self.setProperty('on.extras', '')
        elif xbmc.getCondVisibility('ControlGroup(50).HasFocus(0) + !ControlGroup(300).HasFocus(0) + !ControlGroup(1300).HasFocus(0)'):
            self.setProperty('on.extras', '1')

    def toggleWatched(self, mli=None, item=None, state=None, **kw):
        if not mli and not item:
            return

        item = item or mli.dataSource
        watched = super(EpisodesWindow, self).toggleWatched(item, state=state, **VIDEO_RELOAD_KW)
        if watched is None:
            return

        self.show_ = (self.episode or self.season).show().reload(includeExtras=1, includeExtrasCount=10,
                                                                 includeOnDeck=1)
        if watched:
            self.wl_auto_remove(self.show_)
            self.checkIsWatchlisted(self.show_)
        self.updateItems(mli)
        util.MONITOR.watchStatusChanged()

    def openItem(self, control=None, item=None, came_from=None):
        if not item:
            mli = control.getSelectedItem()
            if not mli:
                return
            item = mli.dataSource

        self.processCommand(opener.open(item, came_from=came_from))

    def roleClicked(self):
        if self.fromWatchlist:
            return

        return super(EpisodesWindow, self).roleClicked()

    def getRoleItemDDPosition(self, *args, **kwargs):
        y = 900
        if xbmc.getCondVisibility('Control.IsVisible(500)'):
            y += 380
        if xbmc.getCondVisibility('Control.IsVisible(501)'):
            y += 420
        if xbmc.getCondVisibility('!String.IsEmpty(Window.Property(on.extras))'):
            y -= 80
        if xbmc.getCondVisibility('Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible(500)'):
            y -= 500
        if xbmc.getCondVisibility('Integer.IsGreater(Window.Property(hub.focus),1) + Control.IsVisible(501)'):
            y -= 500

        return super(EpisodesWindow, self).getRoleItemDDPosition(y=y, container_id="402")

    def getSeasons(self):
        if not self.seasons:
            self.seasons = self.show_.seasons()

        if not self.seasons:
            return False

        return True

    def next(self):
        if not self._next():
            return
        self.setup()

    __next__ = next

    @busy.dialog()
    def _next(self):
        if self.parentList:
            mli = self.parentList.getListItemByDataSource(self.season)
            if not mli:
                return False

            pos = mli.pos() + 1
            if not self.parentList.positionIsValid(pos):
                pos = 0

            self.season = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getSeasons():
                return False

            if self.season not in self.seasons:
                return False

            pos = self.seasons.index(self.season)
            pos += 1
            if pos >= len(self.seasons):
                pos = 0

            self.season = self.seasons[pos]

        return True

    def prev(self):
        if not self._prev():
            return
        self.setup()

    @busy.dialog()
    def _prev(self):
        if self.parentList:
            mli = self.parentList.getListItemByDataSource(self.season)
            if not mli:
                return False

            pos = mli.pos() - 1
            if pos < 0:
                pos = self.parentList.size() - 1

            self.season = self.parentList.getListItem(pos).dataSource
        else:
            if not self.getSeasons():
                return False

            if self.season not in self.seasons:
                return False

            pos = self.seasons.index(self.season)
            pos -= 1
            if pos < 0:
                pos = len(self.seasons) - 1

            self.season = self.seasons[pos]

        return True

    def searchButtonClicked(self):
        section_id = self.show_.getLibrarySectionId()
        self.processCommand(search.dialog(self, section_id=section_id or None))

    def playButtonClicked(self, shuffle=False, force_episode=None, from_auto_play=False, force_resume_menu=False,
                          start_over=False, resume_now=False):
        if shuffle:
            seasonOrShow = self.season or self.show_
            items = version_tv.queue(self.show_, seasonOrShow.all())
            pl = playlist.LocalPlaylist(items, seasonOrShow.getServer())
            pl.versionQueue = True

            pl.shuffle(shuffle, first=True)
            self.snapshotWatchlistPlayback(pl)
            videoplayer.play(play_queue=pl)
            return True

        else:
            return self.episodeListClicked(force_episode=force_episode, from_auto_play=from_auto_play,
                                           force_resume_menu=force_resume_menu, start_over=start_over,
                                           resume_now=resume_now)

    def shuffleButtonClicked(self):
        self.playButtonClicked(shuffle=True)

    MODERN_ACTION_ROW_IDS = (304, 326, 301, 306, 318, 319, 302, 308, 309, 305, 303)

    def actionRowAnchor(self, control_id, fallback=None):
        if not kodigui.themeShipsTemplates():
            return None
        return kodigui.anchorAboveControl(
            self,
            control_id,
            origin=(105, util.vscalei(924)),
            siblings=self.MODERN_ACTION_ROW_IDS,
            default_width=70,
            default_height=util.vscalei(51),
            inset_x=8,
            inset_y=util.vscalei(10),
            offset_y=8,
            align='bottom-left',
            fallback=fallback,
        )

    def settingsButtonClicked(self):
        mli = self.episodeListControl.getSelectedItem()
        if not mli or mli.dataSource is None or mli.getProperty("is.boundary"):
            return

        episode = mli.dataSource

        if not episode.mediaChoice:
            playerObject = plexplayer.PlexPlayer(episode)
            playerObject.build()
        anchor = self.actionRowAnchor(
            self.SETTINGS_BUTTON_ID,
            fallback=(175, util.vscalei(900), 'bottom-left'),
        )
        playersettings.showDialog(video=episode, non_playback=True, anchor=anchor)
        self.setItemAudioAndSubtitleInfo(episode, mli)

    def infoButtonClicked(self):
        mli = self.episodeListControl.getSelectedItem()
        if not mli or mli.getProperty("is.boundary"):
            return

        episode = mli.dataSource

        if kodigui.themeShipsTemplates():
            # the Modern (2027) theme's media details popup: the screen behind shows the rest
            info.showMediaDetails(episode, hide_chapter_names=self.noTitles and self.hideSpoilers(episode))
            return

        if episode.index:
            subtitle = u'{0} {1}'.format(T(32303, 'Season').format(episode.parentIndex),
                                         T(32304, 'Episode').format(episode.index))
        else:
            subtitle = episode.originallyAvailableAt.asDatetime('%B %d, %Y')

        hide_spoilers = self.hideSpoilers(episode)

        opener.handleOpen(
            info.InfoWindow,
            title=hide_spoilers and self.noTitles and T(33008, '') or episode.title,
            sub_title=subtitle,
            thumb=episode.thumb,
            thumb_opts=self.getThumbnailOpts(episode, hide_spoilers=hide_spoilers),
            thumb_fallback='script.plex/thumb_fallbacks/show.png',
            info=(hide_spoilers and self.noSummaries and T(33008, '')) or episode.summary,
            background=self.getProperty('background'),
            is_16x9=True,
            video=episode
        )
        self.cameFrom = "info"

    def episodeListClicked(self, force_episode=None, from_auto_play=False, force_resume_menu=False,
                           start_over=False, resume_now=False):
        """resume_now: the Modern (2027) theme's Resume - an episode with a resume point resumes, without asking. start_over:
        Restart."""

        if self._returnRefreshFailed and not from_auto_play:
            self._returnRefreshFailed = False
            self.invalidatePlaybackReturn()
            selected = self.episodeListControl.getSelectedItem()
            if not selected or not selected.dataSource:
                return
            # A failed automatic refresh settles into an explicit retry on Play,
            # using the existing foreground loading/error path for that action.
            self.reloadItems([selected], with_progress=True, set_item_info=True)
            if self.closing:
                return

        if self.playBtnClicked and not from_auto_play:
            util.DEBUG_LOG("Not honoring play action: currentItemLoaded: {0}, "
                           "playBtnClicked: {1}, from_auto_play: {2}",
                           self.currentItemLoaded, self.playBtnClicked, from_auto_play)
            return

        # wait for current item to be loaded
        if not from_auto_play:
            amount = 0
            while not self.currentItemLoaded and amount < util.MONITOR.waitAmount(5):
                util.MONITOR.waitFor()
                self.processPendingPlaybackReturn()
                amount += 1

            amount = 0
            while any(not t.finished and not getattr(getattr(t, 'func', None), 'version_lookup', False)
                      for t in self.tasks) and amount < util.MONITOR.waitAmount(5):
                util.MONITOR.waitFor()
                amount += 1

            if not self.currentItemLoaded:
                util.DEBUG_LOG("Not honoring play action: currentItemLoaded: False")
                return

        if not force_episode:
            mli = self.episodeListControl.getSelectedItem()
            if not mli or mli.getProperty("is.boundary"):
                return

            if not version_menu.ready(self, restart=start_over):
                return
            episode = mli.dataSource
        else:
            episode = force_episode

        # read first: a Play that stops here must not leave the answer for the next file of this item
        confirmed = vars(episode).pop('versionConfirmed', None)
        if not episode.available():
            util.messageDialog(T(32312, 'unavailable'), T(32332, 'This item is currently unavailable.'))
            return

        resume = False
        if confirmed is not None:
            resume_now = confirmed
        if episode.viewOffset.asInt() and not start_over:
            if resume_now and not force_resume_menu:
                resume = True
            elif not util.getSetting('assume_resume') or force_resume_menu:
                self.resumeMenuOpen = True
                try:
                    resume_anchor = None
                    if self.hasSeasonTabs:
                        resume_anchor = self.actionRowAnchor(self.RESUME_BUTTON_ID)
                    choice = dropdown.showResumeMenu(
                        episode.viewOffset.asInt(), self.hasSeasonTabs or (from_auto_play and kodigui.themeShipsTemplates()),
                        (660, "middle"), dialog_props=self.dialogProps if from_auto_play else None, anchor=resume_anchor)
                finally:
                    self.resumeMenuOpen = False

                if not choice:
                    return

                if choice['key'] == 'resume':
                    resume = True
            else:
                resume = True

        if not from_auto_play:
            self.playBtnClicked = True

        self.invalidatePlaybackReturn(clear_progress=True)

        items = playlist.reorder_with_specials(
            version_tv.queue(self.show_, self.show_.all()),
            mode=util.getSetting('tv_specials_order', 'default')
        )
        original = getattr(self, 'autoplayOrigin', None) if force_episode and from_auto_play else None
        if not force_episode and version_menu.valid(self):
            original = self.versionOrigin
        pl = playlist.LocalPlaylist(version_tv.replace(items, episode, original), self.show_.getServer())
        pl.versionQueue = True
        try:
            # inject our show in case we need to access show metadata from the player
            episode._show = self.show_
            if len(pl) > 1:  # Don't use playlist if it's only this video
                for ep in pl:
                    ep._show = self.show_

                pl.setCurrent(episode)
                self.snapshotWatchlistPlayback(pl)
                self.processCommand(videoplayer.play(play_queue=pl, resume=resume, bgm=self.useBGM))
                self.playBtnClicked = False
                return True

            self.snapshotWatchlistPlayback([episode])
            self.processCommand(videoplayer.play(video=episode, resume=resume, bgm=self.useBGM))
            self.playBtnClicked = False
            return True
        except util.NoDataException:
            util.ERROR("No data - deleted or server disconnected?", notify=True, time_ms=5000)
            self.doClose()

    def optionsButtonClicked(self, from_item=False):
        options = []

        mli = self.episodeListControl.getSelectedItem()
        # the episode selected; None on a paging marker, whose menu is the season's and show's
        episode = mli.dataSource if mli and not mli.getProperty("is.boundary") else None

        if episode is not None:
            inProgress = mli.dataSource.viewOffset.asInt()
            if inProgress and util.getSetting('assume_resume'):
                options.append({'key': 'play_startover', 'display': T(32317, 'Play from beginning')})
                options.append(dropdown.SEPARATOR)

            if not mli.dataSource.isWatched or inProgress:
                options.append({'key': 'mark_watched', 'display': T(32319, 'Mark Played')})
            if mli.dataSource.isWatched or inProgress:
                options.append({'key': 'mark_unwatched', 'display': T(32318, 'Mark Unplayed')})

            if watchtogether.offers(mli.dataSource):
                options.append({'key': 'watch_together', 'display': T(35260, 'Watch together')})

            # if True:
            #     options.append({'key': 'add_to_playlist', 'display': '[COLOR FF808080]Add To Playlist[/COLOR]'})

        if xbmc.getCondVisibility('Player.HasAudio + MusicPlayer.HasNext'):
            options.append({'key': 'play_next', 'display': T(32325, 'Play Next')})

        if self.season:
            if self.season.isWatched:
                options.append({'key': 'mark_season_unwatched', 'display': T(32320, 'Mark Season Unplayed')})
            else:
                options.append({'key': 'mark_season_watched', 'display': T(32321, 'Mark Season Played')})

        if self.show_:
            if options:
                options.append(dropdown.SEPARATOR)

            options.append({'key': 'playback_settings', 'display': T(32925, 'Playback Settings')})
            options.append(dropdown.SEPARATOR)

        if plexapp.ACCOUNT.isAdmin:
            options.append({'key': 'refresh', 'display': T(33719, 'Refresh metadata')})

            if episode is not None and episode.server.allowsMediaDeletion:
                options.append({'key': 'delete', 'display': T(32322, 'Delete')})

        # if xbmc.getCondVisibility('Player.HasAudio') and self.section.TYPE == 'artist':
        #     options.append({'key': 'add_to_queue', 'display': 'Add To Queue'})

        if options:
            options.append(dropdown.SEPARATOR)

        options.append({'key': 'to_show', 'display': T(32323, 'Go To Show')})
        section_title = self.show_.getLibrarySectionTitle() if self.show_ else ''
        if section_title:
            options.append({'key': 'to_section', 'display': T(32324, u'Go to {0}').format(section_title)})

        if 'items' in util.getSetting('cache_requests'):
            options.append({'key': 'cache_reset', 'display': T(33728, "Clear cache for item")})

        pos = None
        anchor = self.actionRowAnchor(
            self.OPTIONS_BUTTON_ID,
            fallback=(245, util.vscalei(900), 'bottom-left'),
        )
        if self.hasSeasonTabs:
            choice = dropdown.showDetailMenu(options, anchor=anchor)
        else:
            pos = (500, util.vscalei(620))
            if from_item:
                viewPos = self.episodeListControl.getViewPosition()
                optsLen = len(list(filter(None, options)))
                # dropDown handles any overlap with the right window boundary, so we don't need to care here
                pos = (
                    (((viewPos + 1) * 359) - 100),
                    util.vscalei(649) if optsLen < 7 else 649 - util.vscalei(66) * (optsLen - 6))

            choice = dropdown.showDropdown(options, pos, close_direction='left',
                                           set_dropdown_prop=False)
        if not choice:
            return

        if choice['key'] == 'play_next':
            xbmc.executebuiltin('PlayerControl(Next)')
        elif choice['key'] == 'mark_watched':
            self.toggleWatched(mli, state=True)
        elif choice['key'] == 'mark_unwatched':
            self.toggleWatched(mli, state=False)
        elif choice['key'] == 'watch_together':
            watchtogether.start(mli.dataSource, self)
        elif choice['key'] == 'mark_season_watched':
            self.toggleWatched(item=self.season, state=True)
        elif choice['key'] == 'mark_season_unwatched':
            self.toggleWatched(item=self.season, state=False)
        elif choice['key'] == 'to_show':
            self.cameFrom = "show"
            show = episode.show() if episode is not None else self.show_
            season = episode.season() if episode is not None else (self.season or self.show_)
            self.processCommand(opener.open(show.ratingKey, came_from=season.ratingKey, server=show.server))
        elif choice['key'] == 'to_section':
            self.cameFrom = "library"
            show = episode.show() if episode is not None else self.show_
            section = plexlibrary.LibrarySection.fromFilter(show)
            self.processCommand(opener.sectionClicked(section, came_from=show.ratingKey))
        elif choice['key'] == 'delete':
            if self.delete(mli.dataSource):
                if not self.closing:
                    if self.episode == mli.dataSource:
                        self.episode = None
                    if self.episodesPaginator:
                        if self.episodesPaginator._currentEpisode == mli.dataSource:
                            self.episodesPaginator.setEpisode(None)
                        rows = self.episodesPaginator.versionRows
                        self.episodesPaginator.leafCount = (
                            len(rows) if rows is not None else int(self.season.leafCount) if self.season else 0)
                    self.fillEpisodes()
        elif choice['key'] == 'playback_settings':
            self.playbackSettings(self.show_, pos, anchor=anchor if pos is None else None)
        elif choice['key'] == 'refresh':
            # a paging marker's: the season's (updateItems() with no item rebuilds the list)
            (episode or self.season or self.show_).refresh()
            self.updateItems(mli if episode is not None else None)
        elif choice['key'] == 'play_startover':
            self.episodeListClicked(start_over=True)
        elif choice["key"] == "cache_reset":
            try:
                target = episode or self.season or self.show_
                util.DEBUG_LOG('Clearing requests cache for {}...', target)
                target.clearCache()
                target.reload()
                self.updateItems(mli if episode is not None else None)
            except Exception as e:
                util.DEBUG_LOG("Couldn't clear cache: {}", e)

    def mediaButtonClicked(self):
        if version_menu.choose(self):
            return
        options = []
        mli = self.episodeListControl.getSelectedItem()
        ds = mli.dataSource
        for media in ds.media:
            ind = ''
            if ds.mediaChoice and media.id == ds.mediaChoice.media.id:
                ind = 'script.plex/home/device/check.png'
            options.append({'key': media, 'display': media.versionString(), 'indicator': ind})
        heading = T(32450, 'Choose Version')
        if self.hasSeasonTabs:
            anchor = self.actionRowAnchor(
                version_menu.BUTTON,
                fallback=(245, util.vscalei(900), 'bottom-left'),
            )
            choice = dropdown.showDetailMenu(options, heading=heading, anchor=anchor)
        else:
            choice = dropdown.showDropdown(options, header=heading, with_indicator=True)
        if not choice:
            return False

        copies.chooseVersion(ds, choice['key'])
        self.setPostReloadItemInfo(ds, mli)

    def delete(self, item):
        button = optionsdialog.show(
            T(32326, 'Really delete?'),
            T(33036, "Delete episode S{0:02d}E{1:02d} from {2}?").format(item.parentIndex.asInt(),
                                                                         item.index.asInt(), item.defaultTitle),
            T(32328, 'Yes'),
            T(32329, 'No')
        )

        if button != 0:
            return

        if not self._delete():
            util.messageDialog(T(32330, 'Message'), T(32331, 'There was a problem while attempting to delete the media.'))
        else:
            return True

    @busy.dialog()
    def _delete(self):
        mli = self.episodeListControl.getSelectedItem()
        if not mli or mli.getProperty("is.boundary"):
            return

        video = mli.dataSource
        success = video.delete()
        util.LOG('Media DELETE: {0} - {1}', video, success and 'SUCCESS' or 'FAILED')
        if success:
            self.episodeListControl.removeItem(mli.pos())
            if self.show_:
                version_tv.forget(self.show_, video)
            if not self.episodeListControl.size():
                self.dismiss()
            else:
                try:
                    (self.season or self.show_).reload()
                except Exception:
                    self.dismiss()
                else:
                    if self.season and not self.season.leafCount.asInt():
                        self.dismiss()
        return success

    def checkForHeaderFocus(self, action, initial=False):
        # don't continue if we're still waiting for tasks
        continuous = isinstance(self.episodesPaginator, ContinuousEpisodesPaginator)
        if continuous and not initial and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
            self.episodesPaginator.prefetch()
        if not self.episodesPaginator or (self.tasks and not (continuous and self.initialized)):
            if self.tasks and not initial:
                util.DEBUG_LOG("Episodes: Moving too fast through paginator, throttling.")
            return

        if not continuous and self.episodesPaginator.boundaryHit:
            items = self.episodesPaginator.paginate()
            self.reloadItems(items)
            return True

        mli = self.episodeListControl.getSelectedItem()
        if not mli or mli.getProperty("is.boundary"):
            return

        lastItem = self.lastItem

        if (action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_LEFT) and lastItem
                and (not self.hasSeasonTabs or util.getSetting('hubs_round_robin_other', False))):
            items = self.episodesPaginator.wrap(mli, lastItem, action)
            #xbmc.sleep(100)
            mli = self.episodeListControl.getSelectedItem()
            if items:
                self.reloadItems(items)
                if not getattr(self, 'closing', False) and mli and not mli.getProperty("is.boundary"):
                    self.lastItem = mli
                    self.setProgress(mli)
                    self.fillRoles()
                if not initial:
                    self.manuallySelected = True
                return True

        if mli != self.lastItem and not mli.getProperty("is.boundary"):
            self.lastItem = mli
            if mli.dataSource:
                version_menu.load(self, mli)
            self.setProgress(mli)
            self.fillRoles()

        if action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_PAGE_UP):
            if mli.getProperty('is.header'):
                xbmc.executebuiltin('Action(up)')
        if action in (xbmcgui.ACTION_MOVE_DOWN, xbmcgui.ACTION_PAGE_DOWN, xbmcgui.ACTION_MOVE_LEFT,
                      xbmcgui.ACTION_MOVE_RIGHT):
            if not initial and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
                self.manuallySelected = True
            if mli.getProperty('is.header'):
                xbmc.executebuiltin('Action(down)')

    def updateProperties(self):
        showTitle = self.show_ and self.show_.title or ''
        self.setBoolProperty('disable_playback', self.fromWatchlist)
        self.setBoolProperty('current_item.loaded', False)
        self.postpone_simple(self.updateBackgroundFrom, self.season or self.show_)

        self.setProperty('season.thumb', (self.season or self.show_).thumb.asTranscodedImageURL(*self.POSTER_DIM))
        self.setProperty('show.title', showTitle)
        # the heading here is the show's, and the server points an episode's clearLogo at the show anyway
        tall_logo = self.hasSeasonTabs
        logo_size = util.scaleResolution(660, 98) if tall_logo else self.CLEAR_LOGO_DIM
        self.setProperty('clear.logo', util.clearLogoFrom(self.show_ or self.season, *logo_size, allow_tall=tall_logo))
        self.setProperty('season.title', (self.season or self.show_).title)

        if self.season:
            self.setProperty('episodes.header', u'{0} \u2022 {1}'.format(showTitle,
                                                                         T(32303, 'Season').format(self.season.index)))
            self.setProperty('extras.header', u'{0} \u2022 {1}'.format(T(32305, 'Extras'),
                                                                       T(32303, 'Season').format(self.season.index)))
        else:
            self.setProperty('episodes.header', u'Episodes')
            self.setProperty('extras.header', u'Extras')

        self.setProperty('seasons.header',
                         u'{0} \u2022 {1}'.format(showTitle, T(32942, 'Seasons')))
        self.setProperty('related.header', T(32306, 'Related Shows'))
        genres = [g.tag for g in self.show_.genres()][:2]
        self.genre = genres[0] if genres else ''
        self.shortGenres = u', '.join(genres)

    @busy.dialog()
    def updateItems(self, item=None):
        if item:
            item.setProperty('unwatched', not item.dataSource.isWatched and '1' or '')
            item.setProperty('watched', item.dataSource.isPlayed and '1' or '')
            self.setProgress(item)
            item.setProperty('progress', util.getProgressImage(item.dataSource))
            (self.season or self.show_).reload()

            if self.noRatings:
                self.populateRatings(item.dataSource, item, hide_ratings=self.hideSpoilers(item.dataSource))
            self.setUserItemInfo(item)
        else:
            self.fillEpisodes(update=True)
            if not self.cameFrom:
                VIDEO_PROGRESS.clear()

        if self.episode:
            self.episode.reload()

    def setUserItemInfo(self, mli, video=None, types=("title", "thumbnail", "summary"), watched=None,
                        fully_watched=None, hide_spoilers=None):
        video = video or mli.dataSource

        properties = {}
        methods = []
        if self.noSpoilers == "off" and not hide_spoilers:
            # no special handling
            if "title" in types:
                properties["title"] = video.title
                methods.append(("setLabel", video.title))
            if "summary" in types:
                properties["summary"] = video.summary.strip().replace('\t', ' ')

            if "thumbnail" in types:
                methods.append(("setThumbnailImage", video.thumb.asTranscodedImageURL(*self.THUMB_AR16X9_DIM)))

        else:
            hide_spoilers = hide_spoilers if hide_spoilers is not None else \
                self.hideSpoilers(video, fully_watched=fully_watched, watched=watched)
            hide_title = hide_spoilers and self.noTitles
            if "title" in types:
                tit = hide_title and T(33008, '') or video.title
                properties["title"] = tit
                methods.append(("setLabel", tit))

            if "summary" in types:
                properties["summary"] = ((hide_spoilers and self.noSummaries and T(33008, '')) or
                                         video.summary.strip().replace('\t', ' '))

            if "thumbnail" in types:
                opts = self.getThumbnailOpts(video, fully_watched=fully_watched, watched=watched,
                                             hide_spoilers=hide_spoilers)
                blur = opts.get('blur') or 0

                def _apply_blurred(path, mli=mli, video=video):
                    if not getattr(self, 'closing', False) and self.spoilerScreenOpen() and mli.dataSource is video \
                            and self.noImages and self.hideSpoilers(video):
                        mli.setThumbnailImage(path)

                methods.append(("setThumbnailImage",
                                self.episodeThumbURL(video, *self.THUMB_AR16X9_DIM, blur=blur,
                                                     on_blurred=_apply_blurred if blur else None)))

        for property, value in properties.items():
            mli.setProperty(property, value)

        for method, value in methods:
            getattr(mli, method)(value)

    def setItemInfo(self, video, mli):
        # video.reload(checkFiles=1)
        bg_art = video.art
        if self.noImages and self.noSpoilers != "off" and self.hideSpoilers(video):
            bg_art = video.get('grandparentArt') or video.get('parentArt') or video.art
        mli.setProperty('background', util.backgroundFromArt(bg_art, width=self.width, height=self.height))
        mli.setProperty('show.title', video.grandparentTitle or (self.show_.title if self.show_ else ''))
        mli.setProperty('duration', util.durationToText(video.duration.asInt()))
        mli.setProperty('video.rendering', video.videoCodecRendering)
        self.setUserItemInfo(mli, video, types=("title", "summary"))

        if video.index:
            mli.setProperty('season', T(32303, 'Season').format(video.parentIndex))
            mli.setProperty('episode', T(32304, 'Episode').format(video.index))
            # zero-padded and joined, unlike the "S1 • E3" used elsewhere: the heading it goes into already
            # separates its fields with bullets and a third one reads as noise
            seIndex = u'{0}{1}'.format(T(32310, 'S').format('{0:02d}'.format(video.parentIndex.asInt())),
                                       T(32311, 'E').format('{0:02d}'.format(video.index.asInt())))
        else:
            mli.setProperty('season', '')
            mli.setProperty('episode', '')
            seIndex = ''

        mli.setProperty('date', util.cleanLeadingZeros(video.originallyAvailableAt.asDatetime('%B %d, %Y')))

        # SxxEyy and the air date, merged into the heading ahead of the episode title. Composed here rather
        # than in the skin because $INFO can't drop a separator for a special with no index, or for an
        # episode with no air date, without leaving a stray bullet behind.
        heading = [p for p in (seIndex, video.originallyAvailableAt.asDatetime(util.shortDF)) if p]
        mli.setProperty('heading.prefix', heading and u'{0} • '.format(u' • '.join(heading)) or '')

        # mli.setProperty('related.header', 'Related Shows')
        mli.setProperty('year', video.year)
        mli.setProperty('content.rating', util.classificationLabel(video.contentRating) if self.hasSeasonTabs else video.contentRating.split('/', 1)[-1])
        mli.setProperty('genre', self.genre)
        mli.setProperty('genres.short', self.shortGenres)
        # the show's edition, which Plex gives each episode too: the Modern (2027) meta row's pill
        mli.setProperty('edition', u'{0}'.format(video.get('editionTitle') or ''))
        self.populateRatings(video, mli, hide_ratings=self.hideSpoilers(video) and self.noRatings)

    def setPostReloadItemInfo(self, video, mli):
        if not self.fromWatchlist:
            self.setItemAudioAndSubtitleInfo(video, mli)
            mli.setProperty('unwatched', not video.isWatched and '1' or '')
            mli.setProperty('watched', video.isPlayed and '1' or '')
            mli.setProperty('video.res', video.resolutionString())
            mli.setProperty('audio.codec', video.audioCodecString())
            mli.setProperty('video.codec', video.videoCodecString())
            mli.setProperty('audio.channels', video.audioChannelsString(metadata.apiTranslate))
            mli.setProperty('video.rendering', video.videoCodecRendering)
            mli.setBoolProperty('unavailable', not video.available())
            # a failed version lookup keeps the button, to retry it (version_menu.show_button())
            retry = version_menu.valid(self) and self.versionRow is mli and (self.versionLookup.failed or self.versionMissing)
            mli.setBoolProperty('media.multiple', len(list(filter(lambda x: x.isAccessible(), video.media()))) > 1 or retry)

        directors = u' / '.join([d.tag for d in video.directors()][:2])
        directorsLabel = len(video.directors) > 1 and T(32401, u'DIRECTORS').upper() or T(32383,
                                                                                          u'DIRECTOR').upper()
        mli.setProperty('directors', directors and u'{0}    {1}'.format(directorsLabel, directors) or '')
        writers = u' / '.join([r.tag for r in video.writers()][:2])
        writersLabel = len(video.writers) > 1 and T(32403, u'WRITERS').upper() or T(32402, u'WRITER').upper()
        mli.setProperty('writers',
                        writers and u'{0}{1}    {2}'.format(directors and '    ' or '', writersLabel, writers) or '')

    def setItemAudioAndSubtitleInfo(self, video, mli):
        if util.getSetting('use_external_audio', False) and hasattr(type(video), 'discoverExternalAudioStreams'):
            video.discoverExternalAudioStreams()

        sas = video.selectedAudioStream()

        if sas:
            if len(video.audioStreams) > 1:
                mli.setProperty(
                    'audio', sas and u'{0} \u2022 {1} {2}'.format(sas.getTitle(metadata.apiTranslate),
                                                                  len(video.audioStreams) - 1, T(32307, 'More'))
                    or T(32309, 'None')
                )
            else:
                mli.setProperty('audio', sas and sas.getTitle(metadata.apiTranslate) or T(32309, 'None'))
        else:
            mli.setProperty('audio', '')

        sss = video.selectedSubtitleStream(forced_subtitles_override=
                                           util.getSetting("forced_subtitles_override") and pnUtil.ACCOUNT.subtitlesForced == 0,
                                           deselect_subtitles=getNativeLanguages(util.getSetting("disable_subtitle_languages") or []))
        if sss:
            if len(video.subtitleStreams) > 1:
                mli.setProperty(
                    'subtitles', u'{0} \u2022 {1} {2}'.format(sss.getTitle(metadata.apiTranslate), len(video.subtitleStreams) - 1, T(32307, 'More'))
                )
            else:
                mli.setProperty('subtitles', sss.getTitle(metadata.apiTranslate))
        else:
            if video.subtitleStreams:
                mli.setProperty('subtitles', u'{0} \u2022 {1} {2}'.format(T(32309, 'None'), len(video.subtitleStreams), T(32308, 'Available')))
            else:
                mli.setProperty('subtitles', T(32309, 'None'))

    def setProgress(self, mli, view_offset=None):
        video = mli.dataSource
        view_offset = view_offset if view_offset is not None else video.viewOffset.asInt()
        if view_offset and video.duration.asInt():
            width = view_offset and (1 + int((view_offset / video.duration.asFloat()) * util.hscalei(self.width))) or 1
            self.progressImageControl.setWidth(width)
        else:
            self.progressImageControl.setWidth(1)

        if view_offset:
            mli.setProperty('remainingTime', T(33615,
                                               "{time} left").format(time=video._remainingTimeString(view_offset)))
            # the Modern (2027) theme's Resume/Restart in place of Play (getPlayButtonID()), Resume's label its time left
            mli.setBoolProperty('in.progress', True)
            mli.setProperty('resume.timeleft', T(33615, "{time} left").format(
                time=util.remainingTimeToShortText(video.duration.asInt() - view_offset)))
        else:
            mli.setProperty('remainingTime', '')
            mli.setBoolProperty('in.progress', False)
            mli.setProperty('resume.timeleft', '')

    def createListItem(self, episode):
        if episode.index:
            subtitle = u'{0} \u2022 {1}'.format(T(32310, 'S').format(episode.parentIndex),
                                                T(32311, 'E').format(episode.index))
        else:
            subtitle = episode.originallyAvailableAt.asDatetime('%m/%d/%y')

        mli = kodigui.ManagedListItem(
            '',
            subtitle,
            data_source=episode
        )
        self.setUserItemInfo(mli, types=("title", "thumbnail"))
        mli.setProperty('episode.number', str(episode.index) or '')
        mli.setProperty('episode.duration', util.durationToText(episode.duration.asInt()))
        mli.setProperty('unwatched', not episode.isWatched and '1' or '')
        mli.setProperty('watched', episode.isPlayed and '1' or '')
        # mli.setProperty('progress', util.getProgressImage(obj))
        return mli

    def fillEpisodes(self, update=False, from_redirect=False):
        if not self._playbackReturning:
            self.invalidatePlaybackReturn()
        items = self.episodesPaginator.paginate()
        if from_redirect:
            self.episodeListControl.setSelectedItemByPos(0)
        if not update:
            self.selectEpisode()
        self.reloadItems(items, with_progress=True)

    @close_safe
    def reloadItems(self, items, with_progress=False, skip_progress_for=None, set_item_info=False):
        if self.closing:
            return

        if self._playbackReturning:
            targets = list({str(m.dataSource.ratingKey): m.dataSource for m in items if m.dataSource}.values())
            requests = [(item, dict(checkFiles=1, includeChapters=1, includeMarkers=1)) for item in targets]
            requests.append((self.show_, dict(checkFiles=1, includeOnDeck=1, **VIDEO_RELOAD_KW)))
            self.startPlaybackReturn(requests, completed=self._returnCompleted, watchlist_ref=self.show_,
                                     seasons=str(self.show_.key))
            self._returnRefreshFailed = False
            selected = self.episodeListControl.getSelectedItem()
            self.currentItemLoaded = bool(selected and selected.dataSource and selected.dataSource.mediaChoice)
            self.setBoolProperty('current_item.loaded', self.currentItemLoaded)
            self.initialized = True
            self.selectPlayButton()
            return

        tasks = []
        cur_mli = self.episodeListControl.getSelectedItem()

        if cur_mli and cur_mli.dataSource:
            # handle our currently selected episode first, synchronously, then use background tasks to load the remaining
            # episode's details
            item_progress = with_progress
            if skip_progress_for:
                item_progress = False if cur_mli.dataSource.ratingKey in skip_progress_for else with_progress

            try:
                cur_mli.dataSource.reload(checkFiles=1, includeChapters=1, fromMediaChoice=cur_mli.dataSource.mediaChoice is not None,
                                          skip_cache=True)
                self.applyPlaybackProgress(cur_mli.dataSource)
                util.DEBUG_LOG("Episodes: Sync-loading currently selected item: {}", cur_mli.dataSource)
                self._reloadItem(cur_mli, with_progress=item_progress, set_item_info=set_item_info)
            except:
                util.ERROR("No data - deleted or server disconnected?", notify=True, time_ms=5000)
                self.doClose()
                return
            util.DEBUG_LOG("Episodes: Currently selected item loaded")
            self.currentItemLoaded = True
            self.lastItem = cur_mli
            self.setBoolProperty('current_item.loaded', True)
        else:
            util.LOG("Episodes: There's no current item to be loaded, something's wrong.")

        if not self.hadUserInteraction:
            self.selectPlayButton()

        fetch = []
        for mli in items:
            if not mli.dataSource:
                continue

            if mli == cur_mli:
                continue

            item_progress = with_progress
            if skip_progress_for:
                item_progress = False if mli.dataSource.ratingKey in skip_progress_for else with_progress

            fetch.append((mli.dataSource, item_progress))

        task = EpisodesReloadTask().setup(fetch, self.reloadItemsCallback, set_item_info=set_item_info)
        self.tasks.add(task)
        tasks.append(task)

        backgroundthread.BGThreader.addTasks(tasks)

    def onPlaybackReturnMetadata(self, data):
        # Resolve current list items on the owner thread; workers never retain them.
        generation = self._returnGeneration
        from lib import playback_sync
        scope = playback_sync.accountScope()
        for mli in self.episodeListControl:
            if not self.playbackReturnCurrent(generation, scope):
                return
            if (mli.dataSource and str(mli.dataSource.ratingKey) in data
                    and self._returnTargets.get(str(mli.dataSource.ratingKey)) is mli.dataSource):
                self._reloadItem(mli, with_progress=True, set_item_info=True)
        if not self.playbackReturnCurrent(generation, scope):
            return
        mli = self.episodeListControl.getSelectedItem()
        if mli and mli.dataSource and str(mli.dataSource.ratingKey) in data:
            self._returnRefreshFailed = False
            self.currentItemLoaded = True
            self.setBoolProperty('current_item.loaded', True)
            self.setProgress(mli)
        elif mli and mli.dataSource and self._returnTargets.get(str(mli.dataSource.ratingKey)) is mli.dataSource:
            self.onPlaybackReturnDiscarded()

    def onPlaybackReturnDiscarded(self):
        if not self.currentItemLoaded:
            self._returnRefreshFailed = True
            self.currentItemLoaded = True
            self.setBoolProperty('current_item.loaded', True)
            self.selectPlayButton()

    def onPlaybackReturnSeasons(self, data):
        seasons = plexobjects.listItems(self.show_.server, str(self.show_.key), libtype='season',
                                        data=data, container=self.show_)
        self.fillEpisodeSeasons(self.show_, update=True, seasons=seasons)

    def getPlayButtonID(self, mli, base=None):
        if self.modern2027Buttons:
            # one button row: Resume, not Play, for a part-watched episode (base - the still-loading Play - first)
            if not base and mli.getProperty('in.progress'):
                base = self.RESUME_BUTTON_ID
            return base or self.PLAY_BUTTON_ID
        return (base and base or self.PLAY_BUTTON_ID) + (mli.getProperty('media.multiple') and 1000 or 0)

    @close_safe
    def _reloadItem(self, mli, with_progress=False, set_item_info=False):
        if self.closing:
            return

        episode = mli.dataSource
        if not episode.mediaChoice:
            episode.setMediaChoice()

        try:
            self.setPostReloadItemInfo(episode, mli)
            if set_item_info:
                self.setUserItemInfo(mli)
        except:
            util.ERROR("No data - deleted or server disconnected?", notify=True, time_ms=5000)
            self.doClose()
            return

        if with_progress:
            self.episodesPaginator.prepareListItem(None, mli)
        if self.episodeListControl.getSelectedItem() is mli:
            version_menu.load(self, mli)

    @close_safe
    def reloadItemsCallback(self, task, episodes, set_item_info=False):
        if self.closing:
            return

        for ep, with_progress in episodes:
            # todo: implement hashmap over datasource:mli?
            mli = self.episodeListControl.getListItemByDataSource(ep)
            if mli is not None:
                self._reloadItem(mli, with_progress=with_progress, set_item_info=set_item_info)
        try:
            task.episodes = None
            self.tasks.remove(task)
            del task
        except:
            pass

    def fillExtras(self):
        items = []
        idx = 0

        seasonOrShow = self.season or self.show_

        if not seasonOrShow.extras:
            self.extraListControl.reset()
            return False

        for extra in seasonOrShow.extras():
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
        if not self.relatedPaginator or not self.relatedPaginator.leafCount:
            self.relatedListControl.reset()
            return

        items = self.relatedPaginator.paginate()
        if not items:
            return False

        return True

    def fillRoles(self):
        items = []
        idx = 0

        selected = self.episodeListControl.getSelectedItem()
        # a paging marker has no episode: the show's cast
        ds = selected and selected.dataSource or self.show_

        if not ds.roles:
            self.rolesListControl.reset()
            return False

        roles = ds.combined_roles if util.getUserSetting('show_directors', True) else ds.roles

        for role in roles:
            mli = kodigui.ManagedListItem(role.tag, role.role or
                                          util.TRANSLATED_ROLES[role.translated_role],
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
