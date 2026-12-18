"""
Continue Watching poster art (FEAT-01) and 404 fanart poster fallback (BUG-11):
- cw_use_posters (default Off) forces Continue Watching hubs across Plex, Watchlist, Jellyfin, and Silo to render
  as vertical posters ('poster', ar16x9=False, with_art=False) without affecting non-CW wide rows like Next Up.
- Toggling cw_use_posters redraws Home's held rows (immediately when active, or via _redrawRowStyleOnReinit on
  reinit) including Plex rows without cardShape.
- When wideArt() picks fanart for a wide tile, thumb.poster_fallback publishes the item's distinct poster artwork
  at THUMB_AR16X9_DIM while strictly protecting unwatched episode thumbnails from spoiler leaks.
- Compiled modern-2027 16:9 card art layers static placeholder, then thumb.poster_fallback (aspectratio=scale,
  gated on !String.IsEmpty(ListItem.Property(thumb.poster_fallback))), then primary ListItem.Thumb on top.
"""

import os
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from jellynet import items as jf_items
from plexnet import plexapp, plexobjects, video
from silonet import items as silo_items

from lib import util
from lib.windows import home, kodigui, see_more, settings

from . import REPO_ROOT, jellynet_items, silonet_items
from .base import LANGUAGE_DIR, KodiTestCase, make_engine
from .home_fixture import FILMS, HOME, Hub, Item, RowsTestCase, Value, film, rows
from .test_modern2027_see_more import gridWindow


def _make_image(name):
    def transcode(w, h, **kwargs):
        blur = kwargs.get("blur")
        suffix = f"?blur={blur}" if blur else ""
        return f"image://{name}/{w}x{h}{suffix}"

    return SimpleNamespace(asTranscodedImageURL=transcode, __str__=lambda self: name)


class _EmptyImage:
    def __bool__(self):
        return False

    def asTranscodedImageURL(self, w, h, **kwargs):
        return ""


def _empty_image():
    return _EmptyImage()


def _movie_with_art(n, art_name="art-1", thumb_name="poster-1"):
    item = film(n)
    item.TYPE = "movie"
    item.defaultArt = _make_image(art_name) if art_name else _empty_image()
    item.art = item.defaultArt
    item.defaultThumb = _make_image(thumb_name) if thumb_name else _empty_image()
    item.thumb = item.defaultThumb
    return item


def _wrap_episode(server, elem):
    container = plexobjects.PlexContainer(
        elem, initpath="/hubs", server=server, address="/hubs"
    )
    ep = plexobjects.buildItem(server, elem, "/hubs", container=container)
    assert isinstance(ep, video.Episode)
    return ep


class CwUsePostersSettingTest(KodiTestCase):
    def test_setting_defined_in_settings_xml_and_strings_po(self):
        root = ET.parse(os.path.join(REPO_ROOT, "resources", "settings.xml")).getroot()
        setting_el = root.find(".//setting[@id='cw_use_posters']")
        self.assertIsNotNone(
            setting_el, "cw_use_posters missing from resources/settings.xml"
        )
        self.assertEqual(setting_el.get("type"), "boolean")
        self.assertEqual(setting_el.findtext("default"), "false")

        label_id = int(setting_el.get("label"))
        self.assertTrue(
            35630 <= label_id <= 35639, "label id must be in reserved block 35630-35639"
        )

        with open(
            os.path.join(LANGUAGE_DIR, "resource.language.en_gb", "strings.po"),
            encoding="utf-8",
        ) as fp:
            po_text = fp.read()
        self.assertIn(f'msgctxt "#{label_id}"', po_text)
        self.assertIn('msgid "Use cover art on Continue Watching"', po_text)

    def test_setting_registered_in_settings_window_with_false_default(self):
        all_settings = [
            s
            for _label, items in settings.Settings.SETTINGS.values()
            for s in items
            if hasattr(s, "ID")
        ]
        cw_setting = next((s for s in all_settings if s.ID == "cw_use_posters"), None)
        self.assertIsNotNone(
            cw_setting, "cw_use_posters missing from lib/windows/settings.py"
        )
        self.assertIs(cw_setting.default, False)
        self.assertIs(util.DEFAULT_SETTINGS.get("cw_use_posters"), False)


class ContinueWatchingPostersDisplayTest(RowsTestCase):
    def _jellyfin_cw_hub(self, identifier="continueWatching"):
        hub = Hub(identifier, "Continue Watching", [_movie_with_art(1)])
        hub.cardShape = "ar16x9"
        hub.type = "mixed"
        return hub

    def _silo_cw_hub(self):
        hub = Hub("continueWatching", "Continue Watching", [_movie_with_art(1)])
        hub.cardShape = "ar16x9"
        hub.type = "mixed"
        return hub

    def _plex_home_continue_hub(self):
        ep = Item(
            type="episode",
            TYPE="episode",
            ratingKey="10",
            title="Pilot",
            grandparentTitle="Andor",
            index=Value("1"),
            parentIndex=Value("1"),
            isWatched=False,
            isPlayed=False,
            art=_make_image("ep-art"),
            defaultArt=_make_image("ep-art"),
            thumb=_make_image("ep-thumb"),
            grandparentArt=_make_image("show-art"),
            defaultThumb=_make_image("season-poster"),
            viewOffset=Value("1000"),
            duration=Value("2700000"),
        )
        hub = Hub("home.continue", "Continue Watching", [ep])
        hub.type = "episode"
        return hub

    def test_default_off_preserves_existing_display_types_and_flags(self):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")

        plex_cw = self._plex_home_continue_hub()
        jf_home_cw = self._jellyfin_cw_hub("continueWatching")
        jf_lib_cw = self._jellyfin_cw_hub("jellyfin.lib1.continue_watching")
        silo_cw = self._silo_cw_hub()

        for hub in (plex_cw, jf_home_cw, jf_lib_cw, silo_cw):
            with self.subTest(hub=hub.hubIdentifier):
                self.assertEqual(
                    self.win.getHubDisplayType(hub, hub.hubIdentifier), "ar16x9"
                )
                flags = self.win.getHubRenderFlags(hub, hub.hubIdentifier)
                self.assertTrue(flags["ar16x9"])
                self.assertTrue(flags["with_art"])

    def test_enabled_forces_all_continue_watching_hubs_to_poster(self):
        util.setSetting("cw_use_posters", True)
        util.setSetting("row_style", "server")

        cases = (
            (self._plex_home_continue_hub(), True),
            (Hub("continueWatching", "Continue Watching", [_movie_with_art(1)]), True),
            (
                Hub(
                    "watchlist.continueWatching",
                    "Continue Watching",
                    [_movie_with_art(1)],
                ),
                False,
            ),
            (self._jellyfin_cw_hub("continueWatching"), True),
            (self._jellyfin_cw_hub("jellyfin.lib1.continue_watching"), True),
            (self._silo_cw_hub(), True),
        )
        for hub, expected_progress in cases:
            with self.subTest(hub=hub.hubIdentifier):
                self.assertEqual(
                    self.win.getHubDisplayType(hub, hub.hubIdentifier), "poster"
                )
                flags = self.win.getHubRenderFlags(hub, hub.hubIdentifier)
                self.assertFalse(flags["ar16x9"])
                self.assertFalse(flags["with_art"])
                self.assertEqual(flags["with_progress"], expected_progress)

    def test_enabled_leaves_non_continue_watching_wide_rows_unchanged(self):
        util.setSetting("cw_use_posters", True)
        util.setSetting("row_style", "server")

        jf_nextup = Hub("jellyfin.home.nextup", "Next Up", [_movie_with_art(1)])
        jf_nextup.cardShape = "ar16x9"
        silo_nextup = Hub("silo.4.next_up", "Next Up", [_movie_with_art(2)])
        silo_nextup.cardShape = "ar16x9"
        plex_videos = Hub("home.videos.recent", "Videos", [_movie_with_art(3)])

        for hub in (jf_nextup, silo_nextup, plex_videos):
            with self.subTest(hub=hub.hubIdentifier):
                self.assertEqual(
                    self.win.getHubDisplayType(hub, hub.hubIdentifier), "ar16x9"
                )
                flags = self.win.getHubRenderFlags(hub, hub.hubIdentifier)
                self.assertTrue(flags["ar16x9"])
                self.assertTrue(flags["with_art"])

    def test_changing_cw_use_posters_triggers_redraw_on_reinit_for_plex_and_jellyfin(
        self,
    ):
        for label, make_hub in (
            ("plex", self._plex_home_continue_hub),
            (
                "jellyfin",
                lambda: self._jellyfin_cw_hub("jellyfin.lib1.continue_watching"),
            ),
        ):
            with self.subTest(server=label):
                util.setSetting("cw_use_posters", False)
                util.setSetting("row_style", "server")
                self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = (
                    False
                )
                self.win._goRootHoldUntil = 0
                self.win._applyTheme = False
                self.win._reloadOnReinit = False
                self.win._odHubsDirty = False
                self.win._redrawRowStyleOnReinit = False
                self.win.go_root = False
                self.win.lastSection = HOME
                self.win.lastFocusID = 400
                self.win.hubFocusIndexes = (0, 1, 2)
                self.win.storeLastBG = mock.Mock()
                self.win.sectionHubs[None] = rows(make_hub())
                self.win.showHubs(HOME)

                self.assertEqual(self.win.props["hub.display.400"], "ar16x9")

                # Inactive Home (e.g. Settings open as a separate window): defers redraw via _redrawRowStyleOnReinit
                util.setSetting("cw_use_posters", True)
                with mock.patch.object(kodigui.BaseFunctions, "lastWinID", 13002):
                    self.win.onRowStyleChanged()

                self.assertTrue(self.win._redrawRowStyleOnReinit)
                self.assertEqual(self.win.props["hub.display.400"], "ar16x9")

                with mock.patch.object(
                    home.player, "PLAYER", SimpleNamespace(bgmPlaying=False)
                ):
                    self.win.onReInit()

                self.assertFalse(self.win._redrawRowStyleOnReinit)
                self.assertEqual(self.win.props["hub.display.400"], "poster")
                self.assertEqual(self.fetches(), [])

    def test_changing_cw_use_posters_redraws_library_with_imported_home_continue_row(
        self,
    ):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")
        self.win._shuttingDown = self.win._closing = self.win._ignoreReInit = False
        self.win._goRootHoldUntil = 0
        self.win._applyTheme = False
        self.win._reloadOnReinit = False
        self.win._odHubsDirty = False
        self.win._redrawRowStyleOnReinit = False
        self.win.go_root = False
        self.win.lastSection = FILMS
        self.win.lastFocusID = 400
        self.win.hubFocusIndexes = (0, 1, 2)
        self.win.storeLastBG = mock.Mock()

        native_recent = Hub(
            "movie.recentlyadded", "Recently Added", [_movie_with_art(2)]
        )
        native_recent.type = "movie"
        self.win.sectionHubs[None] = rows(self._plex_home_continue_hub())
        self.win.sectionHubs[FILMS.key] = rows(native_recent, identifier=FILMS.key)
        self.win.hubSettings = {
            FILMS.key: {
                "custom": True,
                "hubs": [
                    {"catalog_id": "home.continue"},
                    {"catalog_id": f"{FILMS.key}:movie.recentlyadded"},
                ],
            }
        }
        self.win.showHubs(FILMS)

        self.assertEqual(self.win.props["hub.display.400"], "ar16x9")
        self.assertEqual(self.win.props["hub.display.401"], "poster")

        # Inactive Home: defers redraw via _redrawRowStyleOnReinit, then redraws imported CW row on reinit
        util.setSetting("cw_use_posters", True)
        with mock.patch.object(kodigui.BaseFunctions, "lastWinID", 13002):
            self.win.onRowStyleChanged()

        self.assertTrue(self.win._redrawRowStyleOnReinit)
        self.assertEqual(self.win.props["hub.display.400"], "ar16x9")

        with mock.patch.object(
            home.player, "PLAYER", SimpleNamespace(bgmPlaying=False)
        ):
            self.win.onReInit()

        self.assertFalse(self.win._redrawRowStyleOnReinit)
        self.assertEqual(self.win.props["hub.display.400"], "poster")
        self.assertEqual(self.win.props["hub.display.401"], "poster")
        self.assertEqual(self.fetches(), [])

    def test_cw_use_posters_signal_is_hooked_and_unhooked(self):
        emitter = SimpleNamespace(on=mock.Mock(), off=mock.Mock())
        with mock.patch.object(plexapp.util.APP, "on") as on_mock, mock.patch.object(
            plexapp.util.APP, "off"
        ) as off_mock, mock.patch.object(
            plexapp, "SERVERMANAGER", emitter
        ), mock.patch.object(
            home.player, "PLAYER", emitter
        ), mock.patch.object(
            util, "MONITOR", emitter
        ):
            self.win.hasRail = True
            self.win.hookSignals()
            self.win.unhookSignals()

        on_mock.assert_any_call("change:cw_use_posters", self.win.onRowStyleChanged)
        off_mock.assert_any_call("change:cw_use_posters", self.win.onRowStyleChanged)


class WideArtPosterFallbackTest(RowsTestCase):
    SERIES_ID = jellynet_items.jid(30)
    SEASON_ID = jellynet_items.jid(31)
    EP_ID = jellynet_items.jid(32)

    def _configure_spoilers(self, win, *, setting=None):
        win.spoilerSetting = list(
            setting
            if setting is not None
            else ["unwatched", "blur_images", "hide_summary"]
        )
        win.noImages = "blur_images" in win.spoilerSetting
        win.noResumeImages = "blur_resume_images" in win.spoilerSetting
        win.noTitles = "no_unwatched_episode_titles" in win.spoilerSetting
        win.spoilersAllowedFor = ()
        win._noSpoilers = None
        return win

    def test_movie_wide_tile_publishes_poster_fallback_when_art_and_thumb_differ(self):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")
        movie = _movie_with_art(1, art_name="movie-art", thumb_name="movie-poster")
        hub = Hub("continueWatching", "Continue Watching", [movie])
        hub.cardShape = "ar16x9"
        self.win.sectionHubs[None] = rows(hub)

        self.win.showHubs(HOME)

        mli = self.win.hubControls[0][0]
        w, h = self.win.THUMB_AR16X9_DIM
        self.assertEqual(mli.thumbnailImage, f"image://movie-art/{w}x{h}")
        self.assertEqual(
            mli.getProperty("thumb.poster_fallback"),
            f"image://movie-poster/{w}x{h}",
        )
        self.assertEqual(
            mli.getProperty("thumb.fallback"),
            "script.plex/thumb_fallbacks/movie16x9.png",
        )

    def test_movie_wide_tile_omits_poster_fallback_when_thumb_missing_or_identical_or_art_missing(
        self,
    ):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")

        no_thumb = _movie_with_art(1, art_name="movie-art", thumb_name=None)
        same_img = film(2)
        same_img.TYPE = "movie"
        no_art = _movie_with_art(3, art_name=None, thumb_name="movie-poster")

        hub = Hub("continueWatching", "Continue Watching", [no_thumb, same_img, no_art])
        hub.cardShape = "ar16x9"
        self.win.sectionHubs[None] = rows(hub)

        self.win.showHubs(HOME)

        for idx, label in ((0, "no-thumb"), (1, "identical"), (2, "no-art")):
            with self.subTest(case=label):
                self.assertEqual(
                    self.win.hubControls[0][idx].getProperty("thumb.poster_fallback"),
                    "",
                )

    def test_unwatched_episode_never_leaks_episode_thumb_into_poster_fallback(self):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")
        server, _ = jellynet_items.make_server()
        # Unwatched episode with show backdrop and episode primary still, but NO season/show poster:
        # defaultThumb falls back to ep.thumb, which MUST NOT be published as thumb.poster_fallback.
        dto = jellynet_items.episode(
            self.EP_ID,
            self.SERIES_ID,
            self.SEASON_ID,
            1,
            ImageTags={"Primary": "ep-secret-still"},
            BackdropImageTags=["ep-backdrop"],
            UserData=jellynet_items.user_data(played=False),
        )
        dto.pop("SeriesPrimaryImageTag", None)
        dto.pop("ParentThumbImageTag", None)
        dto["ParentBackdropItemId"] = self.SERIES_ID
        dto["ParentBackdropImageTags"] = ["show-bg"]
        ep = _wrap_episode(server, jf_items.itemElement(dto))

        self._configure_spoilers(self.win)
        hub = Hub("jellyfin.home.nextup", "Next Up", [ep])
        hub.cardShape = "ar16x9"
        self.win.sectionHubs[None] = rows(hub)

        with mock.patch.object(
            util.addonSettings, "continueUseThumb", False, create=True
        ):
            self.win.showHubs(HOME)

        mli = self.win.hubControls[0][0]
        self.assertIn("show-bg", mli.thumbnailImage)
        self.assertEqual(mli.getProperty("thumb.poster_fallback"), "")
        self.assertNotIn("ep-secret-still", mli.getProperty("thumb.poster_fallback"))

    def test_unwatched_episode_with_show_poster_uses_safe_show_poster_fallback(self):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")
        server, _ = jellynet_items.make_server()
        dto = jellynet_items.episode(
            self.EP_ID,
            self.SERIES_ID,
            self.SEASON_ID,
            1,
            ImageTags={"Primary": "ep-secret-still"},
            BackdropImageTags=["ep-backdrop"],
            SeriesPrimaryImageTag="show-poster-safe",
            UserData=jellynet_items.user_data(played=False),
        )
        dto["ParentBackdropItemId"] = self.SERIES_ID
        dto["ParentBackdropImageTags"] = ["show-bg"]
        ep = _wrap_episode(server, jf_items.itemElement(dto))

        self._configure_spoilers(self.win)
        hub = Hub("jellyfin.home.nextup", "Next Up", [ep])
        hub.cardShape = "ar16x9"
        self.win.sectionHubs[None] = rows(hub)

        with mock.patch.object(
            util.addonSettings, "continueUseThumb", False, create=True
        ):
            self.win.showHubs(HOME)

        mli = self.win.hubControls[0][0]
        self.assertIn("show-bg", mli.thumbnailImage)
        fallback = mli.getProperty("thumb.poster_fallback")
        self.assertIn("show-poster-safe", fallback)
        self.assertNotIn("ep-secret-still", fallback)

    def test_unwatched_resume_episode_with_continue_use_thumb_never_leaks_poster_fallback(
        self,
    ):
        util.setSetting("cw_use_posters", False)
        util.setSetting("row_style", "server")
        server, _ = silonet_items.make_server()
        card = {
            "content_id": "episode-1-1-1",
            "type": "episode",
            "title": "Pilot",
            "series_id": "series-1",
            "series_title": "Harbor Lights",
            "season_number": 1,
            "episode_number": 1,
            "poster_url": "/api/v2/artwork/episode-1-1-1/ep-thumb.x",
            "backdrop_url": "/api/v2/artwork/episode-1-1-1/still-bg.x",
            "series_backdrop_url": "/api/v2/artwork/series-1/show-bg.x",
            "series_poster_url": "/api/v2/artwork/series-1/show-poster.x",
            "user_state": {"played": False},
        }
        ep = _wrap_episode(server, silo_items.itemElement(card))
        self._configure_spoilers(
            self.win, setting=["in_progress", "blur_resume_images"]
        )
        hub = Hub("continueWatching", "Continue Watching", [ep])
        hub.cardShape = "ar16x9"
        self.win.sectionHubs[None] = rows(hub)

        with mock.patch.object(
            util.addonSettings, "continueUseThumb", True, create=True
        ):
            self.win.showHubs(HOME)

        mli = self.win.hubControls[0][0]
        self.assertEqual(
            mli.thumbnailImage,
            silonet_items.BASE + "/api/v2/artwork/series-1/show-bg.x",
        )
        fallback = mli.getProperty("thumb.poster_fallback")
        self.assertEqual(
            fallback, silonet_items.BASE + "/api/v2/artwork/series-1/show-poster.x"
        )
        self.assertNotIn("ep-thumb.x", fallback)

    def test_see_more_ar16x9_grid_sets_and_clears_poster_fallback(self):
        movie = _movie_with_art(1, art_name="grid-art", thumb_name="grid-poster")
        no_art = _movie_with_art(2, art_name=None, thumb_name="grid-poster-2")
        hub = Hub("continueWatching", "Continue Watching", [movie, no_art])
        grid = gridWindow(hub, see_more.Ar16x9GridWindow)
        mli = kodigui.ManagedListItem("")

        grid.fillItem(mli, movie)
        w, h = grid.THUMB_DIM
        self.assertEqual(mli.thumbnailImage, f"image://grid-art/{w}x{h}")
        self.assertEqual(
            mli.getProperty("thumb.poster_fallback"),
            f"image://grid-poster/{w}x{h}",
        )

        # Reusing the same tile for an item without fallback clears the stale property
        grid.fillItem(mli, no_art)
        self.assertEqual(mli.getProperty("thumb.poster_fallback"), "")


class Ar16x9CardArtTemplateLayeringTest(KodiTestCase):
    def _render_modern2027(self, *names):
        tmp = self.mktemp()
        engine = make_engine(tmp)
        engine.apply("modern-2027", lambda at, steps, msg: None)
        out = {}
        for name in names:
            with open(
                os.path.join(tmp, f"script-plex-{name}.xml"), encoding="utf-8"
            ) as fp:
                out[name] = ET.fromstring(fp.read())
        return out

    def _assert_card_art_layer_order(self, parent_group):
        images = [
            el for el in parent_group.findall("control") if el.get("type") == "image"
        ]
        placeholder_idx = None
        poster_fb_idx = None
        primary_with_fb_idx = None
        primary_plain_idx = None

        for idx, img in enumerate(images):
            tex = img.find("texture")
            if tex is None:
                continue
            text = (tex.text or "").strip()
            vis = (img.findtext("visible") or "").strip()
            aspect = img.find("aspectratio")
            if (
                text == "script.plex/masks/ar16x9-mask.png"
                and img.findtext("colordiffuse") == "0AFFFFFF"
            ):
                placeholder_idx = idx
            elif text == "$INFO[ListItem.Property(thumb.poster_fallback)]":
                poster_fb_idx = idx
                self.assertIn(
                    "!String.IsEmpty(ListItem.Property(thumb.poster_fallback))", vis
                )
                self.assertIsNotNone(aspect)
                self.assertEqual((aspect.text or "").strip(), "scale")
                self.assertEqual(
                    tex.get("fallback"), "$INFO[ListItem.Property(thumb.fallback)]"
                )
                self.assertEqual(
                    tex.get("diffuse"), "script.plex/masks/ar16x9-mask.png"
                )
            elif text == "$INFO[ListItem.Thumb]":
                if tex.get("fallback"):
                    primary_with_fb_idx = idx
                    self.assertEqual(
                        vis,
                        "String.IsEmpty(ListItem.Property(thumb.poster_fallback))",
                    )
                else:
                    primary_plain_idx = idx
                    self.assertIn(
                        "!String.IsEmpty(ListItem.Property(thumb.poster_fallback))", vis
                    )
                    self.assertEqual(
                        tex.get("diffuse"), "script.plex/masks/ar16x9-mask.png"
                    )

        self.assertIsNotNone(placeholder_idx, "missing static placeholder layer")
        self.assertIsNotNone(poster_fb_idx, "missing thumb.poster_fallback layer")
        self.assertIsNotNone(
            primary_plain_idx,
            "missing top primary ListItem.Thumb layer without fallback",
        )
        self.assertIsNotNone(
            primary_with_fb_idx,
            "missing primary ListItem.Thumb layer with static fallback",
        )
        self.assertLess(
            placeholder_idx,
            poster_fb_idx,
            "placeholder must render under thumb.poster_fallback",
        )
        self.assertLess(
            poster_fb_idx,
            primary_plain_idx,
            "thumb.poster_fallback must render under primary Thumb",
        )

    def test_compiled_ar16x9_card_art_layers_static_then_poster_fallback_then_primary_thumb(
        self,
    ):
        trees = self._render_modern2027("see_more_ar16x9", "home")

        # 1. see_more_ar16x9 includes ar16x9_card_art.xml.tpl directly
        see_more_groups = [
            g
            for g in trees["see_more_ar16x9"].iter("control")
            if g.get("type") == "group"
            and any(
                (img.findtext("texture") or "").strip()
                == "$INFO[ListItem.Property(thumb.poster_fallback)]"
                for img in g.findall("control")
                if img.get("type") == "image"
            )
        ]
        self.assertTrue(
            see_more_groups,
            "ar16x9_card_art.xml.tpl missing thumb.poster_fallback in see_more_ar16x9",
        )
        for group in see_more_groups:
            self._assert_card_art_layer_order(group)

        # 2. home 16:9 hub itemlayout & focusedlayout also use the layered art stack
        home_groups = [
            g
            for g in trees["home"].iter("control")
            if g.get("type") == "group"
            and any(
                (img.findtext("texture") or "").strip()
                == "$INFO[ListItem.Property(thumb.poster_fallback)]"
                for img in g.findall("control")
                if img.get("type") == "image"
            )
        ]
        self.assertTrue(
            home_groups, "home 16:9 hub layouts missing thumb.poster_fallback"
        )
        for group in home_groups:
            self._assert_card_art_layer_order(group)
