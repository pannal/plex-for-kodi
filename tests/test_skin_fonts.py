# coding=utf-8
"""
Fonts the active skin doesn't define.

Kodi reads fonts only from the active skin's Font.xml and draws any name it doesn't know with font13
(GUIFontManager::GetFont, 30 px in Estuary and Plextuary). p3i.Estuary, CoreELEC p3i's default skin,
has no font20, and stock Estuary has neither font8 nor font20, so small labels came out half again as
large and were cut off. The rendered windows now use the skin's nearest font of the same weight instead.
"""

from __future__ import absolute_import

import json
import os
import struct
import tempfile
from unittest import mock

from kodienv import ENV

from lib import skin_fonts

from .base import KodiTestCase, make_engine


def font_xml(*fontsets):
    """A Font.xml with one <fontset> per (id, {name: (size, style)}) pair."""
    sets = []
    for set_id, fonts in fontsets:
        entries = "".join(
            "<font><name>{0}</name><filename>Some.ttf</filename><size>{1}</size>{2}</font>".format(
                name, size, "<style>{0}</style>".format(style) if style else "")
            for name, (size, style) in fonts.items())
        sets.append('<fontset id="{0}" idloc="31390">{1}</fontset>'.format(set_id, entries))
    return '<?xml version="1.0" encoding="UTF-8"?><fonts>{0}</fonts>'.format("".join(sets))


# Default font sets as the skins ship them (sizes from their Font.xml), trimmed to the names that matter
P3I_ESTUARY = {"font8": (20, "lighten"), "font10": (23, "lighten"), "font12": (25, "lighten"),
               "font13": (30, "lighten"), "font14": (33, "lighten"), "font32": (32, "lighten"),
               "font45": (45, "lighten"), "font20_title": (20, "bold"), "font25_title": (25, "bold"),
               "font30_title": (30, "bold"), "font32_title": (32, "bold"), "font45_title": (45, "bold"),
               "WeatherTemp": (120, "bold"), "font_clock": (70, None)}
ESTUARY = {k: v for k, v in P3I_ESTUARY.items() if k != "font8"}
PLEXTUARY = dict(P3I_ESTUARY, font8=(18, None), font20=(20, None))


def sfnt(units_per_em, ascender, descender, line_gap):
    """A font file with just the two tables the line height comes from (head, hhea)."""
    head, hhea = bytearray(54), bytearray(36)
    struct.pack_into(">H", head, 18, units_per_em)
    struct.pack_into(">hhh", hhea, 4, ascender, descender, line_gap)
    directory = struct.pack(">4sIII", b"head", 0, 44, len(head)) + struct.pack(">4sIII", b"hhea", 0, 98, len(hhea))
    return struct.pack(">IHHHH", 0x00010000, 2, 32, 1, 0) + directory + bytes(head) + bytes(hhea)


NOTO_SANS = sfnt(2048, 2189, -600, 0)   # NotoSans-Regular.ttf's hhea: 1.362 em a line
INTER_UI = sfnt(2048, 1984, -494, 0)    # Plextuary's InterUI.ttf: 1.210 em a line


def write_skin_font(test, name, data):
    folder = os.path.join(ENV.home_dir, "fonts")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    with open(path, "wb") as f:
        f.write(data)
    test.addCleanup(os.remove, path)


def write_skin_font_xml(test, text, folder="xml"):
    """special://skin/<folder>/Font.xml; removed after the test, since the stub's skin folder outlives it."""
    path = os.path.join(ENV.home_dir, folder)
    os.makedirs(path, exist_ok=True)
    font_xml_path = os.path.join(path, "Font.xml")
    with open(font_xml_path, "w", encoding="utf-8") as f:
        f.write(text)
    test.addCleanup(os.remove, font_xml_path)


class SubstitutionTest(KodiTestCase):
    def test_p3i_estuary_draws_font20_with_its_20px_font8(self):
        fonts = skin_fonts.parse_fontset(font_xml(("Default", P3I_ESTUARY)), "Default")
        self.assertEqual({"font20": "font8"}, skin_fonts.substitutions(fonts))

    def test_plextuary_needs_no_substitutions(self):
        fonts = skin_fonts.parse_fontset(font_xml(("Default", PLEXTUARY)), "Default")
        self.assertEqual({}, skin_fonts.substitutions(fonts))

    def test_estuary_gets_its_nearest_regular_font_for_font8_and_font20(self):
        fonts = skin_fonts.parse_fontset(font_xml(("Default", ESTUARY)), "Default")
        self.assertEqual({"font8": "font10", "font20": "font10"}, skin_fonts.substitutions(fonts))

    def test_a_missing_bold_font_is_replaced_by_a_bold_one(self):
        fonts = skin_fonts.parse_fontset(
            font_xml(("Default", {k: v for k, v in P3I_ESTUARY.items() if k != "font20_title"})), "Default")
        self.assertEqual("font25_title", skin_fonts.substitutions(fonts)["font20_title"])

    def test_the_active_font_set_is_read_and_an_unknown_one_falls_back_to_the_first(self):
        text = font_xml(("Default", PLEXTUARY), ("Arial", {"font10": (18, None), "font13": (27, None)}))
        self.assertEqual(18, skin_fonts.parse_fontset(text, "Arial")["font10"].size)
        self.assertEqual(23, skin_fonts.parse_fontset(text, "NoSuchSet")["font10"].size)

    def test_only_whole_font_names_are_replaced(self):
        xml = "<font>font20</font><font>font20_title</font><font> font20 </font>"
        self.assertEqual("<font>font8</font><font>font20_title</font><font>font8</font>",
                         skin_fonts.apply(xml, {"font20": "font8"}))


class ActiveSkinTest(KodiTestCase):
    def test_reads_the_active_skins_font_xml_and_font_set(self):
        write_skin_font_xml(self, font_xml(("Default", ESTUARY), ("Small", P3I_ESTUARY)))
        ENV.kodi_settings["lookandfeel.font"] = "Small"
        self.assertEqual({"font20": "font8"}, skin_fonts.load_active()[0])

    def test_a_skin_with_its_font_xml_in_a_resolution_folder_is_read_too(self):
        write_skin_font_xml(self, font_xml(("Default", ESTUARY)), folder="1080i")
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        self.assertEqual({"font8": "font10", "font20": "font10"}, skin_fonts.load_active()[0])

    def test_a_font_set_kept_in_the_skins_fonts_folder_is_found_there(self):
        write_skin_font_xml(self, font_xml(("Default", PLEXTUARY)))
        folder = os.path.join(ENV.home_dir, "fonts")
        os.makedirs(folder, exist_ok=True)
        extra = os.path.join(folder, "Small.xml")
        with open(extra, "w", encoding="utf-8") as f:
            f.write(font_xml(("Small", P3I_ESTUARY)))
        self.addCleanup(os.remove, extra)
        ENV.kodi_settings["lookandfeel.font"] = "Small"
        self.assertEqual({"font20": "font8"}, skin_fonts.load_active()[0])

    def test_an_unreadable_font_xml_changes_nothing(self):
        write_skin_font_xml(self, "<fonts><fontset")
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        self.assertEqual({}, skin_fonts.load_active()[0])


class LineHeightTest(KodiTestCase):
    def tearDown(self):
        skin_fonts.set_line_heights({})
        super(LineHeightTest, self).tearDown()

    def test_a_fonts_line_height_comes_from_its_file(self):
        self.assertAlmostEqual(1.362, skin_fonts.line_ratio(NOTO_SANS), places=3)
        self.assertIsNone(skin_fonts.line_ratio(b"not a font"))

    def test_the_active_skins_line_heights_are_read_from_its_fonts_folder(self):
        write_skin_font_xml(self, font_xml(("Default", P3I_ESTUARY)).replace("Some.ttf", "NotoSans-Regular.ttf"))
        write_skin_font(self, "NotoSans-Regular.ttf", NOTO_SANS)
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        line_heights = skin_fonts.load_active()[1]
        self.assertAlmostEqual(23 * 1.362, line_heights["font10"], places=1)
        # font20 is drawn with font8 (20 px): its lines are font8's
        self.assertAlmostEqual(20 * 1.362, line_heights["font20"], places=1)

    def test_a_three_line_box_gets_three_of_the_skins_taller_lines(self):
        xml = ('<control type="textbox"><height>90</height><font>font10</font></control>'
               '<control type="label"><height>90</height><font>font10</font></control>'
               '<control type="textbox"><height>150</height><font>font10</font></control>')
        fitted = skin_fonts.fit_textboxes(xml, {"font10": 23 * 1.362})
        heights = [float(h) for h in __import__("re").findall(r"<height>([^<]+)</height>", fitted)]
        self.assertGreaterEqual(heights[0], 3 * 23 * 1.362 + 6)
        self.assertEqual([90, 150], heights[1:])  # a label, and a box of five lines that scrolls anyway

    def test_a_skin_with_lines_no_taller_than_inter_changes_nothing(self):
        xml = '<control type="textbox"><height>90</height><font>font10</font></control>'
        self.assertEqual(xml, skin_fonts.fit_textboxes(xml, {"font10": 23 * 1.2}))
        self.assertEqual(xml, skin_fonts.fit_textboxes(xml, {}))

    def test_dialogs_get_the_skins_line_height_but_never_less_than_designed(self):
        self.assertEqual(28, skin_fonts.line_height("font10", 28))
        skin_fonts.set_line_heights({"font10": 31.32})
        self.assertEqual(31.32, skin_fonts.line_height("font10", 28))
        skin_fonts.set_line_heights({"font10": 25.0})
        self.assertEqual(28, skin_fonts.line_height("font10", 28))

    def test_the_confirm_box_fits_three_of_the_skins_lines(self):
        from lib.windows import optionsdialog
        skin_fonts.set_line_heights({"font10": 31.32})
        dlg = optionsdialog.OptionsDialog.__new__(optionsdialog.OptionsDialog)
        dlg.info = "One line.\nTwo.\nThree."
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        dlg.fitFrame()
        from lib import util
        controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(util.vscalei(94 + dlg.DESCENDER_ROOM))


class RenderTest(KodiTestCase):
    def _render(self, stored_map, font_map, line_heights=None):
        from lib.templating import render

        target = tempfile.mkdtemp(prefix="um4k-fonts-")
        self.addCleanup(lambda: __import__("shutil").rmtree(target, ignore_errors=True))
        engine = make_engine(target)
        for name in engine.templates_for("modern-2027"):
            engine.write(name, "<window />")
        saved = {}
        with mock.patch.object(render, "engine", engine), \
                mock.patch.object(render, "getSetting", side_effect=lambda name, default=None: {
                    "theme_version": render.THEME_VERSION,
                    "last_resolution": "x".join(map(str, render.DISPLAY_RESOLUTION)),
                    "panel_dither": "test-mode",
                    "last_template_theme": "modern-2027",
                    "skin_font_map": stored_map,
                }.get(name, default)), \
                mock.patch.object(render, "setSetting", side_effect=saved.__setitem__), \
                mock.patch.object(render.panel_texture, "mode", return_value="test-mode"), \
                mock.patch.object(render.skin_fonts, "load_active", return_value=(font_map, line_heights or {})), \
                mock.patch.object(render, "ProgressDialog"):
            render.render_templates(theme="modern-2027")
        with open(os.path.join(target, "script-plex-episodes.xml"), encoding="utf-8") as window:
            return window.read(), saved

    def test_a_skin_without_font20_gets_windows_drawn_with_its_substitute(self):
        xml, saved = self._render("{}", {"font20": "font8"})
        self.assertNotIn("<font>font20</font>", xml)
        self.assertIn("<font>font8</font>", xml)
        self.assertEqual({"font20": "font8"}, json.loads(saved["skin_font_map"])["fonts"])

    def test_an_unchanged_skin_does_not_rebuild(self):
        xml, saved = self._render(skin_fonts.render_key({"font20": "font8"}, {}), {"font20": "font8"})
        self.assertEqual("<window />", xml)
        self.assertEqual({}, saved)

    def test_plextuarys_own_line_heights_need_no_rebuild(self):
        xml, saved = self._render("{}", {}, {"font10": 27.83})
        self.assertEqual("<window />", xml)
        self.assertEqual({}, saved)

    def test_taller_lines_rebuild_and_heighten_the_summary_box(self):
        plain, _ = self._render('{"fonts": {"font20": "font8"}, "lines": {}}', {})  # a stale key: renders plainly
        fitted, saved = self._render("{}", {}, {"font10": 31.32})
        self.assertIn("31.32", saved["skin_font_map"])
        self.assertNotEqual(plain, fitted)
