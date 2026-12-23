"""
The playback settings dialog (lib/windows/playersettings.py, VideoSettingsDialog) outside the Modern (2027) theme's OSD: Audio,
Subtitles and Quality with what each is set to, Download subtitles, and during playback Kodi's own settings windows
(resolution and colour where Kodi has them) and, from the OSD, Show or Hide Stream Info. Each row opens its picker:
the audio and subtitle streams (the one chosen played from the session), the qualities up to the video's own bitrate
(set for local, remote and online playback alike), subtitles downloaded from Plex. Playback ending closes it; Up on
the first row wraps to the last. Also the VS10 picker and the Modern (2027) OSD's Kodi settings list. The video and the pickers
are stand-ins.
"""

from types import SimpleNamespace
from unittest import mock

import plexnet
import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import kodigui, playersettings  # noqa: E402
from lib.windows import settings  # noqa: E402,F401 - registers the settings' defaults, as lib/plex.py's import does

from .base import KodiTestCase, Key  # noqa: E402
from .home_fixture import NativeList, Value  # noqa: E402

T = playersettings.T
BULLET = ' \N{BULLET} '
HAS_MEDIA = 'Player.HasMedia'
VS10_RAW = 'Player.Process(amlogic.vs10.mode.raw)'
BITRATES = [
    '64',
    '96',
    '208',
    '320',
    '720',
    '1500',
    '2000',
    '3000',
    '4000',
    '8000',
    '10000',
    '12000',
    '20000',
    '200000',
]


class SettingsList(NativeList):
    def setHeight(self, height):
        self.height = height

    def setWidth(self, width):
        self.width = width


class Stream:
    def __init__(self, stream_id, label, selected=False):
        self.id, self.label, self.title, self.selected = stream_id, label, label, selected

    def getTitle(self, translate=None):
        return self.label

    def isSelected(self):
        return self.selected


class Video:
    def __init__(self, audio=2, subtitles=2, subtitle_on=True, override=None, bitrate='8000'):
        self.audioStreams = [Stream(i, 'Audio {0}'.format(i), selected=i == 1) for i in range(1, audio + 1)]
        self.subtitleStreams = [Stream(10 + i, 'Subtitle {0}'.format(i)) for i in range(1, subtitles + 1)]
        self.subtitle = self.subtitleStreams[0] if subtitle_on and subtitles else None
        self.mediaChoice = SimpleNamespace(
            media=SimpleNamespace(bitrate=Value(bitrate), title='', getVideoResolutionString=lambda: '1080p')
        )
        self.overrides, self.override = {}, override
        self.settings = SimpleNamespace(
            getPrefOverride=lambda kind, default: self.override,
            getQualityIndex=lambda kind: None,
            getPreference=lambda key, default=None: default,
            getGlobal=lambda key: list(BITRATES),
            setPrefOverride=self.overrides.__setitem__,
        )
        self.selected, self.cleared = [], 0
        self.manually_selected_sub_stream = None

    def getQualityType(self):
        return 'local'

    def selectedAudioStream(self):
        return next((s for s in self.audioStreams if s.selected), None)

    def selectedSubtitleStream(self, forced_subtitles_override=False, deselect_subtitles=None):
        return self.subtitle

    def selectStream(self, stream, **kwargs):
        self.selected.append((stream, kwargs))

    def clearCache(self):
        self.cleared += 1


class Osd(SimpleNamespace):
    """PM4K's own OSD, the dialog's parent from it: its stream info and the session playing."""

    def __init__(self, **kwargs):
        state = dict(
            player=SimpleNamespace(handler=SimpleNamespace(sessionID='session-1')),
            props={},
            _playerDebugActive=False,
            _playerNativePPIActive=False,
            hidePPIDialog=mock.Mock(),
            showPPIDialog=mock.Mock(),
        )
        state.update(kwargs)
        super().__init__(**state)

    def getProperty(self, key):
        return self.props.get(key, '')


UP, DOWN = Key(xbmcgui.ACTION_MOVE_UP), Key(xbmcgui.ACTION_MOVE_DOWN)


class SettingsTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.answers, self.asked, self.closed = [], [], []
        ENV.cond_visibility[HAS_MEDIA] = True
        for target, name, value in (
            (kodigui.BaseDialog, 'windowId', 13002),  # Kodi gives a dialog its id when it opens
            (kodigui.BaseDialog, 'doClose', lambda dlg, **kw: self.closed.append(dlg)),
            (kodigui.BaseDialog, 'onAction', lambda dlg, action: None),
            (kodigui, 'themeShipsTemplates', lambda: False),
            (util, 'CRON', mock.Mock()),
            (util, 'KODI_VERSION_MAJOR', 21),
            (plexnet.util, 'ACCOUNT', SimpleNamespace(subtitlesForced=1)),
            (playersettings, 'showOptionsDialog', self.picker),
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def picker(self, heading, options, selected_idx=None, **kwargs):
        self.asked.append((heading, options, selected_idx, kwargs))
        answer = self.answers.pop(0) if self.answers else None
        return answer(options) if callable(answer) else answer

    def dialog(self, video=None, **kwargs):
        self.video = video or Video()
        dlg = playersettings.VideoSettingsDialog(
            'script-plex-video_settings_dialog.xml', '', 'Main', '1080i', video=self.video, **kwargs
        )
        self.native = SettingsList(dlg.SETTINGS_LIST_ID)
        dlg.getControl = lambda control_id: self.native
        dlg.focused = dlg.SETTINGS_LIST_ID
        dlg.getFocusId = lambda: dlg.focused
        dlg.setFocusId = lambda control_id: setattr(dlg, 'focused', control_id)
        dlg.onFirstInit()
        self.dlg = dlg
        return dlg

    def rows(self):
        return [item.dataSource for item in self.dlg.settingsList]

    def shown(self, row):
        return next(item.label2 for item in self.dlg.settingsList if item.dataSource == row)

    def choose(self, row, *answers):
        self.answers.extend(answers)
        self.native.selected = self.rows().index(row)
        self.dlg.onClick(self.dlg.SETTINGS_LIST_ID)


class RowsTest(SettingsTestCase):
    def test_away_from_the_player(self):
        self.dialog(non_playback=True)

        self.assertEqual(self.rows(), ['audio', 'subs', 'quality', 'download_subs'])
        self.assertEqual(self.dlg.getProperty('heading'), 'Settings')

    def test_during_playback_kodis_own_settings(self):
        self.dialog()
        self.assertEqual(self.rows()[4:], ['kodi_video', 'kodi_audio', 'kodi_subtitle'])

        ENV.cond_visibility.update({'Player.HasResolutions': True, 'System.HasCMS': True})
        self.dialog()
        self.assertEqual(
            self.rows()[4:], ['kodi_video', 'kodi_audio', 'kodi_subtitle', 'kodi_resolutions', 'kodi_colours']
        )

    def test_from_the_osd_stream_info_shown_or_hidden(self):
        self.dialog(via_osd=True, parent=Osd())
        self.assertEqual(
            (self.rows()[-1], self.shown('stream_info'), self.dlg.getProperty('via.OSD')), ('stream_info', '', '1')
        )
        self.assertEqual(self.dlg.settingsList[len(self.rows()) - 1].label, 'Show Stream Info')

        self.dialog(via_osd=True, parent=Osd(_playerDebugActive=True))
        self.assertEqual(self.dlg.settingsList[len(self.rows()) - 1].label, 'Hide Stream Info')


class ValuesTest(SettingsTestCase):
    def test_the_audio_and_subtitle_chosen_and_how_many_more(self):
        self.dialog()

        self.assertEqual(self.shown('audio'), 'Audio 1' + BULLET + '1 More')
        self.assertEqual(self.shown('subs'), 'Subtitle 1' + BULLET + '1 More')

    def test_one_stream_each(self):
        self.dialog(Video(audio=1, subtitles=1))

        self.assertEqual((self.shown('audio'), self.shown('subs')), ('Audio 1', 'Subtitle 1'))

    def test_no_subtitle_on_or_none_at_all(self):
        self.dialog(Video(audio=0, subtitle_on=False))
        self.assertEqual((self.shown('audio'), self.shown('subs')), ('None', 'None' + BULLET + '2 Available'))

        self.dialog(Video(subtitles=0))
        self.assertEqual(self.shown('subs'), 'None')

    def test_the_quality_original_or_as_overridden(self):
        self.dialog()
        self.assertEqual(self.shown('quality'), '8.0 Mbps 1080p (Original)')

        self.dialog(Video(override=12))
        self.assertEqual(self.shown('quality'), T(32003))


class PickTest(SettingsTestCase):
    def test_an_audio_stream_plays_from_the_session(self):
        self.dialog(via_osd=True, parent=Osd())

        self.choose('audio', lambda options: options[1][0])

        heading, options, selected, _ = self.asked[0]
        self.assertEqual((heading, [o[1][0] for o in options], selected), ('Audio', ['Audio 1', 'Audio 2'], 0))
        self.assertEqual(
            self.video.selected, [(self.video.audioStreams[1], {'from_session': True, 'session_id': 'session-1'})]
        )
        self.assertEqual(self.video.cleared, 1)

    def test_away_from_the_player_its_not_played(self):
        self.dialog(non_playback=True)

        self.choose('audio', lambda options: options[0][0])

        self.assertEqual(self.video.selected[0][1], {'from_session': False, 'session_id': None})

    def test_backing_out_changes_nothing(self):
        self.dialog()

        self.choose('audio', None)
        self.choose('subs', None)

        self.assertEqual((self.video.selected, self.video.cleared), ([], 0))
        self.assertEqual(self.rows()[:3], ['audio', 'subs', 'quality'])

    def test_a_subtitle_is_chosen_by_hand(self):
        self.dialog()

        self.choose('subs', lambda options: options[2][0])

        _, options, selected, _ = self.asked[0]
        self.assertEqual(([o[1] for o in options], selected), (['None', 'Subtitle 1', 'Subtitle 2'], 1))
        self.assertEqual(self.video.manually_selected_sub_stream, 12)

    def test_downloaded_subtitles_are_shown_at_once(self):
        downloaded = Stream(99, 'Downloaded')
        self.dialog(non_playback=True)
        with mock.patch.object(self.dlg, 'downloadPlexSubtitles', side_effect=[downloaded, None]):
            self.choose('download_subs')
            self.choose('download_subs')

        self.assertEqual(self.video.selected, [(downloaded, {'from_session': False, 'sync_to_server': False})])
        self.assertEqual(self.video.manually_selected_sub_stream, 99)

    def test_kodis_settings_windows(self):
        ENV.cond_visibility.update({'Player.HasResolutions': True, 'System.HasCMS': True})
        self.dialog()
        for row, builtin in (
            ('kodi_video', 'ActivateWindow(OSDVideoSettings)'),
            ('kodi_audio', 'ActivateWindow(OSDAudioSettings)'),
            ('kodi_subtitle', 'ActivateWindow(OSDSubtitleSettings)'),
            ('kodi_resolutions', 'Action(PlayerResolutionSelect)'),
            ('kodi_colours', 'ActivateWindow(osdcmssettings)'),
        ):
            with self.subTest(row=row):
                ENV.builtins.clear()

                self.choose(row)

                self.assertEqual(ENV.builtins, [builtin])
        self.assertEqual(self.closed, [])


class QualityTest(SettingsTestCase):
    def test_only_qualities_up_to_the_videos_own(self):
        self.dialog(Video(bitrate='4000', override=11))

        self.choose('quality', 10)

        heading, options, selected, _ = self.asked[0]
        self.assertEqual([value for value, _ in options], [16, 11, 10, 9, 8, 7, 6, 5, 4, 3])
        self.assertEqual(options[0][1], '4.0 Mbps 1080p (Original)')
        self.assertEqual((heading, selected), ('Quality', 1))
        self.assertEqual(self.video.overrides, {'local_quality2': 10, 'remote_quality2': 10, 'online_quality2': 10})

    def test_every_quality_when_not_clamped(self):
        video = Video(bitrate='4000')
        video.settings.getPreference = lambda key, default=None: False
        self.dialog(video)

        self.choose('quality', None)

        self.assertEqual([value for value, _ in self.asked[0][1]], [16] + list(range(15, 2, -1)))
        self.assertEqual(video.overrides, {})


class StreamInfoTest(SettingsTestCase):
    def test_shown_or_hidden_then_closed(self):
        cases = (
            ({}, 'showPPIDialog', []),
            ({'props': {'show.PPI': '1'}}, 'hidePPIDialog', []),
            ({'_playerDebugActive': True}, None, ['Action(playerdebug)']),
            ({'_playerNativePPIActive': True}, None, ['Action(playerprocessinfo)']),
        )
        for state, called, builtins in cases:
            with self.subTest(state=state):
                ENV.builtins.clear()
                osd = Osd()
                osd.__dict__.update(state)
                self.dialog(via_osd=True, parent=osd)

                self.choose('stream_info')

                for method in ('showPPIDialog', 'hidePPIDialog'):
                    self.assertEqual(getattr(osd, method).called, method == called, method)
                self.assertEqual(ENV.builtins, builtins)
                self.assertFalse(osd._playerDebugActive or osd._playerNativePPIActive)
                self.assertEqual(self.closed[-1], self.dlg)

    def test_elec_builds_open_playerprocessinfo(self):
        for flavor in ('CoreELEC', 'LibreELEC'):
            with self.subTest(flavor=flavor), mock.patch.object(playersettings.util, 'platformFlavor', flavor):
                ENV.builtins.clear()
                osd = Osd()
                self.dialog(via_osd=True, parent=osd)

                self.choose('stream_info')

                osd.showPPIDialog.assert_not_called()
                self.assertEqual(ENV.builtins, ['ActivateWindow(playerprocessinfo)'])
                self.assertEqual(self.closed[-1], self.dlg)


class KeysTest(SettingsTestCase):
    def test_up_on_the_first_row_wraps_to_the_last(self):
        self.dialog(non_playback=True)

        self.dlg.onAction(UP)
        self.assertEqual(self.native.selected, 3)
        self.dlg.onAction(DOWN)
        self.assertEqual(self.native.selected, 0)

    def test_playback_ending_closes_it(self):
        self.dialog()
        ENV.cond_visibility[HAS_MEDIA] = False

        self.dlg.tick()
        self.dlg.onAction(DOWN)

        self.assertEqual(self.closed, [self.dlg, self.dlg])

    def test_away_from_the_player_it_stays(self):
        self.dialog(non_playback=True)
        ENV.cond_visibility[HAS_MEDIA] = False

        self.dlg.tick()
        self.dlg.onAction(DOWN)

        self.assertEqual(self.closed, [])


class VS10Test(SettingsTestCase):
    def test_the_current_mode_ticked_and_the_one_chosen_switched_to(self):
        for raw, current in (('1', 0), ('2', 1), ('3', 2), ('5', 3), ('', None)):
            with self.subTest(raw=raw):
                ENV.infolabels[VS10_RAW] = raw
                ENV.builtins.clear()
                self.answers.append('sdr')

                self.assertEqual(playersettings.showVS10Dialog(), 'sdr')

                _heading, options, selected, kwargs = self.asked[-1]
                self.assertEqual(selected, current)
                self.assertEqual([o[0] for o in options][:4], ['dv', 'hdr10', 'sdr', 'original'])
                self.assertTrue(kwargs.get('radio'))
                self.assertEqual(options[-1][3].get('divider'), '1')
                self.assertEqual(ENV.builtins, ['Action(vs10.sdr)'])

    def test_player_info_or_nothing_switches_nothing(self):
        self.answers.extend([lambda options: options[-1][0], None])

        self.assertIs(playersettings.showVS10Dialog(), playersettings.VS10_PLAYER_INFO)
        self.assertIsNone(playersettings.showVS10Dialog())
        self.assertEqual(ENV.builtins, [])


class KodiSettingsTest(SettingsTestCase):
    def test_the_windows_kodi_has(self):
        options = playersettings.VideoSettingsDialog.kodiSettingsOptions
        self.assertEqual(
            [run for run, _ in options()],
            [
                'ActivateWindow(OSDVideoSettings)',
                'ActivateWindow(OSDAudioSettings)',
                'ActivateWindow(OSDSubtitleSettings)',
            ],
        )

        ENV.cond_visibility.update({'Player.HasResolutions': True, 'System.HasCMS': True})
        self.assertEqual(
            [run for run, _ in options()][3:], ['Action(PlayerResolutionSelect)', 'ActivateWindow(osdcmssettings)']
        )
        with mock.patch.object(util, 'KODI_VERSION_MAJOR', 17):
            self.assertEqual(len(options()), 2)
