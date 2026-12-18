"""
The popup menu (lib/windows/dropdown.py, DropdownDialog and showDropdown()): its options listed with separators,
headings and the first and last rows marked; the option asked for picked; kept on screen when opened too low, and
scrolling past 14 rows. Choosing an option closes it with that choice - or opens the option's own menu beside it, or
hands it to the caller, who can close it, reopen it or rebuild it in place. Up on the first row wraps to the last and
Down on the last to the first, but a held key stops at the end. Rows above the first separator can be picked up and
moved: Up and Down carry the row (wrapping within those rows), Select drops it and Back puts it back. A menu over
playback closes when playback ends. Kodi's list is a stand-in.
"""

from types import SimpleNamespace
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from plexnet import signalsmixin  # noqa: E402

from lib import menu_colors, player, util  # noqa: E402
from lib.windows import dialog, dropdown, kodigui  # noqa: E402

from .base import KodiTestCase, Key  # noqa: E402
from .home_fixture import NativeList  # noqa: E402

LIST = dropdown.DropdownDialog.OPTIONS_LIST_ID
ROW = dropdown.DropdownDialog.optionHeight


class OptionsList(NativeList):
    def setHeight(self, height):
        self.height = height


UP, DOWN, RIGHT = Key(xbmcgui.ACTION_MOVE_UP), Key(xbmcgui.ACTION_MOVE_DOWN), Key(xbmcgui.ACTION_MOVE_RIGHT)
SELECT, BACK = Key(xbmcgui.ACTION_SELECT_ITEM), Key(xbmcgui.ACTION_NAV_BACK)


def option(key, **extra):
    return dict({'key': key, 'display': key.title()}, **extra)


SORTS = [option('title'), option('year'), option('added')]


class DropdownTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.closed, self.passed_on, self.clock = [], [], [1000.0]
        for target, name, value in (
            (kodigui.BaseDialog, 'doClose', lambda dlg, **kw: self.closed.append(dlg)),
            (kodigui.BaseDialog, 'onAction', lambda dlg, action: self.passed_on.append(action.getId())),
            (dropdown.time, 'time', lambda: self.clock[0]),
            (kodigui.BaseDialog, 'windowId', 13001),  # Kodi gives a dialog its id when it opens
        ):
            patcher = mock.patch.object(target, name, value, create=True)
            patcher.start()
            self.addCleanup(patcher.stop)

    def menu(self, options=SORTS, cls=dropdown.DropdownDialog, pos=(810, 400), **kwargs):
        dlg = cls('script-plex-dropdown.xml', '', 'Main', '1080i', options=options, pos=pos, **kwargs)
        self.native = OptionsList(dlg.OPTIONS_LIST_ID)
        self.frame = {control_id: mock.Mock() for control_id in (100, 110, 111)}
        dlg.getControl = lambda control_id: self.native if control_id == dlg.OPTIONS_LIST_ID else self.frame[control_id]
        dlg.focused = LIST
        dlg.getFocusId = lambda: dlg.focused
        dlg.setFocusId = lambda control_id: setattr(dlg, 'focused', control_id)
        dlg.onFirstInit()
        self.dlg = dlg
        return dlg

    def labels(self):
        return [item.label for item in self.dlg.optionsList]

    def click(self, position):
        self.native.selected = position
        self.dlg.onClick(LIST)

    def press(self, *keys, gap=1.0):
        for key in keys:
            self.clock[0] += gap
            self.dlg.onAction(key)


class ShowTest(DropdownTestCase):
    def test_the_options_with_separators_and_headings(self):
        self.menu([option('show', heading=True), option('title'), None, option('reset', properties={'tone': 'red'})])

        items = list(self.dlg.optionsList)
        self.assertEqual(self.labels(), ['Show', 'Title', 'Reset'])
        self.assertEqual([i.getProperty('separator') for i in items], ['', '1', ''])
        self.assertEqual([i.getProperty('first') + i.getProperty('last') for i in items], ['1', '', '1'])
        self.assertEqual((items[0].getProperty('heading'), items[2].getProperty('tone')), ('1', 'red'))
        self.assertEqual(self.dlg.focused, LIST)

    def test_a_single_option(self):
        self.menu([option('title')])

        self.assertEqual(self.dlg.optionsList[0].getProperty('only'), '1')

    def test_the_option_asked_for_is_picked(self):
        self.menu(select_index=2)
        self.assertEqual(self.native.selected, 2)

        self.menu(select_item=dict(option('year'), indicator='image://tick.png'))
        self.assertEqual(self.native.selected, 1)

    def test_an_option_not_there_leaves_the_first_picked(self):
        self.menu(select_item=option('rating'))

        self.assertEqual(self.native.selected, 0)

    def test_placed_where_asked_kept_on_screen(self):
        self.menu(pos=(1900, 400))
        self.frame[100].setPosition.assert_called_once_with(1920 - 360 + 20, 400)

        self.menu(pos=(810, 1040))
        x, y = self.frame[100].setPosition.call_args[0]
        self.assertLessEqual(y + 3 * ROW + util.vscalei(86), 1080)
        self.assertGreater(y, 1040 - 3 * ROW - util.vscalei(86) - ROW)

    def test_opened_upwards_from_a_bottom_edge(self):
        self.menu(pos=(810, 900), pos_is_bottom=True)

        self.assertEqual(self.frame[100].setPosition.call_args[0], (810, 900 - 3 * ROW - 80))

    def test_a_long_menu_scrolls(self):
        for count, scrolls in ((14, ''), (15, '1')):
            with self.subTest(count=count):
                self.menu([option('row {0}'.format(n)) for n in range(count)])

                self.assertEqual(self.dlg.getProperty('scroll'), scrolls)
                self.assertEqual(self.native.height, min(count, 14) * ROW)


class ChoiceTest(DropdownTestCase):
    def test_choosing_closes_with_the_choice(self):
        self.menu()

        self.click(1)

        self.assertEqual((self.dlg.choice['key'], self.closed), ('year', [self.dlg]))
        self.assertIsNone(self.dlg.optionsList)

    def test_an_option_that_does_nothing(self):
        self.menu([option('title'), option('note', ignore=True)])

        self.click(1)

        self.assertEqual((self.dlg.choice, self.closed), (None, []))

    def test_kept_open_until_back(self):
        self.menu(close_only_with_back=True)

        self.click(2)

        self.assertEqual((self.dlg.choice['key'], self.closed), ('added', []))

    def test_clicking_outside_closes_without_a_choice(self):
        self.menu()

        self.dlg.onClick(self.dlg.SCROLLBAR_ID)

        self.assertEqual((self.dlg.choice, self.closed), (None, [self.dlg]))

    def test_a_held_select_on_the_scrollbar_chooses(self):
        self.menu()
        self.native.selected, self.dlg.focused = 2, self.dlg.SCROLLBAR_ID

        self.press(SELECT)

        self.assertEqual(self.dlg.choice['key'], 'added')

    def test_the_closing_callback_gets_the_choice(self):
        got = []
        self.menu(onclose_callback=got.append)
        self.click(0)

        self.dlg.onClosed()

        self.assertEqual([choice['key'] for choice in got], ['title'])


class CallerTest(DropdownTestCase):
    def test_the_caller_closes_reopens_or_rebuilds_it(self):
        answers = iter(['close', 'close_and_reopen', ('rebuild', [option('a'), option('b')], 1)])
        seen = []

        def callback(options_list, mli):
            seen.append(mli.dataSource['key'])
            return next(answers)

        self.menu(options_callback=callback, close_only_with_back=True)
        self.click(0)
        self.assertEqual((self.dlg.choice['key'], len(self.closed)), ('title', 1))

        self.menu(options_callback=callback, close_only_with_back=True)
        self.click(1)
        self.assertEqual((self.dlg.choice, len(self.closed)), ({'reopen': True}, 2))

        self.menu(options_callback=callback, close_only_with_back=True)
        self.click(2)
        self.assertEqual((self.labels(), self.native.selected, len(self.closed)), (['A', 'B'], 1, 2))
        self.assertEqual(seen, ['title', 'year', 'added'])


class SubmenuTest(DropdownTestCase):
    def setUp(self):
        super().setUp()
        self.subs = {'year': [option('newest'), option('oldest')]}
        patcher = mock.patch.object(dropdown, 'showDropdown', return_value=option('oldest'))
        self.shown = patcher.start()
        self.addCleanup(patcher.stop)

    def submenus(self, **kwargs):
        return self.menu(suboption_callback=lambda data: self.subs.get(data['key']), **kwargs)

    def test_an_option_with_its_own_menu_opens_it_beside_its_row(self):
        self.submenus()
        ENV.infolabels['Container({0}).Position'.format(LIST)] = '1'

        self.click(1)

        options, (x, y) = self.shown.call_args[0]
        self.assertEqual((options, x, y), (self.subs['year'], 810 + 360 - 40, 400 + ROW))
        self.assertEqual(self.dlg.choice, dict(option('year'), sub=option('oldest')))
        self.assertEqual(self.closed, [self.dlg])

    def test_backing_out_of_it_keeps_the_menu_open(self):
        self.submenus()
        self.shown.return_value = None

        self.click(1)

        self.assertEqual((self.dlg.choice, self.closed, self.dlg.getProperty('scroll')), (None, [], ''))

    def test_an_option_without_one_is_chosen_as_it_is(self):
        self.submenus()

        self.click(0)

        self.shown.assert_not_called()
        self.assertEqual(self.dlg.choice, option('title'))

    def test_right_opens_it(self):
        self.submenus(options=[option('title'), option('year', is_sub_list=True)])
        self.native.selected = 1

        self.press(RIGHT)

        self.assertEqual(self.dlg.choice['sub'], option('oldest'))

    def test_right_goes_to_the_scrollbar_of_a_long_menu(self):
        self.submenus(options=[option('row {0}'.format(n)) for n in range(15)])

        self.press(RIGHT)

        self.assertEqual(self.dlg.focused, self.dlg.SCROLLBAR_ID)


class WrapTest(DropdownTestCase):
    def test_up_on_the_first_row_wraps_to_the_last_and_back(self):
        self.menu()

        self.press(UP)
        self.assertEqual(self.native.selected, 2)
        self.press(DOWN)
        self.assertEqual(self.native.selected, 0)
        self.assertEqual(self.passed_on, [])

    def test_a_held_key_stops_at_the_end(self):
        self.menu()
        self.native.selected = 2  # Kodi moved the list down
        self.press(DOWN)

        self.press(DOWN, DOWN, gap=0.1)
        self.assertEqual(self.native.selected, 2)
        self.press(DOWN, gap=0.5)
        self.assertEqual(self.native.selected, 0)

    def test_not_when_asked_not_to(self):
        self.menu(round_robin=False)

        self.press(UP)

        self.assertEqual((self.native.selected, self.passed_on), (0, [xbmcgui.ACTION_MOVE_UP]))


class MoveTest(DropdownTestCase):
    ROWS = [option('films'), option('shows'), option('music'), None, option('reset')]

    def moving(self, position=1, answer='enter_move_mode'):
        self.calls = []
        self.menu(
            self.ROWS,
            options_callback=lambda options_list, mli: answer,
            move_mode_callback=lambda what, mli, old, new: self.calls.append((what, mli.label, old, new)),
        )
        self.click(position)

    def test_carried_and_dropped(self):
        self.moving()
        self.assertEqual(self.dlg.getProperty('moving'), '1')

        self.press(SELECT)  # the press that picked it up
        self.press(UP, UP, SELECT)

        self.assertEqual(self.labels(), ['Films', 'Music', 'Shows', 'Reset'])
        self.assertEqual(self.calls, [('move', 'Shows', 1, 0), ('move', 'Shows', 0, 2), ('confirm', 'Shows', 1, 2)])
        self.assertEqual((self.dlg.getProperty('moving'), self.dlg.isMoving(), self.closed), ('', False, []))

    def test_back_puts_it_back(self):
        self.moving()

        self.press(DOWN, DOWN, BACK)

        self.assertEqual(self.labels(), ['Films', 'Shows', 'Music', 'Reset'])
        self.assertEqual(self.calls[-1], ('cancel', 'Shows', 1, 1))
        self.assertEqual((self.dlg.isMoving(), self.closed), (False, []))

    def test_other_keys_and_clicks_do_nothing_meanwhile(self):
        self.moving()

        self.press(RIGHT, Key(xbmcgui.ACTION_CONTEXT_MENU))
        self.dlg.onClick(LIST)

        self.assertEqual((self.calls, self.passed_on, self.closed, self.dlg.isMoving()), ([], [], [], True))

    def test_from_a_submenu_the_next_select_drops_it(self):
        self.moving(answer='enter_move_mode_sub')

        self.press(DOWN, SELECT)

        self.assertEqual(self.calls[-1], ('confirm', 'Shows', 1, 2))

    def test_not_the_rows_below_the_separator_nor_a_lone_row(self):
        self.moving(position=3)
        self.assertFalse(self.dlg.isMoving())

        self.ROWS = [option('films'), None, option('reset')]
        self.moving(position=0)
        self.assertFalse(self.dlg.isMoving())


class PlaybackTest(DropdownTestCase):
    def test_a_menu_over_playback_closes_when_it_ends(self):
        session = signalsmixin.SignalsMixin()
        with mock.patch.object(player, 'PLAYER', session):
            self.menu(close_on_playback_ended=True)
            session.trigger('session.ended')
            self.assertEqual(self.closed, [self.dlg])

            self.menu(close_on_playback_ended=True)
            self.dlg.doClose()
            session.trigger('session.ended')

        self.assertEqual(len(self.closed), 2)


class Opened:
    def __init__(self, **kwargs):
        self.kwargs, self.choice = kwargs, option('year')


class ShowDropdownTest(KodiTestCase):
    def test_the_menu_for_the_call_and_its_choice(self):
        opened = {}
        classes = (dropdown.DropdownDialog, dropdown.DropdownHeaderDialog, dropdown.CardListDialog)
        patches = [
            mock.patch.object(cls, 'open', classmethod(lambda cls, **kw: opened.setdefault(cls, Opened(**kw))))
            for cls in classes
        ]
        for patcher in patches:
            patcher.start()
            self.addCleanup(patcher.stop)

        self.assertEqual(dropdown.showDropdown(SORTS), option('year'))
        dropdown.showDropdown(SORTS, header='Sort by')
        dropdown.showDropdown(SORTS, dialog_class=dropdown.CardListDialog, columns=('pin',))

        self.assertEqual(
            [(opened[cls].kwargs['pos'], opened[cls].kwargs.get('header')) for cls in classes],
            [((810, 400), None), ((660, 400), 'Sort by'), ((660, 400), None)],
        )
        self.assertEqual(opened[dropdown.CardListDialog].kwargs['columns'], ('pin',))


class Modern2027DropdownBehaviorTest(DropdownTestCase):
    def _modern_menu(self, options=SORTS, cls=dropdown.DropdownDialog, pos=(105, 198), **kwargs):
        dlg = cls('script-plex-dropdown.xml', '', 'Main', '1080i', options=options, pos=pos, **kwargs)
        self.native = OptionsList(dlg.OPTIONS_LIST_ID)
        self.frame = {control_id: mock.Mock() for control_id in (100, 110, 111, 112)}
        dlg.getControl = lambda control_id: self.native if control_id == dlg.OPTIONS_LIST_ID else self.frame[control_id]
        dlg.focused = LIST
        dlg.getFocusId = lambda: dlg.focused
        dlg.setFocusId = lambda control_id: setattr(dlg, 'focused', control_id)
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.onFirstInit()
        self.dlg = dlg
        return dlg

    def test_applies_dynamic_menu_palette_on_first_init(self):
        kodigui.setActivePanelColors(('FF18214E', 'FF1E2233', 'FF17214E', 'FF261D4C'))
        fake_dyn = SimpleNamespace(dynamicBackgrounds=True, customBackgroundColour='', backgroundColour='ff000000')
        with mock.patch.object(util, 'addonSettings', fake_dyn):
            self._modern_menu()
        for key in menu_colors.KEYS:
            self.assertTrue(self.dlg.getProperty(key), key)
        self.assertTrue(self.dlg.getProperty('menu.surface').startswith('F5'))
        self.assertNotEqual(self.dlg.getProperty('menu.surface'), menu_colors.NEUTRAL_PALETTE['menu.surface'])

    def test_clamps_position_and_resizes_panel_and_border(self):
        self._modern_menu(pos=(1850, 1000))
        ol_height = 3 * ROW
        panel_h = ol_height + util.vscalei(20)
        self.frame[111].setHeight.assert_called_once_with(panel_h)
        self.frame[112].setHeight.assert_called_once_with(panel_h)
        x, y = self.frame[100].setPosition.call_args[0]
        # Panel sits at (x - 12, y - 10) with size (324, panel_h); must stay inside 1080i viewport with 24px margin
        self.assertLessEqual(x - 12 + 324, 1920 - 24)
        self.assertLessEqual(y - 10 + panel_h, 1080 - 24)
        self.assertGreaterEqual(x - 12, 24)
        self.assertGreaterEqual(y - 10, 24)

        self._modern_menu(pos=(5, 5))
        x2, y2 = self.frame[100].setPosition.call_args[0]
        self.assertEqual((x2 - 12, y2 - 10), (24, 24))

    def test_header_dialog_resizes_border_alongside_backdrop(self):
        self._modern_menu(cls=dropdown.DropdownHeaderDialog, pos=(660, 441), header='Shuffle Mode')
        expected_panel_h = 3 * ROW + util.vscalei(86) + 6
        self.frame[111].setHeight.assert_called_once_with(expected_panel_h)
        self.frame[112].setHeight.assert_called_once_with(expected_panel_h)

    def test_forwards_toggle_radio_divider_and_sublist_properties_and_matches_select_item(self):
        opts = [
            option('unwatched', properties={'toggle': '1', 'checked': '1'}),
            option('movies', properties={'radio': '1', 'selected': '1'}),
            dropdown.SEPARATOR,
            option('genre', is_sub_list=True, properties={'divider': '1'}),
        ]
        # select_item from a prior state (different checked/selected properties) still matches
        prev = option('movies', properties={'radio': '1', 'selected': ''})
        self._modern_menu(options=opts, select_item=prev)
        items = list(self.dlg.optionsList)
        self.assertEqual((items[0].getProperty('toggle'), items[0].getProperty('checked')), ('1', '1'))
        self.assertEqual((items[1].getProperty('radio'), items[1].getProperty('selected')), ('1', '1'))
        self.assertEqual(items[1].getProperty('separator'), '1')
        self.assertEqual(items[2].getProperty('has.submenu'), '1')
        self.assertEqual(items[2].getProperty('divider'), '1')
        self.assertEqual(self.native.selected, 1)

    def test_show_detail_menu_forwards_anchor_and_row_properties(self):
        opts = [
            {'key': 'audio', 'display': 'Audio', 'properties': {'more': '1'}},
            dropdown.SEPARATOR,
            {'key': 'dl', 'display': 'Download subtitles'},
        ]
        with mock.patch.object(dialog, 'showOptionsDialog', return_value=opts[0]) as shown:
            result = dropdown.showDetailMenu(opts, heading='Media', anchor=(120, 240), dialog_props={'p': '1'})
        self.assertEqual(result, opts[0])
        self.assertEqual(shown.call_args.kwargs['anchor'], (120, 240))
        self.assertEqual(shown.call_args.kwargs['dialog_props'], {'p': '1'})
        self.assertIs(shown.call_args.kwargs['non_playback'], True)
        rows = shown.call_args[0][1]
        self.assertEqual(rows[0][3], {'more': '1'})
        self.assertEqual(rows[1][3], {'divider': '1'})

    def test_dropdown_on_first_init_positions_before_initialized_show_and_focus(self):
        events = []
        dlg = dropdown.DropdownDialog(
            'script-plex-dropdown.xml', '', 'Main', '1080i', options=SORTS, pos=(105, 198)
        )
        native = OptionsList(dlg.OPTIONS_LIST_ID)
        frame = {cid: mock.Mock() for cid in (100, 110, 111, 112)}
        frame[100].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        dlg.getControl = lambda cid: native if cid == dlg.OPTIONS_LIST_ID else frame[cid]

        orig_set_prop = dlg.setProperty

        def record_prop(key, value):
            orig_set_prop(key, value)
            if key in ('initialized', 'show'):
                events.append((key, value))

        dlg.setProperty = record_prop
        dlg.setFocusId = lambda cid: events.append(('focus', cid))

        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.onFirstInit()

        names = [e[0] for e in events]
        self.assertIn('position', names)
        self.assertIn('initialized', names)
        self.assertIn('show', names)
        self.assertIn('focus', names)
        self.assertLess(names.index('position'), names.index('initialized'))
        self.assertLess(names.index('position'), names.index('show'))
        self.assertLess(names.index('initialized'), names.index('focus'))
        self.assertLess(names.index('show'), names.index('focus'))
        self.assertEqual(dlg.getProperty('initialized'), '1')
        self.assertEqual(dlg.getProperty('show'), '1')

    def test_card_list_on_first_init_sizes_and_positions_before_initialized_show_and_focus(self):
        events = []
        dlg = dropdown.CardListDialog(
            'script-plex-card_list.xml', '', 'Main', '1080i',
            options=SORTS, pos=(337, 169), header='Libraries',
        )
        native = OptionsList(dlg.OPTIONS_LIST_ID)
        frame = {cid: mock.Mock() for cid in (100, 110, 111, 112)}
        frame[110].setHeight.side_effect = lambda h: events.append(('size110', h))
        frame[111].setHeight.side_effect = lambda h: events.append(('size111', h))
        frame[112].setHeight.side_effect = lambda h: events.append(('size112', h))
        frame[100].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        dlg.getControl = lambda cid: native if cid == dlg.OPTIONS_LIST_ID else frame[cid]

        orig_set_prop = dlg.setProperty

        def record_prop(key, value):
            orig_set_prop(key, value)
            if key in ('initialized', 'show'):
                events.append((key, value))

        dlg.setProperty = record_prop
        dlg.setFocusId = lambda cid: events.append(('focus', cid))

        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.onFirstInit()

        expected_h = util.vscalei(dropdown.CardListDialog.FRAME_HEIGHT)
        frame[111].setHeight.assert_called_once_with(expected_h)
        frame[112].setHeight.assert_called_once_with(expected_h)
        frame[110].setHeight.assert_called_once_with(expected_h + util.vscalei(80))

        names = [e[0] for e in events]
        init_idx = names.index('initialized')
        show_idx = names.index('show')
        focus_idx = names.index('focus')
        for pre in ('size110', 'size111', 'size112', 'position'):
            self.assertIn(pre, names)
            self.assertLess(names.index(pre), init_idx)
            self.assertLess(names.index(pre), show_idx)
        self.assertLess(init_idx, focus_idx)
        self.assertLess(show_idx, focus_idx)
        self.assertEqual(dlg.getProperty('initialized'), '1')
        self.assertEqual(dlg.getProperty('show'), '1')

    def test_dropdown_select_item_waits_only_after_initialized_show_and_focus(self):
        # Selecting a non-first row with select_item polls getSelectedPos(); it must run after
        # group 100 is initialized, shown, and focused so hidden/unfocused lists cannot deadlock.
        events = []
        dlg = dropdown.DropdownDialog(
            'script-plex-dropdown.xml', '', 'Main', '1080i',
            options=SORTS, pos=(105, 198), select_item=SORTS[1],
        )
        native = OptionsList(dlg.OPTIONS_LIST_ID)
        orig_select = native.selectItem
        focused = {'list': False}

        def gated_select(pos):
            self.assertEqual(dlg.getProperty('initialized'), '1')
            self.assertEqual(dlg.getProperty('show'), '1')
            self.assertTrue(focused['list'])
            events.append(('select', pos))
            orig_select(pos)

        native.selectItem = gated_select
        frame = {cid: mock.Mock() for cid in (100, 110, 111, 112)}
        frame[100].setPosition.side_effect = lambda x, y: events.append(('position', x, y))
        dlg.getControl = lambda cid: native if cid == dlg.OPTIONS_LIST_ID else frame[cid]

        orig_set_prop = dlg.setProperty

        def record_prop(key, value):
            orig_set_prop(key, value)
            if key in ('initialized', 'show'):
                events.append((key, value))

        def record_focus(cid):
            if cid == dlg.OPTIONS_LIST_ID:
                focused['list'] = True
            events.append(('focus', cid))

        dlg.setProperty = record_prop
        dlg.setFocusId = record_focus

        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            dlg.onFirstInit()

        names = [e[0] for e in events]
        self.assertLess(names.index('position'), names.index('initialized'))
        self.assertLess(names.index('initialized'), names.index('focus'))
        self.assertLess(names.index('show'), names.index('focus'))
        self.assertLess(names.index('focus'), names.index('select'))
        self.assertEqual(dlg.lastSelectedItem, 1)
