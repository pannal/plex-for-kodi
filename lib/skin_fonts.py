# coding=utf-8
"""
Fonts and line heights the active skin doesn't share with Plextuary.

Kodi reads fonts only from the active skin's Font.xml and draws a name it doesn't know with font13
(GUIFontManager::GetFont), 30 px in Estuary and Plextuary. Our windows are laid out for Plextuary's Default
font set (Inter UI): other skins lack some of its names (p3i.Estuary has no font20, stock Estuary no font8 or
font20), and their typefaces can have taller lines (Noto Sans: 1.36 em, Inter UI: 1.21 em), so labels came out
much larger and the last line of a text box was cut off.

At render time we read the skin's font set: a name it lacks is drawn with its nearest font of the same weight,
and a text box a few lines tall gets as many of the skin's lines when they are taller than Inter's. Dialogs that
size their text from Python ask line_height() for the same.
"""
from __future__ import absolute_import

import collections
import json
import math
import re
import struct
import xml.etree.ElementTree as ET

from kodi_six import xbmc, xbmcvfs

from lib.logging import log as LOG, log_error as ERROR

# The font names our templates use, with the size (in 1080p skin pixels) each is laid out for: Plextuary's
# Default set. Bold names stand in only for bold ones. font_title is left out: no skin we know defines it,
# so it stays font13 everywhere, as before.
REGULAR = {"font8": 18, "font10": 23, "font12": 25, "font13": 30, "font14": 33, "font20": 20, "font32": 32,
           "font45": 45}
BOLD = {"font20_title": 20, "font25_title": 25, "font30_title": 30, "font32_title": 32, "font45_title": 45,
        "WeatherTemp": 120}
DESIGNED_SIZES = dict(REGULAR, **BOLD)

# Lines of Inter UI, in em (its hhea: ascender 1984, descender -494, no line gap, 2048 units to the em): the
# line height our text boxes are laid out for. Kodi's line height is FreeType's, from the same table
# (CGUIFontTTF::GetLineHeight).
DESIGNED_LINE_RATIO = (1984 + 494) / 2048.0
# Text boxes up to this many lines get room for the skin's taller lines; bigger ones scroll or page anyway,
# and growing them by a few pixels a line could push them past their frames.
MAX_FIT_LINES = 4

# Where a skin keeps Font.xml: its xml folder, or a resolution folder in older skins (CSkinInfo::GetSkinPath)
FONT_XML_FOLDERS = ("xml", "1080i", "720p", "16x9", "21x9", "4x3")
# Where Kodi looks for a font file Font.xml names (GUIFontManager::LoadTTF)
FONT_FILE_FOLDERS = ("special://skin/fonts/", "special://home/media/Fonts/", "special://xbmc/media/Fonts/")

Font = collections.namedtuple("Font", "size filename linespacing")

# {font name: line height in skin pixels} of the active skin, from the last load_active()
_line_heights = {}  # type: dict


def _number(text, default, kind=float):
    try:
        return kind((text or "").strip())
    except ValueError:
        return default


def parse_fontsets(text):
    """Every <fontset> in a Font.xml, in file order: [(id, {font name: Font})]."""
    fontsets = []
    for fontset in ET.fromstring(text).findall("fontset"):
        fonts = {}
        for font in fontset.findall("font"):
            name = (font.findtext("name") or "").strip()
            if name:
                # Kodi's own defaults: 20 px, a line spacing of 1 (GUIFontManager::LoadFonts)
                fonts[name] = Font(_number(font.findtext("size"), 20, int), (font.findtext("filename") or "").strip(),
                                   _number(font.findtext("linespacing"), 1.0))
        fontsets.append((fontset.get("id", ""), fonts))
    return fontsets


def pick_fontset(fontsets, fontset_id):
    """The fonts of fontset_id (compared case-insensitively, as Kodi does), or None."""
    for set_id, fonts in fontsets:
        if set_id.lower() == (fontset_id or "").lower():
            return fonts
    return None


def parse_fontset(text, fontset_id):
    """The fonts Kodi loads from one Font.xml: the named set, else the file's first one."""
    fontsets = parse_fontsets(text)
    fonts = pick_fontset(fontsets, fontset_id)
    if fonts is None and fontsets:
        fonts = fontsets[0][1]
    return fonts or {}


def substitutions(fonts):
    """{name the skin lacks: the skin's nearest font of the same weight} for the names our templates use."""
    if not fonts:
        return {}
    result = {}
    for wanted in (REGULAR, BOLD):
        available = [(fonts[name].size, name) for name in wanted if name in fonts]
        if not available:
            continue
        for name, size in wanted.items():
            if name not in fonts:
                # nearest size; on a tie the smaller font, so text that fit before still fits
                result[name] = min(available, key=lambda item: (abs(item[0] - size), item[0]))[1]
    return result


def apply(rendered, font_map):
    """Rendered window XML with each <font> name in font_map replaced by its substitute."""
    if not font_map:
        return rendered
    pattern = re.compile(r"<font>\s*(%s)\s*</font>" % "|".join(re.escape(name) for name in font_map))
    return pattern.sub(lambda m: "<font>%s</font>" % font_map[m.group(1)], rendered)


def line_ratio(data):
    """A TrueType/OpenType font's line height in em (hhea ascender - descender + line gap), or None."""
    try:
        num_tables = struct.unpack_from(">H", data, 4)[0]
        tables = {}
        for i in range(num_tables):
            tag, _checksum, offset, _length = struct.unpack_from(">4sIII", data, 12 + 16 * i)
            tables[tag] = offset
        units_per_em = struct.unpack_from(">H", data, tables[b"head"] + 18)[0]
        ascender, descender, line_gap = struct.unpack_from(">hhh", data, tables[b"hhea"] + 4)
    except (struct.error, KeyError):
        return None
    if units_per_em <= 0 or ascender - descender <= 0:
        return None
    return (ascender - descender + line_gap) / float(units_per_em)


def fit_textboxes(rendered, line_heights, scale=1.0):
    """
    Rendered window XML whose text boxes, each laid out for up to MAX_FIT_LINES whole lines of Inter, hold as
    many of the skin's lines where those are taller. Kodi draws a text box's lines a line height apart and cuts
    them off at its bottom edge (CGUITextBox::Render), so a box a line height short loses half its last line.
    """
    line_heights = taller_lines(line_heights or {})
    if not line_heights:
        return rendered

    def fit(match):
        box = match.group(0)
        font = re.search(r"<font>\s*([^<\s]+)\s*</font>", box)
        height = re.search(r"<height>\s*([0-9.]+)\s*</height>", box)
        if not font or not height or font.group(1) not in line_heights:
            return box
        designed = designed_line_height(font.group(1)) * scale
        actual = line_heights[font.group(1)] * scale
        lines = int(float(height.group(1)) / designed)
        if not 1 <= lines <= MAX_FIT_LINES:
            return box
        fitted = int(math.ceil(float(height.group(1)) + lines * (actual - designed)))
        return box[:height.start(1)] + str(fitted) + box[height.end(1):]

    return re.sub(r'<control type="textbox"[^>]*>.*?</control>', fit, rendered, flags=re.S)


def designed_line_height(name):
    """The line height font name's text is laid out for, in skin pixels (Inter UI at its Plextuary size)."""
    return DESIGNED_SIZES[name] * DESIGNED_LINE_RATIO


def taller_lines(line_heights):
    """The line heights taller than designed; under 0.05 px over is rounding (they are kept to 2 decimals)."""
    return {name: height for name, height in line_heights.items()
            if name in DESIGNED_SIZES and height > designed_line_height(name) + 0.05}


def render_key(font_map, line_heights):
    """What the rendered windows depend on, as stored text: '{}' when the skin needs nothing (Plextuary)."""
    taller = taller_lines(line_heights)
    if not font_map and not taller:
        return "{}"
    return json.dumps({"fonts": font_map, "lines": taller}, sort_keys=True)


def set_line_heights(line_heights):
    _line_heights.clear()
    _line_heights.update(line_heights)


def line_height(name, designed):
    """The active skin's line height for font name, in skin pixels; never less than designed."""
    return max(designed, _line_heights.get(name, 0))


def _read(path, binary=False):
    f = xbmcvfs.File(path)
    try:
        return f.readBytes() if binary else f.read()
    finally:
        f.close()


def _active_fontset_id():
    command = {"jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue",
               "params": {"setting": "lookandfeel.font"}}
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(command)))["result"]["value"]
    except (KeyError, TypeError, ValueError):
        return "Default"


def active_fonts():
    """
    The fonts Kodi has loaded for the active skin and font set, the way GUIFontManager::LoadFonts finds them:
    the set in Font.xml, else in the skin's fonts/*.xml, else Font.xml's first set. None when unreadable.
    """
    fontset_id = _active_fontset_id()
    for folder in FONT_XML_FOLDERS:
        path = "special://skin/{}/Font.xml".format(folder)
        if xbmcvfs.exists(path):
            break
    else:
        return None
    fontsets = parse_fontsets(_read(path))
    fonts = pick_fontset(fontsets, fontset_id)
    if fonts is None:
        # Kodi lists a missing folder as empty
        extra = sorted(f for f in xbmcvfs.listdir("special://skin/fonts/")[1] if f.lower().endswith(".xml"))
        for name in extra:
            fonts = pick_fontset(parse_fontsets(_read("special://skin/fonts/" + name)), fontset_id)
            if fonts is not None:
                break
    if fonts is None and fontsets:
        fonts = fontsets[0][1]
    return fonts


def _font_line_ratios(fonts):
    """{font file name: line height in em} for the files fonts use, where Kodi would find them."""
    ratios = {}
    for filename in {font.filename for font in fonts.values() if font.filename}:
        for folder in FONT_FILE_FOLDERS:
            if xbmcvfs.exists(folder + filename):
                ratios[filename] = line_ratio(_read(folder + filename, binary=True))
                break
    return ratios


def active_line_heights(fonts, font_map):
    """{name our templates use: the skin's line height for it, in skin pixels}, after font_map's substitutions."""
    ratios = _font_line_ratios(fonts)
    line_heights = {}
    for name in DESIGNED_SIZES:
        font = fonts.get(font_map.get(name, name))
        ratio = font and ratios.get(font.filename)
        if ratio:
            line_heights[name] = round(font.size * ratio * font.linespacing, 2)
    return line_heights


def load_active():
    """
    (font_map, line_heights) for the active skin, also kept for line_height(); ({}, {}) when its fonts can't be
    read: the windows then stay as written.
    """
    try:
        fonts = active_fonts() or {}
        font_map = substitutions(fonts)
        line_heights = active_line_heights(fonts, font_map)
    except Exception:  # noqa: BLE001 - a skin's odd Font.xml or font file must never keep the add-on from starting
        ERROR("Couldn't read the skin's fonts")
        font_map, line_heights = {}, {}
    if font_map:
        LOG("Skin {} lacks fonts we use; drawing them with: {}", xbmc.getSkinDir(), font_map)
    set_line_heights(line_heights)
    return font_map, line_heights
