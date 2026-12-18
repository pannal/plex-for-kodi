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
            self.assertIn('Original', str(options))
            self.assertIn('Extended', str(options))
            self.assertIn('20m', str(options))
            self.assertTrue(next(row[2] for row in options if row[0] == 0))
            expanded, _ = kwargs['on_choice']('details')
            for value in ('Movie.mkv', 'hevc', 'Mbps', 'MB'):
                self.assertIn(value, str(expanded))
            self.assertNotIn('/private', str(expanded))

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
