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


def write_skin_file(test, rel_path, text):
    """Write a text file under special://skin/<rel_path> and clean it up after the test."""
    path = os.path.join(ENV.home_dir, rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    test.addCleanup(os.remove, path)
    return path


def write_skin_font_xml(test, text, folder="xml"):
    """special://skin/<folder>/Font.xml; removed after the test, since the stub's skin folder outlives it."""
    write_skin_file(test, os.path.join(folder, "Font.xml"), text)


ARCTIC_FUSE_3_FONT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<fonts>
    <fontset id="Default" unicode="false">
        <include>Font_Default</include>
        <font>
            <name>font23_narrow</name>
            <filename>special://xbmc/media/Fonts/arial.ttf</filename>
            <size>23</size>
        </font>
        <font>
            <name>font32</name>
            <filename>special://xbmc/media/Fonts/arial.ttf</filename>
            <size>32</size>
        </font>
    </fontset>
    <fontset id="Default (Unicode)" unicode="true">
        <include content="Font_Default">
            <param name="font_regular">resource://resource.font.inter.unicode/Inter-Unicode-Regular.ttf</param>
            <param name="size_tiny" value="22" />
            <param name="plot_linespacing_main">1.13</param>
        </include>
    </fontset>
</fonts>"""

ARCTIC_FUSE_3_INCLUDES_XML = """<?xml version="1.0" encoding="UTF-8"?>
<includes>
    <include file="Includes_Font.xml" />
    <include file="Includes_Broken_Unrelated.xml" />
</includes>"""

ARCTIC_FUSE_3_INCLUDES_FONT_XML = """<?xml version="1.0" encoding="UTF-8"?>
<includes>
    <include name="Font_Static">
        <param name="font_light">Inter-Light.ttf</param>
        <param name="kept_default" default="44" />
        <definition>
            <font>
                <name>font_logo_large</name>
                <filename>$PARAM[font_light]</filename>
                <size>$PARAM[kept_default]</size>
            </font>
        </definition>
    </include>
    <include name="Font_Default">
        <param name="font_regular">Inter-Regular.ttf</param>
        <param name="font_light">Inter-Light.ttf</param>
        <param name="size_tiny">21</param>
        <param name="size_mini">24</param>
        <param name="size_main">28</param>
        <param name="size_midi">32</param>
        <param name="size_huge">43</param>
        <param name="plot_linespacing_main">1.16</param>
        <definition>
            <include content="Font_Static">
                <param name="font_light">$PARAM[font_light]</param>
                <param name="kept_default">$PARAM[undefined_param]</param>
            </include>
            <font>
                <name>font10</name>
                <filename>$PARAM[font_regular]</filename>
                <size>$PARAM[size_tiny]</size>
            </font>
            <font>
                <name>font12</name>
                <filename>$PARAM[font_regular]</filename>
                <size>$PARAM[size_mini]</size>
            </font>
            <font>
                <name>font13</name>
                <filename>$PARAM[font_regular]</filename>
                <size>$PARAM[size_main]</size>
                <linespacing>$PARAM[plot_linespacing_main]</linespacing>
            </font>
            <font>
                <name>font14</name>
                <filename>$PARAM[font_regular]</filename>
                <size>$PARAM[size_midi]</size>
            </font>
            <font>
                <name>font45</name>
                <filename>$PARAM[font_regular]</filename>
                <size>$PARAM[size_huge]</size>
            </font>
        </definition>
    </include>
</includes>"""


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


class IncludeResolutionTest(KodiTestCase):
    def test_arctic_fuse_3_resolves_included_fonts_and_does_not_swap_them_for_font32(self):
        write_skin_font_xml(self, ARCTIC_FUSE_3_FONT_XML, folder="1080i")
        write_skin_file(self, os.path.join("1080i", "Includes.xml"), ARCTIC_FUSE_3_INCLUDES_XML)
        write_skin_file(self, os.path.join("1080i", "Includes_Font.xml"), ARCTIC_FUSE_3_INCLUDES_FONT_XML)
        # Unrelated later file is malformed XML; lazy resolution stops once Font_Default/Font_Static are found
        write_skin_file(self, os.path.join("1080i", "Includes_Broken_Unrelated.xml"), "<includes><broken")
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(21, fonts["font10"].size)
        self.assertEqual("Inter-Regular.ttf", fonts["font10"].filename)
        self.assertEqual(24, fonts["font12"].size)
        self.assertEqual(28, fonts["font13"].size)
        self.assertAlmostEqual(1.16, fonts["font13"].linespacing, places=2)
        self.assertEqual(32, fonts["font14"].size)
        self.assertEqual(43, fonts["font45"].size)
        self.assertEqual(32, fonts["font32"].size)
        # Forwarded undefined $PARAM leaves Font_Static's own default (44) intact
        self.assertEqual(44, fonts["font_logo_large"].size)

        font_map, _ = skin_fonts.load_active()
        # Only genuinely missing regular fonts (font8, font20) are mapped, to nearest font10 (21 px), never font32
        self.assertEqual({"font8": "font10", "font20": "font10"}, font_map)

    def test_parameterized_include_overrides_params_from_text_and_value_attributes(self):
        write_skin_font_xml(self, ARCTIC_FUSE_3_FONT_XML, folder="1080i")
        write_skin_file(self, os.path.join("1080i", "Includes.xml"), ARCTIC_FUSE_3_INCLUDES_XML)
        write_skin_file(self, os.path.join("1080i", "Includes_Font.xml"), ARCTIC_FUSE_3_INCLUDES_FONT_XML)
        ENV.kodi_settings["lookandfeel.font"] = "Default (Unicode)"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(22, fonts["font10"].size)
        self.assertEqual("resource://resource.font.inter.unicode/Inter-Unicode-Regular.ttf",
                         fonts["font10"].filename)
        self.assertAlmostEqual(1.13, fonts["font13"].linespacing, places=2)

    def test_parse_fontsets_without_resolver_yields_empty_fontset_when_include_is_present(self):
        fontsets = skin_fonts.parse_fontsets(ARCTIC_FUSE_3_FONT_XML)
        self.assertEqual({}, skin_fonts.pick_fontset(fontsets, "Default"))
        self.assertEqual({}, skin_fonts.substitutions(skin_fonts.pick_fontset(fontsets, "Default")))

    def test_unresolved_include_returns_empty_without_falling_back_to_other_fontset(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <fonts>
            <fontset id="Default">
                <font><name>font10</name><filename>Some.ttf</filename><size>23</size></font>
            </fontset>
            <fontset id="Broken">
                <include>NoSuchInclude</include>
                <font><name>font32</name><filename>arial.ttf</filename><size>32</size></font>
            </fontset>
        </fonts>"""
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), "<includes />")
        ENV.kodi_settings["lookandfeel.font"] = "Broken"

        self.assertEqual({}, skin_fonts.active_fonts())
        self.assertEqual(({}, {}), skin_fonts.load_active())

    def test_circular_include_is_treated_as_unresolved_and_does_not_loop(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <fonts>
            <fontset id="Default">
                <include>LoopA</include>
                <font><name>font32</name><filename>arial.ttf</filename><size>32</size></font>
            </fontset>
        </fonts>"""
        includes = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include name="LoopA"><include>LoopB</include></include>
            <include name="LoopB"><include>LoopA</include></include>
        </includes>"""
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        self.assertEqual(({}, {}), skin_fonts.load_active())

    def test_conditional_includes_and_first_definition_wins_match_kodi(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <fonts>
            <include file="InlineFonts.xml" />
            <fontset id="Default">
                <include condition="Skin.HasSetting(UseSmall)">SmallFont</include>
                <include condition="Skin.HasSetting(UseLarge)">LargeFont</include>
                <include>SharedFonts</include>
            </fontset>
        </fonts>"""
        inline = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include name="SmallFont">
                <font><name>font10</name><filename>Small.ttf</filename><size>19</size></font>
            </include>
            <include name="LargeFont">
                <font><name>font10</name><filename>Large.ttf</filename><size>29</size></font>
            </include>
        </includes>"""
        includes_root = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include file="First.xml" />
            <include file="Second.xml" />
        </includes>"""
        first = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include name="SharedFonts">
                <font><name>font13</name><filename>First.ttf</filename><size>28</size></font>
            </include>
        </includes>"""
        second = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include name="SharedFonts">
                <font><name>font13</name><filename>Second.ttf</filename><size>40</size></font>
            </include>
        </includes>"""
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "InlineFonts.xml"), inline)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes_root)
        write_skin_file(self, os.path.join("xml", "First.xml"), first)
        write_skin_file(self, os.path.join("xml", "Second.xml"), second)
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        ENV.cond_visibility["Skin.HasSetting(UseSmall)"] = True
        ENV.cond_visibility["Skin.HasSetting(UseLarge)"] = False

        fonts = skin_fonts.active_fonts()
        self.assertEqual(19, fonts["font10"].size)
        self.assertEqual(28, fonts["font13"].size)
        self.assertEqual("First.ttf", fonts["font13"].filename)

    def test_expression_condition_on_fontset_include_bails_out_safely(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <fonts>
            <fontset id="Default">
                <include condition="$EXP[SomeExp]">Font_Default</include>
                <font><name>font32</name><filename>arial.ttf</filename><size>32</size></font>
            </fontset>
        </fonts>"""
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), "<includes />")
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        self.assertEqual(({}, {}), skin_fonts.load_active())

    def test_top_level_include_expanding_fontset_is_resolved(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <fonts>
            <include>AllFontsets</include>
        </fonts>"""
        includes = """<?xml version="1.0" encoding="UTF-8"?>
        <includes>
            <include name="AllFontsets">
                <fontset id="Default">
                    <font><name>font10</name><filename>Some.ttf</filename><size>23</size></font>
                    <font><name>font12</name><filename>Some.ttf</filename><size>25</size></font>
                </fontset>
            </include>
        </includes>"""
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(23, fonts["font10"].size)
        self.assertEqual(25, fonts["font12"].size)

    def test_extra_fontset_in_fonts_folder_also_resolves_includes(self):
        write_skin_font_xml(self, font_xml(("Default", PLEXTUARY)), folder="1080i")
        write_skin_file(self, os.path.join("1080i", "Includes.xml"), ARCTIC_FUSE_3_INCLUDES_XML)
        write_skin_file(self, os.path.join("1080i", "Includes_Font.xml"), ARCTIC_FUSE_3_INCLUDES_FONT_XML)
        write_skin_file(self, os.path.join("fonts", "Custom.xml"),
                        '<?xml version="1.0" encoding="UTF-8"?><fonts>'
                        '<fontset id="Custom"><include>Font_Default</include></fontset></fonts>')
        ENV.kodi_settings["lookandfeel.font"] = "Custom"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(21, fonts["font10"].size)
        self.assertEqual(28, fonts["font13"].size)

    def test_utf8_bom_and_first_font_definition_wins(self):
        xml = ("\ufeff" + '<?xml version="1.0" encoding="UTF-8"?><fonts><fontset id="Default">'
               '<include>BaseFonts</include>'
               '<font><name>font10</name><filename>Override.ttf</filename><size>99</size></font>'
               '</fontset></fonts>')
        includes = ("\ufeff" + '<?xml version="1.0" encoding="UTF-8"?><includes>'
                    '<include name="BaseFonts">'
                    '<font><name>font10</name><filename>First.ttf</filename><size>21</size></font>'
                    '<nested />'
                    '</include></includes>')
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(21, fonts["font10"].size)
        self.assertEqual("First.ttf", fonts["font10"].filename)

    def test_depth_first_include_order_when_child_file_also_appears_later_in_parent(self):
        xml = '<?xml version="1.0" encoding="UTF-8"?><fonts><fontset id="Default"><include>Font_Shared</include></fontset></fonts>'
        includes_root = ('<?xml version="1.0" encoding="UTF-8"?><includes>'
                         '<include file="A.xml" /><include file="B.xml" /></includes>')
        file_a = ('<?xml version="1.0" encoding="UTF-8"?><includes>'
                  '<include file="B.xml" />'
                  '<include name="Font_Shared">'
                  '<font><name>font10</name><filename>A.ttf</filename><size>40</size></font>'
                  '</include></includes>')
        file_b = ('<?xml version="1.0" encoding="UTF-8"?><includes>'
                  '<include name="Font_Shared">'
                  '<font><name>font10</name><filename>B.ttf</filename><size>21</size></font>'
                  '</include></includes>')
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes_root)
        write_skin_file(self, os.path.join("xml", "A.xml"), file_a)
        write_skin_file(self, os.path.join("xml", "B.xml"), file_b)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(21, fonts["font10"].size)
        self.assertEqual("B.ttf", fonts["font10"].filename)

    def test_case_insensitive_font_names_in_substitutions_and_line_heights(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><fonts><fontset id="Default">'
               '<font><name>Font10</name><filename>NotoSans-Regular.ttf</filename><size>21</size></font>'
               '<font><name>font32</name><filename>NotoSans-Regular.ttf</filename><size>32</size></font>'
               '</fontset></fonts>')
        write_skin_font_xml(self, xml)
        write_skin_font(self, "NotoSans-Regular.ttf", NOTO_SANS)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        font_map, line_heights = skin_fonts.load_active()
        self.assertNotIn("font10", font_map)
        self.assertEqual("Font10", font_map["font8"])
        self.assertEqual("Font10", font_map["font20"])
        self.assertAlmostEqual(21 * 1.362, line_heights["font10"], places=1)
        self.assertAlmostEqual(21 * 1.362, line_heights["font8"], places=1)

    def test_inactive_fontset_inside_top_level_include_does_not_disable_active_fontset(self):
        xml = '<?xml version="1.0" encoding="UTF-8"?><fonts><include>AllFontsets</include></fonts>'
        includes = ('<?xml version="1.0" encoding="UTF-8"?><includes>'
                    '<include name="GoodFonts">'
                    '<font><name>font10</name><filename>Good.ttf</filename><size>21</size></font>'
                    '</include>'
                    '<include name="AllFontsets">'
                    '<fontset id="Default"><include>GoodFonts</include></fontset>'
                    '<fontset id="Inactive"><include condition="$EXP[Unknown]">Other</include></fontset>'
                    '</include></includes>')
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(21, fonts["font10"].size)
        self.assertEqual("Good.ttf", fonts["font10"].filename)

    def test_invalid_font_filename_does_not_override_later_valid_definition(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><fonts><fontset id="Default">'
               '<include content="FontsWithBadFirst" />'
               '</fontset></fonts>')
        includes = ('<?xml version="1.0" encoding="UTF-8"?><includes>'
                    '<include name="FontsWithBadFirst"><definition>'
                    '<font><name>font13</name><filename>$PARAM[missing]</filename><size>21</size></font>'
                    '<font><name>font13</name><filename>NotATtf.otf</filename><size>22</size></font>'
                    '<font><name>font13</name><filename>Valid.ttf</filename><size>28</size></font>'
                    '</definition></include></includes>')
        write_skin_font_xml(self, xml)
        write_skin_file(self, os.path.join("xml", "Includes.xml"), includes)
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        fonts = skin_fonts.active_fonts()
        self.assertEqual(28, fonts["font13"].size)
        self.assertEqual("Valid.ttf", fonts["font13"].filename)

    def test_skipped_include_files_are_not_reread_on_subsequent_lookups(self):
        unrelated_tags = []
        for idx in range(20):
            fn = "Unrelated_{:02d}.xml".format(idx)
            write_skin_file(self, os.path.join("xml", fn),
                            '<?xml version="1.0" encoding="UTF-8"?><includes>'
                            '<include name="Unused_{0}"><control type="label" /></include></includes>'.format(idx))
            unrelated_tags.append('<include file="{0}" />'.format(fn))
        write_skin_file(self, os.path.join("xml", "Includes.xml"),
                        '<?xml version="1.0" encoding="UTF-8"?><includes>{0}<include file="Fonts_Tail.xml" /></includes>'
                        .format("".join(unrelated_tags)))
        tail_defs = "".join(
            '<include name="Part_{0}"><font><name>font_p{0}</name><filename>Some.ttf</filename><size>{1}</size></font></include>'
            .format(i, 20 + i) for i in range(5))
        write_skin_file(self, os.path.join("xml", "Fonts_Tail.xml"),
                        '<?xml version="1.0" encoding="UTF-8"?><includes>{0}</includes>'.format(tail_defs))
        font_includes = "".join("<include>Part_{0}</include>".format(i) for i in range(5))
        write_skin_font_xml(self, '<?xml version="1.0" encoding="UTF-8"?><fonts><fontset id="Default">{0}</fontset></fonts>'
                            .format(font_includes))
        ENV.kodi_settings["lookandfeel.font"] = "Default"

        orig_read = skin_fonts._read
        reads = []

        def counting_read(path, binary=False):
            reads.append(path)
            return orig_read(path, binary=binary)

        with mock.patch.object(skin_fonts, "_read", side_effect=counting_read):
            fonts = skin_fonts.active_fonts()

        self.assertEqual(5, len(fonts))
        # Font.xml + Includes.xml + 20 unrelated files + Fonts_Tail.xml = 23 reads max (each file read at most once)
        self.assertEqual(len(reads), len(set(reads)))
        self.assertLessEqual(len(reads), 23)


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

    def test_full_special_path_in_font_xml_is_used_as_is(self):
        xml = font_xml(("Default", P3I_ESTUARY)).replace("Some.ttf", "special://xbmc/media/Fonts/arial.ttf")
        write_skin_font_xml(self, xml)
        media_fonts = os.path.join(ENV.home_dir, "media", "Fonts")
        os.makedirs(media_fonts, exist_ok=True)
        arial = os.path.join(media_fonts, "arial.ttf")
        with open(arial, "wb") as f:
            f.write(NOTO_SANS)
        self.addCleanup(os.remove, arial)
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        line_heights = skin_fonts.load_active()[1]
        self.assertAlmostEqual(23 * 1.362, line_heights["font10"], places=1)

    def test_full_resource_uri_in_font_xml_is_not_prefixed_with_skin_fonts(self):
        uri = "resource://resource.font.inter.unicode/Inter-Unicode-Regular.ttf"
        fonts = {"font10": skin_fonts.Font(23, uri, 1.0)}
        checked = []

        def fake_exists(path):
            checked.append(path)
            return path == uri

        with mock.patch.object(skin_fonts.xbmcvfs, "exists", side_effect=fake_exists), \
                mock.patch.object(skin_fonts, "_read", return_value=NOTO_SANS) as read_mock:
            line_heights = skin_fonts.active_line_heights(fonts, {})

        self.assertEqual([uri], checked)
        read_mock.assert_called_once_with(uri, binary=True)
        self.assertAlmostEqual(23 * 1.362, line_heights["font10"], places=1)

    def test_absolute_filesystem_path_in_font_xml_is_used_as_is(self):
        fd, font_path = tempfile.mkstemp(suffix=".ttf")
        os.close(fd)
        with open(font_path, "wb") as f:
            f.write(NOTO_SANS)
        self.addCleanup(os.remove, font_path)
        write_skin_font_xml(self, font_xml(("Default", P3I_ESTUARY)).replace("Some.ttf", font_path))
        ENV.kodi_settings["lookandfeel.font"] = "Default"
        line_heights = skin_fonts.load_active()[1]
        self.assertAlmostEqual(23 * 1.362, line_heights["font10"], places=1)

    def test_missing_full_path_falls_back_to_global_fonts_folder(self):
        media_fonts = os.path.join(ENV.home_dir, "media", "Fonts")
        os.makedirs(media_fonts, exist_ok=True)
        fallback = os.path.join(media_fonts, "Fallback.ttf")
        with open(fallback, "wb") as f:
            f.write(NOTO_SANS)
        self.addCleanup(os.remove, fallback)
        fonts = {"font10": skin_fonts.Font(23, "resource://missing.addon/Fallback.ttf", 1.0)}
        line_heights = skin_fonts.active_line_heights(fonts, {})
        self.assertAlmostEqual(23 * 1.362, line_heights["font10"], places=1)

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
