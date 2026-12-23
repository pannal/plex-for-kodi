# -*- coding: utf-8 -*-
"""
The Modern (2027) theme's video player OSD (Plex Uno's), on PM4K's seek dialog: the music player's seek bar under a two-line
title, Settings, Subtitles and VS10 on pills, and below the timeline the chapters and the play queue as card rows,
shown while focused. Repeat and Shuffle are rows in Settings. Holding left/right (or FF/RW) scans the timeline, and the
preview thumbnails come from the whole index file (previews.py). Seeking is PM4K's own: playback carries on while the
seek point moves, and only a scan pauses it.

Modern2027SeekDialog is PM4K's SeekDialog with Plex Uno's versions of the methods its OSD changed; the player opens it under
the Modern (2027) theme only (player.SeekPlayerHandler), so PM4K's own themes keep PM4K's OSD.
"""
from __future__ import absolute_import

import threading
import time
import weakref

from kodi_six import xbmc
from kodi_six import xbmcgui
from plexnet import plexapp

import lib.cache  # noqa: F401 (Plex Uno's methods as they are)
from lib import util
from lib.kodijsonrpc import builtin
from lib.util import T
from . import kodigui
from . import playersettings
from . import previews
from . import seek_scan
from .mixins.spoilers import SpoilersMixin
from .mixins.subtitledl import PlexSubtitleDownloadMixin
from .seekdialog import (SeekDialog, KEY_MOVE_SET, MARKER_CHAPTER_OVERLAP_THRES)


class Modern2027SeekDialog(SeekDialog, SpoilersMixin):
    # the Settings dialog's rows for this OSD (playersettings.VideoSettingsDialog.modern2027Osd)
    MODERN2027_OSD = True
    # spoilers hide the previews and the chapter names (spoilerHiding(), from setup())
    hidePreviews = False
    hideTitles = False
    # the Modern (2027) theme's script-plex-seek_dialog.xml.tpl
    SELECTION_INDICATOR = 202  # the seek marker
    BIF_WIDTH = 304  # the preview thumbnail's frame (the template's group 300): the card rows' 300 art, 2 each side
    # The inline bottom bar's seekbar defaults to x=250..1654 (1404px with all 6 corner buttons visible,
    # 32px 4K / 16 XML outer margins) and expands dynamically via updateInlineLayout() up to 1584px as
    # optional corner buttons hide.
    SEEK_IMAGE_WIDTH = 1404
    # the played and buffer fills' rounded end caps, 4 wide (the template's SEEKBAR)
    POSITION_CAP_ID = 208
    SEEKBAR_TRACK_ID = 209
    CACHE_CAP_ID = 210
    ELAPSED_GROUP_ID = 211
    REMAINING_GROUP_ID = 212
    SEEKBAR_GROUP_ID = 213
    SEEKBAR_GLOW_ID = 214
    GLOW_PADDING = 8
    TIMELINE_GROUP_ID = 101
    BAR_CAP = 4
    EDGE_MARGIN = 16
    BUTTON_WIDTH = 42
    BUTTON_GAP = 3
    CLUSTER_TIME_GAP = 12
    ELAPSED_WIDTH = 76
    REMAINING_WIDTH = 92
    ELAPSED_WIDTH_LONG = 116
    REMAINING_WIDTH_LONG = 128
    LONG_TIME_THRESHOLD_MS = 3600000
    TIME_BAR_GAP = 14
    SCREEN_WIDTH = 1920
    # the size of the file chapters' pictures from the server (300x168 cards in the template's chapter row)
    CHAPTER_THUMB_DIM = util.scaleResolution(300, 168)
    # the card rows' 180ms slide/fade (includes/osd_card_row.xml.tpl), plus a margin
    ROW_FADE_OUT = 0.3

    # the play queue's card row, below the chapters' (includes/osd_card_row.xml.tpl)
    QUEUE_LIST_ID = 511
    ROW_LIST_IDS = (SeekDialog.BIG_SEEK_LIST_ID, QUEUE_LIST_ID)

    # the six inline bar icon buttons (transport + utilities)
    OSD_BAR_BUTTON_IDS = (
        SeekDialog.PREV_BUTTON_ID,
        SeekDialog.PLAY_PAUSE_BUTTON_ID,
        SeekDialog.NEXT_BUTTON_ID,
        SeekDialog.VS10_BUTTON_ID,
        SeekDialog.SUBTITLE_BUTTON_ID,
        SeekDialog.SETTINGS_BUTTON_ID,
    )

    # the top of the OSD: up from the inline bar (when no skip pill is visible) or skip pill closes it
    OSD_TOP_IDS = OSD_BAR_BUTTON_IDS + (SeekDialog.MAIN_BUTTON_ID, SeekDialog.SKIP_MARKER_BUTTON_ID)

    BAR_X = 250
    # the bar's mouse area matching the inline bar's 992-1034 height (42px centred on the 1009-1017 seekbar)
    BAR_Y = 992
    BAR_RIGHT = 1654
    BAR_BOTTOM = 1034

    # With hold to scan on (holdSafeSeekAt()): the least a seek's first step waits to be applied, auto-seek on, and the
    # least auto-seek delay - 0 would apply every press at once, a held key's press and first repeat among them.
    FIRST_SEEK_STEP_DELAY = 1.0
    MIN_AUTO_SEEK_DELAY = 0.5
    # Hold left/right to scan (startScan()): how often a scan moves the seek point; and, while its thumbnails come
    # from the server (previewImage()), one per SCAN_BIF_STEP of video, changed at most every SCAN_BIF_INTERVAL - each
    # new one's a fetch. Local ones change on every move.
    SCAN_TICK = 0.1
    SCAN_BIF_STEP = 2000
    SCAN_BIF_INTERVAL = 0.4
    # Throttle preview thumbnail updates while scrubbing so held keys neither stall input with
    # synchronous disk extraction nor queue a decode/HTTP backlog in Kodi.
    PREVIEW_LOCAL_INTERVAL = 0.1
    PREVIEW_REMOTE_INTERVAL = 0.35
    # Throttle same-action held repeats while keeping deliberate taps responsive:
    # - SEEK_STEP_INTERVAL (from step start): caps repeat rate (~6-8 steps/s) while allowing
    #   deliberate taps >= 120ms apart even when GUI work takes 40-80ms.
    # - SEEK_BACKLOG_GAP (from step end): absorbs stale repeats queued in Kodi's callback FIFO
    #   while a slow frame rendered, which drain back-to-back (<1ms apart) on release.
    SEEK_STEP_INTERVAL = 0.12
    SEEK_BACKLOG_GAP = 0.03
    SCAN_KEYS = {
        xbmcgui.ACTION_MOVE_RIGHT: seek_scan.FORWARD,
        xbmcgui.ACTION_STEP_FORWARD: seek_scan.FORWARD,
        xbmcgui.ACTION_MOVE_LEFT: seek_scan.BACK,
        xbmcgui.ACTION_STEP_BACK: seek_scan.BACK,
    }
    # a remote's FF/RW start a scan, or step its speed, in place of Kodi's own fast-forward (scanAction())
    SCAN_MEDIA_KEYS = {
        xbmcgui.ACTION_PLAYER_FORWARD: seek_scan.FORWARD,
        xbmcgui.ACTION_PLAYER_REWIND: seek_scan.BACK,
    }
    _resetMarkersOnExit = True
    _restartMarkerTimerOnOSD = True
    _lastSeekStepStartAt = None
    _lastSeekStepEndAt = None
    _lastSeekStepAction = None

    def __init__(self, *args, **kwargs):
        super(SeekDialog, self).__init__(*args, **kwargs)
        PlexSubtitleDownloadMixin.__init__(self, *args, **kwargs)
        SpoilersMixin.__init__(self, *args, **kwargs)

        # fixme: heyo, there's a lot of disorder in here.
        self.handler = kwargs.get('handler')
        self.initialVideoSettings = {}
        self.initialAudioStream = None
        self.initialSubtitleStream = None
        self.bifURL = None
        self.baseURL = None
        self.hasBif = bool(self.bifURL)
        self.baseOffset = 0
        self._duration = 0
        self.offset = 0
        self.playbackTime = 0
        self.selectedOffset = 0
        self.bigSeekChanged = False  # attention, with chapters this can become an integer for the True state
        self._rowPos = {}  # card row list id -> the position syncRows() last selected
        self._rowLeftAt = {}  # card row list id -> when focus last left it (syncRows() waits out its fade)
        self._queueRowStale = True  # the play queue row needs (re)building - refreshQueueRow()
        self._queuePlayingPos = 0  # the play queue row's position of the playing item
        self._rowHint = None  # the rows.hint text last set (updateRowHint())
        self._barCaps = {}  # SEEKBAR fill -> its rounded end cap (setBarPercent())
        self._playPauseInputAt = None  # when play/pause was last pressed (onPlayBackResumed() closes the OSD on it)
        self._focusArrived = None  # the control onFocus() last moved to via user nav, until the next action (onAction())
        self._programmaticFocusID = None  # control focused by code so onFocus() does not treat it as user arrival
        self._handledClickAt = None  # onAction drops the OK already handled by onClick
        # Playback paused for a scan (startScan()): None, or 'seeking' (scanning), 'trickplay' (as 'seeking',
        # but Kodi's FF/RW speed being undone first - its resume to 1x isn't one, endTrickPlay()), 'applying' (the
        # seek's been made; the handler resumes once it lands) or 'resuming' (abandoned, play sent) - with when it got
        # there
        self._seekPaused = None
        self._seekPausedAt = 0
        # Hold left/right to scan (video_hold_to_scan, docs/hold-to-fast-forward.md): the hold detector (also telling
        # a scan's taps from a held key's repeats), and the scan while one runs (startScan()), which its thread moves on
        # (_scanLoop()) until it's applied or cancelled
        self._holdDetector = seek_scan.HoldDetector()
        self._scan = None
        self._scanLock = threading.Lock()
        self._bifUrl = ''
        self._bifUpdatedAt = 0
        self._previewLock = threading.Lock()
        self._previewCondition = threading.Condition(self._previewLock)
        self._previewPending = None
        self._previewGeneration = 0
        self._previewThread = None
        self._markerX = None
        self._bifX = None
        self._seekTimeProps = {}
        self._lastSeekStepStartAt = None
        self._lastSeekStepEndAt = None
        self._lastSeekStepAction = None
        # this item's preview index download has been started (startPreviews(); previews.store has it)
        self._previewsStarted = False
        # spoilers, for the item playing (spoilerHiding()): no moving preview and a placeholder on every chapter card;
        # the episode's title, and file chapters' names as "Chapter N"
        self.hidePreviews = False
        self.hideTitles = False
        self.title = ''
        self.title2 = ''
        self.fromSeek = 0
        self.initialized = False
        self.timeout = None
        self.autoSeekTimeout = None
        self.hasDialog = False
        self.lastFocusID = None
        self.previousFocusID = None
        self._seekReturnFocusID = None
        self.showChapters = False
        self._seeking = False
        self._applyingSeek = False
        self._seekingWithoutOSD = False
        self._delayedSeekThread = None
        self._delayedSeekTimeout = 0
        self._osdHideAnimationTimeout = 0
        self._hideDelay = util.addonSettings.osdHideDelay if util.SKIN_PLEXTUARY else 4
        self._autoSeekDelay = util.addonSettings.autoSeek and util.addonSettings.autoSeekDelay or 0
        self._atSkipStep = -1
        self._lastSkipDirection = None
        self._forcedLastSkipAmount = None
        self._navigatedViaMarkerOrChapter = False
        self.lastTimelineResponse = None
        self._terminated = False
        self._ignoreInput = False
        self._ignoreTick = False
        self._abortBufferWait = False
        self._playerDebugActive = False
        self._playerNativePPIActive = False
        self.no_spoilers = util.getSetting('no_episode_spoilers4')
        self.no_time_no_osd_spoilers = util.getSetting('no_osd_time_spoilers')
        self.clientLikePlex = util.getSetting('player_official')
        self.fastPauseResume = self.clientLikePlex and util.getUserSetting('fast_pause_resume', []) or []

        self.waitingForBuffer = False
        self.lastSubtitleNavAction = "forward"
        self._vs10Shown = False  # the VS10 button's in the row, right of Subtitles (onFirstInit())
        self.ldTimer = True #util.advancedSettings.lowDriftTimer
        self.timeKeeper = None
        self.timeKeeperTime = None
        self.idleTime = None
        self.stopPlaybackOnIdle = util.getSetting('player_stop_on_idle')
        self.resumeSeekBehind = util.getSetting('resume_seek_behind')
        self.resumeSeekBehindPause = util.getSetting('resume_seek_behind_pause')
        self.resumeSeekBehindAfter = util.getSetting('resume_seek_behind_after') / 1000.0
        self.resumeSeekBehindOnlyDP = util.getSetting('resume_seek_behind_onlydp')
        self.useAlternateSeek = util.getSetting('use_alternate_seek2')
        self.holdToScan = util.getSetting('video_hold_to_scan')
        self.pausedAt = None
        self.isDirectPlay = True
        self.isTranscoded = False

        # optimize
        self._enableMarkerSkip = plexapp.ACCOUNT.hasPlexPass()
        self.markers = None
        self.chapters = None
        self._introSkipShownStarted = None
        self._creditsSkipShownStarted = None
        self._currentMarker = None
        self.skipSteps = self.SKIP_STEPS
        self.useAutoSeek = util.addonSettings.autoSeek
        self.useDynamicStepsForTimeline = util.addonSettings.dynamicTimelineSeek

        # this is duplicated in onFirstInit; we need to do this to get the early player skip right, as we might be
        # an initialized instance already, but not yet a window, but the player needs to access these values
        button_settings = util.getUserSetting('player_show_buttons',
                                              ['subtitle_downloads', 'skip_intro', 'skip_credits'])
        self.showSkipIntro = 'skip_intro' in button_settings
        self.showSkipCredits = 'skip_credits' in button_settings
        self.bingeMode = False
        self.autoSkipIntro = False
        self.autoSkipCredits = False
        self.showIntroSkipEarly = False
        self.skipPostPlay = False
        self.videoPausedForAudioStreamChange = False

        self.skipIntroButtonTimeout = util.addonSettings.skipIntroButtonTimeout
        self.skipCreditsButtonTimeout = util.addonSettings.skipCreditsButtonTimeout
        self.showItemEndsInfo = util.addonSettings.showMediaEndsInfo
        self.showItemEndsLabel = util.addonSettings.showMediaEndsLabel

        # Kept so doClose() can disconnect from the same server: the server outlives this dialog,
        # and without that every closed seek dialog stayed alive and kept answering its signals,
        # each one stopping playback again on a later stream's termination.
        self._timelineServer = self.player.video.server
        self._timelineServer.on("np:timelineResponse", self.timelineResponseCallback)
        self._timelineServer.on("np:streamTerminated", self.streamTerminatedCallback)

        if util.kodiSkipSteps and util.addonSettings.kodiSkipStepping and not self.handler.useAlternateSeek:
            self.skipSteps = {"negative": [], "positive": []}
            for step in util.kodiSkipSteps:
                key = "negative" if step < 0 else "positive"
                self.skipSteps[key].append(step * 1000)

            self.skipSteps["negative"].reverse()

        try:
            seconds = int(xbmc.getInfoLabel("Skin.String(SkinHelper.AutoCloseVideoOSD)"))
            if seconds > 0:
                self._hideDelay = seconds
        except ValueError:
            pass

    def setSeekPaused(self, state):
        self._seekPaused = state
        self._seekPausedAt = time.time()

    def resetSeeking(self):
        self._endScan()
        if self._seekPaused in ('seeking', 'trickplay'):
            # the seek was abandoned (doSeek() moves it on first): play on from where it was - now, or once the
            # pause has happened if it hasn't yet (onPlayBackPaused())
            self.setSeekPaused('resuming')
            if self.player.playState == self.player.STATE_PAUSED:
                self.player.control('play')

        self._seeking = False
        self._seekingWithoutOSD = False
        self._delayedSeekTimeout = None
        self._applyingSeek = False
        self.bigSeekChanged = False
        self.selectedOffset = None
        self._navigatedViaMarkerOrChapter = False
        self._clearPreview(force=True)
        self._markerX = None
        self._bifX = None
        self._seekTimeProps.clear()
        self._clearSeekThrottle()
        self.setProperty('button.seek', '')
        self.setProperty('marker.countdown', '')
        self.resetAutoSeekTimer(None)
        self.resetSkipSteps()

    def _onFirstInit(self):
        util.DEBUG_LOG("SeekDialog: onFirstInit")
        self.resetTimeout()
        self.setProperty('skipMarkerName', T(32495, 'Skip intro'))

        # Re-syncs a card row once it has faded out after focus leaves it (onFocus()), rather than leaving that to
        # the next once-a-second tick. Weakly held, so a pending timer can't keep a closed dialog alive.
        selfRef = weakref.ref(self)

        def syncRowsLater():
            dialog = selfRef()
            if dialog:
                dialog.syncRows()

        self._rowSyncTimer = kodigui.PropertyTimer(self, self.ROW_FADE_OUT, 'rows.syncing', '',
                                                   init_value=False, callback=syncRowsLater)
        self.setProperty('queue.label', T(35079, 'Play queue'))

        if self.handler.playlist:
            self.handler.playlist.on('change', self.updateProperties)
            self.handler.playlist.on('current.changed', self.updateProperties)

        self.seekbarControl = self.getControl(self.SEEK_IMAGE_ID)
        self.positionControl = self.getControl(self.POSITION_IMAGE_ID)
        self.cacheControl = self.getControl(self.CACHE_IMAGE_ID)
        # last width (px along the bar) set on the played fills / scrubber / buffer, so unchanged
        # values cost no GUI call (setBarPercent())
        self._barWidths = {}
        self._barCaps = {self.positionControl: self.getControl(self.POSITION_CAP_ID),
                         self.cacheControl: self.getControl(self.CACHE_CAP_ID)}
        self.bifImageControl = self.getControl(self.BIF_IMAGE_ID)
        self.selectionIndicator = self.getControl(self.SELECTION_INDICATOR)
        # updateProgress() moves the seek marker and the thumbnail along the bar, keeping the template's y
        self._markerY = self.selectionIndicator.getY()
        self._bifY = self.bifImageControl.getY()
        elapsed_ctrl = self.getControl(self.ELAPSED_GROUP_ID)
        remaining_ctrl = self.getControl(self.REMAINING_GROUP_ID)
        seekbar_grp = self.getControl(self.SEEKBAR_GROUP_ID)
        timeline_grp = self.getControl(self.TIMELINE_GROUP_ID)
        try:
            glow = self.getControl(self.SEEKBAR_GLOW_ID)
        except RuntimeError:
            # Older custom layouts have the timeline but no glow image.
            glow = None
        self._layoutControls = {
            'elapsed': (elapsed_ctrl, elapsed_ctrl.getY()),
            'remaining': (remaining_ctrl, remaining_ctrl.getY()),
            'seekbar': (seekbar_grp, seekbar_grp.getY()),
            'track': self.getControl(self.SEEKBAR_TRACK_ID),
            'glow': glow,
            'timeline_group': (timeline_grp, timeline_grp.getY()),
            'timeline_btn': self.getControl(self.MAIN_BUTTON_ID),
        }
        self._lastInlineLayout = None
        self.bigSeekControl = kodigui.ManagedControlList(self, self.BIG_SEEK_LIST_ID, 12)
        self.queueControl = kodigui.ManagedControlList(self, self.QUEUE_LIST_ID, 12)
        self.initialized = True

        button_defaults = ['subtitle_downloads', 'skip_intro', 'skip_credits'] + \
            (['video_show_vs10'] if util.CE_VS10 else [])
        button_settings = util.getUserSetting('player_show_buttons', button_defaults)
        self.holdToScan = util.getSetting('video_hold_to_scan')
        showQuickSubs = 'subtitle_downloads' in button_settings
        self.showSkipIntro = 'skip_intro' in button_settings
        self.showSkipCredits = 'skip_credits' in button_settings
        self.setBoolProperty('nav.quick_subtitles', showQuickSubs)
        # VS10 mode switcher: show on CoreELEC Amlogic builds (U3k, avdvplus, p3i, CPM) if not hidden by user
        showVS10 = 'video_show_vs10' in button_settings
        self._vs10Shown = bool(util.CE_VS10 and showVS10)
        self.setBoolProperty('nav.vs10', self._vs10Shown)

        self.updateProperties()
        self.updateChapters()
        self.videoSettingsHaveChanged()
        self.update()

        self.setBoolProperty("initialized", True)

    def _clearSeekThrottle(self):
        self._lastSeekStepStartAt = None
        self._lastSeekStepEndAt = None
        self._lastSeekStepAction = None

    def _recordSeekStep(self, actionID, startedAt):
        self._lastSeekStepAction = actionID
        self._lastSeekStepStartAt = startedAt
        self._lastSeekStepEndAt = time.monotonic()

    def _extendPendingAutoSeek(self):
        if not getattr(self, '_seeking', False):
            return
        delayed = getattr(self, '_delayedSeekTimeout', None)
        if delayed:
            if getattr(self, 'holdToScan', False):
                self._delayedSeekTimeout = self.holdSafeSeekAt(delayed)
            elif getattr(self, '_autoSeekDelay', 0) > 0:
                self._delayedSeekTimeout = max(delayed, time.time() + self._autoSeekDelay)
        autoTimeout = getattr(self, 'autoSeekTimeout', None)
        if autoTimeout:
            if getattr(self, 'holdToScan', False):
                self.autoSeekTimeout = self.holdSafeSeekAt(autoTimeout)
            elif getattr(self, '_autoSeekDelay', 0) > 0:
                self.autoSeekTimeout = max(autoTimeout, time.time() + self._autoSeekDelay)

    def onAction(self, action):
        getId = getattr(action, 'getId', None)
        actionID = getId() if getId is not None else action
        nowMono = time.monotonic()
        lastStart = self._lastSeekStepStartAt
        lastEnd = self._lastSeekStepEndAt
        lastAction = self._lastSeekStepAction
        if (
            actionID in self.SCAN_KEYS
            and lastStart is not None
            and lastEnd is not None
            and actionID == lastAction
            and not self._ignoreInput
            and not getattr(self, '_scan', None)
            and not (getattr(self, 'holdToScan', False) and self.canScan())
        ):
            if (
                nowMono - lastStart < self.SEEK_STEP_INTERVAL
                or nowMono - lastEnd < self.SEEK_BACKLOG_GAP
            ):
                self.resetTimeout()
                self.idleTime = None
                self._extendPendingAutoSeek()
                return
        elif actionID != lastAction:
            self._clearSeekThrottle()

        if kodigui.forwardSelectDialogAction(action):
            return

        try:
            self.resetTimeout()

            controlID = self.getFocusId()
            # Kodi's moved focus for this action before it gets here: whether it just did, onto this control
            justArrived = self._focusArrived == controlID
            self._focusArrived = None
            self._programmaticFocusID = None
            self.idleTime = None
            # user input means someone's actually watching
            util.MONITOR.tv_standby = False

            # Kodi sends onClick before onAction for the same OK. Applying a seek or closing a menu can
            # move focus to Skip. Consume the paired OK so it can't also skip an intro or end the episode.
            handledAt = self._handledClickAt if action == xbmcgui.ACTION_SELECT_ITEM else None
            self._handledClickAt = None
            if handledAt is not None and time.monotonic() - handledAt < 1:
                return

            cancelActions = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP)


            if not self._ignoreInput:
                if controlID in self.ROW_LIST_IDS and action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                    self.hideOSD()
                    return
                # XML moves focus before onAction. Crossing the timeline must never seed a hold or seek.
                if (
                    controlID == self.MAIN_BUTTON_ID
                    and action.getId() in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT)
                    and not self.getProperty('timeline.active')
                ):
                    self.setProperty('mouse.mode', '')
                    self._holdDetector.reset()
                    return
                if self.scanAction(action, controlID):
                    return

                if action.getId() in KEY_MOVE_SET:
                    self.setProperty('mouse.mode', '')
                    if not controlID:
                        self._focusProgrammatic(self.PLAY_PAUSE_BUTTON_ID)
                        return
                elif action == xbmcgui.ACTION_MOUSE_MOVE:
                    self.setProperty('mouse.mode', '1')

                if controlID in (self.MAIN_BUTTON_ID, self.NO_OSD_BUTTON_ID):
                    if action == xbmcgui.ACTION_MOUSE_LEFT_CLICK:
                        if self.getProperty('mouse.mode') != '1':
                            self.setProperty('mouse.mode', '1')

                        self.seekMouse(action, without_osd=controlID == self.NO_OSD_BUTTON_ID)
                        return
                    elif action == xbmcgui.ACTION_MOUSE_MOVE:
                        self.seekMouse(action, without_osd=controlID == self.NO_OSD_BUTTON_ID, preview=True)
                        return

                if action in (xbmcgui.ACTION_PAUSE, xbmcgui.ACTION_PLAYER_PLAY, xbmcgui.ACTION_PLAYER_PLAYPAUSE):
                    self._playPauseInputAt = time.time()

                if action == xbmcgui.ACTION_CONTEXT_MENU or (self.getProperty('show.PPI') and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT)):
                    if self.getProperty('show.PPI') and not self._playerDebugActive and not self._playerNativePPIActive:
                        if action == xbmcgui.ACTION_MOVE_LEFT:
                            self.showPPIDialog(real_ppi=True, debug=True)
                        else:
                            self.showPPIDialog(real_ppi=True)
                        return
                if self._playerNativePPIActive and action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
                    self._playerNativePPIActive = False

                # Up off the top of the OSD closes it: from the buttons when there's no skip button above them
                # (focus stays put), or from the skip button. Not the up that's just brought focus here.
                if action == xbmcgui.ACTION_MOVE_UP and not justArrived and controlID in self.OSD_TOP_IDS                         and self.osdVisible():
                    self.hideOSD()
                    return

                passThroughMain = False
                if controlID == self.SKIP_MARKER_BUTTON_ID:
                    if action == xbmcgui.ACTION_SELECT_ITEM:
                        return self._selectCurrentMarker()
                    elif action == xbmcgui.ACTION_MOVE_DOWN:
                        # Only reached with the OSD hidden: with it shown, the template's ondown has already moved
                        # focus to the buttons. Opens the OSD and leaves the button as it was - it comes back on
                        # its own when the OSD closes (hideOSD() refocuses it); Back is what dismisses it.
                        self.showOSD()
                    elif action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_STEP_FORWARD, xbmcgui.ACTION_MOVE_LEFT,
                                    xbmcgui.ACTION_STEP_BACK):
                        # allow no-OSD-seeking with intro skip button shown
                        passThroughMain = True
                    elif action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
                        if not self._seeking and self._handleSkipMarkerBack():
                            return

                if controlID == self.MAIN_BUTTON_ID:
                    # onClick already handled OK. Don't also accept a skip countdown with that press.
                    if action == xbmcgui.ACTION_SELECT_ITEM:
                        return
                    # we're seeking from the timeline with the OSD open - do an actual timeline seek

                    # ignore seek actions for a split second when the OSD is hiding or was hiding
                    if (action.getId() in KEY_MOVE_SET and self._osdHideAnimationTimeout and
                            self._osdHideAnimationTimeout + self.OSD_HIDE_ACTION_THRESHOLD >= time.time()):
                        return

                    if action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_STEP_FORWARD,
                                  xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_STEP_BACK):
                        if self.handler.waitingForSOS:
                            util.DEBUG_LOG("SeekDialog: Ignoring seek action as we're waiting for SOS")
                            return
                        # seek mode starts here, from where playback is now - focusing the timeline doesn't start it
                        if not self._seeking:
                            self.selectedOffset = self.trueOffset()
                        forward = action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_STEP_FORWARD)
                        # PM4K's timeline steps: the OSD-hidden seek's (skipSteps: +30/-10, or Kodi's own with
                        # kodi_skip_stepping) with dynamic_timeline_seek on, else 10 seconds, which the tick applies
                        # once the auto-seek delay is up
                        if self.useDynamicStepsForTimeline:
                            result = self.skipForward() if forward else self.skipBack()
                        else:
                            result = self.seekByOffset(10000 if forward else -10000, auto_seek=self.useAutoSeek)
                        self._recordSeekStep(actionID, nowMono)
                        return result

                    # Up/down are plain template navigation: up reaches the skip pill (791) or closes the OSD,
                    # down opens the chapter/queue drawers (501/511).

                # don't auto-apply the currently selected seek when moving off the timeline (up to the
                # skip pill or down to the card drawers): it's abandoned
                elif action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) \
                        and self.previousFocusID == self.MAIN_BUTTON_ID and self._seeking:
                    self.resetSeeking()

                elif controlID == self.NO_OSD_BUTTON_ID or passThroughMain:
                    # ignore seek actions for a split second when the OSD is hiding or was hiding
                    if (action.getId() in KEY_MOVE_SET and self._osdHideAnimationTimeout and
                            self._osdHideAnimationTimeout + self.OSD_HIDE_ACTION_THRESHOLD >= time.time()):
                        return

                    if action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_LEFT):
                        if self.handler.waitingForSOS:
                            util.DEBUG_LOG("SeekDialog: Ignoring seek action as we're waiting for SOS")
                            return
                        # we're seeking from the timeline, with the OSD closed; act as we're skipping
                        if not self._seeking:
                            self.selectedOffset = self.trueOffset()

                        if action == xbmcgui.ACTION_MOVE_RIGHT:
                            self.skipForward(without_osd=True)

                        else:
                            self.skipBack(without_osd=True)
                        self._recordSeekStep(actionID, nowMono)
                    elif action in (xbmcgui.ACTION_MOVE_UP,
                                    xbmcgui.ACTION_MOVE_DOWN,
                                    xbmcgui.ACTION_PAGE_UP,
                                    xbmcgui.ACTION_PAGE_DOWN):
                        if self.clientLikePlex:
                            self.showOSD()
                            return

                        if action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
                            # we're seeking from the timeline, with the OSD closed; act as we're skipping
                            if not self._seeking:
                                self.selectedOffset = self.trueOffset()

                            if self.skipChapter(forward=(action == xbmcgui.ACTION_MOVE_UP), without_osd=True):
                                return

                    if action in (
                            xbmcgui.ACTION_MOVE_UP,
                            xbmcgui.ACTION_MOVE_DOWN,
                            xbmcgui.ACTION_BIG_STEP_FORWARD,
                            xbmcgui.ACTION_BIG_STEP_BACK
                    ) and not self._seekingWithoutOSD:
                        self.updateProgress()
                        self.showOSD()

                    elif action.getButtonCode() == 61519:
                        if self.getProperty('show.PPI'):
                            self.hidePPIDialog()
                        else:
                            self.showPPIDialog()
                        return

                if action.getButtonCode() == 61516:
                    self.cycleSubtitles()
                elif action.getButtonCode() == 61524:
                    self.toggleSubtitles()
                elif action.getButtonCode() == 323714:
                    # Alt-left
                    builtin.PlayerControl('tempodown')
                elif action.getButtonCode() == 323715:
                    # Alt-right
                    builtin.PlayerControl('tempoup')
                elif action == xbmcgui.ACTION_NEXT_ITEM:
                    if not self.handler.queuingNext and self.handler.hasNext():
                        self.prepareNewPlayback(queuing_next=True, ignore_tick=True)
                        self.player.trigger("action", action="next")
                elif action == xbmcgui.ACTION_PREV_ITEM:
                    if self.handler.hasPrev():
                        self.prepareNewPlayback(ignore_tick=True)
                        self.player.trigger("action", action="prev")

                if action in cancelActions + (xbmcgui.ACTION_SELECT_ITEM,):
                    if action in cancelActions:
                        if self.getProperty('show.PPI'):
                            self.hidePPIDialog()
                            self.hideOSD()
                            return
                        if self._playerDebugActive:
                            xbmc.executebuiltin('Action(playerdebug)')
                            self._playerDebugActive = False
                            return
                        if self._playerNativePPIActive:
                            self._playerNativePPIActive = False

                    # While a seek is pending, Back must disarm it before cancelling any playhead countdown.
                    if not self._seeking and self._handleCountdownAction(action, controlID):
                        return

                    if action in cancelActions:
                        if self.waitingForBuffer:
                            self._abortBufferWait = True
                            self.waitingForBuffer = False
                            return

                        isStop = action.getId() == xbmcgui.ACTION_STOP
                        returnToButton = (
                            not isStop
                            and controlID == self.MAIN_BUTTON_ID
                            and self.osdVisible()
                            and (self._seekReturnFocusID is not None or self.getProperty('timeline.active'))
                        )
                        if self._seeking:
                            # The monitor thread's tick() runs displayMarkers() too. Cancel the countdown while the
                            # seek still holds back its auto-skip, and let no tick in before the seek is cleared.
                            with self._getMarkerLock():
                                if not isStop and util.addonSettings.skipMarkerTimerCancel:
                                    self.cancelMarkerTimerForSeek()
                                self.resetSeeking()
                            self.updateCurrent()
                            self.updateProgress()
                            if not returnToButton:
                                if self.osdVisible():
                                    self.hideOSD()
                                return

                        if returnToButton:
                            returnTarget = self._seekReturnTarget()
                            self._seekReturnFocusID = None
                            self.setProperty('timeline.active', '')
                            self._focusProgrammatic(returnTarget)
                            return

                        if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP):
                            if not isStop and self._osdHideAnimationTimeout:
                                if self._osdHideAnimationTimeout >= time.time():
                                    return
                                else:
                                    self._osdHideAnimationTimeout = None

                            if not isStop and self.osdVisible():
                                self.hideOSD()
                            else:
                                # The real position, even inside credits: whether that counts as watched is the
                                # server's call (its played threshold and completion behaviour - by default the
                                # earlier of 90% and the first credits marker). This used to report a dismissed
                                # credits marker's end instead (b4be6be9), overriding servers set otherwise.
                                self.sendTimeline(state=self.player.STATE_STOPPED, ensureFinalTimelineEvent=True)
                                self.stop()
                            return
        except:
            util.ERROR()

        kodigui.BaseDialog.onAction(self, action)

    def onFocus(self, controlID):
        self._clearSeekThrottle()
        if getattr(self, '_programmaticFocusID', None) == controlID:
            self._programmaticFocusID = None
            self._focusArrived = None
        else:
            self._focusArrived = controlID
        lastFocusID = self.lastFocusID
        self.previousFocusID = self.lastFocusID
        self.lastFocusID = controlID
        if lastFocusID in self.ROW_LIST_IDS and controlID != lastFocusID:
            self._rowLeftAt[lastFocusID] = time.time()
            self._rowSyncTimer.reset(init=False)

        if self._scan:
            # A scan keeps the timeline: up/down (Kodi's moved focus before onAction() sees them) come straight back,
            # and arriving there doesn't end seek mode as it otherwise does.
            if controlID != self.MAIN_BUTTON_ID:
                self.setFocusId(self.MAIN_BUTTON_ID)
            return

        if lastFocusID == self.MAIN_BUTTON_ID and controlID != self.MAIN_BUTTON_ID:
            self.setProperty('timeline.active', '')

        if controlID == self.MAIN_BUTTON_ID:
            if lastFocusID == self.BIG_SEEK_LIST_ID and self.bigSeekChanged:
                # OK on a chapter (bigSeekSelected()) sent focus here; bigSeekChanged holds the chapter's offset
                self._seekReturnFocusID = None
                offset = self.bigSeekChanged
                self.updateProgress(set_to_current=False, offset=offset)

                # immediately seek bigSeek after click
                self._performSeek(offset=offset)
                self.hideOSD(skipMarkerFocus=True)

            else:
                if lastFocusID in self.OSD_BAR_BUTTON_IDS:
                    self._seekReturnFocusID = lastFocusID
                elif lastFocusID != self.MAIN_BUTTON_ID:
                    self._seekReturnFocusID = None
                # Focus alone follows playback. OK selects the timeline before the first seek step.
                if self._seeking:
                    self.resetSeeking()
                self.selectedOffset = None
                self.updateProgress()
                # have the card rows built and on the playing chapter/item
                self.refreshQueueRow()
                self.syncRows()

        elif controlID in self.ROW_LIST_IDS:
            self._seekReturnFocusID = None
            # whatever the user browses to from here, the next syncRows() puts back
            self._rowPos.pop(controlID, None)

        elif controlID in self.OSD_BAR_BUTTON_IDS or xbmc.getCondVisibility('ControlGroup(400).HasFocus(0)'):
            self._seekReturnFocusID = None
            if self._seeking:
                self.resetSeeking()
            self.selectedOffset = self.trueOffset()
            self.updateProgress()
            self.refreshQueueRow()
            self.syncRows()

        else:
            self._seekReturnFocusID = None

        self.updateRowHint(controlID)

    def onClick(self, controlID):
        self._clearSeekThrottle()
        # Kodi can deliver a control click before onAction forwards Select to the chooser.
        if self._ignoreInput or xbmc.getCondVisibility('Window.IsActive(selectdialog)'):
            return

        if controlID in self.OSD_BAR_BUTTON_IDS:
            self._handledClickAt = time.monotonic()

        if controlID in (self.MAIN_BUTTON_ID, self.NO_OSD_BUTTON_ID):
            # only react to click events on our main areas if we're not in mouse mode, otherwise mouse seeking is
            # handled by onAction
            if self.getProperty('mouse.mode') != '1':
                if controlID == self.MAIN_BUTTON_ID:
                    if self._seeking:
                        self._handledClickAt = time.monotonic()
                        self.resetAutoSeekTimer(None)
                        self.doSeek()
                        self.hideOSD()
                        self._rearmHandledClick()
                    else:
                        # Selecting the bar captures arrows without freezing playback or starting a seek timer.
                        # A second OK with no pending step releases the arrows again.
                        self.setProperty('timeline.active', '' if self.getProperty('timeline.active') else '1')
                elif controlID == self.NO_OSD_BUTTON_ID:
                    if not self._seeking:
                        # we might be reacting to an immediate marker skip while showing a marker with timeout;
                        # in that case, don't show the OSD
                        if not self._currentMarker or not util.addonSettings.skipMarkerTimerImmediate or \
                                self._currentMarker["countdown"] is None:
                            # check if fast pause or resume are enabled and act accordingly instead of showing OSD
                            if "paused" in self.fastPauseResume and self.player.playState == self.player.STATE_PAUSED:
                                self.player.pause()
                                return
                            elif "playing" in self.fastPauseResume and self.player.playState == self.player.STATE_PLAYING:
                                self.player.pause()
                                return
                            else:
                                self.showOSD()
                    else:
                        # currently seeking without the OSD, apply the seek
                        self._handledClickAt = time.monotonic()
                        self.doSeek()
                        self._rearmHandledClick()
        elif controlID == self.PLAY_PAUSE_BUTTON_ID:
            self._playPauseInputAt = time.time()
            xbmc.executebuiltin('PlayerControl(Play)')
        elif controlID in (self.PREV_BUTTON_ID, self.NEXT_BUTTON_ID):
            super(Modern2027SeekDialog, self).onClick(controlID)
        elif controlID == self.SETTINGS_BUTTON_ID:
            self.handleDialog(self.showSettings)
        elif controlID == self.SUBTITLE_BUTTON_ID:
            self.handleDialog(self.subtitleButtonClicked)
        elif controlID == self.VS10_BUTTON_ID:
            self.handleDialog(self.vs10ButtonClicked)
        elif controlID == self.BIG_SEEK_LIST_ID:
            self.bigSeekSelected()
        elif controlID == self.QUEUE_LIST_ID:
            self.queueItemSelected()

        if controlID in self.OSD_BAR_BUTTON_IDS:
            self._rearmHandledClick()

    def _rearmHandledClick(self):
        # A menu's doModal() and a seek's waitForAbort() run Kodi's queued callbacks, so the paired OK can arrive
        # before onClick() returns. Restart the guard only while that OK is still to come.
        if self._handledClickAt is not None:
            self._handledClickAt = time.monotonic()

    def doClose(self, delete=False, **kw):
        util.DEBUG_LOG("SeekDialog: Closing")
        if not self._closing:
            self._closing = True
            util.setGlobalProperty('show_osd', '')
            util.setGlobalProperty('osd_active', '')
        self._endScan()
        self._clearPreview(force=True)
        previews.store.clear()
        if delete:
            # only once it's done with: a closed (hidden) dialog is shown again for the next video (onReInit()), and
            # keeps hearing the server it subscribed to
            server = getattr(self, '_timelineServer', None)
            self._timelineServer = None
            if server is not None:
                server.off("np:timelineResponse", self.timelineResponseCallback)
                server.off("np:streamTerminated", self.streamTerminatedCallback)
        if self.handler.playlist:
            self.handler.playlist.off('change', self.updateProperties)
            self.handler.playlist.off('current.changed', self.updateProperties)

        try:
            self.killTimeKeeper()
            # stop(), not close(): the dialog can be shown again (onReInit())
            timer = getattr(self, '_rowSyncTimer', None)
            if timer:
                timer.stop()
        finally:
            kodigui.BaseDialog.doClose(self)

    def holdSafeSeekAt(self, pending):
        """
        With hold to scan on, when a step's auto-seek is due, given the one pending (a time, or None/0). A seek's
        first step waits at least FIRST_SEEK_STEP_DELAY: a held key only starts repeating some time after it goes
        down (half a second on a default Windows keyboard, about the same on most remotes), and a shorter auto-seek
        delay applied the step first - on a transcode, restarting the stream and losing the rest of the hold. Never
        brought forward by a later press: a quick tap and then a hold keeps the first step's wait.
        """
        delay = max(self._autoSeekDelay, self.MIN_AUTO_SEEK_DELAY)
        if not pending:
            delay = max(delay, self.FIRST_SEEK_STEP_DELAY)
        return max(time.time() + delay, pending or 0)

    def delayedSeek(self):
        if not self.holdToScan:
            return super(Modern2027SeekDialog, self).delayedSeek()

        self.setProperty('button.seek', '1')
        self._delayedSeekTimeout = self.holdSafeSeekAt(self._delayedSeekTimeout)
        if not self._delayedSeekThread or not self._delayedSeekThread.is_alive():
            self._delayedSeekThread = threading.Thread(target=self._delayedSeek)
            self._delayedSeekThread.start()

    def resetAutoSeekTimer(self, value="not_set"):
        # a timeline step's auto-seek (the tick applies it) waits for a hold as delayedSeek()'s does
        if value == "not_set" and self.holdToScan:
            value = self.holdSafeSeekAt(self.autoSeekTimeout)
        super(Modern2027SeekDialog, self).resetAutoSeekTimer(value)

    def scanAction(self, action, controlID):
        """
        Scanning the timeline (docs/hold-to-fast-forward.md): onAction()'s first look at an action. True when it's
        dealt with it. A remote's FF/RW start a scan anywhere in the player, always. With video_hold_to_scan on, so
        does a hold (seek_scan.HoldDetector) where left/right skip - the timeline, the OSD-hidden button, the skip
        button. While a scan runs, every key's handled here.
        """
        actionID = action.getId()
        now = time.time()

        media = self.SCAN_MEDIA_KEYS.get(actionID)
        if media:
            # A tap as left/right's are: starts a scan, or steps its speed. Kodi's own FF/RW have already sped up
            # a playing video (startScan() puts that right); a paused one, as during a scan, they leave alone.
            if self._scan:
                if self.holdAnswer(media, now, 'ff/rw') == 'press':
                    self.stepScan(media, now)
                return True
            if self.canScan():
                self.holdAnswer(media, now, 'ff/rw')
                self.startScan(media, trick_play=True)
                return True
            return False

        if not self.holdToScan and not self._scan:
            return False

        direction = self.SCAN_KEYS.get(actionID)
        if not self._scan:
            if not direction or not (controlID == self.MAIN_BUTTON_ID or (
                    controlID in (self.NO_OSD_BUTTON_ID, self.SKIP_MARKER_BUTTON_ID)
                    and actionID in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_LEFT))):
                self._holdDetector.reset()
                return False
            answer = self.holdAnswer(direction, now)
            # Taps - a held key's press and first repeat among them - skip as ever. Its fast repeats don't: they're
            # the hold, seen at the third of them (before the first skip applies). Where there can't be a scan,
            # everything skips.
            if answer == 'press' or not self.canScan():
                return False
            if answer == 'hold':
                self.startScan(direction)
            return True

        if direction:
            # a tap steps the speed along -16x..0x..16x; a held key's repeats do nothing
            if self.holdAnswer(direction, now) == 'press':
                self.stepScan(direction, now)
            return True

        self._holdDetector.reset()
        if actionID == xbmcgui.ACTION_SELECT_ITEM:
            # stopped where it's shown; the timeline's onClick() applies it as it does a skip, anywhere else here
            self._endScan()
            if controlID != self.MAIN_BUTTON_ID:
                self.applyScan()
        elif actionID in (xbmcgui.ACTION_PAUSE, xbmcgui.ACTION_PLAYER_PLAY, xbmcgui.ACTION_PLAYER_PLAYPAUSE):
            self.applyScan(play=True)
        elif actionID in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
            self.cancelScan()
        elif actionID == xbmcgui.ACTION_STOP:
            self._endScan()
            return False
        elif actionID in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
            # Kodi's already moved focus off the timeline (onFocus() sends it back too)
            self.setFocusId(self.MAIN_BUTTON_ID)
        return True

    def holdAnswer(self, direction, now, key=None):
        answer = self._holdDetector.press(direction, now)
        gap = self._holdDetector.gap
        util.DEBUG_LOG("SeekDialog: Hold detector: {}{} {} -> {}{}", direction > 0 and 'right' or 'left',
                       key and ' ({})'.format(key) or '', gap is None and 'new' or '{:.3f}s'.format(gap), answer,
                       self._scan and ' (scanning)' or '')
        return answer

    def stepScan(self, direction, now):
        """A tap during a scan: a step along -16x..0x..16x."""
        with self._scanLock:
            scan = self._scan
            if scan:
                scan.press(direction, now)
                self.selectedOffset = scan.offset
        if scan:
            self.showScanSpeed(scan)
            self.updateProgress(set_to_current=False)

    def canScan(self):
        return (self.initialized and not self._applyingSeek and not self.handler.waitingForSOS
                and not self.handler.player.isExternal and self.duration > seek_scan.END_MARGIN)

    def startScan(self, direction, trick_play=False):
        """
        Pauses the video and moves the seek point on its own from where the marker is - after the hold's press and
        first repeat, or earlier taps - with the OSD up on the timeline, until applyScan() or cancelScan().
        trick_play: started by FF/RW, which Kodi has already acted on, speeding up a playing video.
        """
        # the hold's press and repeats were skips: dropped, and neither auto-seek may apply anything during the scan
        self._delayedSeekTimeout = None
        self.resetAutoSeekTimer(None)
        self.resetSkipSteps()

        now = time.time()
        scan = seek_scan.Scan(self.duration)
        start = self.selectedOffset if self._seeking and self.selectedOffset is not None else self.trueOffset()
        scan.start(start, direction, now)
        self._holdDetector.held(direction, now)
        with self._scanLock:
            self._scan = scan
        self.selectedOffset = scan.offset
        self._seekingWithoutOSD = False
        self.beginSeeking()

        if trick_play:
            self.endTrickPlay()
        elif not self._seekPaused and self.player.playState == self.player.STATE_PLAYING:
            self.setSeekPaused('seeking')
            self.player.control('pause')

        self.setProperty('button.seek', '1')
        self.showScanSpeed(scan)
        self.setProperty('scan.active', '1')
        self.setProperty('timeline.active', '1')
        if not self.osdVisible():
            self.showOSD(focusButton=False)
            self.setFocusId(self.MAIN_BUTTON_ID)
        elif self.getFocusId() != self.MAIN_BUTTON_ID:
            self.setFocusId(self.MAIN_BUTTON_ID)
        self.updateProgress(set_to_current=False)

        util.DEBUG_LOG("SeekDialog: Scan from {} ({} {})", scan.offset, scan.direction > 0 and 'forward' or 'back',
                       scan.label)
        threading.Thread(target=self._scanLoop, args=(scan,), name='SeekDialog.scan').start()

    def endTrickPlay(self):
        """
        Pauses a video Kodi's own FF/RW have sped up, for a scan. Kodi's Player.Playing is false at any speed but 1x,
        so playState() reads such a video as stopped; and PlayerControl(Play), which pausing sends, only brings it
        back to 1x. So that first, then the pause (queued in order). True if it did.
        """
        if not xbmc.getCondVisibility('Player.Forwarding | Player.Rewinding'):
            if not self._seekPaused and self.player.playState == self.player.STATE_PLAYING:
                self.setSeekPaused('seeking')
                self.player.control('pause')
            return False
        util.DEBUG_LOG("SeekDialog: Scan: ending Kodi's trick-play, then pausing")
        # Kodi reports the return to 1x as a resume, ahead of the pause (onPlayBackResumed() passes over it)
        self.setSeekPaused('trickplay')
        xbmc.executebuiltin('PlayerControl(Play)')
        xbmc.executebuiltin('PlayerControl(Play)')
        return True

    def _scanLoop(self, scan):
        try:
            while not util.MONITOR.waitForAbort(self.SCAN_TICK):
                # a scan's video stays paused: should Kodi's FF/RW have sped it up after all (its speed change not
                # yet in when startScan() looked), put that right
                if xbmc.getCondVisibility('Player.Forwarding | Player.Rewinding'):
                    self.endTrickPlay()
                with self._scanLock:
                    if self._scan is not scan:
                        break
                    self.selectedOffset = scan.advance(time.time())
                self.updateProgress(set_to_current=False)
                self.showScanSpeed(scan)
                self.resetTimeout()
        except Exception:
            util.ERROR()

    def _endScan(self):
        """Stops a scan, if one runs, where it's got to: no seek and no resume (doSeek()/resetSeeking() do those)."""
        with self._scanLock:
            if not self._scan:
                return
            self._scan = None
        self._holdDetector.reset()
        self.setProperty('scan.active', '')
        self.setProperty('scan.label', '')
        self.setProperty('scan.direction', '')

    def showScanSpeed(self, scan):
        """The OSD's scan speed: scan.label ("4x") and scan.direction, for its icon - none at 0x."""
        self.setProperty('scan.label', scan.label)
        self.setProperty('scan.direction', {seek_scan.FORWARD: 'forward', seek_scan.BACK: 'back'}.get(scan.direction, ''))

    def applyScan(self, play=False):
        """
        Seeks to where the scan's shown. OK plays on from there if the scan paused the video, or leaves it paused;
        Play/Pause always plays - Kodi's resuming the video itself (onPlayBackResumed()), and the seek plays wherever
        that's got to.
        """
        self._endScan()
        util.DEBUG_LOG("SeekDialog: Scan applied at {} (play: {})", self.selectedOffset, play)
        if play:
            self._playPauseInputAt = time.time()
            self.handler.unPauseAfterSeek = True
        self.resetAutoSeekTimer(None)
        self.doSeek()
        self.hideOSD()

    def cancelScan(self):
        """Back: no seek, the bar back on the video and, if the scan paused it, the video playing on."""
        util.DEBUG_LOG("SeekDialog: Scan cancelled")
        self.setProperty('timeline.active', '')
        self.resetSeeking()
        self.updateProgress()
        # the OSD stays up on the timeline, where focus arrived during the scan without onFocus() setting it up
        self.refreshQueueRow()
        self.syncRows()
        self.updateRowHint(self.MAIN_BUTTON_ID)

    def repeatMode(self):
        """'off', 'all' or 'one': the play queue's, or Kodi's own without one."""
        pl = self.handler.playlist
        if pl:
            return pl.isRepeatOne and 'one' or pl.isRepeat and 'all' or 'off'
        if xbmc.getCondVisibility('Playlist.IsRepeatOne'):
            return 'one'
        if xbmc.getCondVisibility('Playlist.IsRepeat'):
            return 'all'
        return 'off'

    def setRepeatMode(self, mode):
        pl = self.handler.playlist
        if pl:
            # repeat one is isRepeatOne alone, not with isRepeat
            pl.setRepeat(mode == 'all', one=mode == 'one')
            if mode == 'off':
                self.updateProperties()
            else:
                pl.refresh(force=True)
        else:
            xbmc.executebuiltin('PlayerControl({0})'.format(
                {'off': 'RepeatOff', 'all': 'RepeatAll', 'one': 'RepeatOne'}[mode]))

    def canShuffle(self):
        return bool(self.handler.playlist)

    def isShuffled(self):
        return bool(self.handler.playlist and self.handler.playlist.isShuffled)

    def toggleShuffle(self, shuffle=None):
        """Shuffles or unshuffles the play queue (shuffle: the state to ask for, else the other one); returns the
        state asked for (a server play queue only takes it on the server's answer)."""
        if shuffle is None:
            shuffle = not self.isShuffled()
        self.handler.playlist.setShuffle(shuffle)
        return shuffle

    def subtitleButtonClicked(self):
        """
        The Subtitles button: the Settings dialog's Subtitles picker (playersettings.showSubtitlesDialog), tall at
        the right - Off, the streams, Download subtitles, and Subtitle Delay and auto-sync where they apply. A stream
        is applied as the Settings dialog's are (applyVideoSettingsChanges()); Download runs downloadSubtitles(),
        which asks Plex or Kodi as the setting says, over the picker and back to it.
        It was a menu of its own: Download, Subtitle Delay, Previous/Next, auto-sync and Enable/Disable.
        """
        choice = playersettings.showSubtitlesDialog(self.player.video, session_id=self.handler.sessionID,
                                                    download=self.downloadSubtitles, player=self,
                                                    anchor=playersettings.OSD_MENU_ANCHOR)
        if choice is playersettings.SUBTITLE_DELAY:
            self.subtitleDelay()
            return
        if choice is playersettings.SUBTITLE_AUTO_SYNC:
            self.toggleSubtitleAutoSync()
            return
        return self.applyVideoSettingsChanges()

    def subtitleDelay(self):
        """Kodi's subtitle delay slider, the OSD out of its way."""
        self.hideOSD()
        self.lastSubtitleNavAction = "delay"
        builtin.Action('SubtitleDelay')

    def toggleSubtitleAutoSync(self, hide_osd=True):
        """The playing subtitle's auto-sync on or off, for this session."""
        sss = self.player.video.selectedSubtitleStream()
        if not sss:
            return
        should_auto_sync = not sss.should_auto_sync_unforced

        # force auto sync for session
        if sss.force_auto_sync is not None:
            sss.force_auto_sync = not sss.force_auto_sync
        else:
            sss.force_auto_sync = should_auto_sync
        sss.should_auto_sync = should_auto_sync
        util.DEBUG_LOG("Setting subtitle auto-sync for session to: {}".format(sss.should_auto_sync))

        # self.player.video isn't the same as the mediachoice representation
        if self.player.playerObject.choice.subtitleStream:
            self.player.playerObject.choice.subtitleStream.should_auto_sync = sss.should_auto_sync
            self.player.playerObject.choice.subtitleStream.force_auto_sync = sss.force_auto_sync
        if hide_osd and self.player.playState == self.player.STATE_PLAYING:
            self.hideOSD()
        if self.isDirectPlay:
            self.setSubtitles(honor_forced_subtitles_override=False, honor_deselect_subtitles=False)
        else:
            self.doSeek(self.trueOffset(), settings_changed=True)
        self.lastSubtitleNavAction = "auto_sync"

    def vs10ButtonClicked(self):
        """
        The VS10 button: the Settings dialog's VS10 Mode picker (playersettings.showVS10Dialog), tall at the right -
        Dolby Vision, HDR10, SDR and Original, the current one ticked, and Kodi's Player Info.
        It was a dropdown of its own above the button row.
        """
        if playersettings.showVS10Dialog(anchor=playersettings.OSD_MENU_ANCHOR) is playersettings.VS10_PLAYER_INFO:
            xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')

    def showSettings(self):
        with self.propertyContext('settings.visible'):
            playersettings.showDialog(self.player.video, via_osd=True, parent=self,
                                      anchor=playersettings.OSD_MENU_ANCHOR)

        return self.applyVideoSettingsChanges()

    def applyVideoSettingsChanges(self):
        """
        Whatever the Settings dialog or a picker changed - video, audio, subtitles - applied to playback,
        restarting it when that's the only way. Returns whether the OSD should hide fast (handleDialog()).
        """
        changed = self.videoSettingsHaveChanged()
        any_changes = any(changed.values())

        if any_changes:
            if not changed.reload:
                if changed.subtitle:
                    self.setSubtitles(do_sleep=False)
                    self.lastSubtitleNavAction = "forward"

                if changed.audio:
                    self.handler.setAudioTrack()

                oldTranscoded = self.player.playerObject.metadata.isTranscoded

                # check if we need to restart
                self.player.playerObject.rebuild(self.player.video)

                # ping server to update activity/session
                self.player.playerObject.getServerDecision()

                if oldTranscoded == self.player.playerObject.metadata.isTranscoded:
                    # On CoreELEC changing the audio stream causes the audio to stutter or delay
                    # so this small seek helps sync things back up.  But we also need to pause the
                    # video for a short time if it's playing or the seek doesn't work
                    if self.useAlternateSeek and changed.audio:
                        if not xbmc.getCondVisibility('Player.Paused'):
                            self.videoPausedForAudioStreamChange = True
                            self.handler.player.control('pause')
                        # doSeek() takes whole-title time: this file starts at startOffset in it
                        self.doSeek(offset=self.player.playerObject.startOffset * 1000
                                    + max(self.handler.player.getTime() * 1000 - 1500, 1500))
                    return True

            util.LOG("Media settings have changed and are not directly applicable, restarting video: {}", changed)
            self.doSeek(self.trueOffset(), settings_changed=True)
            return False
        return True

    def beginSeeking(self):
        # Enters seek mode at selectedOffset. This used to be setBigSeekShift(), which also slid the 12-dot big-seek
        # row along the bar and only set _seeking when a dot matched - always, as the first dot sat at 0.
        if self.selectedOffset is None:
            return
        self._seeking = True

    def syncRows(self):
        """
        Keeps the card rows on what's playing - the chapters on the last chapter starting at or before the current
        position, the play queue on its playing item - while they're out of sight. A row is drawn but faded to nothing
        while it doesn't have focus (includes/osd_card_row.xml.tpl), so a selection made now scrolls into place unseen;
        made as the row took focus, the scroll played out during its fade-in. Kodi only runs a list's scroll while it's
        drawn, which is why a row can't simply be hidden. Leaves alone the row that has focus, and one still fading out
        after focus left it (_rowSyncTimer calls this again as that fade ends). Calls Kodi only when a position changes.
        """
        # (a button's first onFocus can arrive before onFirstInit has made the rows)
        if not self.initialized:
            return

        now = time.time()
        for listID, control in ((self.BIG_SEEK_LIST_ID, self.bigSeekControl),
                                (self.QUEUE_LIST_ID, self.queueControl)):
            if self.lastFocusID == listID or not control.items:
                continue
            if now - self._rowLeftAt.get(listID, 0) < self.ROW_FADE_OUT:
                continue

            if listID == self.BIG_SEEK_LIST_ID:
                offset = self.trueOffset()
                pos = 0
                for i, mli in enumerate(control.items):
                    if mli.dataSource > offset:
                        break
                    pos = i
            else:
                pos = self._queuePlayingPos

            if pos != self._rowPos.get(listID):
                self._rowPos[listID] = pos
                control.selectItem(pos)

    def refreshQueueRow(self):
        """
        (Re)builds the play queue row, if anything has changed since it was last built: a new video, or the queue
        itself (updateProperties(), on the queue's change events). Built here - on a button's focus, the only way down
        into it - rather than with each video: list items cost a GUI call or several apiece, and most playback never
        opens it. Only for a queue of more than one item; otherwise the row stays empty, and so unfocusable.
        """
        if not self.initialized or not self._queueRowStale:
            return
        self._queueRowStale = False

        items = []
        playingPos = 0
        pq = self.handler.playlist
        if pq:
            entries = list(pq.items())
            if len(entries) > 1:
                playing = self.player.video.ratingKey
                for index, pi in enumerate(entries):
                    mli = self.createQueueItem(index, pi)
                    if not mli:
                        continue
                    if pi.ratingKey == playing:
                        mli.setProperty('playing', '1')
                        playingPos = len(items)
                    items.append(mli)

        self.queueControl.reset()
        self.queueControl.addItems(items)
        self._queuePlayingPos = playingPos
        self._rowPos.pop(self.QUEUE_LIST_ID, None)
        self.setBoolProperty('has.queue', bool(items))

    def createQueueItem(self, index, pi):
        """
        A play queue row item: the art, the title, and under it (the 'sub' property) an episode's S/E, show and length
        or a film's year and length, bullet-separated, any that's missing left out. Episodes follow the no-spoilers
        settings, as the play queue popup this row replaced did - unwatched ones can have their title hidden and their
        art blurred. data_source is the item's position in the queue, which is what queueItemSelected() hands to
        playAt.
        """
        durationMs = pi.duration.asInt()
        duration = durationMs and util.durationToShortText(durationMs, noSpaces=True) or ''
        if pi.type == 'episode':
            title = pi.title
            sub = (u'{0} \u2022 {1}'.format(T(32310, 'S{}').format(pi.parentIndex), T(32311, 'E{}').format(pi.index)),
                   u'{0}'.format(pi.grandparentTitle or ''), duration)
            thumbnailOpts = {}
            if self.getNoSpoilers(pi) != "off":
                hideSpoilers = self.hideSpoilers(pi)
                if hideSpoilers:
                    if self.noTitles:
                        title = T(33008, '')
                    thumbnailOpts = self.getThumbnailOpts(pi, hide_spoilers=hideSpoilers)
            blur = thumbnailOpts.get('blur') or 0
            deferred = []
            thumb = self.episodeThumbURL(
                pi, *self.CHAPTER_THUMB_DIM, blur=blur,
                on_blurred=(lambda path, d=deferred: d[0].setThumbnailImage(path) if d and not getattr(self, '_closing', False) else None) if blur else None,
            )
            mli = kodigui.ManagedListItem(title, thumbnailImage=thumb, data_source=index,
                                          properties={'sub': u' • '.join(part for part in sub if part)})
            deferred.append(mli)
            return mli
        elif pi.type in ('movie', 'clip'):
            title = pi.title
            sub = (pi.year and u'{0}'.format(pi.year) or '', duration)
            thumb = pi.art.asTranscodedImageURL(*self.CHAPTER_THUMB_DIM)
        else:
            return None

        return kodigui.ManagedListItem(title, thumbnailImage=thumb, data_source=index,
                                       properties={'sub': u' • '.join(part for part in sub if part)})

    def updateRowHint(self, controlID):
        """
        The text of the OSD's bottom line naming what's below (the template's ROW HINT): from anywhere above the rows,
        both rows' names or whichever exists; from the chapters, the play queue's. Focus moving into the queue row, or
        to 800 as the OSD closes, leaves the text as it was: the hint fades out there, and changing the text would
        make it vanish while the chevron beside it was still fading.
        """
        if not self.initialized or controlID in (self.QUEUE_LIST_ID, self.NO_OSD_BUTTON_ID):
            return

        hasQueue = bool(self.queueControl.items)
        if controlID == self.BIG_SEEK_LIST_ID:
            if not hasQueue:
                return
            text = T(35079, 'Play queue')
        else:
            text = u'/'.join(name for name, has in ((T(33611, 'Chapters'), bool(self.bigSeekControl.items)),
                                                     (T(35079, 'Play queue'), hasQueue)) if has)

        if text and text != self._rowHint:
            self._rowHint = text
            self.setProperty('rows.hint', text)

    def queueItemSelected(self):
        # OK on a play queue item plays it from the start, as the popup this row replaced did (resume=False)
        mli = self.queueControl.getSelectedItem()
        if not mli:
            return
        self.hideOSD()
        self.player.trigger("action", action="playAt", pos=mli.dataSource)

    def setTitleLines(self):
        """
        The OSD's title, two lines (the template's osd.title and osd.subtitle): a film's title over its year and
        runtime; an episode's title over its S/E, show and runtime - the play queue row's second line
        (createQueueItem()). With the episode title hidden for spoilers (hide.title), the show's name on the first
        line instead, and not again on the second.
        """
        v = self.player.video
        durationMs = v.duration.asInt() or self._duration
        runtime = durationMs and util.durationToShortText(durationMs, noSpaces=True) or ''
        if v.type == 'episode':
            hideTitle = self.hideTitles
            show = u'{0}'.format(v.grandparentTitle or '')
            title = show if hideTitle else u'{0}'.format(v.title or '')
            sub = (u'{0} \u2022 {1}'.format(T(32310, 'S{}').format(v.parentIndex), T(32311, 'E{}').format(v.index)),
                   '' if hideTitle else show, runtime)
        else:
            title = u'{0}'.format(v.title or '')
            sub = (v.year and u'{0}'.format(v.year) or '', runtime)
        self.setProperty('osd.title', title)
        self.setProperty('osd.subtitle', u' \u2022 '.join(part for part in sub if part))

    def updateProperties(self, **kwargs):
        if not self.started:
            return

        if self.fromSeek:
            self.setFocusId(self.MAIN_BUTTON_ID)
            self.fromSeek = 0

        v = self.player.video
        is_show = v.type == 'episode'

        self.setProperty('has.bif', self.bifURL and '1' or '')
        self.setProperty('video.title', self.title)
        self.setProperty('video.title2', self.title2)
        self.setProperty('is.show', is_show and '1' or '')
        self.setProperty('media.show_ends', self.showItemEndsInfo and '1' or '')
        self.setProperty('time.ends_label', self.showItemEndsLabel and (util.T(32543, 'Ends at')) or '')
        self.setBoolProperty('no.osd.hide_info', self.no_time_no_osd_spoilers)

        self.setBoolProperty('hide.title', self.hideTitles)
        self.setTitleLines()

        if self.isDirectPlay:
            self.setProperty('time.fmt.ends', util.timeFormatKN.replace(":ss", ""))
            # in directPlay we use the timeLeft display directly from Kodi, which only knows about the current part
            # add the remaining parts' time
            timeAdd = ''
            if self.hasMoreParts:
                plength = 0
                part = self.player.playerObject.metadata.nextPart

                while part:
                    plength += part.partDuration
                    part = part.nextPart

                if plength:
                    timeAdd = " (+{})".format(util.durationToShortText(plength, shortHourMins=True))

            self.setProperty('time.add', timeAdd)

        self.setBoolProperty('direct.play', self.isDirectPlay)

        # the play queue (or which of its items plays) may have changed: rebuild its row on the next button focus
        self._queueRowStale = True

        pq = self.handler.playlist
        mode = util.getSetting('video_show_prevnext', 'eponly')
        transport = mode == 'always' or (mode == 'eponly' and (is_show or pq))
        self.setBoolProperty('nav.previous', transport and self.handler.hasPrev())
        self.setBoolProperty('nav.next', transport and self.handler.hasNext())
        if pq:
            self.setProperty('has.playlist', '1')
            self.setProperty('pq.isRemote', pq.isRemote and '1' or '')
            self.setProperty('pq.repeat', pq.isRepeat and '1' or '')
            self.setProperty('pq.repeat.one', pq.isRepeatOne and '1' or '')
            self.setProperty('pq.shuffled', pq.isShuffled and '1' or '')
        else:
            self.setProperties(('pq.isRemote', 'pq.repeat', 'pq.shuffled', 'has.playlist'),
                               '')

        self.updateInlineLayout()
        self.updateCurrent()

    @classmethod
    def computeInlineLayout(cls, left_count, right_count, long_times=False):
        """Returns (bar_x, bar_right, bar_w, elapsed_right, remaining_x) for visible buttons."""
        left_count = max(1, min(3, int(left_count)))
        right_count = max(1, min(3, int(right_count)))
        left_w = left_count * cls.BUTTON_WIDTH + (left_count - 1) * cls.BUTTON_GAP
        right_w = right_count * cls.BUTTON_WIDTH + (right_count - 1) * cls.BUTTON_GAP
        elapsed_w = cls.ELAPSED_WIDTH_LONG if long_times else cls.ELAPSED_WIDTH
        remaining_w = cls.REMAINING_WIDTH_LONG if long_times else cls.REMAINING_WIDTH
        elapsed_right = cls.EDGE_MARGIN + left_w + cls.CLUSTER_TIME_GAP + elapsed_w
        bar_x = elapsed_right + cls.TIME_BAR_GAP
        remaining_x = cls.SCREEN_WIDTH - cls.EDGE_MARGIN - right_w - cls.CLUSTER_TIME_GAP - remaining_w
        bar_right = remaining_x - cls.TIME_BAR_GAP
        bar_w = bar_right - bar_x
        return (bar_x, bar_right, bar_w, elapsed_right, remaining_x)

    def updateInlineLayout(self):
        """Resizes the seekbar and repositions timestamps to fit visible corner buttons."""
        left_count = 1 + int(bool(self.getProperty('nav.previous'))) + int(bool(self.getProperty('nav.next')))
        right_count = 1 + int(bool(self.getProperty('nav.vs10'))) + int(bool(self.getProperty('nav.quick_subtitles')))
        duration = getattr(self, '_duration', 0) or 0
        if not duration and getattr(self, 'handler', None):
            duration = self.duration
        long_times = duration >= self.LONG_TIME_THRESHOLD_MS or bool(self.getProperty('time.add'))
        layout = self.computeInlineLayout(left_count, right_count, long_times=long_times)
        if layout == getattr(self, '_lastInlineLayout', None):
            return
        self._lastInlineLayout = layout
        bar_x, bar_right, bar_w, elapsed_right, remaining_x = layout
        scaled_bar_x = util.hxi(bar_x)
        scaled_bar_w = util.hscalei(bar_w)
        self.BAR_X = scaled_bar_x
        self.BAR_RIGHT = util.hxi(bar_right)
        self.SEEK_IMAGE_WIDTH = scaled_bar_w

        layout_controls = getattr(self, '_layoutControls', None)
        if layout_controls:
            # elapsed (211), remaining (212) and timeline_group (101) sit inside parent groups
            # that already carry the horizontal x_offset on ultrawide displays; seekbar (213)
            # sits directly under the unshifted fullscreen wrapper (802).
            for key, x in (
                ('elapsed', util.hscalei(elapsed_right)),
                ('remaining', util.hscalei(remaining_x)),
                ('seekbar', scaled_bar_x),
                ('timeline_group', util.hscalei(bar_x)),
            ):
                ctrl, y = layout_controls[key]
                ctrl.setPosition(x, y)
            for ctrl in (
                layout_controls['track'],
                layout_controls['timeline_btn'],
                self.seekbarControl,
                self.positionControl,
                self.cacheControl,
            ):
                ctrl.setWidth(scaled_bar_w)
            glow = layout_controls['glow']
            if glow is not None:
                glow.setWidth(scaled_bar_w + util.hscalei(2 * self.GLOW_PADDING))

        bar_widths = getattr(self, '_barWidths', None)
        if bar_widths is not None:
            bar_widths.clear()
        self._markerX = None
        self._bifX = None

    def updateChapters(self):
        items = []

        # replace bigSeek with chapters or markers if possible
        if self.showChapters:
            # one header whatever the chapters' source (file, markers or both) - it used to name the source, in
            # capitals, and claimed "combined" even when every marker was dropped as overlapping a chapter
            self.setProperty('chapters.label', T(33611, 'Chapters'))
            chaps = []
            chapOffsets = []
            markerOffsets = set()
            if self.chapters:
                for index, chapter in enumerate(self.chapters):
                    thumb = (not self.hidePreviews and chapter.thumb
                             and chapter.thumb.asTranscodedImageURL(*self.CHAPTER_THUMB_DIM) or None)
                    st = chapter.startTime()
                    chapOffsets.append(st)
                    # a file's chapter names can tell the story ("The Betrayal"): hidden with episode titles
                    name = not self.hideTitles and chapter.tag or T(33607, 'Chapter {}').format(index + 1)
                    chaps.append((st, thumb, name))

            # fake chapters by using markers
            if util.getUserSetting('virtual_chapters', True) and self.markers and (not self.chapters or util.getUserSetting('combined_chapters', True)):
                creditsCounter = 0
                preparedMarkers = []
                for markerDef in self.markers:
                    marker = markerDef["marker"]
                    if marker:
                        if markerDef["marker_type"] == "intro":
                            preparedMarkers.append((marker.startTimeOffset, T(33608, "Intro"), False))
                            preparedMarkers.append((marker.endTimeOffset, T(33610, "Main"), False))

                        elif markerDef["marker_type"] == "credits":
                            creditsCounter += 1
                            if creditsCounter > 1 and getattr(marker, "final", False):
                                label = T(33635, "Final Credits")
                            else:
                                label = T(33609, "Credits") + "{}"
                            preparedMarkers.append((marker.startTimeOffset, label, True))

                # add staggered virtual markers
                #preparedMarkers.append((int(self.duration * 0.25), "25 %", False))
                #preparedMarkers.append((int(self.duration * 0.50), "50 %", False))
                #preparedMarkers.append((int(self.duration * 0.75), "75 %", False))

                credCnt = 1
                for offset, label, credits in sorted(preparedMarkers):
                    # filter intersections
                    skipMarker = False
                    for cOffset in chapOffsets:
                        if offset - MARKER_CHAPTER_OVERLAP_THRES <= cOffset <= offset + MARKER_CHAPTER_OVERLAP_THRES:
                            skipMarker = True
                            break

                    # skip marker if we're overlapping with any chapter
                    if skipMarker:
                        continue

                    bifUrl = not self.hidePreviews and self.previewImage(offset)[0] or None
                    markerOffsets.add(offset)
                    chaps.append((offset, bifUrl,
                                  label.format(" #{}".format(credCnt) if credits and creditsCounter > 1 else "")))

                    if credits:
                        credCnt += 1

            for offset, thumb, label in sorted(chaps):
                # time: the chapter's start, under its name - the row's stand-in for the seekbar's time bubble.
                # A marker's card has a preview picture: the server's until the index is in (onPreviewsReady()).
                # spoiler: the card's "hidden" placeholder (includes/osd_card_row.xml.tpl), pictures hidden.
                mli = kodigui.ManagedListItem(data_source=offset, thumbnailImage=thumb, label=label,
                                              properties={'sub': util.simplifiedTimeDisplay(offset),
                                                          'marker_preview': offset in markerOffsets and '1' or '',
                                                          'spoiler': self.hidePreviews and '1' or ''})
                items.append(mli)

        # Without chapters the row stays empty, which also leaves it unfocusable: down from the buttons goes nowhere.
        # (It used to hold 12 evenly spaced big-seek dots.)
        self.bigSeekControl.reset()
        self.bigSeekControl.addItems(items)
        self._rowPos.pop(self.BIG_SEEK_LIST_ID, None)
        self.setBoolProperty('has.chapters', bool(items))

    def updateCurrent(self, update_position_control=True, atOffset=None):
        ratio = self.trueOffset() / float(self.duration)

        w = None
        if update_position_control:
            w = int(ratio * self.SEEK_IMAGE_WIDTH)
            self.setPlayed(w)

        # update cache/buffer bar
        if util.addonSettings.playerShowBuffer and self.isDirectPlay and util.KODI_VERSION_MAJOR > 18:
            try:
                cache_pct = int(xbmc.getInfoLabel("Player.ProgressCache"))
            except ValueError:
                cache_pct = 0
            cache_w = cache_pct * self.SEEK_IMAGE_WIDTH // 100
            w = w or self._barWidths.get(self.positionControl, 0)
            self.setBarPercent(self.cacheControl, max(cache_w, w+5))

        if self.isTranscoded:
            to = atOffset if atOffset is not None else self.trueOffset()
            # the direct play times' format (the template's TIMES): no leading zero, the hour only when there is one
            self.setProperty('time.current', util.simplifiedTimeDisplay(to))
            self.setProperty('time.left', util.simplifiedTimeDisplay(self.duration - to))
            self.setProperty('time.end', self.endTimeDisplay(self.duration - to))

        # the timeline focused but not seeking: the time bubble follows playback
        if update_position_control and self.lastFocusID == self.MAIN_BUTTON_ID:
            self.updateProgress(offset=atOffset if atOffset is not None else self.trueOffset(),
                                onlyTimeIndicator=True)

    def endTimeDisplay(self, remaining):
        # the clock time playback ends at, remaining ms from now ("Ends at")
        _fmt = util.timeFormat.replace(":%S", "")

        val = time.strftime(_fmt, time.localtime(time.time() + remaining / 1000))
        if not util.padHour and val[0] == "0" and val[1] != ":":
            val = val[1:]
        return val

    def setBarPercent(self, control, w):
        """
        Fills a SEEKBAR progress control to w px along the bar. They're <reveal> progress controls
        (see the template's SEEKBAR comment) so the rounded mask clips rather than stretches:
        set a percentage, not a width. Info-less, so the value sticks.
        """
        w = max(0, min(w, self.SEEK_IMAGE_WIDTH))
        if self._barWidths.get(control) == w:
            return
        self._barWidths[control] = w

        cap = self._barCaps.get(control)
        if cap:
            # a rounded end: the fill stops BAR_CAP short and its cap's half circle ends at w
            if w >= self.BAR_CAP:
                w -= self.BAR_CAP
                cap.setPosition(w, 0)
            else:
                # within the bar's own rounded left end: that rounds it, no cap (off the bar, below the screen)
                cap.setPosition(0, 2000)
        control.setPercent(w * 100.0 / self.SEEK_IMAGE_WIDTH)

    def setPlayed(self, w):
        self.setBarPercent(self.positionControl, w)

    def doSeek(self, offset=None, settings_changed=False, skip_alt_seek_fix=False):
        self._applyingSeek = True
        self._ignoreInput = settings_changed
        offset = self.selectedOffset if offset is None else offset

        self.cancelMarkerTimerForSeek()

        self.resetSkipSteps()
        self.updateProgress(offset=offset)

        if self._seekPaused in ('seeking', 'trickplay'):
            # paused for this seek: the handler resumes once it lands (onPlayBackSeek), as after its own alternate
            # seek's pause - or, restarting a transcode, has it start playing (seek())
            self.setSeekPaused('applying')
            self.handler.unPauseAfterSeek = True

        try:
            self.handler.seek(offset, settings_changed=settings_changed, skip_alt_seek_fix=skip_alt_seek_fix)
        finally:
            self.resetSeeking()

    def startPreviews(self):
        """
        Starts this item's preview index downloads (previews.store) once it's playing - after any resume seek, so
        they stay out of start-up buffering - one per part. Called from tick(), so a second or so in; once an item.
        """
        if self._previewsStarted or not self.hasBif or self.hidePreviews or self.handler.waitingForSOS:
            return
        player = self.handler.player
        playerObject = player.playerObject
        if not playerObject or player.isExternal or not xbmc.getCondVisibility('Player.HasVideo'):
            return
        self._previewsStarted = True
        parts = []
        for part in playerObject.media.parts:
            path = part.getIndexPath("hd") or part.getIndexPath("sd")
            if path:
                parts.append((part.id, path))
        if parts:
            util.DEBUG_LOG("SeekDialog: downloading the preview index of {} part(s)", len(parts))
            previews.store.start(parts, playerObject.item.getServer(), on_ready=self.onPreviewsReady)

    def localPreview(self, offset):
        """The downloaded preview at offset (ms into the item, across its parts), or None while there isn't one."""
        playerObject = self.handler.player.playerObject
        if not playerObject:
            return None
        found = previews.part_at([(part.id, part.duration.asInt()) for part in playerObject.media.parts], offset)
        return found and previews.store.picture(*found) or None

    def _remotePreviewUrl(self, offset, scanning=False):
        if scanning:
            offset -= offset % self.SCAN_BIF_STEP
        return self.handler.player.playerObject.getBifUrl(offset)

    def previewImage(self, offset, scanning=False):
        """
        The preview picture at offset, and whether it's local: the downloaded index's (localPreview()), else one
        from the server (PlexPlayer.getBifUrl()) - a scan's at one per SCAN_BIF_STEP, so passing over the same
        stretch reuses what Kodi has fetched.
        """
        local = self.localPreview(offset)
        if local:
            return local, True
        return self._remotePreviewUrl(offset, scanning=scanning), False

    def spoilerHiding(self, video):
        """
        (hide previews, hide titles) for video (docs/spoiler-previews.md): the "No TV spoilers" options
        "Hide preview thumbnails and chapter images" (stored as blur_chapters, its name when it blurred them) and
        "No unplayed episode titles" (the OSD's episode title, and file chapters' names), for an episode they cover -
        unwatched, or not fully watched with "in progress", outside the allowed genres (SpoilersMixin.hideSpoilers()).
        Decided once an item, in setup(), so passing the watched mark mid-play reveals nothing.
        """
        previewsOpt = 'blur_chapters' in self.no_spoilers
        titlesOpt = 'no_unwatched_episode_titles' in self.no_spoilers
        if not (previewsOpt or titlesOpt):
            return False, False
        try:
            hide = self.hideSpoilers(video, use_cache=False)
        except Exception:
            # the genres can need a request; hiding is the safe way to be wrong
            util.ERROR()
            hide = video.type == 'episode'
        return previewsOpt and hide, titlesOpt and hide

    def onPreviewsReady(self):
        """A part's index is in (on its download's thread): the chapter row's marker cards, built from the server's
        pictures, switch to the downloaded ones."""
        if not self.initialized or self.hidePreviews:
            return
        for mli in self.bigSeekControl:
            if mli.getProperty('marker_preview'):
                local = self.localPreview(mli.dataSource)
                if local and mli.thumbnailImage != local:
                    mli.setThumbnailImage(local)

    def _localPreviewPeek(self, offset):
        """Non-blocking check for a downloaded preview: (special_path_or_None, index_ready)."""
        playerObject = self.handler.player.playerObject
        if not playerObject:
            return None, False
        media = getattr(playerObject, 'media', None)
        parts = getattr(media, 'parts', None)
        if not parts:
            return None, False
        found = previews.part_at([(part.id, part.duration.asInt()) for part in parts], offset)
        if not found:
            return None, False
        return previews.store.peek(*found)

    def _clearPreview(self, force=False):
        """Cancel any pending preview extraction and clear the preview image if shown."""
        with self._previewLock:
            self._previewGeneration += 1
            self._previewPending = None
            had_bif = bool(self._bifUrl)
            self._bifUrl = ''
            self._bifUpdatedAt = 0
            if force or had_bif:
                self.setProperty('bif.image', '')
            self._previewCondition.notify_all()

    def _schedulePreview(self, offset, scanning=False, delay=0.0, interval=None):
        """Coalesce preview extraction/updates onto a single background worker."""
        if self._closing:
            return
        if interval is None:
            interval = self.PREVIEW_LOCAL_INTERVAL
        ready_at = time.time() + max(0.0, delay)
        with self._previewLock:
            self._previewGeneration += 1
            self._previewPending = (self._previewGeneration, offset, scanning, ready_at, interval)
            if self._previewThread is None or not self._previewThread.is_alive():
                thread_ref = []
                thread = threading.Thread(target=self._previewLoop, args=(thread_ref,), name='SeekDialog.preview')
                thread.daemon = True
                thread_ref.append(thread)
                self._previewThread = thread
                thread.start()
            else:
                self._previewCondition.notify()

    def _previewLoop(self, thread_ref):
        my_thread = thread_ref[0] if thread_ref else None
        try:
            while not self._closing and util.MONITOR.abortRequested() is not True:
                with self._previewLock:
                    pending = self._previewPending
                    if pending is None:
                        if self._previewThread is my_thread:
                            self._previewThread = None
                        return
                    gen, offset, scanning, ready_at, interval = pending
                    if gen != self._previewGeneration or not self._seeking:
                        self._previewPending = None
                        continue
                    if self._bifUrl:
                        ready_at = max(ready_at, self._bifUpdatedAt + interval)
                    wait = ready_at - time.time()
                    if wait > 0:
                        self._previewCondition.wait(timeout=wait)
                        continue
                    self._previewPending = None

                if not self.initialized or not self.handler.player or not self.handler.player.playerObject:
                    continue
                bifUrl, _ = self.previewImage(offset, scanning=scanning)
                bifUrl = bifUrl or ''
                with self._previewLock:
                    if self._closing or gen != self._previewGeneration or not self._seeking:
                        continue
                    if bifUrl != self._bifUrl:
                        self._bifUrl = bifUrl
                        self._bifUpdatedAt = time.time() if bifUrl else 0
                        self.setProperty('bif.image', bifUrl)
        except Exception:
            util.ERROR()
        finally:
            with self._previewLock:
                if self._previewThread is my_thread:
                    self._previewThread = None

    def _updatePreview(self, offset, scanning=False):
        now = time.time()
        cached_path, has_local_index = self._localPreviewPeek(offset)
        interval = self.PREVIEW_LOCAL_INTERVAL if has_local_index else (
            self.SCAN_BIF_INTERVAL if scanning else self.PREVIEW_REMOTE_INTERVAL
        )

        if has_local_index:
            with self._previewLock:
                current_bif = self._bifUrl
                elapsed = now - self._bifUpdatedAt
                first_preview = not current_bif
                if cached_path:
                    if cached_path == current_bif:
                        self._previewGeneration += 1
                        self._previewPending = None
                        return
                    if first_preview or elapsed >= interval:
                        self._previewGeneration += 1
                        self._previewPending = None
                        self._bifUrl = cached_path
                        self._bifUpdatedAt = now
                        self.setProperty('bif.image', cached_path)
                        return
            delay = 0.0 if first_preview else max(0.0, interval - elapsed)
            self._schedulePreview(offset, scanning=scanning, delay=delay, interval=interval)
            return

        bifUrl = self._remotePreviewUrl(offset, scanning=scanning) or ''
        with self._previewLock:
            current_bif = self._bifUrl
            elapsed = now - self._bifUpdatedAt
            first_preview = not current_bif
            if bifUrl == current_bif:
                self._previewGeneration += 1
                self._previewPending = None
                return
            if first_preview or elapsed >= interval:
                self._previewGeneration += 1
                self._previewPending = None
                self._bifUrl = bifUrl
                self._bifUpdatedAt = now if bifUrl else 0
                self.setProperty('bif.image', bifUrl)
                return
        self._schedulePreview(offset, scanning=scanning, delay=max(0.0, interval - elapsed), interval=interval)

    def updateProgress(self, set_to_current=True, offset=None, onlyTimeIndicator=False, no_osd=False):
        """
        Updates the progress bars (seek and position) and the currently-selected-time-label for the current position or
        seek state on the timeline.
        :param set_to_current: if True, sets both the position bar and the seek bar to the currently selected position,
                               otherwise we're in seek mode, whereas one of both bars move relatively to the currently
                               selected position depending on the direction of the seek
        :return: None
        """
        if not all((self.initialized, self.handler.player, self.handler.player.playerObject)):
            return

        offset = offset if offset is not None else \
            self.selectedOffset if self.selectedOffset is not None else self.trueOffset()
        ratio = offset / float(self.duration)
        w = int(ratio * self.SEEK_IMAGE_WIDTH)

        current_w = int(self.offset / float(self.duration) * self.SEEK_IMAGE_WIDTH)

        # the thumbnail's left edge runs from the bar's left end to its width short of its right end
        bifx = (w - int(ratio * util.hscalei(self.BIF_WIDTH))) + self.BAR_X
        # the seek marker, centred on the bar at the point
        marker_x = self.BAR_X + w
        if marker_x != self._markerX:
            self._markerX = marker_x
            self.selectionIndicator.setPosition(marker_x, self._markerY)

        if onlyTimeIndicator:
            self._clearPreview()
            return

        if set_to_current:
            self._clearPreview()
            self.setBarPercent(self.seekbarControl, w)
            self.setPlayed(w)
        else:
            # we're seeking
            if not self.selectedOffset:
                return

            if not no_osd or (no_osd and not self.no_time_no_osd_spoilers):
                if self.hasBif and not self.hidePreviews:
                    if bifx != self._bifX:
                        self._bifX = bifx
                        self.bifImageControl.setPosition(bifx, self._bifY)
                    self._updatePreview(offset, scanning=self._scan is not None)

            # the times either side of the bar show the seek point's while seeking (the template's TIMES)
            remaining = max(0, self.duration - offset)
            for key, value in (
                ('time.seek.current', util.simplifiedTimeDisplay(offset)),
                ('time.seek.left', util.simplifiedTimeDisplay(remaining)),
                ('time.seek.end', self.endTimeDisplay(remaining)),
            ):
                if self._seekTimeProps.get(key) != value:
                    self._seekTimeProps[key] = value
                    self.setProperty(key, value)

            # the played fill (hidden while seeking, by the template) stays at the video's position for after; the
            # gold scrubber in its place runs to the seek point
            self.setPlayed(current_w)
            self.setBarPercent(self.seekbarControl, w)

    def onPlayBackResumed(self):
        util.DEBUG_LOG("SeekDialog: OnPlaybackResumed")
        if self._ignoreInput:
            self._ignoreInput = False

        # A resume from OK on the timeline or a play/pause key goes back to the video; a pause leaves the OSD up. Decided here, not where the input arrives: Kodi has usually already paused/resumed by
        # the time our onAction/onClick runs, so the player state there can't tell which it was.
        if self._playPauseInputAt and time.time() - self._playPauseInputAt < 3:
            self._playPauseInputAt = None
            if self.osdVisible():
                self.hideOSD()

        if self._seekPaused == 'trickplay':
            # Kodi's speed back to 1x on the way to a scan's pause (endTrickPlay()): not a resume, and the pause
            # that follows is the scan's
            self.setSeekPaused('seeking')
            return

        if self._seekPaused:
            # the end of a pause for seeking - no resume seek-behind for it
            self.setSeekPaused(None)
            self.idleTime = None
            self.ldTimer and self.syncTimeKeeper()
            return

        # the alt seek fix will pause during a seek and resume afterwards if necessary; in that case, don't try any
        # normal shenanigans
        if self.handler and self.handler.pausedForSeek:
            self.handler.pausedForSeek = False
            return

        self.idleTime = None
        self.ldTimer and self.syncTimeKeeper()

        if self.resumeSeekBehind and not self.resumeSeekBehindPause and (
                not self.resumeSeekBehindAfter or
                self.pausedAt and time.time() - self.pausedAt >= self.resumeSeekBehindAfter):
            self.seekBehind()

        self.pausedAt = None

    def onPlayBackPaused(self):
        util.DEBUG_LOG("SeekDialog: OnPlaybackPaused")
        # that play/pause press was a pause (onPlayBackResumed())
        self._playPauseInputAt = None

        if self._seekPaused:
            # paused for seeking: not a pause for the idle stop or the resume seek-behind
            if self._seekPaused == 'resuming':
                # the seek was abandoned before this pause came through
                self.player.control('play')
            return

        if self.handler and self.handler.seekBackTo and not self.handler.seekBackToDone:
            return

        # Need to resume the video when changing streams on CoreELEC
        if self.useAlternateSeek and self.videoPausedForAudioStreamChange:
            self.videoPausedForAudioStreamChange = False
            self.handler.player.control('play')
            return

        self.idleTime = time.time()
        if self.resumeSeekBehindPause and not self.resumeSeekBehindAfter:
            self.seekBehind()
            return

        self.pausedAt = time.time()

    # a scan ends with the playback it ran in; the rest is the PM4K OSD's
    def onPlayBackStopped(self):
        self._endScan()
        super(Modern2027SeekDialog, self).onPlayBackStopped()

    def onPlayBackEnded(self):
        self._endScan()
        super(Modern2027SeekDialog, self).onPlayBackEnded()

    def onPlayBackFailed(self):
        self._endScan()
        super(Modern2027SeekDialog, self).onPlayBackFailed()

    def _setupHead(self, keepMarkerDef):
        if not keepMarkerDef:
            # a new item, not a transcode's seek restarting this one; before the title lines use it
            self.hidePreviews, self.hideTitles = self.spoilerHiding(self.player.video)
        # a new video: its playing item moved, so the play queue row is rebuilt on the next button focus
        self._queueRowStale = True

    def _showSeekStep(self, auto_seek):
        # A dedicated Step Forward/Back key can start a timeline seek without pressing OK first.
        if not self._seekingWithoutOSD:
            self.setProperty('timeline.active', '1')
        # after updateProgress(): the seek look and the seek point's times show with this step's values
        self.setProperty('button.seek', '1')
        self.beginSeeking()
        if auto_seek:
            self.resetAutoSeekTimer()

    def _hideTitle(self):
        return self.hideTitles

    def _setupTail(self, duration, keepMarkerDef):
        self.setSeekPaused(None)
        if not keepMarkerDef:
            # a new item, not a transcode's seek restarting this one: the last one's previews go, its own are
            # downloaded once it's playing (tick())
            previews.store.clear()
            self._previewsStarted = False
        if self.initialized:
            self.updateInlineLayout()

    # Caught, not let out: what follows a wait resumes playback, which a failed wait (an empty progress label, say)
    # would otherwise leave paused. Both run from the player's tick.
    def _bufferWaitLoop(self, bc, waitMax, sensibleBufferPerc):
        try:
            return super(Modern2027SeekDialog, self)._bufferWaitLoop(bc, waitMax, sensibleBufferPerc)
        except Exception:
            util.ERROR('SeekDialog.buffer: waiting for the buffer failed')
            return 0

    def _bufferWaitInsufficient(self, bc, wait):
        try:
            super(Modern2027SeekDialog, self)._bufferWaitInsufficient(bc, wait)
        except Exception:
            util.ERROR('SeekDialog.buffer: waiting failed')

    def _subtitlesSet(self):
        # What's on screen now is the baseline videoSettingsHaveChanged() compares with: set from anywhere but a
        # settings change (a download, the subtitle keys, auto-sync), it was left behind - then choosing what it had
        # been (Off, after a download into a video that had none) looked like no change, and nothing turned it off.
        self.initialSubtitleStream = self.currentSubtitleStream()

    def _lanConnection(self, video):
        # the server the video plays from, not the one selected
        return video.server.anyLANConnection

    def _idleClockHeld(self):
        # not paused for a scan: one can run a while with no key pressed
        return bool(self._seekPaused or self._scan)

    def _closePlaylistDialog(self):
        pass

    def tick(self, offset=None, waitForBuffer=False):
        """
        Called ~1/s; can be wildly inaccurate.
        """
        if self.handler and self.handler.player and self.handler.player.isExternal:
            return

        # we might be called with an offset for seekOnStart even before we're initialized (onFirstInit)
        # in that case, skip all functionality and just seekOnStart
        if (not offset and not self.initialized) or self._ignoreTick:
            return

        if self.initialized:
            self.startPreviews()
            if waitForBuffer:
                cont = self.waitForBuffer()
                if not cont:
                    return

            if (self.pausedAt and self.resumeSeekBehindPause and
                    time.time() - self.pausedAt >= self.resumeSeekBehindAfter):
                self.seekBehind()
                self.pausedAt = None
                return

            # Where playback is, before the markers are chosen from it below: a seek reports where it
            # was asked to go, and playback can land earlier, on a keyframe. From pannal/plex-for-kodi.
            try:
                self.offset = offset or int(self.handler.player.getTime() * 1000)
            except RuntimeError:  # Playback has stopped
                self.resetSeeking()
                return

            if self.player.playState == self.player.STATE_PLAYING:
                self.idleTime = None

            if self._seekPaused in ('applying', 'resuming') and time.time() - self._seekPausedAt > 5:
                # a pause for seeking that never ended - a seek too small to make (alternate seek) doesn't report
                # landing, so the handler never resumed: resume here
                util.DEBUG_LOG("SeekDialog: Seek pause never ended ({}), resuming", self._seekPaused)
                self.setSeekPaused(None)
                if self.handler.unPauseAfterSeek:
                    self.handler.unPauseAfterSeek = False
                    if self.player.playState == self.player.STATE_PAUSED:
                        self.setSeekPaused('resuming')
                        self.player.control('play')

            # invisibly sync low-drift timer to current playback every X seconds, as Player.getTime() can be wildly off
            if self.ldTimer and not self.osdVisible() and self.timeKeeper and self.timeKeeper.ticks >= 60:
                self.syncTimeKeeper()

            cancelTick = False
            # don't auto skip while we're initializing and waiting for the handler to seek on start.
            # Evaluate markers at the real playhead, not at an uncommitted seek preview position.
            if (offset is None and not self.handler.seekOnStart and not self.handler.waitingForSOS
                    and not self.handler.seekBackTo
                    and self.player.playState in (self.player.STATE_PLAYING, self.player.STATE_PAUSED)):
                cancelTick = self.displayMarkers()

            if cancelTick:
                return

            if xbmc.getCondVisibility('Window.IsActive(busydialog) + !Player.Caching'):
                util.DEBUG_LOG('SeekDialog: Possible stuck busy dialog - closing')
                xbmc.executebuiltin('Dialog.Close(busydialog,1)')

            if not self.hasDialog and self.osdVisible():
                # follow playback into the next chapter while the rows are out of sight
                self.syncRows()

                t = time.time()
                # Keep the OSD open while an uncommitted seek or scan is awaiting confirmation (or an auto-seek is due).
                pendingSeek = self._delayedSeekTimeout or self.autoSeekTimeout
                if (self.timeout is not None and t > self.timeout and (not pendingSeek or pendingSeek < self.timeout < t)
                        and not self._seeking and not self._scan):
                    xbmc.executebuiltin('Dialog.Close(videoosd,true)')
                    xbmc.executebuiltin('Dialog.Close(seekbar,true)')
                    if not xbmc.getCondVisibility('Window.IsActive(videoosd) | Player.Rewinding | Player.Forwarding'):
                        self.hideOSD()

        if offset or self.initialized:
            if not self.initialized:
                # not initialized yet (seekOnStart, onFirstInit()): read above when it is
                self.offset = offset

            autoSeekDue = bool(self.autoSeekTimeout and time.time() >= self.autoSeekTimeout)
            if offset or autoSeekDue:
                if offset or self.offset != self.selectedOffset:
                    if (not self.useAlternateSeek or
                            (((self.selectedOffset and abs(self.selectedOffset - self.offset) >= util.addonSettings.altseekValidSeekWindow)
                              or not self.selectedOffset) and not self.handler.waitingForSOS and not self.handler.seekBackTo)):
                        util.DEBUG_LOG("SeekDialog: Tick: Seek: {}, {}, {}", self.offset, self.selectedOffset, util.addonSettings.altseekValidSeekWindow)
                        self.resetAutoSeekTimer(None)
                        self.doSeek()
                        return True
                    elif autoSeekDue and not self.handler.waitingForSOS and not self.handler.seekBackTo:
                        self.resetSeeking()
                        self.updateCurrent()
                elif autoSeekDue:
                    self.resetSeeking()
                    self.updateCurrent()

            if self.isDirectPlay or not self.ldTimer:
                self.updateCurrent(update_position_control=not self._seeking and not self._applyingSeek)

    def _focusProgrammatic(self, controlID):
        """Move focus from Python without counting the resulting onFocus() as a user D-pad arrival."""
        self._programmaticFocusID = controlID
        self.setFocusId(controlID)

    def _seekReturnTarget(self):
        """Previous inline button to return to when Back exits the seekbar, falling back to Play/Pause if hidden."""
        target = self._seekReturnFocusID
        optional_props = {
            self.PREV_BUTTON_ID: 'nav.previous',
            self.NEXT_BUTTON_ID: 'nav.next',
            self.VS10_BUTTON_ID: 'nav.vs10',
            self.SUBTITLE_BUTTON_ID: 'nav.quick_subtitles',
        }
        prop = optional_props.get(target)
        if prop and not self.getProperty(prop):
            return self.PLAY_PAUSE_BUTTON_ID
        return target or self.PLAY_PAUSE_BUTTON_ID

    def showOSD(self, focusButton=True):
        self._seekReturnFocusID = None
        self.setProperty('show.OSD', '1')
        self._updateOSDSignal()
        xbmc.executebuiltin('Dialog.Close(videoosd,true)')
        if xbmc.getCondVisibility('Player.showinfo'):
            xbmc.executebuiltin('Action(Info)')

        if focusButton:
            # Left/Right traverse the whole bar until OK selects the timeline. Down opens chapters/queue.
            self.setProperty('timeline.active', '')
            self._focusProgrammatic(self.PLAY_PAUSE_BUTTON_ID)

    def hideOSD(self, skipMarkerFocus=False, closing=False):
        self._seekReturnFocusID = None
        self._clearSeekThrottle()
        self.setProperty('timeline.active', '')
        super(Modern2027SeekDialog, self).hideOSD(skipMarkerFocus=skipMarkerFocus, closing=closing)
