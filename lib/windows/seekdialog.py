# coding=utf-8
from __future__ import absolute_import

import re
import threading
import time
from collections import OrderedDict

from kodi_six import xbmc
from kodi_six import xbmcgui

from plexnet import plexapp
from plexnet.util import AttributeDict
from plexnet.exceptions import ServerNotOwned, NotFound
from plexnet.videosession import VideoSessionInfo, ATTRIBUTE_TYPES as SESSION_ATTRIBUTE_TYPES
from six.moves import range

import lib.cache
from lib import menu_colors, util
from lib.kodijsonrpc import builtin
from lib.util import T
from lib.language_util import getNativeLanguages
from lib.osd import markerNeedsOSD
from . import busy
from . import dropdown
from . import kodigui
from . import windowutils
from . import playersettings
from . import optionsdialog
from .mixins.spoilers import SpoilersMixin
from .mixins.subtitledl import PlexSubtitleDownloadMixin

KEY_MOVE_SET = frozenset(
    (
        xbmcgui.ACTION_MOVE_LEFT,
        xbmcgui.ACTION_MOVE_RIGHT,
        xbmcgui.ACTION_MOVE_UP,
        xbmcgui.ACTION_MOVE_DOWN
    )
)

KEY_STEP_SEEK_SET = frozenset(
    (
        xbmcgui.ACTION_MOVE_LEFT,
        xbmcgui.ACTION_MOVE_RIGHT,
        xbmcgui.ACTION_STEP_FORWARD,
        xbmcgui.ACTION_STEP_BACK
    )
)

MARKERS = OrderedDict([
    ("intro", {
        "marker": None,
        "name": T(32495, 'Skip intro'),
        "autoSkipName": T(32800, 'Skipping intro'),
        "overrideStartOff": None,
        "countdown": None,
        "countdown_initial": None,
        "skipped": False,
        "hidden": False,

        # attrs
        "markerAutoSkip": "autoSkipIntro",
        "markerAutoSkipped": False,
        "markerAutoSkipShownTimer": "_introSkipShownStarted",
        "markerSkipBtnTimeout": "skipIntroButtonTimeout",
    }),
    ("credits", {
        "marker": None,
        "name": T(32496, 'Skip credits'),
        "autoSkipName": T(32801, 'Skipping credits'),
        "overrideStartOff": None,
        "countdown": None,
        "countdown_initial": None,
        "skipped": False,
        "hidden": False,

        "markerAutoSkip": "autoSkipCredits",
        "markerAutoSkipped": False,
        "markerAutoSkipShownTimer": "_creditsSkipShownStarted",
        "markerSkipBtnTimeout": "skipCreditsButtonTimeout"
    }),
    # Silo's recap and next-episode preview markers (decision D16): a recap follows the intro's auto-skip setting
    # and button, a preview the credits'
    ("recap", {
        "marker": None,
        "name": T(35253, 'Skip recap'),
        "autoSkipName": T(35254, 'Skipping recap'),
        "overrideStartOff": None,
        "countdown": None,
        "countdown_initial": None,
        "skipped": False,
        "hidden": False,

        "markerAutoSkip": "autoSkipIntro",
        "markerAutoSkipped": False,
        "markerAutoSkipShownTimer": "_introSkipShownStarted",
        "markerSkipBtnTimeout": "skipIntroButtonTimeout",
    }),
    ("preview", {
        "marker": None,
        "name": T(35255, 'Skip preview'),
        "autoSkipName": T(35256, 'Skipping preview'),
        "overrideStartOff": None,
        "countdown": None,
        "countdown_initial": None,
        "skipped": False,
        "hidden": False,

        "markerAutoSkip": "autoSkipCredits",
        "markerAutoSkipped": False,
        "markerAutoSkipShownTimer": "_creditsSkipShownStarted",
        "markerSkipBtnTimeout": "skipCreditsButtonTimeout"
    }),
])

# a dialog's marker lock is made on first use, by the player's tick or the GUI's onAction: one lock for both
_MARKER_LOCK_GUARD = threading.Lock()


class Marker(AttributeDict):
    pass


FINAL_MARKER_NEGOFF = 3000
MARKER_SHOW_NEGOFF = 3000
MARKER_OFF = 500
MARKER_CHAPTER_OVERLAP_THRES = 30000  # 30 seconds
MARKER_END_JUMP_OFF = 1000


class SeekDialog(kodigui.BaseDialog, windowutils.GoHomeMixin, PlexSubtitleDownloadMixin):
    """
    fixme: This is a convoluted mess.
    """

    xmlFile = 'script-plex-seek_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    MAIN_BUTTON_ID = 100
    SEEK_IMAGE_ID = 200
    POSITION_IMAGE_ID = 201
    SELECTION_INDICATOR = 202
    SELECTION_INDICATOR_GROUP = 203
    SELECTION_INDICATOR_IMAGE = 204
    SELECTION_INDICATOR_TEXT = 205
    CACHE_IMAGE_ID = 206
    BIF_IMAGE_ID = 300
    SEEK_IMAGE_WIDTH = 1920

    REPEAT_BUTTON_ID = 401
    SHUFFLE_BUTTON_ID = 402
    SETTINGS_BUTTON_ID = 403
    PREV_BUTTON_ID = 404
    SKIP_BACK_BUTTON_ID = 405
    PLAY_PAUSE_BUTTON_ID = 406
    STOP_BUTTON_ID = 407
    SKIP_FORWARD_BUTTON_ID = 408
    NEXT_BUTTON_ID = 409
    PLAYLIST_BUTTON_ID = 410
    OPTIONS_BUTTON_ID = 411
    SUBTITLE_BUTTON_ID = 412
    VS10_BUTTON_ID = 413

    BIG_SEEK_GROUP_ID = 500
    BIG_SEEK_LIST_ID = 501

    SKIP_MARKER_BUTTON_ID = 791
    NO_OSD_BUTTON_ID = 800

    BAR_X = 0
    BAR_Y = 921
    BAR_RIGHT = 1920
    BAR_BOTTOM = 969

    NAVBAR_BTN_SIZE = 60

    HIDE_DELAY = 4  # This uses the Cron tick so is +/- 1 second accurate
    OSD_HIDE_ANIMATION_DURATION = 0.2
    OSD_HIDE_ACTION_THRESHOLD = 0.5
    SKIP_STEPS = {"negative": [-10000], "positive": [30000]}
    _resetMarkersOnExit = False
    _restartMarkerTimerOnOSD = False

    def __init__(self, *args, **kwargs):
        super(SeekDialog, self).__init__(*args, **kwargs)
        PlexSubtitleDownloadMixin.__init__(self, *args, **kwargs)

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
        self.bigSeekOffset = 0
        self.bigSeekChanged = False  # attention, with chapters this can become an integer for the True state
        self.title = ''
        self.title2 = ''
        self.fromSeek = 0
        self.initialized = False
        self.playlistDialog = None
        self.timeout = None
        self.autoSeekTimeout = None
        self.hasDialog = False
        self.lastFocusID = None
        self.previousFocusID = None
        self.playlistDialogVisible = False
        self.forceNextTimeAsChapter = False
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
        self._lastAction = None
        self.lastTimelineResponse = None
        self._terminated = False
        self._ignoreInput = False
        self._ignoreTick = False
        self._abortBufferWait = False
        self._playerDebugActive = False
        self._playerNativePPIActive = False
        self._item_states = {}
        self.no_spoilers = util.getSetting('no_episode_spoilers4')
        self.no_time_no_osd_spoilers = util.getSetting('no_osd_time_spoilers')
        self.clientLikePlex = util.getSetting('player_official')
        self.fastPauseResume = self.clientLikePlex and util.getUserSetting('fast_pause_resume', []) or []

        self._videoBelowOneHour = False
        self.timeFmtKodi = util.timeFormatKN
        self.waitingForBuffer = False
        self.lastSubtitleNavAction = "forward"
        self.subtitleButtonLeft = 0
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

    @property
    def player(self):
        return self.handler.player

    def timelineResponseCallback(self, **kwargs):
        if self._timelineServer is None:
            return
        response = kwargs.get("response")
        self.lastTimelineResponse = response.getBodyXml()

    def streamTerminatedCallback(self, **kwargs):
        # Server killed the stream (admin stop, plan/concurrent limit, server
        # shutdown, ...). Capture progress, suppress next-episode/post-play, stop
        # playback immediately instead of waiting for the buffer to drain, and tell
        # the user why.
        if self._timelineServer is None or self._terminated:
            return
        self._terminated = True

        code = kwargs.get("code")
        reason = kwargs.get("reason") or util.T(32330, "Message")
        util.LOG("SeekDialog: stream terminated by server (code={0}, reason={1})",
                 code, reason)

        offset = None
        try:
            if self.handler and self.handler.player:
                pt = self.handler.player.getTime()
                if pt is not None:
                    offset = int(pt * 1000)
        except Exception:
            offset = None
        if offset is None:
            try:
                offset = self.trueOffset()
            except Exception:
                offset = 0

        # Final timeline event with current playhead so PMS records progress.
        try:
            self.sendTimeline(state=self.player.STATE_STOPPED, t=offset)
        except Exception:
            util.ERROR()

        # Suppress next-up / post-play.
        if self.handler:
            self.handler.terminated = True
            self.handler.skipPostPlay = True
            self.handler.stoppedManually = True

        self._ignoreTick = True
        self._ignoreInput = True

        # Stop the Kodi player; we don't wait for the buffer to drain.
        try:
            if self.handler and self.handler.player:
                self.handler.player.stop()
        except Exception:
            util.ERROR()

        try:
            util.showNotification(reason, time_ms=8000,
                                  header=util.T(35003, 'Stream Stopped by Server'))
        except Exception:
            util.ERROR()

    def resetTimeout(self, fast=False):
        if not fast and self._hideDelay <= 0:
            self.timeout = None
            return
        delay = (min(0.5, self._hideDelay) if self._hideDelay > 0 else 0.5) if fast else self._hideDelay
        self.timeout = time.time() + delay

    def resetAutoSeekTimer(self, value="not_set"):
        self.autoSeekTimeout = value if value != "not_set" else time.time() + self._autoSeekDelay

    def resetSeeking(self):
        self._seeking = False
        self._seekingWithoutOSD = False
        self._delayedSeekTimeout = None
        self._applyingSeek = False
        self.bigSeekChanged = False
        self.selectedOffset = None
        self.forceNextTimeAsChapter = False
        self._navigatedViaMarkerOrChapter = False
        self.setProperty('show.chapters', '')
        self.setProperty('button.seek', '')
        self.setProperty('marker.countdown', '')
        self.resetAutoSeekTimer(None)
        self.resetSkipSteps()

    def _getMarkerLock(self):
        lock = getattr(self, '_markerLock', None)
        if lock is None:
            with _MARKER_LOCK_GUARD:
                lock = getattr(self, '_markerLock', None)
                if lock is None:
                    lock = self._markerLock = threading.RLock()
        return lock

    def resetMarkerStates(self):
        with self._getMarkerLock():
            self.setProperty('show.markerSkip', '')
            self.setProperty('show.markerSkip_OSDOnly', '')
            self.setProperty('marker.autoSkip', '')
            self.setProperty('marker.countdown', '')
            self.setProperty('skipMarkerName', '')

            self._introSkipShownStarted = None
            self._introAutoSkipped = False
            self._creditsSkipShownStarted = None
            self._currentMarker = None
            self._creditsAutoSkipped = False
            self.markers = None
        self._updateOSDSignal()

    @property
    def DPPlayerOffset(self):
        if self.isDirectPlay and self.handler.player and self.handler.player.playerObject:
            return self.handler.player.playerObject.startOffset * 1000
        return 0

    def trueOffset(self):
        if self.isDirectPlay:
            return self.DPPlayerOffset + (self.offset if self.offset is not None else 0)
        else:
            return self.baseOffset + (self.offset if self.offset is not None else 0)

    @property
    def markers(self):
        if not self._enableMarkerSkip:
            return []

        if self._markers is None:
            if hasattr(self.handler.player.video, "markers"):
                markers = []

                for m in self.handler.player.video.markers:
                    if m.type in MARKERS:
                        # normalize markers and properties as we modify them later on
                        final = m.final.asBool()
                        sto = m.startTimeOffset.asInt()
                        marker = Marker({
                            "id": m.id.asInt(),
                            "final": final,
                            "type": str(m.type),
                            "title": "{}@{}{}".format(m.type, m.startTimeOffset.asInt(), final and ",final" or ""),
                            "startTimeOffset": sto,
                            "endTimeOffset": m.endTimeOffset.asInt()
                        })

                        # skip completely bad markers
                        if marker.startTimeOffset > self.duration:
                            continue

                        # skip intro markers that are too late (counted from the start of the playing part)
                        partStart = getattr(self.handler.player.playerObject, "startOffset", 0) * 1000
                        if (marker.type == "intro"
                                and marker.startTimeOffset - partStart > util.addonSettings.introMarkerMaxOffset * 1000):
                            util.DEBUG_LOG("Throwing away intro marker {}, as its start time offset is bigger than the"
                                           " configured maximum", marker)
                            continue

                        m = MARKERS[marker.type].copy()
                        m["marker"] = marker
                        m["marker_type"] = marker.type
                        markers.append(m)

                self._markers = markers
                util.DEBUG_LOG("Got markers: {}", lambda: list(_m["marker"] for _m in markers))
            else:
                self._markers = []

        return self._markers

    @markers.setter
    def markers(self, val):
        self._markers = val

    def getCurrentMarkerDef(self, offset=None):
        """
        Show intro/credits skip button at current time
        """

        if not self.markers:
            return

        off = offset if offset is not None else self.trueOffset()

        for markerDef in self.markers:
            marker = markerDef["marker"]
            if marker:
                startTimeOffset = marker.startTimeOffset

                # marker display wanted?
                if (not self.showSkipIntro and markerDef["marker_type"] == "intro") or \
                        (not self.showSkipCredits and markerDef["marker_type"] == "credits"):
                    continue

                # show intro skip early? (only if intro is during the first X minutes)
                if self.showIntroSkipEarly and markerDef["marker_type"] == "intro" and \
                        startTimeOffset <= util.addonSettings.skipIntroButtonShowEarlyThreshold2 * 1000:
                    startTimeOffset = 0
                    markerDef["overrideStartOff"] = 0

                # fix markers with a bad endTimeOffset
                if marker.endTimeOffset > self.duration:
                    marker.endTimeOffset = self.duration
                    util.DEBUG_LOG("Fixing marker endTimeOffset for: {}", marker)

                markerEndNegoff = FINAL_MARKER_NEGOFF if getattr(markerDef["marker"], "final", False) else 0

                if startTimeOffset - MARKER_SHOW_NEGOFF <= off < marker.endTimeOffset - markerEndNegoff:

                    return markerDef

    def onFirstInit(self):
        try:
            self._onFirstInit()
        except RuntimeError:
            util.ERROR(hide_tb=True)
            self.started = False
        except AttributeError:
            self.started = False
            # early exit probably during dialog setup
            self.handler.player._ignorePlaybackFailure = True
            self.stop()

    def _onFirstInit(self):
        util.DEBUG_LOG("SeekDialog: onFirstInit")
        self.resetTimeout()
        self.setProperty('skipMarkerName', T(32495, 'Skip intro'))
        self.bigSeekHideTimer = kodigui.PropertyTimer(self, 0.5, 'hide.bigseek')

        if self.handler.playlist:
            self.handler.playlist.on('change', self.updateProperties)
            self.handler.playlist.on('current.changed', self.updateProperties)

        self.seekbarControl = self.getControl(self.SEEK_IMAGE_ID)
        self.positionControl = self.getControl(self.POSITION_IMAGE_ID)
        self.cacheControl = self.getControl(self.CACHE_IMAGE_ID)
        self.bifImageControl = self.getControl(self.BIF_IMAGE_ID)
        self.selectionIndicator = self.getControl(self.SELECTION_INDICATOR)
        self.selectionIndicatorImage = self.getControl(self.SELECTION_INDICATOR_IMAGE)
        self.selectionIndicatorText = self.getControl(self.SELECTION_INDICATOR_TEXT)
        self.selectionIndicatorGroup = self.getControl(self.SELECTION_INDICATOR_GROUP)
        self.selectionBox = self.getControl(203)
        self.bigSeekControl = kodigui.ManagedControlList(self, self.BIG_SEEK_LIST_ID, 12)
        self.bigSeekGroupControl = self.getControl(self.BIG_SEEK_GROUP_ID)
        cls = type(self)
        self.BAR_X = util.hxi(cls.BAR_X)
        self.BAR_RIGHT = util.hxi(cls.BAR_RIGHT)
        self.SEEK_IMAGE_WIDTH = util.hscalei(cls.SEEK_IMAGE_WIDTH)
        self.initialized = True

        button_defaults = ['subtitle_downloads', 'skip_intro', 'skip_credits'] + \
            (['video_show_vs10'] if util.CE_VS10 else [])
        button_settings = util.getUserSetting('player_show_buttons', button_defaults)
        showQuickSubs = 'subtitle_downloads' in button_settings
        showRepeat = 'video_show_repeat' in button_settings
        showFfwdRwd = 'video_show_ffwdrwd' in button_settings
        showShuffle = 'video_show_shuffle' in button_settings
        self.showSkipIntro = 'skip_intro' in button_settings
        self.showSkipCredits = 'skip_credits' in button_settings
        self.setBoolProperty('nav.quick_subtitles', showQuickSubs)
        self.setBoolProperty('nav.repeat', showRepeat)
        self.setBoolProperty('nav.ffwdrwd', showFfwdRwd)
        self.setBoolProperty('nav.shuffle', showShuffle)
        # VS10 mode switcher: show on CoreELEC Amlogic builds (U3k, avdvplus, p3i, CPM) if not hidden by user
        showVS10 = 'video_show_vs10' in button_settings
        self.setBoolProperty('nav.vs10', util.CE_VS10 and showVS10)
        navPlaylist = util.getSetting('video_show_playlist')
        self.setBoolProperty('nav.playlist', (navPlaylist == "eponly" and
                                              ((self.player.video and self.player.video.type == 'episode') or (self.handler and self.handler.playlist))) or
                             navPlaylist == "always")

        if not self.getProperty('nav.playlist'):
            self.subtitleButtonLeft += self.NAVBAR_BTN_SIZE

        navPrevNext = util.getSetting('video_show_prevnext')
        self.setBoolProperty('nav.prevnext', (navPrevNext == "eponly" and
                                              ((self.player.video and self.player.video.type == 'episode') or (self.handler and self.handler.playlist))) or
                             navPrevNext == "always")

        if showQuickSubs:
            self.subtitleButtonLeft += self.NAVBAR_BTN_SIZE * len(
                list(x for x in (showRepeat, showFfwdRwd, showShuffle) if not x))

        self.updateProperties()
        self.updateChapters()
        self.videoSettingsHaveChanged()
        self.update()

        self.setBoolProperty("initialized", True)

    def onReInit(self):
        util.DEBUG_LOG("SeekDialog: onReInit")
        self.lastTimelineResponse = None
        self._terminated = False
        self._lastAction = None
        self._ignoreTick = False
        self.waitingForBuffer = False
        self._abortBufferWait = False

        self.resetTimeout()
        self.resetSeeking()
        self.updateProperties()
        self.updateChapters()
        self.videoSettingsHaveChanged()
        self.updateProgress()
        self.setBoolProperty("initialized", True)

    def sameMarkerPart(self, meta):
        # Continuing a multipart video uses the seek path. Only a seek within
        # the same part may retain its marker definitions and cancelled timers.
        start = getattr(meta, 'startOffset', None)
        if start is None:
            player = getattr(self.handler.player, 'playerObject', None)
            start = getattr(player, 'startOffset', 0)
        previous = getattr(self, '_markerPartStart', 0)
        self._markerPartStart = start
        return previous == start

    def reuseDialog(self):
        # in case of a reused handler/dialog (consecutive playback), onFirstInit and onReInit won't be called;
        # setup() will reset certain assumptions, set them here
        self.setBoolProperty("initialized", True)

    def _setupHead(self, keepMarkerDef):
        """First in setup(): the navbar's room for the subtitle button."""
        if not self.getProperty('nav.playlist'):
            self.subtitleButtonLeft += self.NAVBAR_BTN_SIZE

        if not self.getProperty('nav.prevnext'):
            self.subtitleButtonLeft += self.NAVBAR_BTN_SIZE

    def _hideTitle(self):
        return (self.player.video.type == 'episode'
                and 'no_unwatched_episode_titles' in (self.no_spoilers or ()))

    def setTitleLines(self):
        """The title lines the OSD shows; the PM4K OSD's skin has its own."""

    def _setupTail(self, duration, keepMarkerDef):
        """Last in setup(), before the dialog is reused or updated: what depends on the video's length."""
        self._videoBelowOneHour = duration / 3600000 < 1
        if self._videoBelowOneHour:
            self.timeFmtKodi = self.timeFmtKodi.replace("hh:", "")

    def setup(self, duration, meta, offset=0, bif_url=None, title='', title2='', chapters=None, keepMarkerDef=False,
              reused=False):
        """
        this is called by our handler and occurs earlier than onFirstInit.
        """
        keepMarkerDef = self.sameMarkerPart(meta) and keepMarkerDef
        util.DEBUG_LOG("SeekDialog: setup, keepMarkerDef={}, offset={}", keepMarkerDef, offset)
        self._duration = duration
        self.title = title
        self.title2 = title2
        self.chapters = chapters or []
        self._setupHead(keepMarkerDef)
        self.isDirectPlay = not meta.isTranscoded
        self.isTranscoded = not self.isDirectPlay
        self.setProperty('video.title', title)
        self.setProperty('is.show', (self.player.video.type == 'episode') and '1' or '')
        # set spoiler-relevant properties immediately; updateProperties() only runs after the window has rendered
        # (fresh dialog) or possibly never (reused dialog without a playlist), which would briefly - or permanently -
        # leak the episode title/times with the previous or empty property state (#279)
        self.setBoolProperty('hide.title', self._hideTitle())
        self.setBoolProperty('no.osd.hide_info', self.no_time_no_osd_spoilers)
        self.setProperty('ep.year', (self.player.video.type == 'episode') and self.player.video.year or '')
        self.setTitleLines()
        self.setProperty('has.playlist', self.handler.playlist and '1' or '')
        self.setProperty('shuffled', (self.handler.playlist and self.handler.playlist.isShuffled) and '1' or '')
        self.setProperty('show.buffer', (util.addonSettings.playerShowBuffer and self.isDirectPlay) and '1' or '')
        self.setProperty('theme', 'modern')
        self.setBoolProperty("initialized", False)

        self.killTimeKeeper()

        self.playbackTime = 0

        try:
            if self.player.video.type == 'episode':
                pbs = self.player.video.playbackSettings
                util.DEBUG_LOG("Playback settings for {}: {}", self.player.video.ratingKey, pbs)

                self.bingeMode = pbs.binge_mode
                self.handler.inBingeMode = self.bingeMode

                # don't auto skip intro when on binge mode on the first episode of a season
                firstEp = self.player.video.index == '1'

                if self.isDirectPlay or util.getUserSetting('auto_skip_in_transcode', True):
                    self.autoSkipIntro = (self.bingeMode and not firstEp) or pbs.auto_skip_intro
                    self.autoSkipCredits = self.bingeMode or pbs.auto_skip_credits

                self.showIntroSkipEarly = self.bingeMode or pbs.show_intro_skip_early
                self.handler.skipPostPlay = self.skipPostPlay = (self.bingeMode or pbs.skip_post_play_tv)

            # in transcoded scenarios, when seeking, keep previous marker states, as the video restarts
            if not keepMarkerDef:
                self.resetMarkerStates()
        except IndexError:
            self.doClose(delete=True)
            raise util.NoDataException

        self.showChapters = util.getUserSetting('show_chapters', True) and (
                bool(chapters) or (util.getUserSetting('virtual_chapters', True) and bool(self.markers)))
        self.setProperty('has.chapters', self.showChapters and '1' or '')

        self.baseOffset = offset
        self.offset = 0
        self.idleTime = None
        self.lastSubtitleNavAction = "forward"
        self._ignoreTick = False
        self._ignoreInput = False
        self.bifURL = bif_url
        self.hasBif = bool(self.bifURL)
        self._setupTail(duration, keepMarkerDef)

        if self.hasBif:
            self.baseURL = re.sub(r'/\d+\?', '/{0}?', self.bifURL)

        if reused:
            self.reuseDialog()
        self.update()

    def update(self, offset=None, from_seek=False):
        if from_seek:
            self.fromSeek = time.time()
        else:
            if time.time() - self.fromSeek > 0.5:
                self.fromSeek = 0

        if offset is not None:
            self.offset = offset
            self.selectedOffset = self.trueOffset()

        self.updateProgress()

    def closeWithCommand(self, command):
        self.exitCommand = command
        self.stop()

    def onAction(self, action):
        if kodigui.forwardSelectDialogAction(action):
            return

        try:
            self.resetTimeout()

            controlID = self.getFocusId()
            self.idleTime = None
            # user input means someone's actually watching
            util.MONITOR.tv_standby = False

            lastAction = self._lastAction
            lastActionID = self._lastAction[0] if self._lastAction else None
            self._lastAction = currentAction = (action.getId(), controlID)

            cancelActions = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP)


            if not self._ignoreInput:
                if action.getId() in KEY_MOVE_SET:
                    self.setProperty('mouse.mode', '')
                    if not controlID:
                        self.setBigSeekShift()
                        self.setFocusId(400)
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

                if action in (xbmcgui.ACTION_PAUSE, xbmcgui.ACTION_PLAYER_PLAY, xbmcgui.ACTION_PLAYER_PLAYPAUSE) and \
                        self.player.playState == self.player.STATE_PLAYING:
                    self.hideOSD()

                if action == xbmcgui.ACTION_CONTEXT_MENU or (self.getProperty('show.PPI') and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT)):
                    if self.getProperty('show.PPI') and not self._playerDebugActive and not self._playerNativePPIActive:
                        if action == xbmcgui.ACTION_MOVE_LEFT:
                            self.showPPIDialog(real_ppi=True, debug=True)
                        else:
                            self.showPPIDialog(real_ppi=True)
                        return
                if self._playerNativePPIActive and action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
                    self._playerNativePPIActive = False

                passThroughMain = False
                if controlID == self.SKIP_MARKER_BUTTON_ID:
                    if action == xbmcgui.ACTION_SELECT_ITEM:
                        return self._selectCurrentMarker()
                    elif action == xbmcgui.ACTION_MOVE_DOWN:
                        self.setProperty('show.markerSkip_OSDOnly', '1')
                        self.showOSD()
                    elif action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_STEP_FORWARD, xbmcgui.ACTION_MOVE_LEFT,
                                    xbmcgui.ACTION_STEP_BACK):
                        # allow no-OSD-seeking with intro skip button shown
                        passThroughMain = True
                    elif action == xbmcgui.ACTION_MOVE_UP and self.osdVisible() and self.showChapters:
                        self.setProperty('show.chapters', '1')
                        self.setFocusId(self.BIG_SEEK_LIST_ID)
                        return
                    elif action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
                        if self._handleSkipMarkerBack():
                            return

                if controlID == self.MAIN_BUTTON_ID:
                    # we're seeking from the timeline with the OSD open - do an actual timeline seek

                    # ignore seek actions for a split second when the OSD is hiding or was hiding
                    if (action.getId() in KEY_MOVE_SET and self._osdHideAnimationTimeout and
                            self._osdHideAnimationTimeout + self.OSD_HIDE_ACTION_THRESHOLD >= time.time()):
                        return

                    if action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_STEP_FORWARD):
                        if self.handler.waitingForSOS:
                            util.DEBUG_LOG("SeekDialog: Ignoring seek action as we're waiting for SOS")
                            return
                        self.setProperty('show.chapters', '')
                        if self.useDynamicStepsForTimeline:
                            return self.skipForward()
                        return self.seekByOffset(10000, auto_seek=self.useAutoSeek)

                    elif action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_STEP_BACK):
                        if self.handler.waitingForSOS:
                            util.DEBUG_LOG("SeekDialog: Ignoring seek action as we're waiting for SOS")
                            return
                        self.setProperty('show.chapters', '')
                        if self.useDynamicStepsForTimeline:
                            return self.skipBack()
                        return self.seekByOffset(-10000, auto_seek=self.useAutoSeek)

                    elif action == xbmcgui.ACTION_MOVE_UP:
                        if self.getProperty('show.markerSkip') or self.getProperty('show.markerSkip_OSDOnly'):
                            # pressed up on player controls, then up on MAIN BUTTON; focus marker button
                            if currentAction == lastAction:
                                self.setFocusId(self.SKIP_MARKER_BUTTON_ID)
                                return
                        elif self.showChapters:
                            self.setProperty('show.chapters', '1')

                    elif action == xbmcgui.ACTION_MOVE_DOWN:
                        # pressing down with the OSD open and chapters available
                        if (self.showChapters and self.clientLikePlex and
                                (self.previousFocusID not in (controlID, self.MAIN_BUTTON_ID, self.BIG_SEEK_LIST_ID))):
                            self.setProperty('show.chapters', '1')
                            self.setFocusId(self.BIG_SEEK_LIST_ID)

                        elif self.previousFocusID == self.BIG_SEEK_LIST_ID and (
                                self.getProperty('show.markerSkip') or self.getProperty('show.markerSkip_OSDOnly')):
                            self.setFocusId(self.SKIP_MARKER_BUTTON_ID)
                            self.setProperty('show.chapters', '')

                        self.updateBigSeek()

                    # elif action == xbmcgui.ACTION_MOVE_UP:
                    #     self.seekForward(60000)
                    # elif action == xbmcgui.ACTION_MOVE_DOWN:
                    #     self.seekBack(60000)

                # don't auto-apply the currently selected seek when pressing down
                elif controlID == self.PLAY_PAUSE_BUTTON_ID and self.previousFocusID == self.MAIN_BUTTON_ID \
                        and action == xbmcgui.ACTION_MOVE_DOWN:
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
                        self.selectedOffset = self.trueOffset()
                        self.setBigSeekShift()
                        self.updateProgress()
                        self.showOSD()

                    elif action.getButtonCode() == 61519:
                        if self.getProperty('show.PPI'):
                            self.hidePPIDialog()
                        else:
                            self.showPPIDialog()
                        return
                elif controlID == self.BIG_SEEK_LIST_ID:
                    # pressed UP on the non-chpter big seek list
                    if action == xbmcgui.ACTION_MOVE_UP and (
                            lastAction == currentAction or lastActionID != xbmcgui.ACTION_MOVE_UP) and not self.showChapters and (
                            self.getProperty('show.markerSkip') or self.getProperty('show.markerSkip_OSDOnly')):
                        self.setFocusId(self.SKIP_MARKER_BUTTON_ID)
                        return
                    if action in (xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_BIG_STEP_FORWARD):
                        return self.updateBigSeek(changed=True)
                    elif action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_BIG_STEP_BACK):
                        return self.updateBigSeek(changed=True)

                    elif action == xbmcgui.ACTION_MOVE_DOWN:
                        if self.getProperty('show.markerSkip'):
                            self.setProperty('show.chapters', '')
                            self.setFocusId(self.SKIP_MARKER_BUTTON_ID)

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

                    # immediate marker timer actions
                    if self._handleCountdownAction(action, controlID):
                        return

                    if action in cancelActions:
                        if self.waitingForBuffer:
                            self._abortBufferWait = True
                            self.waitingForBuffer = False
                            return

                        if self._seeking and not self._ignoreInput:
                            self.resetSeeking()
                            self.updateCurrent()
                            self.updateProgress()
                            if self.osdVisible():
                                self.hideOSD()
                            return

                        if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_STOP):
                            isStop = action.getId() == xbmcgui.ACTION_STOP
                            if not isStop and self._osdHideAnimationTimeout:
                                if self._osdHideAnimationTimeout >= time.time():
                                    return
                                else:
                                    self._osdHideAnimationTimeout = None

                            if not isStop and self.osdVisible():
                                if not self.playlistDialogVisible:
                                    self.hideOSD()
                            else:
                                # were we in a credits marker that has been canceled? use its endTime for our timeline
                                # event
                                t = None
                                if (self._currentMarker and self._currentMarker["marker_type"] == "credits" and
                                        self._currentMarker["hidden"]):
                                    util.DEBUG_LOG("Using credits marker's endtime for timeline event as it's been "
                                                   "skipped and we're stopping playback")
                                    t = self._currentMarker["marker"].endTimeOffset
                                self.sendTimeline(state=self.player.STATE_STOPPED, t=t, ensureFinalTimelineEvent=True)
                                self.stop()
                            return
        except:
            util.ERROR()

        kodigui.BaseDialog.onAction(self, action)

    def onFocus(self, controlID):
        lastFocusID = self.lastFocusID
        self.previousFocusID = self.lastFocusID
        self.lastFocusID = controlID
        if controlID == self.MAIN_BUTTON_ID:
            # when seeking via ENTER/CLICK on chapters, coming directly from bigSeekSelected, don't assume we've
            # already seeked.  bigSeekSelected sets self.selectedOffset
            if not self.showChapters:
                self.selectedOffset = self.trueOffset()

            if lastFocusID == self.BIG_SEEK_LIST_ID and self.bigSeekChanged:
                self.updateBigSeek(changed=True)

                # in case of chapter mode, bigSeekChanged holds our chapter's offset
                offset = self.bigSeekChanged if self.showChapters else self.selectedOffset
                self.updateProgress(set_to_current=False, offset=offset)

                # immediately seek bigSeek after click
                self._performSeek(offset=offset)
                self.hideOSD(skipMarkerFocus=True)

            else:
                self.setBigSeekShift()
                self.updateProgress()

        elif controlID == self.BIG_SEEK_LIST_ID:
            self.setBigSeekShift()
            self.updateBigSeek(changed=False)

        elif xbmc.getCondVisibility('ControlGroup(400).HasFocus(0)'):
            self.selectedOffset = self.trueOffset()
            self.updateProgress()

    def onClick(self, controlID):
        # Kodi can deliver a control click before onAction forwards Select to the chooser.
        if self._ignoreInput or xbmc.getCondVisibility('Window.IsActive(selectdialog)'):
            return

        if controlID in (self.MAIN_BUTTON_ID, self.NO_OSD_BUTTON_ID):
            # only react to click events on our main areas if we're not in mouse mode, otherwise mouse seeking is
            # handled by onAction
            if self.getProperty('mouse.mode') != '1':
                if controlID == self.MAIN_BUTTON_ID:
                    self.resetAutoSeekTimer(None)
                    self.doSeek()
                    self.hideOSD()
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
                        self.doSeek()
        elif controlID == self.PLAY_PAUSE_BUTTON_ID \
                and self.player.playState == self.player.STATE_PLAYING \
                and self.osdVisible():
            self.hideOSD()
        elif controlID == self.STOP_BUTTON_ID:
            self.stop()
        elif controlID == self.SETTINGS_BUTTON_ID:
            self.handleDialog(self.showSettings)
        elif controlID == self.REPEAT_BUTTON_ID:
            self.repeatButtonClicked()
        elif controlID == self.SHUFFLE_BUTTON_ID:
            self.shuffleButtonClicked()
        elif controlID == self.PREV_BUTTON_ID:
            if self.handler.hasPrev():
                self.prepareNewPlayback(ignore_tick=True)
                self.player.trigger("action", action="prev")
        elif controlID == self.NEXT_BUTTON_ID:
            if not self.handler.queuingNext and self.handler.hasNext():
                self.prepareNewPlayback(queuing_next=True, ignore_tick=True, ignore_input=True)
                self.player.trigger("action", action="next")
            return
        elif controlID == self.PLAYLIST_BUTTON_ID:
            self.showPlaylistDialog()
        elif controlID == self.OPTIONS_BUTTON_ID:
            self.handleDialog(self.optionsButtonClicked)
        elif controlID == self.SUBTITLE_BUTTON_ID:
            self.handleDialog(self.subtitleButtonClicked)
        elif controlID == self.VS10_BUTTON_ID:
            self.handleDialog(self.vs10ButtonClicked)
        elif controlID == self.BIG_SEEK_LIST_ID:
            self.bigSeekSelected()
        elif controlID == self.SKIP_BACK_BUTTON_ID:
            self.skipBack(immediate=not self.useAutoSeek)
        elif controlID == self.SKIP_FORWARD_BUTTON_ID:
            self.skipForward(immediate=not self.useAutoSeek)

    def stop(self):
        self._ignoreTick = True
        self.doClose()
        # self.handler.onSeekAborted()
        self.handler.stoppedManually = True
        self.handler.player.stop()

    def prepareNewPlayback(self, queuing_next=False, queuing_specific=False, ignore_tick=False, ignore_input=False,
                           with_timeline=True):
        if with_timeline:
            self.sendTimeline(state=self.player.STATE_STOPPED)
        self._ignoreTick = ignore_tick
        self._ignoreInput = ignore_input
        self.handler.queuingNext = queuing_next
        self.handler.queuingSpecific = queuing_specific
        self.killTimeKeeper()

    def cancelNewPlayback(self):
        self._ignoreTick = False
        self._ignoreInput = False
        self.handler.queuingNext = False
        self.handler.queuingSpecific = False
        self.handler.ignoreTimelines = False
        self.syncTimeKeeper()

    def doClose(self, delete=False, **kw):
        util.DEBUG_LOG("SeekDialog: Closing")
        if delete:
            server = getattr(self, '_timelineServer', None)
            self._timelineServer = None
            if server is not None:
                server.off('np:timelineResponse', self.timelineResponseCallback)
                server.off('np:streamTerminated', self.streamTerminatedCallback)
        if not self._closing:
            self._closing = True
            util.setGlobalProperty('show_osd', '')
            util.setGlobalProperty('osd_active', '')
        if self.handler.playlist:
            self.handler.playlist.off('change', self.updateProperties)
            self.handler.playlist.off('current.changed', self.updateProperties)

        try:
            if self.playlistDialog:
                self.playlistDialog.doClose()
                if delete:
                    del self.playlistDialog
                    self.playlistDialog = None
                    self.playlistDialogVisible = False
                    util.garbageCollect()

            self.killTimeKeeper()
        finally:
            kodigui.BaseDialog.doClose(self)

    def _lanConnection(self, video):
        """The LAN connection the playback info panel judges the stream by."""
        return plexapp.SERVERMANAGER.selectedServer.anyLANConnection

    def showPPIDialog(self, real_ppi=False, debug=False):
        from lib.cache import kcm
        if self.getProperty('show.PPI'):
            if real_ppi:
                self.setProperty('show.PPI', '')
                if debug:
                    xbmc.executebuiltin('Action(playerdebug)')
                    self._playerDebugActive = True
                else:
                    xbmc.executebuiltin('Action(playerprocessinfo)')
                    self._playerNativePPIActive = True
            return

        for attrib in SESSION_ATTRIBUTE_TYPES.values():
            self.setProperty('ppi.%s' % attrib.label, "")

        self.setProperty('show.PPI', '1')
        self.setProperty('ppi.Status', 'Loading ...')

        def getVideoSession(currentVideo):
            return currentVideo.server.findVideoSession(self.handler.sessionID, currentVideo.ratingKey)

        if util.KODI_BUILD_NUMBER < 2090821:
            try:
                cache = int(xbmc.getInfoLabel('Player.ProgressCache')) - int(xbmc.getInfoLabel('Player.Progress'))
                self.setProperty('ppi.Buffered', str(cache))
            except:
                pass

        self.setProperty('ppi.BufferMB', str(kcm.memorySize))
        if kcm.readFactor > 0:
            self.setProperty('ppi.ReadFactor', str(kcm.readFactor))
        else:
            self.setProperty('ppi.AReadFactor', 'Adaptive')

        tries = 0
        while not self.player.started and tries < 50:
            util.MONITOR.waitForAbort(0.1)
            tries += 1

        if tries >= 50:
            self.hidePPIDialog()
            return

        info = None
        currentVideo = self.player.video
        try:
            videoSession = None
            elapsed = 0
            while not videoSession:
                if elapsed >= 2:
                    raise NotFound

                videoSession = getVideoSession(currentVideo)
                if videoSession:
                    break

                util.MONITOR.waitForAbort(0.5)
                elapsed += 0.5

            # fill attributes
            info = VideoSessionInfo(videoSession, currentVideo, self._lanConnection(currentVideo))

        except ServerNotOwned:
            # timeline response data fallback
            elapsed = 0
            try:
                while not self.lastTimelineResponse:
                    if elapsed > 10:
                        raise NotFound

                    util.MONITOR.waitForAbort(0.1)
                    elapsed += 0.1

                info = VideoSessionInfo(None, currentVideo,
                                        self._lanConnection(currentVideo),
                                        incompleteSessionData=self.lastTimelineResponse)
            except NotFound:
                self.setProperty('ppi.Status', 'Info not available (data not found)')

            except:
                util.ERROR()

        except NotFound:
            util.DEBUG_LOG("PPI: Couldn't find session: {}", self.handler.sessionID)
            try:
                for s in currentVideo.server.sessions:
                    util.DEBUG_LOG(
                        "PPI: candidate session: id={} ratingKey={} sessionKey={} playbackId={}, "
                        "wanted: id={} ratingKey={}",
                        s.session and s.session.id, s.ratingKey, getattr(s, "sessionKey", None),
                        getattr(getattr(s, "player", None), "playbackId", None),
                        self.handler.sessionID, currentVideo.ratingKey)
            except:
                util.ERROR()
            self.setProperty('ppi.Status', 'Info not available (session not found)')

        except:
            util.ERROR()

        if info:
            self.setProperty('ppi.Status', '')
            for attrib in info.attributes.values():
                self.setProperty('ppi.%s' % attrib.label, attrib.value)

    def hidePPIDialog(self):
        self.setProperty('show.PPI', '')

    def resetSkipSteps(self):
        self._forcedLastSkipAmount = None
        self._atSkipStep = -1
        self._lastSkipDirection = None

    def determineSkipStep(self, direction):
        stepCount = len(self.skipSteps[direction])

        # shortcut for simple skipping
        if stepCount == 1:
            return self.skipSteps[direction][0]

        use_direction = direction

        # kodi-style skip steps

        # when the direction changes, we either use the skip steps of the other direction, or walk backwards in the
        # current skip step list
        if self._lastSkipDirection != direction:
            if self._atSkipStep == -1 or self._lastSkipDirection is None:
                self._atSkipStep = 0
                self._lastSkipDirection = direction
                self._forcedLastSkipAmount = None
                step = self.skipSteps[use_direction][0]

            else:
                # we're reversing the current direction
                use_direction = self._lastSkipDirection

                # use the inverse value of the current skip step
                step = self.skipSteps[use_direction][min(self._atSkipStep, len(self.skipSteps[use_direction]) - 1)] * -1

                # we've hit a boundary, reverse the difference of the last skip step in relation to the boundary
                if self._forcedLastSkipAmount is not None:
                    step = self._forcedLastSkipAmount * -1
                    self._forcedLastSkipAmount = None

                # walk back one step
                self._atSkipStep -= 1
        else:
            # no reversal of any kind was requested and we've not hit any boundary, use the next skip step
            if self._forcedLastSkipAmount is None:
                self._atSkipStep += 1
                step = self.skipSteps[use_direction][min(self._atSkipStep, stepCount - 1)]

            else:
                # we've hit a timeline boundary and haven't reversed yet. Don't do any further skipping
                return

        return step

    def skipChapter(self, forward=True, without_osd=False):
        lastSelectedOffset = self.selectedOffset
        util.DEBUG_LOG('chapter skipping from {0} with forward {1}', lastSelectedOffset, forward)
        if forward:
            nextChapters = [c for c in self.chapters if c.startTime() > lastSelectedOffset]
            util.DEBUG_LOG('Found {0} chapters among {1}', lambda: len(nextChapters),
                           lambda: len(self.chapters))
            if len(nextChapters) == 0:
                return False
            chapter = nextChapters[0]
        else:
            startTimeLimit = lastSelectedOffset - 2000
            if startTimeLimit < 0:
                startTimeLimit = 0
            lastChapters = [c for c in self.chapters if c.startTime() <= startTimeLimit]
            util.DEBUG_LOG('Found {0} chapters among {1}', lambda: len(lastChapters),
                           lambda: len(self.chapters))
            if len(lastChapters) == 0:
                return False
            chapter = lastChapters[-1]

        if chapter.tag:
            util.DEBUG_LOG('Skipping to chapter: {}', chapter.tag)
            self.forceNextTimeAsChapter = chapter.tag

        util.DEBUG_LOG('New start time is {0}', lambda: chapter.startTime())
        self.skipByOffset(chapter.startTime() - lastSelectedOffset, without_osd=without_osd)
        return True

    def skipForward(self, without_osd=False, immediate=False):
        self.skipByStep("positive", without_osd, immediate=immediate)

    def skipBack(self, without_osd=False, immediate=False):
        self.skipByStep("negative", without_osd, immediate=immediate)

    def skipByStep(self, direction="positive", without_osd=False, immediate=False):
        step = self.determineSkipStep(direction)
        self.skipByOffset(step, without_osd, immediate=immediate)

    def skipByOffset(self, offset, without_osd=False, immediate=False):
        self.cancelMarkerTimerForSeek()

        if offset is not None:
            if not self.seekByOffset(offset, without_osd=without_osd):
                return

        if self.useAutoSeek:
            self.delayedSeek()
        elif immediate:
            self._performSeek()
            self.resetSeeking()
        else:
            self.setProperty('button.seek', '1')

    def delayedSeek(self):
        self.setProperty('button.seek', '1')
        delay = self._autoSeekDelay

        if delay > 0:
            self._delayedSeekTimeout = time.time() + delay

            if not self._delayedSeekThread or not self._delayedSeekThread.is_alive():
                self._delayedSeekThread = threading.Thread(target=self._delayedSeek)
                self._delayedSeekThread.start()
        else:
            # Do seek now
            self._performSeek()
            self.resetSeeking()

    def _delayedSeek(self):
        try:
            while not util.MONITOR.waitForAbort(0.1):
                if not self._delayedSeekTimeout or time.time() > self._delayedSeekTimeout:
                    break

            if not util.MONITOR.abortRequested() and self._delayedSeekTimeout is not None:
                self._performSeek()
        except:
            util.ERROR()

    def _performSeek(self, offset=None):
        self._lastSkipDirection = None
        self._forcedLastSkipAmount = None
        self.doSeek(offset=offset)

    def handleDialog(self, func):
        self.hasDialog = True
        hideFast = False
        try:
            hideFast = func()
        finally:
            self.resetTimeout(fast=hideFast)
            self.hasDialog = False

    def currentSubtitleStream(self):
        """The selected subtitle stream as videoSettingsHaveChanged() compares it."""
        return self.player.video.selectedSubtitleStream(
            deselect_subtitles=getNativeLanguages(util.getSetting("disable_subtitle_languages") or []))

    def videoSettingsHaveChanged(self):
        changed = AttributeDict(video=False, audio=False, subtitle=False, reload=False)
        if self.player.video.settings.prefOverrides != self.initialVideoSettings:
            changed.video = True
            changed.reload = True
        if self.player.video.selectedAudioStream() != self.initialAudioStream:
            changed.audio = True
            if not self.isDirectPlay:
                changed.reload = True

        if changed.video or changed.audio:
            self.initialVideoSettings = dict(self.player.video.settings.prefOverrides)
            self.initialAudioStream = self.player.video.selectedAudioStream()

        sss = self.currentSubtitleStream()
        if sss != self.initialSubtitleStream:
            util.DEBUG_LOG("Subtitle changed from {} to {} (deselect: {})", self.initialSubtitleStream, sss,
                           util.getSetting("disable_subtitle_languages"))
            self.initialSubtitleStream = sss
            changed.subtitle = True
            if self.isTranscoded:
                changed.reload = True

        return changed

    def repeatButtonClicked(self):
        pl = self.handler.playlist

        if pl:
            if pl.isRepeatOne:
                pl.setRepeat(False, one=False)
                self.updateProperties()
            elif pl.isRepeat:
                pl.setRepeat(False, one=True)
                pl.refresh(force=True)
            else:
                pl.setRepeat(True)
                pl.refresh(force=True)
        else:
            xbmc.executebuiltin('PlayerControl(Repeat)')

    def shuffleButtonClicked(self):
        if self.handler.playlist:
            self.handler.playlist.setShuffle()

    def optionsButtonClicked(self):  # Button currently commented out.
        pass
        # options = []

        # options.append({'key': 'kodi_video', 'display': 'Video Options'})
        # options.append({'key': 'kodi_audio', 'display': 'Audio Options'})

        # choice = dropdown.showDropdown(options, (1360, 1060), close_direction='down', pos_is_bottom=True, close_on_playback_ended=True)

        # if not choice:
        #     return

        # if choice['key'] == 'kodi_video':
        #     xbmc.executebuiltin('ActivateWindow(OSDVideoSettings)')
        # elif choice['key'] == 'kodi_audio':
        #     xbmc.executebuiltin('ActivateWindow(OSDAudioSettings)')

    def downloadSubtitles(self):
        """
        Subtitles from Plex or Kodi's own search, as the subtitle_download_from setting says (or asking). Run from
        the Subtitles picker; the PM4K OSD hides itself first, Modern (2027) stays as it is (Kodi's search window
        hides it).
        """
        subs_dl_source = util.getSetting('subtitle_download_from')
        if subs_dl_source == 'ask':
            button = optionsdialog.show(
                T(33693, 'Download subtitles using'),
                T(33704, 'Using which service?'),
                'Plex',
                'Kodi'
            )

            subs_dl_source = button == 0 and 'plex' or 'kodi'


        if subs_dl_source == 'plex':
            was_playing = False
            if self.player.playState == self.player.STATE_PLAYING:
                was_playing = True
                self.player.pause()
            downloaded = self.downloadPlexSubtitles(self.player.video)
            if downloaded:
                self.setSubtitles(honor_forced_subtitles_override=False,
                                  honor_deselect_subtitles=False, ref=None)
            elif downloaded is None:
                if util.getSetting('subtitle_download_fallback'):
                    subs_dl_source = 'kodi'
            if was_playing and self.player.playState == self.player.STATE_PAUSED:
                self.player.pause()

        if subs_dl_source == 'kodi':
            if self.handler and self.handler.player and self.handler.player.playerObject \
                    and util.getSetting('calculate_oshash'):
                meta = self.handler.player.playerObject.metadata
                if not meta.size:
                    util.LOG("Can't calculate OpenSubtitles hash because we're transcoding")

                else:
                    oss_hash = util.getOpenSubtitlesHash(meta.size, meta.streamUrls[0])
                    if oss_hash:
                        util.DEBUG_LOG("OpenSubtitles hash: {}", oss_hash)
                        util.setGlobalProperty("current_oshash", oss_hash, base='videoinfo.{0}')
            else:
                util.setGlobalProperty("current_oshash", '', base='videoinfo.{0}')
            self.lastSubtitleNavAction = "download"

            # remove the Year info from the current video info tag for better OSS search results
            t = self.player.getVideoInfoTag()
            changed_info_tag = False
            item = xbmcgui.ListItem()
            item.setPath(self.player.getPlayingFile())
            if t:
                year = t.getYear()
                if year:
                    if util.KODI_VERSION_MAJOR >= 20:
                        vi = item.getVideoInfoTag()
                        vi.setYear(0)
                    else:
                        item.setInfo("video", {"year": 0})
                    util.DEBUG_LOG("Removing videoInfo year for subtitle search")
                    self.player.updateInfoTag(item)
                    changed_info_tag = year

            builtin.ActivateWindow('SubtitleSearch')
            # wait for the window to activate
            while not xbmc.getCondVisibility('Window.IsActive(SubtitleSearch)'):
                util.MONITOR.waitForAbort(0.1)
            # wait for the window to close
            while xbmc.getCondVisibility('Window.IsActive(SubtitleSearch)'):
                util.MONITOR.waitForAbort(0.1)

            if changed_info_tag:
                if util.KODI_VERSION_MAJOR >= 20:
                    vi = item.getVideoInfoTag()
                    vi.setYear(changed_info_tag)
                else:
                    item.setInfo("video", {"year": changed_info_tag})
                self.player.updateInfoTag(item)

    def subtitleButtonClicked(self):
        options = []

        sss = self.player.video.selectedSubtitleStream()

        if self.isDirectPlay:
            options.append({'key': 'download', 'display': T(32405, 'Download Subtitles')})

        # select "enable" by default
        selectIndex = 1
        if self.lastSubtitleNavAction == "download":
            selectIndex = 0

        if self.player.video.hasSubtitles:
            subsEnabled = xbmc.getCondVisibility('VideoPlayer.SubtitlesEnabled') and self.player.video.hasSubtitle
            if self.player.video.hasSubtitle:
                options.append({'key': 'delay', 'display': T(32406, 'Subtitle Delay')})

                # select "disable" if we only have one subtitle
                selectIndex = 2
                if self.lastSubtitleNavAction == "delay":
                    selectIndex = 1
                elif self.lastSubtitleNavAction == "download":
                    selectIndex = 0

                if len(self.player.video.subtitleStreams) > 1:
                    options.append({'key': 'prev', 'display': T(32930, 'Previous Subtitle')})
                    options.append({'key': 'next', 'display': T(32407, 'Next Subtitle')})

                    # select "next subtitle" if we already have subs active
                    selectIndex = 3

                    # select "prev subtitle" if we've last cycled backwards
                    if self.lastSubtitleNavAction == "backward":
                        selectIndex = 2
                    elif self.lastSubtitleNavAction == "delay":
                        selectIndex = 1
                    elif self.lastSubtitleNavAction == "download":
                        selectIndex = 0

            if subsEnabled:
                if sss and sss.canAutoSync.asBool():
                    if sss.force_auto_sync is None:
                        auto_sync = self.player.video.playbackSettings.auto_sync
                        sss.should_auto_sync = auto_sync
                    options.append(
                        {
                            'key': 'auto_sync',
                            'display':
                                sss.should_auto_sync and
                                T(33658, 'Disable Auto-Sync') or T(33657, 'Enable Auto-Sync')
                        }
                    )

            options.append(
                {
                    'key': 'enable',
                    'display': subsEnabled and
                               T(32408, 'Disable Subtitles') or T(32409, 'Enable Subtitles')
                }
            )

        # cheap and inaccurate approach to move the dropdown to the left based on how many buttons the user has hidden
        choice = dropdown.showDropdown(options, (1360 - self.subtitleButtonLeft, 1060), pos_is_bottom=True,
                                       close_on_playback_ended=True, select_index=selectIndex)

        if not choice:
            return

        if choice['key'] == 'download':
            self.hideOSD()
            self.downloadSubtitles()

        elif choice['key'] == 'delay':
            self.hideOSD()
            self.lastSubtitleNavAction = "delay"
            builtin.Action('SubtitleDelay')
        elif choice['key'] == 'next':
            self.cycleSubtitles()
            self.lastSubtitleNavAction = "forward"
        elif choice['key'] == 'prev':
            self.cycleSubtitles(forward=False)
            self.lastSubtitleNavAction = "backward"
        elif choice['key'] == 'enable':
            if self.player.playState == self.player.STATE_PLAYING:
                self.hideOSD()
            self.toggleSubtitles()
            self.lastSubtitleNavAction = "forward"
        elif choice['key'] == 'auto_sync':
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
            if self.player.playState == self.player.STATE_PLAYING:
                self.hideOSD()
            if self.isDirectPlay:
                self.setSubtitles(honor_forced_subtitles_override=False, honor_deselect_subtitles=False)
            else:
                self.doSeek(self.trueOffset(), settings_changed=True)
            self.lastSubtitleNavAction = "auto_sync"

    def vs10ButtonClicked(self):
        # amlogic.vs10.mode.raw values: 0/1 = Dolby Vision, 2 = HDR10, 3 = SDR, 5 = Original
        current_mode = xbmc.getInfoLabel('Player.Process(amlogic.vs10.mode.raw)')
        check = 'script.plex/home/device/check.png'

        options = [
            {'key': 'dv',           'display': 'Dolby Vision',  'indicator': current_mode in ('0', '1') and check or ''},
            {'key': 'hdr10',        'display': 'HDR10',          'indicator': current_mode == '2' and check or ''},
            {'key': 'sdr',          'display': 'SDR',            'indicator': current_mode == '3' and check or ''},
            {'key': 'original',     'display': 'Original',       'indicator': current_mode == '5' and check or ''},
            {'key': 'process_info', 'display': 'Player Info',    'indicator': '', 'separator': True},
        ]

        choice = dropdown.showDropdown(
            options,
            # Position above the VS10 button (one slot right of the subtitle button)
            (1360 - self.subtitleButtonLeft + self.NAVBAR_BTN_SIZE, 1060),
            pos_is_bottom=True,
            close_on_playback_ended=True,
            with_indicator=True
        )

        if not choice:
            return

        if choice['key'] == 'process_info':
            xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
        else:
            xbmc.executebuiltin('Action(vs10.{})'.format(choice['key']))

    def toggleSubtitles(self):
        """
        Used for subtitle toggling from button press or subtitle toggle menu
        """
        if xbmc.getCondVisibility('VideoPlayer.SubtitlesEnabled') and self.player.video.hasSubtitle:
            self.disableSubtitles()
            return False
        else:
            self.enableSubtitles()
            return True

    def disableSubtitles(self):
        self.player.video.disableSubtitles(sync_to_server=False)
        self.setSubtitles()
        if self.isTranscoded:
            self.doSeek(self.trueOffset(), settings_changed=True)

    def enableSubtitles(self):
        stream = self.player.video.enableSubtitles(sync_to_server=False)
        self.setSubtitles()
        util.showNotification(str(stream), time_ms=1500, header=util.T(32396, "Subtitles"))
        if self.isTranscoded:
            self.doSeek(self.trueOffset(), settings_changed=True)

    def cycleSubtitles(self, forward=True):
        """
        Selects the first subtitle or the next one
        """
        stream = self.player.video.cycleSubtitles(forward=forward, sync_to_server=False)
        self.setSubtitles(honor_forced_subtitles_override=False, honor_deselect_subtitles=False)
        util.showNotification(str(stream), time_ms=1500, header=util.T(32396, "Subtitles"))
        if self.isTranscoded:
            self.doSeek(self.trueOffset(), settings_changed=True)

    def _subtitlesSet(self):
        """Run once the handler has applied a subtitle choice."""

    def setSubtitles(self, do_sleep=False, honor_forced_subtitles_override=False, honor_deselect_subtitles=False,
                     ref="_current_subtitle_idx"):
        self.handler.setSubtitles(do_sleep=do_sleep, honor_forced_subtitles_override=honor_forced_subtitles_override,
                                  honor_deselect_subtitles=honor_deselect_subtitles, ref=ref)
        self._subtitlesSet()
        if self.player.video.current_subtitle_is_embedded and util.CE_NEEDS_EMBEDDED_SEEKBACK:
            # this is an embedded stream, seek back a second after setting the subtitle due to long standing kodi
            # issue: https://github.com/xbmc/xbmc/issues/21086
            util.DEBUG_LOG("Switching embedded subtitle stream, seeking due to Kodi issue #21086")

            # true offset can be 0, which might lead to an infinite loop, seek to 100ms at least.
            if self.handler.seekOnStart is not None:
                util.DEBUG_LOG("Waiting for seekOnStart to apply: {}", self.handler.seekOnStart)

            waited = 0
            while self.handler.seekOnStart is not None and waited < 100 and not util.MONITOR.abortRequested():
                util.MONITOR.waitForAbort(0.1)
                waited += 1

            if waited < 100:
                seekBack = 1500 if self.useAlternateSeek else 100
                self.doSeek(max(self.trueOffset() - seekBack, seekBack, 0))
                return
            util.LOG("Tried switching embedded subtitle stream to the correct one, but we've waited too long for "
                      "seekOnStart.")

    def showSettings(self):
        with self.propertyContext('settings.visible'):
            playersettings.showDialog(self.player.video, via_osd=True, parent=self)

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

    def setBigSeekShift(self):
        closest = None
        if self.selectedOffset is None:
            return

        for mli in self.bigSeekControl:
            if mli.dataSource > self.selectedOffset:
                break
            closest = mli
        if not closest:
            return

        self.bigSeekOffset = self.selectedOffset - closest.dataSource
        pxOffset = int(self.bigSeekOffset / float(self.duration) * self.SEEK_IMAGE_WIDTH)

        if not self.showChapters:
            self.bigSeekGroupControl.setPosition(util.hscalei(-8) + pxOffset, 917)
        self.bigSeekControl.selectItem(closest.pos())

        self._seeking = True
        # xbmc.sleep(100)

    def updateBigSeek(self, changed=False):
        if changed and not self.showChapters:
            self.bigSeekChanged = True
            self.selectedOffset = self.bigSeekControl.getSelectedItem().dataSource + self.bigSeekOffset
            self.updateProgress(set_to_current=False, no_osd=True)
        elif self.showChapters:
            # when hovering chapters, show its corresponding time on the timeline, but don't act like we're seeking
            util.DEBUG_LOG("BROLLER: %s" % self.bigSeekControl.getSelectedItem().dataSource)
            self.updateProgress(set_to_current=False, offset=self.bigSeekControl.getSelectedItem().dataSource,
                                onlyTimeIndicator=True, no_osd=True)
        self.resetSkipSteps()

    def bigSeekSelected(self):
        # this gets called when a click action happened on the bigSeek, defer the actual action to onFocus
        # by setFocusId(MAIN)

        self.bigSeekChanged = True
        if self.showChapters:
            self.resetAutoSeekTimer(None)
            self._navigatedViaMarkerOrChapter = True

            sel = self.bigSeekControl.getSelectedItem()
            if self.bigSeekControl.isLastItem(sel):
                self.selectedOffset = sel.dataSource - FINAL_MARKER_NEGOFF
            else:
                self.selectedOffset = sel.dataSource + MARKER_OFF

            # the onFocus action might take a couple of ms and might be overridden by onAction, store separately
            self.bigSeekChanged = self.selectedOffset

        self.setFocusId(self.MAIN_BUTTON_ID)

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

        hide_title = False
        if is_show and 'no_unwatched_episode_titles' in self.no_spoilers:
            hide_title = True

        self.setBoolProperty('hide.title', hide_title)

        if self.isDirectPlay:
            self.setProperty('time.fmt', self.timeFmtKodi)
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

        if not self.getProperty('nav.playlist') and self.getProperty('nav.quick_subtitles'):
            # offset the subtitle button
            self.getControl(self.SUBTITLE_BUTTON_ID).setPosition(util.hscalei(30), 0)

        if not self.getProperty('nav.prevnext'):
            if self.getProperty('nav.ffwdrwd'):
                self.getControl(self.SKIP_BACK_BUTTON_ID).setPosition(util.hscalei(30), 0)

        pq = self.handler.playlist
        if pq:
            self.setProperty('has.playlist', '1')
            self.setProperty('pq.isRemote', pq.isRemote and '1' or '')
            self.setProperty('pq.hasnext', pq.hasNext() and '1' or '')
            self.setProperty('pq.hasprev', pq.hasPrev() and '1' or '')
            self.setProperty('pq.repeat', pq.isRepeat and '1' or '')
            self.setProperty('pq.repeat.one', pq.isRepeatOne and '1' or '')
            self.setProperty('pq.shuffled', pq.isShuffled and '1' or '')
        else:
            self.setProperties(('pq.isRemote', 'pq.hasnext', 'pq.hasprev', 'pq.repeat', 'pq.shuffled', 'has.playlist'),
                               '')

        self.updateCurrent()

    def updateChapters(self):
        items = []

        # replace bigSeek with chapters or markers if possible
        if self.showChapters:
            chaps = []
            chapOffsets = []
            thumb_opts = ("blur_chapters" in self.no_spoilers
                          and {"blur": util.addonSettings.episodeNoSpoilerBlur} or {})
            if self.chapters:
                self.setProperty('chapters.label', T(33605, 'Video Chapters').upper())
                for index, chapter in enumerate(self.chapters):
                    thumb = chapter.thumb and chapter.thumb.asTranscodedImageURL(
                        *PlaylistDialog.LI_AR16X9_THUMB_DIM, **thumb_opts) or None
                    # mli = kodigui.ManagedListItem(data_source=chapter.startTime(),
                    #                               thumbnailImage=thumb,
                    #                               label=chapter.tag or T(33607, 'Chapter {}').format(index + 1))
                    # items.append(mli)
                    st = chapter.startTime()
                    chapOffsets.append(st)
                    chaps.append((st, thumb, chapter.tag or T(33607, 'Chapter {}').format(index + 1)))

            # fake chapters by using markers
            if util.getUserSetting('virtual_chapters', True) and self.markers and (not self.chapters or util.getUserSetting('combined_chapters', True)):
                if not self.chapters:
                    self.setProperty('chapters.label', T(33606, 'Virtual Chapters').upper())
                else:
                    self.setProperty('chapters.label', T(33634, 'Combined Chapters').upper())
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

                    bifUrl = self.handler.player.playerObject.getBifUrl(offset)
                    if "blur_chapters" in self.no_spoilers:
                        bifUrl = self.player.video.server.getImageTranscodeURL(bifUrl,
                                                                               *PlaylistDialog.LI_AR16X9_THUMB_DIM,
                                                                               **thumb_opts)
                    chaps.append((offset, bifUrl,
                                  label.format(" #{}".format(credCnt) if credits and creditsCounter > 1 else "")))

                    if credits:
                        credCnt += 1

            for offset, thumb, label in sorted(chaps):
                mli = kodigui.ManagedListItem(data_source=offset, thumbnailImage=thumb, label=label)
                items.append(mli)

        else:
            div = int(self.duration / 12)
            for x in range(12):
                offset = div * x
                items.append(kodigui.ManagedListItem(data_source=offset))

            # we might've been reinizialized by the handler and have had markers/chapters before. reset height and
            # positioning of the bigSeekControl
            self.bigSeekControl.control.setHeight(16)
            self.bigSeekControl.control.setPosition(self.bigSeekControl.getX(), 0)

        self.bigSeekControl.reset()
        self.bigSeekControl.addItems(items)

        if self.showChapters:
            # adjust height and positioning of bigSeekControl to accomodate chapters
            self.bigSeekControl.control.setHeight(160)
            self.bigSeekControl.control.setPosition(self.bigSeekControl.getX(), -126)

    def updateCurrent(self, update_position_control=True, atOffset=None):
        ratio = self.trueOffset() / float(self.duration)

        w = None
        if update_position_control:
            w = int(ratio * self.SEEK_IMAGE_WIDTH)
            self.positionControl.setWidth(w)

        # update cache/buffer bar
        if util.addonSettings.playerShowBuffer and self.isDirectPlay and util.KODI_VERSION_MAJOR > 18:
            try:
                cache_pct = int(xbmc.getInfoLabel("Player.ProgressCache"))
            except ValueError:
                cache_pct = 0
            cache_w = cache_pct * self.SEEK_IMAGE_WIDTH // 100
            w = w or self.positionControl.getWidth()
            self.cacheControl.setWidth(max(cache_w, w+5))

        if self.isTranscoded:
            to = atOffset if atOffset is not None else self.trueOffset()
            self.setProperty('time.current', util.timeDisplay(to, cutHour=self._videoBelowOneHour))
            self.setProperty('time.left',
                             util.timeDisplay(self.duration - to, cutHour=self._videoBelowOneHour))

            _fmt = util.timeFormat.replace(":%S", "")

            val = time.strftime(_fmt, time.localtime(time.time() + ((self.duration - to) / 1000)))
            if not util.padHour and val[0] == "0" and val[1] != ":":
                val = val[1:]

            self.setProperty('time.end', val)


    @property
    def hasMoreParts(self):
        return self.player and self.player.playerObject and self.player.playerObject.hasMoreParts()

    def doSeek(self, offset=None, settings_changed=False, skip_alt_seek_fix=False):
        self._applyingSeek = True
        self._ignoreInput = settings_changed
        offset = self.selectedOffset if offset is None else offset

        self.cancelMarkerTimerForSeek()

        self.resetSkipSteps()
        self.updateProgress(offset=offset)

        try:
            self.handler.seek(offset, settings_changed=settings_changed, skip_alt_seek_fix=skip_alt_seek_fix)
        finally:
            self.resetSeeking()

    def seekByOffset(self, offset, auto_seek=False, without_osd=False):
        """
        Sets the selected offset and updates the progress bar to visually represent the current seek
        :param offset: offset to seek to
        :param auto_seek: whether to automatically seek to :offset: after a certain amount of time
        :param without_osd: indicates whether this seek was done with or without OSD
        :return:
        """
        if self.selectedOffset is None:
            self.selectedOffset = self.offset
        lastSelectedOffset = self.selectedOffset
        # If we are seeking forward and already past 5 seconds from end, don't seek at all
        if lastSelectedOffset > self.duration - 5000 and offset > 0:
            return False

        self._seeking = True
        self._seekingWithoutOSD = without_osd
        sign = offset > 0 and 1 or -1
        self.selectedOffset += max(abs(offset), self.useAlternateSeek and util.addonSettings.altseekValidSeekWindow or 0) * sign
        # Don't skip past 5 seconds from end
        if self.selectedOffset > self.duration - 5000:
            # offset = +100, at = 80000, duration = 80007, realoffset = 2
            self._forcedLastSkipAmount = self.duration - 5000 - lastSelectedOffset
            self.selectedOffset = self.duration - 5000
        # Don't skip back past 1 (0 is handled specially so seeking to 0 will not do a seek)
        elif self.selectedOffset < 1:
            # offset = -100, at = 5, realat = -95, realoffset = 1 - 5 = -4
            self._forcedLastSkipAmount = 1 - lastSelectedOffset
            self.selectedOffset = 1

        self.updateProgress(set_to_current=False, no_osd=without_osd)
        self._showSeekStep(auto_seek)
        return True

    def _showSeekStep(self, auto_seek):
        """What follows a seek step's progress update: the OSD shows the step, an auto seek's timer starts."""
        self.setBigSeekShift()
        if auto_seek:
            self.resetAutoSeekTimer()
        self.bigSeekHideTimer.reset()

    def seekMouse(self, action, without_osd=False, preview=False):
        x = self.mouseXTrans(action.getAmount1())
        y = self.mouseYTrans(action.getAmount2())
        if not (self.BAR_Y <= y <= self.BAR_BOTTOM):
            return

        if not (self.BAR_X <= x <= self.BAR_RIGHT):
            return

        self._seeking = True
        self._seekingWithoutOSD = without_osd

        if preview:
            # Disarm any pending keyboard auto-seek before mouse hover overwrites selectedOffset.
            self.resetAutoSeekTimer(None)
            self._delayedSeekTimeout = None

        self.selectedOffset = int((x - self.BAR_X) / float(self.SEEK_IMAGE_WIDTH) * self.duration)
        if not preview:
            self.doSeek()
            if not xbmc.getCondVisibility('Window.IsActive(videoosd) | Player.Rewinding | Player.Forwarding'):
                self.hideOSD()
        else:
            self.updateProgress(set_to_current=False)
            self.setProperty('button.seek', '1')


    @property
    def duration(self):
        try:
            return self._duration or self.handler.currentDuration()
        except RuntimeError:  # Not playing
            return 1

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

        bifx = (w - int(ratio * util.hscalei(324))) + self.BAR_X
        # bifx = w
        self.selectionIndicator.setPosition(self.BAR_X + w, 896)
        half_box = util.hscalei(50)
        full_box = util.hscalei(100)
        if w < half_box + 1:
            self.selectionBox.setPosition(-half_box + (half_box - w), 0)
        elif w > self.SEEK_IMAGE_WIDTH - (half_box + 1):
            self.selectionBox.setPosition(-full_box + (self.SEEK_IMAGE_WIDTH - w), 0)
        else:
            self.selectionBox.setPosition(-half_box, 0)

        if self.forceNextTimeAsChapter:
            self.setProperty('time.selection', self.forceNextTimeAsChapter)

            # fixme: might be superfluous
            self.selectionIndicatorImage.setWidth(self.selectionIndicatorText.getWidth())
            self.forceNextTimeAsChapter = False
        else:
            self.setProperty('time.selection', util.simplifiedTimeDisplay(offset))
            self.selectionIndicatorImage.setWidth(util.hscalei(101))

        self.setProperty('bif.image', "")
        if onlyTimeIndicator:
            return

        if not no_osd or (no_osd and not self.no_time_no_osd_spoilers):
            if self.hasBif:
                bifUrl = self.handler.player.playerObject.getBifUrl(offset)
                if "blur_chapters" in self.no_spoilers:
                    bifUrl = self.player.video.server.getImageTranscodeURL(bifUrl,
                                                                           *PlaylistDialog.LI_AR16X9_THUMB_DIM,
                                                                           **{"blur": util.addonSettings.episodeNoSpoilerBlur})
                self.setProperty('bif.image', bifUrl)
                self.bifImageControl.setPosition(bifx, 752)

        self.seekbarControl.setPosition(self.BAR_X, self.seekbarControl.getPosition()[1])
        if set_to_current:
            self.seekbarControl.setWidth(w)
            self.positionControl.setWidth(w)
        else:
            # we're seeking
            if not self.selectedOffset:
                return

            # current seek position below current offset? set the position bar's width to the current position of the
            # seek and the seek bar to the current position of the video, to visually indicate the backwards-seeking
            if self.selectedOffset < self.offset:
                self.positionControl.setWidth(current_w)
                self.seekbarControl.setWidth(w)

            # current seek position ahead of current offset? set the position bar's width to the current position of the
            # video and the seek bar to the current position of the seek, to visually indicate the forwards-seeking
            elif self.selectedOffset > self.offset:
                self.seekbarControl.setPosition(self.BAR_X + current_w, self.seekbarControl.getPosition()[1])
                self.seekbarControl.setWidth(w - current_w)
                # we may have "shortened" the width before, by seeking negatively, reset the position bar's width to
                # the current video's position if that's the case
                if self.positionControl.getWidth() < current_w:
                    self.positionControl.setWidth(current_w)

            else:
                self.seekbarControl.setWidth(w)
                self.positionControl.setWidth(w)

    def _bufferWaitLoop(self, bc, waitMax, sensibleBufferPerc):
        """Waits for the buffer to fill; returns how long it waited, in seconds."""
        waitedFor = 0
        # check for the buffer fill-state every 200ms
        # this may be canceled by the usual actions;
        # depending on who receives the cancel action, _abortBufferWait might be set by our onAction
        # or by the busy window via the context manager
        while not self._abortBufferWait and not bc.shouldClose and waitedFor < waitMax and \
                (int(xbmc.getInfoLabel("Player.ProgressCache")) -
                 int(xbmc.getInfoLabel("Player.Progress"))) < sensibleBufferPerc:
            curBuf = int(xbmc.getInfoLabel("Player.ProgressCache")) - \
                     int(xbmc.getInfoLabel("Player.Progress"))

            bc.setMessage("Buffer: {} %".format(int(curBuf / sensibleBufferPerc * 100)))

            xbmc.sleep(200)
            waitedFor += 0.2

            # report buffer state every 10 seconds
            if int(waitedFor) > 0 and int(waitedFor) % 10 == 0:
                util.DEBUG_LOG("SeekDialog.buffer: "
                               "Buffer filled {}/{}".format(curBuf, sensibleBufferPerc))
        return waitedFor

    def _bufferWaitInsufficient(self, bc, wait):
        """Waits a set time, for a buffer too small to see in Kodi's whole percentages."""
        bc.setMessage("Buffering")
        util.MONITOR.waitForAbort(wait)

    def waitForBuffer(self):
        # current filesize in bytes
        size = float(self.handler.player.video.mediaChoice.part.size)

        # current buffer fill percentage
        currentBufferPerc = int(xbmc.getInfoLabel("Player.ProgressCache")) - int(xbmc.getInfoLabel("Player.Progress"))

        # configured buffer size
        bufferBytes = lib.cache.kcm.memorySize * 1024 * 1024

        # wait for the full buffer or for 10% of the file at max
        # a full buffer is typically 30% of the configured cache value
        sensibleBufferPerc = min(bufferBytes / size * 100.0 / 2.8, 10)

        # can wait for buffer?
        # we're relying on integer based percentages coming from kodi's internal ProgressCache.
        # with a typical device buffer of 20-160 MB, this might be less than 1% of available buffer based on the playing
        # media item. If we're below that value, wait for a defined amount of time instead of being smart.
        if sensibleBufferPerc >= 1.0:
            if currentBufferPerc < sensibleBufferPerc:
                # pause
                wasPlaying = False
                if self.player.playState == self.player.STATE_PLAYING:
                    util.DEBUG_LOG("SeekDialog.buffer: Waiting for buffer to reach {} (is: {}), pausing"
                                   .format(sensibleBufferPerc, currentBufferPerc))
                    self.player.pause()
                    wasPlaying = True

                waitMax = util.addonSettings.bufferWaitMax
                waitExceeded = False
                self.waitingForBuffer = True
                self.showOSD(focusButton=False)
                with busy.BusyClosableMsgContext() as bc:
                    waitedFor = self._bufferWaitLoop(bc, waitMax, sensibleBufferPerc)

                    # buffer wait canceled via busy window
                    if bc.shouldClose:
                        self._abortBufferWait = True

                    # buffer timed out
                    if waitedFor >= waitMax:
                        waitExceeded = True

                self.waitingForBuffer = False

                if waitExceeded or self._abortBufferWait:
                    if not self._abortBufferWait:
                        util.showNotification(util.T(32917, "Couldn't fill buffer in time ({}s)").format(waitMax),
                                              header="Buffer")
                    self.stop()
                    return True

                if self.player.playState == self.player.STATE_PAUSED and wasPlaying:
                    # resume
                    util.DEBUG_LOG("SeekDialog.buffer: Buffer filled, resuming")
                    self.player.pause()
                    return True
            else:
                util.DEBUG_LOG("SeekDialog.buffer: Buffer already filled, not waiting for buffer")

        else:
            wait = util.addonSettings.bufferInsufficientWait
            util.DEBUG_LOG("SeekDialog.buffer: Buffer is too small for us to see, waiting {} seconds", wait)
            self.waitingForBuffer = True

            wasPlaying = False
            if self.player.playState == self.player.STATE_PLAYING:
                self.player.pause()
                wasPlaying = True

            with busy.BusyClosableMsgContext() as bc:
                self._bufferWaitInsufficient(bc, wait)
                self.waitingForBuffer = False
                if self.player.playState == self.player.STATE_PAUSED and wasPlaying:
                    self.player.pause()
                return True

    def seekBehind(self):
        to = self.trueOffset()
        # make sure we're at least seeking behind 1500ms when we're using alternate seek
        amount = max(self.resumeSeekBehind, 1500) if self.useAlternateSeek else self.resumeSeekBehind
        if ((not self.resumeSeekBehindOnlyDP or self.isDirectPlay)
                and self.resumeSeekBehind and to > amount):
            util.DEBUG_LOG("SeekDialog: Seeking back from {} to {}", to, to - amount)
            self.doSeek(max(to - amount, 0), skip_alt_seek_fix=True)

    def onPlayBackResumed(self):
        util.DEBUG_LOG("SeekDialog: OnPlaybackResumed")
        if self._ignoreInput:
            self._ignoreInput = False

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

    def onAVChange(self):
        util.DEBUG_LOG("SeekDialog: OnAVChange: DPO: {0}, offset: {1}", self.DPPlayerOffset, self.offset)

        # wait for buffer if we're not expecting a seek
        if not self.handler.seekOnStart and util.getSetting("slow_connection") and not self.waitingForBuffer:
            # fixme: not sure why this is necessary, but something breaks when playing back a next item from playback
            #        that doesn't have a seek value. Adding a slight delay here fixes that. Timing issue?
            xbmc.sleep(100)
            self.tick(waitForBuffer=True)
            return

    def onAVStarted(self):
        util.DEBUG_LOG("SeekDialog: OnAVStarted: DPO: {0}, offset: {1}", self.DPPlayerOffset, self.offset)
        if self._ignoreInput:
            self._ignoreInput = False

        self.ldTimer and self.syncTimeKeeper()

    def onPlayBackStarted(self):
        util.DEBUG_LOG("SeekDialog: OnPlaybackStarted")
        if self._ignoreInput:
            self._ignoreInput = False

        self.ldTimer and self.syncTimeKeeper()

    def onPlayBackPaused(self):
        util.DEBUG_LOG("SeekDialog: OnPlaybackPaused")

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

    def onPlayBackSeek(self, stime, offset):
        util.DEBUG_LOG("SeekDialog: OnPlaybackSeek: {0}, {1}", stime, offset)
        self.idleTime = None
        self.ldTimer and self.syncTimeKeeper()

    def onPlayBackStopped(self):
        util.DEBUG_LOG("SeekDialog: OnPlayBackStopped")
        self.killTimeKeeper()

    def onPlayBackEnded(self):
        util.DEBUG_LOG("SeekDialog: OnPlayBackEnded")
        self.killTimeKeeper()

    def onPlayBackFailed(self):
        util.DEBUG_LOG("SeekDialog: OnPlayBackFailed")
        self.killTimeKeeper()

    def syncTimeKeeper(self):
        if not self.handler.player.playerObject:
            return

        if not self.handler.player.isExternal:
            self.timeKeeperTime = self.trueOffset()#int(self.handler.player.getTime() * 1000)
        else:
            # special case for external players - we don't know the actual progress, but we can make an educated guess
            # for the start point
            if not self.timeKeeperTime:
                self.timeKeeperTime = self.baseOffset or self.handler.seekOnStart
                if self.timeKeeperTime is None:
                    self.timeKeeperTime = 0

        if not self.timeKeeper:
            self.timeKeeper = plexapp.util.RepeatingCounterTimer(1.0, self.onTimeKeeperCallback)
        self.onTimeKeeperCallback(tick=False)
        self.timeKeeper.reset()

    def killTimeKeeper(self):
        keeper = self.timeKeeper
        if keeper:
            try:
                keeper.stop()
                self.timeKeeper = None
            except:
                util.ERROR("Couldn't stop timeKeeper")

    def _idleClockHeld(self):
        """True while a pause is the OSD's own and must not start the idle clock."""
        return False

    def onTimeKeeperCallback(self, tick=True):
        """
        called by playbackTimer periodically, sets playback time/ends in UI
        """
        force_tick = self.handler.player.isExternal

        # we might be a little early on slower systems
        if not force_tick:
            if not self.started or not self.handler.player.playerObject:
                return

            if self.stopPlaybackOnIdle:
                if self.idleTime and time.time() - self.idleTime >= self.stopPlaybackOnIdle:
                    util.LOG("Player has been idle for {}s, stopping.", int(time.time() - self.idleTime))
                    self.idleTime = None
                    keeper = self.timeKeeper
                    if keeper:
                        keeper.cancel()
                    self.handler.stoppedManually = True
                    self.sendTimeline(state=self.player.STATE_STOPPED)
                    self.handler.player.stopAndWait()
                    return

                if not self.idleTime and not self._idleClockHeld() and xbmc.getCondVisibility('Player.Paused'):
                    self.idleTime = time.time()

        # force_tick is enabled when we're using an external player. In this case we simply count the time spent while
        # the external player is open and report that to the PMS
        if tick and (xbmc.getCondVisibility('Player.HasVideo + Player.Playing') or force_tick):
            self.timeKeeperTime += 1000
            self.playbackTime += 1000

        if force_tick:
            return

        # Update buffer state in PPI if open and old Kodi version
        if util.KODI_BUILD_NUMBER < 2090821 and self.getProperty('show.PPI'):
            try:
                cache = int(xbmc.getInfoLabel('Player.ProgressCache')) - int(xbmc.getInfoLabel('Player.Progress'))
                self.setProperty('ppi.Buffered', str(cache))
            except:
                pass

        # Only updateCurrent when not in DirectPlay mode. Otherwise the Kodi time functions will be used by the skin.
        if self.isDirectPlay:
            return

        self.updateCurrent(
            update_position_control=not self._seeking and not self._applyingSeek, atOffset=self.timeKeeperTime)

    @property
    def countingDownMarker(self):
        with self._getMarkerLock():
            countdown = self._currentMarker.get("countdown") if self._currentMarker else None
            return bool(
                countdown is not None
                and countdown >= 0
                and self.getProperty('show.markerSkip')
            )

    @countingDownMarker.setter
    def countingDownMarker(self, val):
        with self._getMarkerLock():
            if not val and self._currentMarker:
                self._currentMarker["countdown"] = None
                self.setProperty('marker.countdown', '')

    def handleFinalMarker(self, marker_def, immediate=False, context="MarkerAutoSkip"):
        # final marker is _not_ at the end of video, seek and do nothing
        if marker_def["marker"].endTimeOffset < self.duration - FINAL_MARKER_NEGOFF:
            target = marker_def["marker"].endTimeOffset
            util.DEBUG_LOG(
                "{}: Skipping final marker, its endTime is too early, "
                "though, seeking and playing back", context)
            self.doSeek(target)
            return False

        # the viewer (or the countdown) ends the video here, from the button's lead-in too: the credits count as reached,
        # as the end-of-video timeline below tells Plex
        if hasattr(self.handler, "creditMarkerHit"):
            self.handler.creditMarkerHit = "final"

        # tell plex we've arrived at the end of the video
        self.sendTimeline(state=self.player.STATE_STOPPED, t=self.duration - 1000)

        # go to next video immediately (post play or next episode on bingeMode)
        if self.handler.playlist and self.handler.playlist.hasNext():
            if util.MONITOR.tv_standby:
                util.DEBUG_LOG("{}: TV in standby, stopping instead of auto-advancing", context)
                self.handler.endedManually = True
                self.player.stop()
                return True
            if self.bingeMode or self.skipPostPlay:
                if not self.handler.queuingNext:
                    # skip final marker
                    util.DEBUG_LOG("{}: {} final marker, going to next video", context,
                        immediate and "Immediately skipping" or "Skipping")
                    self.prepareNewPlayback(queuing_next=True, ignore_tick=True, ignore_input=True, with_timeline=False)
                    self.player.stop()
                return True
            else:
                util.DEBUG_LOG("{}: Skipping final marker in episode, stopping", context)
                self.handler.endedManually = True
                self.player.stop()
                return True
        else:
            util.DEBUG_LOG("{}: Skipping final marker, stopping", context)
            self.stop()
        return False

    def sendTimeline(self, state=None, t=None, ensureFinalTimelineEvent=True):
        self.handler.updateNowPlaying(state=state, t=t, overrideChecks=True)
        if ensureFinalTimelineEvent:
            self.handler.ignoreTimelines = True
            # kill previous timeline data
            plexapp.util.APP.nowplayingmanager.reset()

    def _selectCurrentMarker(self):
        if self._applyingSeek:
            return
        with self._getMarkerLock():
            markerDef = self._currentMarker
            marker = markerDef.get("marker") if markerDef else None
            if not marker:
                return
            final = getattr(marker, "final", False)
            if self.countingDownMarker:
                self.countingDownMarker = False
                markerDef["markerAutoSkipped"] = True
            if not final:
                self.setProperty('show.markerSkip', '')
                self.setProperty('show.markerSkip_OSDOnly', '')
                markerDef["skipped"] = True
        if final:
            return self.handleFinalMarker(markerDef, immediate=False, context="MarkerSkip")
        util.DEBUG_LOG('MarkerSkip: Skipping marker'
                       ' {} (final: {}, to: {}, offset: {})'.format(marker, final, marker.endTimeOffset,
                                                                    MARKER_END_JUMP_OFF))
        self.doSeek(marker.endTimeOffset + MARKER_END_JUMP_OFF)
        self.hideOSD(skipMarkerFocus=True)
        if marker.type == "credits":
            # non-final marker
            setattr(self, markerDef["markerAutoSkipShownTimer"], None)
            self.resetAutoSeekTimer(None)

    def _handleSkipMarkerBack(self):
        with self._getMarkerLock():
            counting = self.countingDownMarker
            # checked and cancelled under one hold: a tick between the two may put another marker's countdown on show
            cancelled = counting and util.addonSettings.skipMarkerTimerCancel
            if cancelled:
                self.displayMarkers(cancelTimer=True)
        if counting:
            if cancelled:
                if not self.osdVisible():
                    self.setFocusId(self.NO_OSD_BUTTON_ID)
                return True
            return False
        if self.getProperty('show.markerSkip') and not self.getProperty('show.markerSkip_OSDOnly'):
            with self._getMarkerLock():
                self.setProperty('show.markerSkip', '')
                self.setProperty('show.markerSkip_OSDOnly', '1')
                markerDef = self._currentMarker
                if markerDef:
                    markerDef["hidden"] = True
            self._updateOSDSignal()
            return True
        return False

    def _handleCountdownAction(self, action, controlID):
        if controlID == self.BIG_SEEK_LIST_ID:
            return False
        if not (util.addonSettings.skipMarkerTimerCancel or util.addonSettings.skipMarkerTimerImmediate):
            return False
        with self._getMarkerLock():
            if not self.countingDownMarker:
                return False
            if util.addonSettings.skipMarkerTimerCancel and \
                    action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
                should_cancel = True
                should_immediate = False
            elif (util.addonSettings.skipMarkerTimerImmediate
                  and action == xbmcgui.ACTION_SELECT_ITEM
                  and self._currentMarker is not None
                  and self._currentMarker.get("countdown") is not None):
                should_cancel = False
                should_immediate = True
            else:
                return False
            if should_cancel:
                # under the lock that checked the countdown: a tick may put another marker's on show after it
                self.displayMarkers(cancelTimer=True)
                return True
        if should_immediate:
            self.displayMarkers(immediate=True)
            self.hideOSD(skipMarkerFocus=True)
            return True
        return False

    def cancelMarkerTimerForSeek(self):
        """A seek is being applied: the playhead's marker's countdown is cancelled, no auto-skip. One the seek preview
        shows (another marker's, or none at the playhead) is just cleared: the marker the seek lands in still auto-skips."""
        with self._getMarkerLock():
            if not self.countingDownMarker:
                return
            owner = self._currentMarker
            if owner is self.getCurrentMarkerDef():
                self.displayMarkers(cancelTimer=True)
                return
            self.countingDownMarker = False
            setattr(self, owner["markerAutoSkipShownTimer"], None)
            self.setProperty('show.markerSkip', '')
            self.setProperty('show.markerSkip_OSDOnly', '')
            self.setProperty('marker.countdown', '')
            self._currentMarker = None
        self._updateOSDSignal()

    def displayMarkers(self, cancelTimer=False, immediate=False, onlyReturnIntroMD=False, setSkipped=False,
                       offset=None, setMarkersSkipped=False):

        if setMarkersSkipped:
            with self._getMarkerLock():
                cnt = 0
                for markerDef in self.markers:
                    if markerDef["marker"].startTimeOffset < offset:
                        markerDef["markerAutoSkipped"] = True
                        cnt += 1
                total = len(self.markers)
            util.DEBUG_LOG("Markers: Skipping {}/{} markers that are before offset {}", cnt,
                           total, offset)
            return

        autoSkipMarkerDef = None
        shouldFocusMarker = False
        updateSignal = False
        cancelled = False

        with self._getMarkerLock():
            # read with the markers: a cancel or tick waiting on the lock may change them
            playState = self.player.playState
            osdVisible = self.osdVisible()

            # Button visibility includes a lead-in and may be disabled altogether.
            # Only the actual playhead can advance the watched threshold.
            if (offset is None and not self._seeking and not onlyReturnIntroMD
                    and self.markers and hasattr(self.handler, "creditMarkerHit")):
                offset = self.trueOffset()
                for entry in self.markers:
                    marker = entry["marker"]
                    if entry["marker_type"] == "credits" and marker.startTimeOffset <= offset:
                        if getattr(marker, "final", False):
                            self.handler.creditMarkerHit = "final"
                        elif not self.handler.creditMarkerHit:
                            self.handler.creditMarkerHit = "first"

            markerDef = self.getCurrentMarkerDef(offset=offset)

            if cancelTimer:
                # the countdown on show (_currentMarker) is cancelled, which may be one the timeline previews,
                # not the playhead's marker
                owner = self._currentMarker
                if owner and self.countingDownMarker:
                    self.countingDownMarker = False
                    owner["markerAutoSkipped"] = True
                    owner["hidden"] = True
                    setattr(self, owner["markerAutoSkipShownTimer"], None)
                    self.setProperty('show.markerSkip', '')
                    updateSignal = not onlyReturnIntroMD
                cancelled = True
            elif not markerDef:
                # no marker to display, hide it
                self.setProperty('show.markerSkip', '')
                self.setProperty('show.markerSkip_OSDOnly', '')
                self.setProperty('marker.countdown', '')
                updateSignal = not onlyReturnIntroMD

                # this might be counter intuitive, but self._currentMarker is a reference to a dict
                if self._currentMarker:
                    self._currentMarker["countdown"] = None
                    setattr(self, self._currentMarker["markerAutoSkipShownTimer"], None)
                self._currentMarker = None

                if self._resetMarkersOnExit:
                    # Out of every marker's window: each starts afresh next time, shown on its own again, whether its
                    # button timed out, was dismissed (Back) or was used. Not markerAutoSkipped: seeking back into a
                    # marker that's been auto-skipped (or was before a resume point) mustn't auto-skip it again.
                    for md in self.markers or ():
                        md["hidden"] = False
                        md["skipped"] = False
            else:
                # getCurrentMarkerDef might have overridden the startTimeOffset, use that
                startTimeOff = markerDef["overrideStartOff"] if markerDef["overrideStartOff"] is not None else \
                    markerDef["marker"].startTimeOffset

                markerAutoSkip = getattr(self, markerDef["markerAutoSkip"])

                # don't skip the credits marker on the last available episode
                if markerDef["marker_type"] == "credits" and self.bingeMode and self.handler.playlist and \
                        not self.handler.playlist.hasNext():
                    markerAutoSkip = False

                markerAutoSkipped = markerDef["markerAutoSkipped"]

                sTOffWThres = startTimeOff + util.addonSettings.autoSkipOffset * 1000

                # we just want to return an early marker if we want to autoSkip it, so we can tell the handler to seekOnStart
                if onlyReturnIntroMD and markerDef["marker_type"] == "intro" and markerAutoSkip:
                    if startTimeOff <= 2000 and not markerDef["markerAutoSkipped"]:
                        if setSkipped:
                            markerDef["markerAutoSkipped"] = True
                        return markerDef["marker"].endTimeOffset + MARKER_END_JUMP_OFF
                    return False
                if onlyReturnIntroMD:
                    # only that question (seekOnStart): no other marker's display or skip
                    return False

                isNew = False
                if markerAutoSkip and not markerAutoSkipped and markerDef["countdown"] is None:
                    # a new marker's countdown, before the check below: one due already (0) skips on this tick
                    # fixme: round might not be right here, but who cares
                    to = self.trueOffset()
                    # set the countdown to either the auto skip offset, or, if we're already "inside" the marker
                    # time area through seeking, at max the difference between the current offset and the end of
                    # the video
                    markerDef["countdown"] = int(
                        max(
                            round((sTOffWThres - to) / 1000.0) + 1,
                            0, min(util.addonSettings.autoSkipOffset, int((self.duration - to) / 1000.0))
                        )
                    )
                    isNew = True

                # never on its own while paused or choosing a seek (displayMarkers() runs then too)
                autoSkippingNow = markerDef \
                    and markerAutoSkip \
                    and not markerAutoSkipped \
                    and not self._navigatedViaMarkerOrChapter \
                    and (immediate or (not self._seeking and playState == self.player.STATE_PLAYING)) \
                    and (markerDef["countdown"] == 0 or startTimeOff == 0 or immediate)
                # and (startTimeOff == 0 or sTOffWThres <= self.offset) \

                # auto skip marker
                # delay marker autoskip by autoSkipOffset to avoid cutting off content at the expense of being
                # slightly too late
                if autoSkippingNow:
                    markerDef["markerAutoSkipped"] = True
                    setattr(self, markerDef["markerAutoSkipShownTimer"], None)
                    self.setProperty('show.markerSkip', '')
                    self.setProperty('show.markerSkip_OSDOnly', '')
                    self.countingDownMarker = False
                    markerDef["countdown"] = None
                    autoSkipMarkerDef = markerDef
                    updateSignal = not onlyReturnIntroMD
                else:
                    # got a marker, display logic
                    # hide marker into OSD after a timeout
                    # fixme: "markerAutoSkipShownTimer" should be "markerSkipShownTimer"
                    timer = getattr(self, markerDef["markerAutoSkipShownTimer"])

                    if timer is None or playState == self.player.STATE_PAUSED \
                            or (self._restartMarkerTimerOnOSD and osdVisible):
                        setattr(self, markerDef["markerAutoSkipShownTimer"], time.time())

                    else:
                        # if we've not already OSD-hidden the marker manually, check its timeout
                        if not self.getProperty('show.markerSkip_OSDOnly'):
                            if timer + getattr(self, markerDef["markerSkipBtnTimeout"]) <= time.time():
                                self.setProperty('show.markerSkip_OSDOnly', '1')
                                markerDef["hidden"] = True
                            else:
                                self.setProperty('show.markerSkip_OSDOnly', '')

                    # no marker auto skip and not yet skipped or not yet auto skipped, normal display
                    if (markerAutoSkip and not markerAutoSkipped) or (not markerAutoSkip and not markerDef["skipped"]):
                        self.setProperty('show.markerSkip', '1')
                        if not markerDef["hidden"]:
                            self.setProperty('show.markerSkip_OSDOnly', '')
                    # marker auto skip and already skipped, or no autoskip and manually skipped - hide in OSD
                    else:
                        self.setProperty('show.markerSkip_OSDOnly', '1')

                    # set marker name, count down
                    if markerAutoSkip and not markerAutoSkipped:
                        # a second of playback per tick - not while seeking, which calls this per step too (seekByOffset())
                        if playState == self.player.STATE_PLAYING and not osdVisible and not self._seeking:
                            markerDef["countdown"] = max(0, markerDef["countdown"] - 1)
                        if isNew:
                            markerDef["countdown_initial"] = markerDef["countdown"]

                        self.setProperty('marker.countdown', '1')

                        if markerDef["countdown"] > 0:
                            markerName = "{} ({})".format(markerDef["autoSkipName"], markerDef["countdown"])
                        else:
                            markerName = "  {}   ".format(markerDef["autoSkipName"])
                    else:
                        markerName = markerDef["name"]
                    self.setProperty('skipMarkerName', markerName)

                    # store current marker
                    self._currentMarker = markerDef

                    # focus marker if OSD is hidden, last focus wasn't the marker button and we're not auto skipping this marker -
                    # nor seeking: OK applies the seek then, and would skip instead (it takes focus once the seek's landed)
                    if not osdVisible and not self._seeking and self.lastFocusID != self.SKIP_MARKER_BUTTON_ID and \
                            not self.getProperty('show.markerSkip_OSDOnly') and self.getProperty('show.markerSkip') \
                            and not markerAutoSkip:
                        shouldFocusMarker = True
                    updateSignal = not onlyReturnIntroMD

        if autoSkipMarkerDef is not None:
            if updateSignal:
                self._updateOSDSignal()
            self.resetAutoSeekTimer(None)

            if getattr(autoSkipMarkerDef["marker"], "final", False):
                return self.handleFinalMarker(autoSkipMarkerDef, immediate=immediate)

            util.DEBUG_LOG('MarkerAutoSkip: Skipping marker {}', autoSkipMarkerDef["marker"])
            self.doSeek(autoSkipMarkerDef["marker"].endTimeOffset + MARKER_END_JUMP_OFF)
            return True

        if shouldFocusMarker:
            self.setFocusId(self.SKIP_MARKER_BUTTON_ID)
        if updateSignal:
            self._updateOSDSignal()
        if not markerDef or cancelled:
            return False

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
            if waitForBuffer:
                cont = self.waitForBuffer()
                if not cont:
                    return

            if (self.pausedAt and self.resumeSeekBehindPause and
                    time.time() - self.pausedAt >= self.resumeSeekBehindAfter):
                self.seekBehind()
                self.pausedAt = None
                return

            # Seek callbacks report the requested target; keyframe playback may
            # land earlier. Refresh before marker selection and countdown updates.
            try:
                self.offset = offset or int(self.handler.player.getTime() * 1000)
            except RuntimeError:  # Playback has stopped
                self.resetSeeking()
                return

            if self.player.playState == self.player.STATE_PLAYING:
                self.idleTime = None

            # invisibly sync low-drift timer to current playback every X seconds, as Player.getTime() can be wildly off
            if self.ldTimer and not self.osdVisible() and self.timeKeeper and self.timeKeeper.ticks >= 60:
                self.syncTimeKeeper()

            cancelTick = False
            # don't auto skip while we're initializing and waiting for the handler to seek on start
            if (offset is None and not self.handler.seekOnStart and not self.handler.waitingForSOS
                    and not self.handler.seekBackTo and self.player.playState == self.player.STATE_PLAYING):
                cancelTick = self.displayMarkers()
            else:
                # Paused frames can still change picture or animated button bounds.
                self._updateOSDSignal()

            if cancelTick:
                return

            if xbmc.getCondVisibility('Window.IsActive(busydialog) + !Player.Caching'):
                util.DEBUG_LOG('SeekDialog: Possible stuck busy dialog - closing')
                xbmc.executebuiltin('Dialog.Close(busydialog,1)')

            if not self.hasDialog and not self.playlistDialogVisible and self.osdVisible():
                t = time.time()
                # with a customizable OSD hide timeout, OSD hide timeout might happen before autoSeekTimeout;
                # in case we're still waiting for a seek, postpone OSD hiding
                if self.timeout is not None and t > self.timeout and (not self.autoSeekTimeout or self.autoSeekTimeout < self.timeout < t):
                    xbmc.executebuiltin('Dialog.Close(videoosd,true)')
                    xbmc.executebuiltin('Dialog.Close(seekbar,true)')
                    if not xbmc.getCondVisibility('Window.IsActive(videoosd) | Player.Rewinding | Player.Forwarding'):
                        self.hideOSD()

        if offset or self.initialized:
            if not self.initialized:
                self.offset = offset

            if offset or (self.autoSeekTimeout and time.time() >= self.autoSeekTimeout and
                          self.offset != self.selectedOffset):
                #off = offset is not None and offset or None
                #self.doSeek(off)
                if (not self.useAlternateSeek or
                        (((self.selectedOffset and abs(self.selectedOffset - self.offset) >= util.addonSettings.altseekValidSeekWindow)
                          or not self.selectedOffset) and not self.handler.waitingForSOS and not self.handler.seekBackTo)):
                    util.DEBUG_LOG("SeekDialog: Tick: Seek: {}, {}, {}", self.offset, self.selectedOffset, util.addonSettings.altseekValidSeekWindow)
                    self.resetAutoSeekTimer(None)
                    self.doSeek()
                    return True

            if self.isDirectPlay or not self.ldTimer:
                self.updateCurrent(update_position_control=not self._seeking and not self._applyingSeek)

    @property
    def playlistDialogVisible(self):
        return self._playlistDialogVisible

    @playlistDialogVisible.setter
    def playlistDialogVisible(self, value):
        self._playlistDialogVisible = value
        self.setProperty('playlist.visible', '1' if value else '')

    def showPlaylistDialog(self):
        self.playlistDialog = PlaylistDialog.create(show=False, handler=self.handler, item_states=self._item_states)
        self.playlistDialogVisible = True
        self.playlistDialog.doModal()
        self.resetTimeout()
        if self.playlistDialog:
            self.playlistDialog.doClose()
            self.setFocusId(self.PLAYLIST_BUTTON_ID)
        self.playlistDialog = None
        self.playlistDialogVisible = False

    def osdVisible(self):
        return xbmc.getCondVisibility('Control.IsVisible(801)')

    def _standaloneMarkerVisible(self):
        return (self.getBoolProperty('initialized') and self.getBoolProperty('show.markerSkip') and
                not self.getBoolProperty('show.markerSkip_OSDOnly'))

    def _updateOSDSignal(self):
        if self._closing:
            return
        needsMarker = True
        if not self.getBoolProperty('show.OSD') and self._standaloneMarkerVisible():
            needsMarker = markerNeedsOSD(self._winID, self.SKIP_MARKER_BUTTON_ID)
        # Native label reads may yield while the dialog is being retired.
        if self._closing:
            return
        osd_open = self.getBoolProperty('show.OSD')
        active = osd_open or (self._standaloneMarkerVisible() and needsMarker)
        util.setGlobalProperty('show_osd', '1' if osd_open else '')
        util.setGlobalProperty('osd_active', '1' if active else '')

    def showOSD(self, focusButton=True):
        self.setProperty('show.OSD', '1')
        self._updateOSDSignal()
        xbmc.executebuiltin('Dialog.Close(videoosd,true)')
        if xbmc.getCondVisibility('Player.showinfo'):
            xbmc.executebuiltin('Action(Info)')

        if focusButton:
            self.setFocusId(self.PLAY_PAUSE_BUTTON_ID)

    def hideOSD(self, skipMarkerFocus=False, closing=False):
        util.DEBUG_LOG("SeekDialog: HideOSD: {}, {}", skipMarkerFocus, closing)
        self.setProperty('show.OSD', '')
        if closing:
            self._closing = True
            util.setGlobalProperty('show_osd', '')
            util.setGlobalProperty('osd_active', '')
            return

        self.setFocusId(self.NO_OSD_BUTTON_ID)
        if not skipMarkerFocus and not self.getProperty('show.markerSkip_OSDOnly') \
                and self.getProperty('show.markerSkip') and not self.countingDownMarker:
            self.setFocusId(self.SKIP_MARKER_BUTTON_ID)

        self.resetSeeking()
        self._osdHideAnimationTimeout = time.time() + self.OSD_HIDE_ANIMATION_DURATION

        self._closePlaylistDialog()
        self._updateOSDSignal()

    def _closePlaylistDialog(self):
        if self.playlistDialog:
            self.playlistDialog.doClose()
            self.playlistDialogVisible = False
            self.playlistDialog = None


class PlaylistDialog(kodigui.BaseDialog, SpoilersMixin):
    xmlFile = 'script-plex-video_current_playlist.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    LI_AR16X9_THUMB_DIM = (178, 100)
    LI_SQUARE_THUMB_DIM = (100, 100)

    PLAYLIST_LIST_ID = 101
    PLAYLIST_SCROLLBAR_ID = 152

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        SpoilersMixin.__init__(self, *args, **kwargs)
        self.handler = kwargs.get('handler')
        self.item_states = kwargs.get('item_states', {})
        self.playlist = self.handler.playlist

    def onFirstInit(self):
        if kodigui.themeShipsTemplates():
            menu_colors.apply_palette(self, neutral=True)
        self.handler.player.on('playlist.changed', self.playQueueCallback)
        self.handler.player.on('session.ended', self.sessionEnded)
        self.playlistListControl = kodigui.ManagedControlList(self, self.PLAYLIST_LIST_ID, 6)
        self.fillPlaylist()
        self.updatePlayingItem()
        self.setFocusId(self.PLAYLIST_LIST_ID)

    def onReInit(self):
        self.updatePlayingItem()
        self.setFocusId(self.PLAYLIST_LIST_ID)

    def doClose(self, **kw):
        if self.handler:
            self.handler.player.off('playlist.changed', self.playQueueCallback)
            self.handler.player.off('session.ended', self.sessionEnded)
        self.handler = None
        self.playlist = None
        super(PlaylistDialog, self).doClose()

    def onClick(self, controlID):
        if controlID == self.PLAYLIST_LIST_ID:
            self.playlistListClicked()

    def onAction(self, action):
        controlID = self.getFocusId()
        if action == xbmcgui.ACTION_MOVE_LEFT:
            if controlID == self.PLAYLIST_LIST_ID:
                self.doClose()
                return
            elif controlID == self.PLAYLIST_SCROLLBAR_ID:
                self.setFocusId(self.PLAYLIST_LIST_ID)
        super(PlaylistDialog, self).onAction(action)

    def playlistListClicked(self):
        mli = self.playlistListControl.getSelectedItem()
        if not mli:
            return
        self.handler.player.trigger("action", action="playAt", pos=mli.pos())

    def sessionEnded(self, **kwargs):
        util.DEBUG_LOG('PlaylistDialog: Session ended - closing')
        self.doClose()

    def createListItem(self, pi):
        if pi.type == 'episode':
            return self.createEpisodeListItem(pi)
        elif pi.type in ('movie', 'clip'):
            return self.createMovieListItem(pi)

    def createEpisodeListItem(self, episode):
        label2 = u'{0} \u2022 {1}'.format(
            episode.grandparentTitle,
            u'{0} \u2022 {1}'.format(T(32310, 'S').format(episode.parentIndex), T(32311, 'E').format(episode.index))
        )
        title = episode.title
        thumbnail_opts = {}
        no_spoilers = self.getNoSpoilers(episode)
        if no_spoilers != "off":
            hide_spoilers = self.hideSpoilers(episode)
            if hide_spoilers:
                if self.noTitles:
                    title = T(33008, '')
                thumbnail_opts = self.getThumbnailOpts(episode, hide_spoilers=hide_spoilers)

        blur = thumbnail_opts.get('blur') or 0
        deferred = []
        thumb = self.episodeThumbURL(
            episode, *self.LI_AR16X9_THUMB_DIM, blur=blur,
            on_blurred=(lambda path, d=deferred: d[0].setThumbnailImage(path) if d and not getattr(self, '_closing', False) else None) if blur else None,
        )
        mli = kodigui.ManagedListItem(title, label2,
                                      thumbnailImage=thumb,
                                      data_source=episode)
        deferred.append(mli)
        mli.setProperty('track.duration', util.durationToShortText(episode.duration.asInt()))
        mli.setProperty('video', '1')
        mli.setProperty('unwatched', not episode.isWatched and '1' or '')
        mli.setProperty('watched', episode.isPlayed and '1' or '')
        return mli

    def createMovieListItem(self, movie):
        mli = kodigui.ManagedListItem(movie.title, movie.year,
                                      thumbnailImage=movie.art.asTranscodedImageURL(*self.LI_AR16X9_THUMB_DIM),
                                      data_source=movie)
        mli.setProperty('track.duration', util.durationToShortText(movie.duration.asInt()))
        mli.setProperty('video', '1')
        mli.setProperty('unwatched', not movie.isWatched and '1' or '')
        mli.setProperty('watched', movie.isPlayed and '1' or '')
        return mli

    def playQueueCallback(self, **kwargs):
        # 'playlist.changed' is triggered from the player and can dispatch off the
        # GUI thread. If the dialog is closing/closed (doClose sets _closing=True and
        # handler=None before super().doClose() tears down the controls), the
        # ControlList's underlying guilib object is gone — calling getSelectedItem()
        # (-> getSelectedPosition()) on it would use-after-free and crash. Bail.
        if self._closing or not self.handler:
            return
        mli = self.playlistListControl.getSelectedItem()
        if not mli:
            return
        pi = mli.dataSource
        plexID = pi['comment'].split(':', 1)[0]
        viewPos = self.playlistListControl.getViewPosition()

        self.fillPlaylist()

        for ni in self.playlistListControl:
            if ni.dataSource['comment'].split(':', 1)[0] == plexID:
                self.playlistListControl.selectItem(ni.pos())
                break

        xbmc.sleep(100)

        newViewPos = self.playlistListControl.getViewPosition()
        if viewPos != newViewPos:
            diff = newViewPos - viewPos
            self.playlistListControl.shiftView(diff, True)

    def updatePlayingItem(self):
        playing = self.handler.player.video.ratingKey
        selectIndex = None
        for (index, mli) in enumerate(self.playlistListControl):
            isMLI = mli.dataSource.ratingKey == playing
            mli.setProperty('playing', isMLI and '1' or '')
            if isMLI:
                selectIndex = index

        if selectIndex is not None:
            self.playlistListControl.setSelectedItemByPos(selectIndex)

    def fillPlaylist(self):
        items = []
        idx = 1
        for pi in self.playlist.items():
            # mark watched items in playlist during current playback session
            if self.handler.getProgressForItem(str(pi.ratingKey), None) is True:
                pi.set('viewCount',pi.get('viewCount', 0).asInt() + 1)
                pi.set('viewOffset', 0)

            mli = self.createListItem(pi)
            if mli:
                mli.setProperty('track.number', str(idx))
                mli.setProperty('progress', util.getProgressImage(mli.dataSource,
                                                      view_offset=self.handler.getProgressForItem(str(pi.ratingKey), None)))
                items.append(mli)
                idx += 1

        self.playlistListControl.reset()
        self.playlistListControl.addItems(items)
