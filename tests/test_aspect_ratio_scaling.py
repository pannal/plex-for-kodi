# coding=utf-8
"""
Non-16:9 aspect ratio scaling across themes (both < 16:9 such as 16:10/4:3 and > 16:9 such as 21:9/32:9).
"""
from __future__ import absolute_import

import copy
import os
from unittest import mock
import xml.etree.ElementTree as ET

from lib import aspectratio, util
from lib.templating.context import TEMPLATE_CONTEXTS
from lib.templating.core import prepare_template_data
from lib.windows import dialog, kodigui, optionsdialog

from .base import KodiTestCase, make_engine


def _compile_window(target, theme, template, resolution, skin_resolution=(1920, 1080)):
    engine = make_engine(target)
    w, h = resolution
    engine.context = copy.deepcopy(TEMPLATE_CONTEXTS)
    engine.context["core"]["resolution"] = [w, h]
    engine.context["core"]["needs_scaling"] = aspectratio.needs_scaling(w, h)
    if skin_resolution is not None:
        engine.context["core"]["skin_resolution"] = list(skin_resolution)
    engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
    data = prepare_template_data(theme, engine.context)
    return engine.compile("script-plex-{}.xml.tpl".format(template), data)


class AspectRatioMathTest(KodiTestCase):
    def test_ratios_and_scaling_flags_for_standard_ultrawide_and_tall_resolutions(self):
        self.assertFalse(aspectratio.needs_scaling(1920, 1080))
        self.assertFalse(aspectratio.needs_scaling(3840, 2160))
        self.assertFalse(aspectratio.needs_scaling(1366, 768))
        # 1360x768 is within 0.4% of 16:9 and must not trigger vertical scaling
        self.assertFalse(aspectratio.needs_scaling(1360, 768))
        self.assertTrue(aspectratio.needs_scaling(1920, 1200))
        self.assertTrue(aspectratio.needs_scaling(1440, 1080))
        self.assertTrue(aspectratio.needs_scaling(2560, 1080))
        self.assertTrue(aspectratio.needs_scaling(3840, 1080))

        self.assertAlmostEqual(aspectratio.v_ar_ratio(1920, 1200), 0.9, places=4)
        self.assertAlmostEqual(aspectratio.v_ar_ratio(1440, 1080), 0.75, places=4)
        self.assertAlmostEqual(aspectratio.h_ar_ratio(2560, 1080), 0.75, places=4)
        self.assertAlmostEqual(aspectratio.h_ar_ratio(3840, 1080), 0.5, places=4)
        self.assertAlmostEqual(aspectratio.h_ar_ratio(1920, 1080), 1.0, places=4)
        self.assertAlmostEqual(aspectratio.h_ar_ratio(1440, 1080), 1.0, places=4)
        self.assertAlmostEqual(aspectratio.v_ar_ratio(2560, 1080), 1.0, places=4)

    def test_font_zoom_factors_account_for_active_skin_resolution(self):
        # Multi-aspect skins (Estuary/Plextuary) already match 4:3, 16:10, 21:9, and 3440x1440
        self.assertEqual(aspectratio.font_zoom_factors(1440, 1080, (1920, 1440)), (1.0, 1.0))
        self.assertEqual(aspectratio.font_zoom_factors(1920, 1200, (1920, 1200)), (1.0, 1.0))
        self.assertEqual(aspectratio.font_zoom_factors(2560, 1080, (2560, 1080)), (1.0, 1.0))
        self.assertEqual(aspectratio.font_zoom_factors(3440, 1440, (2560, 1080)), (1.0, 1.0))
        # 32:9 on Estuary/Plextuary (widest <res> is 2560x1080): skin stretches glyphs 1.5x -> zoom X by 2/3
        zx, zy = aspectratio.font_zoom_factors(3840, 1080, (2560, 1080))
        self.assertAlmostEqual(zx, 2.0 / 3.0, places=4)
        self.assertEqual(zy, 1.0)
        # 16:9-only skins: ultrawide shrinks X; <16:9 shrinks Y ONLY so physical glyphs stay 1:1 square
        self.assertEqual(aspectratio.font_zoom_factors(2560, 1080, (1920, 1080)), (0.75, 1.0))
        self.assertEqual(aspectratio.font_zoom_factors(3840, 1080, (1920, 1080)), (0.5, 1.0))
        zx_43, zy_43 = aspectratio.font_zoom_factors(1440, 1080, (1920, 1080))
        self.assertEqual(zx_43, 1.0)
        self.assertAlmostEqual(zy_43, 0.75, places=4)
        zx_1610, zy_1610 = aspectratio.font_zoom_factors(1920, 1200, (1920, 1080))
        self.assertEqual(zx_1610, 1.0)
        self.assertAlmostEqual(zy_1610, 0.9, places=4)

    def test_vscale_negpos_scales_negative_offsets_instead_of_doubling_them(self):
        from lib.templating.filters import vscale
        from ibis.context import Context, ContextDict

        ctx = Context(ContextDict({"core": ContextDict({"resolution": [1440, 1080], "needs_scaling": True})}), False)
        self.assertAlmostEqual(vscale(-115, negpos=True, context=ctx), -86.25, places=2)
        self.assertAlmostEqual(vscale(-69, negpos=True, context=ctx), -51.75, places=2)
        # Ultrawide must not shrink vertically via vscale
        ctx_wide = Context(ContextDict({"core": ContextDict({"resolution": [2560, 1080], "needs_scaling": True})}), False)
        self.assertEqual(vscale(360, context=ctx_wide), 360)


class Non16x9TemplateCompilationTest(KodiTestCase):
    def test_ultrawide_21x9_scales_posters_horizontally_and_keeps_backgrounds_full_bleed(self):
        target = self.mktemp()
        for theme in ("modern-2027", "modern-2027-compact", "classic", "modern-colored"):
            with self.subTest(theme=theme):
                xml = _compile_window(target, theme, "home", (2560, 1080))
                root = ET.fromstring(xml)
                # Full-bleed background panels stay 1920 wide at x=0
                bg_imgs = [
                    c for c in root.iter("control")
                    if c.get("type") == "image" and c.get("id") in ("2109", "2110")
                ]
                if theme.startswith("modern-2027"):
                    self.assertTrue(bg_imgs)
                    for img in bg_imgs:
                        self.assertEqual(float(img.findtext("width")), 1920.0)
                        self.assertEqual(float(img.findtext("posx") or "0"), 0.0)
                # Poster art images are scaled horizontally by 0.75 (240 -> 180 or 244 -> 183) while keeping 360/361 height
                poster_imgs = [
                    c for c in root.iter("control")
                    if c.get("type") == "image" and "ListItem.Thumb" in (c.findtext("texture") or "")
                    and float(c.findtext("height") or "0") in (360.0, 361.0)
                ]
                self.assertTrue(poster_imgs, "expected poster controls in {}".format(theme))
                for img in poster_imgs:
                    w = float(img.findtext("width"))
                    h = float(img.findtext("height"))
                    phys_ar = (w * (2560.0 / 1920.0)) / h
                    self.assertAlmostEqual(phys_ar, 2.0 / 3.0, delta=0.03)

    def test_ultrawide_hero_art_anchors_to_right_edge_without_seam(self):
        target = self.mktemp()
        xml = _compile_window(target, "modern-2027", "home", (2560, 1080))
        root = ET.fromstring(xml)
        hero = [
            c for c in root.iter("control")
            if c.get("type") == "image" and "hero-art-cutout.png" in (c.find("texture").get("diffuse", "") if c.find("texture") is not None else "")
        ]
        self.assertEqual(len(hero), 1)
        x = float(hero[0].findtext("posx"))
        w = float(hero[0].findtext("width"))
        self.assertAlmostEqual(w, 960.0, delta=1.0)
        self.assertAlmostEqual(x + w, 1920.0, delta=1.0)

    def test_ultrawide_fixed_width_labels_keep_layout_width_and_zoom_horizontally(self):
        target = self.mktemp()
        xml = _compile_window(target, "modern-2027", "home", (2560, 1080))
        root = ET.fromstring(xml)
        clock = [
            c for c in root.iter("control")
            if c.get("type") == "label" and c.findtext("label") == "$INFO[System.Time]"
        ]
        self.assertTrue(clock)
        lbl = clock[0]
        # Keeps full 125 layout width so "11:07 PM" never truncates, while zoom="75,100" restores 1:1 glyphs
        self.assertAlmostEqual(float(lbl.findtext("width")), 125.0, places=2)
        zooms = [a for a in lbl.findall("animation") if a.get("effect") == "zoom"]
        self.assertTrue(any(a.get("start") == "75,100" and a.get("end") == "75,100" for a in zooms))

    def test_tall_4x3_fixes_card_inset_scrubber_squares_sidebar_and_font_zoom(self):
        target = self.mktemp()
        # Posters grid: card inner posy scaled, key scrubber fits in 1080, sidebar server anchored to bottom
        posters_xml = _compile_window(target, "modern-2027", "posters", (1440, 1080))
        root = ET.fromstring(posters_xml)

        # Sidebar server button uses <bottom>, not a floating <posy>756.75</posy>
        server_btn = root.find(".//control[@id='9003']")
        self.assertIsNotNone(server_btn)
        self.assertIsNotNone(server_btn.find("bottom"))
        self.assertIsNone(server_btn.find("posy"))

        # Scrubber itemlayout height is vscaled (34 * 0.75 = 25.5), not 34
        scrubber = root.find(".//control[@id='151']")
        self.assertIsNotNone(scrubber)
        self.assertAlmostEqual(float(scrubber.find("itemlayout").get("height")), 25.5, places=2)

        # Squares view has scalediffuse="false" on its masked art
        squares_xml = _compile_window(target, "modern-2027", "squares", (1440, 1080))
        sq_root = ET.fromstring(squares_xml)
        for ctrl in sq_root.iter("control"):
            tex = ctrl.find("texture")
            ar = ctrl.find("aspectratio")
            if tex is not None and "square-mask.png" in tex.get("diffuse", "") and ar is not None:
                self.assertEqual(ar.get("scalediffuse"), "false")

        # PrePlay summary textbox on 16:9-only skin receives Y-only 75% font zoom (100,75)
        # so physical glyphs stay 1:1 square while height matches vscale()
        preplay_xml = _compile_window(target, "modern-2027", "pre_play", (1440, 1080), skin_resolution=(1920, 1080))
        pp_root = ET.fromstring(preplay_xml)
        textboxes = [c for c in pp_root.iter("control") if c.get("type") == "textbox"]
        self.assertTrue(textboxes)
        zoomed = [
            tb for tb in textboxes
            if any(a.get("effect") == "zoom" and a.get("end") == "100,75" for a in tb.findall("animation"))
        ]
        self.assertTrue(zoomed, "expected 4:3 textboxes on 16:9-only skin to get Y-only 100,75 zoom")

        # Home group 50 is not clipped to 75% height
        home_xml = _compile_window(target, "modern-2027", "home", (1440, 1080))
        home_root = ET.fromstring(home_xml)
        grp50 = home_root.find(".//control[@id='50']")
        self.assertEqual(float(grp50.findtext("height")), 1080.0)

    def test_multi_aspect_skin_skips_redundant_font_zoom_and_scales_text_widths_cleanly(self):
        target = self.mktemp()
        # Estuary/Plextuary on 21:9 (skin res 2560x1080): fonts are already 1:1, no zoom animation, width scaled by 0.75
        home_21x9 = _compile_window(target, "modern-2027", "home", (2560, 1080), skin_resolution=(2560, 1080))
        root_21x9 = ET.fromstring(home_21x9)
        clock = next(
            c for c in root_21x9.iter("control")
            if c.get("type") == "label" and c.findtext("label") == "$INFO[System.Time]"
        )
        self.assertAlmostEqual(float(clock.findtext("width")), 125.0 * 0.75, places=2)
        self.assertFalse(any(a.get("effect") == "zoom" for a in clock.findall("animation")))

        # Estuary/Plextuary on 32:9 (skin res 2560x1080): zoom X by 66.67%, un-zoomed width = 125 * 0.5 / (2/3) = 93.75
        home_32x9 = _compile_window(target, "modern-2027", "home", (3840, 1080), skin_resolution=(2560, 1080))
        root_32x9 = ET.fromstring(home_32x9)
        clock_32 = next(
            c for c in root_32x9.iter("control")
            if c.get("type") == "label" and c.findtext("label") == "$INFO[System.Time]"
        )
        self.assertAlmostEqual(float(clock_32.findtext("width")), 93.75, places=2)
        self.assertTrue(
            any(a.get("effect") == "zoom" and a.get("end") == "66.67,100" for a in clock_32.findall("animation"))
        )

        # Estuary/Plextuary on 4:3 (skin res 1920x1440): fonts already 75% tall and 1:1, no zoom injected
        preplay_4x3 = _compile_window(target, "modern-2027", "pre_play", (1440, 1080), skin_resolution=(1920, 1440))
        pp_root = ET.fromstring(preplay_4x3)
        textboxes = [c for c in pp_root.iter("control") if c.get("type") == "textbox"]
        self.assertTrue(textboxes)
        self.assertFalse(
            any(
                a.get("effect") == "zoom" and a.text == "Conditional" and a.get("condition") == "true"
                for tb in textboxes
                for a in tb.findall("animation")
            )
        )

    def test_focus_zoom_animation_on_label_is_not_corrupted_by_aspect_scaling(self):
        from lib.templating import scaling

        sample = (
            '<window><controls>'
            '<control type="label">'
            '<posx>100</posx><posy>200</posy><width>300</width><height>40</height>'
            '<animation effect="zoom" start="100" end="110" time="100" center="auto">Focus</animation>'
            '<label>Hi</label>'
            '</control></controls></window>'
        )
        out_v = ET.fromstring(scaling.apply_aspect_scaling(sample, (1440, 1080), True, skin_resolution=(1920, 1080)))
        lbl_v = out_v.find(".//control[@type='label']")
        focus_v = [a for a in lbl_v.findall("animation") if a.text == "Focus"]
        self.assertEqual(len(focus_v), 1)
        self.assertEqual(focus_v[0].get("start"), "100")
        self.assertEqual(focus_v[0].get("end"), "110")
        cond_v = [a for a in lbl_v.findall("animation") if a.text == "Conditional"]
        self.assertEqual(len(cond_v), 1)
        self.assertEqual(cond_v[0].get("end"), "100,75")
        # Width stays 300 (only height expanded by 1/0.75)
        self.assertAlmostEqual(float(lbl_v.findtext("width")), 300.0, places=2)

        out_h = ET.fromstring(scaling.apply_aspect_scaling(sample, (2560, 1080), True, skin_resolution=(1920, 1080)))
        lbl_h = out_h.find(".//control[@type='label']")
        focus_h = [a for a in lbl_h.findall("animation") if a.text == "Focus"]
        self.assertEqual(focus_h[0].get("start"), "100")
        self.assertEqual(focus_h[0].get("end"), "110")
        cond_h = [a for a in lbl_h.findall("animation") if a.text == "Conditional"]
        self.assertEqual(len(cond_h), 1)
        self.assertEqual(cond_h[0].get("end"), "75,100")

    def test_skin_fonts_parses_skin_addon_xml_resolutions_and_updates_render_key(self):
        from lib import skin_fonts

        plextuary_addon = """<?xml version="1.0" encoding="UTF-8"?>
        <addon id="skin.plextuary-uno" version="0.1.2">
            <extension point="xbmc.gui.skin" debugging="false">
                <res width="1920" height="1440" aspect="4:3" default="false" folder="xml" />
                <res width="1920" height="1200" aspect="16:10" default="false" folder="xml" />
                <res width="1920" height="1080" aspect="16:9" default="true" folder="xml" />
                <res width="2560" height="1080" aspect="21:9" default="false" folder="xml" />
            </extension>
        </addon>"""
        estuary_master_addon = """<?xml version="1.0" encoding="UTF-8"?>
        <addon id="skin.estuary" version="4.2.0">
            <extension point="xbmc.gui.skin" debugging="false">
                <res width="1920" height="1440" aspect="1.33" default="false" folder="xml" />
                <res width="1920" height="1080" aspect="1.78" default="true" folder="xml" />
                <res width="2560" height="1080" aspect="2.37" default="false" folder="xml" />
            </extension>
        </addon>"""
        p_res = skin_fonts.parse_skin_resolutions(plextuary_addon)
        self.assertEqual(skin_fonts.pick_skin_resolution(p_res, (1440, 1080)), (1920, 1440))
        self.assertEqual(skin_fonts.pick_skin_resolution(p_res, (1920, 1200)), (1920, 1200))
        self.assertEqual(skin_fonts.pick_skin_resolution(p_res, (2560, 1080)), (2560, 1080))
        self.assertEqual(skin_fonts.pick_skin_resolution(p_res, (3840, 1080)), (2560, 1080))

        e_res = skin_fonts.parse_skin_resolutions(estuary_master_addon)
        self.assertEqual(skin_fonts.pick_skin_resolution(e_res, (1440, 1080)), (1920, 1440))
        self.assertEqual(skin_fonts.pick_skin_resolution(e_res, (2560, 1080)), (2560, 1080))

        # Default 16:9 stays '{}' for backward compatibility; non-16:9 skin res changes the key
        self.assertEqual(skin_fonts.render_key({}, {}, skin_resolution=(1920, 1080)), "{}")
        self.assertNotEqual(skin_fonts.render_key({}, {}, skin_resolution=(2560, 1080)), "{}")

    def test_all_themes_compile_valid_xml_across_all_aspect_ratios(self):
        target = self.mktemp()
        themes = ("classic", "modern", "modern-colored", "modern-dotted", "modern-2027", "modern-2027-compact")
        resolutions = ((1920, 1080), (1920, 1200), (1440, 1080), (2560, 1080), (3840, 1080))
        engine = make_engine(target)
        templates = sorted(
            f[len("script-plex-"):-len(".xml.tpl")]
            for f in os.listdir(engine.template_dir)
            if f.startswith("script-plex-") and f.endswith(".xml.tpl")
        )
        self.assertIn("episodes", templates)
        for theme in themes:
            engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
            for res in resolutions:
                w, h = res
                engine.context = copy.deepcopy(TEMPLATE_CONTEXTS)
                engine.context["core"]["resolution"] = [w, h]
                engine.context["core"]["needs_scaling"] = aspectratio.needs_scaling(w, h)
                data = prepare_template_data(theme, engine.context)
                for tpl in templates:
                    with self.subTest(theme=theme, res=res, tpl=tpl):
                        xml = engine.compile("script-plex-{}.xml.tpl".format(tpl), data)
                        root = ET.fromstring(xml)
                        self.assertEqual(root.tag, "window")

    def test_bottom_relative_posy_text_zoom_uses_parent_height_origin(self):
        target = self.mktemp()
        for tpl in ("music_player", "music_current_playlist"):
            xml = _compile_window(target, "modern-2027", tpl, (1440, 1080))
            root = ET.fromstring(xml)
            r_labels = [
                ctrl for ctrl in root.iter("control")
                if ctrl.get("type") == "label" and (ctrl.findtext("posy") or "").endswith("r")
            ]
            self.assertTrue(r_labels, "expected bottom-relative labels in {}".format(tpl))
            for lbl in r_labels:
                r_val = float(lbl.findtext("posy")[:-1])
                expected_y = 1080.0 - r_val
                anim = lbl.find("animation[@effect='zoom']")
                self.assertIsNotNone(anim)
                _, cy = [float(v) for v in anim.get("center").split(",")]
                self.assertAlmostEqual(cy, expected_y, places=2, msg=tpl)


class DynamicDialogScalingTest(KodiTestCase):
    def tearDown(self):
        with mock.patch.object(util.xbmcgui, "getScreenWidth", return_value=1920), \
                mock.patch.object(util.xbmcgui, "getScreenHeight", return_value=1080):
            util.refreshDisplayResolution()
        super(DynamicDialogScalingTest, self).tearDown()

    def _set_resolution(self, w, h):
        with mock.patch.object(util.xbmcgui, "getScreenWidth", return_value=w), \
                mock.patch.object(util.xbmcgui, "getScreenHeight", return_value=h):
            util.refreshDisplayResolution()

    def test_refresh_display_resolution_and_horizontal_helpers(self):
        self._set_resolution(2560, 1080)
        self.assertTrue(util.NEEDS_H_SCALING)
        self.assertFalse(util.NEEDS_V_SCALING)
        self.assertTrue(util.NEEDS_SCALING)
        self.assertAlmostEqual(util.hscale(400), 300.0, places=2)
        self.assertEqual(util.hscalei(400), 300)
        self.assertEqual(util.hxi(0), 240)
        self.assertEqual(util.hxi(1920), 1680)
        self.assertEqual(util.hxi(960), 960)

        self._set_resolution(1440, 1080)
        self.assertFalse(util.NEEDS_H_SCALING)
        self.assertTrue(util.NEEDS_V_SCALING)
        self.assertEqual(util.hscalei(400), 400)
        self.assertEqual(util.hxi(105), 105)
        self.assertEqual(util.vscalei(400), 300)

    def test_clamp_menu_rect_respects_ultrawide_ui_bounds(self):
        self._set_resolution(2560, 1080)
        # 21:9 UI area is [240, 1680]; margin 24 scales to [258, 1662]
        self.assertEqual(kodigui.clampMenuRect(0, 10, 300, 200), (258, 24))
        self.assertEqual(kodigui.clampMenuRect(1800, 950, 300, 200), (1362, 856))

    def test_options_dialog_fit_frame_centers_on_21x9_and_4x3(self):
        self._set_resolution(2560, 1080)
        dlg = optionsdialog.OptionsDialog.__new__(optionsdialog.OptionsDialog)
        dlg.info = "One\nTwo"
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        dlg.fitFrame()
        # 640 * 0.75 = 480 -> centered at (1920 - 480) // 2 = 720
        height = dlg.HEADING + 2 * dlg.LINE_HEIGHT + dlg.GAP + dlg.BUTTONS + dlg.GAP
        controls[dlg.FRAME_GROUP_ID].setPosition.assert_called_once_with(720, (1080 - height) // 2)
        controls[dlg.BUTTONS_GROUP_ID].setPosition.assert_called_once_with(15, dlg.HEADING + 2 * dlg.LINE_HEIGHT + dlg.GAP)

        # On 4:3 with 16:9-only skin, textbox height stays un-vscaled because scaling.py zooms Y by 0.75;
        # on 4:3 with multi-aspect skin (1920x1440), textbox height is vscaled because no zoom is applied.
        from lib import skin_fonts
        self._set_resolution(1440, 1080)
        skin_fonts.set_skin_resolution((1920, 1080))
        controls.clear()
        dlg.fitFrame()
        msg_raw = 2 * dlg.LINE_HEIGHT + dlg.DESCENDER_ROOM
        controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(msg_raw)
        controls[dlg.FRAME_GROUP_ID].setPosition.assert_called_once_with(
            (1920 - dlg.FRAME_WIDTH) // 2, (1080 - util.vscalei(height)) // 2
        )

        skin_fonts.set_skin_resolution((1920, 1440))
        controls.clear()
        dlg.fitFrame()
        controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(util.vscalei(msg_raw))
        skin_fonts.set_skin_resolution((1920, 1080))

    def test_refresh_display_resolution_updates_cached_class_row_heights(self):
        from lib.windows import dropdown

        self._set_resolution(1440, 1080)
        self.assertEqual(dropdown.DropdownDialog.optionHeight, util.vscalei(66))
        self.assertEqual(dropdown.DropdownDialog.separatorHeight, util.vscalei(2))
        self.assertEqual(dialog.FloatingMenuFrameMixin.ROW_HEIGHT, util.vscalei(64))

        self._set_resolution(1920, 1080)
        self.assertEqual(dropdown.DropdownDialog.optionHeight, 66)
        self.assertEqual(dropdown.DropdownDialog.separatorHeight, 2)
        self.assertEqual(dialog.FloatingMenuFrameMixin.ROW_HEIGHT, 64)

    def test_classic_seek_dialog_scales_horizontally_on_21x9(self):
        from lib.windows import seekdialog

        self._set_resolution(2560, 1080)
        dlg = seekdialog.SeekDialog.__new__(seekdialog.SeekDialog)
        dlg.initialized = True
        dlg.hasBif = True
        dlg.no_spoilers = ()
        dlg.no_time_no_osd_spoilers = False
        dlg.forceNextTimeAsChapter = False
        dlg._duration = 1000
        dlg.offset = 250
        dlg.selectedOffset = 500
        dlg.BAR_X = util.hxi(seekdialog.SeekDialog.BAR_X)
        dlg.BAR_RIGHT = util.hxi(seekdialog.SeekDialog.BAR_RIGHT)
        dlg.SEEK_IMAGE_WIDTH = util.hscalei(seekdialog.SeekDialog.SEEK_IMAGE_WIDTH)
        dlg.handler = mock.Mock()
        dlg.handler.player.playerObject.getBifUrl.return_value = "http://bif"
        dlg.selectionIndicator = mock.Mock()
        dlg.selectionBox = mock.Mock()
        dlg.selectionIndicatorImage = mock.Mock()
        dlg.bifImageControl = mock.Mock()
        dlg.seekbarControl = mock.Mock()
        dlg.seekbarControl.getPosition.return_value = (240, 2)
        dlg.positionControl = mock.Mock()
        dlg.positionControl.getWidth.return_value = 360
        dlg.setProperty = mock.Mock()

        dlg.updateProgress(set_to_current=False)
        # 50% of 1440 = 720; bar starts at x=240; forward-seek starts at 240 + 360 = 600
        dlg.selectionIndicator.setPosition.assert_called_once_with(240 + 720, 896)
        dlg.selectionIndicatorImage.setWidth.assert_called_once_with(util.hscalei(101))
        dlg.bifImageControl.setPosition.assert_called_once_with(240 + 720 - int(0.5 * util.hscalei(324)), 752)
        dlg.seekbarControl.setPosition.assert_any_call(240 + 360, 2)
        dlg.seekbarControl.setWidth.assert_called_once_with(360)

    def test_current_playlist_and_player_settings_and_progress_bars_scale_on_21x9(self):
        from lib.windows import currentplaylist, episodes, playersettings

        self._set_resolution(2560, 1080)
        # CurrentPlaylistWindow seekbar scales width and BAR_X/BAR_RIGHT on 21:9
        cp = currentplaylist.CurrentPlaylistWindow.__new__(currentplaylist.CurrentPlaylistWindow)
        cp.duration = 1000
        cp.selectedOffset = 500
        cp.setProperty = mock.Mock()
        ctrls = {cid: mock.Mock() for cid in (cp.SEEK_IMAGE_ID, cp.SELECTION_INDICATOR, cp.SELECTION_BOX)}
        cp.getControl = lambda cid: ctrls[cid]
        with mock.patch.object(currentplaylist.player, "PLAYER", mock.Mock()), \
                mock.patch.object(kodigui, "themeShipsTemplates", return_value=False):
            cp.setupSeekbar()
            cp.updateSelectedProgress()
        self.assertEqual(cp.BAR_X, util.hxi(0))
        self.assertEqual(cp.BAR_RIGHT, util.hxi(819))
        self.assertEqual(cp.SEEK_IMAGE_WIDTH, util.hscalei(819))
        expected_w = int(0.5 * util.hscalei(819))
        ctrls[cp.SEEK_IMAGE_ID].setWidth.assert_called_once_with(expected_w)
        ctrls[cp.SELECTION_INDICATOR].setPosition.assert_called_once_with(util.hxi(0) + expected_w, cp.SELECTION_INDICATOR_Y)

        # VideoSettingsDialog legacy non-playback list width scales on 21:9
        ps = playersettings.VideoSettingsDialog.__new__(playersettings.VideoSettingsDialog)
        ps.nonPlayback = True
        ps.settingsList = mock.Mock()
        with mock.patch.object(kodigui, "themeShipsTemplates", return_value=False):
            ps.fitList(5)
        ps.settingsList.setWidth.assert_called_once_with(util.hscalei(1000))

        # Episodes progress bar scales with hscalei(self.width) instead of overflowing 1920
        ep = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        ep.progressImageControl = mock.Mock()
        ep.setProperty = mock.Mock()
        mli = mock.Mock()
        mli.dataSource.viewOffset.asInt.return_value = 500
        mli.dataSource.duration.asInt.return_value = 1000
        mli.dataSource.duration.asFloat.return_value = 1000.0
        mli.dataSource._remainingTimeString.return_value = "5m"
        ep.setProgress(mli)
        ep.progressImageControl.setWidth.assert_called_once_with(1 + int(0.5 * util.hscalei(1920)))

    def test_floating_frame_and_server_menu_anchor_scale_on_21x9(self):
        self._set_resolution(2560, 1080)
        dlg = dialog.SelectDialog.__new__(dialog.SelectDialog)
        dlg.optionsList = mock.Mock()
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        dlg.anchor = dialog.SERVER_MENU_ANCHOR
        dlg.heading = "Switch server"
        dlg.setProperty = mock.Mock()
        with mock.patch.object(kodigui, "themeShipsTemplates", return_value=True):
            dialog.fitFloatingFrame(dlg, 4, dlg.optionsList, has_heading=True)
        panel_x, panel_y, panel_w, panel_h = dlg._frameRect
        # 325 -> 240 + 325 * 0.75 = 484; panel width 424 * 0.75 = 318
        self.assertEqual(panel_x, util.hxi(325))
        self.assertEqual(panel_w, util.hscalei(dlg.PANEL_WIDTH))
        self.assertEqual(panel_y + panel_h, 1056)

    def test_modern2027_seek_dialog_inline_layout_aligns_with_2560x1080_parent_offsets(self):
        from lib.windows import seekdialog_modern2027

        target = self.mktemp()
        xml = _compile_window(target, "modern-2027", "seek_dialog", (2560, 1080))
        root = ET.fromstring(xml)
        parent_map = {c: p for p in root.iter() for c in p}

        def parent_x_offset(cid):
            el = root.find(".//control[@id='{}']".format(cid))
            self.assertIsNotNone(el, "missing control {}".format(cid))
            total = 0.0
            cur = parent_map.get(el)
            while cur is not None and cur.tag == "control":
                px = cur.findtext("posx")
                if px:
                    total += float(px)
                cur = parent_map.get(cur)
            return total

        self._set_resolution(2560, 1080)
        dlg = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
        props = {'nav.previous': '1', 'nav.next': '1', 'nav.vs10': '1', 'nav.quick_subtitles': '1'}
        dlg.getProperty = lambda k: props.get(k, '')
        dlg._duration = 1_000_000
        dlg._lastInlineLayout = None
        dlg._barWidths = {}
        ctrls = {k: mock.Mock() for k in ('elapsed', 'remaining', 'seekbar', 'timeline_group',
                                          'track', 'timeline_btn', 'glow', 'seekbar_ctrl', 'pos_ctrl', 'cache_ctrl')}
        dlg._layoutControls = {
            'elapsed': (ctrls['elapsed'], 10),
            'remaining': (ctrls['remaining'], 10),
            'seekbar': (ctrls['seekbar'], 20),
            'timeline_group': (ctrls['timeline_group'], 20),
            'track': ctrls['track'],
            'timeline_btn': ctrls['timeline_btn'],
            'glow': ctrls['glow'],
        }
        dlg.seekbarControl = ctrls['seekbar_ctrl']
        dlg.positionControl = ctrls['pos_ctrl']
        dlg.cacheControl = ctrls['cache_ctrl']

        dlg.updateInlineLayout()

        bar_x, bar_right, bar_w, elapsed_right, remaining_x = dlg.computeInlineLayout(3, 3, long_times=False)
        for key, cid, expected_screen_x in (
            ('elapsed', dlg.ELAPSED_GROUP_ID, util.hxi(elapsed_right)),
            ('remaining', dlg.REMAINING_GROUP_ID, util.hxi(remaining_x)),
            ('seekbar', dlg.SEEKBAR_GROUP_ID, util.hxi(bar_x)),
            ('timeline_group', dlg.TIMELINE_GROUP_ID, util.hxi(bar_x)),
        ):
            set_x = ctrls[key].setPosition.call_args.args[0]
            self.assertEqual(int(round(parent_x_offset(cid) + set_x)), expected_screen_x, key)
        self.assertEqual(dlg.BAR_X, util.hxi(bar_x))
        self.assertEqual(dlg.BAR_RIGHT, util.hxi(bar_right))
        self.assertEqual(dlg.SEEK_IMAGE_WIDTH, util.hscalei(bar_w))
