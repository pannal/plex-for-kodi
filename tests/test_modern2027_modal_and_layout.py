"""
Regression tests for Modern (2027) palette persistence under native Kodi modals
and Settings-child dialog placement (Playback support, Map key to home,
Versions rank editor, live Submenu style switching).
"""

from types import SimpleNamespace
from unittest import mock

import xbmc
import xbmcgui
from kodienv import ENV

ENV.abort_requested = True

from lib import actions, menu_colors, util  # noqa: E402
from lib.windows import dialog, info, kodigui, playback_support, settings, version_settings  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402


class Act:
    def __init__(self, action_id, button_code=0):
        self._id = action_id
        self._code = button_code

    def getId(self):
        return self._id

    def getButtonCode(self):
        return self._code


class _FakeWindow:
    def __init__(self):
        self.props = {}

    def setProperty(self, key, value):
        self.props[key] = value

    def getProperty(self, key):
        return self.props.get(key, '')


class GlobalMenuPaletteTest(KodiTestCase):
    def test_apply_palette_writes_global_home_window_properties(self):
        win = _FakeWindow()
        pal = menu_colors.apply_palette(win, neutral=True)
        for key in menu_colors.KEYS:
            self.assertEqual(win.getProperty(key), pal[key])
            self.assertEqual(
                xbmc.getInfoLabel(f'Window(10000).Property(script.plex.{key})'),
                pal[key],
                f'Missing global Window(10000) palette property for {key}',
            )

    def test_closing_neutral_panel_dialog_restores_underlying_screen_global_palette(self):
        warm = ('FF4B201A', 'FF3C1C1F', 'FF481F1B', 'FF351A22')
        expected_warm = menu_colors.palette_for_corners(corners=warm, neutral=False)['menu.surface']
        self.assertNotEqual(expected_warm, menu_colors.NEUTRAL_PALETTE['menu.surface'])

        screen = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        screen.started = True
        screen._closing = False
        screen._winID = 13001
        screen._panelColors = None
        screen._panelTexture = ''
        screen._panelTimer = None
        screen._hasPanel = True

        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=9999),
            mock.patch.object(screen, '_paintPanelTexture'),
            mock.patch.object(screen, '_restPanel'),
        ):
            screen._setPanelCorners(dict(zip(screen.PANEL_CORNERS, warm)))
        self.assertEqual(xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'), expected_warm)

        dlg = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        dlg.started = True
        dlg._closing = False
        dlg._winID = 13050
        dlg._panelColors = None
        dlg._panelTexture = ''
        dlg._panelTimer = None
        dlg._hasPanel = True
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13001),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050),
            mock.patch.object(dlg, '_paintPanelTexture'),
            mock.patch.object(dlg, '_restPanel'),
        ):
            dlg.setNeutralPanel()
        self.assertEqual(
            xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'),
            menu_colors.NEUTRAL_PALETTE['menu.surface'],
        )

        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(dlg, 'close'),
        ):
            dlg.doClose()
        self.assertEqual(xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'), expected_warm)

    def test_background_window_panel_update_does_not_overwrite_foreground_global_palette(self):
        fg_corners = ('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C')
        bg_corners = ('FF4B201A', 'FF3C1C1F', 'FF481F1B', 'FF351A22')
        expected_fg = menu_colors.palette_for_corners(corners=fg_corners, neutral=False)['menu.surface']

        fg = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        fg.started = True
        fg._closing = False
        fg._winID = 13002
        fg._panelColors = None
        fg._panelTexture = ''
        fg._panelTimer = None
        fg._hasPanel = True

        bg = kodigui.BaseWindow.__new__(kodigui.BaseWindow)
        bg.started = True
        bg._closing = False
        bg._winID = 13001
        bg._panelColors = None
        bg._panelTexture = ''
        bg._panelTimer = None
        bg._hasPanel = True

        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13002),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=9999),
            mock.patch.object(fg, '_paintPanelTexture'),
            mock.patch.object(fg, '_restPanel'),
            mock.patch.object(bg, '_paintPanelTexture'),
            mock.patch.object(bg, '_restPanel'),
        ):
            fg._setPanelCorners(dict(zip(fg.PANEL_CORNERS, fg_corners)))
            self.assertEqual(xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'), expected_fg)
            # Background window (13001) updates while 13002 is foreground: must NOT clobber Window(10000)
            bg._setPanelCorners(dict(zip(bg.PANEL_CORNERS, bg_corners)))
            self.assertEqual(xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'), expected_fg)

        # Also must not overwrite while a modal dialog (13050) is open over fg (13002)
        menu_colors.publish_global_palette(menu_colors.NEUTRAL_PALETTE)
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=13002),
            mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050),
            mock.patch.object(fg, '_paintPanelTexture'),
            mock.patch.object(fg, '_restPanel'),
        ):
            fg._setPanelCorners(dict(zip(fg.PANEL_CORNERS, bg_corners)))
            self.assertEqual(
                xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'),
                menu_colors.NEUTRAL_PALETTE['menu.surface'],
            )

    def test_apply_palette_skips_redundant_writes_when_palette_is_unchanged(self):
        win = _FakeWindow()
        win.setProperty = mock.Mock(side_effect=win.setProperty)
        with mock.patch.object(util, 'setGlobalProperty', wraps=util.setGlobalProperty) as set_global:
            menu_colors.apply_palette(win, neutral=True)
            first_win_writes = win.setProperty.call_count
            first_global_writes = set_global.call_count
            menu_colors.apply_palette(win, neutral=True)
            self.assertEqual(win.setProperty.call_count, first_win_writes)
            self.assertEqual(set_global.call_count, first_global_writes)

    def test_closing_neutral_floating_menu_restores_screen_palette_when_no_neutral_remains(self):
        warm = ('FF4B201A', 'FF3C1C1F', 'FF481F1B', 'FF351A22')
        expected_warm = menu_colors.palette_for_corners(corners=warm, neutral=False)['menu.surface']
        kodigui.setActivePanelColors(warm)
        menu_colors.publish_global_palette(menu_colors.palette_for_corners(corners=warm, neutral=False))

        outer = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        outer._closing = False
        outer._panelUnder = None
        outer.neutralPalette = True
        inner = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        inner._closing = False
        inner._panelUnder = None
        inner.neutralPalette = True

        dialog.OPEN_FLOATING_MENUS.extend([outer, inner])
        try:
            menu_colors.publish_global_palette(menu_colors.NEUTRAL_PALETTE)
            with (
                mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
                mock.patch.object(inner, 'close'),
                mock.patch.object(outer, 'close'),
            ):
                inner.doClose()
                # Outer neutral menu still open: keep neutral palette
                self.assertEqual(
                    xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'),
                    menu_colors.NEUTRAL_PALETTE['menu.surface'],
                )
                outer.doClose()
                # All neutral menus closed: restore underlying warm palette
                self.assertEqual(
                    xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'),
                    expected_warm,
                )

            # Explicit neutralPalette=False overrides nonPlayback=False when child dialog closes
            explicit_warm = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
            explicit_warm._closing = False
            explicit_warm._panelUnder = None
            explicit_warm.neutralPalette = False
            explicit_warm.nonPlayback = False
            child = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
            child._closing = False
            child._panelUnder = None
            child.neutralPalette = True
            dialog.OPEN_FLOATING_MENUS[:] = [explicit_warm, child]
            menu_colors.publish_global_palette(menu_colors.NEUTRAL_PALETTE)
            with (
                mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
                mock.patch.object(child, 'close'),
            ):
                child.doClose()
                self.assertEqual(
                    xbmc.getInfoLabel('Window(10000).Property(script.plex.menu.surface)'),
                    expected_warm,
                )
        finally:
            dialog.OPEN_FLOATING_MENUS.clear()

    def test_modern2027_compiled_xml_reads_menu_palette_from_window_10000(self):
        tmp = self.mktemp()
        eng = make_engine(tmp)
        eng.apply('modern-2027', lambda *args: None)
        bare_hits = []
        global_hits = 0
        for name in sorted(eng.templates_for('modern-2027')):
            with open(f'{tmp}/script-plex-{name}.xml', encoding='utf-8') as fp:
                xml = fp.read()
            if 'Window.Property(menu.' in xml:
                bare_hits.append(name)
            global_hits += xml.count('Window(10000).Property(script.plex.menu.')
        self.assertEqual(bare_hits, [], f'Templates still read Window.Property(menu.*): {bare_hits}')
        self.assertGreater(global_hits, 0)


class PlaybackSupportModernLayoutTest(KodiTestCase):
    def test_modern2027_playback_support_opens_beside_sidebar_and_uses_themed_summary(self):
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(playback_support, 'facts', return_value={k: 'Unknown' for k in playback_support.LABELS}),
            mock.patch.object(playback_support.dialog, 'showOptionsDialog') as show,
            mock.patch.object(info, 'showSummary') as show_summary,
            mock.patch.object(xbmcgui.Dialog, 'textviewer', create=True) as textviewer,
        ):
            playback_support.PlaybackSupport().edit()
            self.assertEqual(show.call_count, 1)
            kwargs = show.call_args.kwargs
            self.assertTrue(kwargs.get('beside_sidebar'))
            self.assertIs(kwargs.get('cls'), settings.SettingsPickerDialog)

            choose = kwargs['on_choice']
            choose('help')
            show_summary.assert_called_once_with(playback_support.PlaybackSupport.label, playback_support.EXPLANATION)
            textviewer.assert_not_called()

            show.return_value = None
            choose('hdr')
            nested_kwargs = show.call_args.kwargs
            self.assertTrue(nested_kwargs.get('beside_sidebar'))
            self.assertIs(nested_kwargs.get('cls'), settings.SettingsPickerDialog)


class ModernKeyCaptureDialogTest(KodiTestCase):
    def test_modern2027_key_setting_uses_centered_options_dialog_instead_of_toast(self):
        setting = settings.KeySetting('home_button_key', 'Map key to home', None)
        created = []

        class _StubCapture(settings.KeyCaptureDialog):
            def __new__(cls, *args, **kwargs):
                obj = object.__new__(cls)
                return obj

            def __init__(self, *args, **kwargs):
                self.timeout = kwargs.get('timeout', 10)
                self.key = actions.ActionKey(61500)
                created.append(self)

            def doModal(self, **kw):
                pass

            def doClose(self, **kw):
                pass

        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(settings, 'KeyCaptureDialog', _StubCapture),
        ):
            result = setting.value_setter()
        self.assertEqual(len(created), 1)
        self.assertIsInstance(result, actions.ActionKey)
        self.assertEqual(result.code, 61500)

    def test_key_capture_dialog_handles_keys_back_select_and_mouse(self):
        dlg = settings.KeyCaptureDialog.__new__(settings.KeyCaptureDialog)
        dlg.key = 'sentinel'
        dlg.doClose = mock.Mock()
        dlg._closing = False

        dlg.onAction(Act(xbmcgui.ACTION_MOUSE_MOVE, 0))
        dlg.doClose.assert_not_called()
        self.assertEqual(dlg.key, 'sentinel')

        dlg.onAction(Act(xbmcgui.ACTION_NAV_BACK, 0))
        self.assertIsNone(dlg.key)
        dlg.doClose.assert_called_once()

        dlg.doClose.reset_mock()
        dlg.onAction(Act(xbmcgui.ACTION_SELECT_ITEM, 0))
        self.assertEqual(dlg.key, -1)
        dlg.doClose.assert_called_once()

        dlg.doClose.reset_mock()
        dlg.onAction(Act(xbmcgui.ACTION_MOVE_UP, 61555))
        self.assertIsInstance(dlg.key, actions.ActionKey)
        self.assertEqual(dlg.key.code, 61555)
        dlg.doClose.assert_called_once()


class VersionSettingsAlignmentAndSubmenuSyncTest(KodiTestCase):
    def test_version_rank_editor_aligns_with_settings_top_y42(self):
        server = SimpleNamespace(library=SimpleNamespace(sections=lambda: []))
        with (
            mock.patch.object(version_settings, 'active_server', return_value=server),
            mock.patch.object(version_settings.ranking, 'read', return_value={}),
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(version_settings, 'edit_ranks') as edit_ranks,
        ):
            version_settings.Editor('order', 'Ranking priority').edit()
        self.assertEqual(edit_ranks.call_args.kwargs['anchor'], (325, util.vscalei(42), 'top-left'))

    def test_sync_floating_menu_visibility_updates_parents_on_live_style_switch(self):
        parent = _FakeWindow()
        child = _FakeWindow()
        saved = list(dialog.OPEN_FLOATING_MENUS)
        try:
            dialog.OPEN_FLOATING_MENUS[:] = [parent, child]
            parent.setProperty('submenu.hidden', '1')
            with mock.patch.object(dialog, 'submenuStyle', return_value=dialog.SUBMENU_CASCADE):
                dialog.syncFloatingMenuVisibility()
            self.assertEqual(parent.getProperty('submenu.hidden'), '')
            self.assertEqual(child.getProperty('submenu.hidden'), '')

            with mock.patch.object(dialog, 'submenuStyle', return_value=dialog.SUBMENU_REPLACE):
                dialog.syncFloatingMenuVisibility()
            self.assertEqual(parent.getProperty('submenu.hidden'), '1')
            self.assertEqual(child.getProperty('submenu.hidden'), '')
        finally:
            dialog.OPEN_FLOATING_MENUS[:] = saved
