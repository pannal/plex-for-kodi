"""Progress belongs to one cut, even when a provider exposes one shared position."""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib import playback_sync, version_sources
from .base import KodiTestCase, ensure_plex_interface
from .test_version_sources import film


class ProgressTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.manager = mock.Mock(_currentServerUUID='media', _currentUserID='viewer')
        patcher = mock.patch.object(ensure_plex_interface(), 'playbackManager', self.manager)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.server = mock.Mock(uuid='media', sourceType='plex')

    def movie(self, key='a', offset=0, when=0, duration=7200000, edition=''):
        node = film(key, edition=edition)
        node.attrib.update(duration=str(duration), viewOffset=str(offset), lastViewedAt=str(when))
        return video.Movie(node, server=self.server)

    def test_latest_activity_including_completion_and_reset_beats_largest_offset(self):
        from lib import version_progress as progress

        old = self.movie('a', 3600000, 200)
        recent = self.movie('b', 90000, 300)
        sources = version_sources.sources(old) + version_sources.sources(recent)
        progress.reconcile(sources)
        self.assertEqual(old.viewOffset.asInt(), 90000)
        progress.record(recent, True)
        sibling = self.movie('a', 3600000, 200)
        progress.reconcile(version_sources.sources(sibling))
        self.assertEqual(sibling.viewOffset.asInt(), 0)
        self.assertEqual(sibling.viewCount.asInt(), 1)
        # the file Mark Unplayed passes (lib/windows/mixins/common.py): the only one
        playback_sync.finishWatchChange(recent, False, None, progress.chosen(recent))
        progress.reconcile(version_sources.sources(sibling))
        self.assertEqual(sibling.viewCount.asInt(), 0)
        self.server.query.assert_not_called()

    def test_silo_newer_activity_wins_even_for_resets_and_completions(self):
        from lib import version_progress as progress
        from silonet import detail

        self.server.sourceType = 'silo'
        self.server.pinnedFiles = {}

        def load(pos, watched=False):
            data = dict(
                type='movie',
                content_id='m',
                title='Movie',
                versions=[dict(file_id='1', duration=7200)],
                position_seconds=pos,
                user_state={'played': watched},
                progress_updated_at='2026-12-13T00:00:00Z',
            )
            return video.Movie(detail.detailElement(data), server=self.server)

        with mock.patch.object(progress, 'time', return_value=100):
            progress.record(load(10), 10000)
        for seconds, watched in ((600, False), (0, True), (0, False)):
            movie = load(seconds, watched)
            progress.reconcile(version_sources.sources(movie))
            self.assertEqual((movie.viewOffset.asInt(), movie.viewCount.asInt()), (seconds * 1000, int(watched)))

    def test_rewatch_is_local_to_this_edition_server_and_profile(self):
        from lib import version_progress as progress

        played = self.movie('b')
        progress.record(played, True)
        progress.record(played, 95000)

        def offset(edition=''):
            item = self.movie('a', edition=edition)
            progress.reconcile(version_sources.sources(item))
            return item.viewOffset.asInt()

        self.assertEqual(offset(), 95000)
        self.assertEqual(offset('Extended'), 0)
        self.manager._currentUserID = 'next'
        self.assertEqual(offset(), 0)
        self.server.query.assert_not_called()

    def test_mismatched_runtimes_require_confirmation_without_scaling(self):
        from lib import version_progress as progress

        original = self.movie('a', 900000, 20)
        other = self.movie('b', duration=7700000)
        a, b = version_sources.sources(original)[0], version_sources.sources(other)[0]
        progress.reconcile([a, b])
        self.assertEqual(other.viewOffset.asInt(), 0)
        options = mock.Mock(return_value='original')
        self.assertIs(progress.confirm(b, [a, b], options), a)
        options.return_value = None
        self.assertIsNone(progress.confirm(b, [a, b], options))
        options.return_value = 'resume'
        self.assertIs(progress.confirm(b, [a, b], options), b)
        self.assertEqual(other.viewOffset.asInt(), 900000)
        options.return_value = 'restart'
        progress.confirm(b, [a, b], options)
        self.assertEqual(other.viewOffset.asInt(), 0)

    def test_play_shortcut_prefers_saved_copy_and_keeps_resume_prompt_policy(self):
        from lib.windows import version_menu
        from lib import version_state

        original = self.movie('a', 160000, 120)
        other = self.movie('b')
        version_state.remember(version_sources.sources(other)[0], True)
        with (
            mock.patch.object(version_sources, 'copies', return_value=[other]),
            mock.patch.object(version_menu, 'showOptionsDialog') as dialog,
        ):
            choice = version_menu.direct(original)
            self.assertIs(choice, other)
            self.assertEqual(choice.viewOffset.asInt(), 160000)
            self.assertEqual(choice.mediaChoice.media.id, 'media-b')
            dialog.assert_not_called()
            self.manager._currentServerUUID = 'another'
            self.assertIs(version_menu.direct(self.movie('a')), other)

    def test_silo_last_file_sets_the_timeline_but_not_a_personal_pin(self):
        from lib import version_progress as progress
        from silonet import detail

        self.server.sourceType = 'silo'
        self.server.pinnedFiles = {}
        node = detail.detailElement(
            {
                'type': 'movie',
                'content_id': 'a',
                'title': 'Film',
                'versions': [
                    {'file_id': '1', 'edition_key': 'main', 'duration': 7200},
                    {'file_id': '2', 'edition_key': 'cut', 'duration': 7450},
                ],
                'user_data': {'last_file_id': '2', 'last_edition_key': 'cut'},
            }
        )
        node.set('viewOffset', '500000')
        item = video.Movie(node, server=self.server)
        choices = version_sources.sources(item)
        self.assertEqual(choices[0].media.id, '2')
        progress.reconcile(choices)
        progress.activate(choices[1])
        self.assertEqual(item.viewOffset.asInt(), 0)
        progress.activate(choices[0])
        self.assertEqual(item.viewOffset.asInt(), 500000)
        self.assertEqual(self.server.pinnedFiles, {})

    def test_silo_last_file_can_be_a_later_part_of_another_cut(self):
        from lib import version_progress as progress
        from silonet import detail

        self.server.sourceType = 'silo'
        self.server.pinnedFiles = {}
        files = [{'file_id': str(i), 'duration': 1800} for i in range(1, 4)]

        def variant(key, versions):
            return {
                'edition_key': key,
                'parts': [{'part_index': i, 'versions': [f]} for i, f in enumerate(versions, 1)],
            }

        node = detail.detailElement(
            {
                'type': 'movie',
                'content_id': 'a',
                'title': 'Film',
                'versions': files,
                'playback_variants': [variant('main', files[:1]), variant('cut', files[1:])],
                'user_data': {'last_file_id': '3'},
            }
        )
        node.set('viewOffset', '1900000')
        choices = version_sources.sources(video.Movie(node, server=self.server))
        progress.reconcile(choices)
        cut = next(s for s in choices if s.parts == ('2', '3'))
        self.assertEqual(progress.timeline(cut)['offset'], 1900000)

    def test_manual_reset_on_a_detail_screen_cannot_restore_the_old_prompt(self):
        from lib import version_progress as progress

        old = self.movie('a', 96000, 200)
        choices = version_sources.sources(old)
        progress.reconcile(choices)
        playback_sync.finishWatchChange(old, False, None, progress.chosen(old))
        progress.confirm(choices[0], choices, mock.Mock())
        self.assertEqual(old.viewOffset.asInt(), 0)

    def test_mark_unplayed_with_no_file_chosen_cannot_restore_the_old_prompt(self):
        from lib import version_progress as progress

        item = self.two_runtimes(editions=('Theatrical', 'Extended'), offset=96000, when=200)
        choices = version_sources.sources(item)
        progress.reconcile(choices)
        playback_sync.finishWatchChange(item, False, None, progress.chosen(item))
        dialog = mock.Mock()
        progress.confirm(choices[1], choices, dialog)
        self.assertEqual(item.viewOffset.asInt(), 0)
        dialog.assert_not_called()

    def test_an_old_profile_cannot_record_activity_for_the_new_profile(self):
        from lib import version_progress as progress
        from plexnet import versions

        played = self.movie()
        played.versionScope = versions.scope(played)
        self.manager._currentUserID = 'next'
        progress.record(played, 96000)
        self.assertFalse(progress.local(played, ''))


    def silo_cuts(self, last_file, second='cut'):
        """One Silo film with two files of different lengths, the second one's edition second; the server's cursor
        (500000) is on last_file."""
        from silonet import detail

        self.server.sourceType = 'silo'
        self.server.pinnedFiles = {}
        node = detail.detailElement(
            {
                'type': 'movie',
                'content_id': 'a',
                'title': 'Film',
                'versions': [
                    {'file_id': '1', 'edition_key': 'main', 'duration': 7200},
                    {'file_id': '2', 'edition_key': second, 'duration': 7450},
                ],
                'user_data': {'last_file_id': last_file},
            }
        )
        node.set('viewOffset', '500000')
        item = video.Movie(node, server=self.server)
        choices = version_sources.sources(item)
        return item, {source.media.id: source for source in choices}, choices

    def test_a_second_reconcile_keeps_the_servers_cursor_on_its_own_cut(self):
        from lib import version_progress as progress

        item, files, choices = self.silo_cuts('1')
        progress.reconcile(choices)
        progress.activate(files['2'])
        self.assertEqual(item.viewOffset.asInt(), 0)
        # a later lookup reconciles again: the cut's 0 isn't the server's cursor
        progress.reconcile(choices)
        progress.activate(files['1'])
        self.assertEqual(item.viewOffset.asInt(), 500000)

    def test_a_cursor_playback_sets_is_the_servers_again(self):
        from lib import version_progress as progress

        item, files, choices = self.silo_cuts('1')
        progress.reconcile(choices)
        progress.activate(files['2'])
        item.set('viewOffset', 700000)
        progress.reconcile(choices)
        progress.activate(files['1'])
        self.assertEqual(item.viewOffset.asInt(), 700000)

    def test_another_file_drops_an_earlier_runtime_answer(self):
        from lib import version_progress as progress

        item, files, choices = self.silo_cuts('1', second='main')
        progress.reconcile(choices)
        self.assertIs(progress.confirm(files['2'], choices, mock.Mock(return_value='restart')), files['2'])
        self.assertIs(item.versionConfirmed, False)
        # the main cut's own cursor: Play asks whether to resume it again
        self.assertIs(progress.confirm(files['1'], choices, mock.Mock()), files['1'])
        self.assertEqual(item.viewOffset.asInt(), 500000)
        self.assertNotIn('versionConfirmed', vars(item))

    def test_a_replacement_for_a_missing_saved_copy_is_ready_to_play(self):
        from lib.windows import version_menu
        from lib import version_state
        from plexnet import versions

        original = self.movie('a')
        gone = self.movie('b')
        version_state.remember(version_sources.sources(gone)[0], True)
        with (
            mock.patch.object(version_sources, 'copies', return_value=[]),
            mock.patch.object(version_menu, 'showOptionsDialog', return_value=0),
        ):
            choice = version_menu.direct(original)
        self.assertIs(choice, original)
        # version_tv.prepare() plays it without resolving (and asking) again
        self.assertEqual(vars(choice).get('versionPrepared'), versions.scope(choice))


    def test_an_offline_file_plays_the_saved_copy_from_another_library(self):
        from lib.windows import version_menu
        from lib import version_state

        offline = self.movie('a')
        offline.media[0].parts[0].set('accessible', '0')
        other = self.movie('b')
        version_state.remember(version_sources.sources(other)[0], True)
        with (
            mock.patch.object(version_sources, 'copies', return_value=[other]),
            mock.patch.object(version_menu, 'showOptionsDialog') as dialog,
        ):
            self.assertIs(version_menu.direct(offline), other)
        dialog.assert_not_called()

    def test_mark_played_records_the_chosen_cut_when_its_file_goes_offline(self):
        from types import SimpleNamespace
        from lib import version_progress as progress
        from lib.windows.mixins import common
        from plexnet import versions

        item, files, _ = self.silo_cuts('1')
        versions.select(item, files['2'].media)  # the viewer's cut

        def reload(**kwargs):
            # its file is offline now: the reload can't resolve the choice, and the item has no chosen file
            files['2'].media.parts[0].set('accessible', '0')
            item.mediaChoice = None

        with (
            mock.patch.object(item, 'markWatched', side_effect=reload),
            mock.patch.object(playback_sync, 'accountScope', return_value='account'),
        ):
            common.CommonMixin.toggleWatched(SimpleNamespace(), item, state=True)
        self.assertEqual(progress.local(item, files['2'].edition_id)['count'], 1)
        self.assertEqual(progress.local(item, files['1'].edition_id), {})

    def test_a_copy_with_fewer_ids_shares_the_pick_and_the_history(self):
        from lib import version_progress as progress, version_state

        def copy(key, **ids):
            node = film(key, guid='local://' + key)  # no agent: the external IDs identify the title
            node.attrib.update(duration='7200000', **{'external_' + k: v for k, v in ids.items()})
            return video.Movie(node, server=self.server)

        full, sparse = copy('a', imdb='tt1', tmdb='5'), copy('b', tmdb='5')
        version_state.remember(version_sources.sources(full)[0], True)
        progress.record(full, 90000)
        self.assertEqual(version_state.saved(sparse, '').get('item'), 'a')
        self.assertEqual(progress.local(sparse, '').get('offset'), 90000)
        # and back: the full copy finds what the sparse one saved
        version_state.remember(version_sources.sources(sparse)[0], True)
        self.assertEqual(version_state.saved(full, '').get('item'), 'b')

    def test_a_title_under_several_ids_counts_once_toward_the_history_limit(self):
        from lib import version_progress as progress, version_state

        def copy(key):
            node = film(key, guid='local://' + key)
            node.attrib.update(duration='7200000', external_imdb='tt' + key, external_tmdb=key)
            return video.Movie(node, server=self.server)

        first, second = copy('1'), copy('2')
        # each play keeps a progress record and a played record: two titles fill four
        with mock.patch.object(version_state, 'MAX_RECORDS', 4):
            progress.record(first, 60000)
            progress.record(second, 90000)
            self.assertEqual(progress.local(first, '').get('offset'), 60000)

    def test_a_pick_is_saved_whole_or_not_at_all(self):
        import os
        from lib import version_state

        first, second = self.movie('a'), self.movie('b')
        version_state.remember(version_sources.sources(second)[0], True)
        replace = os.replace
        writes = []

        def full_disk_after_one_write(src, dst):
            writes.append(dst)
            if len(writes) > 1:
                raise OSError('No space left on device')
            replace(src, dst)

        with mock.patch.object(version_state.os, 'replace', side_effect=full_disk_after_one_write):
            version_state.remember(version_sources.sources(first)[0], True)
        self.assertEqual(version_state.saved(first, '').get('item'), 'a')
        self.assertEqual(version_state.get(first, 'edition', version_state.title(first)).get('item'), 'a')

    def resumed_copy(self, answer):
        """A copy whose runtime differs from the file with the history: the answer to the runtime question."""
        from lib import version_progress as progress

        original = self.movie('a', 900000, 20)
        other = self.movie('b', duration=7700000)
        a, b = version_sources.sources(original)[0], version_sources.sources(other)[0]
        progress.reconcile([a, b])
        return progress.confirm(b, [a, b], mock.Mock(return_value=answer)).item

    def play_queue(self, item, server_offset):
        from types import SimpleNamespace
        from lib import player, version_tv

        def reload(**kwargs):
            item.set('viewOffset', server_offset)  # the provider's cursor for this item's own file

        item.softReload = reload
        p = player.PlexPlayer.__new__(player.PlexPlayer)
        p.bgmPlaying = False
        p.sessionID = 'session'
        p.open = mock.Mock()
        p._playVideo = mock.Mock()
        queue = SimpleNamespace(isRemote=False, versionQueue=True)
        with mock.patch.object(version_tv, 'prepare', return_value=item), mock.patch.object(player, 'SeekPlayerHandler'):
            # a generated episode queue starts without resuming (resume=False) unless the version step confirmed it
            p.playVideoPlaylist(queue, resume=False)
        return p._playVideo.call_args.args[0]

    def test_a_queue_resumes_where_the_runtime_answer_said(self):
        self.assertEqual(self.play_queue(self.resumed_copy('resume'), 300000), 900000)

    def test_a_queue_resumes_the_original_file_picked_instead(self):
        original = self.resumed_copy('original')
        self.assertEqual(original.ratingKey, 'a')
        self.assertEqual(self.play_queue(original, 900000), 900000)

    def test_failed_write_or_rename_preserves_last_saved_history(self):
        from pathlib import Path
        from lib import version_state as state

        item = self.movie()
        state.put(item, 'label', '1', {'name': 'Original'})
        path = Path(ENV.addon_data_dir) / 'version_state.json'
        previous = path.read_bytes()
        write = state.xbmcvfs.File.write

        def short_write(handle, payload):
            return write(handle, payload[:10])

        for failure in (
            mock.patch.object(state.xbmcvfs.File, 'write', short_write),
            mock.patch.object(state.xbmcvfs.File, 'write', return_value=False),
            mock.patch.object(state.os, 'replace', side_effect=OSError),
        ):
            with failure:
                state.put(item, 'label', '1', {'name': 'Edited'})
            self.assertEqual(path.read_bytes(), previous)
            state._CACHE_KEY = None
            self.assertEqual(state.get(item, 'label', '1'), {'name': 'Original'})

    def test_unchanged_records_leave_the_file_alone(self):
        from lib import version_state as state

        item = self.movie()
        state.put(item, 'label', '1', {'name': 'Original'})
        state.remember(version_sources.sources(item)[0], False)
        # the same automatic choice again, and a cleared record that was never saved
        with mock.patch.object(state.xbmcvfs, 'File', side_effect=AssertionError('rewrote the file')):
            state.remember(version_sources.sources(item)[0], False)
            state.put(item, 'label', '2', {})
        self.assertEqual(state.get(item, 'label', '1'), {'name': 'Original'})

    def test_progress_eviction_keeps_manual_choices_and_other_viewers(self):
        from lib import version_state as state

        item = self.movie()
        with mock.patch.object(state, 'MAX_RECORDS', 2):
            state.remember(version_sources.sources(item)[0], True)
            state.put(item, 'progress', 'movie', {'offset': 42})
            self.manager._currentUserID = 'other'
            for i in range(4):
                state.put(item, 'progress', str(i), {'offset': i})
            self.manager._currentUserID = 'viewer'
            self.assertEqual(state.get(item, 'progress', 'movie'), {'offset': 42})
            for i in range(4):
                state.put(item, 'progress', str(i), {'offset': i})
            self.assertEqual(state.saved(item, '')['media'], 'media-a')

    def test_state_uses_bounded_profile_file_and_works_on_secondary_server(self):
        import os
        from lib import util, version_progress as progress, version_state as state
        from plexnet import versions

        played = self.movie()
        progress.record(played, 45000)
        self.assertFalse([k for k in ENV.settings if k.startswith('version.')])
        store_path = os.path.join(util.translatePath(util.ADDON.getAddonInfo('profile')), 'version_state.json')
        self.assertTrue(os.path.isfile(store_path))

        # Bounded LRU eviction keeps the store capped at MAX_RECORDS.
        with mock.patch.object(state, 'MAX_RECORDS', 3):
            for idx in range(5):
                state.put(played, 'evict', str(idx), {'n': idx})
            self.assertEqual(state.get(played, 'evict', '0'), {})
            self.assertEqual(state.get(played, 'evict', '1'), {})
            self.assertEqual(state.get(played, 'evict', '4'), {'n': 4})

        # Multi-server: secondary server stores version state/progress and falls back to manualVersion.
        other_server = mock.Mock(uuid='secondary', sourceType='plex')
        other = video.Movie(film('99'), server=other_server)
        progress.record(other, 12000)
        self.assertEqual(progress.local(other, '')['offset'], 12000)
        self.assertTrue(versions.remember(other, other.media[0]))
        self.assertIsNotNone(other.manualVersion)

    def two_files(self, offset, when, second_duration=7700000, last_file=None):
        """One movie with two files of the same edition and different runtimes; the provider's cursor on the item."""
        node = film('a')
        node.attrib.update(duration='7200000', viewOffset=str(offset), lastViewedAt=str(when))
        node.find('Media').set('duration', '7200000')
        extra = ET.SubElement(node, 'Media', id='media-b', duration=str(second_duration))
        ET.SubElement(extra, 'Part', id='file-b')
        if last_file:
            node.set('lastFileID', last_file)
        item = video.Movie(node, server=self.server)
        choices = version_sources.sources(item)
        return item, {source.media.id: source for source in choices}, choices

    def test_an_unattributed_cursor_belongs_to_the_file_played_here_not_the_first_listed(self):
        from lib import version_progress as progress

        item, files, choices = self.two_files(500000, 200)
        with mock.patch.object(progress, 'time', return_value=100):
            progress.record(item, 900000, files['media-b'])
        dialog = mock.Mock(return_value='restart')
        progress.reconcile(choices)
        self.assertIs(progress.confirm(files['media-b'], choices, dialog), files['media-b'])
        self.assertEqual(item.viewOffset.asInt(), 500000)
        dialog.assert_not_called()

    def test_a_cursor_for_a_removed_file_is_not_given_to_another_edition(self):
        from lib import version_progress as progress

        item, files, choices = self.silo_cuts('9')
        progress.reconcile(choices)
        for source in choices:
            dialog = mock.Mock()
            progress.confirm(source, choices, dialog)
            self.assertEqual(item.viewOffset.asInt(), 0)
            dialog.assert_not_called()

    def copies(self):
        def copy(key, **ids):
            node = film(key, guid='local://' + key)  # no agent: the external IDs identify the title
            node.attrib.update(duration='7200000', **{'external_' + k: v for k, v in ids.items()})
            return video.Movie(node, server=self.server)

        return copy

    def test_switching_to_automatic_through_a_copy_with_fewer_ids_clears_the_pick_everywhere(self):
        from lib import version_state

        copy = self.copies()
        full, sparse = copy('a', imdb='tt1', tmdb='5'), copy('b', tmdb='5')
        version_state.remember(version_sources.sources(full)[0], True)
        version_state.remember(version_sources.sources(sparse)[0], False)
        self.assertEqual(version_state.saved(full, ''), {})
        self.assertEqual(version_state.get(full, 'edition', version_state.title(full)).get('manual'), False)

    def test_clearing_a_pick_leaves_a_title_with_conflicting_ids_alone(self):
        from lib import version_state

        copy = self.copies()
        first, other = copy('a', imdb='tt1', tmdb='5'), copy('c', imdb='tt2', tmdb='5')
        version_state.remember(version_sources.sources(other)[0], True)
        version_state.remember(version_sources.sources(first)[0], True)
        version_state.remember(version_sources.sources(first)[0], False)
        self.assertEqual(version_state.saved(other, '').get('item'), 'c')

    def test_a_newer_alias_of_a_conflicting_title_cannot_hide_this_titles_pick_or_progress(self):
        from lib import version_progress as progress, version_state

        copy = self.copies()
        first, other = copy('a', imdb='tt1', tmdb='5'), copy('c', imdb='tt2', tmdb='5')
        version_state.remember(version_sources.sources(first)[0], True)
        progress.record(first, 90000)
        version_state.remember(version_sources.sources(other)[0], True)
        progress.record(other, 30000)
        self.assertEqual(version_state.saved(first, '').get('item'), 'a')
        self.assertEqual(progress.local(first, '').get('offset'), 90000)
        self.assertEqual(progress.local(other, '').get('offset'), 30000)

    def test_an_unreadable_history_file_is_not_overwritten_by_the_next_write(self):
        from lib import version_progress as progress, version_state

        copy = self.copies()
        first, second = copy('a', imdb='tt1'), copy('b', imdb='tt2')
        progress.record(first, 90000)
        version_state._CACHE = None  # a fresh process: the file is read again
        with mock.patch.object(version_state.xbmcvfs, 'File', side_effect=OSError('busy')):
            progress.record(second, 30000)
        # the read works again
        self.assertEqual(progress.local(first, '').get('offset'), 90000)
        progress.record(second, 30000)
        self.assertEqual(progress.local(first, '').get('offset'), 90000)
        self.assertEqual(progress.local(second, '').get('offset'), 30000)

    def labelled(self, key, edition, offset=0, when=0):
        """A film whose file, not the item, carries the edition label (as Jellyfin's file names do)."""
        node = film(key)
        node.attrib.update(duration='7200000', viewOffset=str(offset), lastViewedAt=str(when))
        node.find('Media').set('editionTitle', edition)
        return video.Movie(node, server=self.server)

    def test_a_card_reads_the_progress_recorded_under_its_files_edition(self):
        from lib import version_progress as progress

        progress.record(self.labelled('a', 'Extended'), 90000)
        card = self.labelled('a', 'Extended')
        progress.cards([card])
        self.assertEqual(card.viewOffset.asInt(), 90000)

    def show_episode(self, show_key):
        """Episode 1x2 of a show listed once per edition (Plex TV editions): one agent GUID, a ratingKey each."""
        node = ET.Element(
            'Video', type='episode', ratingKey='ep-' + show_key, key='/library/metadata/ep-' + show_key,
            guid='plex://episode/e', title='Episode', grandparentGuid='plex://show/s',
            grandparentRatingKey=show_key, parentRatingKey='season-' + show_key, parentIndex='1', index='2',
            duration='2400000', librarySectionID='1',
        )
        media = ET.SubElement(node, 'Media', id='media-' + show_key)
        ET.SubElement(media, 'Part', id='file-' + show_key)
        return video.Episode(node, server=self.server)

    def test_a_continue_watching_card_reads_the_progress_of_its_shows_edition(self):
        # tvstate-m18: playback files the progress under the show's edition and episode order, which only the
        # opened show carries; a Home card of the same episode has neither
        from lib import version_progress as progress

        show = ET.Element('Directory', type='show', ratingKey='dvd', guid='plex://show/s', editionTitle='DVD',
                          episodeOrdering='dvd')
        played = self.show_episode('dvd')
        version_sources.bind_series(played, video.Show(show, server=self.server))
        progress.record(played, 90000)
        card, other_edition = self.show_episode('dvd'), self.show_episode('remaster')
        progress.cards([card])
        progress.cards([other_edition])
        self.assertEqual(card.viewOffset.asInt(), 90000)
        self.assertEqual(other_edition.viewOffset.asInt(), 0)

    def test_a_season_or_show_marked_unplayed_supersedes_its_episodes_older_history(self):
        # tvstate-m13: the episodes' stored completions must not restore them as watched
        from lib import version_progress as progress

        for kind, key in (('season', 'season-s'), ('show', 's')):
            with self.subTest(kind=kind):
                episode = self.show_episode('s')
                progress.record(episode, True)
                parent = ET.Element('Directory', type=kind, ratingKey=key, key='/library/metadata/' + key)
                progress.mark(video.Season(parent, server=self.server) if kind == 'season'
                              else video.Show(parent, server=self.server))
                self.assertEqual(progress.local(episode, ''), {})
                progress.record(episode, 60000)  # played again after the mark
                self.assertEqual(progress.local(episode, '').get('offset'), 60000)

    def two_runtimes(self, editions=('', ''), offset=0, when=0):
        """A film with two files of different runtimes (7200 and 8000 s); the catalog lists the first's."""
        node = film('a')
        node.attrib.update(duration='7200000', viewOffset=str(offset), lastViewedAt=str(when))
        node.find('Media').attrib.update(duration='7200000', editionTitle=editions[0])
        extra = ET.SubElement(node, 'Media', id='media-b', duration='8000000', editionTitle=editions[1])
        ET.SubElement(extra, 'Part', id='file-b')
        return video.Movie(node, server=self.server)

    def test_a_cursor_no_file_was_named_for_belongs_to_no_file_in_particular(self):
        # tvstate-M03: with no file named and none played here, list order mustn't make the first file its owner
        from lib import version_progress as progress

        item = self.two_runtimes(offset=900000, when=20)
        first, second = version_sources.sources(item)
        progress.reconcile([first, second])
        dialog = mock.Mock(return_value='restart')
        progress.confirm(second, [first, second], dialog)
        self.assertNotIn('original', [row for row, label in dialog.call_args[0][1]])

    def test_mark_played_with_no_file_chosen_writes_no_cuts_history(self):
        # settings-m14: neither cut of a two-cut film is the one marked, and both cuts' earlier history gives way
        from lib import version_progress as progress

        item = self.two_runtimes(editions=('Theatrical', 'Extended'))
        theatrical, extended = version_sources.sources(item)
        progress.record(item, 300000, extended)
        playback_sync.finishWatchChange(item, True, None, progress.chosen(item))
        self.assertEqual(progress.local(item, 'Theatrical'), {})
        self.assertEqual(progress.local(item, 'Extended'), {})

    def test_mark_played_on_the_chosen_file_writes_its_cuts_history(self):
        from lib import version_progress as progress

        item = self.two_runtimes(editions=('Theatrical', 'Extended'))
        theatrical, extended = version_sources.sources(item)
        progress.record(item, 300000, theatrical)
        item.mediaChoice = mock.Mock(media=extended.media)
        playback_sync.finishWatchChange(item, True, None, progress.chosen(item))
        self.assertEqual(progress.local(item, 'Extended').get('count'), 1)
        self.assertEqual(progress.local(item, 'Theatrical').get('offset'), 300000)

    def test_cards_of_differently_labelled_files_do_not_share_progress(self):
        from lib import version_progress as progress

        directors, theatrical = self.labelled('a', 'Director', 500000, 300), self.labelled('b', 'Theatrical')
        progress.cards([directors, theatrical])
        self.assertEqual(theatrical.viewOffset.asInt(), 0)
        self.assertEqual(directors.viewOffset.asInt(), 500000)

    def test_a_withheld_offset_still_updates_the_watched_state_from_the_newest_history(self):
        from lib import version_progress as progress

        original = self.movie('a', 900000, 20)
        other = self.movie('b', 0, 10, duration=7700000)
        other.set('viewCount', 1)
        a, b = version_sources.sources(original)[0], version_sources.sources(other)[0]
        progress.reconcile([a, b])
        # the runtime differs by over a minute: the offset waits for the question, the watched state doesn't
        self.assertEqual(other.viewOffset.asInt(), 0)
        self.assertEqual(other.viewCount.asInt(), 0)
        self.assertEqual(other.lastViewedAt.asInt(), 20)

    def test_a_split_presentation_keeps_the_catalog_runtime_after_another_presentation_is_shown(self):
        from lib import version_progress as progress
        from silonet import detail

        self.server.sourceType = 'silo'
        self.server.pinnedFiles = {}
        split = {'part_index': 1, 'versions': [{'file_id': 'a', 'duration': 1800}]}
        last = {'part_index': 2, 'versions': [{'file_id': 'b'}]}  # its length is unknown
        whole = {'part_index': 1, 'versions': [{'file_id': 'c', 'duration': 3650}]}
        node = detail.detailElement(
            {
                'type': 'movie',
                'content_id': 'm',
                'title': 'Film',
                'duration_seconds': 3700,
                'playback_variants': [
                    {'edition_key': 'split', 'parts': [split, last]},
                    {'edition_key': 'whole', 'parts': [whole]},
                ],
            }
        )
        item = video.Movie(node, server=self.server)
        choices = version_sources.sources(item)
        progress.reconcile(choices)
        item.set('duration', 3650000)  # the picker shows the other presentation (version_menu.refresh())
        self.assertEqual(progress.duration(choices[0]), 3700000)

    def test_a_replaced_part_under_the_same_media_id_is_not_the_same_file(self):
        from lib import version_progress as progress

        played = self.movie('a')
        progress.record(played, 900000)
        node = film('a')
        node.attrib.update(duration='8000000')
        node.find('Media/Part').set('id', 'file-replaced')
        replaced = video.Movie(node, server=self.server)
        choices = version_sources.sources(replaced)
        progress.reconcile(choices)
        dialog = mock.Mock(return_value='restart')
        progress.confirm(choices[0], choices, dialog)
        dialog.assert_called_once()
