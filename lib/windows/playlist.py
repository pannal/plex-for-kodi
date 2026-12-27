from __future__ import absolute_import

import threading

import plexnet
from kodi_six import xbmc
from kodi_six import xbmcgui
from six.moves import range

from plexnet import signalsmixin
from lib import backgroundthread
from lib import player
from lib import util
from lib.util import T
from . import busy
from . import dropdown
from . import kodigui
from . import opener
from . import search
from . import videoplayer
from . import windowutils
from .mixins.spoilers import SpoilersMixin

PLAYLIST_PAGE_SIZE = 500

class ChunkRequestTask(backgroundthread.Task):
    WINDOW = None

    @classmethod
    def reset(cls):
        del cls.WINDOW
        cls.WINDOW = None

    def setup(self, start, size):
        self.start = start
        self.size = size
        return self

    def contains(self, pos):
        return self.start <= pos <= (self.start + self.size)

    def run(self):
        if self.isCanceled():
            return

        try:
            items = self.WINDOW.playlist.extend(self.start, self.size)
            if self.isCanceled():
                return

            if not self.WINDOW:  # Window is closed
                return

            self.WINDOW.chunkCallback(items, self.start)
        except AttributeError:
            util.DEBUG_LOG('Playlist window closed, ignoring chunk at index {0}', self.start)
        except plexnet.exceptions.BadRequest:
            util.DEBUG_LOG('404 on playlist: {0}', lambda: repr(self.WINDOW.playlist.title))


class PlaylistWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin,
                     signalsmixin.SignalsMixin, SpoilersMixin):
    xmlFile = 'script-plex-playlist.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    OPTIONS_GROUP_ID = 200
    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202
    PLAYER_STATUS_BUTTON_ID = 204

    PLAY_BUTTON_ID = 301
    SHUFFLE_BUTTON_ID = 302
    OPTIONS_BUTTON_ID = 303

    LI_AR16X9_THUMB_DIM = util.scaleResolution(178, 100)
    LI_SQUARE_THUMB_DIM = util.scaleResolution(100, 100)
    LI_POSTER_THUMB_DIM = util.scaleResolution(53, 80)

    ALBUM_THUMB_DIM = util.scaleResolution(630, 630)

    PLAYLIST_LIST_ID = 101

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        signalsmixin.SignalsMixin.__init__(self)
        # episodes' titles and stills (createEpisodeListItem())
        SpoilersMixin.__init__(self)
        self.playlist = kwargs.get('playlist')
        self.exitCommand = None
        self.tasks = backgroundthread.Tasks()
        self.isPlaying = False
        self.video_progress = {}
        self.seenPoster = False
        self.seenWide = False
        ChunkRequestTask.WINDOW = self

    def onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.setupSummary()
        self.playlistListControl = kodigui.ManagedControlList(self, self.PLAYLIST_LIST_ID, 5)
        self.setProperties()
        player.PLAYER.on('new.video', self.onNewVideo)
        player.PLAYER.on('video.progress', self.onVideoProgress)
        self.on('playlist.filled', self.onPlaylistFilled)

        self.fillPlaylist()
        self.setFocusId(self.PLAYLIST_LIST_ID)

    def onReInit(self):
        self.playlistListControl.setSelectedItemByDataSource(self.playlist.current())

    # def onAction(self, action):
    #     try:
    #         if action in(xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_CONTEXT_MENU):
    #             if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)):
    #                 self.setFocusId(self.OPTIONS_GROUP_ID)
    #                 return
    #     except:
    #         util.ERROR()

    #     self.defOnAction(action)

    def onNewVideo(self, *args, **kwargs):
        video = kwargs.get("video")
        self.playlist.setCurrent(self.playlist.getPosFromItem(video))

    def onVideoProgress(self, data=None, **kwargs):
        if not data:
            return

        util.DEBUG_LOG("Storing video progress data: {}", data)
        gprk, prk, rk, state = data
        self.video_progress[rk] = state

    def onAction(self, action):
        if self.backFromSidebar(action):
            return
        try:
            if action == xbmcgui.ACTION_CONTEXT_MENU and self.sidebarList is not None and self.getFocusId() == self.PLAY_BUTTON_ID:
                self.showPlayChoices(shuffle=True)
                return
            if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                self.doClose()
            elif self.playlist.playlistType == 'video' and action == xbmcgui.ACTION_CONTEXT_MENU:
                return self.plItemPlaybackMenu()
        except:
            util.ERROR()

        kodigui.ControlledWindow.onAction(self, action)

    def onFocus(self, controlID):
        self.trackSidebarFocus(controlID)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == self.PLAYLIST_LIST_ID:
            self.playlistListClicked()
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID == self.PLAY_BUTTON_ID:
            self.playlistListClicked(no_item=True, shuffle=False, play=True)
        elif controlID == self.SHUFFLE_BUTTON_ID:
            self.playlistListClicked(no_item=True, shuffle=True, play=True)
        elif controlID == windowutils.SUMMARY_BUTTON_ID:
            self.showFullSummary(self.playlist.title)
        elif controlID == self.OPTIONS_BUTTON_ID:
            self.optionsButtonClicked()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()

    def doClose(self, **kw):
        player.PLAYER.off('new.video', self.onNewVideo)
        player.PLAYER.off('video.progress', self.onVideoProgress)
        self.off('playlist.filled', self.onPlaylistFilled)
        kodigui.ControlledWindow.doClose(self)
        self.tasks.cancel()
        ChunkRequestTask.reset()

    def _refreshItemProgress(self, mli):
        if not mli or not mli.dataSource:
            return
        if mli.dataSource.type not in ('episode', 'movie', 'clip'):
            return
        rk = str(mli.dataSource.ratingKey)
        if rk in self.video_progress:
            self.video_progress.pop(rk, None)
            mli.dataSource.clearCache()
            mli.dataSource.reload(skip_cache=True)
            self.updateListItem(mli.pos(), mli.dataSource)

    def plItemPlaybackMenu(self, select_choice='visit', mli=None, no_item=False):
        mli = mli or self.playlistListControl.getSelectedItem()
        if not mli or not mli.dataSource:
            return

        self._refreshItemProgress(mli)
        can_resume = mli.dataSource.viewOffset.asInt()

        options = [
            {'key': 'visit', 'display': T(33019, 'Visit Media Item')},
            {'key': 'play', 'display': T(33020, 'Play') if not can_resume else T(32317, 'Play from beginning')},
        ]
        if can_resume:
            options.append({'key': 'resume', 'display': T(32429, 'Resume from {0}').format(
                    util.timeDisplay(mli.dataSource.viewOffset.asInt()).lstrip('0').lstrip(':'))})

        heading = T(33021, 'Choose action')
        selected = 2 if select_choice == 'resume' else 1 if util.addonSettings.playlistVisitMedia else 0
        if self.sidebarList is not None:
            choice = dropdown.showDetailMenu(options, heading=heading, selected_idx=selected)
        else:
            choice = dropdown.showDropdown(options, pos=(660, 441), close_direction='none', set_dropdown_prop=False,
                                           header=heading, select_index=selected)

        if not choice:
            return

        if choice['key'] == 'visit':
            self.openItem(mli.dataSource)
        elif choice['key'] == 'play':
            self.playlistListClicked(no_item=no_item, resume=False, play=True)
        elif choice['key'] == 'resume':
            self.playlistListClicked(no_item=no_item, resume=True, play=True)

    def sidebarSectionKey(self):
        from . import home
        return home.playlists_section.key

    def searchButtonClicked(self):
        self.processCommand(search.dialog(self))

    def playlistListClicked(self, no_item=False, shuffle=False, resume=None, play=False):
        if no_item:
            mli = None
        else:
            mli = self.playlistListControl.getSelectedItem()
            if not mli or not mli.dataSource:
                return

        if self.playlist.playlistType == 'video' and (not util.addonSettings.playlistVisitMedia or play):
            target_mli = mli
            if not target_mli and not shuffle and self.playlistListControl.size():
                target_mli = self.playlistListControl.getListItem(0)
            self._refreshItemProgress(target_mli)
            if resume is None and target_mli and target_mli.dataSource and bool(target_mli.dataSource.viewOffset.asInt()):
                if not util.getSetting('assume_resume'):
                    return self.plItemPlaybackMenu(select_choice='resume', mli=target_mli, no_item=no_item)
                resume = True

        try:
            self.isPlaying = True
            self.tasks.cancel()
            player.PLAYER.stop()  # Necessary because if audio is already playing, it will close the window when that is stopped
            if self.playlist.playlistType == 'audio':
                if self.playlist.leafCount.asInt() <= util.addonSettings.playlistMaxSize:
                    self.playlist.setShuffle(shuffle)
                    self.playlist.setCurrent(mli and mli.pos() or 0)
                    self.showAudioPlayer(track=mli and mli.dataSource or self.playlist.current(), playlist=self.playlist)
                else:
                    args = {'sourceType': '8', 'shuffle': shuffle}
                    if mli:
                        args['key'] = mli.dataSource.key
                    pq = plexnet.playqueue.createPlayQueueForItem(self.playlist, options=args)
                    opener.open(pq)
            elif self.playlist.playlistType == 'video':
                if not util.addonSettings.playlistVisitMedia or play:
                    if self.playlist.leafCount.asInt() <= util.addonSettings.playlistMaxSize:
                        self.playlist.setShuffle(shuffle)
                        self.playlist.setCurrent(mli and mli.pos() or 0)
                        videoplayer.play(play_queue=self.playlist, resume=resume)
                    else:
                        args = {'shuffle': shuffle}
                        if mli:
                            args['key'] = mli.dataSource.key
                        pq = plexnet.playqueue.createPlayQueueForItem(self.playlist, options=args)
                        opener.open(pq, resume=resume)
                else:
                    if not mli:
                        firstItem = 0
                        if shuffle:
                            import random
                            firstItem = random.randint(0, self.playlistListControl.size()-1)
                        mli = self.playlistListControl.getListItem(firstItem)
                    self.openItem(mli.dataSource)

        finally:
            self.isPlaying = False
            progress = dict(self.video_progress)
            self.video_progress = {}
            self.restartFill(progress)

    def restartFill(self, progress=None):
        threading.Thread(target=self._restartFill, args=(progress,)).start()

    def _restartFill(self, progress=None):
        progress = progress or {}
        util.DEBUG_LOG('Checking if playlist list is full...')
        for idx, mli in enumerate(self.playlistListControl):
            if self.isPlaying or not self.isOpen or util.MONITOR.abortRequested():
                break

            if not mli.dataSource:
                if self.playlist[idx]:
                    self.updateListItem(idx, self.playlist[idx])
                else:
                    break
            # Update the progress for videos
            elif mli.dataSource.type in ('episode', 'movie', 'clip') and str(mli.dataSource.ratingKey) in progress:
                mli.dataSource.clearCache()
                mli.dataSource.reload(skip_cache=True)
                self.updateListItem(idx, mli.dataSource)
        else:
            util.DEBUG_LOG('Playlist list is full - nothing to do')
            return

        util.DEBUG_LOG('Playlist list is not full - finishing')
        total = self.playlist.leafCount.asInt()
        for start in range(idx, total, PLAYLIST_PAGE_SIZE):
            if util.MONITOR.abortRequested():
                break
            self.tasks.add(ChunkRequestTask().setup(start, PLAYLIST_PAGE_SIZE))

        backgroundthread.BGThreader.addTasksToFront(self.tasks)

    def optionsButtonClicked(self):
        options = []
        if xbmc.getCondVisibility('Player.HasAudio + MusicPlayer.HasNext'):
            options.append({'key': 'play_next', 'display': T(32325, 'Play Next')})

        if not options:
            return

        if self.sidebarList is not None:
            choice = dropdown.showDetailMenu(options, non_playback=False)
        else:
            choice = dropdown.showDropdown(options, (440, 1020), close_direction='down', pos_is_bottom=True,
                                           close_on_playback_ended=True)
        if not choice:
            return

        if choice['key'] == 'play_next':
            xbmc.executebuiltin('PlayerControl(Next)')

    def setProperties(self):
        if self.hasPanel():
            # the Modern (2027) theme's colour panel alone, no hero art: the composite is the cover
            self.updatePanelFrom(self.playlist)
            self.windowSetBackground('')
        else:
            self.setProperty(
                'background',
                util.backgroundFromArt(self.playlist.composite, width=self.width, height=self.height)
            )
        fallback = self.thumbFallback()
        self.setProperty('playlist.thumb.fallback', fallback)
        # an empty playlist has no composite: the stand-in by its own path, or the cover stays blank
        if self.playlist.composite:
            thumb = self.playlist.composite.asTranscodedImageURL(*self.ALBUM_THUMB_DIM)
        else:
            thumb = util.standInThumb(fallback)
        self.setProperty('playlist.thumb', thumb)
        self.setProperty('playlist.title', self.playlist.title)
        self.setProperty('playlist.duration', util.durationToText(self.playlist.duration.asInt()))
        # cleared: a reused window id can carry another playlist's; noteArtShape() sets it as the rows fill
        self.setProperty('playlist.mixed', '')
        self.setProperty('playlist.meta', T(35159, 'Smart playlist') if self.playlist.smart.asBool() else '')
        self.setSummary(self.playlist.get('summary'))

    def thumbFallback(self, name=None):
        """A stand-in image's skin path: by the art's shape (music, movie, movie16x9), else by the playlist's type."""
        if name is None:
            name = 'music' if self.playlist.playlistType == 'audio' else 'movie16x9'
        return 'script.plex/thumb_fallbacks/{0}.png'.format(name)

    def updateListItem(self, idx, pi, mli=None):
        mli = mli or self.playlistListControl.getListItem(idx)
        mli.setLabel(pi.title)
        mli.setProperty('track.ID', pi.ratingKey)
        mli.setProperty('track.number', str(idx + 1))
        mli.dataSource = pi
        mli.setProperty('thumb.fallback', self.thumbFallback({'track': 'music', 'movie': 'movie'}.get(pi.type,
                                                                                                     'movie16x9')))

        if pi.type == 'track':
            self.createTrackListItem(mli, pi)
        elif pi.type == 'episode':
            self.createEpisodeListItem(mli, pi)
        elif pi.type in ('movie', 'clip'):
            self.createMovieListItem(mli, pi)

        if pi.type in ('episode', 'movie', 'clip'):
            mli.setProperty('progress', util.getProgressImage(mli.dataSource))
            self.noteArtShape(poster=pi.type == 'movie')

        return mli

    def noteArtShape(self, poster):
        """Sets playlist.mixed once the rows have shown both a film's poster and 16:9 art: the Modern (2027) theme then moves
        the poster rows' text to the 16:9 rows' column, so the list's text lines up."""
        if poster:
            if self.seenPoster:
                return
            self.seenPoster = True
        else:
            if self.seenWide:
                return
            self.seenWide = True
        if self.seenPoster and self.seenWide:
            self.setProperty('playlist.mixed', '1')

    def createTrackListItem(self, mli, track):
        mli.setLabel2(u'{0} / {1}'.format(track.grandparentTitle, track.parentTitle))
        mli.setThumbnailImage(track.defaultThumb.asTranscodedImageURL(*self.LI_SQUARE_THUMB_DIM))
        mli.setProperty('track.duration', util.simplifiedTimeDisplay(track.duration.asInt()))

    def createEpisodeListItem(self, mli, episode):
        label2 = u'{0} \u2022 {1}'.format(
            episode.grandparentTitle, u'{0} \u2022 {1}'.format(T(32310, 'S').format(episode.parentIndex),
                                                               T(32311, 'E').format(episode.index))
        )
        mli.setLabel2(label2)
        # an episode the spoiler settings cover: its title hidden and its still blurred, as on the Episodes screen;
        # redone if its show's genres had to be fetched (_episodeSpoilerKnown())
        covered = ((self.noTitles or self.noImages)
                   and self.spoilerCovered(episode, on_known=lambda ep, mli=mli: self._episodeSpoilerKnown(mli, ep)))
        if covered and self.noTitles:
            mli.setLabel(T(33008, '[Spoilers removed]'))
        blur = util.addonSettings.episodeNoSpoilerBlur if (covered and self.noImages) else 0

        def _apply_blurred(path, mli=mli, episode=episode):
            if self.spoilerScreenOpen() and mli.dataSource is episode and self.noImages and self.spoilerCovered(episode):
                mli.setThumbnailImage(path)

        mli.setThumbnailImage(
            self.episodeThumbURL(episode, *self.LI_AR16X9_THUMB_DIM, blur=blur,
                                 on_blurred=_apply_blurred if blur else None)
        )
        mli.setProperty('track.duration', util.durationToShortText(episode.duration.asInt()))
        mli.setProperty('video', '1')
        mli.setProperty('watched', episode.isPlayed and '1' or '')
        mli.setProperty('unwatched', episode.isFullyWatched and '' or '1')

    def _episodeSpoilerKnown(self, mli, episode):
        """episode's show genres are in (spoilerCovered()): its row again, if it still holds it."""
        if mli.dataSource is episode:
            mli.setLabel(episode.title)
            self.createEpisodeListItem(mli, episode)

    def createMovieListItem(self, mli, movie):
        mli.setLabel(movie.defaultTitle)
        mli.setLabel2(movie.year)
        mli.setThumbnailImage(movie.art.asTranscodedImageURL(*self.LI_AR16X9_THUMB_DIM))
        if movie.type == 'movie':
            mli.setProperty('poster', movie.thumb.asTranscodedImageURL(*self.LI_POSTER_THUMB_DIM))
        mli.setProperty('track.duration', util.durationToShortText(movie.duration.asInt()))
        mli.setProperty('video', '1')
        mli.setProperty('watched', movie.isPlayed and '1' or '')
        mli.setProperty('unwatched', movie.isWatched and '' or '1')


    def onPlaylistFilled(self, *args, **kwargs):
        start = kwargs.get("start", None)
        item_count = kwargs.get("item_count", None)
        uc = self.playlist.userCurrent()
        item_pos = self.playlist.getPosFromItem(uc)

        if item_pos > -1 and start is not None and item_count is not None and start <= item_pos < start + item_count:
            util.DEBUG_LOG("Playlist: Relevant task finished, selecting "
                           "user-relevant current item: {} (pos: {}, range: {}-{})", uc, item_pos, start, start + item_count)
            self.playlist.setCurrent(item_pos)
            success = self.playlistListControl.setSelectedItemByDataSource(self.playlist.current())
            if not success:
                util.LOG("Playlist: Couldn't find item in playlist (current: {}, user-current: {})",
                         self.playlist.current(), self.playlist.userCurrent())


    @busy.dialog()
    def fillPlaylist(self):
        # Fetch only the first page and read the real total from the response container. Previously
        # len(self.playlist.items()) downloaded and parsed the whole playlist just to learn its length.
        pageSize = min(util.addonSettings.playlistMaxSize, PLAYLIST_PAGE_SIZE)
        firstPage = self.playlist.extend(0, pageSize)

        total = firstPage[0].container.totalSize.asInt() if firstPage else 0
        if not total:
            # The server did not report totalSize, so fall back to leafCount
            total = self.playlist.leafCount.asInt()
        total = max(total, len(firstPage))

        if len(firstPage) < total <= util.addonSettings.playlistMaxSize:
            # Playlists up to playlistMaxSize play from memory, so when that is larger than one page the whole
            # playlist must be loaded up front, exactly as before
            self.playlist._itemsLoaded = False
            self.playlist.items()
            self.playlist._items[:len(firstPage)] = firstPage

        # leafCount can be clamped (Home/PlaylistsHub) or stale (smart playlists), so make it match reality
        self.playlist.set('leafCount', total)
        # extend() sizes _items from the old leafCount, so trim or pad it to the real total
        if len(self.playlist._items) != total:
            self.playlist._items = (self.playlist._items + [None] * total)[:total]
        if total <= len(firstPage):
            # The whole playlist is already loaded, so stop items() downloading it again
            self.playlist._itemsLoaded = True

        # here, not in setProperties(): total is the real count, not the clamped leafCount
        self.setProperty('playlist.subtitle', util.playlistSubtitle(self.playlist.playlistType, total,
                                                                    self.playlist.duration.asInt()))

        endoffirst = min(pageSize, total)
        items = [self.updateListItem(i, pi, kodigui.ManagedListItem()) for i, pi in enumerate(firstPage)]

        items += [kodigui.ManagedListItem() for i in range(total - endoffirst)]

        self.playlistListControl.reset()
        self.playlistListControl.addItems(items)

        if total <= min(util.addonSettings.playlistMaxSize, PLAYLIST_PAGE_SIZE):
            self.trigger('playlist.filled', start=0, item_count=total)
            return

        batchSize = min(util.addonSettings.playlistMaxSize, PLAYLIST_PAGE_SIZE)
        self.trigger('playlist.filled', start=0, item_count=batchSize)

        for start in range(endoffirst, total, batchSize):
            if util.MONITOR.abortRequested():
                break
            self.tasks.add(ChunkRequestTask().setup(start, batchSize))

        backgroundthread.BGThreader.addTasksToFront(self.tasks)

    def chunkCallback(self, items, start):
        for i, pi in enumerate(items):
            if self.isPlaying or not self.isOpen or util.MONITOR.abortRequested():
                break

            idx = start + i
            self.updateListItem(idx, pi)

        self.trigger('playlist.filled', start=start, item_count=len(items))
