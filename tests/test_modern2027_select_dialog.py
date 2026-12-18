"""
The option picker's Modern (2027) look (SelectDialog / WideSelectDialog):
- Slim floating card frame (includes/option_card_frame, controls 200-203) wraps its actual rows up to 12, then scrolls.
- Anchor placement clamps inside the 1080i viewport via kodigui.clampMenuRect().
- In-playback menus always apply NEUTRAL_PALETTE; non-playback menus derive dynamic/static menu.* properties.
- Radio circles, On/Off toggle sliders, Left-to-close, Right-to-open-more, and WideSelectDialog (480px) work cleanly.
- PM4K's own templates have no frame and never query Modern (2027) controls.
"""

import os
import tempfile
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
import xbmcgui

from lib import menu_colors, util
from lib.windows import dialog, kodigui

from .base import KodiTestCase, make_engine


def picker(options, frame=True, **kwargs):
    w = dialog.SelectDialog.__new__(dialog.SelectDialog)
    w._props = {}
    w.setProperty = lambda key, value: w._props.__setitem__(key, value)
    w.getProperty = lambda key: w._props.get(key, '')
    w.heading = kwargs.get('heading', 'Heading')
    w.nonPlayback = kwargs.get('non_playback', False)
    w.neutralPalette = kwargs.get('neutral', not w.nonPlayback)
    w.anchor = kwargs.get('anchor')
    w.radio = bool(kwargs.get('radio'))
    w.roundRobin = True
    w.lastSelectedItem = 0
    dialog.SelectDialog.applyLook(w, kwargs)
    w.options = options
    w.selectedIdx = kwargs.get('selected_idx')
    w.trim = True
    w.onChoice = kwargs.get('on_choice')
    w.choice = None
    w.optionsList = mock.Mock()
    w.getFocusId = mock.Mock(return_value=dialog.SelectDialog.OPTIONS_LIST_ID)
    w.setFocusId = mock.Mock()
    w.doClose = mock.Mock()
    controls = {i: mock.Mock() for i in (200, 201, 202, 203)}

    def getControl(control_id):
        if frame and control_id in controls:
            return controls[control_id]
        raise RuntimeError(f'Non-Existent Control {control_id}')

    w.getControl = getControl
    return w, controls


def items(w):
    return w.optionsList.addItems.call_args[0][0]


class Modern2027SelectDialogTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        # the Modern (2027) theme: only its templates have the frame
        patcher = mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_frame_fits_the_rows(self):
        w, controls = picker([(str(i), str(i)) for i in range(3)])
        w.showOptions()
        list_h = 3 * dialog.SelectDialog.ROW_HEIGHT
        expected_panel_h = list_h + util.vscalei(dialog.SelectDialog.HEADER_HEIGHT + dialog.SelectDialog.PAD_Y)
        w.optionsList.setHeight.assert_called_with(list_h)
        controls[201].setHeight.assert_called_with(expected_panel_h)
        controls[203].setHeight.assert_called_with(expected_panel_h)
        controls[202].setHeight.assert_called_with(expected_panel_h + util.vscalei(80))
        controls[200].setPosition.assert_called_with(
            dialog.SelectDialog.FRAME_X,
            util.vscalei(dialog.SelectDialog.FRAME_TOP + dialog.SelectDialog.HEADER_HEIGHT),
        )

    def test_long_lists_scroll_at_twelve_rows(self):
        w, _ = picker([(str(i), str(i)) for i in range(20)])
        w.showOptions()
        w.optionsList.setHeight.assert_called_with(util.vscalei(dialog.SelectDialog.LIST_HEIGHT))

    def test_anchor_positions_and_clamps_inside_viewport(self):
        w, controls = picker([(str(i), str(i)) for i in range(3)], anchor=(1800, 1020, 'top-left'))
        w.showOptions()
        list_h = 3 * dialog.SelectDialog.ROW_HEIGHT
        panel_h = list_h + util.vscalei(dialog.SelectDialog.HEADER_HEIGHT + dialog.SelectDialog.PAD_Y)
        clamped_x, clamped_y = kodigui.clampMenuRect(1800, 1020, dialog.SelectDialog.PANEL_WIDTH, panel_h)
        controls[200].setPosition.assert_called_with(
            clamped_x + dialog.SelectDialog.PAD_X,
            clamped_y + util.vscalei(dialog.SelectDialog.HEADER_HEIGHT),
        )

    def test_bottom_right_anchor_aligns_above_osd(self):
        w, controls = picker([(str(i), str(i)) for i in range(4)], anchor=(1880, 910, 'bottom-right'))
        w.showOptions()
        list_h = 4 * dialog.SelectDialog.ROW_HEIGHT
        panel_h = list_h + util.vscalei(dialog.SelectDialog.HEADER_HEIGHT + dialog.SelectDialog.PAD_Y)
        expected_x = 1880 - dialog.SelectDialog.PANEL_WIDTH
        expected_y = 910 - panel_h
        clamped_x, clamped_y = kodigui.clampMenuRect(expected_x, expected_y, dialog.SelectDialog.PANEL_WIDTH, panel_h)
        controls[200].setPosition.assert_called_with(
            clamped_x + dialog.SelectDialog.PAD_X,
            clamped_y + util.vscalei(dialog.SelectDialog.HEADER_HEIGHT),
        )

    def test_pm4ks_template_has_no_frame_to_size(self):
        w, _ = picker([('a', 'A')], frame=False)
        w.showOptions()
        w.optionsList.setHeight.assert_not_called()

    def test_pm4ks_themes_never_ask_kodi_for_the_frame(self):
        # Kodi logs an error for every control a window asks for that its template hasn't
        w, _ = picker([('a', 'A')], frame=False)
        w.getControl = mock.Mock(side_effect=RuntimeError('Non-Existent Control 200'))
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            w.showOptions()
        w.getControl.assert_not_called()

    def test_menu_nested_and_beside_sidebar_looks(self):
        w, _ = picker([('a', 'A')], menu=True, nested=True, beside_sidebar=True)
        w.showOptions()
        self.assertEqual(items(w)[0].getProperty('menu'), '1')
        self.assertEqual(w.getProperty('nested'), '1')
        self.assertEqual(w.getProperty('beside_sidebar'), '1')

    def test_the_current_choice_and_radio_and_toggle_rows_are_marked(self):
        w, _ = picker(
            [
                ('a', 'A'),
                ('b', 'B'),
                ('c', 'C', True),
                ('d', 'D', False, {'toggle': '1', 'checked': '1'}),
            ],
            selected_idx=1,
            radio=True,
        )
        w.showOptions()
        rows = items(w)
        self.assertEqual([i.getProperty('selected') for i in rows], ['', '1', '', ''])
        self.assertEqual([i.getProperty('radio') for i in rows], ['1', '1', '', ''])
        self.assertEqual(rows[2].getProperty('current'), '1')
        self.assertEqual(rows[3].getProperty('toggle'), '1')
        self.assertEqual(rows[3].getProperty('checked'), '1')

    def test_palette_is_neutral_for_playback_and_dynamic_for_non_playback(self):
        kodigui.setActivePanelColors(('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C'))
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        with mock.patch.object(util, 'addonSettings', fake_dyn):
            osd, _ = picker([('a', 'A')], non_playback=False)
            osd.applyMenuPalette()
            self.assertEqual(osd.getProperty('menu.surface'), menu_colors.NEUTRAL_PALETTE['menu.surface'])

            browse, _ = picker([('a', 'A')], non_playback=True)
            browse.applyMenuPalette()
            self.assertNotEqual(browse.getProperty('menu.surface'), menu_colors.NEUTRAL_PALETTE['menu.surface'])
            self.assertTrue(browse.getProperty('menu.surface').startswith('E6'))

    def test_left_closes_and_right_opens_more_row(self):
        w, _ = picker([('a', 'Sub', False, {'more': '1'})], non_playback=True)
        item = kodigui.ManagedListItem('Sub', data_source='a')
        item.setProperty('more', '1')
        w.optionsList.getSelectedItem.return_value = item
        w.optionsList.getSelectedPosition.return_value = 0
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_RIGHT)
        self.assertEqual(w.choice, 'a')
        w.doClose.assert_called_once()

        w2, _ = picker([('a', 'A')], non_playback=True)
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w2.onAction(xbmcgui.ACTION_MOVE_LEFT)
        w2.doClose.assert_called_once()

    def test_a_held_dim_lasts_until_the_next_window(self):
        w, _ = picker([('a', 'A')], hold_dim=True)
        w.optionsList.getSelectedItem.return_value = SimpleNamespace()
        w.optionsList.getSelectedPosition.return_value = 0
        w.setChoice()
        self.assertEqual(util.getGlobalProperty('dialog_dim'), '1')
        nxt = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        nxt.started = False
        nxt.onFirstInit = mock.Mock()
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=10123, create=True):
            nxt._onInit()
        self.assertEqual(util.getGlobalProperty('dialog_dim'), '')

    def test_show_options_dialog_passes_the_looks_and_wide_class(self):
        with mock.patch.object(dialog.SelectDialog, 'open', return_value=SimpleNamespace(choice=None)) as opened:
            dialog.showOptionsDialog(
                'H', [('a', 'A')], menu=True, nested=True, beside_sidebar=True, hold_dim=True,
                anchor=(100, 200), radio=True, neutral=True,
            )
        for key in ('menu', 'nested', 'beside_sidebar', 'hold_dim', 'radio', 'neutral'):
            self.assertIs(opened.call_args.kwargs[key], True)
        self.assertEqual(opened.call_args.kwargs['anchor'], (100, 200))

        with mock.patch.object(dialog.WideSelectDialog, 'open', return_value=SimpleNamespace(choice=None)) as wide_open:
            dialog.showOptionsDialog('Audio', [('a', 'A')], wide=True)
        wide_open.assert_called_once()

        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False), \
                mock.patch.object(dialog.SelectDialog, 'open', return_value=SimpleNamespace(choice=None)) as legacy_open:
            dialog.showOptionsDialog('Audio', [('a', 'A')], wide=True)
        legacy_open.assert_called_once()

    def test_modern2027_menu_templates_drop_dim_and_use_menu_chrome(self):
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-menu-chrome-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        for name in ('settings_select_dialog', 'wide_select_dialog', 'user_menu', 'video_settings_dialog'):
            path = os.path.join(engine.target_dir, f'script-plex-{name}.xml')
            with open(path, 'r', encoding='utf-8') as fp:
                xml = fp.read()
            self.assertNotIn('4D000000', xml, name)
            self.assertIn('script.plex/menu/panel-fill-15.png', xml, name)
            self.assertIn('script.plex/menu/panel-border-15.png', xml, name)
            self.assertIn('script.plex/menu/toggle-track.png', xml, name)
            self.assertIn('script.plex/menu/radio-ring.png', xml, name)
            self.assertIn('$INFO[Window.Property(menu.surface)]', xml, name)

    def test_in_place_toggle_keeps_focus_on_toggled_row_while_preserving_radio_selection(self):
        options = [
            ('track_0', 'Off'),
            ('track_1', 'English'),
            ('auto_sync', 'Auto-Sync', False, {'toggle': '1', 'checked': ''}),
        ]
        toggled = [False]

        def on_choice(key):
            if key == 'auto_sync':
                toggled[0] = not toggled[0]
                return (
                    [
                        ('track_0', 'Off'),
                        ('track_1', 'English'),
                        ('auto_sync', 'Auto-Sync', False, {'toggle': '1', 'checked': '1' if toggled[0] else ''}),
                    ],
                    1,
                )
            return None

        w, _ = picker(options, selected_idx=1, radio=True, on_choice=on_choice)
        toggle_item = kodigui.ManagedListItem('Auto-Sync')
        toggle_item.setProperty('toggle', '1')
        w.optionsList.getSelectedItem.return_value = toggle_item
        w.optionsList.getSelectedPosition.return_value = 2
        w.setChoice()
        self.assertEqual(w.selectedIdx, 1)
        self.assertEqual(w.lastSelectedItem, 2)
        w.optionsList.setSelectedItemByPos.assert_called_with(2)
