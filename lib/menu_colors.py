"""
Dynamic and static colour palettes for Modern (2027) floating menus.

Menus tint tiny static 9-slice white textures on the GPU via Kodi's
<colordiffuse>$INFO[Window(10000).Property(script.plex.menu.*)]</colordiffuse>, avoiding
per-colour texture baking, Pillow imports, and disk I/O.

Resolution order (derive_palette()):
1. In-playback OSD menus (neutral=True) always use NEUTRAL_PALETTE across
   all servers (Plex, Jellyfin, Silo) so live video frames stay unobstructed.
2. Static background mode (dynamic=False) uses NEUTRAL_PALETTE for pure
   OLED black and any achromatic/neutral gray, and derives a matching tonal
   ramp for coloured static hexes (e.g. custom plum #352630).
3. Dynamic background mode (dynamic=True) derives a matching tonal ramp
   from the active window's 4-corner panel colours, falling back to
   NEUTRAL_PALETTE when the corners are empty or achromatic.
"""

import colorsys
import functools
import math
import threading

KEYS = (
    'menu.surface',
    'menu.border',
    'menu.sheen',
    'menu.focus',
    'menu.focus_border',
    'menu.accent',
    'menu.accent_focus',
    'menu.divider',
    'menu.text',
    'menu.subtext',
    'menu.chevron',
    'menu.heading',
    'menu.chip',
    'menu.trigger',
    'menu.trigger_border',
)

# Zero-chroma neutral charcoal palette (~96% opaque F5 surface) for OLED black,
# neutral gray static backgrounds, achromatic artwork, and all in-playback OSD menus.
NEUTRAL_PALETTE = {
    'menu.surface': 'F51E1E20',
    'menu.border': '26FFFFFF',
    'menu.sheen': '14FFFFFF',
    'menu.focus': 'FF4B4B50',
    'menu.focus_border': '30FFFFFF',
    'menu.accent': 'FF8C8C96',
    'menu.accent_focus': 'FFB2B2BC',
    'menu.divider': '1EFFFFFF',
    'menu.text': 'FFF2F2F4',
    'menu.subtext': 'FFA6A6AE',
    'menu.chevron': '66FFFFFF',
    'menu.heading': 'FFC6C6CE',
    'menu.chip': 'CC242426',
    'menu.trigger': 'E6303033',
    'menu.trigger_border': '48FFFFFF',
}

# Saturation/chroma threshold below which a colour is treated as neutral gray/black.
_ACHROMATIC_SAT_MAX = 0.06
_ACHROMATIC_CHROMA_MAX = 0.025

# Corner weights in BaseFunctions.PANEL_CORNERS order: topLeft, topRight, bottomLeft, bottomRight.
# Left corners carry slightly more weight because anchored menus sit over the left/middle region.
_CORNER_WEIGHTS = (1.35, 1.0, 1.35, 1.0)
_HEX_DIGITS = frozenset('0123456789abcdef')


def parse_hex_rgb(code):
    """Parse #RRGGBB, RRGGBB, AARRGGBB, or 0xAARRGGBB into (r, g, b) floats in [0, 1], or None."""
    if not code or not isinstance(code, str):
        return None
    cleaned = code.strip().lower()
    if cleaned.startswith('#'):
        cleaned = cleaned[1:]
    elif cleaned.startswith('0x'):
        cleaned = cleaned[2:]
    # int() would accept signs and spaces, and an 8-digit code's alpha is never read: check every character.
    if len(cleaned) not in (6, 8) or not _HEX_DIGITS.issuperset(cleaned):
        return None
    if len(cleaned) == 8:
        cleaned = cleaned[2:]
    try:
        return (
            int(cleaned[0:2], 16) / 255.0,
            int(cleaned[2:4], 16) / 255.0,
            int(cleaned[4:6], 16) / 255.0,
        )
    except ValueError:
        return None


def _is_achromatic(rgb):
    r, g, b = rgb
    chroma = max(r, g, b) - min(r, g, b)
    if chroma < _ACHROMATIC_CHROMA_MAX:
        return True
    _, sat, _ = colorsys.rgb_to_hsv(r, g, b)
    return sat < _ACHROMATIC_SAT_MAX


def _linearize(channel):
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb):
    """WCAG 2.1 relative luminance for an (r, g, b) tuple in [0, 1]."""
    r, g, b = rgb
    return 0.2126 * _linearize(r) + 0.7152 * _linearize(g) + 0.0722 * _linearize(b)


def contrast_ratio(rgb_a, rgb_b):
    """WCAG 2.1 contrast ratio (>= 1.0) between two (r, g, b) tuples in [0, 1]."""
    la = relative_luminance(rgb_a)
    lb = relative_luminance(rgb_b)
    lighter = max(la, lb)
    darker = min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def _argb(alpha, rgb):
    r, g, b = rgb
    a_byte = max(0, min(255, round(alpha * 255)))
    r_byte = max(0, min(255, round(r * 255)))
    g_byte = max(0, min(255, round(g * 255)))
    b_byte = max(0, min(255, round(b * 255)))
    return f'{a_byte:02X}{r_byte:02X}{g_byte:02X}{b_byte:02X}'


def _clamp_focus_contrast(hue, sat, val, min_ratio=4.6, fg_rgb=(1.0, 1.0, 1.0)):
    rgb = colorsys.hsv_to_rgb(hue, sat, val)
    if contrast_ratio(fg_rgb, rgb) >= min_ratio:
        return rgb
    lo, hi = 0.08, val
    for _ in range(14):
        mid = (lo + hi) * 0.5
        if contrast_ratio(fg_rgb, colorsys.hsv_to_rgb(hue, sat, mid)) >= min_ratio:
            lo = mid
        else:
            hi = mid
    return colorsys.hsv_to_rgb(hue, sat, lo)


def _clamp_foreground_contrast(hue, sat, val, bg_rgb, min_ratio=4.6):
    rgb = colorsys.hsv_to_rgb(hue, sat, val)
    if contrast_ratio(rgb, bg_rgb) >= min_ratio:
        return rgb
    lo, hi = val, 1.0
    for _ in range(12):
        mid = (lo + hi) * 0.5
        if contrast_ratio(colorsys.hsv_to_rgb(hue, sat * 0.7, mid), bg_rgb) >= min_ratio:
            hi = mid
        else:
            lo = mid
    return colorsys.hsv_to_rgb(hue, sat * 0.7, hi)


def _build_tonal_palette(hue, sat):
    s_base = max(0.18, min(0.58, sat))

    surf_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.72, 0.22)
    text_rgb = colorsys.hsv_to_rgb(hue, min(0.08, s_base * 0.14), 0.97)
    if contrast_ratio(text_rgb, surf_rgb) < 7.5:
        surf_rgb = _clamp_focus_contrast(hue, s_base * 0.72, 0.22, min_ratio=8.0, fg_rgb=text_rgb)

    focus_rgb = _clamp_focus_contrast(hue, s_base * 0.68, 0.52, min_ratio=4.6, fg_rgb=text_rgb)
    chip_rgb = _clamp_focus_contrast(hue, s_base * 0.70, 0.26, min_ratio=7.0, fg_rgb=text_rgb)
    trigger_rgb = _clamp_focus_contrast(hue, s_base * 0.68, 0.36, min_ratio=5.5, fg_rgb=text_rgb)
    sub_rgb = _clamp_foreground_contrast(hue, s_base * 0.36, 0.76, surf_rgb, min_ratio=4.6)
    heading_rgb = _clamp_foreground_contrast(hue, s_base * 0.42, 0.86, surf_rgb, min_ratio=5.2)

    border_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.48, 0.88)
    sheen_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.30, 0.96)
    focus_border_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.40, 0.94)
    trigger_border_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.42, 0.94)
    accent_rgb = colorsys.hsv_to_rgb(hue, min(0.68, s_base * 0.95), 0.78)
    accent_focus_rgb = colorsys.hsv_to_rgb(hue, min(0.55, s_base * 0.75), 0.92)
    divider_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.45, 0.86)
    chevron_rgb = colorsys.hsv_to_rgb(hue, s_base * 0.40, 0.86)

    return {
        'menu.surface': _argb(0xF5 / 255.0, surf_rgb),
        'menu.border': _argb(0x2E / 255.0, border_rgb),
        'menu.sheen': _argb(0x14 / 255.0, sheen_rgb),
        'menu.focus': _argb(1.0, focus_rgb),
        'menu.focus_border': _argb(0x42 / 255.0, focus_border_rgb),
        'menu.accent': _argb(1.0, accent_rgb),
        'menu.accent_focus': _argb(1.0, accent_focus_rgb),
        'menu.divider': _argb(0x22 / 255.0, divider_rgb),
        'menu.text': _argb(1.0, text_rgb),
        'menu.subtext': _argb(1.0, sub_rgb),
        'menu.chevron': _argb(0x75 / 255.0, chevron_rgb),
        'menu.heading': _argb(1.0, heading_rgb),
        'menu.chip': _argb(0xCC / 255.0, chip_rgb),
        'menu.trigger': _argb(0xE6 / 255.0, trigger_rgb),
        'menu.trigger_border': _argb(0x52 / 255.0, trigger_border_rgb),
    }


def _dominant_hue_sat(corners):
    sin_sum = 0.0
    cos_sum = 0.0
    sat_sum = 0.0
    weight_sum = 0.0

    for idx, code in enumerate(corners):
        rgb = parse_hex_rgb(code)
        if rgb is None or _is_achromatic(rgb):
            continue
        h, s, v = colorsys.rgb_to_hsv(*rgb)
        corner_w = _CORNER_WEIGHTS[idx] if idx < len(_CORNER_WEIGHTS) else 1.0
        w = corner_w * (0.25 + s) * (0.20 + v)
        angle = h * 2.0 * math.pi
        sin_sum += math.sin(angle) * w
        cos_sum += math.cos(angle) * w
        sat_sum += s * w
        weight_sum += w

    if weight_sum <= 0.0:
        return None
    if math.hypot(sin_sum, cos_sum) < 1e-6:
        return None
    mean_sat = sat_sum / weight_sum
    if mean_sat < _ACHROMATIC_SAT_MAX:
        return None
    hue = (math.atan2(sin_sum, cos_sum) / (2.0 * math.pi)) % 1.0
    return hue, mean_sat


@functools.lru_cache(maxsize=64)
def _derive_cached(corners, dynamic, static_hex, neutral):
    if neutral:
        return NEUTRAL_PALETTE

    if not dynamic:
        rgb = parse_hex_rgb(static_hex)
        if rgb is None or _is_achromatic(rgb):
            return NEUTRAL_PALETTE
        hue, sat, _ = colorsys.rgb_to_hsv(*rgb)
        return _build_tonal_palette(hue, sat)

    dominant = _dominant_hue_sat(corners)
    if dominant is None:
        return NEUTRAL_PALETTE
    return _build_tonal_palette(dominant[0], dominant[1])


def derive_palette(corners=(), dynamic=True, static_hex=None, neutral=False):
    """Return a dict mapping KEYS to AARRGGBB strings for the active menu state."""
    key_corners = tuple(corners or ())
    key_static = static_hex.strip().lower() if isinstance(static_hex, str) else ''
    return dict(_derive_cached(key_corners, bool(dynamic), key_static, bool(neutral)))


_LAST_GLOBAL_PALETTE = None
_GLOBAL_PALETTE_LOCK = threading.Lock()


def clear_cache():
    global _LAST_GLOBAL_PALETTE
    _derive_cached.cache_clear()
    with _GLOBAL_PALETTE_LOCK:
        _LAST_GLOBAL_PALETTE = None


def cache_info():
    return _derive_cached.cache_info()


def palette_for_corners(corners=(), neutral=False):
    """Resolve the menu palette from current addon settings and explicit panel corner colours."""
    if neutral:
        return dict(NEUTRAL_PALETTE)
    from lib import util

    dynamic = bool(util.addonSettings.dynamicBackgrounds)
    static_hex = ''
    if not dynamic:
        custom = util.addonSettings.customBackgroundColour or ''
        preset = util.addonSettings.backgroundColour or ''
        static_hex = custom if parse_hex_rgb(custom) is not None else preset
    return derive_palette(
        corners=corners,
        dynamic=dynamic,
        static_hex=static_hex,
        neutral=False,
    )


def palette_for_active(neutral=False):
    """Resolve the menu palette from current addon settings and active window panel colours."""
    if neutral:
        return dict(NEUTRAL_PALETTE)
    from lib.windows import kodigui

    return palette_for_corners(corners=kodigui.activePanelColors(), neutral=False)


def publish_global_palette(palette):
    """Write menu.* properties to Window(10000), skipping redundant writes when unchanged."""
    global _LAST_GLOBAL_PALETTE
    from lib import util

    resolved = dict(palette)
    with _GLOBAL_PALETTE_LOCK:
        if (
            _LAST_GLOBAL_PALETTE == resolved
            and util.getGlobalProperty('menu.surface') == resolved['menu.surface']
        ):
            return resolved
        for key in KEYS:
            util.setGlobalProperty(key, resolved[key])
        _LAST_GLOBAL_PALETTE = resolved
    return resolved


def sync_global_palette():
    """Restore Window(10000)'s shared menu.* palette for the active foreground window/dialog."""
    from lib.windows import dialog

    neutral = False
    for dlg in reversed(dialog.OPEN_FLOATING_MENUS):
        if getattr(dlg, '_closing', False):
            continue
        explicit_neutral = getattr(dlg, 'neutralPalette', None)
        if explicit_neutral is not None:
            neutral = bool(explicit_neutral)
        elif hasattr(dlg, 'nonPlayback') and not getattr(dlg, 'nonPlayback', False):
            neutral = True
        break
    return publish_global_palette(palette_for_active(neutral=neutral))


def apply_palette(window, palette=None, neutral=False, publish_global=True):
    """Apply menu.* properties onto a dialog/host window and optionally Window(10000) so native
    Kodi modals opened on top never blank underlying menu surfaces, and return the applied palette."""
    resolved = dict(palette) if palette is not None else palette_for_active(neutral=neutral)
    prev = getattr(window, '_menuPalette', None)
    win_surface = None
    get_prop = getattr(window, 'getProperty', None)
    if callable(get_prop):
        val = get_prop('menu.surface')
        if isinstance(val, str):
            win_surface = val
    if not isinstance(prev, dict) or prev != resolved or win_surface != resolved['menu.surface']:
        for key in KEYS:
            window.setProperty(key, resolved[key])
        try:
            window._menuPalette = dict(resolved)
        except (AttributeError, TypeError):
            pass
    if publish_global:
        publish_global_palette(resolved)
    return resolved


def publishWindowPalette(window, corners=None, neutral=False, publish_global=True):
    """Resolve and publish menu.* properties onto a host window using its panel corners."""
    if corners is None:
        corners = getattr(window, '_panelColors', ()) or ()
    palette = palette_for_corners(corners=corners, neutral=neutral)
    return apply_palette(window, palette=palette, publish_global=publish_global)
