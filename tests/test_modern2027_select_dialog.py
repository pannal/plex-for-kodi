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
            self.assertTrue(browse.getProperty('menu.surface').startswith('F5'))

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
        nxt.getControl = mock.Mock(side_effect=RuntimeError('Non-Existent Control'))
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
            self.assertIn('$INFO[Window(10000).Property(script.plex.menu.surface)]', xml, name)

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

    def test_on_first_init_positions_frame_before_initialized_and_focus(self):
        events = []
        w = dialog.SelectDialog(
            'script-plex-settings_select_dialog.xml', '', 'Main', '1080i',
            heading='Choose', options=[('a', 'Alpha'), ('b', 'Beta')],
            non_playback=True, selected_idx=1, anchor=(175, 660, 'top-left'),
        )
        props = {}

        def record_prop(key, value):
            props[key] = value
            if key == 'initialized':
                events.append(('initialized', value))

        w.setProperty = record_prop
        w.getProperty = lambda key: props.get(key, '')
        w.setFocusId = lambda cid: events.append(('focus', cid))

        native = mock.Mock()
        native.size.return_value = 0
        controls = {100: native, 200: mock.Mock(), 201: mock.Mock(), 202: mock.Mock(), 203: mock.Mock()}
        controls[200].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        w.getControl = lambda cid: controls[cid]

        with mock.patch.object(util, 'CRON', mock.Mock()):
            w.onFirstInit()

        event_names = [e[0] for e in events]
        self.assertIn('position', event_names)
        self.assertIn('initialized', event_names)
        self.assertIn('focus', event_names)
        self.assertLess(event_names.index('position'), event_names.index('initialized'))
        self.assertLess(event_names.index('initialized'), event_names.index('focus'))
        self.assertEqual(props.get('initialized'), '1')
        self.assertEqual(events[event_names.index('focus')], ('focus', dialog.SelectDialog.OPTIONS_LIST_ID))

    def test_settings_picker_on_first_init_positions_frame_before_initialized_and_focus(self):
        from lib.windows import settings

        events = []
        w = settings.SettingsPickerDialog(
            'script-plex-settings_picker.xml', '', 'Main', '1080i',
            heading='Main', options=[('a', 'Alpha', False, {'description': 'Help text'})],
            non_playback=True, beside_sidebar=True,
        )
        props = {}

        def record_prop(key, value):
            props[key] = value
            if key == 'initialized':
                events.append(('initialized', value))

        w.setProperty = record_prop
        w.getProperty = lambda key: props.get(key, '')
        w.setFocusId = lambda cid: events.append(('focus', cid))

        native = mock.Mock()
        native.size.return_value = 0
        controls = {
            cid: mock.Mock()
            for cid in (100, 200, 201, 202, 203, 300, 301, 302, 303, 304, 310)
        }
        controls[100] = native
        controls[200].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        w.getControl = lambda cid: controls[cid]

        with mock.patch.object(util, 'CRON', mock.Mock()):
            try:
                w.onFirstInit()
            finally:
                if w in settings.SettingsPickerDialog._open:
                    settings.SettingsPickerDialog._open.remove(w)

        event_names = [e[0] for e in events]
        self.assertIn('position', event_names)
        self.assertIn('initialized', event_names)
        self.assertIn('focus', event_names)
        self.assertLess(event_names.index('position'), event_names.index('initialized'))
        self.assertLess(event_names.index('initialized'), event_names.index('focus'))
        self.assertEqual(props.get('initialized'), '1')

    def test_select_dialog_side_detail_card_tracks_focused_file_row_and_flips_sides(self):
        options = [
            ('auto', ('Automatic', '4K \u00b7 Chosen by Resolution'), False, {'radio': '1'}),
            (
                0,
                ('4K \u00b7 Movies 4K', 'HDR10 \u00b7 TrueHD Atmos 7.1 \u00b7 English'),
                True,
                {
                    'radio': '1',
                    'divider': '1',
                    'detail.title': '4K \u00b7 Movies 4K',
                    'detail.tech': '48.5 Mbps \u00b7 24.3 GB \u00b7 hevc \u00b7 2h0m',
                    'detail.file': 'Movie.2160p.Remux.mkv',
                },
            ),
            ('details', 'File details', False, {'divider': '1', 'toggle': '1', 'checked': '1'}),
        ]
        # Left-anchored menu: side detail card appears to the RIGHT of the menu panel
        w, controls = picker(options, selected_idx=1, non_playback=True, anchor=(250, 600, 'top-left'))
        for cid in (320, 321, 322, 323, 324):
            controls[cid] = mock.Mock()
        w.showOptions()
        self.assertEqual(w.getProperty('detail.title'), '4K \u00b7 Movies 4K')
        self.assertEqual(w.getProperty('detail.file'), 'Movie.2160p.Remux.mkv')
        card_x, _ = controls[320].setPosition.call_args[0]
        self.assertGreater(card_x, 250 + dialog.SelectDialog.PANEL_WIDTH)

        # Moving down onto 'File details' toggle hides the side card
        w.optionsList.size.return_value = len(options)
        w.optionsList.bottomHasFocus.return_value = False
        w.optionsList.control.getSelectedPosition.return_value = 2
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_DOWN)
        self.assertEqual(w.getProperty('detail.title'), '')

        # Right-anchored menu (default right edge): side detail card flips to the LEFT
        w_right, controls_r = picker(options, selected_idx=1, non_playback=True)
        for cid in (320, 321, 322, 323, 324):
            controls_r[cid] = mock.Mock()
        w_right.showOptions()
        left_x, _ = controls_r[320].setPosition.call_args[0]
        self.assertLess(left_x + dialog.SelectDialog.DETAIL_WIDTH, dialog.SelectDialog.FRAME_X - dialog.SelectDialog.PAD_X)

    def test_in_place_submenu_navigation_via_right_left_and_back(self):
        level1 = [(('edition', 'ext'), ('Extended', '2h30m \u00b7 4K'), True, {'more': '1'})]
        level2 = [(0, ('4K \u00b7 Movies 4K', 'HDR10'), True, {'radio': '1'})]
        state = {'level': 1}

        def on_choice(key):
            if key == ('edition', 'ext'):
                state['level'] = 2
                return (level2, 0, 'Extended')
            return None

        def on_back():
            if state['level'] == 2:
                state['level'] = 1
                return (level1, 0, 'Editions')
            return None

        w, _ = picker(level1, heading='Editions', non_playback=True, on_choice=on_choice)
        w.onBack = on_back
        ed_item = kodigui.ManagedListItem('Extended', data_source=('edition', 'ext'))
        ed_item.setProperty('more', '1')
        w.optionsList.getSelectedItem.return_value = ed_item
        w.optionsList.getSelectedPosition.return_value = 0

        # Right enters Level 2 in place (updates heading, does not close)
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_RIGHT)
        self.assertEqual(w.heading, 'Extended')
        self.assertEqual(w.getProperty('heading'), 'Extended')
        w.doClose.assert_not_called()

        # Left returns to Level 1 in place (does not close)
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_LEFT)
        self.assertEqual(w.heading, 'Editions')
        w.doClose.assert_not_called()

        # Enter Level 2 again, then Back returns to Level 1 in place
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_RIGHT)
            w.onAction(xbmcgui.ACTION_NAV_BACK)
        self.assertEqual(w.heading, 'Editions')
        w.doClose.assert_not_called()

        # Left at Level 1 closes the dialog
        with mock.patch.object(kodigui.BaseDialog, 'onAction'):
            w.onAction(xbmcgui.ACTION_MOVE_LEFT)
        w.doClose.assert_called_once()

    def test_select_dialog_template_includes_initialized_gated_detail_card(self):
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-select-detail-'))
        engine.apply('modern-2027', lambda at, steps, message: None)
        path = os.path.join(engine.target_dir, 'script-plex-settings_select_dialog.xml')
        with open(path, 'r', encoding='utf-8') as fp:
            xml = fp.read()
        self.assertIn('id="320"', xml)
        self.assertIn('!String.IsEmpty(Window.Property(initialized)) + !String.IsEmpty(Window.Property(detail.title))', xml)
        self.assertIn('$INFO[Window.Property(detail.title)]', xml)
        self.assertIn('$INFO[Window.Property(detail.tech)]', xml)
        self.assertIn('$INFO[Window.Property(detail.file)]', xml)

    def test_scrolling_picker_positions_detail_card_after_selecting_row_beyond_page_one(self):
        def make_options(prefix):
            rows = []
            for i in range(20):
                rows.append(
                    (
                        i,
                        (f'{prefix} {i}', 'HDR10'),
                        i == 15,
                        {
                            'radio': '1',
                            'detail.title': f'{prefix} Detail {i}',
                            'detail.tech': '40 Mbps',
                            'detail.file': f'{prefix}.{i}.mkv',
                        },
                    )
                )
            return rows

        # 1) onFirstInit() with selected_idx=15: Container(100).Position only becomes '7' after selectItem(15)
        state = {'vis': '0'}
        w = dialog.SelectDialog(
            'script-plex-settings_select_dialog.xml', '', 'Main', '1080i',
            heading='Versions', options=make_options('Init'),
            non_playback=True, selected_idx=15, anchor=(250, 120, 'top-left'),
        )
        props = {}
        w.setProperty = lambda key, value: props.__setitem__(key, value)
        w.getProperty = lambda key: props.get(key, '')
        w.setFocusId = mock.Mock()

        native = mock.Mock()
        native.size.return_value = 0

        def on_select_init(idx):
            state['vis'] = '7' if idx == 15 else '0'

        native.selectItem.side_effect = on_select_init
        controls = {cid: mock.Mock() for cid in (200, 201, 202, 203, 320, 321, 322, 323, 324)}
        controls[100] = native
        w.getControl = lambda cid: controls[cid]

        def info_label(expr):
            if expr == f'Container({dialog.SelectDialog.OPTIONS_LIST_ID}).Position':
                return state['vis']
            return ''

        with (
            mock.patch.object(util, 'CRON', mock.Mock()),
            mock.patch.object(dialog.xbmc, 'getInfoLabel', side_effect=info_label),
        ):
            w.onFirstInit()

        expected_y = w._listTop + 7 * dialog.SelectDialog.ROW_HEIGHT
        _, init_y = controls[320].setPosition.call_args[0]
        self.assertEqual(init_y, expected_y)
        self.assertEqual(w.getProperty('detail.title'), 'Init Detail 15')

        # 2) on_choice refresh returning 20 options with selected_idx=15
        refreshed_options = make_options('Next')
        state['vis'] = '0'
        w2, controls2 = picker(
            [('ed', 'Extended', True, {'more': '1'})],
            non_playback=True,
            anchor=(250, 120, 'top-left'),
            on_choice=lambda key: (refreshed_options, 15, 'Extended'),
        )
        for cid in (320, 321, 322, 323, 324):
            controls2[cid] = mock.Mock()
        w2.optionsList.reset.side_effect = lambda: state.__setitem__('vis', '0')
        w2.optionsList.selectItem.side_effect = lambda idx: state.__setitem__('vis', '7' if idx == 15 else '0')
        w2.optionsList.getSelectedItem.return_value = kodigui.ManagedListItem('Extended', data_source='ed')
        w2.optionsList.getSelectedPosition.return_value = 0

        with mock.patch.object(dialog.xbmc, 'getInfoLabel', side_effect=info_label):
            w2.setChoice()

        expected_y2 = w2._listTop + 7 * dialog.SelectDialog.ROW_HEIGHT
        _, refresh_y = controls2[320].setPosition.call_args[0]
        self.assertEqual(refresh_y, expected_y2)
        self.assertEqual(w2.getProperty('detail.title'), 'Next Detail 15')

    def test_detail_card_scales_height_for_taller_fallback_skin_fonts(self):
        long_name = (
            'Eragon (2006) [imdbid-tt0449010] - '
            '{UNRATED} [MA][WEBDL-1080p][EAC3 5.1][x264 8bit]-IndianaJones.mkv'
        )
        opts = [
            (
                0,
                ('1080p', 'SDR · EAC3 5.1'),
                True,
                {
                    'radio': '1',
                    'detail.title': '1080p',
                    'detail.tech': '8.179 Mbps · 7.4 GB · h264 · 2h0m',
                    'detail.file': long_name,
                },
            ),
        ]
        w, controls = picker(opts, non_playback=True, anchor=(250, 560, 'top-left'))
        for cid in (320, 321, 322, 323, 324):
            controls[cid] = mock.Mock()

        with mock.patch.object(dialog.skin_fonts, 'line_height', return_value=30.0) as lh_mock:
            w.showOptions()

        lh_mock.assert_called_with('font8', dialog.SelectDialog.DETAIL_LINE_HEIGHT)
        file_h = controls[323].setHeight.call_args[0][0]
        backdrop_h = controls[321].setHeight.call_args[0][0]
        # 3 wrapped lines at 30px + 8px padding = 98px minimum so line 2/3 never clip
        self.assertGreaterEqual(file_h, 98)
        self.assertGreaterEqual(backdrop_h, 72 + file_h + 18)
