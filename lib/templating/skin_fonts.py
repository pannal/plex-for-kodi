# coding=utf-8
"""
Fonts the active skin doesn't define.

Kodi reads fonts only from the active skin's Font.xml and draws a name it doesn't know with font13
(GUIFontManager::GetFont), 30 px in Estuary and Plextuary. Our windows are laid out for Plextuary's font
table; other skins lack some of its names (p3i.Estuary has no font20, stock Estuary no font8 or font20),
so those labels came out much larger and were cut off. Rendering swaps each missing name for the skin's
own font of the same weight that is nearest in size.
"""
from __future__ import absolute_import

import json
import re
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

# Where a skin keeps Font.xml: its xml folder, or a resolution folder in older skins (CSkinInfo::GetSkinPath)
FONT_XML_FOLDERS = ("xml", "1080i", "720p", "16x9", "21x9", "4x3")


def parse_fontsets(text):
    """Every <fontset> in a Font.xml, in file order: [(id, {font name: size})]."""
    fontsets = []
    for fontset in ET.fromstring(text).findall("fontset"):
        fonts = {}
        for font in fontset.findall("font"):
            name, size = (font.findtext("name") or "").strip(), (font.findtext("size") or "20").strip()
            if name:
                try:
                    fonts[name] = int(size)
                except ValueError:
                    fonts[name] = 20  # Kodi's own default size (GUIFontManager::LoadFonts)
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
        available = [(fonts[name], name) for name in wanted if name in fonts]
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


def _read(path):
    f = xbmcvfs.File(path)
    try:
        return f.read()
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


def active_substitutions():
    """substitutions() for the active skin; {} when its fonts can't be read (the windows then stay as written)."""
    try:
        fonts = active_fonts()
    except Exception:  # noqa: BLE001 - a skin's odd Font.xml must never keep the add-on from starting
        ERROR("Couldn't read the skin's fonts")
        return {}
    font_map = substitutions(fonts or {})
    if font_map:
        LOG("Skin {} lacks fonts we use; drawing them with: {}", xbmc.getSkinDir(), font_map)
    return font_map
