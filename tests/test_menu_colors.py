"""
Dynamic and static menu colour derivation (lib/menu_colors.py) and floating menu
geometry helpers (lib/windows/kodigui.py):
- In-playback OSD menus (neutral=True) always return the zero-chroma neutral charcoal palette.
- Static background mode uses neutral charcoal for OLED black and every achromatic shade of gray,
  and derives a matching tonal ramp for coloured static hexes (such as custom plum #352630).
- Dynamic background mode derives a matching tonal ramp from the active window's 4-corner panel
  colours, with WCAG 2.1 AA contrast enforced around the entire hue wheel.
- kodigui.activePanelColors() snapshots the active panel corners without holding window refs, and
  kodigui.clampMenuRect() keeps anchored floating menus inside the 1080i viewport.
"""

import colorsys
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import menu_colors, util
from lib.windows import kodigui

from .base import KodiTestCase


def _rgb(argb):
    return tuple(int(argb[i:i + 2], 16) / 255.0 for i in (2, 4, 6))


def _hue_dist(h1, h2):
    d = abs(h1 - h2) % 1.0
    return min(d, 1.0 - d)


class MenuColorsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        menu_colors.clear_cache()

    def test_neutral_flag_always_returns_zero_chroma_charcoal(self):
        warm_corners = ('FF4B201A', 'FF3C1C1F', 'FF481F1B', 'FF351A22')
        pal = menu_colors.derive_palette(corners=warm_corners, dynamic=True, static_hex='ff352630', neutral=True)
        self.assertEqual(pal, menu_colors.NEUTRAL_PALETTE)
        self.assertTrue(pal['menu.surface'].startswith('E6'))
        for key in ('menu.surface', 'menu.focus', 'menu.text', 'menu.subtext'):
            r, g, b = _rgb(pal[key])
            _, s, _ = colorsys.rgb_to_hsv(r, g, b)
            self.assertLess(s, 0.08, f'Expected neutral chroma for {key} ({pal[key]})')

    def test_static_oled_black_and_all_grays_return_neutral_charcoal(self):
        grays = (
            'ff000000', '#000000', 'ff080809', 'ff111111',
            'ff242424', 'ff555555', 'ff808080', 'ffcccccc', 'ffffffff', '-', '',
        )
        for gray in grays:
            pal = menu_colors.derive_palette(corners=('FF18214E', '', '', ''), dynamic=False, static_hex=gray)
            self.assertEqual(pal, menu_colors.NEUTRAL_PALETTE, f'Failed neutral fallback for {gray!r}')

    def test_malformed_static_colours_fall_back_to_neutral(self):
        # Every character must be a hex digit: no ignored alpha, signs or spaces in a channel.
        for bad in ('zz352630', '-f0000', '+f0000', 'ff 000', '0x-f0000', 'ff35263g'):
            self.assertIsNone(menu_colors.parse_hex_rgb(bad), bad)
            pal = menu_colors.derive_palette(corners=(), dynamic=False, static_hex=bad)
            self.assertEqual(pal, menu_colors.NEUTRAL_PALETTE, bad)

    def test_static_custom_plum_derives_matching_plum_ramp(self):
        for fmt in ('#352630', '352630', 'ff352630', '0xff352630'):
            pal = menu_colors.derive_palette(corners=(), dynamic=False, static_hex=fmt)
            self.assertNotEqual(pal, menu_colors.NEUTRAL_PALETTE)
            self.assertTrue(pal['menu.surface'].startswith('E6'))
            self.assertTrue(pal['menu.focus'].startswith('FF'))
            src_h, _, _ = colorsys.rgb_to_hsv(0x35 / 255.0, 0x26 / 255.0, 0x30 / 255.0)
            surf_h, surf_s, surf_v = colorsys.rgb_to_hsv(*_rgb(pal['menu.surface']))
            foc_h, _, foc_v = colorsys.rgb_to_hsv(*_rgb(pal['menu.focus']))
            self.assertLess(_hue_dist(src_h, surf_h), 0.03)
            self.assertLess(_hue_dist(src_h, foc_h), 0.03)
            self.assertGreater(surf_s, 0.10)
            self.assertGreater(foc_v, surf_v + 0.15)

    def test_dynamic_corners_derive_matching_hue_for_plex_jellyfin_and_silo(self):
        cases = [
            ('jellyfin-blue', ('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C')),
            ('plex-warm', ('FF421A1A', 'FF3A2422', 'FF491D1A', 'FF351D26')),
            ('silo-teal', ('FF142E33', 'FF19232A', 'FF16343A', 'FF1A2D34')),
        ]
        hues = {}
        for name, corners in cases:
            pal = menu_colors.derive_palette(corners=corners, dynamic=True)
            self.assertNotEqual(pal, menu_colors.NEUTRAL_PALETTE, name)
            self.assertTrue(pal['menu.surface'].startswith('E6'))
            hues[name] = colorsys.rgb_to_hsv(*_rgb(pal['menu.focus']))[0]
        self.assertGreater(_hue_dist(hues['jellyfin-blue'], hues['plex-warm']), 0.15)
        self.assertGreater(_hue_dist(hues['plex-warm'], hues['silo-teal']), 0.15)
        self.assertGreater(_hue_dist(hues['jellyfin-blue'], hues['silo-teal']), 0.08)

    def test_dynamic_empty_or_achromatic_corners_fall_back_to_neutral(self):
        self.assertEqual(menu_colors.derive_palette(corners=(), dynamic=True), menu_colors.NEUTRAL_PALETTE)
        self.assertEqual(menu_colors.derive_palette(corners=('', '', '', ''), dynamic=True), menu_colors.NEUTRAL_PALETTE)
        neutral = ('FF2C2C2E', 'FF121212', 'FF161616', 'FF242426')
        self.assertEqual(menu_colors.derive_palette(corners=neutral, dynamic=True), menu_colors.NEUTRAL_PALETTE)

    def test_contrast_invariants_across_full_hue_wheel(self):
        white = (1.0, 1.0, 1.0)
        for deg in range(0, 360, 15):
            h = deg / 360.0
            r, g, b = colorsys.hsv_to_rgb(h, 0.9, 0.95)
            hex_corner = f'FF{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}'
            pal = menu_colors.derive_palette(corners=(hex_corner, hex_corner, hex_corner, hex_corner), dynamic=True)
            surf = _rgb(pal['menu.surface'])
            foc = _rgb(pal['menu.focus'])
            text = _rgb(pal['menu.text'])
            sub = _rgb(pal['menu.subtext'])
            self.assertGreaterEqual(menu_colors.contrast_ratio(white, foc), 4.5, f'Focus contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(text, surf), 7.0, f'Text contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(sub, surf), 4.5, f'Subtext contrast low at {deg} deg')

    def test_palette_keys_complete_and_valid_argb(self):
        pal = menu_colors.derive_palette(corners=('FF263853', '', 'FF2B244D', ''), dynamic=True)
        self.assertEqual(set(pal.keys()), set(menu_colors.KEYS))
        for key, value in pal.items():
            self.assertEqual(len(value), 8, f'Expected 8-char AARRGGBB for {key}: {value!r}')
            int(value, 16)

    def test_lru_cache_reuses_derived_palettes(self):
        corners = ('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C')
        p1 = menu_colors.derive_palette(corners=corners, dynamic=True)
        p2 = menu_colors.derive_palette(corners=list(corners), dynamic=True)
        self.assertEqual(p1, p2)
        self.assertGreaterEqual(menu_colors.cache_info().hits, 1)

    def test_palette_for_active_follows_dynamic_and_static_settings(self):
        kodigui.setActivePanelColors(('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C'))
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        with mock.patch.object(util, 'addonSettings', fake_dyn):
            dyn_pal = menu_colors.palette_for_active()
            self.assertNotEqual(dyn_pal, menu_colors.NEUTRAL_PALETTE)
            self.assertEqual(menu_colors.palette_for_active(neutral=True), menu_colors.NEUTRAL_PALETTE)

        fake_plum = SimpleNamespace(dynamicBackgrounds=False, customBackgroundColour='#352630', backgroundColour='ff000000')
        with mock.patch.object(util, 'addonSettings', fake_plum):
            plum_pal = menu_colors.palette_for_active()
            self.assertNotEqual(plum_pal, menu_colors.NEUTRAL_PALETTE)
            self.assertNotEqual(plum_pal, dyn_pal)

        fake_gray = SimpleNamespace(dynamicBackgrounds=False, customBackgroundColour='', backgroundColour='ff222222')
        with mock.patch.object(util, 'addonSettings', fake_gray):
            self.assertEqual(menu_colors.palette_for_active(), menu_colors.NEUTRAL_PALETTE)

        fake_invalid_custom = SimpleNamespace(
            dynamicBackgrounds=False, customBackgroundColour='not-a-color', backgroundColour='ff352630'
        )
        with mock.patch.object(util, 'addonSettings', fake_invalid_custom):
            self.assertEqual(menu_colors.palette_for_active(), plum_pal)

    def test_neutral_panel_corners_and_cancelling_hues_return_neutral(self):
        neutral_corners = tuple(
            kodigui.BaseFunctions.NEUTRAL_PANEL_CORNERS[c] for c in kodigui.BaseFunctions.PANEL_CORNERS
        )
        self.assertEqual(menu_colors.derive_palette(corners=neutral_corners, dynamic=True), menu_colors.NEUTRAL_PALETTE)
        # Exact opposite hues with matching corner weights cancel out instead of defaulting to red
        self.assertEqual(
            menu_colors.derive_palette(corners=('FFFF0000', 'FF00FFFF', 'FF00FFFF', 'FFFF0000'), dynamic=True),
            menu_colors.NEUTRAL_PALETTE,
        )

    def test_apply_palette_sets_all_window_properties(self):
        win = mock.Mock()
        applied = menu_colors.apply_palette(win, neutral=True)
        self.assertEqual(applied, menu_colors.NEUTRAL_PALETTE)
        called = {c[0][0]: c[0][1] for c in win.setProperty.call_args_list}
        self.assertEqual(called, menu_colors.NEUTRAL_PALETTE)


class KodiguiMenuHelpersTest(KodiTestCase):
    def test_active_panel_colors_tracks_panel_updates(self):
        kodigui.setActivePanelColors(())
        self.assertEqual(kodigui.activePanelColors(), ())
        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.started = False
        win._panelColors = None
        win._panelTexture = ''
        win._panelTimer = None
        win._hasPanel = True
        with mock.patch.object(win, '_paintPanelTexture'), mock.patch.object(win, '_restPanel'):
            win._setPanelCorners({'topLeft': 'FF18214E', 'bottomRight': 'FF2B244D'})
        self.assertEqual(kodigui.activePanelColors(), ('FF18214E', '', '', 'FF2B244D'))

        # Returning to an already-started window restores its panel colours as active
        kodigui.setActivePanelColors(('FF004400', '', '', ''))
        win.started = True
        win.setProperty = mock.Mock()
        win.setBoolProperty = mock.Mock()
        win.onReInit = mock.Mock()
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=10001), \
                mock.patch.object(util, 'setGlobalProperty'):
            win._onInit()
        self.assertEqual(kodigui.activePanelColors(), ('FF18214E', '', '', 'FF2B244D'))
        win.onReInit.assert_called_once()

    def test_clamp_menu_rect_keeps_menu_inside_viewport(self):
        self.assertEqual(kodigui.clampMenuRect(300, 360, 400, 260), (300, 360))
        self.assertEqual(kodigui.clampMenuRect(1700, 900, 400, 260), (1496, 796))
        self.assertEqual(kodigui.clampMenuRect(-40, 5, 400, 260), (24, 24))
        self.assertEqual(kodigui.clampMenuRect(300, 500, 400, 1200), (300, 24))

    def test_inactive_or_closing_window_does_not_overwrite_active_panel_colors(self):
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.started = True
        win._closing = False
        win._winID = 13001
        win._panelColors = None
        win._panelTexture = ''
        win._panelTimer = None
        win._hasPanel = True
        # Window is NOT the current Kodi window (background artwork finish)
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13002), \
                mock.patch.object(win, '_paintPanelTexture'), mock.patch.object(win, '_restPanel'):
            win._setPanelCorners({'topLeft': 'FFAA0000'})
        self.assertEqual(kodigui.activePanelColors(), ('FF112233', '', '', ''))

        # Closing window also must not overwrite active panel colors
        win._closing = True
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(win, '_paintPanelTexture'), mock.patch.object(win, '_restPanel'):
            win._setPanelCorners({'topLeft': 'FF00AA00'})
        self.assertEqual(kodigui.activePanelColors(), ('FF112233', '', '', ''))

    def test_a_panel_dialog_on_top_sets_the_active_colours(self):
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        dlg = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        dlg.started = True
        dlg._closing = False
        dlg._winID = 13050  # BaseDialog._winID: getCurrentWindowDialogId()
        dlg._panelColors = None
        dlg._panelTexture = ''
        dlg._panelTimer = None
        dlg._hasPanel = True
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=10000), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050), \
                mock.patch.object(dlg, '_paintPanelTexture'), mock.patch.object(dlg, '_restPanel'):
            dlg._setPanelCorners({'topLeft': 'FF00AA00'})
        self.assertEqual(kodigui.activePanelColors(), ('FF00AA00', '', '', ''))

        # another dialog on top: this one's colours stay its own
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=10000), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13060), \
                mock.patch.object(dlg, '_paintPanelTexture'), mock.patch.object(dlg, '_restPanel'):
            dlg._setPanelCorners({'topLeft': 'FFAA0000'})
        self.assertEqual(kodigui.activePanelColors(), ('FF00AA00', '', '', ''))

    def test_focus_contrast_meets_aa_against_menu_text(self):
        for hue_deg in range(0, 360, 15):
            r, g, b = colorsys.hsv_to_rgb(hue_deg / 360.0, 0.9, 0.9)
            hex_col = f'FF{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}'
            pal = menu_colors.derive_palette(corners=(hex_col,), dynamic=True)
            text_rgb = menu_colors.parse_hex_rgb(pal['menu.text'])
            focus_rgb = menu_colors.parse_hex_rgb(pal['menu.focus'])
            self.assertGreaterEqual(menu_colors.contrast_ratio(text_rgb, focus_rgb), 4.5, f'hue={hue_deg}')
