"""A sparse search hit must still play the selected file after a detail refresh."""

import os
import tempfile
from unittest import mock
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video, plexplayer, util  # noqa: E402
from lib.windows import copies, episodes, kodigui  # noqa: E402
from lib.playback_utils import PlaybackManager  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def metadata(ids, detailed=False, kind='movie'):
    item = ET.Element('Video', type=kind, ratingKey='7', key='/library/metadata/7', title='Example')
    for identifier in ids:
        media = ET.SubElement(item, 'Media', id=identifier)
        part = ET.SubElement(media, 'Part', id='part-' + identifier, key='/parts/' + identifier)
        if detailed:
            ET.SubElement(part, 'Stream', streamType='2', selected='1', id='audio-' + identifier)
    return item


class ManualVersionTest(KodiTestCase):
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
        self.restart('a')

    def restart(self, user):
        manager = PlaybackManager.__new__(PlaybackManager)
        manager.dataPath = self.path
        manager.setServerUUID(self.server)
        manager.setUserID(mock.Mock(ID=user), reallyChanged=True)
        manager._data = manager.load()
        self.interface.playbackManager = manager

    def test_open_from_keeps_file_and_audio_after_first_reload(self):
        movie = video.Movie(metadata(['hd', 'uhd']), server=self.server)
        copies.chooseVersion(movie, movie.media[1])
        self.assertEqual(movie.mediaChoice.part.key, '/parts/uhd')
        movie.reload(data=metadata(['hd', 'uhd'], detailed=True))
        self.assertEqual(movie.selectedAudioStream().id, 'audio-uhd')
        self.assertEqual(movie.mediaChoice.part.key, '/parts/uhd')

    def test_new_page_shows_the_selected_episode_file_after_reordering(self):
        original = video.Episode(metadata(['hd', 'uhd'], kind='episode'), server=self.server)
        copies.chooseVersion(original, original.media[1])
        fresh = video.Episode(metadata(['hd', 'uhd'], True, 'episode'), server=self.server)
        page = episodes.EpisodesPaginator.__new__(episodes.EpisodesPaginator)
        page.parentWindow = mock.Mock(episode=original)
        page.createListItem(fresh)
        self.assertEqual(fresh.selectedAudioStream().id, 'audio-uhd')
        fresh.reload(data=metadata(['uhd', 'hd'], True, 'episode'))
        self.assertEqual(plexplayer.PlexPlayer(fresh, 0, forceUpdate=True).choice.part.key, '/parts/uhd')

    def test_saved_id_is_used_even_before_opening_detail(self):
        movie = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        self.interface.playbackManager(movie, key='media_version', value='uhd')
        self.restart('a')
        self.assertEqual(plexplayer.PlexPlayer(movie).choice.part.key, '/parts/uhd')
        movie.reload(data=metadata(['hd'], True))
        with self.assertRaises(plexplayer.DecisionFailure):
            plexplayer.PlexPlayer(movie)

    def test_transcode_requests_current_index_and_resume_time(self):
        self.server.supportsFeature.return_value = False
        self.server.buildUrl.side_effect = lambda path, token: 'https://example.invalid' + path
        movie = video.Movie(metadata(['uhd', 'hd']), server=self.server)
        copies.chooseVersion(movie, movie.media[0])
        movie.reload(data=metadata(['hd', 'uhd'], True))
        player = plexplayer.PlexPlayer(movie, 42000, session_id='session')
        result = player.buildTranscode(self.server, util.AttributeDict(), 0, True, True, features=())
        query = parse_qs(urlsplit(result.streamUrls[0]).query)
        self.assertEqual(query['mediaIndex'], ['1'])
        self.assertEqual(query['offset'], ['42'])

    def test_resume_on_original_file_overrides_saved_encode_for_this_playback(self):
        from lib import version_progress, version_sources
        from lib.windows import version_menu

        data = metadata(['hd', 'uhd'], True)
        data.attrib.update(viewOffset='470000', lastViewedAt='100')
        data[0].set('duration', '7000000')
        data[1].set('duration', '7600000')
        movie = video.Movie(data, server=self.server)
        # played here on hd: the local history names the cursor's file (a Plex cursor names none, tvstate-M03)
        version_progress.record(movie, 470000, version_sources.sources(movie)[0])
        copies.chooseVersion(movie, movie.media[1])
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value='original') as prompt:
            selected = version_menu.direct(movie)
        prompt.assert_called_once()
        self.assertEqual(selected.viewOffset.asInt(), 470000)
        selected.reload(data=data)
        current = plexplayer.PlexPlayer(selected, 470000, forceUpdate=True)
        self.assertEqual(current.choice.part.key, '/parts/hd')
        self.assertEqual(current.choice.audioStream.id, 'audio-hd')
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value='resume'):
            following = version_menu.direct(selected)
        self.assertEqual(plexplayer.PlexPlayer(following).choice.part.key, '/parts/uhd')
        reopened = video.Movie(data, server=self.server)
        self.assertEqual(plexplayer.PlexPlayer(reopened).choice.part.key, '/parts/uhd')

    def test_manual_picker_original_resume_does_not_change_either_saved_choice(self):
        from lib import version_progress, version_sources, version_state
        from lib.windows import version_menu
        from plexnet import versions

        data = metadata(['hd', 'uhd'], True)
        data.attrib.update(viewOffset='470000', lastViewedAt='100')
        data[0].set('duration', '7000000')
        data[1].set('duration', '7600000')
        movie = video.Movie(data, server=self.server)
        # played here on hd: the local history names the cursor's file (a Plex cursor names none, tvstate-M03)
        version_progress.record(movie, 470000, version_sources.sources(movie)[0])
        copies.chooseVersion(movie, movie.media[1])
        choices = version_sources.sources(movie)
        version_state.remember(choices[1], True)
        version_progress.reconcile(choices)
        window = mock.Mock(
            video=movie,
            versionOrigin=movie,
            versionChoices=choices,
            versionLookup=version_sources.Lookup(movie),
            versionPreferences=(),
            versionMissing=False,
            versionRow=None,
            _writeGuard=kodigui.WriteGuard(),
        )
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=[1, 'original']):
            version_menu.choose(window)
        self.assertEqual(movie.mediaChoice.media.id, 'hd')
        reopened = video.Movie(data, server=self.server)
        self.assertEqual(versions.requested(reopened)['media'], 'uhd')
        self.assertEqual(version_state.saved(reopened, '')['media'], 'uhd')

    def test_detail_resume_uses_original_until_an_explicit_new_pick(self):
        from lib import version_progress, version_sources
        from lib.windows import version_menu

        data = metadata(['hd', 'uhd'], True)
        data.attrib.update(viewOffset='470000', lastViewedAt='100')
        data[0].set('duration', '7000000')
        data[1].set('duration', '7600000')
        movie = video.Movie(data, server=self.server)
        # played here on hd: the local history names the cursor's file (a Plex cursor names none, tvstate-M03)
        version_progress.record(movie, 470000, version_sources.sources(movie)[0])
        copies.chooseVersion(movie, movie.media[1])
        choices = version_sources.sources(movie)
        version_progress.reconcile(choices)
        window = mock.Mock(
            video=movie,
            versionOrigin=movie,
            versionChoices=choices,
            versionLookup=version_sources.Lookup(movie),
            versionMissing=False,
            versionRow=None,
        )
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value='original'):
            self.assertTrue(version_menu.ready(window))
        self.assertEqual(plexplayer.PlexPlayer(window.video, 470000).choice.part.key, '/parts/hd')
        copies.chooseVersion(movie, movie.media[1])
        self.assertEqual(plexplayer.PlexPlayer(movie, forceUpdate=True).choice.part.key, '/parts/uhd')

    def test_restart_resume_and_profile_switch(self):
        first = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        copies.chooseVersion(first, first.media[1])
        self.restart('a')
        fresh = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        self.assertEqual(plexplayer.PlexPlayer(fresh, 42000).choice.part.key, '/parts/uhd')
        self.restart('b')
        with self.assertRaises(plexplayer.DecisionFailure):
            plexplayer.PlexPlayer(first)
        other = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        self.assertEqual(other.selectedAudioStream().id, 'audio-hd')

    def test_replaced_part_cannot_reuse_the_old_choice(self):
        movie = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        copies.chooseVersion(movie, movie.media[1])
        updated = metadata(['hd', 'uhd'], True)
        updated[1][0].set('id', 'replacement')
        movie.reload(data=updated)
        with self.assertRaises(plexplayer.DecisionFailure):
            plexplayer.PlexPlayer(movie)

    def test_refusals_use_the_translated_messages(self):
        translated = {35570: 'version translated', 35571: 'profile translated'}
        with mock.patch.object(ENV, 'strings', return_value=translated):
            movie = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
            copies.chooseVersion(movie, movie.media[1])
            movie.reload(data=metadata(['hd'], True))
            with self.assertRaises(plexplayer.DecisionFailure) as version:
                plexplayer.PlexPlayer(movie)
            first = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
            copies.chooseVersion(first, first.media[1])
            self.restart('b')
            with self.assertRaises(plexplayer.DecisionFailure) as profile:
                plexplayer.PlexPlayer(first)
        self.assertEqual((version.exception.code, version.exception.reason), ('version', 'version translated'))
        self.assertEqual((profile.exception.code, profile.exception.reason), ('profile', 'profile translated'))

    def test_subtitles_turned_off_here_stay_off_after_reload(self):
        def subtitled(selected):
            data = metadata(['hd', 'uhd'], True)
            ET.SubElement(data[1][0], 'Stream', streamType='3', id='sub-uhd', selected=selected)
            return data

        movie = video.Movie(subtitled('0'), server=self.server)
        copies.chooseVersion(movie, movie.media[1])
        self.assertIsNone(plexplayer.PlexPlayer(movie).choice.subtitleStream)
        # the server's default turns the subtitles on: the choice made here wins
        movie.reload(data=subtitled('1'))
        self.assertIsNone(plexplayer.PlexPlayer(movie).choice.subtitleStream)

    def test_a_new_choice_outranks_one_kept_on_the_item(self):
        from plexnet import versions
        movie = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        # chosen before the profile was known: kept on the item only
        movie.manualVersion = dict(versions.identity(movie.media[0]), provider='plex')
        copies.chooseVersion(movie, movie.media[1])
        self.assertEqual(versions.requested(movie)['media'], 'uhd')

    def test_changed_server_default_does_not_replace_selected_audio(self):
        movie = video.Movie(metadata(['hd', 'uhd'], True), server=self.server)
        copies.chooseVersion(movie, movie.media[1])
        updated = metadata(['hd', 'uhd'], True)
        part = updated[1][0]
        part[0].set('selected', '0')
        part.insert(0, ET.Element('Stream', streamType='2', selected='1', id='dub'))
        movie.reload(data=updated)
        self.assertEqual(plexplayer.PlexPlayer(movie).choice.audioStream.id, 'audio-uhd')
