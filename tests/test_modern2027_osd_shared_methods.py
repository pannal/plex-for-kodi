# coding=utf-8
"""
The video OSD's two classes - the PM4K one (seekdialog.SeekDialog) and Modern (2027)'s (a subclass) - answer the same
for the things they share: these pin both, on dialogs built without Kodi (`bare`), so a method either keeps its own
copy of a rule or inherits it with the same result.
"""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV  # noqa: F401
from lib import player  # noqa: F401 - initialize player before the seek dialogs
from lib import util
from lib.kodijsonrpc import builtin
from lib.windows import seekdialog, seekdialog_modern2027
from plexnet import plexapp
from plexnet.exceptions import ServerNotOwned
from tests.base import KodiTestCase

BASE, MODERN = seekdialog.SeekDialog, seekdialog_modern2027.Modern2027SeekDialog
BOTH = (BASE, MODERN)


def bare(cls, **attrs):
    """A dialog of that class with only these attributes: no window, no handler, nothing but what a test sets."""
    dialog = cls.__new__(cls)
    for name, value in attrs.items():
        setattr(dialog, name, value)  # not __dict__: some are slots
    return dialog


class PlaybackEndTest(KodiTestCase):
    def test_the_end_of_playback_stops_the_time_keeper(self):
        for cls in BOTH:
            for name in ('onPlayBackStopped', 'onPlayBackEnded', 'onPlayBackFailed'):
                with self.subTest(cls=cls.__name__, handler=name):
                    calls = mock.Mock()
                    dialog = bare(cls, killTimeKeeper=calls.kill, _endScan=calls.scan)
                    getattr(dialog, name)()
                    # Modern (2027) ends a running scan first; the PM4K OSD has none
                    expected = [mock.call.kill()] if cls is BASE else [mock.call.scan(), mock.call.kill()]
                    self.assertEqual(calls.mock_calls, expected)


class SkipChapterTest(KodiTestCase):
    def chapters(self):
        return [SimpleNamespace(startTime=lambda s=s: s, tag=t) for s, t in ((5000, ''), (20000, 'Two'), (40000, 'Three'))]

    def skip(self, cls, forward, offset=10000, without_osd=False):
        dialog = bare(cls, selectedOffset=offset, chapters=self.chapters(), skipByOffset=mock.Mock())
        return dialog, dialog.skipChapter(forward=forward, without_osd=without_osd)

    def test_forward_goes_to_the_next_chapter(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, result = self.skip(cls, True, without_osd=True)
                self.assertTrue(result)
                dialog.skipByOffset.assert_called_once_with(10000, without_osd=True)

    def test_backward_goes_to_the_chapter_before_the_last_two_seconds(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, result = self.skip(cls, False)
                self.assertTrue(result)
                dialog.skipByOffset.assert_called_once_with(-5000, without_osd=False)

    def test_no_chapter_to_go_to(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                for forward, offset in ((True, 40000), (False, 1000)):
                    dialog, result = self.skip(cls, forward, offset=offset)
                    self.assertFalse(result)
                    dialog.skipByOffset.assert_not_called()

    def test_the_pm4k_osd_shows_a_chapter_s_name_as_the_seek_time(self):
        dialog, _ = self.skip(BASE, True)
        self.assertEqual(dialog.forceNextTimeAsChapter, 'Two')


class ShowPPIDialogTest(KodiTestCase):
    """The playback info panel gets the connection of the server the video plays from."""

    def dialog(self, cls, session, fallback=None):
        video = SimpleNamespace(
            ratingKey='9', anyLANConnection=None,
            server=SimpleNamespace(findVideoSession=mock.Mock(side_effect=session), anyLANConnection='the video server'))
        props = {}
        return bare(
            cls, handler=SimpleNamespace(sessionID='s1', player=SimpleNamespace(started=True, video=video)),
            lastTimelineResponse=fallback, setProperty=props.__setitem__, getProperty=lambda name: props.get(name, ''),
        ), video

    def run_ppi(self, cls, session, fallback=None):
        info = mock.Mock(return_value=SimpleNamespace(attributes={}))
        servers = SimpleNamespace(selectedServer=SimpleNamespace(anyLANConnection='the selected server'))
        patches = [mock.patch.object(module, 'VideoSessionInfo', info, create=True)
                   for module in (seekdialog, seekdialog_modern2027)]
        patches.append(mock.patch.object(plexapp, 'SERVERMANAGER', servers, create=True))
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        dialog, video = self.dialog(cls, session, fallback)
        dialog.showPPIDialog()
        return info, video

    def test_the_info_of_the_session_the_server_lists(self):
        lan = {BASE: 'the selected server', MODERN: 'the video server'}
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                info, video = self.run_ppi(cls, [object()])
                info.assert_called_once()
                args = info.call_args[0]
                self.assertEqual((args[1], args[2]), (video, lan[cls]))

    def test_the_timeline_response_when_the_session_is_not_ours(self):
        lan = {BASE: 'the selected server', MODERN: 'the video server'}
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                info, video = self.run_ppi(cls, ServerNotOwned, fallback={'a': 1})
                info.assert_called_once_with(None, video, lan[cls], incompleteSessionData={'a': 1})


class VideoSettingsHaveChangedTest(KodiTestCase):
    def dialog(self, cls, subtitle):
        video = SimpleNamespace(
            settings=SimpleNamespace(prefOverrides={'a': 1}), selectedAudioStream=lambda: 'audio',
            selectedSubtitleStream=mock.Mock(return_value=subtitle))
        return bare(cls, handler=SimpleNamespace(player=SimpleNamespace(video=video)), initialVideoSettings={'a': 1}, initialAudioStream='audio',
                    initialSubtitleStream='old', isDirectPlay=True, isTranscoded=False), video

    def test_a_new_subtitle_is_a_change_and_the_new_baseline(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                with mock.patch.object(seekdialog, 'getNativeLanguages', return_value='NL', create=True), \
                        mock.patch.object(seekdialog_modern2027, 'getNativeLanguages', return_value='NL', create=True):
                    dialog, video = self.dialog(cls, 'new')
                    changed = dialog.videoSettingsHaveChanged()
                video.selectedSubtitleStream.assert_called_once_with(deselect_subtitles='NL')
                self.assertEqual((changed.subtitle, changed.audio, changed.video, changed.reload),
                                 (True, False, False, False))
                self.assertEqual(dialog.initialSubtitleStream, 'new')

    def test_nothing_changed(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, _ = self.dialog(cls, 'old')
                changed = dialog.videoSettingsHaveChanged()
                self.assertFalse(any((changed.subtitle, changed.audio, changed.video, changed.reload)))


class TimeKeeperIdleTest(KodiTestCase):
    """A paused player starts the idle clock, unless Modern (2027) is the one pausing it for a scan or a seek."""

    def tick(self, cls, **extra):
        dialog = bare(
            cls, handler=SimpleNamespace(player=SimpleNamespace(isExternal=False, playerObject=object())), started=True,
            stopPlaybackOnIdle=600, idleTime=None, timeKeeperTime=0, playbackTime=0, isDirectPlay=True,
            getProperty=lambda name: '', **extra)
        with mock.patch.object(seekdialog.xbmc, 'getCondVisibility', return_value=True):
            dialog.onTimeKeeperCallback()
        return dialog

    def test_paused_starts_the_idle_clock(self):
        for cls, extra in ((BASE, {}), (MODERN, dict(_seekPaused=None, _scan=None))):
            with self.subTest(cls=cls.__name__):
                dialog = self.tick(cls, **extra)
                self.assertTrue(dialog.idleTime)
                self.assertEqual(dialog.playbackTime, 1000)

    def test_a_scan_or_a_seek_pause_does_not(self):
        for extra in (dict(_seekPaused='trickplay', _scan=None), dict(_seekPaused=None, _scan=object())):
            with self.subTest(extra=extra):
                self.assertIsNone(self.tick(MODERN, **extra).idleTime)


class HideOSDTest(KodiTestCase):
    def hide(self, cls):
        playlist = mock.Mock()
        dialog = bare(
            cls, setProperty=mock.Mock(), setFocusId=mock.Mock(), getProperty=lambda name: '', resetSeeking=mock.Mock(),
            _updateOSDSignal=mock.Mock(), playlistDialog=playlist, _playlistDialogVisible=True)
        dialog.hideOSD(skipMarkerFocus=True)
        dialog.resetSeeking.assert_called_once()
        dialog._updateOSDSignal.assert_called_once()
        return dialog, playlist

    def test_the_pm4k_osd_closes_its_playlist_dialog(self):
        dialog, playlist = self.hide(BASE)
        playlist.doClose.assert_called_once()
        self.assertIsNone(dialog.playlistDialog)
        self.assertFalse(dialog.playlistDialogVisible)

    def test_modern_2027_leaves_the_playlist_dialog_alone(self):
        dialog, playlist = self.hide(MODERN)
        playlist.doClose.assert_not_called()
        self.assertIs(dialog.playlistDialog, playlist)


class DownloadSubtitlesTest(KodiTestCase):
    """The Subtitles picker's Download: Plex's or Kodi's own search, as the setting says or the user answers."""

    def run_download(self, cls, source, plex=True, fallback=False):
        settings = {'subtitle_download_from': source, 'subtitle_download_fallback': fallback}
        playing = {'state': 'playing'}
        told = []

        def pause():
            told.append('pause')
            playing['state'] = 'paused' if playing['state'] == 'playing' else 'playing'

        class Player:
            STATE_PLAYING, STATE_PAUSED, video, playerObject = 'playing', 'paused', 'the video', None
            playState = property(lambda self: playing['state'])
            getVideoInfoTag = staticmethod(lambda: None)
            getPlayingFile = staticmethod(lambda: 'file.mkv')

        play = Player()
        play.pause = pause
        dialog = bare(
            cls, handler=SimpleNamespace(player=play, playlist=None), downloadPlexSubtitles=mock.Mock(return_value=plex),
            setSubtitles=mock.Mock(), lastSubtitleNavAction='')
        patches = [
            mock.patch.object(util, 'getSetting', side_effect=lambda key, *a: settings.get(key)),
            mock.patch.object(builtin, 'ActivateWindow'),
            mock.patch.object(seekdialog.xbmc, 'getCondVisibility', side_effect=[True, False]),
            mock.patch.object(seekdialog.optionsdialog, 'show', return_value=0),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        dialog.downloadSubtitles()
        return dialog, told

    def test_plex_download_sets_the_new_subtitle_and_leaves_playback_as_it_was(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, told = self.run_download(cls, 'plex', plex=True)
                dialog.downloadPlexSubtitles.assert_called_once_with('the video')
                dialog.setSubtitles.assert_called_once_with(
                    honor_forced_subtitles_override=False, honor_deselect_subtitles=False, ref=None)
                self.assertEqual(told, ['pause', 'pause'])
                self.assertEqual(dialog.lastSubtitleNavAction, '')

    def test_plex_found_nothing_and_the_fallback_is_on_so_kodi_searches(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, _ = self.run_download(cls, 'plex', plex=None, fallback=True)
                dialog.setSubtitles.assert_not_called()
                self.assertEqual(dialog.lastSubtitleNavAction, 'download')
                builtin.ActivateWindow.assert_called_once_with('SubtitleSearch')

    def test_plex_failed_without_the_fallback_does_not_search(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, _ = self.run_download(cls, 'plex', plex=False)
                dialog.setSubtitles.assert_not_called()
                self.assertEqual(dialog.lastSubtitleNavAction, '')

    def test_asking_picks_kodi_with_the_second_button(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, _ = self.run_download(cls, 'ask')
                dialog.downloadPlexSubtitles.assert_called_once()  # button 0 is Plex

    def test_kodi_only_searches_and_never_asks_plex(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, told = self.run_download(cls, 'kodi')
                dialog.downloadPlexSubtitles.assert_not_called()
                self.assertEqual((dialog.lastSubtitleNavAction, told), ('download', []))


class SetSubtitlesTest(KodiTestCase):
    def set(self, cls):
        play = SimpleNamespace(video=SimpleNamespace(current_subtitle_is_embedded=False))
        handler = SimpleNamespace(player=play, setSubtitles=mock.Mock())
        dialog = bare(cls, handler=handler, initialSubtitleStream='old',
                      currentSubtitleStream=lambda: 'now')
        dialog.setSubtitles(do_sleep=True, ref=None)
        handler.setSubtitles.assert_called_once_with(
            do_sleep=True, honor_forced_subtitles_override=False, honor_deselect_subtitles=False, ref=None)
        return dialog

    def test_the_handler_sets_the_subtitles(self):
        self.set(BASE)

    def test_modern_2027_takes_what_is_on_screen_as_the_settings_baseline(self):
        self.assertEqual(self.set(MODERN).initialSubtitleStream, 'now')
        self.assertEqual(self.set(BASE).initialSubtitleStream, 'old')


class SeekByOffsetTest(KodiTestCase):
    """Selecting a seek point: clamped five seconds short of the end and to 1, then the OSD shows the step."""

    def seek(self, cls, offset, selected=10000, duration=100000, auto_seek=False):
        dialog = bare(
            cls, selectedOffset=selected, offset=selected, _duration=duration, useAlternateSeek=False,
            updateProgress=mock.Mock(), setBigSeekShift=mock.Mock(), resetAutoSeekTimer=mock.Mock(),
            bigSeekHideTimer=mock.Mock(), setProperty=mock.Mock(), beginSeeking=mock.Mock(), initialized=False,
            _seeking=False, _seekingWithoutOSD=False, _forcedLastSkipAmount=0)
        return dialog, dialog.seekByOffset(offset, auto_seek=auto_seek, without_osd=True)

    def test_it_moves_the_selection(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, result = self.seek(cls, 3000)
                self.assertTrue(result)
                self.assertEqual((dialog.selectedOffset, dialog._seeking, dialog._seekingWithoutOSD), (13000, True, True))
                dialog.updateProgress.assert_called_once_with(set_to_current=False, no_osd=True)

    def test_it_stops_five_seconds_before_the_end(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, result = self.seek(cls, 9000, selected=90000)
                self.assertEqual((result, dialog.selectedOffset, dialog._forcedLastSkipAmount), (True, 95000, 5000))
                dialog, result = self.seek(cls, 1000, selected=95500)
                self.assertFalse(result)
                dialog.updateProgress.assert_not_called()

    def test_it_stops_at_one(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, result = self.seek(cls, -9000, selected=5)
                self.assertEqual((result, dialog.selectedOffset, dialog._forcedLastSkipAmount), (True, 1, -4))

    def test_an_auto_seek_starts_its_timer(self):
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                dialog, _ = self.seek(cls, 3000, auto_seek=True)
                dialog.resetAutoSeekTimer.assert_called_once_with()
                dialog, _ = self.seek(cls, 3000)
                dialog.resetAutoSeekTimer.assert_not_called()

    def test_the_pm4k_osd_shifts_its_big_seek_row_and_keeps_it_up(self):
        dialog, _ = self.seek(BASE, 3000)
        dialog.setBigSeekShift.assert_called_once_with()
        dialog.bigSeekHideTimer.reset.assert_called_once_with()

    def test_modern_2027_shows_the_seek_look(self):
        dialog, _ = self.seek(MODERN, 3000)
        dialog.setProperty.assert_called_with('button.seek', '1')
        dialog.beginSeeking.assert_called_once_with()
        dialog.setBigSeekShift.assert_not_called()


class SetupTest(KodiTestCase):
    """The PM4K OSD's setup for a new video: its properties, the navbar's room and the time format."""

    def setup_dialog(self, cls=BASE, duration=3_000_000, nav=(), **kwargs):
        props = {name: '1' for name in nav}
        video = SimpleNamespace(type='movie', year=1999, ratingKey='1')
        dialog = bare(
            cls, handler=SimpleNamespace(player=SimpleNamespace(video=video), playlist=None),
            no_spoilers=(), no_time_no_osd_spoilers=False, subtitleButtonLeft=0, timeFmtKodi='hh:mm:ss',
            setProperty=props.__setitem__, setBoolProperty=lambda name, value: props.__setitem__(name, bool(value)),
            getProperty=lambda name: props.get(name, ''), sameMarkerPart=lambda meta: True, killTimeKeeper=mock.Mock(),
            resetMarkerStates=mock.Mock(), reuseDialog=mock.Mock(), update=mock.Mock())
        with mock.patch.object(util.addonSettings, 'playerShowBuffer', True, create=True):
            dialog.setup(duration, SimpleNamespace(isTranscoded=False), offset=7, bif_url='http://s/1?x', title='T',
                         title2='T2', chapters=['c'], **kwargs)
        return dialog, props

    def test_the_title_and_flags(self):
        dialog, props = self.setup_dialog()
        self.assertEqual((dialog.title, dialog.title2, dialog.baseOffset, dialog.isDirectPlay, dialog.isTranscoded),
                         ('T', 'T2', 7, True, False))
        self.assertEqual(
            {k: props[k] for k in ('video.title', 'is.show', 'hide.title', 'ep.year', 'show.buffer', 'theme', 'initialized')},
            {'video.title': 'T', 'is.show': '', 'hide.title': False, 'ep.year': '', 'show.buffer': '1',
             'theme': 'modern', 'initialized': False})
        self.assertEqual((dialog.hasBif, dialog.baseURL, dialog.idleTime, dialog.playbackTime), (True, 'http://s/{0}?x', None, 0))
        dialog.update.assert_called_once_with()
        dialog.resetMarkerStates.assert_called_once_with()

    def test_the_subtitle_button_moves_over_for_each_missing_navbar_button(self):
        room = seekdialog.SeekDialog.NAVBAR_BTN_SIZE
        for nav, buttons in (((), 2), (('nav.playlist',), 1), (('nav.playlist', 'nav.prevnext'), 0)):
            with self.subTest(nav=nav):
                self.assertEqual(self.setup_dialog(nav=nav)[0].subtitleButtonLeft, buttons * room)

    def test_a_video_under_an_hour_shows_no_hours(self):
        self.assertEqual(self.setup_dialog(duration=3_599_000)[0].timeFmtKodi, 'mm:ss')
        self.assertEqual(self.setup_dialog(duration=3_600_000)[0].timeFmtKodi, 'hh:mm:ss')


class UpdateCurrentCacheTest(KodiTestCase):
    def test_empty_progress_cache_label_does_not_raise(self):
        ENV.infolabels['Player.ProgressCache'] = ''
        for cls in BOTH:
            with self.subTest(cls=cls.__name__):
                pos_ctrl = mock.Mock(getWidth=mock.Mock(return_value=100))
                cache_ctrl = mock.Mock()
                dialog = bare(
                    cls,
                    _duration=1_000_000,
                    trueOffset=lambda: 100_000,
                    isDirectPlay=True,
                    isTranscoded=False,
                    lastFocusID=0,
                    positionControl=pos_ctrl,
                    cacheControl=cache_ctrl,
                    _barWidths={},
                    _barCaps={},
                    setPlayed=mock.Mock(),
                    setBarPercent=mock.Mock(),
                )
                with mock.patch.object(util.addonSettings, 'playerShowBuffer', True, create=True), \
                        mock.patch.object(util, 'KODI_VERSION_MAJOR', 21):
                    dialog.updateCurrent(update_position_control=True)
                if cls is BASE:
                    cache_ctrl.setWidth.assert_called_once()
                else:
                    dialog.setBarPercent.assert_called_once()
