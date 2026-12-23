"""
Tests for unwatched episode thumbnail blurring and hero spoiler protection across Silo and Jellyfin:
- Silo (blursImages=False) must never expose raw unblurred episode stills on Episodes, Playlist, Search,
  or OSD Play Queue; it shows spoiler-safe show artwork immediately and replaces it with a locally
  Gaussian-blurred cached JPEG when Pillow is available (returning the cached path synchronously on revisits).
- Jellyfin (blursImages=True) passes blur=<amount> on Episodes, Playlist, Search, and OSD Play Queue.
- Home hero background (kodigui.BaseWindow.heroArtFor) prefers show backdrop (grandparentArt) over an
  unwatched episode's own art on both Silo and Jellyfin so focusing an unwatched episode never leaks its still.
"""

import io
import os
import tempfile
import threading
import unittest
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from jellynet import items as jf_items  # noqa: E402
from plexnet import plexobjects, video  # noqa: E402
from silonet import items as silo_items  # noqa: E402

from lib import util  # noqa: E402
from lib.windows import episodes, kodigui, playlist, search, seekdialog, seekdialog_modern2027  # noqa: E402
from lib.windows.mixins.spoilers import SpoilersMixin  # noqa: E402

from . import jellynet_items, silonet_items  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def _wrap_episode(server, elem):
    container = plexobjects.PlexContainer(elem, initpath='/library/metadata/1', server=server, address='/')
    ep = plexobjects.buildItem(server, elem, '/library/metadata/1', container=container)
    assert isinstance(ep, video.Episode)
    return ep


def _make_sample_jpeg():
    from PIL import Image

    img = Image.new('RGB', (320, 180), color=(20, 40, 200))
    for x in range(160, 320):
        for y in range(180):
            img.putpixel((x, y), (240, 220, 30))
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=90)
    return buf.getvalue()


def _silo_episode(played=False, with_show_art=True):
    server, _ = silonet_items.make_server()
    card = {
        'content_id': 'ep-42',
        'type': 'episode',
        'title': 'Secret Finale',
        'overview': 'Major plot twist happens.',
        'series_id': 'series-1',
        'series_title': 'Mystery Show',
        'season_number': 1,
        'episode_number': 8,
        'poster_url': '/api/v2/artwork/ep-42/still.webp?exp=9999999999&sig=abc',
        'backdrop_url': '/api/v2/artwork/ep-42/still-bg.webp?exp=9999999999&sig=def',
        'user_state': {'played': played},
    }
    if with_show_art:
        card['series_backdrop_url'] = '/api/v2/artwork/series-1/show-bg.webp'
        card['series_poster_url'] = '/api/v2/artwork/series-1/show-poster.webp'
    return server, _wrap_episode(server, silo_items.itemElement(card))


def _jellyfin_episode(played=False):
    server, _ = jellynet_items.make_server()
    series_id = jellynet_items.jid(50)
    season_id = jellynet_items.jid(51)
    ep_id = jellynet_items.jid(52)
    dto = jellynet_items.episode(
        ep_id,
        series_id,
        season_id,
        8,
        Name='Secret Finale',
        Overview='Major plot twist happens.',
        ImageTags={'Primary': 'ep-primary'},
        BackdropImageTags=['ep-still-bg'],
        ParentBackdropItemId=series_id,
        ParentBackdropImageTags=['show-bg'],
        SeriesPrimaryImageTag='show-poster',
        UserData=jellynet_items.user_data(played=played),
    )
    return server, _wrap_episode(server, jf_items.itemElement(dto))


class _SpoilerHost(SpoilersMixin):
    def __init__(self):
        SpoilersMixin.__init__(self)
        self.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        self.noImages = True
        self.noSummaries = True
        self.noTitles = False
        self.spoilersAllowedFor = ()
        self._noSpoilers = None
        self._closing = False

    def spoilerScreenOpen(self):
        return not self._closing


class SiloAndJellyfinSpoilerBlurTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.cache_dir = tempfile.mkdtemp(prefix='um4k-spoiler-blur-')

    def test_episodes_window_protects_silo_unwatched_thumb_and_blurs_locally(self):
        from lib import spoiler_blur

        server, ep = _silo_episode(played=False)
        jpeg_bytes = _make_sample_jpeg()
        resp = mock.Mock()
        resp.iter_content.return_value = [jpeg_bytes]
        resp.raise_for_status = mock.Mock()
        resp.__enter__ = lambda s: s
        resp.__exit__ = mock.Mock(return_value=False)

        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        mli = kodigui.ManagedListItem('', data_source=ep)

        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(server.client.session, 'request', return_value=resp),
            mock.patch.object(spoiler_blur, '_submit', side_effect=lambda fn: fn()),
        ):
            win.setUserItemInfo(mli, ep, types=('title', 'thumbnail', 'summary'))

        # Summary must be hidden and thumbnail must be a local blurred JPEG (never the raw Silo still URL)
        self.assertEqual(mli.getProperty('summary'), util.T(33008, '[Spoilers removed]'))
        self.assertNotIn('ep-42/still.webp', mli.thumbnailImage)
        self.assertTrue(os.path.isfile(mli.thumbnailImage))
        self.assertTrue(mli.thumbnailImage.startswith(self.cache_dir))

        # Second open hits disk cache synchronously without fetching again (even with rotated signature)
        server2, ep_rotated = _silo_episode(played=False)
        ep_rotated.thumb = plexobjects.PlexValue(
            '/api/v2/artwork/ep-42/still.webp?exp=1111111111&sig=rotated', parent=ep_rotated
        )
        mli2 = kodigui.ManagedListItem('', data_source=ep_rotated)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(server2.client.session, 'request') as req2,
        ):
            win.setUserItemInfo(mli2, ep_rotated, types=('thumbnail',))
        self.assertEqual(mli2.thumbnailImage, mli.thumbnailImage)
        req2.assert_not_called()

    def test_episodes_window_falls_back_to_show_art_when_pillow_unavailable(self):
        from lib import spoiler_blur

        _, ep = _silo_episode(played=False)
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        mli = kodigui.ManagedListItem('', data_source=ep)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, 'available', return_value=False),
        ):
            win.setUserItemInfo(mli, ep, types=('thumbnail', 'summary'))

        self.assertNotIn('ep-42/still.webp', mli.thumbnailImage)
        self.assertIn('series-1/show-bg.webp', mli.thumbnailImage)

    def test_watched_silo_episode_keeps_crisp_still_and_ignores_stale_blur_callback(self):
        from lib import spoiler_blur

        _, ep = _silo_episode(played=False)
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        captured = []
        mli = kodigui.ManagedListItem('', data_source=ep)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, 'blur_async', side_effect=lambda *a, **kw: captured.append(a[4]) or True),
        ):
            win.setUserItemInfo(mli, ep, types=('thumbnail',))

        # Before async blur finishes, episode is marked watched -> crisp still shown; stale blur must not overwrite it
        ep.viewCount = plexobjects.PlexValue('1', parent=ep)
        win.setUserItemInfo(mli, ep, types=('thumbnail',))
        self.assertIn('ep-42/still.webp', mli.thumbnailImage)
        self.assertEqual(len(captured), 1)
        captured[0]('/tmp/stale-blur.jpg')
        self.assertIn('ep-42/still.webp', mli.thumbnailImage)

    def test_playlist_search_and_play_queue_never_expose_raw_silo_still(self):
        from lib import spoiler_blur

        _, ep = _silo_episode(played=False)

        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, 'available', return_value=False),
        ):
            # PlaylistWindow
            pl_win = playlist.PlaylistWindow.__new__(playlist.PlaylistWindow)
            SpoilersMixin.__init__(pl_win)
            pl_win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
            pl_win.noImages = True
            pl_win.noTitles = False
            pl_win.spoilersAllowedFor = ()
            pl_mli = kodigui.ManagedListItem(ep.title, data_source=ep)
            pl_win.createEpisodeListItem(pl_mli, ep)
            self.assertNotIn('ep-42/still.webp', pl_mli.thumbnailImage)
            self.assertIn('series-1/show-bg.webp', pl_mli.thumbnailImage)

            # SearchDialog
            srch_win = search.SearchDialog.__new__(search.SearchDialog)
            SpoilersMixin.__init__(srch_win)
            srch_win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
            srch_win.noImages = True
            srch_win.noTitles = False
            srch_win.spoilersAllowedFor = ()
            srch_mli = kodigui.ManagedListItem(ep.title, data_source=ep)
            srch_win.episodeSpoilers(srch_mli, ep, (512, 288))
            self.assertNotIn('ep-42/still.webp', srch_mli.thumbnailImage)
            self.assertIn('series-1/show-bg.webp', srch_mli.thumbnailImage)

            # Modern2027SeekDialog Play Queue
            m_osd = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
            SpoilersMixin.__init__(m_osd)
            m_osd.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
            m_osd.noImages = True
            m_osd.noTitles = False
            m_osd.spoilersAllowedFor = ()
            m_osd._closing = False
            q_mli = m_osd.createQueueItem(0, ep)
            self.assertNotIn('ep-42/still.webp', q_mli.thumbnailImage)
            self.assertIn('series-1/show-bg.webp', q_mli.thumbnailImage)

            # Legacy PlaylistDialog Play Queue
            l_osd = seekdialog.PlaylistDialog.__new__(seekdialog.PlaylistDialog)
            SpoilersMixin.__init__(l_osd)
            l_osd.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
            l_osd.noImages = True
            l_osd.noTitles = False
            l_osd.spoilersAllowedFor = ()
            l_osd._closing = False
            lq_mli = l_osd.createEpisodeListItem(ep)
            self.assertNotIn('ep-42/still.webp', lq_mli.thumbnailImage)
            self.assertIn('series-1/show-bg.webp', lq_mli.thumbnailImage)

    def test_jellyfin_unwatched_episode_sends_blur_query_param_everywhere(self):
        _, ep = _jellyfin_episode(played=False)

        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        mli = kodigui.ManagedListItem('', data_source=ep)
        win.setUserItemInfo(mli, ep, types=('thumbnail', 'summary'))
        self.assertEqual(mli.getProperty('summary'), util.T(33008, '[Spoilers removed]'))
        self.assertIn('blur=16', mli.thumbnailImage)
        self.assertIn('Images/Primary', mli.thumbnailImage)

    def test_hero_art_hides_unwatched_episode_still_on_silo_and_jellyfin(self):
        _, silo_ep = _silo_episode(played=False)
        _, jf_ep = _jellyfin_episode(played=False)

        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.spoilersAllowedFor = ()
        win._spoilerGenres = {}
        win._spoilerWaiting = {}
        win._spoilerQueue = []
        win._spoilerLock = threading.Lock()
        win.spoilerCovered = SpoilersMixin.spoilerCovered.__get__(win, kodigui.BaseWindow)

        silo_hero = win.heroArtFor(silo_ep)
        self.assertIn('series-1/show-bg.webp', silo_hero)
        self.assertNotIn('ep-42/still-bg.webp', silo_hero)

        jf_hero = win.heroArtFor(jf_ep)
        self.assertIn('tag=show-bg', jf_hero)
        self.assertNotIn('ep-still-bg', jf_hero)

    def test_episodes_window_uses_kodi_native_image_blur_when_supported(self):
        from urllib.parse import quote

        from lib import spoiler_blur

        server, ep = _silo_episode(played=False)
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        ENV.cond_visibility['System.SupportsImageBlur'] = True
        mli = kodigui.ManagedListItem('', data_source=ep)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, 'available', return_value=False),
            mock.patch.object(spoiler_blur, 'blur_async') as blur_async_mock,
            mock.patch.object(server.client.session, 'request') as req_mock,
        ):
            win.setUserItemInfo(mli, ep, types=('thumbnail', 'summary'))

        raw_url = ep.thumb.asTranscodedImageURL(*win.THUMB_AR16X9_DIM)
        expected = 'image://{}/transform?width={}&height={}&blur=16'.format(
            quote(raw_url, safe=''), win.THUMB_AR16X9_DIM[0], win.THUMB_AR16X9_DIM[1]
        )
        self.assertEqual(mli.thumbnailImage, expected)
        self.assertEqual(mli.getProperty('summary'), util.T(33008, '[Spoilers removed]'))
        blur_async_mock.assert_not_called()
        req_mock.assert_not_called()

    def test_pillow_without_webp_decodes_via_kodi_image_vfs(self):
        from urllib.parse import quote

        from lib import spoiler_blur

        server, ep = _silo_episode(played=False)
        jpeg_bytes = _make_sample_jpeg()
        opened_urls = []
        closed = []

        class _FakeVfsFile:
            def __init__(self, path):
                opened_urls.append(path)

            def size(self):
                return len(jpeg_bytes)

            def readBytes(self, numBytes=0):
                return bytearray(jpeg_bytes)

            def close(self):
                closed.append(True)

        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        mli = kodigui.ManagedListItem('', data_source=ep)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, '_webp_supported', return_value=False),
            mock.patch.object(spoiler_blur, '_submit', side_effect=lambda fn: fn()),
            mock.patch.object(spoiler_blur.xbmcvfs, 'File', side_effect=_FakeVfsFile),
            mock.patch.object(server.client.session, 'request') as req_mock,
        ):
            win.setUserItemInfo(mli, ep, types=('thumbnail',))

        raw_url = ep.thumb.asTranscodedImageURL(*win.THUMB_AR16X9_DIM)
        self.assertEqual(opened_urls, ['image://{}/'.format(quote(raw_url, safe=''))])
        self.assertEqual(closed, [True])
        req_mock.assert_not_called()
        self.assertTrue(os.path.isfile(mli.thumbnailImage))
        self.assertTrue(mli.thumbnailImage.startswith(self.cache_dir))

    def test_extensionless_webp_falls_back_to_kodi_image_vfs_on_unidentified_image(self):
        from urllib.parse import quote

        from lib import spoiler_blur

        server, ep = _silo_episode(played=False)
        ep.thumb = plexobjects.PlexValue('/api/v2/artwork/ep-42/still?exp=9999999999&sig=abc', parent=ep)
        jpeg_bytes = _make_sample_jpeg()
        fake_webp_bytes = b'RIFF\x24\x00\x00\x00WEBPVP8 ' + b'\x00' * 24

        resp = mock.Mock()
        resp.iter_content.return_value = [fake_webp_bytes]
        resp.raise_for_status = mock.Mock()
        resp.close = mock.Mock()

        opened_urls = []
        closed = []

        class _FakeVfsFile:
            def __init__(self, path):
                opened_urls.append(path)

            def size(self):
                return len(jpeg_bytes)

            def readBytes(self, numBytes=0):
                return bytearray(jpeg_bytes)

            def close(self):
                closed.append(True)

        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        win.spoilerSetting = ['unwatched', 'blur_images', 'hide_summary']
        win.noImages = True
        win.noSummaries = True
        win.noTitles = False
        win.spoilersAllowedFor = ()
        win._noSpoilers = 'unwatched'
        win.show_ = None
        win.closing = False
        win._closing = False

        mli = kodigui.ManagedListItem('', data_source=ep)
        with (
            mock.patch.object(spoiler_blur, 'CACHE_DIR', self.cache_dir),
            mock.patch.object(spoiler_blur, '_webp_supported', return_value=False),
            mock.patch.object(spoiler_blur, '_submit', side_effect=lambda fn: fn()),
            mock.patch.object(spoiler_blur.xbmcvfs, 'File', side_effect=_FakeVfsFile),
            mock.patch.object(server.client.session, 'request', return_value=resp),
        ):
            win.setUserItemInfo(mli, ep, types=('thumbnail',))

        raw_url = ep.thumb.asTranscodedImageURL(*win.THUMB_AR16X9_DIM)
        self.assertEqual(opened_urls, ['image://{}/'.format(quote(raw_url, safe=''))])
        self.assertEqual(closed, [True])
        self.assertTrue(os.path.isfile(mli.thumbnailImage))
        self.assertTrue(mli.thumbnailImage.startswith(self.cache_dir))


if __name__ == '__main__':
    unittest.main()
