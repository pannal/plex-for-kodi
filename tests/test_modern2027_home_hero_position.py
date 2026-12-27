"""
Where Modern (2027) Home's hero (the focused item's logo or title, meta row and summary) sits above its rows.

On library Recommended views, section tabs (id=320) sit in the 125px header above the hero in both Modern (2027)
and Compact, so the hero must clear the tab bar. When section tabs are hidden (Home root, pinned views, empty
libraries: Window.Property(hide.section_tabs) non-empty), the hero slides up to centre between the top of the
screen and the rows.
"""

import copy
import shutil
import tempfile
import unittest
from unittest import mock
from xml.etree import ElementTree as ET

from tests.base import KodiTestCase, make_engine

TAB_BAR = 125  # the clock, wordmark and section tabs' header at 16:9
HIDE_TABS_COND = "!String.IsEmpty(Window.Property(hide.section_tabs))"
RESOLUTIONS = (
    ((1920, 1080), 1.0),
    ((1920, 1200), 0.9),  # 16:10 vertical aspect ratio scale
)


def num(element, tag):
    return float(element.findtext(tag) or 0)


def rendered_height(element):
    """Visual height on screen, accounting for non-16:9 conditional text zoom."""
    h = num(element, "height")
    for anim in element.findall("animation"):
        if anim.get("effect") == "zoom" and anim.text == "Conditional" and anim.get("condition") == "true":
            end = (anim.get("end") or "").strip()
            parts = [p.strip() for p in end.split(",")]
            scale_y = float(parts[-1]) / 100.0 if parts and parts[-1] else 1.0
            h *= scale_y
    return h


class HomeHeroPositionTest(KodiTestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        cls._tmpdir = tempfile.mkdtemp(prefix="um4k-home-hero-")
        engine = make_engine(cls._tmpdir)
        cls.windows = {}
        for theme in ("modern-2027", "modern-2027-compact"):
            for resolution, _ in RESOLUTIONS:
                context = copy.deepcopy(TEMPLATE_CONTEXTS)
                if resolution != (1920, 1080):
                    context["core"]["resolution"] = resolution
                    context["core"]["needs_scaling"] = True
                data = prepare_template_data(theme, context)
                engine.prepare_loader(
                    [engine.custom_template_dir]
                    + engine.theme_dirs(theme)
                    + [engine.template_dir]
                )
                cls.windows[(theme, resolution)] = ET.fromstring(
                    engine.compile("script-plex-home.xml.tpl", data)
                )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls._tmpdir, ignore_errors=True)

    def hide_tabs_slide_y(self, element):
        """Vertical offset applied when Window.Property(hide.section_tabs) is set."""
        offset = 0.0
        for anim in element.findall("animation"):
            if (
                anim.get("effect") == "slide"
                and anim.text == "Conditional"
                and anim.get("condition") == HIDE_TABS_COND
            ):
                self.assertEqual(anim.get("time"), "0")
                dx, dy = anim.get("end", "0,0").split(",")
                self.assertAlmostEqual(float(dx), 0.0)
                offset += float(dy)
        return offset

    def tab_strip_bottom(self, window):
        """Bottom y of the visible section-tabs strip (id=320) when tabs are shown."""
        tab_list = window.find(".//control[@id='320']")
        self.assertIsNotNone(tab_list)
        self.assertEqual(
            tab_list.findtext("visible"),
            "String.IsEmpty(Window.Property(hide.section_tabs))",
        )
        strip = next(
            c
            for c in window.iter("control")
            if c.get("type") == "grouplist"
            and c.findtext("visible") == "Control.IsVisible(320)"
        )
        return num(strip, "posy") + num(strip, "height")

    def layout(self, theme, resolution=(1920, 1080), tabs_hidden=False):
        """(hero top, hero bottom, rows top) on screen for the requested tab state."""
        window = self.windows[(theme, resolution)]
        hero = window.find(".//control[@id='9100']")
        rows = window.find(".//control[@id='50']")
        self.assertIsNotNone(hero)
        self.assertIsNotNone(rows)
        hero_top = num(hero, "posy") + (
            self.hide_tabs_slide_y(hero) if tabs_hidden else 0.0
        )
        rows_top = num(rows, "posy") + (
            self.hide_tabs_slide_y(rows) if tabs_hidden else 0.0
        )
        block = max(
            num(child, "posy") + rendered_height(child)
            for child in hero.findall("control")
        )
        return hero_top, hero_top + block, rows_top

    def test_full_hero_stays_below_section_tabs_when_tabs_are_shown(self):
        for resolution, scale in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                window = self.windows[("modern-2027", resolution)]
                tabs_bottom = self.tab_strip_bottom(window)
                top, bottom, rows = self.layout(
                    "modern-2027", resolution=resolution, tabs_hidden=False
                )
                self.assertGreaterEqual(top, tabs_bottom)
                self.assertGreaterEqual(top, TAB_BAR * scale)
                self.assertAlmostEqual(top, 125 * scale, places=2)
                self.assertLessEqual(bottom, rows)

    def test_full_hero_slides_up_and_centres_when_tabs_are_hidden(self):
        for resolution, scale in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                top_shown, _, _ = self.layout(
                    "modern-2027", resolution=resolution, tabs_hidden=False
                )
                top, bottom, rows = self.layout(
                    "modern-2027", resolution=resolution, tabs_hidden=True
                )
                self.assertLess(top, top_shown)
                self.assertAlmostEqual(top, 85 * scale, places=2)
                self.assertLess(top, TAB_BAR * scale)
                self.assertAlmostEqual(rows, 486 * scale, places=2)
                self.assertLessEqual(abs(top - (rows - bottom)), 1.0)

    def test_compact_hero_stays_below_section_tabs_when_tabs_are_shown(self):
        for resolution, scale in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                window = self.windows[("modern-2027-compact", resolution)]
                tabs_bottom = self.tab_strip_bottom(window)
                top, bottom, rows = self.layout(
                    "modern-2027-compact", resolution=resolution, tabs_hidden=False
                )
                self.assertGreaterEqual(top, tabs_bottom)
                self.assertGreaterEqual(top, TAB_BAR * scale)
                self.assertLessEqual(bottom, rows)
                self.assertLessEqual(
                    abs((top - TAB_BAR * scale) - (rows - bottom)), 2.0
                )

    def test_compact_hero_slides_up_when_tabs_are_hidden(self):
        for resolution, scale in RESOLUTIONS:
            with self.subTest(resolution=resolution):
                top, bottom, rows = self.layout(
                    "modern-2027-compact", resolution=resolution, tabs_hidden=True
                )
                self.assertGreater(top, 0)
                self.assertLess(top, TAB_BAR * scale)
                self.assertAlmostEqual(rows, 316 * scale, places=2)
                self.assertLessEqual(bottom, rows)
                self.assertLessEqual(abs(top - (rows - bottom)), 3.0)

    def test_16_10_vscale_scales_hero_positions_and_tab_slides(self):
        for theme in ("modern-2027", "modern-2027-compact"):
            for tabs_hidden in (False, True):
                with self.subTest(theme=theme, tabs_hidden=tabs_hidden):
                    top_16_9, bottom_16_9, rows_16_9 = self.layout(
                        theme, resolution=(1920, 1080), tabs_hidden=tabs_hidden
                    )
                    top_16_10, bottom_16_10, rows_16_10 = self.layout(
                        theme, resolution=(1920, 1200), tabs_hidden=tabs_hidden
                    )
                    self.assertAlmostEqual(top_16_10, top_16_9 * 0.9, places=2)
                    self.assertAlmostEqual(bottom_16_10, bottom_16_9 * 0.9, places=2)
                    self.assertAlmostEqual(rows_16_10, rows_16_9 * 0.9, places=2)

    def test_theme_version_rebuilds_templates_from_179(self):
        from lib import panel_texture, skin_fonts
        from lib.templating import render

        font_map_key = skin_fonts.render_key({}, {})
        settings = {
            "theme_version": 179,
            "panel_dither": panel_texture.CLASSIC,
            "last_resolution": "x".join(map(str, render.DISPLAY_RESOLUTION)),
            "last_template_theme": "modern-2027",
            "skin_font_map": font_map_key,
        }
        engine = mock.Mock(initialized=True, target_dir="/nowhere")
        engine.templates_for.return_value = []
        engine.loader.cache = {}
        with mock.patch.object(render, "engine", engine), mock.patch.object(
            render, "getSetting", side_effect=lambda k, d=None: settings.get(k, d)
        ), mock.patch.object(
            render, "setSetting", side_effect=settings.__setitem__
        ), mock.patch.object(
            render, "fast_glob", return_value=[]
        ), mock.patch.object(
            render, "ProgressDialog", mock.MagicMock()
        ), mock.patch.object(
            render.xbmcvfs, "exists", return_value=False
        ), mock.patch.object(
            render.addonSettings, "alwaysCompileTemplates", False
        ), mock.patch.object(
            render.addonSettings, "cacheTemplates", True
        ), mock.patch.object(
            panel_texture, "mode", return_value=panel_texture.CLASSIC
        ), mock.patch.object(
            skin_fonts, "load_active", return_value=({}, {})
        ):
            render.render_templates("modern-2027")
        self.assertTrue(engine.apply.called)
        self.assertGreater(settings["theme_version"], 179)


if __name__ == "__main__":
    unittest.main()
