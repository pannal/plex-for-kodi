from unittest.mock import Mock, call, patch

from kodienv import ENV

ENV.abort_requested = True
from lib import player
from tests.base import KodiTestCase


class ExternalSubtitleSelectionTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.kodi = Mock()
        self.kodi.playerObject = None
        self.subtitle = self.kodi.video.selectedSubtitleStream.return_value
        self.handler = player.SeekPlayerHandler(self.kodi)
        self.kodi.handler = self.handler
        self.handler.mode = self.handler.MODE_ABSOLUTE
        self.handler._lastSetEmbeddedSubIdx = 0
        self.rpc = Mock()
        self.rpc.GetActivePlayers.return_value = [{'playerid': 1, 'type': 'video'}]
        self.embedded = dict(index=0, name='chs', codec='PGS')
        self.external = dict(index=6, name='1578635 (External)', codec='')
        self.report(self.embedded, [self.embedded])
        self.subtitle.getSubtitleServerPath.return_value = 'https://example.test/library/streams/1578635?encoding=utf-8'
        for p in (patch.object(player.kodijsonrpc, 'rpc', Mock(Player=self.rpc)),
                  patch.object(player.xbmc, 'getLocalizedString', return_value='(External)')):
            p.start()
            self.addCleanup(p.stop)

    def report(self, current, streams, enabled=True):
        self.rpc.GetProperties.return_value = dict(currentsubtitle=current, subtitles=streams, subtitleenabled=enabled)

    def tick(self, current, enabled=True, streams=None):
        self.report(current, [self.embedded, self.external] if streams is None else streams, enabled)
        request = self.handler._pendingExternalSubtitle
        if request:
            self.handler.confirmExternalSubtitle(request)

    def apply_selection(self):
        self.handler.setSubtitles(do_sleep=False, honor_forced_subtitles_override=False,
                                  honor_deselect_subtitles=False)
        return [c for c in self.kodi.method_calls if c[0] in
                ('setSubtitles', 'setSubtitleStream', 'showSubtitles')]

    def test_external_file_becomes_visible_after_two_matching_reads(self):
        path = self.subtitle.getSubtitleServerPath.return_value
        self.assertEqual(self.apply_selection(), [call.showSubtitles(False), call.setSubtitles(path)])
        self.tick(self.external)
        self.kodi.showSubtitles.assert_called_once_with(False)
        self.tick(self.external)
        self.assertEqual(self.kodi.showSubtitles.call_args_list, [call(False), call(True)])
        self.rpc.SetSubtitle.assert_not_called()
        self.assertIsNone(self.handler._lastSetEmbeddedSubIdx)

    def test_fallback_to_pgs_reselects_registered_index_once_then_confirms(self):
        self.apply_selection()
        for stream in (self.external, self.embedded, self.embedded, self.external):
            self.tick(stream)
        self.rpc.SetSubtitle.assert_called_once_with(playerid=1, subtitle=6, enable=False)
        self.kodi.showSubtitles.assert_called_once_with(False)
        self.tick(self.external)
        self.kodi.showSubtitles.assert_called_with(True)
        self.assertEqual(self.kodi.setSubtitles.call_count, 1)

    def test_missing_or_ambiguous_tracks_time_out_without_selecting(self):
        self.apply_selection()
        self.tick(self.embedded, streams=[self.embedded])
        other = dict(self.external, index=7)
        self.tick(self.embedded, streams=[self.embedded, self.external, other])
        self.handler._pendingExternalSubtitle.deadline = 0
        self.tick(self.external)
        self.assertIsNone(self.handler._pendingExternalSubtitle)
        self.rpc.SetSubtitle.assert_not_called()
        self.kodi.showSubtitles.assert_called_once_with(False)

    def test_generic_external_label_matches_one_new_catalogue_entry(self):
        self.apply_selection()
        generic = dict(self.external, name='(External)')
        for _ in range(2):
            self.tick(generic, streams=[self.embedded, generic])
        self.kodi.showSubtitles.assert_called_with(True)

    def test_existing_same_basename_from_another_url_does_not_confirm(self):
        self.subtitle.getSubtitleServerPath.return_value = 'https://example.test/items/42/Stream.srt'
        old = dict(self.external, name='Stream (External)')
        self.report(old, [self.embedded, old])
        self.apply_selection()
        for _ in range(2):
            self.tick(old, streams=[self.embedded, old])
        self.kodi.showSubtitles.assert_called_once_with(False)
        new = dict(old, index=7)
        for _ in range(2):
            self.tick(new, streams=[self.embedded, old, new])
        self.kodi.showSubtitles.assert_called_with(True)

    def test_startup_without_active_player_can_recover_default_pgs(self):
        self.rpc.GetActivePlayers.return_value = []
        self.apply_selection()
        self.rpc.GetActivePlayers.return_value = [{'playerid': 1, 'type': 'video'}]
        self.tick(dict(self.embedded, isdefault=True))
        self.rpc.SetSubtitle.assert_not_called()
        self.tick(dict(self.embedded, isdefault=True))
        self.rpc.SetSubtitle.assert_called_once_with(playerid=1, subtitle=6, enable=False)

    def test_catalogue_can_publish_before_kodi_switches_to_the_file(self):
        self.apply_selection()
        for stream in (self.embedded, self.external, self.external):
            self.tick(stream)
        self.rpc.SetSubtitle.assert_not_called()
        self.kodi.showSubtitles.assert_called_with(True)

    def test_new_playback_cannot_receive_old_confirmation(self):
        self.apply_selection()
        self.tick(self.external)
        self.handler.playbackID = 'new playback'
        self.tick(self.external)
        self.kodi.showSubtitles.assert_called_once_with(False)
        self.assertIsNone(self.handler._pendingExternalSubtitle)

    def test_off_during_readback_cancels_the_pending_show(self):
        self.apply_selection()
        self.tick(self.external)
        self.tick(self.external, enabled=False)
        self.assertIsNone(self.handler._pendingExternalSubtitle)
        self.kodi.showSubtitles.assert_called_once_with(False)

    def test_pending_read_cannot_override_new_addon_selection(self):
        self.apply_selection()
        self.tick(self.external)
        previous = self.handler._pendingExternalSubtitle
        self.kodi.video.selectedSubtitleStream.return_value = None
        self.apply_selection()
        self.handler.confirmExternalSubtitle(previous)
        self.assertNotIn(call(True), self.kodi.showSubtitles.call_args_list)

    def test_switch_back_to_embedded_selects_and_shows_it(self):
        self.subtitle.getSubtitleServerPath.return_value = None
        self.subtitle.typeIndex = 0
        self.kodi.getSubtitleStream.return_value = 6
        self.assertEqual(self.apply_selection(), [
            call.showSubtitles(False), call.setSubtitleStream(0), call.showSubtitles(True)])

    def test_already_selected_embedded_track_can_be_shown_again(self):
        self.subtitle.getSubtitleServerPath.return_value = None
        self.subtitle.typeIndex = self.kodi.getSubtitleStream.return_value = 0
        self.assertEqual(self.apply_selection(), [call.showSubtitles(True)])

    def test_explicit_none_still_hides_subtitles(self):
        self.kodi.video.selectedSubtitleStream.return_value = None
        self.assertEqual(self.apply_selection(), [call.showSubtitles(False)])
