"""Rendered actions, picker navigation and persisted choices."""

import tempfile
from pathlib import Path
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib.templating.context import TEMPLATE_CONTEXTS
from lib.windows import version_menu, kodigui
from .base import KodiTestCase, ensure_plex_interface, make_engine
from .test_version_sources import film, response


class PickerTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.server = mock.Mock(sourceType='plex', uuid='server')

    def test_upgrade_replaces_cached_windows_without_versions(self):
        for version in (184, 185):
            with self.subTest(version=version):
                self.check_cached_windows(version)

    def check_cached_windows(self, version):
        from lib.templating import render

        theme = 'modern-2027'
        settings = {
            'theme_version': version,
            'last_resolution': 'x'.join(map(str, render.DISPLAY_RESOLUTION)),
            'panel_dither': 'test-mode',
            'last_template_theme': theme,
        }
        with tempfile.TemporaryDirectory() as directory:
            engine = make_engine(directory)
            for name in engine.templates_for(theme):
                engine.write(name, '<window />')
            with (
                mock.patch.object(render, 'engine', engine),
                mock.patch.object(render, 'getSetting', side_effect=settings.get),
                mock.patch.object(render.panel_texture, 'mode', return_value='test-mode'),
                mock.patch.object(render, 'ProgressDialog'),
            ):
                render.render_templates(theme=theme)
            for page in ('pre_play', 'episodes', 'seasons'):
                window = ET.parse(Path(directory) / ('script-plex-' + page + '.xml'))
                self.assertIsNotNone(window.find(".//control[@id='326']"), page)

    def test_all_themes_offer_versions_beside_play(self):
        for theme in TEMPLATE_CONTEXTS['themes']:
            with self.subTest(theme=theme), tempfile.TemporaryDirectory() as directory:
                engine = make_engine(directory)
                engine.apply(theme, lambda *args: None)
                for page in ('pre_play', 'episodes', 'seasons'):
                    root = ET.parse(Path(directory) / ('script-plex-' + page + '.xml'))
                    buttons = [c for c in root.iter('control') if c.get('type') == 'button']
                    version = next(
                        (
                            c
                            for c in buttons
                            if c.get('id') in ('326', '1307', '307')
                            and ('media.multiple' in str(c.findtext('visible')) or c.get('id') in ('326', '1307'))
                        ),
                        None,
                    )
                    self.assertIsNotNone(version, page)
                    index = buttons.index(version)
                    neighbours = {b.get('id') for b in buttons[max(index - 2, 0) : index + 3] if b is not version}
                    self.assertTrue(neighbours & {'302', '301', '1301', '1306', '307'}, page)

    def movie(self):
        node = film('1', edition='Original')
        node.attrib.update(duration='7200000', viewOffset='1200000', librarySectionTitle='Movies')
        node.find('Media').attrib.update(videoResolution='1080', videoCodec='hevc', bitrate='3000')
        node.find('Media/Part').attrib.update(file='/private/path/Movie.mkv', size='123456789')
        first = video.Movie(node, server=self.server)
        self.server.query.side_effect = [response(film('2')), response(film('2', edition='Extended'))]
        window = mock.Mock(
            video=first, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        version_menu.load(window)
        window.postpone_simple.call_args.args[0]()
        return window

    def test_details_and_back_keep_original_and_hide_paths(self):
        window = self.movie()
        first = window.video
        first.setMediaChoice(first.media[0])

        def browse(title, options, **kwargs):
            # Case 3: 2+ named editions -> Level 1 ('Editions') with active indicator + '>' chevron
            self.assertEqual(title, 'Editions')
            self.assertIn('Original', str(options))
            self.assertIn('Extended', str(options))
            self.assertIn('20m', str(options))
            self.assertNotIn('Unlabelled', str(options))
            orig_row = next(row for row in options if row[0] == ('edition', 'Original'))
            self.assertTrue(orig_row[2])
            self.assertEqual(orig_row[3].get('more'), '1')
            # Drill into Level 2 ('Original')
            lvl2_opts, _, lvl2_title = kwargs['on_choice'](('edition', 'Original'))
            self.assertEqual(lvl2_title, 'Original')
            self.assertTrue(next(row[2] for row in lvl2_opts if row[0] == 0))
            # Toggle File details On -> side-card properties carry filename/tech, never directory path
            expanded, toggle_idx = kwargs['on_choice']('details')
            self.assertEqual(expanded[toggle_idx][0], 'details')
            self.assertEqual(expanded[toggle_idx][3].get('checked'), '1')
            file_row = next(row for row in expanded if row[0] == 0)
            for value in ('Movie.mkv', 'hevc', 'Mbps', 'MB'):
                self.assertIn(value, str(file_row[3]))
            self.assertNotIn('/private', str(expanded))
            # Back returns to Level 1 focusing the edition we came from
            back_opts, back_idx, back_title = kwargs['on_back']()
            self.assertEqual(back_title, 'Editions')
            self.assertEqual(back_opts[back_idx][0], ('edition', 'Original'))
            self.assertIsNone(kwargs['on_back']())

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=browse):
            version_menu.choose(window)
        self.assertIs(window.video, first)
        window.setInfo.assert_not_called()

    def test_a_pick_and_a_finishing_lookup_never_interleave(self):
        import threading

        window = self.movie()
        guard, order, others = window._writeGuard, [], []

        def finish():
            # what the lookup's finish() does: commit under the screen's write lock
            with guard.lock:
                order.append('lookup')

        def remember(item, media):
            other = threading.Thread(target=finish)
            other.start()
            other.join(0.2)
            others.append(other)
            order.append('pick')

        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1), \
                mock.patch.object(version_menu.versions, 'remember', side_effect=remember):
            version_menu.choose(window)
        others[0].join(2)
        self.assertEqual(order, ['pick', 'lookup'])

    def episode(self, key, library, resolution, season='1'):
        node = film(key, 'plex://episode/' + str(key)[-1])
        node.attrib.update(
            type='episode',
            grandparentGuid='plex://show/a',
            grandparentRatingKey=library,
            parentIndex=season,
            index=str(key)[-1],
            librarySectionID=library,
        )
        node[0].set('videoResolution', resolution)
        return video.Episode(node, server=self.server)

    def test_season_uses_new_ids_and_ignores_disabled_attributes_and_other_profiles(self):
        from lib import version_tv, version_sources, version_ranking

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='a')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            version_tv.prefer(version_sources.sources(self.episode('11', 'a', '1080'))[0])
            first = self.episode('22', 'b', '4k')
            other = self.episode('12', 'a', '1080')
            with mock.patch.object(version_sources, 'copies', return_value=[other]):
                self.assertIs(version_tv.resolve(first), other)
                version_ranking.save(self.server, {'disabled': ['resolution', 'library']})
                self.assertIs(version_tv.resolve(first), first)
                self.assertEqual(version_tv.preferences(self.episode('13', 'a', '1080', '0')), [])
                manager._currentUserID = 'b'
                self.assertEqual(version_tv.preferences(first), [])

    def test_coverage_counts_episodes_once_and_selection_keeps_queue_position(self):
        from lib import version_tv

        first = self.episode('11', 'a', '1080')
        second = self.episode('12', 'a', '4k')
        selected = self.episode('22', 'b', '1080')
        self.assertEqual(version_tv.coverage([first, second], '4k'), '4K available for 1 of 2 episodes')
        items = version_tv.replace([first, second], selected)
        self.assertEqual([i.ratingKey for i in items], ['11', '22'])
        selected.set('grandparentGuid', 'plex://show/unrelated')
        self.assertEqual(version_tv.replace([first, second], selected), [selected])

    def test_play_without_a_saved_movie_can_start_during_discovery(self):
        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        window = mock.Mock(
            video=video.Movie(film('1'), server=self.server),
            tasks=[],
            _writeGuard=kodigui.WriteGuard(),
            playBtnClicked=False,
            fromPlayback=False,
        )
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            version_menu.load(window)
            self.assertTrue(version_menu.ready(window))
            manager._currentUserID = 'another viewer'
            self.assertFalse(version_menu.ready(window))

    def test_play_waits_for_the_saved_copy_then_uses_it(self):
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        first, other = [video.Movie(film(key), server=self.server) for key in ('1', '2')]
        window = mock.Mock(
            video=first, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[other]),
        ):
            version_state.remember(version_sources.sources(other)[0], True)
            version_menu.load(window)
            self.assertFalse(version_menu.ready(window))
            window.postpone_simple.call_args.args[0]()
            self.assertTrue(version_menu.ready(window))
            self.assertEqual(window.video.ratingKey, '2')

    def test_a_pick_before_the_lookup_finishes_uses_the_files_own_history(self):
        from lib import version_sources, version_state
        from silonet import detail

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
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
                'user_data': {'last_file_id': '1'},
            }
        )
        node.set('viewOffset', '500000')
        item = video.Movie(node, server=self.server)
        window = mock.Mock(
            video=item, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[]),
        ):
            version_state.remember(version_sources.sources(item)[0], True)
            version_menu.load(window)
            self.assertTrue(window.versionPending)
            cut = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=cut):
                version_menu.choose(window)
        # the server's 500000 is the main cut's place, not the other cut's
        self.assertEqual(window.video.mediaChoice.media.id, '2')
        self.assertEqual(item.viewOffset.asInt(), 0)

    def test_retry_does_not_authorize_play_while_lookup_is_pending(self):
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', side_effect=TimeoutError),
        ):
            other = video.Movie(film('2'), server=self.server)
            version_state.remember(version_sources.sources(other)[0], True)
            window = mock.Mock(
                video=video.Movie(film('1'), server=self.server),
                tasks=[],
                _writeGuard=kodigui.WriteGuard(),
                playBtnClicked=False,
                fromPlayback=False,
            )
            version_menu.load(window)
            window.postpone_simple.call_args.args[0]()
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value='retry'):
                self.assertFalse(version_menu.ready(window))
                self.assertFalse(version_menu.ready(window))

    def test_cross_library_pick_replaces_verified_original_in_fresh_queue(self):
        from lib import version_tv

        first, second = [self.episode(key, 'a', '1080') for key in ('11', '12')]
        other = self.episode('21', 'b', '4k')
        other.set('grandparentGuid', 'plex://show/b')
        original = self.episode('11', 'a', '1080')
        for items in ([first, second], [second, first]):
            queue = version_tv.replace(items, other, original)
            self.assertEqual(queue[items.index(first)], other)
            self.assertIn(second, queue)

    def test_reopen_other_library_manual_choice_and_missing_file(self):
        from lib import version_ranking, version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')

        def opened():
            window = mock.Mock(
                video=video.Movie(film('1'), server=self.server),
                _writeGuard=kodigui.WriteGuard(),
                tasks=[],
                playBtnClicked=False,
                fromPlayback=False,
            )
            version_menu.load(window)
            if window.postpone_simple.called:
                window.postpone_simple.call_args.args[0]()
            return window

        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(
                version_sources, 'copies', side_effect=lambda *_: [video.Movie(film('2'), server=self.server)]
            ) as copies,
        ):
            window = opened()
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1):
                version_menu.choose(window)
            version_ranking.save(self.server, {'disabled': ['audio']})
            self.assertEqual(opened().video.ratingKey, '2')
            version_ranking.save(self.server, {'ungrouped': ['movie']})
            self.assertEqual(opened().video.ratingKey, '1')
            version_ranking.save(self.server, {})
            self.assertEqual(opened().video.ratingKey, '2')
            copies.side_effect = lambda *_: []
            missing = opened()
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=None) as dialog:
                self.assertFalse(version_menu.ready(missing))
                self.assertIn('unavailable', dialog.call_args.args[0])
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value='auto'):
                self.assertTrue(version_menu.ready(missing))
            self.assertTrue(version_menu.ready(opened()))

    def test_refused_version_is_reported_once(self):
        from plexnet.serverdecision import DecisionFailure
        from lib.windows import videoplayer

        playing = mock.Mock()
        playing.isPlayingVideo.return_value = playing.isPlayingAudio.return_value = False
        # the player reports the refusals it meets building playback; the window adds none of its own
        playing.playVideoPlaylist.side_effect = DecisionFailure('version', 'gone')
        win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
        win.playQueue = mock.Mock(versionQueue=True)
        win.video, win.resume, win.sessionID, win.handleBGM = None, False, 'session', False
        win.hidePostPlay = win.setBackground = win.doClose = mock.Mock()
        with (
            mock.patch.object(videoplayer.player, 'PLAYER', playing),
            mock.patch.object(videoplayer.util, 'showNotification') as notify,
        ):
            win.play()
        notify.assert_not_called()

    def test_show_screen_lists_episodes_only_beside_another_library(self):
        import threading
        from lib.windows import version_show

        show, copy = mock.Mock(TYPE='show'), mock.Mock(TYPE='show')
        # grouping off; grouping on with no other library; grouping on with a copy elsewhere
        for enabled, copies, listed in ((False, [copy], []), (True, [], []), (True, [copy], [show, copy])):
            with self.subTest(enabled=enabled, copies=len(copies)):
                for candidate in (show, copy):
                    candidate.all.reset_mock(return_value=True)
                    candidate.all.return_value = []
                window = mock.Mock(mediaItem=show, fromWatchlist=False, tasks=[])
                window._writeGuard = mock.Mock(closed=False, lock=threading.Lock())
                window.postpone_simple = lambda task: task()
                with (
                    mock.patch.object(version_show.ranking, 'enabled', return_value=enabled),
                    mock.patch.object(version_show.version_sources, 'copies', return_value=copies),
                    mock.patch.object(version_show.versions, 'scope', return_value=('scope',)),
                ):
                    version_show.load(window)
                self.assertEqual([candidate for candidate in (show, copy) if candidate.all.called], listed)
                window.setBoolProperty.assert_called_with('show.versions', False)

    def test_episode_buttons_do_not_skip_versions_on_left_and_overlay_targets_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = make_engine(directory)
            engine.apply('modern-2027', lambda *args: None)
            root = ET.parse(Path(directory) / 'script-plex-episodes.xml')
        for cid in ('301', '306', '318'):
            ctrl = root.find(".//control[@id='%s']" % cid)
            self.assertIsNotNone(ctrl)
            onleft = ctrl.find('onleft')
            self.assertTrue(onleft is None or onleft.text != '304', 'control %s skips 326 via onleft=304' % cid)
        overlay = root.find(".//control[@id='3260']")
        self.assertIsNotNone(overlay)
        onrights = [(el.get('condition'), el.text) for el in overlay.findall('onright')]
        self.assertIn(('Control.IsVisible(318)', '318'), onrights)

    def test_version_menu_jellyfin_label_sanitizes_and_can_reset_and_finish_guards_none(self):
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        self.server.sourceType = 'jellyfin'
        first = video.Movie(film('1'), server=self.server)
        second = video.Movie(film('2'), server=self.server)
        choices = version_sources.sources(first) + version_sources.sources(second)
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_menu, 'load'),
        ):
            window = mock.Mock(
                video=first,
                versionOrigin=first,
                versionChoices=choices,
                versionLookup=version_sources.Lookup(first),
                versionPreferences=(),
                versionMissing=False,
                versionRow=None,
                _writeGuard=kodigui.WriteGuard(),
                tasks=[],
            )
            with (
                mock.patch.object(version_menu, 'showOptionsDialog', return_value='label'),
                mock.patch('kodi_six.xbmcgui.Dialog.input', return_value=' [COLOR red]Director Cut[/COLOR] '),
            ):
                version_menu.choose(window)
            saved = version_state.get(first, 'label', choices[0].key)
            self.assertEqual(saved.get('name'), 'COLOR redDirector Cut/COLOR')
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value='reset_label') as dlg:
                version_menu.choose(window)
                self.assertIn('reset_label', [r[0] for r in dlg.call_args.args[1] if isinstance(r, tuple)])
            self.assertEqual(version_state.get(first, 'label', choices[0].key), {})

    def test_renaming_an_edition_label_moves_the_files_history_and_choice_with_it(self):
        # ranking-M05, menu-m31: the label is the file's edition, which files its history and saved choice
        from lib import version_progress, version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        self.server.sourceType = 'jellyfin'
        for played in (0, 1):
            with self.subTest(played=('renamed file', 'other file')[played]):
                guid = 'plex://movie/%d' % played  # each its own title: nothing shared with the other subtest
                first = video.Movie(film('1', guid=guid), server=self.server)
                second = video.Movie(film('2', guid=guid), server=self.server)
                choices = version_sources.sources(first) + version_sources.sources(second)
                with (
                    mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
                    mock.patch.object(version_menu, 'load'),
                ):
                    version_progress.record(choices[played].item, 900000, choices[played])
                    version_state.remember(choices[played], True)
                    window = mock.Mock(
                        video=first,
                        versionOrigin=first,
                        versionChoices=choices,
                        versionLookup=version_sources.Lookup(first),
                        versionPreferences=(),
                        versionMissing=False,
                        versionRow=None,
                        _writeGuard=kodigui.WriteGuard(),
                        tasks=[],
                    )
                    with (
                        mock.patch.object(version_menu, 'showOptionsDialog', return_value='label'),
                        mock.patch('kodi_six.xbmcgui.Dialog.input', return_value='Director Cut'),
                    ):
                        version_menu.choose(window)
                    self.assertEqual(version_sources.sources(first)[0].edition_id, 'Director Cut')
                    moved = version_progress.local(first, 'Director Cut').get('offset')
                    kept = version_progress.local(second, '').get('offset')
                    self.assertEqual((moved, kept), ((900000, None), (None, 900000))[played])
                    chosen = version_state.saved(first, 'Director Cut').get('media')
                    self.assertEqual(chosen, ('media-1', None)[played])
                    # the picker reloads (load()): the files under their new names
                    window.versionChoices = version_sources.sources(first) + version_sources.sources(second)
                    with mock.patch.object(version_menu, 'showOptionsDialog', return_value='reset_label'):
                        version_menu.choose(window)
                    self.assertEqual(version_progress.local(first, '').get('offset'), 900000)

    def jellyfin_title(self, guid):
        """Two files of one Jellyfin title, in a picker on the first."""
        from lib import version_sources

        self.server.sourceType = 'jellyfin'
        first = video.Movie(film('1', guid=guid), server=self.server)
        second = video.Movie(film('2', guid=guid), server=self.server)
        window = mock.Mock(
            video=first,
            versionOrigin=first,
            versionChoices=version_sources.sources(first) + version_sources.sources(second),
            versionLookup=version_sources.Lookup(first),
            versionPreferences=(),
            versionMissing=False,
            versionRow=None,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
        )
        return window, first, second

    def rename(self, window, name):
        with (
            mock.patch.object(version_menu, 'showOptionsDialog', return_value='label'),
            mock.patch('kodi_six.xbmcgui.Dialog.input', return_value=name),
            mock.patch.object(version_menu, 'load'),
            mock.patch.object(version_menu.util, 'showNotification') as notice,
        ):
            version_menu.choose(window)
        return notice

    def test_a_renamed_edition_and_the_records_it_files_are_saved_together(self):
        # CodeRabbit on #109: the new name was written first, so a failed move left the choice under the old name
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        save = version_state._save
        for writes in (0, 1):  # no write, or the first one only
            with self.subTest(writes=writes), mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
                window, first, _ = self.jellyfin_title('plex://movie/w%d' % writes)
                version_state.remember(version_sources.sources(first)[0], True)
                done = []

                def limited(store):
                    done.append(store)
                    return save(store) if len(done) <= writes else False

                with mock.patch.object(version_state, '_save', side_effect=limited):
                    notice = self.rename(window, 'Director Cut')
                name = version_sources.sources(first)[0].edition_id
                self.assertEqual(version_state.saved(first, name).get('media'), 'media-1')
                self.assertEqual(name, ('', 'Director Cut')[writes])
                self.assertEqual(notice.called, not writes)

    def test_a_renamed_file_does_not_take_another_files_choice_for_the_edition(self):
        # CodeRabbit on #109: the move wrote over the destination edition's choice, which named another file
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            window, first, second = self.jellyfin_title('plex://movie/owner')
            other = version_sources.sources(second)[0]
            version_state.put(second, 'label', other.key, {'name': 'Director Cut'})
            version_state.remember(version_sources.sources(second)[0], True)
            version_state.remember(version_sources.sources(first)[0], True)
            self.rename(window, 'Director Cut')
            self.assertEqual(version_sources.sources(first)[0].edition_id, 'Director Cut')
            self.assertEqual(version_state.saved(first, 'Director Cut').get('media'), 'media-2')
            # renaming back finds its own choice where it was
            window.versionChoices = version_sources.sources(first) + version_sources.sources(second)
            with (
                mock.patch.object(version_menu, 'showOptionsDialog', return_value='reset_label'),
                mock.patch.object(version_menu, 'load'),
            ):
                version_menu.choose(window)
            self.assertEqual(version_state.saved(first, '').get('media'), 'media-1')

    def test_version_show_choose_and_rank_dialog_guards(self):
        from kodi_six import xbmcgui
        from plexnet import plexapp
        from lib.windows import version_settings, version_show

        version_show.choose(mock.Mock(showVersions=None))
        with mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=None)):
            version_settings.Editor('library', 'Rank library').edit()
        dlg = version_settings.RankDialog.__new__(version_settings.RankDialog)
        dlg.drag = (-1, 0)
        dlg.ROW_HEIGHT = 50
        dlg.options = [('a', 'A')]
        dlg.mouseYTrans = lambda y: y
        dlg.reorder = mock.Mock()
        action = mock.Mock()
        action.__eq__ = lambda self, other: other == getattr(xbmcgui, 'ACTION_MOUSE_DRAG_END', 109)
        action.getAmount2.return_value = 100
        dlg.onAction(action)
        dlg.reorder.assert_not_called()


    def silo_window(self, last_file='1', finish=True, second='main', length=7450):
        """A Silo movie with two cuts of different runtime; the provider's 500000 ms cursor belongs to last_file."""
        from lib import version_sources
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
                    {'file_id': '2', 'edition_key': second, 'duration': length},
                ],
                'user_data': {'last_file_id': last_file},
            }
        )
        node.set('viewOffset', '500000')
        item = video.Movie(node, server=self.server)
        window = mock.Mock(
            video=item, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        patches = [
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[]),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        version_menu.load(window)
        if finish:
            window.postpone_simple.call_args.args[0]()
        return window, item

    def test_a_pick_discarded_during_the_runtime_dialog_leaves_the_resume_state_alone(self):
        window, item = self.silo_window()
        other = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')

        def answers(title, options, **kwargs):
            if 'Runtime' in title:
                # discovery finishes while the dialog is open and publishes a new list
                window.versionChoices = list(window.versionChoices)
                return 'restart'
            return other

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=answers):
            version_menu.choose(window)
        self.assertEqual(version_menu.selected(window.versionChoices, item).media.id, '1')
        self.assertEqual(item.viewOffset.asInt(), 500000)
        self.assertNotIn('versionConfirmed', vars(item))

    def missing_saved_copy(self):
        """A window on movie 1 whose saved copy (movie 2) is gone, with another file to pick."""
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        window = mock.Mock(
            video=video.Movie(film('1'), server=self.server),
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
            playBtnClicked=False,
            fromPlayback=False,
        )
        copy = video.Movie(film('2'), server=self.server)
        patches = [
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[copy]),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        version_menu.load(window)
        window.postpone_simple.call_args.args[0]()
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1):
            version_menu.choose(window)
        self.assertEqual(window.video.ratingKey, '2')
        patches[1].stop()
        gone = mock.patch.object(version_sources, 'copies', return_value=[])
        gone.start()
        self.addCleanup(gone.stop)
        reopened = mock.Mock(
            video=video.Movie(film('1'), server=self.server),
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
            playBtnClicked=False,
            fromPlayback=False,
        )
        version_menu.load(reopened)
        reopened.postpone_simple.call_args.args[0]()
        self.assertTrue(reopened.versionMissing)
        return reopened

    def test_a_recovered_missing_file_counts_as_prepared_for_the_queue(self):
        window = self.missing_saved_copy()
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value='auto'):
            self.assertTrue(version_menu.ready(window))
        self.assertEqual(vars(window.video).get('versionPrepared'), version_menu.versions.scope(window.video))

    def test_a_cancelled_previous_episode_leaves_the_queue_position_alone(self):
        from plexnet.serverdecision import DecisionFailure
        from lib import version_tv
        from lib.windows import videoplayer

        class Queue:
            versionQueue = True

            def __init__(self, items):
                self.items, self.pos = items, 2

            def prev(self):
                self.pos -= 1

            def setCurrent(self, pos):
                self.pos = pos

            def current(self):
                return self.items[self.pos]

        episodes = [mock.Mock(TYPE='episode') for _ in range(4)]
        for failure in (None, DecisionFailure('cancelled', 'x')):
            with self.subTest(failure=failure):
                win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
                win.cancelTimer, win.play = mock.Mock(), mock.Mock()
                win.playlist = Queue(episodes)
                win.next, win.prev = episodes[3], episodes[1]
                with (
                    mock.patch.object(version_tv, 'prepare', side_effect=failure, return_value=None),
                    mock.patch.object(videoplayer.util, 'showNotification'),
                ):
                    win.playVideo(prev=True)
                self.assertEqual(win.playlist.pos, 2)
                win.play.assert_not_called()

    def test_previous_on_a_server_play_queue_moves_back_and_plays(self):
        # a Plex play queue tracks its item by ID and has no cursor position
        from plexnet import playqueue
        from lib.windows import videoplayer

        queue = mock.create_autospec(playqueue.PlayQueue, instance=True)
        episodes = [mock.Mock(TYPE='episode') for _ in range(3)]
        win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
        win.cancelTimer, win.play = mock.Mock(), mock.Mock()
        win.handler = mock.Mock()
        win.playlist = queue
        win.next, win.prev = episodes[2], episodes[0]
        with mock.patch.object(videoplayer.util, 'ERROR') as error:
            win.playVideo(prev=True)
        error.assert_not_called()
        queue.prev.assert_called_once_with()
        win.play.assert_called_once()

    def test_start_over_skips_the_runtime_prompt(self):
        from lib import version_state

        window, item = self.silo_window()
        cut = next(s for s in window.versionChoices if s.media.id == '2')
        version_state.remember(cut, True)
        with mock.patch.object(version_menu, 'showOptionsDialog') as dialog:
            selected = version_menu.direct(item, restart=True)
            self.assertIs(selected, item)
            self.assertEqual(vars(item).get('automaticVersion', {}).get('media'), '2')
        dialog.assert_not_called()
        # without the start-over intent the viewer is asked where to start
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=None) as dialog:
            self.assertIsNone(version_menu.direct(item))
        self.assertIn('Runtime', dialog.call_args.args[0])

    def test_start_over_pick_in_the_picker_skips_the_runtime_prompt(self):
        window, item = self.silo_window()
        other = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=other) as dialog:
            version_menu.choose(window, restart=True)
        self.assertEqual(dialog.call_count, 1)
        self.assertEqual(window.video.mediaChoice.media.id, '2')

    def test_an_early_pick_without_a_saved_choice_uses_the_files_own_history(self):
        window, item = self.silo_window(finish=False, second='cut')
        self.assertFalse(window.versionPending)
        cut = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=cut):
            version_menu.choose(window)
        # the provider's 500000 is the first cut's place, not the second cut's
        self.assertEqual(window.video.mediaChoice.media.id, '2')
        self.assertEqual(item.viewOffset.asInt(), 0)

    def test_a_pick_survives_a_lookup_that_finishes_while_the_picker_is_open(self):
        from lib import version_sources

        window, item = self.silo_window(finish=False, length=7200)
        cut = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')

        def discovery_finishes(title, options, **kwargs):
            window.versionChoices = version_sources.sources(item)
            return cut

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=discovery_finishes):
            version_menu.choose(window)
        self.assertEqual(window.video.mediaChoice.media.id, '2')

    def test_a_pick_that_could_not_be_saved_survives_the_restarted_lookup(self):
        # CodeRabbit on #109 (version_menu.py:534): the reload brought back the saved choice the pick replaced
        from lib import version_sources, version_state

        window, item = self.silo_window(finish=False, length=7200)
        version_state.remember(version_sources.sources(item)[0], True)
        other = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')
        with (
            mock.patch.object(version_menu, 'showOptionsDialog', return_value=other),
            mock.patch.object(version_state.os, 'replace', side_effect=OSError('read-only')),
            mock.patch.object(version_menu.util, 'showNotification'),
        ):
            version_menu.choose(window)
        window.postpone_simple.call_args.args[0]()  # the restarted lookup finishes
        self.assertEqual(window.video.mediaChoice.media.id, '2')

    def test_a_restarted_lookup_keeps_the_original_file_and_the_answer_given_for_it(self):
        # CodeRabbit on #109: the reload restored the saved cut but kept the answer given for the original file
        from lib import version_sources, version_state

        window, item = self.silo_window(finish=False)
        version_state.remember(next(s for s in version_sources.sources(item) if s.media.id == '2'), True)
        cut = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')

        def answers(title, options, **kwargs):
            return 'original' if 'Runtime' in title else cut

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=answers):
            version_menu.choose(window)
        window.postpone_simple.call_args.args[0]()  # the restarted lookup finishes
        self.assertEqual((window.video.mediaChoice.media.id, vars(item).get('versionConfirmed')), ('1', True))
        # a later visit starts from the saved cut: the answer for the original file doesn't come with it
        version_menu.load(window)
        window.postpone_simple.call_args.args[0]()
        self.assertEqual(window.video.mediaChoice.media.id, '2')
        self.assertNotIn('versionConfirmed', vars(item))

    def test_an_early_pick_does_not_cancel_the_search_for_other_libraries(self):
        window, item = self.silo_window(finish=False, length=7200)
        cut = next(i for i, s in enumerate(window.versionChoices) if s.media.id == '2')
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=cut):
            version_menu.choose(window)
        self.assertEqual(window.postpone_simple.call_count, 2)
        window.postpone_simple.call_args.args[0]()
        self.assertEqual(window.video.mediaChoice.media.id, '2')

    def test_a_reload_keeps_the_title_the_viewer_opened_as_the_navigation_origin(self):
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        first, copy = [video.Movie(film(key), server=self.server) for key in ('1', '2')]
        window = mock.Mock(
            video=first, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[copy]),
        ):
            version_menu.load(window)
            window.postpone_simple.call_args.args[0]()
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1):
                version_menu.choose(window)
            self.assertIs(window.video, copy)
            # Retry, or a rename of the edition, reloads the picker on the file now shown
            version_menu.load(window, retry=True)
            self.assertIs(window.versionOrigin, first)
            self.assertTrue(version_menu.valid(window))

    def test_a_returning_row_keeps_the_episode_its_queue_is_built_from(self):
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        original, copy = self.episode('11', 'a', '1080'), self.episode('21', 'b', '4k')
        original.setMediaChoice(original.media[0])
        row = mock.Mock(dataSource=original)
        window = mock.Mock(
            video=original,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
            playBtnClicked=False,
            fromPlayback=False,
            fromWatchlist=False,
        )
        window.episodeListControl.getSelectedItem.return_value = row
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[copy]),
            mock.patch.object(version_sources, 'same_episode', return_value=True),
        ):
            version_menu.load(window, row)
            window.postpone_simple.call_args.args[0]()
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1):
                version_menu.choose(window)
            self.assertIs(row.dataSource, copy)
            # navigating away and back reloads the row, now holding the copy
            version_menu.load(window, row)
            self.assertIs(window.versionOrigin, original)
            self.assertTrue(version_menu.valid(window))

    def test_a_season_preference_also_reaches_the_opened_series(self):
        from lib import version_sources, version_tv

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        opened, copy = self.episode('11', 'a', '1080'), self.episode('21', 'b', '4k')
        opened.set('grandparentGuid', 'plex://show/a')
        copy.set('grandparentGuid', 'plex://show/b')
        later = self.episode('12', 'a', '1080')
        later.set('grandparentGuid', 'plex://show/a')
        with mock.patch.object(ensure_plex_interface(), 'playbackManager', manager):
            window = mock.Mock(
                video=copy,
                versionOrigin=opened,
                versionChoices=version_sources.sources(opened) + version_sources.sources(copy),
                versionLookup=version_sources.Lookup(copy),
                versionPreferences=(),
                versionMissing=False,
                versionRow=mock.Mock(),
                _writeGuard=kodigui.WriteGuard(),
            )
            window.episodeListControl.getSelectedItem.return_value = window.versionRow
            window.versionRow.dataSource = copy
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value='season'):
                version_menu.choose(window)
            self.assertEqual([p.get('resolution') for p in version_tv.preferences(later)], ['4k'])

    def test_a_season_preference_is_saved_for_both_series_or_for_neither(self):
        # CodeRabbit on #109: the copy's series kept the new preference when the opened series' write failed
        from lib import version_sources, version_state, version_tv

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        opened, copy = self.episode('11', 'a', '1080'), self.episode('21', 'b', '4k')
        opened.set('grandparentGuid', 'plex://show/a')
        copy.set('grandparentGuid', 'plex://show/b')
        save, writes = version_state._save, []

        def first_write_only(store):
            writes.append(store)
            return save(store) if len(writes) == 1 else False

        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_state, '_save', side_effect=first_write_only),
        ):
            window = mock.Mock(
                video=copy,
                versionOrigin=opened,
                versionChoices=version_sources.sources(opened) + version_sources.sources(copy),
                versionLookup=version_sources.Lookup(copy),
                versionPreferences=(),
                versionMissing=False,
                versionRow=mock.Mock(),
                _writeGuard=kodigui.WriteGuard(),
            )
            window.episodeListControl.getSelectedItem.return_value = window.versionRow
            window.versionRow.dataSource = copy
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value='season'):
                version_menu.choose(window)
            preferred = [[p.get('resolution') for p in version_tv.preferences(e)] for e in (copy, opened)]
        self.assertEqual(preferred[0], preferred[1])

    def test_a_listing_fetched_for_one_viewer_is_not_stamped_for_the_next(self):
        import threading
        from lib import version_tv
        from lib.windows import version_show

        show, copy = mock.Mock(TYPE='show', ratingKey='1'), mock.Mock(TYPE='show', ratingKey='2')
        episode = mock.Mock(parentIndex='1', media=[])
        episode.get.side_effect = {'grandparentRatingKey': '1'}.get
        show.all.return_value, copy.all.return_value = [episode], []
        current = [('viewer 1',)]

        def switch_viewer_while_attaching(*args):
            current[0] = ('viewer 2',)
            return real_attach(*args)

        real_attach = version_tv.attach
        window = mock.Mock(mediaItem=show, fromWatchlist=False, tasks=[])
        window._writeGuard = mock.Mock(closed=False, lock=threading.Lock())
        window.postpone_simple = lambda task: task()
        with (
            mock.patch.object(version_show.ranking, 'enabled', return_value=True),
            mock.patch.object(version_tv.ranking, 'enabled', return_value=True),
            mock.patch.object(version_show.version_sources, 'copies', return_value=[copy]),
            mock.patch.object(version_tv.sources, 'same_series', return_value=True),
            mock.patch.object(version_show.versions, 'scope', side_effect=lambda item: current[0]),
            mock.patch.object(version_tv.versions, 'scope', side_effect=lambda item: current[0]),
            mock.patch.object(version_show.version_tv, 'attach', side_effect=switch_viewer_while_attaching),
        ):
            version_show.load(window)
            self.assertIsNone(version_tv.season_items(show, '1'))

    def test_a_show_in_the_same_library_is_not_another_source(self):
        import threading
        from lib.windows import version_show

        show, same, other = [mock.Mock(TYPE='show') for _ in range(3)]
        show.get.return_value = same.get.return_value = 'movies'
        other.get.return_value = 'archive'
        for candidate in (show, same, other):
            candidate.all.return_value = []
        window = mock.Mock(mediaItem=show, fromWatchlist=False, tasks=[])
        window._writeGuard = mock.Mock(closed=False, lock=threading.Lock())
        window.postpone_simple = lambda task: task()
        with (
            mock.patch.object(version_show.ranking, 'enabled', return_value=True),
            mock.patch.object(version_show.version_sources, 'copies', return_value=[same, other]),
            mock.patch.object(version_show.versions, 'scope', return_value=('scope',)),
        ):
            version_show.load(window)
        self.assertEqual([c for c in (show, same, other) if c.all.called], [show, other])

    def test_a_discarded_episode_lookup_does_not_leave_play_waiting(self):
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        original = self.episode('11', 'a', '1080')
        original.setMediaChoice(original.media[0])
        row, other_row = mock.Mock(dataSource=original), mock.Mock()
        window = mock.Mock(
            video=original,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
            playBtnClicked=False,
            fromPlayback=False,
            fromWatchlist=False,
        )
        window.episodeListControl.getSelectedItem.return_value = row
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[]),
        ):
            version_menu.load(window, row)
            self.assertTrue(window.versionPending)
            # the viewer moves to another episode before the lookup finishes, then comes back
            window.episodeListControl.getSelectedItem.return_value = other_row
            window.postpone_simple.call_args.args[0]()
            window.episodeListControl.getSelectedItem.return_value = row
            self.assertTrue(version_menu.ready(window))

    def test_a_file_without_a_runtime_does_not_borrow_the_shown_files(self):
        from lib import version_sources

        node = film('1')
        node.set('duration', '6000000')
        node[0].set('duration', '6000000')
        for name, length in (('m2', '7200000'), ('m3', '')):
            media = ET.SubElement(node, 'Media', id=name, duration=length)
            ET.SubElement(media, 'Part', id='file-' + name)
        item = video.Movie(node, server=self.server)
        sources = version_sources.sources(item)
        before = version_menu.heading(sources[2])
        window = mock.Mock(video=item, versionRow=None, versionOrigin=item)
        version_menu.refresh(window, sources[1])
        self.assertEqual(item.duration.asInt(), 7200000)
        self.assertEqual(version_menu.heading(sources[2]), before)

    def test_automatic_leaves_the_saved_version_alone_while_a_file_is_pinned(self):
        from lib import version_state

        window, item = self.silo_window(length=7200)
        cut = next(s for s in window.versionChoices if s.media.id == '2')
        version_state.remember(cut, True)
        self.server.pinnedFiles = {str(item.ratingKey): '1'}
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value='auto'):
            version_menu.choose(window)
        self.assertEqual(version_state.saved(item, cut.edition_id).get('media'), '2')

    def test_the_saved_edition_choice_overrides_the_target_items_own_request(self):
        from lib import version_sources, version_state

        # item 1 holds edition X (file a) and edition Y (file b); its own request names b
        both = film('1', edition='')
        both[0].set('editionTitle', 'X')
        extra = ET.SubElement(both, 'Media', id='media-b', editionTitle='Y')
        ET.SubElement(extra, 'Part', id='file-b')
        shared, direct_copy = video.Movie(both, server=self.server), video.Movie(film('9', edition='X'), server=self.server)
        manager = mock.Mock(_currentServerUUID='elsewhere', _currentUserID='viewer')
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[shared]),
        ):
            version_state.remember(version_sources.sources(shared)[0], True)
            versions = version_menu.versions
            versions.remember(shared, shared.media[1])
            selected = version_menu.direct(direct_copy)
            self.assertIs(selected, shared)
            playing = versions.resolve(shared, versions.requested(shared))
            self.assertEqual(playing.id, 'media-1')

    def test_play_waits_for_the_saved_copy_when_the_opened_file_is_offline(self):
        from lib import version_sources, version_state

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        offline = film('1')
        offline.find('Media/Part').set('exists', '0')
        first, other = video.Movie(offline, server=self.server), video.Movie(film('2'), server=self.server)
        window = mock.Mock(
            video=first, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[other]),
        ):
            version_state.remember(version_sources.sources(other)[0], True)
            version_menu.load(window)
            self.assertFalse(version_menu.ready(window))
            window.postpone_simple.call_args.args[0]()
            self.assertTrue(version_menu.ready(window))
            self.assertEqual(window.video.ratingKey, '2')

    def test_the_edition_picked_by_hand_is_restored_when_another_cut_is_opened(self):
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        opened = video.Movie(film('1', edition='Original'), server=self.server)
        extended = video.Movie(film('2', edition='Extended'), server=self.server)
        window = mock.Mock(
            video=opened, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[extended]),
        ):
            version_menu.version_state.remember(version_sources.sources(extended)[0], True)
            version_menu.load(window)
            self.assertFalse(version_menu.ready(window))
            window.postpone_simple.call_args.args[0]()
            self.assertTrue(version_menu.ready(window))
            self.assertEqual(window.video.ratingKey, '2')

    def test_play_asks_for_another_file_when_the_edition_picked_by_hand_is_gone(self):
        from lib import version_sources

        manager = mock.Mock(_currentServerUUID='server', _currentUserID='viewer')
        opened = video.Movie(film('1', edition='Original'), server=self.server)
        extended = video.Movie(film('2', edition='Extended'), server=self.server)
        window = mock.Mock(
            video=opened, _writeGuard=kodigui.WriteGuard(), tasks=[], playBtnClicked=False, fromPlayback=False
        )
        with (
            mock.patch.object(ensure_plex_interface(), 'playbackManager', manager),
            mock.patch.object(version_sources, 'copies', return_value=[]),
        ):
            version_menu.version_state.remember(version_sources.sources(extended)[0], True)
            version_menu.load(window)
            self.assertTrue(window.versionPending)
            window.postpone_simple.call_args.args[0]()
            self.assertTrue(window.versionMissing)
            with mock.patch.object(version_menu, 'showOptionsDialog', return_value=None) as dialog:
                self.assertFalse(version_menu.ready(window))
            self.assertIn('unavailable', dialog.call_args.args[0])

    def _rich_movie(
        self,
        key,
        *,
        edition='',
        library='Movies 4K',
        resolution='4k',
        hdr='HDR10',
        audio_codec='truehd',
        audio_profile='atmos',
        channels='8',
        lang='English',
        source_name='',
        file_path='/media/Movie.2160p.mkv',
        video_codec='hevc',
        bitrate='48500',
        size='24300000000',
        duration='7200000',
        view_offset='',
        view_count='',
    ):
        node = film(key, edition=edition)
        node.attrib.update(librarySectionTitle=library, librarySectionID=library or 'lib', duration=duration)
        if view_offset:
            node.set('viewOffset', view_offset)
        if view_count:
            node.set('viewCount', view_count)
        media = node.find('Media')
        media.attrib.update(
            videoResolution=resolution,
            videoCodec=video_codec,
            bitrate=bitrate,
            duration=duration,
        )
        if source_name:
            media.set('sourceName', source_name)
        part = media.find('Part')
        part.attrib.update(file=file_path, size=size)
        if hdr:
            ET.SubElement(part, 'Stream', id='v1', streamType='1', selected='1', videoRangeType=hdr)
        if audio_codec:
            ET.SubElement(
                part,
                'Stream',
                id='a1',
                streamType='2',
                selected='1',
                codec=audio_codec,
                profile=audio_profile,
                channels=channels,
                language=lang,
            )
        return video.Movie(node, server=self.server)

    def _picker_window(self, items, *, failed=False):
        from lib import version_sources

        choices = []
        for item in items:
            choices.extend(version_sources.sources(item))
        first = items[0]
        first.setMediaChoice(first.media[0])
        lookup = version_sources.Lookup(first)
        lookup.failed = failed
        return mock.Mock(
            video=first,
            versionOrigin=first,
            versionChoices=choices,
            versionLookup=lookup,
            versionPreferences=(),
            versionMissing=False,
            versionRow=None,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
            playBtnClicked=False,
            fromPlayback=False,
        )

    def test_case1_single_edition_or_unlabeled_opens_directly_with_radio_rows_and_bottom_toggle(self):
        uhd = self._rich_movie('1', library='Movies 4K', resolution='4k', source_name='Raw.UHD.Name.mkv')
        hd = self._rich_movie(
            '2',
            library='',
            resolution='1080',
            hdr='SDR',
            audio_codec='ac3',
            audio_profile='',
            channels='6',
            file_path='/movies/Film.1080p.mkv',
            size='4500000000',
        )
        window = self._picker_window([uhd, hd], failed=True)

        # BUG-13: describe() must not append raw sourceName filename; details() keeps it
        self.assertNotIn('Raw.UHD.Name.mkv', version_menu.describe(window.versionChoices[0]))
        self.assertIn('Movie.2160p.mkv', version_menu.details(window.versionChoices[0]))
        self.assertNotIn('Unlabelled', version_menu.heading(window.versionChoices[0]))

        captured = {}

        def browse(title, options, **kwargs):
            captured['title'] = title
            captured['options'] = options
            captured['expanded'] = kwargs['on_choice']('details')

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=browse):
            version_menu.choose(window)

        self.assertEqual(captured['title'], 'Versions')
        options = captured['options']
        self.assertNotIn('Unlabelled', str(options))
        # Row 0: Automatic with radio circle and '<res> · Chosen by <criterion>'
        self.assertEqual(options[0][0], 'auto')
        self.assertEqual(options[0][1][0], 'Automatic')
        self.assertIn('4K', options[0][1][1])
        self.assertIn('Chosen by', options[0][1][1])
        self.assertEqual(options[0][3].get('radio'), '1')
        # Row 1: first file has top divider + radio circle + '<Resolution> · <Library>' / '<HDR> · <Audio> · <Language>'
        self.assertEqual(options[1][0], 0)
        self.assertEqual(options[1][1][0], '4K \u00b7 Movies 4K')
        self.assertIn('HDR10', options[1][1][1])
        self.assertIn('TrueHD Atmos', options[1][1][1])
        self.assertIn('English', options[1][1][1])
        self.assertTrue(options[1][2])
        self.assertEqual(options[1][3].get('radio'), '1')
        self.assertEqual(options[1][3].get('divider'), '1')
        # Row 2: second file gracefully handles missing library -> '1080p'
        self.assertEqual(options[2][0], 1)
        self.assertEqual(options[2][1][0], '1080p')
        self.assertEqual(options[2][3].get('radio'), '1')
        self.assertNotIn('divider', options[2][3])
        # Bottom toggle row (never middle): File details with divider, toggle, checked=''
        self.assertEqual(options[3][0], 'details')
        self.assertEqual(options[3][1], 'File details')
        self.assertEqual(options[3][3], {'divider': '1', 'toggle': '1', 'checked': ''})
        # Context action below File details with divider
        self.assertEqual(options[4][0], 'retry')
        self.assertEqual(options[4][3].get('divider'), '1')
        # Toggling File details On populates side-card properties on file rows only
        exp_opts, exp_idx = captured['expanded']
        self.assertEqual(exp_idx, 3)
        self.assertEqual(exp_opts[3][3].get('checked'), '1')
        self.assertEqual(exp_opts[1][3].get('detail.title'), '4K \u00b7 Movies 4K')
        self.assertIn('48.5 Mbps', exp_opts[1][3].get('detail.tech', ''))
        self.assertIn('24.3 GB', exp_opts[1][3].get('detail.tech', ''))
        self.assertEqual(exp_opts[1][3].get('detail.file'), 'Movie.2160p.mkv')
        self.assertNotIn('detail.title', exp_opts[0][3])

    def test_case2_mixed_unlabeled_and_named_editions_skips_unlabelled_and_drills_in_place(self):
        unlabeled_4k = self._rich_movie('1', edition='', library='Movies 4K', resolution='4k')
        unlabeled_hd = self._rich_movie('2', edition='', library='Movies', resolution='1080')
        dc_4k = self._rich_movie('3', edition="Director's Cut", library='Movies 4K', resolution='4k', view_count='1')
        window = self._picker_window([unlabeled_4k, unlabeled_hd, dc_4k])

        def browse(title, options, **kwargs):
            self.assertEqual(title, 'Versions')
            self.assertNotIn('Unlabelled', str(options))
            keys = [row[0] for row in options]
            self.assertEqual(keys, ['auto', 0, 1, ('edition', "Director's Cut"), 'details'])
            # Unlabeled copies are radio rows; named edition follows a divider with '>' chevron
            self.assertEqual(options[1][3].get('radio'), '1')
            self.assertEqual(options[2][3].get('radio'), '1')
            ed_row = options[3]
            self.assertEqual(ed_row[3].get('divider'), '1')
            self.assertEqual(ed_row[3].get('more'), '1')
            self.assertIn('Watched', ed_row[1][1])
            # Selecting named edition opens its quality list in place
            sub_opts, _, sub_title = kwargs['on_choice'](('edition', "Director's Cut"))
            self.assertEqual(sub_title, "Director's Cut")
            self.assertEqual([r[0] for r in sub_opts], ['auto', 2, 'details'])
            # Back returns to top level focusing the edition row
            back_opts, back_idx, back_title = kwargs['on_back']()
            self.assertEqual(back_title, 'Versions')
            self.assertEqual(back_opts[back_idx][0], ('edition', "Director's Cut"))

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=browse):
            version_menu.choose(window)

    def test_case3_multiple_named_editions_level2_auto_picks_that_editions_best(self):
        orig = self._rich_movie('1', edition='Theatrical', library='Movies', resolution='1080')
        ext_hd = self._rich_movie('2', edition='Extended', library='Movies', resolution='1080', duration='9000000')
        ext_4k = self._rich_movie('3', edition='Extended', library='Movies 4K', resolution='4k', duration='9000000')
        window = self._picker_window([orig, ext_hd, ext_4k])

        def browse(title, options, **kwargs):
            self.assertEqual(title, 'Editions')
            ext_row = next(r for r in options if r[0] == ('edition', 'Extended'))
            self.assertIn('4K/1080p', ext_row[1][1])
            self.assertEqual(ext_row[3].get('more'), '1')
            sub_opts, _, sub_title = kwargs['on_choice'](('edition', 'Extended'))
            self.assertEqual(sub_title, 'Extended')
            self.assertIn('4K', sub_opts[0][1][1])
            return 'auto'

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=browse):
            version_menu.choose(window)
        self.assertEqual(window.video.ratingKey, '3')

    def test_version_show_has_no_unlabelled_and_uses_radio_rows(self):
        from plexnet import versions

        from lib.windows import version_show

        show_a = video.Show(
            ET.Element('Directory', type='show', guid='plex://show/g', ratingKey='a', librarySectionID='a', librarySectionTitle='TV HD'),
            server=self.server,
        )
        show_b = video.Show(
            ET.Element('Directory', type='show', guid='plex://show/g', ratingKey='b', librarySectionID='b', librarySectionTitle='TV 4K'),
            server=self.server,
        )
        ep_a = self.episode('11', 'a', '1080')
        ep_b = self.episode('21', 'b', '4k')
        entries = [(show_a, [ep_a]), (show_b, [ep_b])]
        window = mock.Mock(mediaItem=show_a, showVersions=(versions.scope(show_a), entries, False))
        window.subItemListControl.getSelectedItem.return_value = None

        with mock.patch.object(version_show, 'showOptionsDialog', return_value=None) as dlg:
            version_show.choose(window)

        rows = dlg.call_args.args[1]
        self.assertNotIn('Unlabelled', str(rows))
        self.assertEqual(rows[0][0], ('auto', '*'))
        self.assertEqual(rows[0][1][0], 'Automatic')
        self.assertEqual(rows[0][3].get('radio'), '1')
        self.assertEqual(rows[1][3].get('radio'), '1')
        self.assertEqual(rows[1][3].get('divider'), '1')
        self.assertIn('1080p \u00b7 TV HD', rows[1][1][0])
        self.assertIn('4K \u00b7 TV 4K', rows[2][1][0])

    def test_version_show_separates_unqualified_source_after_extended_edition(self):
        from plexnet import versions

        from lib.windows import dialog, version_show

        show_ext = video.Show(
            ET.Element(
                'Directory',
                type='show',
                guid='plex://show/g',
                ratingKey='a',
                librarySectionID='a',
                librarySectionTitle='TV 4K',
                editionTitle='Extended',
            ),
            server=self.server,
        )
        show_plain = video.Show(
            ET.Element(
                'Directory',
                type='show',
                guid='plex://show/g',
                ratingKey='b',
                librarySectionID='b',
                librarySectionTitle='TV HD',
            ),
            server=self.server,
        )
        ep_ext = self.episode('11', 'a', '4k')
        ep_plain = self.episode('21', 'b', '1080')
        entries = [(show_ext, [ep_ext]), (show_plain, [ep_plain])]
        window = mock.Mock(mediaItem=show_ext, showVersions=(versions.scope(show_ext), entries, False))
        window.subItemListControl.getSelectedItem.return_value = None

        with mock.patch.object(version_show, 'showOptionsDialog', return_value=None) as dlg:
            version_show.choose(window)

        rows = dlg.call_args.args[1]
        self.assertNotIn('Unlabelled', str(rows))
        # Unqualified source comes before the Extended edition group so it is never nested under Extended
        self.assertEqual(rows[0][0], ('auto', '*'))
        self.assertEqual(rows[1][0], 0)
        self.assertIn('1080p \u00b7 TV HD', rows[1][1][0])
        self.assertEqual(rows[1][3].get('divider'), '1')
        self.assertEqual(rows[1][3].get('radio'), '1')
        self.assertIs(rows[2][0], dialog.GROUP)
        self.assertEqual(rows[2][1], 'Extended')
        self.assertEqual(rows[3][0], 1)
        self.assertIn('4K \u00b7 TV 4K', rows[3][1][0])
        self.assertEqual(rows[3][3].get('radio'), '1')

        # Selecting the unqualified row (key 0) opens the unqualified show cleanly
        with mock.patch.object(version_show, 'showOptionsDialog', return_value=0):
            version_show.choose(window)
        window.openItem.assert_called_once_with(item=show_plain)

    def test_file_details_setting_and_toggle_persist_across_opens(self):
        from lib import util
        from lib.windows import version_settings

        controls = {c.ID: c for c in version_settings.controls()}
        self.assertIn('versions_file_details', controls)
        toggle = controls['versions_file_details']
        self.assertFalse(toggle.get())

        remux = self._rich_movie('1', library='Movies 4K', resolution='4k', bitrate='68400', size='61200000000')
        encode = self._rich_movie('2', library='Movies 4K', resolution='1080', bitrate='12000', size='10500000000')
        window = self._picker_window([remux, encode])

        # Enable via Settings -> next picker open starts with File details checked and side-card populated
        toggle.set(True)
        self.assertTrue(toggle.get())
        captured = []

        def first_open(title, options, **kwargs):
            captured.append(options)
            # Toggle OFF inside the picker -> persists False for subsequent opens
            kwargs['on_choice']('details')

        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=first_open):
            version_menu.choose(window)

        self.assertEqual(next(r for r in captured[0] if r[0] == 'details')[3].get('checked'), '1')
        self.assertEqual(next(r for r in captured[0] if r[0] == 0)[3].get('detail.file'), 'Movie.2160p.mkv')
        self.assertFalse(bool(util.getSetting('versions_file_details', False)))

        # Next open starts OFF again
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured.append(opts)):
            version_menu.choose(window)
        self.assertEqual(next(r for r in captured[1] if r[0] == 'details')[3].get('checked'), '')
        self.assertNotIn('detail.title', next(r for r in captured[1] if r[0] == 0)[3])

    def test_colliding_versions_append_differing_tech_details_to_row_subtitles(self):
        remux = self._rich_movie(
            '1',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='68400',
            size='61200000000',
            file_path='/movies/Film.Remux.mkv',
        )
        encode = self._rich_movie(
            '2',
            library='Movies 4K',
            resolution='4k',
            video_codec='av1',
            bitrate='18500',
            size='16400000000',
            file_path='/movies/Film.AV1.mkv',
        )
        window = self._picker_window([remux, encode])

        captured = []
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured.append(opts)):
            version_menu.choose(window)

        row0 = next(r for r in captured[0] if r[0] == 0)
        row1 = next(r for r in captured[0] if r[0] == 1)
        self.assertNotEqual(row0[1], row1[1])
        self.assertIn('HEVC', row0[1][1])
        self.assertIn('68.4 Mbps', row0[1][1])
        self.assertIn('61.2 GB', row0[1][1])
        self.assertIn('AV1', row1[1][1])
        self.assertIn('18.5 Mbps', row1[1][1])
        self.assertIn('16.4 GB', row1[1][1])

    def test_identically_specced_versions_disambiguate_by_filename(self):
        first = self._rich_movie(
            '1',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/movies/Film.IMAX.mkv',
        )
        second = self._rich_movie(
            '2',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/movies/Film.OpenMatte.mkv',
        )
        window = self._picker_window([first, second])

        captured = []
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured.append(opts)):
            version_menu.choose(window)

        row0 = next(r for r in captured[0] if r[0] == 0)
        row1 = next(r for r in captured[0] if r[0] == 1)
        self.assertNotEqual(row0[1], row1[1])
        self.assertIn('Film.IMAX.mkv', row0[1][1])
        self.assertIn('Film.OpenMatte.mkv', row1[1][1])

    def test_identical_filenames_disambiguate_by_source_name_or_differing_folder_without_root_path(self):
        # Distinct sourceName values with identical filename
        first = self._rich_movie(
            '1',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/a/Movie.mkv',
            source_name='Server Remux',
        )
        second = self._rich_movie(
            '2',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/b/Movie.mkv',
            source_name='Server WebDL',
        )
        window = self._picker_window([first, second])

        captured = []
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured.append(opts)):
            version_menu.choose(window)

        row0 = next(r for r in captured[0] if r[0] == 0)
        row1 = next(r for r in captured[0] if r[0] == 1)
        self.assertNotEqual(row0[1], row1[1])
        self.assertIn('Server Remux', row0[1][1])
        self.assertIn('Server WebDL', row1[1][1])
        self.assertNotIn('/private', str(captured[0]))

        # Same filename in different directories, no sourceName -> differing folder only, never /private
        dir_a = self._rich_movie(
            '3',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/Remux/Movie.mkv',
        )
        dir_b = self._rich_movie(
            '4',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/Encode/Movie.mkv',
        )
        window_dirs = self._picker_window([dir_a, dir_b])

        captured_dirs = []
        with mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured_dirs.append(opts)):
            version_menu.choose(window_dirs)

        drow0 = next(r for r in captured_dirs[0] if r[0] == 0)
        drow1 = next(r for r in captured_dirs[0] if r[0] == 1)
        self.assertNotEqual(drow0[1], drow1[1])
        self.assertIn('Remux', drow0[1][1])
        self.assertIn('Encode', drow1[1][1])
        self.assertNotIn('/private', str(captured_dirs[0]))

    def test_legacy_theme_with_file_details_enabled_still_disambiguates_colliding_rows(self):
        from lib import util

        util.setSetting('versions_file_details', True)
        dir_a = self._rich_movie(
            '1',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/Remux/Movie.mkv',
        )
        dir_b = self._rich_movie(
            '2',
            library='Movies 4K',
            resolution='4k',
            video_codec='hevc',
            bitrate='48500',
            size='24300000000',
            file_path='/private/Encode/Movie.mkv',
        )
        window = self._picker_window([dir_a, dir_b])

        captured = []
        with (
            mock.patch.object(version_menu.kodigui, 'themeShipsTemplates', return_value=False),
            mock.patch.object(version_menu, 'showOptionsDialog', side_effect=lambda t, opts, **kw: captured.append(opts)),
        ):
            version_menu.choose(window)

        row0 = next(r for r in captured[0] if r[0] == 0)
        row1 = next(r for r in captured[0] if r[0] == 1)
        self.assertNotEqual(row0[1], row1[1])
        self.assertIn('Remux', row0[1][1])
        self.assertIn('Encode', row1[1][1])
        self.assertNotIn('/private', str(captured[0]))
        # Must not duplicate already-shown inline details
        self.assertEqual(row0[1][1].count('Movie.mkv'), 1)
