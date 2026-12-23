"""
The playback settings dialog and playback menus in the Modern (2027) theme:
- Frame sizing and default OSD bottom-right anchoring.
- On/Off toggle sliders for Shuffle, Subtitle Auto-Sync (toggling in place), and per-show Playback Settings;
  Stream Info as a plain button (opening Kodi's playerprocessinfo on CoreELEC/LibreELEC, toggling PM4K PPI elsewhere).
- Radio circles + wide pickers for Audio/Subtitles, radio circles for Quality/VS10/Repeat, and anchor forwarding.
- Clean anchor placement from PrePlay, Episodes, and SubItems action bars.
"""

import os
import tempfile
import xml.etree.ElementTree as ET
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

from .base import KodiTestCase, make_engine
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
        self.assertEqual(dlg.anchor, (1904, 976, 'bottom-right'))
        for key in ('vs10', 'audio', 'subs', 'quality', 'repeat', 'kodi'):
            self.assertEqual(self.row(dlg, key).getProperty('more'), '1', key)

        shuffle = self.row(dlg, 'shuffle')
        self.assertEqual(shuffle.label2, '')
        self.assertEqual(shuffle.getProperty('toggle'), '1')
        self.assertEqual(shuffle.getProperty('checked'), '')

        stream_info = self.row(dlg, 'stream_info')
        self.assertEqual(stream_info.label, 'Stream Info')
        self.assertEqual(stream_info.getProperty('toggle'), '')
        self.assertEqual(stream_info.getProperty('checked'), '')
        self.assertEqual(stream_info.getProperty('more'), '')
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

    def test_stream_info_button_hides_ppi_and_closes_osd_settings_on_non_elec(self):
        osd = FakeModernOsd(showing_ppi=True)
        with mock.patch.object(util, 'platformFlavor', 'default'):
            dlg = self.make_dialog(parent=osd)
            row = self.row(dlg, 'stream_info')
            self.assertEqual(row.label, 'Hide Stream Info')
            self.assertEqual(row.getProperty('toggle'), '')

            self.native.selected = [i.dataSource for i in dlg.settingsList].index('stream_info')
            dlg.onClick(dlg.SETTINGS_LIST_ID)

        osd.hidePPIDialog.assert_called_once_with()
        self.assertEqual(self.closed, [dlg])

    def test_stream_info_opens_playerprocessinfo_on_elec_builds(self):
        for flavor in ('CoreELEC', 'LibreELEC'):
            with self.subTest(flavor=flavor), mock.patch.object(util, 'platformFlavor', flavor):
                ENV.builtins.clear()
                self.closed.clear()
                events = []
                osd = FakeModernOsd(showing_ppi=False)
                dlg = self.make_dialog(parent=osd)
                row = self.row(dlg, 'stream_info')
                self.assertEqual(row.label, 'Stream Info')
                self.assertEqual(row.getProperty('toggle'), '')
                self.assertEqual(row.getProperty('divider'), '1')

                orig_close = dlg.doClose

                def record_close(**kw):
                    events.append('close')
                    orig_close(**kw)

                def record_builtin(cmd):
                    events.append(cmd)
                    ENV.builtins.append(cmd)

                dlg.doClose = record_close
                self.native.selected = [i.dataSource for i in dlg.settingsList].index('stream_info')
                with mock.patch.object(playersettings.xbmc, 'executebuiltin', side_effect=record_builtin):
                    dlg.onClick(dlg.SETTINGS_LIST_ID)

                osd.showPPIDialog.assert_not_called()
                self.assertEqual(events, ['close', 'ActivateWindow(playerprocessinfo)'])

    def test_stream_info_on_elec_clears_active_player_debug_before_opening_ppi(self):
        for flavor in ('CoreELEC', 'LibreELEC'):
            with self.subTest(flavor=flavor), mock.patch.object(util, 'platformFlavor', flavor):
                ENV.builtins.clear()
                self.closed.clear()
                events = []
                osd = FakeModernOsd(showing_ppi=True)
                osd._playerDebugActive = True
                osd._playerNativePPIActive = True
                dlg = self.make_dialog(parent=osd)

                orig_close = dlg.doClose

                def record_close(**kw):
                    events.append('close')
                    orig_close(**kw)

                def record_builtin(cmd):
                    events.append(cmd)
                    ENV.builtins.append(cmd)

                dlg.doClose = record_close
                self.native.selected = [i.dataSource for i in dlg.settingsList].index('stream_info')
                with mock.patch.object(playersettings.xbmc, 'executebuiltin', side_effect=record_builtin):
                    dlg.onClick(dlg.SETTINGS_LIST_ID)

                osd.hidePPIDialog.assert_called_once_with()
                self.assertFalse(osd._playerDebugActive)
                self.assertFalse(osd._playerNativePPIActive)
                self.assertEqual(events, ['Action(playerdebug)', 'close', 'ActivateWindow(playerprocessinfo)'])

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

    def test_on_first_init_positions_frame_before_initialized_and_focus(self):
        events = []
        dlg = playersettings.VideoSettingsDialog(
            'script-plex-video_settings_dialog.xml', '', 'Main', '1080i',
            video=FakeVideo(), via_osd=True, non_playback=False, parent=FakeModernOsd(),
        )
        props = {}

        def record_prop(key, value):
            props[key] = value
            if key == 'initialized':
                events.append(('initialized', value))

        dlg.setProperty = record_prop
        dlg.getProperty = lambda key: props.get(key, '')
        dlg.setFocusId = lambda cid: events.append(('focus', cid))

        native = NativeList(dlg.SETTINGS_LIST_ID)
        native.setHeight = mock.Mock()
        native.setWidth = mock.Mock()
        controls = {
            dlg.SETTINGS_LIST_ID: native,
            dlg.FRAME_GROUP_ID: mock.Mock(),
            dlg.FRAME_BACKDROP_ID: mock.Mock(),
            dlg.FRAME_SHADOW_ID: mock.Mock(),
            dlg.FRAME_BORDER_ID: mock.Mock(),
        }
        controls[dlg.FRAME_GROUP_ID].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        dlg.getControl = lambda cid: controls[cid]

        dlg.onFirstInit()

        event_names = [e[0] for e in events]
        self.assertIn('position', event_names)
        self.assertIn('initialized', event_names)
        self.assertIn('focus', event_names)
        self.assertLess(event_names.index('position'), event_names.index('initialized'))
        self.assertLess(event_names.index('initialized'), event_names.index('focus'))
        self.assertEqual(props.get('initialized'), '1')
        self.assertEqual(events[event_names.index('focus')], ('focus', dlg.SETTINGS_LIST_ID))

    def test_modern2027_non_playback_omits_heading_and_shrinks_top_pad(self):
        dlg = self.make_dialog(via_osd=False, non_playback=True, anchor=(175, 660, 'top-left'))
        self.assertEqual(dlg.heading, '')
        self.assertEqual(dlg.getProperty('heading'), '')
        list_h = len(dlg.settingsList) * dlg.ROW_HEIGHT
        expected_panel_h = list_h + util.vscalei(dlg.PAD_Y * 2)
        self.controls[dlg.FRAME_BACKDROP_ID].setHeight.assert_called_with(expected_panel_h)
        self.controls[dlg.FRAME_BORDER_ID].setHeight.assert_called_with(expected_panel_h)
        for item in dlg.settingsList:
            self.assertEqual(item.getProperty('menu'), '1', item.dataSource)

    def test_modern2027_osd_sets_playback_settings_heading_and_stacked_menu_rows(self):
        dlg = self.make_dialog(via_osd=True, non_playback=False)
        self.assertEqual(dlg.heading, 'PLAYBACK SETTINGS')
        self.assertEqual(dlg.getProperty('heading'), 'PLAYBACK SETTINGS')
        list_h = len(dlg.settingsList) * dlg.ROW_HEIGHT
        expected_panel_h = list_h + util.vscalei(dlg.HEADER_HEIGHT + dlg.PAD_Y)
        self.controls[dlg.FRAME_BACKDROP_ID].setHeight.assert_called_with(expected_panel_h)
        for item in dlg.settingsList:
            self.assertEqual(item.getProperty('menu'), '1', item.dataSource)

    def test_compiled_video_settings_xml_uses_stacked_rows_and_initialized_guard(self):
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-video-settings-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        path = os.path.join(engine.target_dir, 'script-plex-video_settings_dialog.xml')
        with open(path, 'r', encoding='utf-8') as fp:
            xml = fp.read()
        root = ET.fromstring(xml)
        group_200 = next(
            ctrl for ctrl in root.findall('./controls/control')
            if ctrl.get('type') == 'group' and ctrl.get('id') == '200'
        )
        visible = (group_200.findtext('visible') or '').strip()
        self.assertTrue(
            visible.startswith('!String.IsEmpty(Window.Property(initialized)) + '),
            f'unexpected group 200 visible: {visible!r}',
        )
        # Stacked 2-line layout: no right-aligned Label2 inline value controls; bold menu Label over muted Label2.
        labels = [ctrl for ctrl in group_200.iter('control') if ctrl.get('type') == 'label']
        right_aligned_label2 = [
            lbl for lbl in labels
            if (lbl.findtext('align') or '').strip() == 'right'
            and 'ListItem.Label2' in (lbl.findtext('label') or '')
        ]
        self.assertEqual(right_aligned_label2, [])
        stacked_menu_labels = [
            lbl for lbl in labels
            if 'ListItem.Property(menu)' in (lbl.findtext('visible') or '')
            and (lbl.findtext('font') or '').strip() == 'font20_title'
            and (lbl.findtext('label') or '').strip() == '$INFO[ListItem.Label]'
        ]
        self.assertTrue(stacked_menu_labels, 'expected stacked font20_title menu labels')
        stacked_label2 = [
            lbl for lbl in labels
            if (lbl.findtext('label') or '').strip() == '$INFO[ListItem.Label2]'
            and (lbl.findtext('align') or '').strip() == 'left'
        ]
        self.assertTrue(stacked_label2, 'expected left-aligned stacked Label2 controls')

    def test_floating_menu_two_line_rows_have_comfortable_vertical_spacing(self):
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-floating-row-spacing-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        self.assertEqual(playersettings.dialog.FloatingMenuFrameMixin.ROW_HEIGHT, util.vscalei(64))
        self.assertEqual(playersettings.dialog.FloatingMenuFrameMixin.LIST_HEIGHT, 640)

        for xml_name in (
            'script-plex-video_settings_dialog.xml',
            'script-plex-settings_select_dialog.xml',
            'script-plex-wide_select_dialog.xml',
            'script-plex-user_menu.xml',
            'script-plex-settings_picker.xml',
        ):
            with self.subTest(xml=xml_name):
                root = ET.parse(os.path.join(engine.target_dir, xml_name)).getroot()
                lst = root.find(".//control[@id='100']")
                self.assertEqual(lst.findtext('height'), '640')
                for tag in ('itemlayout', 'focusedlayout'):
                    layout = lst.find(tag)
                    self.assertEqual(layout.get('height'), '64')
                    line1 = next(
                        ctrl
                        for ctrl in layout.iter('control')
                        if ctrl.get('type') == 'label'
                        and ctrl.findtext('label') == '$INFO[ListItem.Label]'
                        and '!String.IsEmpty(ListItem.Label2)' in (ctrl.findtext('visible') or '')
                        and '!String.IsEmpty(ListItem.Property(menu))' in (ctrl.findtext('visible') or '')
                    )
                    line2 = next(
                        ctrl
                        for ctrl in layout.iter('control')
                        if ctrl.get('type') == 'label'
                        and ctrl.findtext('label') == '$INFO[ListItem.Label2]'
                    )
                    y1, h1 = int(line1.findtext('posy')), int(line1.findtext('height'))
                    y2, h2 = int(line2.findtext('posy')), int(line2.findtext('height'))
                    # Non-overlapping label boxes with >= 4px explicit box gap (center-to-center >= 26px)
                    self.assertGreaterEqual(y2 - (y1 + h1), 4)
                    self.assertGreaterEqual((y2 + h2 / 2.0) - (y1 + h1 / 2.0), 26.0)
                    self.assertLessEqual(y2 + h2, 61)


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
