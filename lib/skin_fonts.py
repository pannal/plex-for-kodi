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
import copy
import html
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
# (width, height) of the active skin's matched <res> from special://skin/addon.xml
DEFAULT_SKIN_RESOLUTION = (1920, 1080)
_skin_resolution = DEFAULT_SKIN_RESOLUTION


# Matches <include ... file=...> tags so unrelated include files can skip XML parsing unless they load sub-files
_INCLUDE_FILE_RE = re.compile(r"<include\b[^>]*\bfile\s*=")
# Matches <include ... name="..."> definitions so skipped files are indexed once and never re-read
_INCLUDE_NAME_RE = re.compile(r"""<include\b[^>]*\bname\s*=\s*(['"])([^'"]+)\1""")


def _number(text, default, kind=float):
    try:
        return kind((text or "").strip())
    except ValueError:
        return default


def _is_full_path(path):
    """True for VFS URIs (special://, resource://, ...) and absolute OS paths."""
    return ("://" in path or path.startswith(("/", "\\"))
            or (len(path) >= 2 and path[0].isalpha() and path[1] == ":"))


def _font_file_candidates(filename):
    """Candidate VFS paths Kodi tries for a font filename (GUIFontManager::LoadTTF)."""
    basename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    first = filename if _is_full_path(filename) else FONT_FILE_FOLDERS[0] + filename
    return tuple(dict.fromkeys((first,) + tuple(folder + basename for folder in FONT_FILE_FOLDERS[1:])))


def _eval_condition(condition):
    """Evaluate a Kodi XML condition; None when it uses $EXP[...] which we cannot safely expand."""
    if not condition:
        return True
    if "$EXP[" in condition:
        return None
    return bool(xbmc.getCondVisibility(condition))


def _extract_params(element, value_attr):
    """Collect <param name="..."> children: value_attr first, else element text; first definition wins."""
    params = {}
    found = False
    for child in element:
        if child.tag != "param":
            continue
        found = True
        name = (child.get("name") or "").strip()
        if not name or name in params:
            continue
        val = child.get(value_attr)
        if val is None:
            val = child.text or ""
        params[name] = val
    return params, found


def _find_end_bracket(text, start):
    depth = 1
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _resolve_params_text(text, params):
    """Replace $PARAM[name] in text with params.get(name, ''), matching CGUIIncludes::ResolveParameters."""
    if not text or "$PARAM[" not in text:
        return text, "none"
    out = []
    index = 0
    total = 0
    undefined = 0
    prefix = "$PARAM["
    while True:
        start = text.find(prefix, index)
        if start == -1:
            break
        val_start = start + len(prefix)
        end = _find_end_bracket(text, val_start)
        if end == -1:
            break
        out.append(text[index:start])
        name = text[val_start:end]
        total += 1
        if name in params:
            out.append(params[name])
        else:
            undefined += 1
        index = end + 1
    if index == 0:
        return text, "none"
    out.append(text[index:])
    result = "".join(out)
    if total == 1 and undefined == 1 and result == "":
        return result, "single_undefined"
    return result, "resolved"


def _resolve_params_node(node, params, parent_is_include=False):
    """Apply params across node's attributes, text, and descendants; returns False if node should be removed."""
    for attr, val in list(node.attrib.items()):
        new_val, status = _resolve_params_text(val, params)
        if status == "single_undefined" and node.tag == "param" and attr == "value" and parent_is_include:
            # Forwarding an undefined param to a nested include must not overwrite that include's default
            return False
        if status != "none":
            node.set(attr, new_val)
    new_text, status = _resolve_params_text(node.text, params)
    if status == "single_undefined" and node.tag == "param" and parent_is_include:
        return False
    if status != "none":
        node.text = new_text
    child_parent_is_include = node.tag == "include"
    for child in list(node):
        if not _resolve_params_node(child, params, parent_is_include=child_parent_is_include):
            node.remove(child)
    return True


def _insert_nested(element, include_call):
    """Replace any <nested> marker with non-<param> children from include_call (CGUIIncludes::InsertNested)."""
    nested_children = [child for child in include_call if child.tag != "param"]
    if element.tag == "nested":
        return [copy.deepcopy(child) for child in nested_children]
    cloned = copy.deepcopy(element)
    idx = 0
    while idx < len(cloned):
        if cloned[idx].tag == "nested":
            clones = [copy.deepcopy(child) for child in nested_children]
            cloned[idx:idx + 1] = clones
            idx += len(clones)
        else:
            idx += 1
    return [cloned]


class _SkinIncludes(object):
    """
    Lazy loader for the active skin's <include> definitions, preserving Kodi's DFS first-definition-wins order.

    Entries in _entries are either parsed {name: (body_elements, default_params)} dicts or unparsed VFS file
    paths. Files are marked processed only when visited (matching Kodi's recursive Load_Internal) and skipped
    files without nested file includes are indexed once in _deferred_files so each file is read at most once.
    """

    def __init__(self, xml_folder):
        self._folder = xml_folder
        self._entries = []
        self._processed_paths = set()
        self._deferred_files = {}
        self._initialized = False

    def _ensure_initialized(self):
        if self._initialized:
            return
        self._initialized = True
        root_path = self._resolve_file_path("Includes.xml")
        if root_path:
            self._entries.append(root_path)

    def _resolve_file_path(self, filename):
        if _is_full_path(filename):
            return filename
        folders = (self._folder,) + tuple(f for f in FONT_XML_FOLDERS if f != self._folder) if self._folder else FONT_XML_FOLDERS
        for folder in folders:
            candidate = "special://skin/{}/{}".format(folder, filename)
            if xbmcvfs.exists(candidate):
                return candidate
        return None

    def add_file(self, filename):
        """Queue an include file referenced via <include file="..."/> (after Includes.xml, as Kodi does)."""
        self._ensure_initialized()
        path = self._resolve_file_path(filename)
        if path and path not in self._processed_paths:
            self._entries.append(path)

    def _parse_include_text(self, text):
        try:
            root = ET.fromstring(text.lstrip("\ufeff"))
        except ET.ParseError:
            return []
        if root.tag.lower() != "includes":
            return []
        chunks = []
        current_defs = {}
        for child in root:
            if child.tag != "include":
                continue
            name = child.get("name")
            if name and len(child):
                if name in current_defs:
                    continue
                definition = child.find("definition")
                default_params, has_params = _extract_params(child, "default")
                if has_params and definition is None:
                    continue
                body = list(definition if definition is not None else child)
                current_defs[name] = (body, default_params)
            elif child.get("file"):
                cond = _eval_condition(child.get("condition"))
                if not cond:
                    continue
                sub_path = self._resolve_file_path(child.get("file"))
                if sub_path and sub_path not in self._processed_paths:
                    if current_defs:
                        chunks.append(current_defs)
                        current_defs = {}
                    chunks.append(sub_path)
        if current_defs:
            chunks.append(current_defs)
        return chunks

    def find(self, target):
        self._ensure_initialized()
        i = 0
        while i < len(self._entries):
            entry = self._entries[i]
            if isinstance(entry, dict):
                if target in entry:
                    return entry[target]
                i += 1
                continue
            if entry in self._processed_paths:
                del self._entries[i]
                continue
            deferred = self._deferred_files.get(entry)
            if deferred is not None:
                names, text = deferred
                if target not in names:
                    i += 1
                    continue
                self._deferred_files.pop(entry, None)
                self._processed_paths.add(entry)
                self._entries[i:i + 1] = self._parse_include_text(text)
                continue
            if not xbmcvfs.exists(entry):
                self._processed_paths.add(entry)
                del self._entries[i]
                continue
            try:
                text = _read(entry)
            except Exception:  # noqa: BLE001 - a missing/unreadable include file must not abort lookup
                self._processed_paths.add(entry)
                del self._entries[i]
                continue
            if not _INCLUDE_FILE_RE.search(text):
                names = frozenset(html.unescape(m.group(2)) for m in _INCLUDE_NAME_RE.finditer(text))
                if not names:
                    self._processed_paths.add(entry)
                    del self._entries[i]
                    continue
                if target not in names:
                    self._deferred_files[entry] = (names, text)
                    i += 1
                    continue
            self._processed_paths.add(entry)
            self._entries[i:i + 1] = self._parse_include_text(text)
        return None


def _resolve_includes(node, includes, active_stack=None, recurse_children=True):
    """
    Expand <include> children of node in place. Returns False if any include cannot be resolved safely
    (missing definition, cycle, unresolvable $EXP[...] condition, or no resolver supplied).
    """
    if active_stack is None:
        active_stack = frozenset()
    idx = 0
    while idx < len(node):
        child = node[idx]
        if child.tag != "include":
            if (recurse_children and child.find(".//include") is not None
                    and not _resolve_includes(child, includes, active_stack, recurse_children=True)):
                return False
            idx += 1
            continue
        if includes is None:
            return False
        file_attr = child.get("file")
        if file_attr:
            includes.add_file(file_attr)
        cond = _eval_condition(child.get("condition"))
        if cond is None:
            return False
        if not cond:
            node.remove(child)
            continue
        content = child.get("content")
        if content is not None:
            name = content
            call_params, _ = _extract_params(child, "value")
        else:
            name = (child.text or "").strip()
            call_params = {}
        if not name:
            # File-only <include file="..."/> or empty <include/>
            node.remove(child)
            continue
        if name in active_stack:
            return False
        defn = includes.find(name)
        if defn is None:
            return False
        body_elems, default_params = defn
        merged_params = dict(default_params)
        merged_params.update(call_params)
        expanded = []
        for elem in body_elems:
            for cloned in _insert_nested(elem, child):
                if _resolve_params_node(cloned, merged_params, parent_is_include=(node.tag == "include")):
                    expanded.append(cloned)
        # Resolve nested includes inside the expanded block with cycle tracking before splicing in
        wrapper = ET.Element("_expanded")
        wrapper[:] = expanded
        if not _resolve_includes(wrapper, includes, active_stack | {name}, recurse_children=recurse_children):
            return False
        resolved_children = list(wrapper)
        node[idx:idx + 1] = resolved_children
        idx += len(resolved_children)
    return True


def _parse_fontset_element(fontset, includes=None):
    """{font name: Font} for one <fontset>, or {} if an <include> inside it cannot be resolved."""
    if fontset.find(".//include") is not None and not _resolve_includes(fontset, includes):
        return {}
    fonts = {}
    seen = set()
    for font in fontset.findall("font"):
        name = (font.findtext("name") or "").strip()
        filename = (font.findtext("filename") or "").strip()
        # Kodi skips fonts without a .ttf filename (GUIFontManager::LoadFonts) and keeps the first valid one
        if name and filename.lower().endswith(".ttf") and name.lower() not in seen:
            seen.add(name.lower())
            # Kodi's own defaults: 20 px, a line spacing of 1 (GUIFontManager::LoadFonts)
            fonts[name] = Font(_number(font.findtext("size"), 20, int), filename,
                               _number(font.findtext("linespacing"), 1.0))
    return fonts


def _fontset_elements(text, includes=None):
    """<fontset> elements in a Font.xml after resolving any top-level <include> children of <fonts>."""
    root = ET.fromstring(text.lstrip("\ufeff"))
    if root.find("include") is not None and not _resolve_includes(root, includes, recurse_children=False):
        return []
    return root.findall("fontset")


def parse_fontsets(text, includes=None):
    """Every <fontset> in a Font.xml, in file order: [(id, {font name: Font})]."""
    return [(fontset.get("id", ""), _parse_fontset_element(fontset, includes))
            for fontset in _fontset_elements(text, includes)]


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


def _fonts_by_lower(fonts):
    """{lower font name: (actual name, Font)}, first definition wins (GUIFontManager::GetFont)."""
    by_lower = {}
    for actual_name, font in fonts.items():
        key = actual_name.lower()
        if key not in by_lower:
            by_lower[key] = (actual_name, font)
    return by_lower


def substitutions(fonts):
    """{name the skin lacks: the skin's nearest font of the same weight} for the names our templates use."""
    if not fonts:
        return {}
    by_lower = _fonts_by_lower(fonts)
    result = {}
    for wanted in (REGULAR, BOLD):
        available = [(by_lower[name.lower()][1].size, by_lower[name.lower()][0])
                     for name in wanted if name.lower() in by_lower]
        if not available:
            continue
        for name, size in wanted.items():
            if name.lower() not in by_lower:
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


def parse_skin_resolutions(text):
    """Return [(width, height, display_ratio), ...] from a skin's addon.xml <extension point='xbmc.gui.skin'>."""
    try:
        root = ET.fromstring(text.lstrip("\ufeff"))
    except ET.ParseError:
        return []
    resolutions = []
    for ext in root.findall("extension"):
        if ext.get("point") != "xbmc.gui.skin":
            continue
        for res in ext.findall("res"):
            w = _number(res.get("width"), 0, int)
            h = _number(res.get("height"), 0, int)
            if w <= 0 or h <= 0:
                continue
            raw_aspect = (res.get("aspect") or "").strip()
            aspect = 0.0
            if ":" in raw_aspect:
                parts = raw_aspect.split(":", 1)
                num, den = _number(parts[0], 0.0), _number(parts[1], 0.0)
                if num > 0 and den > 0:
                    aspect = num / den
            elif raw_aspect:
                aspect = _number(raw_aspect, 0.0)
            resolutions.append((w, h, aspect if aspect > 0 else w / float(h)))
    return resolutions


def pick_skin_resolution(resolutions, display_res):
    """Pick the closest skin <res> (width, height) using Kodi's CSkinInfo::closestRes comparator."""
    if not resolutions or not display_res or len(display_res) < 2 or not display_res[0] or not display_res[1]:
        return DEFAULT_SKIN_RESOLUTION
    tw, th = float(display_res[0]), float(display_res[1])
    target_ar = tw / th
    best = min(resolutions, key=lambda r: (abs(r[2] - target_ar), abs(r[1] - th), abs(r[0] - tw)))
    return (best[0], best[1])


def active_skin_resolution(display_res=None):
    """(width, height) of the active Kodi skin's matched <res>, or (1920, 1080) when unavailable."""
    if not display_res:
        return DEFAULT_SKIN_RESOLUTION
    try:
        path = "special://skin/addon.xml"
        if not xbmcvfs.exists(path):
            return DEFAULT_SKIN_RESOLUTION
        resolutions = parse_skin_resolutions(_read(path))
        return pick_skin_resolution(resolutions, display_res)
    except Exception:  # noqa: BLE001 - unreadable skin addon.xml falls back to 16:9 default
        return DEFAULT_SKIN_RESOLUTION


def set_skin_resolution(res):
    global _skin_resolution
    if res and len(res) >= 2 and res[0] and res[1]:
        _skin_resolution = (int(res[0]), int(res[1]))
    else:
        _skin_resolution = DEFAULT_SKIN_RESOLUTION


def skin_resolution():
    """Active Kodi skin's matched <res> (width, height) from the last load_active()/refreshDisplayResolution()."""
    return _skin_resolution


def render_key(font_map, line_heights, skin_resolution=None):
    """What the rendered windows depend on, as stored text: '{}' when the skin needs nothing (Plextuary at 16:9)."""
    taller = taller_lines(line_heights)
    non_default_res = (
        skin_resolution is not None
        and len(skin_resolution) >= 2
        and (int(skin_resolution[0]), int(skin_resolution[1])) != DEFAULT_SKIN_RESOLUTION
    )
    if not font_map and not taller and not non_default_res:
        return "{}"
    payload = {"fonts": font_map, "lines": taller}
    if non_default_res:
        payload["skin_res"] = [int(skin_resolution[0]), int(skin_resolution[1])]
    return json.dumps(payload, sort_keys=True)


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


def _pick_fontset_element(elements, fontset_id):
    wanted = (fontset_id or "").lower()
    for fontset in elements:
        if fontset.get("id", "").lower() == wanted:
            return fontset
    return None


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
    includes = _SkinIncludes(folder)
    elements = _fontset_elements(_read(path), includes)
    chosen = _pick_fontset_element(elements, fontset_id)
    if chosen is None:
        # Kodi lists a missing folder as empty
        extra = sorted(f for f in xbmcvfs.listdir("special://skin/fonts/")[1] if f.lower().endswith(".xml"))
        for name in extra:
            chosen = _pick_fontset_element(_fontset_elements(_read("special://skin/fonts/" + name), includes),
                                           fontset_id)
            if chosen is not None:
                break
    if chosen is None and elements:
        chosen = elements[0]
    if chosen is None:
        return None
    return _parse_fontset_element(chosen, includes)


def _font_line_ratios(fonts):
    """{font file name: line height in em} for the files fonts use, where Kodi would find them."""
    ratios = {}
    for filename in {font.filename for font in fonts.values() if font.filename}:
        for candidate in _font_file_candidates(filename):
            if xbmcvfs.exists(candidate):
                ratios[filename] = line_ratio(_read(candidate, binary=True))
                break
    return ratios


def active_line_heights(fonts, font_map):
    """{name our templates use: the skin's line height for it, in skin pixels}, after font_map's substitutions."""
    by_lower = _fonts_by_lower(fonts)
    used = {}
    for name in DESIGNED_SIZES:
        target = font_map.get(name, name).lower()
        if target in by_lower:
            used[name] = by_lower[target][1]
    ratios = _font_line_ratios(used)
    line_heights = {}
    for name, font in used.items():
        ratio = ratios.get(font.filename)
        if ratio:
            line_heights[name] = round(font.size * ratio * font.linespacing, 2)
    return line_heights


def load_active(display_resolution=None):
    """
    (font_map, line_heights) for the active skin, also kept for line_height(); ({}, {}) when its fonts can't be
    read: the windows then stay as written. Also caches the active skin's matched <res> when display_resolution is given.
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
    set_skin_resolution(active_skin_resolution(display_resolution) if display_resolution else DEFAULT_SKIN_RESOLUTION)
    return font_map, line_heights
