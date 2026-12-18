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
        self.assertTrue(pal['menu.surface'].startswith('F5'))
        for key in ('menu.surface', 'menu.focus', 'menu.text', 'menu.subtext', 'menu.chip', 'menu.trigger'):
            r, g, b = _rgb(pal[key])
            _, s, _ = colorsys.rgb_to_hsv(r, g, b)
            self.assertLess(s, 0.08, f'Expected neutral chroma for {key} ({pal[key]})')

    def test_chip_and_trigger_tokens_in_keys_and_neutral_palette(self):
        for key in ('menu.chip', 'menu.trigger', 'menu.trigger_border'):
            self.assertIn(key, menu_colors.KEYS)
            self.assertIn(key, menu_colors.NEUTRAL_PALETTE)
        self.assertEqual(len(menu_colors.KEYS), 15)
        self.assertEqual(menu_colors.NEUTRAL_PALETTE['menu.chip'], 'CC242426')
        self.assertEqual(menu_colors.NEUTRAL_PALETTE['menu.trigger'], 'E6303033')
        self.assertEqual(menu_colors.NEUTRAL_PALETTE['menu.trigger_border'], '48FFFFFF')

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
            self.assertTrue(pal['menu.surface'].startswith('F5'))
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
            self.assertTrue(pal['menu.surface'].startswith('F5'))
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
            chip = _rgb(pal['menu.chip'])
            trigger = _rgb(pal['menu.trigger'])
            self.assertTrue(pal['menu.chip'].startswith('CC'), f'Chip alpha wrong at {deg} deg')
            self.assertTrue(pal['menu.trigger'].startswith('E6'), f'Trigger alpha wrong at {deg} deg')
            self.assertTrue(pal['menu.trigger_border'].startswith('52'), f'Trigger border alpha wrong at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(white, foc), 4.5, f'Focus contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(text, surf), 7.0, f'Text contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(sub, surf), 4.5, f'Subtext contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(text, chip), 7.0, f'Chip/text contrast low at {deg} deg')
            self.assertGreaterEqual(menu_colors.contrast_ratio(white, chip), 7.0, f'Chip/white contrast low at {deg} deg')
            self.assertGreaterEqual(
                menu_colors.contrast_ratio(text, trigger), 4.5, f'Trigger/text contrast low at {deg} deg'
            )
            self.assertGreaterEqual(
                menu_colors.contrast_ratio(white, trigger), 4.5, f'Trigger/white contrast low at {deg} deg'
            )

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

    def test_publish_window_palette_uses_explicit_or_window_corners(self):
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        win = mock.Mock()
        win._panelColors = ('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C')
        with mock.patch.object(util, 'addonSettings', fake_dyn):
            published = menu_colors.publishWindowPalette(win)
        expected = menu_colors.derive_palette(corners=win._panelColors, dynamic=True)
        self.assertEqual(published, expected)
        called = {c[0][0]: c[0][1] for c in win.setProperty.call_args_list}
        self.assertEqual(called, expected)

        win.setProperty.reset_mock()
        warm = ('FF421A1A', 'FF3A2422', 'FF491D1A', 'FF351D26')
        with mock.patch.object(util, 'addonSettings', fake_dyn):
            published_explicit = menu_colors.publishWindowPalette(win, corners=warm)
        expected_warm = menu_colors.derive_palette(corners=warm, dynamic=True)
        self.assertEqual(published_explicit, expected_warm)
        called_warm = {c[0][0]: c[0][1] for c in win.setProperty.call_args_list}
        self.assertEqual(called_warm, expected_warm)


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


def _make_stub_window(has_panel=True, started=False, win_id=13001, panel_colors=('', '', '', '')):
    win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
    win.started = started
    win._closing = False
    win._winID = win_id
    win._parentWinID = None
    win.finishedInit = False
    win._hasPanel = has_panel
    win._panelColors = panel_colors
    win._panelTexture = ''
    win._panelTimer = None
    props = {}
    win._test_props = props

    def _record_prop(key, value):
        if getattr(win, '_closing', False):
            return
        props[key] = value

    win.setProperty = mock.Mock(side_effect=_record_prop)
    win.setBoolProperty = mock.Mock(side_effect=lambda k, v: _record_prop(k, '1' if v else ''))
    win.repaintPanel = mock.Mock()
    win.onFirstInit = mock.Mock()
    win.onReInit = mock.Mock()
    return win


def _make_stub_dialog(has_panel=True, started=False, dialog_id=13050, panel_colors=('', '', '', '')):
    dlg = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
    dlg.started = started
    dlg._closing = False
    dlg._winID = dialog_id
    dlg._hasPanel = has_panel
    dlg._panelColors = panel_colors
    dlg._panelTexture = ''
    dlg._panelTimer = None
    props = {}
    dlg._test_props = props

    def _record_prop(key, value):
        if getattr(dlg, '_closing', False):
            return
        props[key] = value

    dlg.setProperty = mock.Mock(side_effect=_record_prop)
    dlg.repaintPanel = mock.Mock()
    dlg.onFirstInit = mock.Mock()
    dlg.onReInit = mock.Mock()
    return dlg


def _menu_props(props):
    return {k: v for k, v in props.items() if k.startswith('menu.')}


class HostWindowPalettePublishingTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        menu_colors.clear_cache()
        kodigui.setActivePanelColors(())

    def test_base_window_on_init_dynamic_before_art_publishes_neutral(self):
        fake_dyn = SimpleNamespace(
            dynamicBackgrounds=True,
            customBackgroundColour='',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        win = _make_stub_window(has_panel=True, started=False)
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(util, 'useSolidBackground', False), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            win._onInit()
        self.assertEqual(_menu_props(win._test_props), menu_colors.NEUTRAL_PALETTE)
        win.onFirstInit.assert_called_once()

    def test_base_window_on_init_static_oled_black_publishes_neutral(self):
        fake_black = SimpleNamespace(
            dynamicBackgrounds=False,
            customBackgroundColour='',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        win = _make_stub_window(has_panel=True, started=False)
        with mock.patch.object(util, 'addonSettings', fake_black), \
                mock.patch.object(util, 'useSolidBackground', True), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            win._onInit()
        self.assertEqual(_menu_props(win._test_props), menu_colors.NEUTRAL_PALETTE)

    def test_base_window_on_init_static_custom_plum_publishes_plum_ramp(self):
        fake_plum = SimpleNamespace(
            dynamicBackgrounds=False,
            customBackgroundColour='#352630',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        win = _make_stub_window(has_panel=True, started=False)
        with mock.patch.object(util, 'addonSettings', fake_plum), \
                mock.patch.object(util, 'useSolidBackground', True), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            win._onInit()
        expected = menu_colors.derive_palette(corners=(), dynamic=False, static_hex='#352630')
        self.assertEqual(_menu_props(win._test_props), expected)
        self.assertNotEqual(_menu_props(win._test_props), menu_colors.NEUTRAL_PALETTE)

    def test_base_window_re_init_updates_palette_after_settings_change(self):
        fake_black = SimpleNamespace(
            dynamicBackgrounds=False,
            customBackgroundColour='',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        fake_plum = SimpleNamespace(
            dynamicBackgrounds=False,
            customBackgroundColour='#352630',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        win = _make_stub_window(has_panel=True, started=False)
        with mock.patch.object(util, 'addonSettings', fake_black), \
                mock.patch.object(util, 'useSolidBackground', True), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            win._onInit()
        self.assertEqual(_menu_props(win._test_props), menu_colors.NEUTRAL_PALETTE)

        with mock.patch.object(util, 'addonSettings', fake_plum), \
                mock.patch.object(util, 'useSolidBackground', True), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'):
            win._onInit()
        expected = menu_colors.derive_palette(corners=(), dynamic=False, static_hex='#352630')
        self.assertEqual(_menu_props(win._test_props), expected)
        win.onReInit.assert_called_once()

    def test_set_panel_corners_updates_menu_palette_skips_closing_and_avoids_lock_deadlock(self):
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        win = _make_stub_window(has_panel=True, started=True, win_id=13001)
        lock_free_during_publish = []

        orig_side_effect = win.setProperty.side_effect

        def _check_lock_prop(key, value):
            acquired = kodigui._PANEL_LOCK.acquire(blocking=False)
            if acquired:
                kodigui._PANEL_LOCK.release()
            lock_free_during_publish.append(acquired)
            orig_side_effect(key, value)

        win.setProperty.side_effect = _check_lock_prop

        blue = {'topLeft': 'FF18214E', 'topRight': 'FF1E2233', 'bottomLeft': 'FF17214E', 'bottomRight': 'FF261D4C'}
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(win, '_paintPanelTexture'), \
                mock.patch.object(win, '_restPanel'):
            win._setPanelCorners(blue)

        expected_blue = menu_colors.derive_palette(
            corners=('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C'), dynamic=True
        )
        self.assertEqual(_menu_props(win._test_props), expected_blue)
        self.assertTrue(lock_free_during_publish)
        self.assertTrue(all(lock_free_during_publish), '_PANEL_LOCK must not be held during publishWindowPalette')

        # Closing window skips palette publishing
        win._closing = True
        win.setProperty.reset_mock()
        warm = {'topLeft': 'FF421A1A', 'topRight': 'FF3A2422', 'bottomLeft': 'FF491D1A', 'bottomRight': 'FF351D26'}
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(win, '_paintPanelTexture'), \
                mock.patch.object(win, '_restPanel'):
            win._setPanelCorners(warm)
        win.setProperty.assert_not_called()

    def test_background_window_set_panel_corners_updates_own_palette_without_clobbering_active(self):
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        win = _make_stub_window(has_panel=True, started=True, win_id=13001)
        warm = {'topLeft': 'FF421A1A', 'topRight': 'FF3A2422', 'bottomLeft': 'FF491D1A', 'bottomRight': 'FF351D26'}
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13002), \
                mock.patch.object(win, '_paintPanelTexture'), \
                mock.patch.object(win, '_restPanel'):
            win._setPanelCorners(warm)
        self.assertEqual(kodigui.activePanelColors(), ('FF112233', '', '', ''))
        expected_warm = menu_colors.derive_palette(
            corners=('FF421A1A', 'FF3A2422', 'FF491D1A', 'FF351D26'), dynamic=True
        )
        self.assertEqual(_menu_props(win._test_props), expected_warm)

    def test_base_dialog_on_init_publishes_only_for_panel_dialogs(self):
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        blue = ('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C')

        panel_dlg = _make_stub_dialog(has_panel=True, started=False, panel_colors=blue)
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            panel_dlg._onInit()
        expected_blue = menu_colors.derive_palette(corners=blue, dynamic=True)
        self.assertEqual(_menu_props(panel_dlg._test_props), expected_blue)
        panel_dlg.onFirstInit.assert_called_once()

        # Re-init snapshots underlying host colours in _panelUnder when unset so final close restores them
        host_colors = ('FF004400', '', '', '')
        kodigui.setActivePanelColors(host_colors)
        panel_dlg._panelUnder = None
        panel_dlg._test_props.clear()
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050):
            panel_dlg._onInit()
        self.assertEqual(kodigui.activePanelColors(), blue)
        self.assertEqual(panel_dlg._panelUnder, host_colors)
        self.assertEqual(_menu_props(panel_dlg._test_props), expected_blue)
        panel_dlg.onReInit.assert_called_once()

        # Subsequent ordinary re-init preserves existing _panelUnder snapshot
        kodigui.setActivePanelColors(('FF990000', '', '', ''))
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050):
            panel_dlg._onInit()
        self.assertEqual(panel_dlg._panelUnder, host_colors)
        self.assertEqual(kodigui.activePanelColors(), blue)

        # Final close restores the captured host colours and clears _panelUnder
        with mock.patch.object(panel_dlg, 'close'):
            panel_dlg.doClose()
        self.assertEqual(kodigui.activePanelColors(), host_colors)
        self.assertIsNone(panel_dlg._panelUnder)

        # Non-panel dialog (e.g. context menu / OSD) must NOT publish menu.* in BaseDialog._onInit
        kodigui.setActivePanelColors(('FF004400', '', '', ''))
        plain_dlg = _make_stub_dialog(has_panel=False, started=False, panel_colors=blue)
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13060), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            plain_dlg._onInit()
        self.assertEqual(_menu_props(plain_dlg._test_props), {})

        # Re-init on non-panel dialog also does not publish or overwrite activePanelColors
        with mock.patch.object(util, 'addonSettings', fake_dyn), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13060):
            plain_dlg._onInit()
        self.assertEqual(_menu_props(plain_dlg._test_props), {})
        self.assertEqual(kodigui.activePanelColors(), ('FF004400', '', '', ''))

    def test_legacy_theme_window_does_not_write_menu_properties(self):
        fake_plum = SimpleNamespace(
            dynamicBackgrounds=False,
            customBackgroundColour='#352630',
            backgroundColour='ff000000',
            dbgCrossfade=False,
            useBgFallback=False,
        )
        win = _make_stub_window(has_panel=False, started=False)
        with mock.patch.object(util, 'addonSettings', fake_plum), \
                mock.patch.object(util, 'useSolidBackground', True), \
                mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001), \
                mock.patch.object(util, 'setGlobalProperty'), \
                mock.patch.object(kodigui.plexapp.util.APP, 'on'):
            win._onInit()
            win._onInit()
        self.assertEqual(_menu_props(win._test_props), {})

    def test_new_allocated_stubs_support_real_set_property_without_init(self):
        win = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        win.setProperty('menu.chip', 'CC242426')
        self.assertEqual(win.getProperty('menu.chip'), 'CC242426')
        with mock.patch.object(kodigui.xbmcgui.WindowXML, 'setProperty', side_effect=RuntimeError('missing')):
            win.setProperty('menu.chip', 'CC242426')

        dlg = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        dlg.setProperty('menu.trigger', 'E6303033')
        self.assertEqual(dlg.getProperty('menu.trigger'), 'E6303033')
