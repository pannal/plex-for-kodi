"""
The Modern (2027) theme's OSD changing playback (lib/windows/seekdialog_modern2027.py): repeat and shuffle, the Subtitles button (its
picker, the subtitle delay, auto-sync), the VS10 and Settings buttons, and applying what changed - a subtitle or audio
track switched in place on direct play, playback restarted where that's the only way - plus switching an embedded
subtitle on CoreELEC (a seek back, for Kodi issue #21086) and downloading subtitles from Plex or Kodi's own search.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import optionsdialog, playersettings, seekdialog_modern2027  # noqa: E402

from .base import KodiTestCase  # noqa: E402
from .modern2027_osd_fixture import OsdTestMixin, Playlist  # noqa: E402

SUBTITLE_SEARCH = 'Window.IsActive(SubtitleSearch)'


class ListItem:
    """The list item the OSD hands Kodi to change the playing video's info: the years it was given."""

    years: list = []

    def setPath(self, path):
        self.path = path

    def getVideoInfoTag(self):
        return SimpleNamespace(setYear=ListItem.years.append)


class Video:
    """The playing video as the OSD's settings see it: its overrides and selected streams."""

    def __init__(self, server, media_choice):
        self.server, self.mediaChoice = server, media_choice
        self.settings = SimpleNamespace(prefOverrides={})
        self.audio = 'eng-ac3'
        self.subtitle = None
        self.current_subtitle_is_embedded = False

    def selectedAudioStream(self):
        return self.audio

    def selectedSubtitleStream(self, deselect_subtitles=None):
        return self.subtitle


class SettingsTestCase(OsdTestMixin, KodiTestCase):
    def setUp(self):
        super().setUp()
        self.setUpOsd()
        self.dialog = self.build()

    def build(self, playlist=None):
        dialog = self.ready(self.osd(playlist=playlist))
        player, handler = self.player, self.handler
        player.video = self.video = Video(player.video.server, player.video.mediaChoice)
        player.playerObject.metadata = SimpleNamespace(isTranscoded=False, size=0, streamUrls=[])
        player.playerObject.rebuild = mock.Mock()
        player.playerObject.getServerDecision = mock.Mock()
        player.playerObject.choice = SimpleNamespace(subtitleStream=None)
        handler.setSubtitles, handler.setAudioTrack, handler.sessionID = mock.Mock(), mock.Mock(), 'session-1'
        dialog.offset = 100_000
        dialog.isDirectPlay, dialog.isTranscoded = True, False
        dialog.videoSettingsHaveChanged()  # what's playing now is the baseline
        return dialog

    def seeks(self):
        return [(c.args[0], c.kwargs['settings_changed']) for c in self.handler.seek.call_args_list]


class RepeatTest(SettingsTestCase):
    def test_the_play_queues_repeat(self):
        playlist = Playlist()
        dialog = self.build(playlist)
        modes = []
        for repeat, one in ((False, False), (True, False), (False, True)):
            playlist.isRepeat, playlist.isRepeatOne = repeat, one
            modes.append(dialog.repeatMode())

        self.assertEqual(modes, ['off', 'all', 'one'])

    def test_kodis_own_without_a_play_queue(self):
        modes = []
        for repeat, one in ((False, False), (True, False), (False, True)):
            ENV.cond_visibility['Playlist.IsRepeat'], ENV.cond_visibility['Playlist.IsRepeatOne'] = repeat, one
            modes.append(self.dialog.repeatMode())

        self.assertEqual(modes, ['off', 'all', 'one'])

    def test_setting_the_play_queues(self):
        playlist = Playlist()
        dialog = self.build(playlist)
        dialog.updateProperties = mock.Mock()

        for mode in ('all', 'one', 'off'):
            dialog.setRepeatMode(mode)

        self.assertEqual(
            playlist.setRepeat.call_args_list,
            [mock.call(True, one=False), mock.call(False, one=True), mock.call(False, one=False)],
        )
        self.assertEqual(playlist.refresh.call_count, 2)
        dialog.updateProperties.assert_called_once_with()

    def test_setting_kodis(self):
        for mode in ('all', 'one', 'off'):
            self.dialog.setRepeatMode(mode)

        self.assertEqual(
            [b for b in ENV.builtins if b.startswith('PlayerControl(Repeat')],
            ['PlayerControl(RepeatAll)', 'PlayerControl(RepeatOne)', 'PlayerControl(RepeatOff)'],
        )


class ShuffleTest(SettingsTestCase):
    def test_only_a_play_queue_shuffles(self):
        self.assertEqual((self.dialog.canShuffle(), self.dialog.isShuffled()), (False, False))

    def test_toggling_it(self):
        playlist = Playlist()
        dialog = self.build(playlist)

        asked = [dialog.toggleShuffle()]
        playlist.isShuffled = True
        asked.append(dialog.toggleShuffle())

        self.assertEqual(asked, [True, False])
        self.assertEqual(playlist.setShuffle.call_args_list, [mock.call(True), mock.call(False)])
        self.assertTrue(dialog.canShuffle())


class SubtitleButtonTest(SettingsTestCase):
    def clicked(self, choice):
        with mock.patch.object(playersettings, 'showSubtitlesDialog', return_value=choice) as picker:
            result = self.dialog.subtitleButtonClicked()
        return picker, result

    def test_the_picker_for_this_video(self):
        picker, _ = self.clicked(None)

        picker.assert_called_once_with(
            self.video,
            session_id='session-1',
            download=self.dialog.downloadSubtitles,
            player=self.dialog,
            anchor=(1880, 910, 'bottom-right'),
        )

    def test_subtitle_delay_opens_kodis_slider(self):
        self.dialog.showOSD()

        self.clicked(playersettings.SUBTITLE_DELAY)

        self.assertTrue(ENV.builtin_called('SubtitleDelay'))
        self.assertEqual(self.dialog.getProperty('show.OSD'), '')
        self.assertEqual(self.dialog.lastSubtitleNavAction, 'delay')

    def test_a_stream_is_applied(self):
        self.video.subtitle = 'eng-srt'

        _, result = self.clicked('eng-srt')

        self.assertTrue(result)
        self.handler.setSubtitles.assert_called_once()

    def test_auto_sync_toggles(self):
        sss = SimpleNamespace(should_auto_sync_unforced=False, force_auto_sync=None, should_auto_sync=False)
        self.video.subtitle = sss
        self.dialog.initialSubtitleStream = sss

        self.clicked(playersettings.SUBTITLE_AUTO_SYNC)
        first = (sss.force_auto_sync, sss.should_auto_sync)
        self.clicked(playersettings.SUBTITLE_AUTO_SYNC)

        self.assertEqual((first, sss.force_auto_sync), ((True, True), False))
        self.assertEqual(self.dialog.lastSubtitleNavAction, 'auto_sync')


class AutoSyncTest(SettingsTestCase):
    def setUp(self):
        super().setUp()
        self.sss = SimpleNamespace(should_auto_sync_unforced=False, force_auto_sync=None, should_auto_sync=False)
        self.video.subtitle = self.sss
        self.dialog.initialSubtitleStream = self.sss

    def test_direct_play_sets_the_subtitle_again(self):
        chosen = self.player.playerObject.choice.subtitleStream = SimpleNamespace()

        self.dialog.toggleSubtitleAutoSync()

        self.handler.setSubtitles.assert_called_once_with(
            do_sleep=False,
            honor_forced_subtitles_override=False,
            honor_deselect_subtitles=False,
            ref='_current_subtitle_idx',
        )
        self.assertEqual((chosen.should_auto_sync, chosen.force_auto_sync), (True, True))
        self.assertEqual(self.seeks(), [])

    def test_a_transcode_restarts_where_it_is(self):
        self.dialog.isDirectPlay = False

        self.dialog.toggleSubtitleAutoSync()

        self.assertEqual(self.seeks(), [(100_000, True)])

    def test_no_subtitle_nothing_to_sync(self):
        self.video.subtitle = None

        self.dialog.toggleSubtitleAutoSync()

        self.assertEqual((self.handler.setSubtitles.call_count, self.seeks()), (0, []))


class ApplyChangesTest(SettingsTestCase):
    def test_nothing_changed(self):
        self.assertTrue(self.dialog.applyVideoSettingsChanges())
        self.assertEqual((self.seeks(), self.player.playerObject.rebuild.call_count), ([], 0))

    def test_direct_play_switches_a_subtitle_in_place(self):
        self.video.subtitle = 'eng-srt'

        self.assertTrue(self.dialog.applyVideoSettingsChanges())

        self.handler.setSubtitles.assert_called_once()
        self.player.playerObject.rebuild.assert_called_once_with(self.video)
        self.player.playerObject.getServerDecision.assert_called_once_with()
        self.assertEqual((self.seeks(), self.dialog.lastSubtitleNavAction), ([], 'forward'))

    def test_direct_play_switches_an_audio_track_in_place(self):
        self.video.audio = 'ger-ac3'

        self.assertTrue(self.dialog.applyVideoSettingsChanges())

        self.handler.setAudioTrack.assert_called_once_with()
        self.assertEqual(self.seeks(), [])

    def test_restarts_where_switching_in_place_cant_work(self):
        cases = [
            ('an audio track on a transcode', 'audio', 'ger-ac3', dict(isDirectPlay=False)),
            ('a subtitle on a transcode', 'subtitle', 'eng-srt', dict(isTranscoded=True)),
            ('a video setting', 'settings', SimpleNamespace(prefOverrides={'videoQuality': '8'}), {}),
        ]
        for label, name, value, dialog_state in cases:
            with self.subTest(label):
                dialog = self.build()
                for key, state in dialog_state.items():
                    setattr(dialog, key, state)
                setattr(self.video, name, value)

                self.assertFalse(dialog.applyVideoSettingsChanges())
                self.assertEqual(self.seeks(), [(100_000, True)])

    def test_a_direct_play_that_must_now_transcode_restarts(self):
        metadata = self.player.playerObject.metadata
        self.player.playerObject.rebuild.side_effect = lambda video: setattr(metadata, 'isTranscoded', True)
        self.video.audio = 'ger-truehd'

        self.assertFalse(self.dialog.applyVideoSettingsChanges())
        self.assertEqual(self.seeks(), [(100_000, True)])

    def test_coreelecs_alternate_seek_pauses_and_seeks_back_after_an_audio_switch(self):
        self.dialog.useAlternateSeek = True
        self.player.position = 100.0
        ENV.cond_visibility['Player.Paused'] = False
        self.video.audio = 'ger-ac3'

        self.assertTrue(self.dialog.applyVideoSettingsChanges())

        self.assertEqual((self.player.told, self.seeks()), (['pause'], [(98_500, False)]))
        self.assertTrue(self.dialog.videoPausedForAudioStreamChange)


    def test_the_seek_back_after_an_audio_switch_counts_from_the_start_of_the_title(self):
        # the player's own time is the file's: in part two (it starts at 1800 s) the seek takes whole-title time
        self.player.playerObject.startOffset = 1800
        self.dialog.useAlternateSeek = True
        self.player.position = 100.0
        ENV.cond_visibility['Player.Paused'] = False
        self.video.audio = 'ger-ac3'

        self.assertTrue(self.dialog.applyVideoSettingsChanges())

        self.assertEqual(self.seeks(), [(1_898_500, False)])


class ButtonsTest(SettingsTestCase):
    def test_vs10s_player_info(self):
        for choice, opened in ((playersettings.VS10_PLAYER_INFO, True), (None, False)):
            with self.subTest(opened=opened), \
                    mock.patch.object(playersettings, 'showVS10Dialog', return_value=choice) as picker:
                ENV.builtins.clear()

                self.dialog.vs10ButtonClicked()

                picker.assert_called_once_with(anchor=(1880, 910, 'bottom-right'))
                self.assertEqual(ENV.builtin_called('ActivateWindow(playerprocessinfo)'), opened)

    def test_settings_open_over_the_osd_and_apply_what_changed(self):
        seen = []

        def show(video, via_osd, parent, anchor=None):
            seen.append((video, via_osd, parent, anchor, self.dialog.getProperty('settings.visible')))
            self.video.audio = 'ger-ac3'

        with mock.patch.object(playersettings, 'showDialog', show):
            self.assertTrue(self.dialog.showSettings())

        self.assertEqual(seen, [(self.video, True, self.dialog, (1880, 910, 'bottom-right'), '1')])
        self.assertEqual(self.dialog.getProperty('settings.visible'), '')
        self.handler.setAudioTrack.assert_called_once_with()


class EmbeddedSubtitleTest(SettingsTestCase):
    """CoreELEC: Kodi shows a newly chosen embedded subtitle only after a seek (Kodi issue #21086)."""

    def setUp(self):
        super().setUp()
        self.patch(util, 'CE_NEEDS_EMBEDDED_SEEKBACK', True)
        self.video.current_subtitle_is_embedded = True
        self.video.subtitle = 'eng-pgs'

    def test_a_seek_back_after_setting_it(self):
        for alternate, back_to in ((False, 99_900), (True, 98_500)):
            with self.subTest(alternate=alternate):
                self.handler.seek.reset_mock()
                self.dialog.useAlternateSeek = alternate

                self.dialog.setSubtitles()

                self.assertEqual(self.seeks(), [(back_to, False)])
                self.assertEqual(self.dialog.initialSubtitleStream, 'eng-pgs')

    def test_not_while_the_resume_seek_never_lands(self):
        self.handler.seekOnStart = 50_000
        util.MONITOR.abortRequested.return_value = False

        self.dialog.setSubtitles()

        self.assertEqual(self.seeks(), [])
        self.assertEqual(util.MONITOR.waitForAbort.call_count, 100)


class DownloadTest(SettingsTestCase):
    def setUp(self):
        super().setUp()
        self.dialog.downloadPlexSubtitles = mock.Mock(return_value=True)
        self.player.getVideoInfoTag = lambda: SimpleNamespace(getYear=lambda: 2024)
        self.player.getPlayingFile = lambda: 'http://pms.invalid/library/parts/5/file.mkv'
        self.player.updateInfoTag = mock.Mock()
        ENV.cond_visibility[SUBTITLE_SEARCH] = False
        ListItem.years = []
        self.patch(seekdialog_modern2027.xbmcgui, 'ListItem', ListItem)
        self.patch(util, 'KODI_VERSION_MAJOR', 21)

        def kodi_search_window(seconds):
            # Kodi opens its subtitle search, then the user closes it
            ENV.cond_visibility[SUBTITLE_SEARCH] = not ENV.cond_visibility[SUBTITLE_SEARCH]
            return False

        util.MONITOR.waitForAbort.side_effect = kodi_search_window

    def test_from_plex_paused_meanwhile(self):
        util.setSetting('subtitle_download_from', 'plex')

        self.dialog.downloadSubtitles()

        self.dialog.downloadPlexSubtitles.assert_called_once_with(self.video)
        self.handler.setSubtitles.assert_called_once_with(
            do_sleep=False, honor_forced_subtitles_override=False, honor_deselect_subtitles=False, ref=None
        )
        self.assertEqual(self.player.told, ['pause', 'pause'])
        self.assertFalse(ENV.builtin_called('SubtitleSearch'))

    def test_kodis_search_when_plex_has_none_and_falling_back(self):
        util.setSetting('subtitle_download_from', 'plex')
        util.setSetting('subtitle_download_fallback', True)
        self.dialog.downloadPlexSubtitles.return_value = None

        self.dialog.downloadSubtitles()

        self.assertTrue(ENV.builtin_called('SubtitleSearch'))
        self.assertEqual(self.dialog.lastSubtitleNavAction, 'download')

    def test_kodis_search_without_the_year_then_with_it_again(self):
        util.setSetting('subtitle_download_from', 'kodi')

        self.dialog.downloadSubtitles()

        self.assertTrue(ENV.builtin_called('SubtitleSearch'))
        self.assertEqual((ListItem.years, self.player.updateInfoTag.call_count), ([0, 2024], 2))
        self.assertFalse(ENV.cond_visibility[SUBTITLE_SEARCH])

    def test_asking_which(self):
        util.setSetting('subtitle_download_from', 'ask')
        for button, plex in ((0, True), (1, False)):
            with self.subTest(plex=plex), mock.patch.object(optionsdialog, 'show', return_value=button):
                ENV.builtins.clear()
                self.dialog.downloadPlexSubtitles.reset_mock()

                self.dialog.downloadSubtitles()

                self.assertEqual(
                    (self.dialog.downloadPlexSubtitles.called, ENV.builtin_called('SubtitleSearch')), (plex, not plex)
                )

    def test_the_opensubtitles_hash_for_kodis_search(self):
        util.setSetting('subtitle_download_from', 'kodi')
        util.setSetting('calculate_oshash', True)
        metadata = self.player.playerObject.metadata
        metadata.size, metadata.streamUrls = 4_000_000_000, ['http://pms.invalid/library/parts/5/file.mkv']

        with mock.patch.object(util, 'getOpenSubtitlesHash', return_value='8e245d9679d31e12') as oshash:
            self.dialog.downloadSubtitles()

        oshash.assert_called_once_with(4_000_000_000, 'http://pms.invalid/library/parts/5/file.mkv')
        self.assertEqual(util.getGlobalProperty('current_oshash', base='videoinfo.{0}'), '8e245d9679d31e12')
