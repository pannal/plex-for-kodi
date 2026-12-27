"""Playback fixes from the CodeRabbit review of the version PRs (plexnet decision engine, player handoffs)."""

import os
import tempfile
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexplayer, video, versions  # noqa: E402
from lib import player as libplayer  # noqa: E402
from lib.windows import copies  # noqa: E402
from lib.playback_utils import PlaybackManager  # noqa: E402
from lib.windows import episodes  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def metadata(ids, inaccessible=()):
    item = ET.Element('Video', type='movie', ratingKey='7', key='/library/metadata/7', title='Example')
    for identifier in ids:
        media = ET.SubElement(item, 'Media', id=identifier)
        part = ET.SubElement(media, 'Part', id='part-' + identifier, key='/parts/' + identifier)
        if identifier in inaccessible:
            part.set('accessible', '0')
        ET.SubElement(part, 'Stream', streamType='2', selected='1', id='audio-' + identifier)
    return item


class DecisionEngineTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.interface = ensure_plex_interface()
        self.server = mock.Mock(uuid='server-a')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'settings.json')
        patcher = mock.patch.object(self.interface, 'playbackManager', None)
        patcher.start()
        self.addCleanup(patcher.stop)
        manager = PlaybackManager.__new__(PlaybackManager)
        manager.dataPath = self.path
        manager.setServerUUID(self.server)
        manager.setUserID(mock.Mock(ID='a'), reallyChanged=True)
        manager._data = manager.load()
        self.interface.playbackManager = manager

    def test_the_committed_automatic_choice_outranks_a_saved_request_on_the_target_copy(self):
        # playback-M01: ranking another copy committed its best file; that copy's own older saved file must not win
        movie = video.Movie(metadata(['hd', 'uhd']), server=self.server)
        self.interface.playbackManager(movie, key='media_version', value='hd')
        movie.versionScope = versions.scope(movie)
        movie.automaticVersion = versions.identity(movie.media[1])
        self.assertEqual(plexplayer.PlexPlayer(movie).choice.part.key, '/parts/uhd')

    def test_a_new_manual_choice_still_outranks_the_automatic_one(self):
        movie = video.Movie(metadata(['hd', 'uhd']), server=self.server)
        movie.versionScope = versions.scope(movie)
        movie.automaticVersion = versions.identity(movie.media[1])
        versions.remember(movie, movie.media[0])
        self.assertEqual(plexplayer.PlexPlayer(movie).choice.part.key, '/parts/hd')

    def test_a_rejected_automatic_file_falls_back_to_an_accessible_one(self):
        # playback-m15: the automatic file went offline; its selected flag must not keep it in the running
        movie = video.Movie(metadata(['hd', 'uhd'], inaccessible=['hd']), server=self.server)
        versions.select(movie, movie.media[0])
        movie.versionScope = versions.scope(movie)
        movie.automaticVersion = versions.identity(movie.media[0])
        self.assertEqual(plexplayer.PlexPlayer(movie).choice.part.key, '/parts/uhd')

    def subtitled(self, audio):
        data = metadata(['hd', 'uhd'])
        stream = data[1][0][0]
        stream.set('languageCode', audio)
        ET.SubElement(data[1][0], 'Stream', streamType='3', id='sub-uhd', selected='1', languageCode='eng')
        return data

    def test_subtitles_hidden_by_the_audio_language_are_not_turned_off_for_good(self):
        # playback-m01: english audio hides the english subtitles; once a reload brings german audio they show again
        movie = video.Movie(self.subtitled('eng'), server=self.server)
        copies.chooseVersion(movie, movie.media[1])
        with mock.patch.object(video, 'getNativeLanguages', return_value=['eng']):
            self.assertIsNone(movie.selectedSubtitleStream(deselect_subtitles=['eng']))
            movie.reload(data=self.subtitled('deu'))
        subtitle = [s for s in movie.mediaChoice.part.streams if s.id == 'sub-uhd'][0]
        self.assertTrue(subtitle.isSelected())

    def split(self):
        item = ET.Element('Video', type='movie', ratingKey='7', key='/library/metadata/7', title='Example')
        for parts in (('p1', 'p2'), ('p1', 'p3')):  # two presentations that open with the same file
            media = ET.SubElement(item, 'Media', id='A')
            for part in parts:
                ET.SubElement(media, 'Part', id=part, key='/parts/' + part)
        return item

    def test_a_reload_restores_the_presentation_that_was_chosen(self):
        # playback-m06: both presentations share media id A; the reload must not pick the last one
        movie = video.Movie(self.split(), server=self.server)
        copies.chooseVersion(movie, movie.media[0])
        movie.reload(data=self.split())
        self.assertEqual([p.id for p in movie.mediaChoice.media.parts], ['p1', 'p2'])

    def test_without_a_saved_choice_the_same_parts_are_matched(self):
        movie = video.Movie(self.split(), server=self.server)
        versions.select(movie, movie.media[0])
        movie.reload(data=self.split(), fromMediaChoice=True)
        self.assertEqual([p.id for p in movie.mediaChoice.media.parts], ['p1', 'p2'])


class CreditsBetweenTicksTest(KodiTestCase):
    def watched(self, behaviour, playhead, final):
        # modernui-m23: the last tick stored 1499.8 s; the stop comes at the playhead, after the marker started
        handler = libplayer.SeekPlayerHandler.__new__(libplayer.SeekPlayerHandler)
        handler.creditMarkerHit = None
        handler.getVideoPlayedFac = mock.Mock(return_value=0.1)
        server = mock.Mock(prefs={'LibraryVideoPlayedAtBehaviour': behaviour})
        handler.player = mock.Mock(video=mock.Mock(server=server, has_credit_markers=True), isExternal=False)
        marker = mock.Mock(startTimeOffset=1_500_000, final=final)
        handler.dialog = mock.Mock(markers=[{'marker_type': 'credits', 'marker': marker}])
        cls = libplayer.SeekPlayerHandler
        with mock.patch.object(
            cls, 'trueTime', new_callable=mock.PropertyMock, return_value=playhead
        ), mock.patch.object(cls, 'playedThresholdPerc', new_callable=mock.PropertyMock, return_value=90):
            return handler.getVideoWatched()

    def test_a_stop_just_after_a_credits_marker_started_counts_as_watched(self):
        for behaviour, final in ((1, True), (2, False), (2, True), (3, False)):
            with self.subTest(behaviour=behaviour, final=final):
                self.assertTrue(self.watched(behaviour, 1500.2, final))
                self.assertFalse(self.watched(behaviour, 1499.8, final))

    def test_a_first_marker_is_not_the_final_one(self):
        self.assertFalse(self.watched(1, 1500.2, False))


class UnknownRuntimeProgressTest(KodiTestCase):
    def test_a_resumed_episode_without_a_runtime_draws_no_progress_instead_of_failing(self):
        # playback-M11: a split Silo movie or episode may keep its resume point while its runtime is unknown
        ensure_plex_interface()
        window = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        window.width = 400
        window.progressImageControl = mock.Mock()
        item = ET.Element('Video', type='episode', ratingKey='7', viewOffset='60000')
        mli = mock.Mock(dataSource=video.Episode(item, server=mock.Mock()))
        window.setProgress(mli)
        window.progressImageControl.setWidth.assert_called_once_with(1)


class RefusedAdvanceTest(KodiTestCase):
    def test_a_refusal_after_the_handoff_keeps_the_playing_episode_whole(self):
        # playback-M12: the provider refuses the next item after the player took it as current; the old one plays on
        from plexnet import playlist as plexPlaylist
        from .test_playback_transitions import Playback

        ensure_plex_interface()
        p = Playback()
        p.bgmPlaying = False
        p.open = mock.Mock()
        playing_video, playing = p.video, p.playerObject = mock.Mock(name='A'), mock.Mock(name='A player')
        handler = p.handler
        handler.playlist = plexPlaylist.LocalPlaylist([playing_video, mock.Mock(name='B')], mock.Mock())
        handler.playlist.pos = 0
        refused = plexplayer.DecisionFailure('refused', 'Silo says no')
        with mock.patch.object(libplayer.plexplayer, 'PlexPlayer') as build, mock.patch.object(
            libplayer.util, 'showNotification'
        ):
            build.return_value.build.side_effect = refused
            p.playerAction('next')
        self.assertEqual(handler.playlist.pos, 0)
        self.assertIs(p.video, playing_video)
        self.assertIs(p.playerObject, playing)
