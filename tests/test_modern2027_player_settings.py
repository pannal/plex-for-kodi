"""
The playback settings dialog and playback menus in the Modern (2027) theme:
- Frame sizing and default OSD bottom-right anchoring.
- On/Off toggle sliders for Shuffle, Stream Info (closing OSD Settings on toggle), Subtitle Auto-Sync (toggling in
  place), and per-show Playback Settings.
- Radio circles + wide pickers for Audio/Subtitles, radio circles for Quality/VS10/Repeat, and anchor forwarding.
- Clean anchor placement from PrePlay, Episodes, and SubItems action bars.
"""

from types import SimpleNamespace
from unittest import mock

import plexnet
from kodienv import ENV

ENV.abort_requested = True
import xbmcgui

from lib import playback_utils, util
from lib.windows import (
    episodes,
    kodigui,
    playbacksettings,
    playersettings,
    preplay,
    subitems,
)

from .base import KodiTestCase
from .home_fixture import NativeList, Value


class FrameTest(KodiTestCase):
    def dialog(self):
        dlg = playersettings.VideoSettingsDialog.__new__(playersettings.VideoSettingsDialog)
        dlg.settingsList = mock.Mock()
        dlg.nonPlayback = True
        self.controls = {}
        dlg.getControl = lambda cid: self.controls.setdefault(cid, mock.Mock())
        return dlg

    def test_the_list_fits_its_rows_in_the_frame(self):
        dlg = self.dialog()
        dlg.heading = 'Settings'
        dlg.anchor = None
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.fitList(3)
        list_h = 3 * dlg.ROW_HEIGHT
        expected_h = list_h + util.vscalei(dlg.HEADER_HEIGHT + dlg.PAD_Y)
        dlg.settingsList.setHeight.assert_called_once_with(list_h)
        dlg.settingsList.setWidth.assert_not_called()
        self.controls[dlg.FRAME_BACKDROP_ID].setHeight.assert_called_once_with(expected_h)
        self.controls[dlg.FRAME_BORDER_ID].setHeight.assert_called_once_with(expected_h)
        self.controls[dlg.FRAME_GROUP_ID].setPosition.assert_called_once_with(
            dlg.FRAME_X, util.vscalei(dlg.FRAME_TOP + dlg.HEADER_HEIGHT)
        )

    def test_pm4ks_wider_list_away_from_the_player(self):
        dlg = self.dialog()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            dlg.fitList(3)
        dlg.settingsList.setWidth.assert_called_once_with(1000)
        dlg.settingsList.setHeight.assert_not_called()


class FakeStream:
    def __init__(self, stream_id, title, selected=False, can_auto_sync=False, auto_sync=False):
        self.id = stream_id
        self.title = title
        self.selected = selected
        self.canAutoSync = SimpleNamespace(asBool=lambda: can_auto_sync)
        self.force_auto_sync = None
        self.should_auto_sync = auto_sync
        self.should_auto_sync_unforced = auto_sync

    def getTitle(self, translate=None):
        return self.title

    def isSelected(self):
        return self.selected


class FakeVideo:
    def __init__(self, subtitle_auto_sync=False):
        self.audioStreams = [FakeStream(1, 'English AC3', selected=True), FakeStream(2, 'French DTS')]
        self.subtitleStreams = [
            FakeStream(11, 'English SRT', can_auto_sync=True, auto_sync=subtitle_auto_sync),
            FakeStream(12, 'Spanish SRT'),
        ]
        self.subtitle = self.subtitleStreams[0]
        self.hasSubtitles = True
        self.hasSubtitle = True
        self.playbackSettings = SimpleNamespace(auto_sync=subtitle_auto_sync)
        self.mediaChoice = SimpleNamespace(
            media=SimpleNamespace(bitrate=Value('8000'), title='', getVideoResolutionString=lambda: '1080p')
        )
        self.settings = SimpleNamespace(
            getPrefOverride=lambda kind, default: None,
            getQualityIndex=lambda kind: None,
            getPreference=lambda key, default=None: default,
            getGlobal=lambda key: ['64', '96', '208', '320', '720', '1500', '2000', '3000',
                                   '4000', '8000', '10000', '12000', '20000', '200000'],
            setPrefOverride=mock.Mock(),
        )
        self.manually_selected_sub_stream = None

    def getQualityType(self):
        return 'local'

    def selectedAudioStream(self):
        return self.audioStreams[0]

    def selectedSubtitleStream(self, forced_subtitles_override=False, deselect_subtitles=None):
        return self.subtitle

    def selectStream(self, stream, **kwargs):
        pass

    def clearCache(self):
        pass


class FakeModernOsd:
    MODERN2027_OSD = True

    def __init__(self, shuffled=False, showing_ppi=False):
        self.player = SimpleNamespace(handler=SimpleNamespace(sessionID='s-1', playlist=object()))
        self.handler = self.player.handler
        self._shuffled = shuffled
        self._showing_ppi = showing_ppi
        self._playerDebugActive = False
        self._playerNativePPIActive = False
        self.repeat = 'off'
        self.showPPIDialog = mock.Mock()
        self.hidePPIDialog = mock.Mock()
        self.downloadSubtitles = mock.Mock()
        self.auto_sync_calls = []

    def getProperty(self, key):
        return '1' if key == 'show.PPI' and self._showing_ppi else ''

    def repeatMode(self):
        return self.repeat

    def setRepeatMode(self, mode):
        self.repeat = mode

    def canShuffle(self):
        return True

    def isShuffled(self):
        return self._shuffled

    def toggleShuffle(self, shuffle=None):
        self._shuffled = not self._shuffled if shuffle is None else shuffle
        return self._shuffled

    def toggleSubtitleAutoSync(self, hide_osd=True):
        self.auto_sync_calls.append(hide_osd)


class Modern2027OsdSettingsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.closed = []
        self.asked = []
        ENV.cond_visibility['Player.HasMedia'] = True
        for target, name, value in (
            (kodigui.BaseDialog, 'windowId', 13002),
            (kodigui.BaseDialog, 'doClose', lambda dlg, **kw: self.closed.append(dlg)),
            (kodigui, 'themeShipsTemplates', lambda: True),
            (util, 'CRON', mock.Mock()),
            (util, 'CE_VS10', True),
            (util, 'KODI_VERSION_MAJOR', 21),
            (plexnet.util, 'ACCOUNT', SimpleNamespace(subtitlesForced=1)),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def make_dialog(self, video=None, parent=None, via_osd=True, non_playback=False, anchor=None):
        self.video = video or FakeVideo()
        self.osd = parent or FakeModernOsd()
        dlg = playersettings.VideoSettingsDialog(
            'script-plex-video_settings_dialog.xml', '', 'Main', '1080i',
            video=self.video, via_osd=via_osd, non_playback=non_playback,
            parent=self.osd if via_osd else None, anchor=anchor,
        )
        self.native = NativeList(dlg.SETTINGS_LIST_ID)
        self.native.setHeight = mock.Mock()
        self.native.setWidth = mock.Mock()
        self.controls = {dlg.SETTINGS_LIST_ID: self.native}
        dlg.getControl = lambda cid: self.controls.setdefault(cid, mock.Mock())
        dlg.setFocusId = mock.Mock()
        dlg.onFirstInit()
        return dlg

    def row(self, dlg, key):
        return next(item for item in dlg.settingsList if item.dataSource == key)

    def test_osd_defaults_to_bottom_right_anchor_and_emits_more_and_sliders(self):
        dlg = self.make_dialog(parent=FakeModernOsd(shuffled=False, showing_ppi=False))
        self.assertEqual(dlg.anchor, (1880, 910, 'bottom-right'))
        for key in ('vs10', 'audio', 'subs', 'quality', 'repeat', 'kodi'):
            self.assertEqual(self.row(dlg, key).getProperty('more'), '1', key)

        shuffle = self.row(dlg, 'shuffle')
        self.assertEqual(shuffle.label2, '')
        self.assertEqual(shuffle.getProperty('toggle'), '1')
        self.assertEqual(shuffle.getProperty('checked'), '')

        stream_info = self.row(dlg, 'stream_info')
        self.assertEqual(stream_info.label, 'Stream Info')
        self.assertEqual(stream_info.getProperty('toggle'), '1')
        self.assertEqual(stream_info.getProperty('checked'), '')
        self.assertEqual(stream_info.getProperty('divider'), '1')

    def test_shuffle_toggles_slider_in_place_without_closing(self):
        dlg = self.make_dialog(parent=FakeModernOsd(shuffled=False))
        idx = [i.dataSource for i in dlg.settingsList].index('shuffle')
        self.native.selected = idx

        dlg.onClick(dlg.SETTINGS_LIST_ID)

        self.assertEqual(self.closed, [])
        self.assertEqual(self.row(dlg, 'shuffle').getProperty('checked'), '1')

    def test_shuffle_toggles_from_the_shown_state_before_the_queue_answers(self):
        osd = FakeModernOsd(shuffled=False)
        asked = []

        def toggle(shuffle=None):
            # a server play queue takes the new state only on the server's answer: isShuffled() stays False
            asked.append(shuffle)
            return shuffle

        osd.toggleShuffle = toggle
        dlg = self.make_dialog(parent=osd)
        for _ in range(2):
            self.native.selected = [i.dataSource for i in dlg.settingsList].index('shuffle')
            dlg.onClick(dlg.SETTINGS_LIST_ID)

        self.assertEqual(asked, [True, False])
        self.assertEqual(self.row(dlg, 'shuffle').getProperty('checked'), '')

    def test_settings_auto_sync_in_a_transcode_closes_settings_before_the_restart(self):
        osd = FakeModernOsd()
        osd.isDirectPlay = False
        order = []
        osd.toggleSubtitleAutoSync = lambda hide_osd=True: order.append((hide_osd, list(self.closed)))
        dlg = self.make_dialog(parent=osd)
        with mock.patch.object(playersettings, 'showSubtitlesDialog', return_value=playersettings.SUBTITLE_AUTO_SYNC):
            self.native.selected = [i.dataSource for i in dlg.settingsList].index('subs')
            dlg.onClick(dlg.SETTINGS_LIST_ID)
        self.assertEqual(order, [(False, [dlg])])

    def test_stream_info_slider_reflects_ppi_and_closes_osd_settings_on_toggle(self):
        osd = FakeModernOsd(showing_ppi=True)
        dlg = self.make_dialog(parent=osd)
        self.assertEqual(self.row(dlg, 'stream_info').getProperty('checked'), '1')

        self.native.selected = [i.dataSource for i in dlg.settingsList].index('stream_info')
        dlg.onClick(dlg.SETTINGS_LIST_ID)

        osd.hidePPIDialog.assert_called_once_with()
        self.assertEqual(self.closed, [dlg])

    def test_submenu_rows_forward_anchor_and_radio_flags(self):
        custom_anchor = (1880, 910, 'bottom-right')
        dlg = self.make_dialog(anchor=custom_anchor)
        calls = []

        def fake_options(heading, options, **kwargs):
            calls.append((heading, options, kwargs))

        with mock.patch.object(playersettings, 'showOptionsDialog', side_effect=fake_options):
            for key in ('vs10', 'audio', 'subs', 'quality', 'repeat', 'kodi'):
                self.native.selected = [i.dataSource for i in dlg.settingsList].index(key)
                dlg.onClick(dlg.SETTINGS_LIST_ID)

        by_heading = {heading: (options, kwargs) for heading, options, kwargs in calls}
        self.assertEqual(by_heading['VS10 Mode'][1]['anchor'], custom_anchor)
        self.assertTrue(by_heading['VS10 Mode'][1]['radio'])
        self.assertEqual(by_heading['Audio'][1]['anchor'], custom_anchor)
        self.assertTrue(by_heading['Audio'][1]['wide'])
        self.assertTrue(by_heading['Audio'][1]['radio'])
        self.assertEqual(by_heading['Subtitles'][1]['anchor'], custom_anchor)
        self.assertTrue(by_heading['Subtitles'][1]['wide'])
        self.assertTrue(by_heading['Subtitles'][1]['radio'])
        self.assertEqual(by_heading['Quality'][1]['anchor'], custom_anchor)
        self.assertTrue(by_heading['Quality'][1]['radio'])
        self.assertEqual(by_heading['Repeat'][1]['anchor'], custom_anchor)
        self.assertTrue(by_heading['Repeat'][1]['radio'])
        self.assertEqual(by_heading['Kodi settings'][1]['anchor'], custom_anchor)

    def test_subtitle_auto_sync_slider_toggles_in_place_and_keeps_menu_open(self):
        video = FakeVideo(subtitle_auto_sync=False)
        osd = FakeModernOsd()

        def flip(hide_osd=True):
            osd.auto_sync_calls.append(hide_osd)
            sss = video.selectedSubtitleStream()
            sss.force_auto_sync = not sss.should_auto_sync
            sss.should_auto_sync = not sss.should_auto_sync

        osd.toggleSubtitleAutoSync = flip
        ENV.cond_visibility['VideoPlayer.SubtitlesEnabled'] = True

        def fake_picker(heading, options, on_choice=None, **kwargs):
            self.assertTrue(kwargs.get('wide'))
            self.assertTrue(kwargs.get('radio'))
            self.assertEqual(kwargs.get('anchor'), (1880, 910, 'bottom-right'))
            auto_row = next(o for o in options if o[0] is playersettings.SUBTITLE_AUTO_SYNC)
            self.assertEqual(auto_row[1], 'Auto-Sync')
            self.assertEqual(auto_row[3]['toggle'], '1')
            self.assertEqual(auto_row[3]['checked'], '')
            refreshed = on_choice(playersettings.SUBTITLE_AUTO_SYNC)
            self.assertIsNotNone(refreshed)
            new_options, new_idx = refreshed
            # the radio dot stays on the playing subtitle (SelectDialog keeps the focus on the toggled Auto-Sync row)
            self.assertIs(new_options[new_idx][0], video.selectedSubtitleStream())
            new_auto = next(o for o in new_options if o[0] is playersettings.SUBTITLE_AUTO_SYNC)
            self.assertEqual(new_auto[3]['checked'], '1')

        with mock.patch.object(playersettings, 'showOptionsDialog', side_effect=fake_picker):
            result = playersettings.showSubtitlesDialog(
                video, download=osd.downloadSubtitles, player=osd, anchor=(1880, 910, 'bottom-right')
            )

        self.assertIsNone(result)
        self.assertEqual(osd.auto_sync_calls, [False])

    def test_subtitle_auto_sync_in_a_transcode_closes_the_picker_before_the_restart(self):
        video = FakeVideo(subtitle_auto_sync=False)
        osd = FakeModernOsd()
        osd.isDirectPlay = False
        ENV.cond_visibility['VideoPlayer.SubtitlesEnabled'] = True
        answers = []

        def fake_picker(heading, options, on_choice=None, **kwargs):
            answers.append(on_choice(playersettings.SUBTITLE_AUTO_SYNC))
            return playersettings.SUBTITLE_AUTO_SYNC

        with mock.patch.object(playersettings, 'showOptionsDialog', side_effect=fake_picker):
            result = playersettings.showSubtitlesDialog(video, download=osd.downloadSubtitles, player=osd)

        self.assertEqual(answers, [None])
        self.assertEqual(osd.auto_sync_calls, [])
        self.assertIs(result, playersettings.SUBTITLE_AUTO_SYNC)

    def test_subtitle_auto_sync_returns_standalone_when_player_is_none(self):
        video = FakeVideo()
        with mock.patch.object(
            playersettings, 'showOptionsDialog', return_value=playersettings.SUBTITLE_AUTO_SYNC
        ):
            result = playersettings.showSubtitlesDialog(video, player=None)
        self.assertIs(result, playersettings.SUBTITLE_AUTO_SYNC)

    def test_show_dialog_forwards_anchor(self):
        with mock.patch.object(playersettings.VideoSettingsDialog, 'open') as opened:
            playersettings.showDialog(FakeVideo(), non_playback=True, anchor=(175, 660, 'top-left'))
        self.assertEqual(opened.call_args.kwargs['anchor'], (175, 660, 'top-left'))


class PlaybackSettingsToggleTest(KodiTestCase):
    def test_modern_rows_emit_toggle_sliders_and_forward_anchor(self):
        util.setSetting('server_type', 'plex')
        manager = mock.Mock(return_value=playback_utils.PlaybackSettings(*[False] * 7))
        manager.transMap = playback_utils.TRANS_MAP
        show = mock.Mock(defaultTitle='Show')
        captured = {}

        def fake_options(heading, rows, on_choice=None, **kwargs):
            captured['kwargs'] = kwargs
            captured['initial'] = rows
            for row in rows:
                self.assertEqual(row[3]['toggle'], '1')
                self.assertEqual(row[3]['checked'], '')
            on_choice('auto_sync')
            after_binge, pos = on_choice('binge_mode')
            self.assertEqual(after_binge[pos][0], 'binge_mode')
            checked = {r[0] for r in after_binge if r[3]['checked'] == '1'}
            self.assertEqual(checked, {'binge_mode', 'auto_sync'})
            other = next(r[0] for r in after_binge if r[0] not in ('binge_mode', 'auto_sync'))
            after_other, _ = on_choice(other)
            checked2 = {r[0] for r in after_other if r[3]['checked'] == '1'}
            self.assertEqual(checked2, {other, 'auto_sync'})

        with mock.patch.object(playbacksettings, 'INTERFACE', SimpleNamespace(playbackManager=manager)), \
                mock.patch.object(playbacksettings.dialog, 'showOptionsDialog', side_effect=fake_options):
            playbacksettings.PlaybackSettingsMixin().playbackSettings(show, anchor=(245, 900, 'bottom-left'))

        self.assertEqual(captured['kwargs']['anchor'], (245, 900, 'bottom-left'))


class PreplayAnchorTest(KodiTestCase):
    def test_preplay_settings_options_and_media_anchors(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock(type='movie', isWatched=False, media=[mock.Mock(id='m1')])
        win.video.viewOffset.asInt.return_value = 0
        win.video.mediaChoice.media.id = 'm1'
        win.video.media[0].versionString.return_value = '1080p'
        win.video.getLibrarySectionTitle.return_value = 'Movies'
        win.hasResumeButtons = True
        win.setAudioAndSubtitleInfo = mock.Mock()
        win.setInfo = mock.Mock()

        with mock.patch.object(preplay.playersettings, 'showDialog') as show_dlg:
            win.settingsButtonClicked()
        self.assertEqual(show_dlg.call_args.kwargs['anchor'], (175, 660, 'top-left'))

        with mock.patch.object(preplay.dropdown, 'showDetailMenu', return_value=None) as detail, \
                mock.patch.object(preplay.watchtogether, 'offers', return_value=False), \
                mock.patch.object(preplay.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)):
            win.optionsButtonClicked()
        self.assertEqual(detail.call_args.kwargs['anchor'], (315, 660, 'top-left'))

        with mock.patch.object(preplay.dropdown, 'showDetailMenu', return_value=None) as detail:
            win.mediaButtonClicked()
        self.assertEqual(detail.call_args.kwargs['anchor'], (315, 660, 'top-left'))

    def test_anchor_heights_follow_the_action_bars_vscale(self):
        from lib import aspectratio
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock(type='movie', isWatched=False, media=[mock.Mock(id='m1')])
        win.video.viewOffset.asInt.return_value = 0
        win.video.mediaChoice.media.id = 'm1'
        win.video.media[0].versionString.return_value = '1080p'
        win.video.getLibrarySectionTitle.return_value = 'Movies'
        win.hasResumeButtons = True
        win.setAudioAndSubtitleInfo = mock.Mock()
        win.setInfo = mock.Mock()
        with mock.patch.object(util, 'NEEDS_SCALING', True), mock.patch.object(aspectratio, 'V_AR_RATIO', 0.8), \
                mock.patch.object(preplay.playersettings, 'showDialog') as show_dlg, \
                mock.patch.object(preplay.dropdown, 'showDetailMenu', return_value=None) as detail:
            win.settingsButtonClicked()
            win.mediaButtonClicked()
            expected = util.vscalei(660)
        self.assertEqual(expected, 528)
        self.assertEqual(show_dlg.call_args.kwargs['anchor'], (175, expected, 'top-left'))
        self.assertEqual(detail.call_args.kwargs['anchor'], (315, expected, 'top-left'))

    def test_episodes_settings_options_media_and_playback_settings_anchors(self):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        ep = mock.Mock(isWatched=False, media=[mock.Mock(id='m1')])
        ep.viewOffset.asInt.return_value = 0
        ep.mediaChoice.media.id = 'm1'
        ep.media[0].versionString.return_value = '1080p'
        mli = mock.Mock(dataSource=ep)
        mli.getProperty.return_value = ''
        win.episodeListControl = mock.Mock()
        win.episodeListControl.getSelectedItem.return_value = mli
        win.season = None
        win.show_ = mock.Mock()
        win.show_.getLibrarySectionTitle.return_value = 'TV Shows'
        win.hasSeasonTabs = True
        win.setItemAudioAndSubtitleInfo = mock.Mock()
        win.playbackSettings = mock.Mock()

        with mock.patch.object(episodes.playersettings, 'showDialog') as show_dlg:
            win.settingsButtonClicked()
        self.assertEqual(show_dlg.call_args.kwargs['anchor'], (175, 900, 'bottom-left'))

        with mock.patch.object(
            episodes.dropdown, 'showDetailMenu', return_value={'key': 'playback_settings'}
        ) as detail, \
                mock.patch.object(episodes.watchtogether, 'offers', return_value=False), \
                mock.patch.object(episodes.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)):
            win.optionsButtonClicked()
        self.assertEqual(detail.call_args.kwargs['anchor'], (245, 900, 'bottom-left'))
        win.playbackSettings.assert_called_once_with(win.show_, None, anchor=(245, 900, 'bottom-left'))

        with mock.patch.object(episodes.dropdown, 'showDetailMenu', return_value=None) as detail:
            win.mediaButtonClicked()
        self.assertEqual(detail.call_args.kwargs['anchor'], (245, 900, 'bottom-left'))

    def test_subitems_options_and_playback_settings_anchor(self):
        win = subitems.ShowWindow.__new__(subitems.ShowWindow)
        win.mediaItem = mock.Mock(type='show', isWatched=False)
        win.mediaItem.getLibrarySectionTitle.return_value = 'TV Shows'
        win.seasonTabsControl = object()
        win.hasSummaryButton = True
        win.playbackSettings = mock.Mock()

        with mock.patch.object(
            subitems.dropdown, 'showDetailMenu', return_value={'key': 'playback_settings'}
        ) as detail, \
                mock.patch.object(subitems.plexapp, 'ACCOUNT', SimpleNamespace(isAdmin=False)):
            win.optionsButtonClicked()
        self.assertEqual(detail.call_args.kwargs['anchor'], (245, 580, 'top-left'))
        win.playbackSettings.assert_called_once_with(win.mediaItem, None, anchor=(245, 580, 'top-left'))

    def test_left_closes_and_right_opens_more_row_in_video_settings(self):
        dlg = playersettings.VideoSettingsDialog.__new__(playersettings.VideoSettingsDialog)
        dlg.nonPlayback = True
        dlg.roundRobin = True
        dlg.lastSelectedItem = 0
        dlg.getFocusId = mock.Mock(return_value=dlg.SETTINGS_LIST_ID)
        dlg.doClose = mock.Mock()
        dlg.editSetting = mock.Mock()
        row = kodigui.ManagedListItem('Audio', data_source='audio')
        row.setProperty('more', '1')
        dlg.settingsList = mock.Mock()
        dlg.settingsList.getSelectedItem.return_value = row

        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            dlg.onAction(xbmcgui.ACTION_MOVE_RIGHT)
        dlg.editSetting.assert_called_once_with()

        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            dlg.onAction(xbmcgui.ACTION_MOVE_LEFT)
        dlg.doClose.assert_called_once_with()
