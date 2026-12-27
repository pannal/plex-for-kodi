"""
The add-on's Settings in the Modern (2027) theme: Plex Uno's pickers beside the sidebar (settings.SettingsPickers,
themes/modern-2027/script-plex-settings_picker.xml.tpl) - the sections, a section's settings over them and a setting's values
over those, each Back to the one under it - with the focused row's description in a panel beside it. A setting's row
is its name over its value, ticked when it's a switch that's on, a chevron when it opens values. PM4K's own themes
keep the Settings window. The server type's hidden sections and settings stay hidden.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402
from lib import providers  # noqa: E402
from lib.windows import dialog, home, kodigui, settings  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402


class Setting(object):
    userAware = False

    def __init__(self, ID, kind, value=None, desc='', label='L', options=None, show=True):
        self.ID, self.type, self.value, self.desc, self.label = ID, kind, value, desc, label
        self.options = options or []
        self.show = show

    def should_show(self):
        return self.show

    def get(self):
        return self.value

    def set(self, value):
        self.value = value

    def valueLabel(self):
        return dict(self.options).get(self.value, self.value)

    def optionIndex(self):
        return [o[0] for o in self.options].index(self.value)


def pickers(sections):
    p = settings.SettingsPickers.__new__(settings.SettingsPickers)
    p.settings = type('S', (), {'SECTION_IDS': tuple(sections), '__getitem__': lambda self, k: sections[k]})()
    p.userNote = ''
    return p


class RowsTest(KodiTestCase):
    def test_a_rows_properties(self):
        dlg = dialog.SelectDialog.__new__(dialog.SelectDialog)
        dlg.options = [('a', 'A', True, {'more': '1', 'description': 'D'}), ('b', 'B')]
        dlg.trim, dlg.menu, dlg.selectedIdx = False, False, None
        items = dlg.optionItems()
        self.assertEqual((items[0].getProperty('more'), items[0].getProperty('description')), ('1', 'D'))
        self.assertEqual(items[0].getProperty('current'), '1')
        self.assertEqual(items[1].getProperty('more'), '')

    def test_a_settings_row(self):
        p = pickers({})
        switch = Setting('s', 'BOOL', True, desc='Help.')
        self.assertEqual(p.settingRow(switch), (switch, 'L', True, {'description': 'Help.', 'toggle': '1', 'checked': '1'}))
        off_switch = Setting('s2', 'BOOL', False)
        self.assertEqual(p.settingRow(off_switch), (off_switch, 'L', False, {'toggle': '1', 'checked': ''}))
        disabled_switch = Setting('video_show_playlist', 'BOOL', True)
        self.assertEqual(
            p.settingRow(disabled_switch),
            (disabled_switch, 'L', True, {
                'disabled': '1',
                'description': settings.T(35441, 'Unavailable in the current theme.'),
                'toggle': '1',
                'checked': '1',
            }),
        )
        choice = Setting('c', 'OPTIONS', 'x', options=[('x', 'Ex'), ('y', 'Why')])
        self.assertEqual(p.settingRow(choice), (choice, ('L', 'Ex'), False, {'more': '1'}))


    def test_right_enters_a_category_left_closes_and_disabled_rows_do_not_activate(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg.getFocusId = lambda: dlg.OPTIONS_LIST_ID
        row = kodigui.ManagedListItem('Category')
        row.setProperty('more', '1')
        dlg.optionsList = mock.Mock()
        dlg.optionsList.getSelectedItem.return_value = row
        dlg.doClose = mock.Mock()
        with mock.patch.object(dialog.SelectDialog, 'setChoice') as activate:
            dlg.onAction(xbmcgui.ACTION_MOVE_RIGHT)
            activate.assert_called_once_with()
            row.setProperty('disabled', '1')
            dlg.onClick(dlg.OPTIONS_LIST_ID)
            activate.assert_called_once_with()
        dlg.onAction(xbmcgui.ACTION_MOVE_LEFT)
        dlg.doClose.assert_called_once_with()

class PickersTest(KodiTestCase):
    def test_the_servers_hidden_sections_and_settings_stay_hidden(self):
        shown = Setting('shown', 'BOOL', False)
        hidden = Setting('gone', 'BOOL', False)
        invisible = Setting('off', 'BOOL', False, show=False)
        p = pickers({'main': ('Main', [shown, hidden, invisible, None]), 'network': ('Network', [])})
        provider = SimpleNamespace(hiddenSections=('network',), hiddenSettings=('gone',))
        with mock.patch.object(providers, 'active', return_value=provider), \
                mock.patch.object(p, 'picker') as picker:
            p.show()
            self.assertEqual([o[0] for o in picker.call_args[0][1]], ['main'])
            p.showSection('main')
            self.assertEqual([o[0] for o in picker.call_args[0][1]], [shown])

    def test_default_and_existing_theme_selections(self):
        option = next(o for o in settings.Settings()['ui'][1] if o and o.ID == 'theme')
        label = 'Modern (2027)'
        self.assertEqual((settings.util.DEF_THEME, option.get(), option.valueLabel()), ('modern-2027', 'modern-2027', label))
        for stored in ('classic', 'modern', 'modern-colored', 'modern-dotted', 'modern-2027'):
            settings.util.setSetting('theme', stored)
            selected = next(o for o in settings.Settings()['ui'][1] if o and o.ID == 'theme')
            self.assertEqual(selected.get(), stored)
            self.assertEqual(selected.valueLabel() == label, stored == 'modern-2027')

    def test_compact_is_a_theme_choice(self):
        settings.util.setSetting('theme', 'modern-2027-compact')
        options = {o.ID: o for o in settings.Settings()['ui'][1] if o}
        self.assertNotIn('hide_hub_summary', options)
        self.assertEqual(options['theme'].valueLabel(), 'Modern (2027) Compact')

    def test_editing(self):
        p = pickers({})
        switch = Setting('s', 'BOOL', False)
        p.editSetting(switch)
        self.assertTrue(switch.value)
        choice = Setting('c', 'OPTIONS', 'x', options=[('x', 'Ex'), ('y', 'Why')])
        with mock.patch.object(p, 'picker', return_value='y') as picker:
            p.editSetting(choice)
        self.assertEqual(choice.value, 'y')
        self.assertEqual(picker.call_args[1]['selected_idx'], 0)
        self.assertTrue(picker.call_args[1]['radio'])
        self.assertEqual(picker.call_args[0][1], [('x', 'Ex'), ('y', 'Why')])

        dlg = dialog.SelectDialog.__new__(dialog.SelectDialog)
        dlg.options = picker.call_args[0][1]
        dlg.trim, dlg.menu = False, False
        dlg.radio = picker.call_args[1]['radio']
        dlg.selectedIdx = picker.call_args[1]['selected_idx']
        items = dlg.optionItems()
        self.assertEqual([(i.getProperty('radio'), i.getProperty('selected')) for i in items],
                         [('1', '1'), ('1', '')])

    def test_choose_values_uses_toggles_and_preserves_disabled(self):
        p = pickers({})
        multi = Setting(
            'player_show_buttons',
            'MULTI',
            ['video_show_audio', 'video_show_repeat'],
            options=[
                ('video_show_audio', 'Audio'),
                ('video_show_repeat', 'Repeat'),
                ('video_show_subtitles', 'Subtitles'),
            ],
        )
        multi.optionIndex = lambda: [0, 1]
        captured = {}

        def fake_picker(heading, options, on_choice=None, **kwargs):
            captured['initial'] = options
            captured['toggled'] = on_choice('video_show_subtitles')

        with mock.patch.object(p, 'picker', side_effect=fake_picker):
            p.chooseValues(multi)

        self.assertEqual(captured['initial'], [
            ('video_show_audio', 'Audio', True, {'toggle': '1', 'checked': '1'}),
            ('video_show_repeat', 'Repeat', True, {
                'toggle': '1',
                'checked': '1',
                'disabled': '1',
                'description': settings.T(35441, 'Unavailable in the current theme.'),
            }),
            ('video_show_subtitles', 'Subtitles', False, {'toggle': '1', 'checked': ''}),
        ])
        refreshed, sel_idx = captured['toggled']
        self.assertEqual(sel_idx, 2)
        self.assertEqual(refreshed[2][3], {'toggle': '1', 'checked': '1'})


class OpenTest(KodiTestCase):
    def test_theme_choice_unwinds_pickers_and_requests_xml_recompile(self):
        from plexnet.signalsmixin import SignalsMixin

        for before, selected in [('modern-2027', 'modern-2027-compact'), ('modern-2027-compact', 'modern-2027'),
                                 ('modern-2027', 'modern-2027'), ('modern-2027-compact', None)]:
            with self.subTest(before=before, selected=selected):
                settings.util.setSetting('theme', before)
                theme = next(o for o in settings.Settings()['ui'][1] if o and o.ID == 'theme')
                menus = pickers({'ui': ('UI', [theme])})
                win = home.HomeWindow.__new__(home.HomeWindow)
                win.hasRail = True
                win._applyTheme = win._closing = win._reloadOnReinit = False
                win.closeOption = None
                win.setFocusId = mock.Mock()
                win.doClose = mock.Mock()
                signals = SignalsMixin()
                signals.on('theme_relevant_setting', win.setThemeDirty)
                changed = selected is not None and selected != before

                def picker(heading, options, on_choice=None, **kwargs):
                    if on_choice is None:
                        return selected
                    key = options[0][0]
                    result = on_choice(key)
                    self.assertEqual(result is None, changed)
                    win.doClose.assert_not_called()
                    return key if result is None else None

                with mock.patch.object(menus, 'picker', side_effect=picker), \
                        mock.patch.object(settings.plexnet.util, 'APP', signals), \
                        mock.patch.object(settings, 'openWindow', side_effect=menus.show):
                    win.doUserOption('settings')
                self.assertEqual(win.closeOption, 'recompile' if changed else None)
                self.assertEqual(win.doClose.call_count, int(changed))

    def test_the_modern2027_themes_pickers(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(settings.SettingsPickers, 'show') as shown, \
                mock.patch.object(settings.SettingsPickers, '__init__', return_value=None), \
                mock.patch.object(settings.SettingsWindow, 'open') as window:
            settings.openWindow()
        shown.assert_called_once_with()
        window.assert_not_called()

    def test_pm4ks_settings_window(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False), \
                mock.patch.object(settings.SettingsPickers, 'show') as shown, \
                mock.patch.object(settings.SettingsWindow, 'open') as window:
            settings.openWindow()
        shown.assert_not_called()
        window.assert_called_once_with()


class DescriptionTest(KodiTestCase):
    def test_its_panel_fits_the_text(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg._closing = False
        dlg._desc, dlg._descHeight, dlg._descLines = '', None, {}
        dlg.heading = 'Main'
        dlg.options = [('a', 'A', False, {'description': 'word ' * 30})]
        dlg.lastSelectedItem = 0
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        dlg.fitDescription()
        lines = settings.util.wrappedLines('word ' * 30, width=settings.SettingsPickerDialog.DESC_WRAP_CHARS)
        self.assertGreater(lines, 1)
        self.assertEqual(dlg.props['description'], 'word ' * 30)
        height = lines * settings.SettingsPickerDialog.LINE_HEIGHT + 2 * settings.SettingsPickerDialog.PAD
        controls[settings.SettingsPickerDialog.DESC_BACKDROP_ID].setHeight.assert_called_once_with(
            settings.util.vscalei(height))
        controls[settings.SettingsPickerDialog.DESC_BORDER_ID].setHeight.assert_called_once_with(
            settings.util.vscalei(height))
        controls[settings.SettingsPickerDialog.DESC_GROUP_ID].setPosition.assert_called_once_with(
            settings.SettingsPickerDialog.DESC_X,
            settings.util.vscalei(dlg.FRAME_TOP + dlg.HEADER_HEIGHT),
        )

    def test_description_card_tracks_focused_row_even_when_text_unchanged(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg._closing = False
        dlg._desc, dlg._descHeight, dlg._descLines = '', None, {}
        dlg.heading = 'UI'
        dlg.options = [
            ('a', 'A', False, {'description': 'Same help.'}),
            ('b', 'B', False, {'description': 'Same help.'}),
            ('c', 'C', False, {'description': 'Same help.'}),
        ]
        dlg.lastSelectedItem = 0
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())

        dlg.fitDescription()
        group = controls[settings.SettingsPickerDialog.DESC_GROUP_ID]
        y0 = settings.util.vscalei(dlg.FRAME_TOP + dlg.HEADER_HEIGHT)
        self.assertEqual(group.setPosition.call_args_list, [mock.call(settings.SettingsPickerDialog.DESC_X, y0)])

        # Calling again on the same row should not call setPosition redundantly.
        dlg.fitDescription()
        self.assertEqual(group.setPosition.call_count, 1)

        # Moving to row 2 with identical text must still reposition the card beside row 2.
        dlg.lastSelectedItem = 2
        dlg.fitDescription()
        y2 = y0 + 2 * dlg.ROW_HEIGHT
        self.assertEqual(group.setPosition.call_args_list, [
            mock.call(settings.SettingsPickerDialog.DESC_X, y0),
            mock.call(settings.SettingsPickerDialog.DESC_X, y2),
        ])

    def test_description_card_clamps_inside_viewport_bottom(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg._closing = False
        dlg._desc, dlg._descHeight, dlg._descLines = '', None, {}
        dlg.heading = 'UI'
        long_desc = '\n'.join([f'Line {i}' for i in range(18)])
        dlg.options = [(f'r{i}', f'Row {i}', False, {'description': long_desc}) for i in range(12)]
        dlg.lastSelectedItem = 11
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())

        dlg.fitDescription()
        pos_x, pos_y = controls[settings.SettingsPickerDialog.DESC_GROUP_ID].setPosition.call_args[0]
        self.assertEqual(pos_x, settings.SettingsPickerDialog.DESC_X)
        self.assertLessEqual(pos_y + settings.util.vscalei(dlg._descHeight), 1080 - 24)

    def test_about_card_tracks_focused_row(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg._closing = False
        dlg._desc, dlg._descHeight, dlg._descLines = '', None, {}
        dlg.heading = 'About'
        dlg.options = [
            ('a', 'Version', False, {'about.value': '2.0.6'}),
            ('b', 'Platform', False, {'about.value': 'Linux'}),
        ]
        dlg.lastSelectedItem = 1
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())

        dlg.fitDescription()
        y1 = settings.util.vscalei(dlg.FRAME_TOP + dlg.HEADER_HEIGHT) + dlg.ROW_HEIGHT
        about_group = controls[settings.SettingsPickerDialog.ABOUT_GROUP_ID]
        about_group.setPosition.assert_called_once_with(settings.SettingsPickerDialog.DESC_X, y1)
        # Re-running on same row skips redundant setPosition.
        dlg.fitDescription()
        self.assertEqual(about_group.setPosition.call_count, 1)

    def test_picker_template_uses_dynamic_menu_palette(self):
        import os
        import xml.etree.ElementTree as ET

        target = self.mktemp()
        make_engine(target).apply('modern-2027', lambda *args: None)
        root = ET.parse(os.path.join(target, 'script-plex-settings_picker.xml')).getroot()
        desc_group = root.find(".//control[@id='300']")
        self.assertIsNotNone(desc_group)
        fill = desc_group.find(".//control[@id='301']")
        border = desc_group.find(".//control[@id='304']")
        self.assertEqual(fill.findtext('width'), '500')
        self.assertEqual(fill.findtext('texture'), 'script.plex/menu/panel-fill-15.png')
        self.assertEqual(fill.findtext('colordiffuse'), '$INFO[Window(10000).Property(script.plex.menu.surface)]')
        self.assertIsNotNone(border)
        self.assertEqual(border.findtext('texture'), 'script.plex/menu/panel-border-15.png')
        self.assertEqual(border.findtext('colordiffuse'), '$INFO[Window(10000).Property(script.plex.menu.border)]')

        about_group = root.find(".//control[@id='310']")
        self.assertIsNotNone(about_group)
        about_textures = [(c.findtext('texture'), c.findtext('colordiffuse')) for c in about_group.findall("control[@type='image']")]
        self.assertIn(('script.plex/menu/panel-fill-15.png', '$INFO[Window(10000).Property(script.plex.menu.surface)]'), about_textures)
        self.assertIn(('script.plex/menu/panel-border-15.png', '$INFO[Window(10000).Property(script.plex.menu.border)]'), about_textures)

    def test_it_follows_focus_down_and_up_the_list(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg._closing = False
        dlg._desc, dlg._descHeight, dlg._descLines = '', None, {}
        dlg.options = [('a', 'A', False, {'description': 'First.'}), ('b', 'B', False, {'description': 'Second.'})]
        dlg.nonPlayback, dlg.onContext = True, None
        dlg.roundRobin = True
        dlg.lastSelectedItem = 0
        focused = [0]
        dlg.optionsList = mock.Mock()
        dlg.optionsList.size.return_value = len(dlg.options)
        dlg.optionsList.control.getSelectedPosition.side_effect = lambda: focused[0]
        dlg.optionsList.topHasFocus.side_effect = lambda: focused[0] == 0
        dlg.optionsList.bottomHasFocus.side_effect = lambda: focused[0] == len(dlg.options) - 1
        dlg.getFocusId = lambda: dlg.OPTIONS_LIST_ID
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        dlg.getControl = lambda cid: mock.Mock()
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            focused[0] = 1  # Kodi has moved focus down by the time onAction() runs
            dlg.onAction(xbmcgui.ACTION_MOVE_DOWN)
            self.assertEqual(dlg.props['description'], 'Second.')
            focused[0] = 0
            dlg.onAction(xbmcgui.ACTION_MOVE_UP)
            self.assertEqual(dlg.props['description'], 'First.')

            dlg.onAction(xbmcgui.ACTION_MOVE_UP)
            dlg.optionsList.setSelectedItemByPos.assert_called_with(1)
            self.assertEqual(dlg.props['description'], 'Second.')
            focused[0] = 1
            dlg.onAction(xbmcgui.ACTION_MOVE_DOWN)
            dlg.optionsList.setSelectedItemByPos.assert_called_with(0)
            self.assertEqual(dlg.props['description'], 'First.')

    def test_settings_opens_wrapping_pickers(self):
        with mock.patch.object(settings.SettingsPickerDialog, 'open') as opened:
            settings.SettingsPickers.picker('Settings', [('a', 'A'), ('b', 'B')])
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        with mock.patch.object(kodigui.BaseDialog, '__init__'), mock.patch.object(dlg, 'applyLook'):
            dialog.SelectDialog.__init__(dlg, **opened.call_args.kwargs)
        self.assertTrue(dlg.roundRobin)

    def test_left_from_scrollbar_does_not_close_settings_picker_and_button_gets_more(self):
        dlg = settings.SettingsPickerDialog.__new__(settings.SettingsPickerDialog)
        dlg.getFocusId = lambda: 1150  # scrollbar, not OPTIONS_LIST_ID
        dlg.optionsList = mock.Mock()
        dlg.options = []
        dlg.lastSelectedItem = 0
        dlg._closing = True
        dlg.nonPlayback = True
        dlg.doClose = mock.Mock()
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            dlg.onAction(xbmcgui.ACTION_MOVE_LEFT)
        dlg.doClose.assert_not_called()

        p = pickers({})
        btn = Setting('btn', 'BUTTON', '')
        _, _, _, props = p.settingRow(btn)
        self.assertEqual(props.get('more'), '1')
