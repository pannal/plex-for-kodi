# coding=utf-8

REF_W = 1920.0
REF_H = 1080.0
REF_AR = REF_W / REF_H
AR_TOLERANCE = 0.02
FONT_ZOOM_TOLERANCE = 0.02

V_AR_RATIO = None
H_AR_RATIO = None


def needs_v_scaling(w, h):
    if not w or not h:
        return False
    return (w / float(h)) < (REF_AR - AR_TOLERANCE)


def needs_h_scaling(w, h):
    if not w or not h:
        return False
    return (w / float(h)) > (REF_AR + AR_TOLERANCE)


def needs_scaling(w, h):
    return needs_v_scaling(w, h) or needs_h_scaling(w, h)


def v_ar_ratio(w, h):
    """Vertical scale factor (< 1 for aspect ratios narrower than 16:9, 1.0 otherwise)."""
    global V_AR_RATIO
    if not needs_v_scaling(w, h):
        V_AR_RATIO = 1.0
        return 1.0
    hratio = REF_H / REF_W
    hratio2 = h / float(w)
    V_AR_RATIO = hratio / hratio2
    return V_AR_RATIO


def h_ar_ratio(w, h):
    """Horizontal scale factor (< 1 for aspect ratios wider than 16:9, 1.0 otherwise)."""
    global H_AR_RATIO
    if not needs_h_scaling(w, h):
        H_AR_RATIO = 1.0
        return 1.0
    ar = w / float(h)
    H_AR_RATIO = REF_AR / ar
    return H_AR_RATIO


def h_x_offset(w, h):
    """Left virtual-canvas offset that centers the 16:9 viewport on wider-than-16:9 displays."""
    ratio = h_ar_ratio(w, h)
    if ratio >= 1.0:
        return 0.0
    return round(REF_W * (1.0 - ratio) / 2.0, 2)


def font_zoom_factors(w, h, skin_res=None):
    """
    (zx, zy) zoom correction needed on addon text controls for display (w, h) under active skin resolution skin_res.

    Kodi rasterizes fonts using the active skin's matched <res> (GUIFontManager::RescaleFontSizeAndAspect) and
    cancels the addon's 1080i GUI matrix scale in the font shader (GUIFontTTFGL::LastEnd), so glyphs draw at
    physical size (w / skin_w, h / skin_h) per point. Addon UI controls draw at uniform physical scale
    ui_scale = w / 1920 (< 16:9) or h / 1080 (> 16:9). Multi-aspect skins (Estuary, Plextuary) already match
    ui_scale for 4:3, 16:10, and 21:9, yielding (1.0, 1.0).
    """
    if not w or not h or not needs_scaling(w, h):
        return (1.0, 1.0)
    if skin_res and len(skin_res) >= 2 and skin_res[0] and skin_res[1]:
        sw, sh = float(skin_res[0]), float(skin_res[1])
    else:
        sw, sh = REF_W, REF_H

    ui_scale = (w / REF_W) if needs_v_scaling(w, h) else (h / REF_H)
    zx = ui_scale * sw / float(w)
    zy = ui_scale * sh / float(h)
    if abs(zx - 1.0) <= FONT_ZOOM_TOLERANCE:
        zx = 1.0
    if abs(zy - 1.0) <= FONT_ZOOM_TOLERANCE:
        zy = 1.0
    return (zx, zy)
