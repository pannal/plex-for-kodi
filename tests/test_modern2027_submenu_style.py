"""
Configurable Modern (2027) nested submenu behavior (submenu_style setting):
- Replace (default): opening any child floating menu hides the parent menu frame cleanly (submenu.hidden='1' +
  covered='1') and shows the child in its place; closing restores the parent.
- Cascade: every nested menu keeps its parent visible (submenu.hidden='', covered='1' hides only companion
  description/detail cards) and fans outward beside the parent (rightward from left/sidebar menus, leftward
  from right-edge/OSD menus), including UserMenuDialog -> Settings -> Category -> Value.
"""

import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from lib import util  # noqa: E402
from lib.windows import dialog, home, kodigui, playersettings, settings  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface, make_engine  # noqa: E402


_NEXT_WIN_ID = [13001]


def _make_dialog(cls, *, heading='H', options=None, beside_sidebar=False, anchor=None, user_menu=False):
    dlg = cls.__new__(cls)
    dlg.windowId = _NEXT_WIN_ID[0]
    _NEXT_WIN_ID[0] += 1
    dlg.optionsList = mock.Mock()
    dlg.optionsList.size.return_value = 0
    controls = {}
    dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
    dlg.setFocusId = mock.Mock()
    dlg._closing = False
    cls.__init__(
        dlg,
        cls.xmlFile,
        '',
        'Main',
        '1080i',
        heading=heading,
        options=options or [('a', 'A'), ('b', 'B'), ('c', 'C')],
        non_playback=True,
        beside_sidebar=beside_sidebar,
        anchor=anchor,
    )
    return dlg, controls


class SubmenuStyleSettingAndTemplateTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_submenu_style_setting_registered_in_ui_section_with_replace_default(self):
        s = settings.Settings()
        ui_settings = [item for item in s['ui'][1] if item is not None]
        setting = next((item for item in ui_settings if item.ID == 'submenu_style'), None)
        self.assertIsNotNone(setting)
        self.assertEqual(setting.default, 'replace')
        self.assertEqual([key for key, _ in setting.options], ['replace', 'cascade'])
        self.assertEqual(dialog.submenuStyle(), 'replace')

        util.setSetting('submenu_style', 'cascade')
        self.assertEqual(dialog.submenuStyle(), 'cascade')

    def test_modern2027_templates_gate_frame_on_submenu_hidden_and_detail_on_covered(self):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-submenu-style-'))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
        data = prepare_template_data('modern-2027', TEMPLATE_CONTEXTS)

        for tpl in (
            'script-plex-settings_select_dialog.xml.tpl',
            'script-plex-settings_picker.xml.tpl',
            'script-plex-user_menu.xml.tpl',
            'script-plex-video_settings_dialog.xml.tpl',
        ):
            root = ET.fromstring(engine.compile(tpl, data))
            frame = root.find(".//control[@id='200']")
            self.assertIsNotNone(frame, tpl)
            self.assertIn('String.IsEmpty(Window.Property(submenu.hidden))', frame.findtext('visible') or '', tpl)

        select_root = ET.fromstring(engine.compile('script-plex-settings_select_dialog.xml.tpl', data))
        detail = select_root.find(".//control[@id='320']")
        self.assertIn('String.IsEmpty(Window.Property(covered))', detail.findtext('visible') or '')


class SubmenuReplaceAndCascadeBehaviorTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        dialog.OPEN_FLOATING_MENUS.clear()
        self.addCleanup(dialog.OPEN_FLOATING_MENUS.clear)

    def test_replace_mode_hides_parent_frame_and_restores_on_close(self):
        util.setSetting('submenu_style', 'replace')
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(util, 'CRON', mock.Mock()),
        ):
            lvl1, _ = _make_dialog(settings.SettingsPickerDialog, heading='Settings', beside_sidebar=True)
            lvl1.onFirstInit()
            self.assertEqual((lvl1.getProperty('covered'), lvl1.getProperty('submenu.hidden')), ('', ''))
            self.assertEqual(lvl1._frameRect[0], 325)
            self.assertEqual(lvl1._frameRect[1], dialog.UserMenuDialog.FRAME_TOP)

            lvl2, _ = _make_dialog(settings.SettingsPickerDialog, heading='User Interface', beside_sidebar=True)
            lvl2.onFirstInit()
            self.assertEqual((lvl1.getProperty('covered'), lvl1.getProperty('submenu.hidden')), ('1', '1'))
            self.assertEqual((lvl2.getProperty('covered'), lvl2.getProperty('submenu.hidden')), ('', ''))
            self.assertEqual(lvl2._frameRect[0], 325)

            lvl3, _ = _make_dialog(settings.SettingsPickerDialog, heading='Theme', beside_sidebar=True)
            lvl3.onFirstInit()
            self.assertEqual((lvl1.getProperty('covered'), lvl1.getProperty('submenu.hidden')), ('1', '1'))
            self.assertEqual((lvl2.getProperty('covered'), lvl2.getProperty('submenu.hidden')), ('1', '1'))
            self.assertEqual(lvl3._frameRect[0], 325)

            lvl3.onClosed()
            self.assertEqual((lvl2.getProperty('covered'), lvl2.getProperty('submenu.hidden')), ('', ''))
            self.assertEqual((lvl1.getProperty('covered'), lvl1.getProperty('submenu.hidden')), ('1', '1'))

            lvl2.onClosed()
            self.assertEqual((lvl1.getProperty('covered'), lvl1.getProperty('submenu.hidden')), ('', ''))

            lvl1.onClosed()
            self.assertEqual(dialog.OPEN_FLOATING_MENUS, [])

    def test_cascade_mode_keeps_parents_visible_and_fans_outward_right_from_user_menu(self):
        util.setSetting('submenu_style', 'cascade')
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(util, 'CRON', mock.Mock()),
        ):
            # Level 1: UserMenuDialog (325..649, top at 42 aligned with sidebar user card)
            user_menu, _ = _make_dialog(
                dialog.UserMenuDialog,
                heading='',
                options=[('switch', 'Switch User'), ('wt', 'Watch together'), ('type', 'Change server type'), ('settings', 'Settings')],
            )
            user_menu.onFirstInit()
            user_menu.lastSelectedItem = 3  # 'Settings' row
            self.assertEqual(user_menu._frameRect[0], 325)
            self.assertEqual(user_menu._frameRect[1], 42)
            self.assertEqual(user_menu._frameRect[2], 324)

            # Level 2: Settings sections cascades right beside UserMenu (649 + 16 = 665), top-aligned at y=42
            lvl2, _ = _make_dialog(settings.SettingsPickerDialog, heading='Settings', beside_sidebar=True)
            self.assertEqual(lvl2.getProperty('beside_sidebar'), '')
            lvl2.onFirstInit()
            self.assertEqual(user_menu.getProperty('covered'), '1')
            self.assertEqual(user_menu.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl2.getProperty('beside_sidebar'), '')
            self.assertEqual(lvl2._frameRect[0], 665)
            self.assertEqual(lvl2._frameRect[1], 42)

            # Level 3: User Interface cascades right beside Settings (665 + 424 + 16 = 1105), still top-aligned at y=42
            lvl2.lastSelectedItem = 1
            lvl3, _ = _make_dialog(settings.SettingsPickerDialog, heading='User Interface', beside_sidebar=True)
            lvl3.onFirstInit()
            self.assertEqual(lvl2.getProperty('covered'), '1')
            self.assertEqual(lvl2.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl3._frameRect[0], 1105)
            self.assertEqual(lvl3._frameRect[1], 42)

            # Level 4: Theme value picker continues fanning right, clamped cleanly at 1896 - 424 = 1472, y=42
            lvl3.lastSelectedItem = 2
            lvl4, _ = _make_dialog(settings.SettingsPickerDialog, heading='Theme', beside_sidebar=True)
            lvl4.onFirstInit()
            self.assertEqual(lvl3.getProperty('covered'), '1')
            self.assertEqual(lvl3.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl4._frameRect[0], 1472)
            self.assertEqual(lvl4._frameRect[1], 42)

            # Companion description card follows cascaded Settings frame rather than hardcoded DESC_X=769
            lvl4.onClosed()
            lvl3.options = [('a', 'A', False, {'description': 'Help text.'})]
            lvl3.lastSelectedItem = 0
            lvl3.fitDescription()
            self.assertGreater(lvl3._descPos[0], 1105)

            lvl3.onClosed()
            lvl2.onClosed()
            user_menu.onClosed()

    def test_cascade_mode_fans_leftward_from_right_edge_osd_menu(self):
        util.setSetting('submenu_style', 'cascade')
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(util, 'CRON', mock.Mock()),
        ):
            # Parent anchored at right OSD corner (1904, 976, 'bottom-right') -> panel x=1480..1904 (clamped 1472..1896)
            parent, _ = _make_dialog(
                dialog.SelectDialog,
                heading='Playback Settings',
                anchor=playersettings.OSD_MENU_ANCHOR,
            )
            parent.onFirstInit()
            px, py, pw, ph = parent._frameRect

            child, _ = _make_dialog(
                dialog.WideSelectDialog,
                heading='Audio',
                anchor=playersettings.OSD_MENU_ANCHOR,
            )
            child.onFirstInit()
            cx, cy, cw, ch = child._frameRect
            self.assertEqual(cx, px - dialog.CASCADE_GAP - cw)
            self.assertEqual(cy + ch, py + ph)
            self.assertEqual(parent.getProperty('submenu.hidden'), '')

            child.onClosed()
            parent.onClosed()

    def test_user_menu_keeps_parent_open_for_submenus_in_cascade_mode(self):
        util.setSetting('submenu_style', 'cascade')
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.userMenuItems = lambda: [
            kodigui.ManagedListItem('Settings', data_source='settings'),
            kodigui.ManagedListItem('Exit', data_source='exit'),
        ]
        win.doUserOption = mock.Mock(return_value=None)
        captured = {}

        def fake_show(heading, rows, **kwargs):
            captured['kwargs'] = kwargs
            # Simulate picking 'settings' via on_choice (keeps UserMenuDialog open while Settings cascades!)
            on_choice = kwargs.get('on_choice')
            self.assertIsNotNone(on_choice)
            refreshed = on_choice('settings')
            self.assertIsNotNone(refreshed)
            return None

        with mock.patch.object(dialog, 'showOptionsDialog', side_effect=fake_show):
            win.showUserMenu()
        win.doUserOption.assert_called_once_with(force_option='settings')

        # Switching submenu_style back to replace inside Settings closes UserMenuDialog without re-running Settings
        win.doUserOption.reset_mock()

        def switch_to_replace(force_option=None):
            util.setSetting('submenu_style', 'replace')

        win.doUserOption.side_effect = switch_to_replace

        def fake_show_switch(heading, rows, **kwargs):
            self.assertIsNone(kwargs['on_choice']('settings'))
            return 'settings'

        util.setSetting('submenu_style', 'cascade')
        with mock.patch.object(dialog, 'showOptionsDialog', side_effect=fake_show_switch):
            win.showUserMenu()
        win.doUserOption.assert_called_once_with(force_option='settings')

    def test_live_switch_cascade_to_replace_and_back_restores_settings_position(self):
        util.setSetting('submenu_style', 'cascade')
        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(util, 'CRON', mock.Mock()),
        ):
            user_menu, _ = _make_dialog(
                dialog.UserMenuDialog,
                heading='',
                options=[('settings', 'Settings')],
            )
            user_menu.onFirstInit()

            lvl2, _ = _make_dialog(
                settings.SettingsPickerDialog,
                heading='Settings',
                options=[('ui', 'User Interface', False, {'description': 'UI help.'})],
                beside_sidebar=True,
            )
            lvl2.onFirstInit()
            self.assertEqual(lvl2._frameRect[0], 665)
            self.assertEqual(lvl2.getProperty('beside_sidebar'), '')

            lvl3, _ = _make_dialog(
                settings.SettingsPickerDialog,
                heading='User Interface',
                options=[('submenu_style', 'Submenu style', False, {'description': 'Nested menus.'})],
                beside_sidebar=True,
            )
            lvl3.onFirstInit()
            self.assertEqual(lvl3._frameRect[0], 1105)
            self.assertEqual(lvl3.getProperty('beside_sidebar'), '')

            # Switch live from Cascade to Replace: Settings panels must return beside sidebar at x=325
            # and companion description card must move to x=769 (not jump to x=1472 and overlap!)
            util.setSetting('submenu_style', 'replace')
            dialog.syncFloatingMenuVisibility()
            self.assertEqual(user_menu.getProperty('submenu.hidden'), '1')
            self.assertEqual(lvl2.getProperty('submenu.hidden'), '1')
            self.assertEqual(lvl3.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl2.getProperty('beside_sidebar'), '1')
            self.assertEqual(lvl2._frameRect[0], 325)
            self.assertEqual(lvl3.getProperty('beside_sidebar'), '1')
            self.assertEqual(lvl3._frameRect[0], 325)
            self.assertEqual(lvl3._descPos[0], settings.SettingsPickerDialog.DESC_X)

            # Switch live back to Cascade: parents unhide and panels fan right beside UserMenu again
            util.setSetting('submenu_style', 'cascade')
            dialog.syncFloatingMenuVisibility()
            self.assertEqual(user_menu.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl2.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl3.getProperty('submenu.hidden'), '')
            self.assertEqual(lvl2.getProperty('beside_sidebar'), '')
            self.assertEqual(lvl2._frameRect[0], 665)
            self.assertEqual(lvl3.getProperty('beside_sidebar'), '')
            self.assertEqual(lvl3._frameRect[0], 1105)

            lvl3.onClosed()
            lvl2.onClosed()
            user_menu.onClosed()


if __name__ == '__main__':
    unittest.main()
