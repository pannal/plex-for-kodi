"""
End-to-end wide-tile spoiler protection for Jellyfin and Silo episodes (SpoilersMixin.wideArt(),
HomeWindow._showHub(), see_more.Ar16x9GridWindow):
- Real jellynet and silonet episodes carry their show's landscape backdrop as grandparentArt, so under default
  spoiler settings (blur_images on), unwatched episodes in wide rows and wide See More grids show the show's
  landscape backdrop instead of falling back to a cropped portrait poster or revealing the episode still.
- Jellyfin library Continue Watching rows (jellyfin.<library_id>.continue_watching) count as resume rows for
  continueUseThumb and blur_resume_images on both HomeWindow wide rows and Ar16x9GridWindow.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from jellynet import items as jf_items  # noqa: E402
from plexnet import plexobjects, video  # noqa: E402
from silonet import items as silo_items  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import see_more  # noqa: E402
from lib.windows.mixins.spoilers import SpoilersMixin  # noqa: E402

from . import jellynet_items, silonet_items  # noqa: E402
from .home_fixture import HOME, Hub, RowsTestCase, rows  # noqa: E402
from .test_modern2027_see_more import gridWindow  # noqa: E402


def _configure_spoilers(win, *, setting=None, blur_resume=False):
    win.spoilerSetting = list(
        setting
        if setting is not None
        else ['unwatched', 'blur_images', 'hide_summary'] + (['blur_resume_images'] if blur_resume else [])
    )
    win.noImages = 'blur_images' in win.spoilerSetting
    win.noResumeImages = 'blur_resume_images' in win.spoilerSetting
    win.noTitles = 'no_unwatched_episode_titles' in win.spoilerSetting
    win.spoilersAllowedFor = ()
    win._noSpoilers = None
    return win


def _wide_grid(hub_obj, *, setting=None, blur_resume=False):
    win = gridWindow(hub_obj, see_more.Ar16x9GridWindow)
    return _configure_spoilers(win, setting=setting, blur_resume=blur_resume)


def _wrap_episode(server, elem):
    container = plexobjects.PlexContainer(elem, initpath='/hubs', server=server, address='/hubs')
    ep = plexobjects.buildItem(server, elem, '/hubs', container=container)
    assert isinstance(ep, video.Episode)
    return ep


class JellyfinWideArtSpoilersTest(RowsTestCase):
    SERIES_ID = jellynet_items.jid(10)
    SEASON_ID = jellynet_items.jid(11)
    EP_ID = jellynet_items.jid(12)

    def _episode_dto(self, *, played=False, with_parent_backdrop=True):
        dto = jellynet_items.episode(
            self.EP_ID,
            self.SERIES_ID,
            self.SEASON_ID,
            1,
            ImageTags={'Primary': 'ep-primary'},
            BackdropImageTags=['ep-still'],
            SeriesPrimaryImageTag='show-poster',
            UserData=jellynet_items.user_data(played=played),
        )
        if with_parent_backdrop:
            dto['ParentBackdropItemId'] = self.SERIES_ID
            dto['ParentBackdropImageTags'] = ['show-bg']
        else:
            dto.pop('ParentBackdropItemId', None)
            dto.pop('ParentBackdropImageTags', None)
        return dto

    def test_unwatched_jellyfin_episode_uses_show_backdrop_not_poster_or_still(self):
        server, _ = jellynet_items.make_server()
        ep = _wrap_episode(server, jf_items.itemElement(self._episode_dto()))
        expected_show_bg = f'/Items/{self.SERIES_ID}/Images/Backdrop?tag=show-bg'

        self.assertEqual(str(ep.grandparentArt), expected_show_bg)

        # Wide See More grid (Ar16x9GridWindow)
        grid = _wide_grid(Hub('jellyfin.home.nextup', 'Next Up', [ep]))
        grid_thumb = grid.thumbFor(ep)
        self.assertIn(f'/Items/{self.SERIES_ID}/Images/Backdrop?', grid_thumb)
        self.assertIn('tag=show-bg', grid_thumb)
        self.assertNotIn('Primary', grid_thumb)
        self.assertNotIn('ep-still', grid_thumb)

        # HomeWindow wide row
        _configure_spoilers(self.win)
        wide_hub = Hub('jellyfin.home.nextup', 'Next Up', [ep])
        wide_hub.cardShape = 'ar16x9'
        self.win.sectionHubs[None] = rows(wide_hub)

        self.win.showHubs(HOME)

        row_thumb = self.win.hubControls[0][0].thumbnailImage
        self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
        self.assertIn(f'/Items/{self.SERIES_ID}/Images/Backdrop?', row_thumb)
        self.assertIn('tag=show-bg', row_thumb)
        self.assertNotIn('Primary', row_thumb)
        self.assertNotIn('ep-still', row_thumb)

    def test_jellyfin_episode_without_parent_backdrop_falls_back_to_poster(self):
        server, _ = jellynet_items.make_server()
        ep = _wrap_episode(server, jf_items.itemElement(self._episode_dto(with_parent_backdrop=False)))

        self.assertFalse(ep.grandparentArt)
        grid = _wide_grid(Hub('jellyfin.home.nextup', 'Next Up', [ep]))
        grid_thumb = grid.thumbFor(ep)
        self.assertIn(f'/Items/{self.SERIES_ID}/Images/Primary?', grid_thumb)
        self.assertIn('tag=show-poster', grid_thumb)

    def test_watched_jellyfin_episode_keeps_episode_still(self):
        server, _ = jellynet_items.make_server()
        ep = _wrap_episode(server, jf_items.itemElement(self._episode_dto(played=True)))

        grid = _wide_grid(Hub('jellyfin.home.nextup', 'Next Up', [ep]))
        self.assertIn(f'/Items/{self.EP_ID}/Images/Backdrop?', grid.thumbFor(ep))
        self.assertIn('tag=ep-still', grid.thumbFor(ep))


class SiloWideArtSpoilersTest(RowsTestCase):
    EP_STILL = '/api/v2/artwork/episode-1-1-1/still-bg.x'
    SHOW_BG = '/api/v2/artwork/series-1/show-bg.x'
    SHOW_POSTER = '/api/v2/artwork/series-1/show-poster.x'

    def _episode_card(self, *, played=False):
        return {
            'content_id': 'episode-1-1-1',
            'type': 'episode',
            'title': 'Pilot',
            'series_id': 'series-1',
            'series_title': 'Harbor Lights',
            'season_number': 1,
            'episode_number': 1,
            'poster_url': '/api/v2/artwork/episode-1-1-1/ep-thumb.x',
            'backdrop_url': self.EP_STILL,
            'series_backdrop_url': self.SHOW_BG,
            'series_poster_url': self.SHOW_POSTER,
            'user_state': {'played': played},
        }

    def test_unwatched_silo_episode_uses_series_backdrop_not_poster_or_still(self):
        server, _ = silonet_items.make_server()
        ep = _wrap_episode(server, silo_items.itemElement(self._episode_card()))

        self.assertEqual(str(ep.grandparentArt), self.SHOW_BG)
        expected_url = silonet_items.BASE + self.SHOW_BG

        # Wide See More grid (Ar16x9GridWindow)
        grid = _wide_grid(Hub('silo.4.next_up', 'Next Up', [ep]))
        self.assertEqual(grid.thumbFor(ep), expected_url)

        # HomeWindow wide row
        _configure_spoilers(self.win)
        wide_hub = Hub('silo.4.next_up', 'Next Up', [ep])
        wide_hub.cardShape = 'ar16x9'
        self.win.sectionHubs[None] = rows(wide_hub)

        self.win.showHubs(HOME)

        self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
        self.assertEqual(self.win.hubControls[0][0].thumbnailImage, expected_url)

    def test_watched_silo_episode_keeps_episode_still(self):
        server, _ = silonet_items.make_server()
        ep = _wrap_episode(server, silo_items.itemElement(self._episode_card(played=True)))

        grid = _wide_grid(Hub('silo.4.next_up', 'Next Up', [ep]))
        self.assertEqual(grid.thumbFor(ep), silonet_items.BASE + self.EP_STILL)

    def test_silo_all_leaves_and_season_children_episodes_carry_show_backdrop(self):
        show_detail = silonet_items.series(1, 'Harbor Lights', backdrop_url=self.SHOW_BG)
        season_detail = {
            'content_id': 'season-1-1',
            'type': 'season',
            'title': 'Season 1',
            'season_number': 1,
            'poster_url': '/api/v2/artwork/season-1-1/p.x',
            'series_id': 'series-1',
            'series_title': 'Harbor Lights',
            'backdrop_url': self.SHOW_BG,
        }
        server, _ = silonet_items.make_server(
            {
                'GET /api/v2/catalog/items/series-1': show_detail,
                'GET /api/v2/catalog/items/season-1-1': season_detail,
                'GET /api/v2/catalog/series/series-1/seasons': {'items': [silonet_items.season(1, 1)]},
                'GET /api/v2/catalog/items/season-1-1/episodes': {'items': [silonet_items.episode(1, 1, 1)]},
            }
        )
        show = server.getObject('/library/metadata/series-1')
        season = show.seasons()[0]

        for source_name, eps in (('allLeaves', show.episodes()), ('children', season.episodes())):
            with self.subTest(source=source_name):
                ep = eps[0]
                self.assertEqual(str(ep.grandparentArt), self.SHOW_BG)
                grid = _wide_grid(Hub('silo.4.next_up', 'Next Up', [ep]))
                self.assertEqual(grid.thumbFor(ep), silonet_items.BASE + self.SHOW_BG)

    def test_silo_episode_detail_reload_keeps_series_backdrop(self):
        detail = dict(self._episode_card(), versions=[])
        server, _ = silonet_items.make_server(
            {
                'GET /api/v2/catalog/items/episode-1-1-1': detail,
                'GET /api/v2/catalog/series/series-1/seasons/1': silonet_items.season(1, 1),
                'GET /api/v2/audio-prefs/series-1': {},
                'GET /api/v2/subtitle-prefs/series-1': {},
            }
        )

        ep = server.getObject('/library/metadata/episode-1-1-1')

        self.assertEqual(str(ep.grandparentArt), self.SHOW_BG)
        grid = _wide_grid(Hub('silo.4.next_up', 'Next Up', [ep]))
        self.assertEqual(grid.thumbFor(ep), silonet_items.BASE + self.SHOW_BG)


class JellyfinLibraryContinueWatchingTest(RowsTestCase):
    LIB_ID = 'lib1'
    SERIES_ID = jellynet_items.jid(20)
    SEASON_ID = jellynet_items.jid(21)
    EP_ID = jellynet_items.jid(22)

    def test_protected_resume_images_do_not_load_the_raw_episode_still(self):
        _, jellyfin_row, jellyfin_episode = self._library_continue_watching_hub(position_seconds=300)
        silo_server, _ = silonet_items.make_server()
        silo_episode = _wrap_episode(silo_server, silo_items.itemElement(SiloWideArtSpoilersTest()._episode_card()))
        silo_row = Hub('continueWatching', 'Continue Watching', [silo_episode])
        with mock.patch.object(util.addonSettings, 'continueUseThumb', True, create=True):
            for row, episode in ((jellyfin_row, jellyfin_episode), (silo_row, silo_episode)):
                with self.subTest(row=row.hubIdentifier):
                    unprotected = _wide_grid(row, setting=['in_progress']).thumbFor(episode)
                    protected = _wide_grid(row, setting=['in_progress', 'blur_resume_images']).thumbFor(episode)

                    self.assertTrue(unprotected)
                    self.assertNotEqual(protected, unprotected)
                    if episode is silo_episode:
                        self.assertEqual(protected, episode.grandparentArt.asURL())

    def _library_continue_watching_hub(self, *, position_seconds=0):
        ep_dto = jellynet_items.episode(
            self.EP_ID,
            self.SERIES_ID,
            self.SEASON_ID,
            3,
            ImageTags={'Primary': 'ep-thumb-tag'},
            BackdropImageTags=['ep-still-tag'],
            ParentBackdropItemId=self.SERIES_ID,
            ParentBackdropImageTags=['show-bg-tag'],
            SeriesPrimaryImageTag='show-poster-tag',
            UserData=jellynet_items.user_data(played=False, position_seconds=position_seconds),
        )
        server, _ = jellynet_items.make_server(
            {
                'GET /UserViews': jellynet_items.page([jellynet_items.view(self.LIB_ID, 'TV', 'tvshows')]),
                'GET /UserItems/Resume': jellynet_items.page([ep_dto]),
                'GET /Shows/NextUp': jellynet_items.page([]),
                'GET /Items/Latest': [],
            }
        )
        server.library.sections()
        hubs = server.hubs(section=self.LIB_ID)
        cw_hub = next(h for h in hubs if h.hubIdentifier == f'jellyfin.{self.LIB_ID}.continue_watching')
        return server, cw_hub, cw_hub.items[0]

    def test_is_resume_row_matches_plex_and_jellyfin_library_continue_watching(self):
        for identifier in (
            'continueWatching',
            'home.continue',
            'home.ondeck',
            'watchlist.continueWatching',
            'jellyfin.lib1.continue_watching',
            f'jellyfin.{jellynet_items.jid(91)}.continue_watching',
        ):
            with self.subTest(expected=True, identifier=identifier):
                self.assertTrue(SpoilersMixin.isResumeRow(identifier))

        for identifier in (
            None,
            '',
            'jellyfin.continue_watching',
            'jellyfin..continue_watching',
            'jellyfin.lib1.next_up',
            'jellyfin.home.lib1.latest',
            'tv.recentlyadded',
        ):
            with self.subTest(expected=False, identifier=identifier):
                self.assertFalse(SpoilersMixin.isResumeRow(identifier))

    def test_jellyfin_library_continue_watching_uses_episode_thumb_and_respects_blur_resume_images(self):
        blur_amount = util.addonSettings.episodeNoSpoilerBlur
        cases = (
            ('unwatched', 0, ['unwatched', 'blur_images', 'hide_summary'], False, None),
            (
                'unwatched-blur',
                0,
                ['unwatched', 'blur_images', 'hide_summary', 'blur_resume_images'],
                True,
                blur_amount,
            ),
            ('in-progress', 300, ['in_progress', 'blur_images', 'hide_summary'], False, None),
            (
                'in-progress-blur',
                300,
                ['in_progress', 'blur_images', 'hide_summary', 'blur_resume_images'],
                True,
                blur_amount,
            ),
        )
        for label, position, setting, blur_resume, expected_blur in cases:
            with self.subTest(case=label), mock.patch.object(util.addonSettings, 'continueUseThumb', True, create=True):
                server, cw_hub, ep = self._library_continue_watching_hub(position_seconds=position)
                recorded = []
                real_transcode = server.getImageTranscodeURL

                def spy(path, width, height, **extraOpts):
                    recorded.append((str(path), dict(extraOpts)))
                    return real_transcode(path, width, height, **extraOpts)

                with mock.patch.object(server, 'getImageTranscodeURL', side_effect=spy):
                    # 1. Ar16x9GridWindow (See More) on a fresh real Episode (Video.__init__ sets _noSpoilers=False)
                    self.assertIs(ep.__dict__.get('_noSpoilers'), False)
                    grid = _wide_grid(cw_hub, setting=setting, blur_resume=blur_resume)
                    grid_thumb = grid.thumbFor(ep)
                    self.assertIn(f'/Items/{self.EP_ID}/Images/Primary?', grid_thumb)
                    self.assertIn('tag=ep-thumb-tag', grid_thumb)
                    self.assertEqual(recorded[-1][1].get('blur'), expected_blur)
                    self.assertEqual('blur=' in grid_thumb, blur_resume)

                # 2. HomeWindow wide row on a fresh real Episode
                server2, cw_hub2, ep2 = self._library_continue_watching_hub(position_seconds=position)
                recorded2 = []
                real_transcode2 = server2.getImageTranscodeURL

                def spy2(path, width, height, **extraOpts):
                    recorded2.append((str(path), dict(extraOpts)))
                    return real_transcode2(path, width, height, **extraOpts)

                with mock.patch.object(server2, 'getImageTranscodeURL', side_effect=spy2):
                    _configure_spoilers(self.win, setting=setting, blur_resume=blur_resume)
                    self.win.sectionHubs[None] = rows(cw_hub2)

                    self.win.showHubs(HOME)

                    row_thumb = self.win.hubControls[0][0].thumbnailImage
                    self.assertEqual(self.win.props['hub.display.400'], 'ar16x9')
                    self.assertIn(f'/Items/{self.EP_ID}/Images/Primary?', row_thumb)
                    self.assertIn('tag=ep-thumb-tag', row_thumb)
                    self.assertEqual('blur=' in row_thumb, blur_resume)
                    # wideArt() runs after createEpisodeListItem(), so the final transcode call is the wide tile image
                    self.assertEqual(recorded2[-1][0], f'/Items/{self.EP_ID}/Images/Primary?tag=ep-thumb-tag')
                    self.assertEqual(recorded2[-1][1].get('blur'), expected_blur)
                    self.assertIs(ep2._noSpoilers, True)

    def test_jellyfin_library_continue_watching_without_use_thumb_falls_back_to_show_backdrop(self):
        with mock.patch.object(util.addonSettings, 'continueUseThumb', False, create=True):
            _server, cw_hub, ep = self._library_continue_watching_hub(position_seconds=0)
            grid = _wide_grid(cw_hub)

            grid_thumb = grid.thumbFor(ep)

            self.assertIn(f'/Items/{self.SERIES_ID}/Images/Backdrop?', grid_thumb)
            self.assertIn('tag=show-bg-tag', grid_thumb)
            self.assertNotIn('Primary', grid_thumb)
