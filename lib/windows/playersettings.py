from __future__ import absolute_import

import plexnet
from kodi_six import xbmc
from kodi_six import xbmcgui

from lib import menu_colors
from lib import metadata
from lib import util
from lib.util import T
from lib.language_util import getNativeLanguages
from . import dialog
from . import kodigui
from .dialog import showOptionsDialog
from .mixins.subtitledl import PlexSubtitleDownloadMixin

OSD_MENU_ANCHOR = (1904, 976, 'bottom-right')


class VideoSettingsDialog(kodigui.BaseDialog, util.CronReceiver, PlexSubtitleDownloadMixin, dialog.FloatingMenuFrameMixin):
    xmlFile = 'script-plex-video_settings_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    SETTINGS_LIST_ID = 100

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        PlexSubtitleDownloadMixin.__init__(self, *args, **kwargs)
        self.video = kwargs.get('video')
        self.viaOSD = kwargs.get('via_osd')
        self.nonPlayback = kwargs.get('non_playback')
        if not self.nonPlayback and kodigui.themeShipsTemplates():
            menu_colors.apply_palette(self, neutral=True)
        self.anchor = kwargs.get('anchor')
        if self.viaOSD and not self.anchor:
            self.anchor = OSD_MENU_ANCHOR
        if self.anchor:
            from . import windowutils
            windowutils.setSidebarFocus('')
        self.parent = kwargs.get('parent')
        self.sessionID = None
        if self.parent and self.parent.player:
            self.sessionID = self.parent.player.handler.sessionID
        self.roundRobin = kwargs.get('round_robin', True)
        self.lastSelectedItem = 0
        # the Modern (2027) theme's OSD (seekdialog_modern2027.Modern2027SeekDialog): Repeat, Shuffle and VS10 Mode as rows - its OSD has no
        # buttons for them - Download subtitles, Subtitle Delay and auto-sync in the Subtitles picker, and Kodi's
        # settings windows as one row
        self.modern2027Osd = bool(self.viaOSD and getattr(self.parent, 'MODERN2027_OSD', False))
        self.shuffleAsked = None  # the shuffle state last asked for, until the play queue has it
        self.vs10Asked = None  # the VS10 mode last asked for, until the player reports it

        if not self.video.mediaChoice:
            playerObject = plexnet.plexplayer.PlexPlayer(self.video)
            playerObject.build()

    def onFirstInit(self):
        dialog.registerFloatingMenu(self)
        self.settingsList = kodigui.ManagedControlList(self, self.SETTINGS_LIST_ID, 6)
        menu_colors.apply_palette(self, neutral=not self.nonPlayback)
        if kodigui.themeShipsTemplates():
            self.heading = '' if self.nonPlayback else T(32925, 'Playback Settings').upper()
        else:
            self.heading = T(32343, 'Settings')
        self.setProperty('heading', self.heading)
        if self.viaOSD:
            self.setProperty('via.OSD', '1')
        self.showSettings(True, focus=False)
        self.setProperty('initialized', '1')
        self.setFocusId(self.SETTINGS_LIST_ID)
        util.CRON.registerReceiver(self)

    def onAction(self, action):
        try:
            if not xbmc.getCondVisibility('Player.HasMedia') and not self.nonPlayback:
                self.doClose()
                return
        except:
            util.ERROR()

        if dialog.handleFloatingMenuAction(self, action, self.SETTINGS_LIST_ID, 'settingsList', 'editSetting'):
            return

        if self.roundRobin and action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) and \
                self.getFocusId() == self.SETTINGS_LIST_ID:
            to_pos = None
            last_index = self.settingsList.size() - 1
            if action == xbmcgui.ACTION_MOVE_UP and self.lastSelectedItem == 0 and self.settingsList.topHasFocus():
                to_pos = last_index

            elif action == xbmcgui.ACTION_MOVE_DOWN and self.lastSelectedItem == last_index \
                    and self.settingsList.bottomHasFocus():
                to_pos = 0

            if to_pos is not None:
                self.settingsList.setSelectedItemByPos(to_pos)
                self.lastSelectedItem = to_pos
                return

            self.lastSelectedItem = self.settingsList.control.getSelectedPosition()

        kodigui.BaseDialog.onAction(self, action)

    def onClick(self, controlID):
        if controlID == self.SETTINGS_LIST_ID:
            self.editSetting()

    def onClosed(self):
        dialog.unregisterFloatingMenu(self)
        util.CRON.cancelReceiver(self)

    def tick(self):
        if self.nonPlayback:
            return

        if not xbmc.getCondVisibility('Player.HasMedia'):
            self.doClose()
            return

    @property
    def qualityOverride(self):
        quality_type = self.video.getQualityType()
        return self.video.settings.getPrefOverride(quality_type, self.video.settings.getQualityIndex(quality_type))

    def showSettings(self, init=False, focus=True):
        video = self.video
        override = self.qualityOverride
        if override is not None and override < 16:
            current = T((32001, 32017, 32002, 32016, 32003, 32004, 32005, 32015, 32006, 32007, 32008, 32009, 32010,
                         32011)[16 - override])
        else:
            current = u'{0} {1} ({2})'.format(
                plexnet.util.bitrateToString(video.mediaChoice.media.bitrate.asInt() * 1000),
                video.mediaChoice.media.getVideoResolutionString(),
                video.mediaChoice.media.title or T(32001, 'Original')
            )

        audio, subtitle = self.getAudioAndSubtitleInfo()

        modern2027 = self.modern2027Osd or kodigui.themeShipsTemplates()
        more_props = {'more': '1'} if modern2027 else {}

        options = []
        if self.modern2027Osd and util.CE_VS10:
            # until the mode reads back as the one asked for, the row shows that one
            mode = currentVS10Mode()
            if self.vs10Asked is not None and self.vs10Asked != mode:
                mode = self.vs10Asked
            else:
                self.vs10Asked = None
            labels = dict((m, label) for m, label, _ in VS10_MODES())
            options.append(('vs10', T(34090, 'VS10 Mode'), labels.get(mode, ''), {'more': '1'}))

        options += [
            ('audio', T(32395, 'Audio'), audio, more_props),
            ('subs', T(32396, 'Subtitles'), subtitle, more_props),
            ('quality', T(32397, 'Quality'), u'{0}'.format(current), more_props),
        ]
        if not self.modern2027Osd:
            options.append(('download_subs', T(33703, "Download subtitles"), '', {'divider': '1'} if modern2027 else {}))
        else:
            options.append(('repeat', T(32934, 'Repeat'), self.REPEAT_LABELS()[self.parent.repeatMode()], {'more': '1'}))
            if self.parent.canShuffle():
                shuffled = self.parent.isShuffled()
                if self.shuffleAsked is not None and self.shuffleAsked != shuffled:
                    shuffled = self.shuffleAsked
                else:
                    self.shuffleAsked = None
                options.append(('shuffle', T(32935, 'Shuffle'), '', {'toggle': '1', 'checked': '1' if shuffled else ''}))
            # Kodi's own settings windows, one row: its picker lists them (kodiSettingsOptions())
            options.append(('kodi', T(35182, 'Kodi settings'), '', {'more': '1'}))

        if not self.nonPlayback and not self.modern2027Osd:
            options += [
                ('kodi_video', T(32398, 'Kodi Video Settings'), ''),
                ('kodi_audio', T(32399, 'Kodi Audio Settings'), ''),
            ]
            if util.KODI_VERSION_MAJOR >= 18:
                options.append(('kodi_subtitle', T(32492, 'Kodi Subtitle Settings'), ''))
                if xbmc.getCondVisibility('Player.HasResolutions'):
                    options.append(('kodi_resolutions', T(32968, 'Kodi Resolution Settings'), ''))
            if util.KODI_VERSION_MAJOR >= 20 and xbmc.getCondVisibility('System.HasCMS'):
                options.append(('kodi_colours', T(32967, 'Kodi Colour Settings'), ''))

        if self.viaOSD:
            is_elec = util.isELEC()
            showing_ppi = not is_elec and bool(
                self.parent.getProperty("show.PPI")
                or self.parent._playerDebugActive
                or self.parent._playerNativePPIActive
            )
            if self.modern2027Osd:
                label = T(32483, 'Hide Stream Info') if showing_ppi else T(35452, 'Stream Info')
                options.append((
                    'stream_info',
                    label,
                    '',
                    {'divider': '1'},
                ))
            elif showing_ppi:
                options += [
                    ('stream_info', T(32483, 'Hide Stream Info'), ''),
                ]
            else:
                options += [
                    ('stream_info', T(32484, 'Show Stream Info'), ''),
                ]

        items = []
        for o in options:
            item = kodigui.ManagedListItem(o[1], o[2], data_source=o[0])
            if modern2027:
                item.setProperty('menu', '1')
            if len(o) > 3 and o[3]:
                for key, value in o[3].items():
                    item.setProperty(key, value)
            items.append(item)
        if init:
            self.settingsList.reset()
            self.settingsList.addItems(items)
        else:
            self.settingsList.replaceItems(items)

        self.fitList(len(items))
        if focus:
            self.setFocusId(self.SETTINGS_LIST_ID)

    def fitList(self, rows):
        """Size and position the Modern (2027) floating frame to fit rows; PM4K widens the list away from the player."""
        if not kodigui.themeShipsTemplates():
            if self.nonPlayback:
                self.settingsList.setWidth(util.hscalei(1000))
            return
        dialog.fitFloatingFrame(self, rows, self.settingsList, has_heading=bool(getattr(self, 'heading', None)))

    @staticmethod
    def kodiSettingsOptions():
        """The Modern (2027) OSD's Kodi settings row's picker: (what to run, its name) for each of Kodi's settings windows."""
        options = [
            ('ActivateWindow(OSDVideoSettings)', T(35183, 'Video settings')),
            ('ActivateWindow(OSDAudioSettings)', T(35184, 'Audio settings')),
        ]
        if util.KODI_VERSION_MAJOR >= 18:
            options.append(('ActivateWindow(OSDSubtitleSettings)', T(35185, 'Subtitle settings')))
            if xbmc.getCondVisibility('Player.HasResolutions'):
                options.append(('Action(PlayerResolutionSelect)', T(35186, 'Resolution settings')))
        if util.KODI_VERSION_MAJOR >= 20 and xbmc.getCondVisibility('System.HasCMS'):
            options.append(('ActivateWindow(osdcmssettings)', T(35187, 'Colour settings')))
        return options

    @staticmethod
    def REPEAT_LABELS():
        return {'off': T(32481, 'Off'), 'all': T(32345, 'All'), 'one': T(35180, 'One')}

    def getAudioAndSubtitleInfo(self):
        sas = self.video.selectedAudioStream()
        if sas:
            if len(self.video.audioStreams) > 1:
                audio = sas and u'{0} \u2022 {1} {2}'.format(sas.getTitle(metadata.apiTranslate),
                                                             len(self.video.audioStreams) - 1, T(32307, 'More')) \
                        or T(32309, 'None')
            else:
                audio = sas and sas.getTitle(metadata.apiTranslate) or T(32309, 'None')
        else:
            audio = T(32309, 'None')

        sss = self.video.selectedSubtitleStream(
            forced_subtitles_override=util.getSetting("forced_subtitles_override") and plexnet.util.ACCOUNT.subtitlesForced == 0,
            deselect_subtitles=util.getSetting("disable_subtitle_languages")
        )

        if sss:
            if len(self.video.subtitleStreams) > 1:
                subtitle = u'{0} \u2022 {1} {2}'.format(sss.getTitle(metadata.apiTranslate), len(self.video.subtitleStreams) - 1, T(32307, 'More'))
            else:
                subtitle = sss.getTitle(metadata.apiTranslate)
        else:
            if self.video.subtitleStreams:
                subtitle = u'{0} \u2022 {1} {2}'.format(T(32309, 'None'), len(self.video.subtitleStreams), T(32308, 'Available'))
            else:
                subtitle = T(32309, 'None')

        return audio, subtitle

    def editSetting(self):
        mli = self.settingsList.getSelectedItem()
        if not mli:
            return

        result = mli.dataSource

        if result == 'audio':
            showAudioDialog(self.video, non_playback=self.nonPlayback, session_id=self.sessionID, anchor=self.anchor)
        elif result == 'subs' and self.modern2027Osd:
            # the player's own download (its Subtitles button's), and Subtitle Delay and auto-sync
            choice = showSubtitlesDialog(self.video, non_playback=self.nonPlayback, session_id=self.sessionID,
                                         download=self.parent.downloadSubtitles, player=self.parent,
                                         anchor=self.anchor)
            if choice is SUBTITLE_DELAY:
                # Kodi's slider, over this (which hides while it's up)
                xbmc.executebuiltin('Action(SubtitleDelay)')
            elif choice is SUBTITLE_AUTO_SYNC:
                if not getattr(self.parent, 'isDirectPlay', True):
                    # a transcode restarts the stream for it: not under this menu
                    self.doClose()
                self.parent.toggleSubtitleAutoSync(hide_osd=False)
        elif result == 'subs':
            showSubtitlesDialog(self.video, non_playback=self.nonPlayback, session_id=self.sessionID,
                                anchor=self.anchor)
        elif result == 'vs10':
            choice = showVS10Dialog(anchor=self.anchor)
            if choice is VS10_PLAYER_INFO:
                # as the VS10 button's, this out of its way
                self.doClose()
                xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
                return
            if choice is not None:
                self.vs10Asked = choice
        elif result == 'repeat':
            labels = self.REPEAT_LABELS()
            modes = ('off', 'all', 'one')
            choice = showOptionsDialog(T(32934, 'Repeat'), [(m, labels[m]) for m in modes],
                                       selected_idx=modes.index(self.parent.repeatMode()),
                                       radio=True, anchor=self.anchor)
            if choice is not None:
                self.parent.setRepeatMode(choice)
                if not self.parent.handler.playlist:
                    # Kodi's own repeat: let the builtin land before the row reads it back
                    xbmc.sleep(100)
        elif result == 'shuffle':
            # from the state the slider shows: a server play queue only takes the last one asked on its answer
            shown = self.shuffleAsked if self.shuffleAsked is not None else self.parent.isShuffled()
            self.shuffleAsked = self.parent.toggleShuffle(not shown)
        elif result == 'kodi':
            choice = showOptionsDialog(T(35182, 'Kodi settings'), self.kodiSettingsOptions(), anchor=self.anchor)
            if choice is not None:
                xbmc.executebuiltin(choice)
        elif result == 'download_subs':
            downloaded = self.downloadPlexSubtitles(self.video, non_playback=self.nonPlayback, anchor=self.anchor)
            if downloaded:
                self.video.selectStream(downloaded, from_session=not self.nonPlayback, sync_to_server=False)
                self.video.manually_selected_sub_stream = downloaded.id
        elif result == 'quality':
            idx = None
            override = self.qualityOverride
            if override is not None and override < 16:
                idx = 16 - override
            showQualityDialog(self.video, non_playback=self.nonPlayback, selected_idx=idx, anchor=self.anchor)
        elif result == 'kodi_video':
            xbmc.executebuiltin('ActivateWindow(OSDVideoSettings)')
        elif result == 'kodi_audio':
            xbmc.executebuiltin('ActivateWindow(OSDAudioSettings)')
        elif result == 'kodi_subtitle':
            xbmc.executebuiltin('ActivateWindow(OSDSubtitleSettings)')
        elif result == 'kodi_colours':
            xbmc.executebuiltin('ActivateWindow(osdcmssettings)')
        elif result == 'kodi_resolutions':
            xbmc.executebuiltin("Action(PlayerResolutionSelect)")
        elif result == "stream_info":
            if util.isELEC():
                if self.parent:
                    if self.parent.getProperty("show.PPI"):
                        self.parent.hidePPIDialog()
                    if self.parent._playerDebugActive:
                        xbmc.executebuiltin('Action(playerdebug)')
                        self.parent._playerDebugActive = False
                    self.parent._playerNativePPIActive = False
                self.doClose()
                xbmc.executebuiltin('ActivateWindow(playerprocessinfo)')
                return
            if self.parent:
                if self.parent.getProperty("show.PPI"):
                    self.parent.hidePPIDialog()
                else:
                    #xbmc.executebuiltin('Action(PlayerProcessInfo)')
                    if self.parent._playerDebugActive:
                        xbmc.executebuiltin('Action(playerdebug)')
                        self.parent._playerDebugActive = False
                    elif self.parent._playerNativePPIActive:
                        xbmc.executebuiltin('Action(playerprocessinfo)')
                        self.parent._playerNativePPIActive = False
                    else:
                        self.parent.showPPIDialog()
            self.doClose()
            return

        self.showSettings()


def showAudioDialog(video, non_playback=False, session_id=None, anchor=None):
    options = []
    idx = None
    for i, s in enumerate(video.audioStreams):
        if s.isSelected():
            idx = i
        options.append((s, (s.getTitle(metadata.apiTranslate), s.title)))
    choice = showOptionsDialog(T(32395, 'Audio'), options, non_playback=non_playback, selected_idx=idx,
                               trim=False, wide=True, radio=True, anchor=anchor)
    if choice is None:
        return

    video.selectStream(choice, from_session=not non_playback, session_id=session_id)
    video.clearCache()


# showSubtitlesDialog()'s answers for the Modern (2027) OSD's own options: Download subtitles, Subtitle Delay and auto-sync
DOWNLOAD_SUBTITLES = object()
SUBTITLE_DELAY = object()
SUBTITLE_AUTO_SYNC = object()
SUBTITLE_ACTIONS = (DOWNLOAD_SUBTITLES, SUBTITLE_DELAY, SUBTITLE_AUTO_SYNC)


def subtitleOptions(video, with_download=False, player=None):
    """
    The Subtitles picker's options and the current one's index: None, the streams - and for the Modern (2027) theme's OSD
    (with_download, player) Off in place of None when there are streams, the current one ticked, Download subtitles,
    and Subtitle Delay when a subtitle's on and auto-sync when that one can.
    """
    modern2027 = with_download or player is not None
    none_label = T(32481, 'Off') if modern2027 and video.subtitleStreams else 'None'
    options = [(plexnet.plexstream.NoneStream(), none_label)]
    idx = 0 if modern2027 else None
    sss = video.selectedSubtitleStream(
        forced_subtitles_override=util.getSetting("forced_subtitles_override") and plexnet.util.ACCOUNT.subtitlesForced == 0,
        deselect_subtitles=getNativeLanguages(util.getSetting("disable_subtitle_languages") or [])
    )
    for i, s in enumerate(video.subtitleStreams):
        if s == sss:
            idx = i + 1
        options.append((s, s.getTitle(metadata.apiTranslate)))

    if with_download:
        options.append((DOWNLOAD_SUBTITLES, T(33703, "Download subtitles"), False, {'divider': '1'}))

    if player is not None and video.hasSubtitles and video.hasSubtitle:
        delay_props = {'more': '1'} if with_download else {'more': '1', 'divider': '1'}
        options.append((SUBTITLE_DELAY, T(32406, 'Subtitle Delay'), False, delay_props))
        playing = video.selectedSubtitleStream()
        if xbmc.getCondVisibility('VideoPlayer.SubtitlesEnabled') and playing and playing.canAutoSync.asBool():
            if playing.force_auto_sync is None:
                playing.should_auto_sync = video.playbackSettings.auto_sync
            auto_sync_on = bool(playing.should_auto_sync)
            options.append((
                SUBTITLE_AUTO_SYNC,
                T(35449, 'Auto-Sync'),
                False,
                {'toggle': '1', 'checked': '1' if auto_sync_on else ''},
            ))

    return options, idx


def showSubtitlesDialog(video, non_playback=False, session_id=None, with_download=False, download=None,
                        player=None, anchor=None):
    """
    The subtitle streams to choose from (subtitleOptions()); choosing one selects it. The Modern (2027) theme's OSD: Download
    subtitles runs download (a callable) with the picker left open beneath what it opens, and comes back to the
    picker; with_download alone returns DOWNLOAD_SUBTITLES for the caller to run. player (the OSD) adds Subtitle Delay
    and auto-sync where they apply, toggling auto-sync in place and returning SUBTITLE_DELAY when chosen.
    """
    withDownload = with_download or download is not None

    def onChoice(choice):
        if choice is DOWNLOAD_SUBTITLES and download is not None:
            download()
            return subtitleOptions(video, withDownload, player)
        if choice is SUBTITLE_AUTO_SYNC and player is not None:
            if not getattr(player, 'isDirectPlay', True):
                # a transcode restarts the stream for it: close the picker, the caller toggles it
                return None
            player.toggleSubtitleAutoSync(hide_osd=False)
            # the index is the radio dot's (the playing subtitle): SelectDialog keeps the focus on the toggled Auto-Sync row
            return subtitleOptions(video, withDownload, player)
        return None

    options, idx = subtitleOptions(video, withDownload, player)
    choice = showOptionsDialog(T(32396, 'Subtitle'), options, non_playback=non_playback, selected_idx=idx,
                               on_choice=onChoice if (withDownload or player is not None) else None,
                               wide=True, radio=True, anchor=anchor)
    if choice is None:
        return
    if any(choice is action for action in SUBTITLE_ACTIONS):
        return choice

    video.selectStream(choice, from_session=not non_playback, session_id=session_id)
    video.clearCache()
    video.manually_selected_sub_stream = choice.id


def showQualityDialog(video, non_playback=False, selected_idx=None, anchor=None):
    options = []
    video_bitrate = video.mediaChoice.media.bitrate.asInt()

    if video.settings.getPreference('clamp_video_bitrates', True):
        bitrates = list(reversed(video.settings.getGlobal("transcodeVideoBitrates")))[1:]
        for (i, l) in enumerate((32017, 32002, 32016, 32003, 32004, 32005, 32015, 32006, 32007, 32008, 32009, 32010,
                                 32011)):
            br_in_list = int(bitrates[i])
            if br_in_list > video_bitrate:
                if selected_idx is not None:
                    selected_idx -= 1
                continue

            options.append((15 - i, T(l)))
    else:
        options = [(15 - i, T(l)) for (i, l) in enumerate((32017, 32002, 32016, 32003, 32004, 32005, 32015, 32006,
                                                           32007, 32008, 32009, 32010, 32011))]


    options.insert(0, (16, u'{0} {1} ({2})'.format(
                plexnet.util.bitrateToString(video_bitrate * 1000),
                video.mediaChoice.media.getVideoResolutionString(),
                T(32001, 'Original')
            )))

    choice = showOptionsDialog('Quality', options, non_playback=non_playback, selected_idx=selected_idx,
                               radio=True, anchor=anchor)
    if choice is None:
        return

    video.settings.setPrefOverride('local_quality2', choice)
    video.settings.setPrefOverride('remote_quality2', choice)
    video.settings.setPrefOverride('online_quality2', choice)


# showVS10Dialog()'s answer for Kodi's Player Info, for the caller to open once its own dialogs are out of the way
VS10_PLAYER_INFO = object()


def VS10_MODES():
    """VS10 Mode's choices (CoreELEC's VS10 builds, util.CE_VS10): (its vs10.<mode> action, its label, the
    amlogic.vs10.mode.raw values that mean it)."""
    return (('dv', 'Dolby Vision', ('0', '1')), ('hdr10', 'HDR10', ('2',)), ('sdr', 'SDR', ('3',)),
            ('original', T(32001, 'Original'), ('5',)))


def currentVS10Mode():
    """The VS10 mode in force (VS10_MODES()'s), or None when it's none of them."""
    raw = xbmc.getInfoLabel('Player.Process(amlogic.vs10.mode.raw)')
    for mode, _, raws in VS10_MODES():
        if raw in raws:
            return mode
    return None


def showVS10Dialog(anchor=None):
    """The Modern (2027) OSD's VS10 picker: the modes, the current one ticked, and Kodi's Player Info; choosing a mode switches to
    it. Returns the mode chosen, VS10_PLAYER_INFO for the caller to open, or None."""
    current = currentVS10Mode()
    options = [(mode, label) for mode, label, _ in VS10_MODES()]
    idx = next((i for i, (mode, _) in enumerate(options) if mode == current), None)
    options.append((VS10_PLAYER_INFO, 'Player Info', False, {'divider': '1'}))
    choice = showOptionsDialog(T(34090, 'VS10 Mode'), options, selected_idx=idx, radio=True, anchor=anchor)
    if choice is None or choice is VS10_PLAYER_INFO:
        return choice

    xbmc.executebuiltin('Action(vs10.{})'.format(choice))
    return choice


def showDialog(video, non_playback=False, via_osd=False, parent=None, anchor=None):
    w = VideoSettingsDialog.open(video=video, non_playback=non_playback, via_osd=via_osd, parent=parent, anchor=anchor)
    del w
    util.garbageCollect()
