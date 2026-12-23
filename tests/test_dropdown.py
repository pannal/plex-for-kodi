# coding=utf-8
"""
lib/windows/dropdown.py - the popup menu's action handling.

Kodi turns an Enter held for 500ms into ACTION_CONTEXT_MENU. Since a dropdown is
usually opened *by* long-pressing Enter, the next press often arrives the same way,
and the dialog used to ignore it: the menu sat there unresponsive to the very key
that had opened it, which reads as a frozen addon (see the 2026-07-25 report).

Importing lib/windows/ starts lib.player's monitor thread, which spins until Kodi
says abort; setting abort_requested first lets it exit immediately.
"""

from __future__ import absolute_import

import os
import xml.etree.ElementTree as ET
from unittest import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib.windows import dropdown, kodigui  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402
from .test_dropdown_menu import DropdownTestCase, option  # noqa: E402


class FakeAction(object):
    """xbmcgui.Action compares equal to its id, which is how the addon tests actions."""

    def __init__(self, action_id):
        self.action_id = action_id

    def __eq__(self, other):
        return self.action_id == other

    def getId(self):
        return self.action_id


def dialog(moving=False, focus_id=0):
    """A DropdownDialog without a Kodi window behind it."""
    dlg = dropdown.DropdownDialog.__new__(dropdown.DropdownDialog)
    dlg.choice = None
    dlg.movingItem = "an item" if moving else None
    dlg.roundRobin = True
    dlg.suboptionCallback = None
    dlg.optionsList = None
    dlg.lastSelectedItem = None
    dlg._lastMoveTime = 0
    dlg.closed = []
    dlg.doClose = lambda **kw: dlg.closed.append(True)
    dlg.getFocusId = lambda: focus_id
    return dlg


class DropdownContextMenuTest(KodiTestCase):
    def test_a_held_enter_dismisses_the_menu(self):
        dlg = dialog()
        dlg.onAction(FakeAction(xbmcgui.ACTION_CONTEXT_MENU))

        self.assertEqual([True], dlg.closed)

    def test_dismissing_yields_no_choice(self):
        # showDropdown() returns the dialog's choice, so None means "cancelled"
        dlg = dialog()
        dlg.onAction(FakeAction(xbmcgui.ACTION_CONTEXT_MENU))

        self.assertIsNone(dlg.choice)

    def test_move_mode_still_ignores_it(self):
        # while moving an item, only up/down, select and back mean anything
        dlg = dialog(moving=True)
        dlg.onAction(FakeAction(xbmcgui.ACTION_CONTEXT_MENU))

        self.assertEqual([], dlg.closed)

    def test_other_actions_still_reach_the_base_handler(self):
        dlg = dialog()
        seen = []
        original = kodigui.BaseDialog.onAction
        kodigui.BaseDialog.onAction = lambda self, action: seen.append(action.getId())
        try:
            dlg.onAction(FakeAction(xbmcgui.ACTION_NAV_BACK))
        finally:
            kodigui.BaseDialog.onAction = original

        self.assertEqual([xbmcgui.ACTION_NAV_BACK], seen)
        self.assertEqual([], dlg.closed)


class SkipHeadingsTest(KodiTestCase):
    """A heading row (the Libraries picker's server names) is shown but never selected: moving onto
    one carries on to the next row in the same direction, or back at the end of the list."""

    class Row(object):
        def __init__(self, heading=False):
            self.heading = heading

        def getProperty(self, key):
            return '1' if key == 'heading' and self.heading else ''

    class Rows(object):
        def __init__(self, rows):
            self.items = rows
            self.selected = None

        def setSelectedItemByPos(self, pos):
            self.selected = pos

    def dialog(self, *headings):
        win = dropdown.DropdownDialog.__new__(dropdown.DropdownDialog)
        win.optionsList = self.Rows([self.Row(heading=h) for h in headings])
        return win

    def test_down_onto_a_heading_goes_on_to_the_row_below(self):
        win = self.dialog(False, True, False)
        self.assertEqual(2, win._skipHeadings(1, xbmcgui.ACTION_MOVE_DOWN))
        self.assertEqual(2, win.optionsList.selected)

    def test_up_onto_a_heading_goes_on_to_the_row_above(self):
        win = self.dialog(False, True, True, False)
        self.assertEqual(0, win._skipHeadings(2, xbmcgui.ACTION_MOVE_UP))

    def test_a_heading_first_sends_up_back_down(self):
        win = self.dialog(True, False)
        self.assertEqual(1, win._skipHeadings(0, xbmcgui.ACTION_MOVE_UP))

    def test_a_row_is_left_alone(self):
        win = self.dialog(False, True, False)
        self.assertEqual(2, win._skipHeadings(2, xbmcgui.ACTION_MOVE_DOWN))
        self.assertIsNone(win.optionsList.selected)


class LibraryPickerButtonsTest(KodiTestCase):
    """The Libraries picker's two buttons a row: Left/Right choose which one Select acts on, and it
    stays chosen; the row's choice carries it to the callback."""

    def picker(self, moving=False):
        dlg = dropdown.CardListDialog.__new__(dropdown.CardListDialog)
        dlg.movingItem = 'an item' if moving else None
        dlg.columns = dlg.COLUMNS
        dlg.column = dlg.PIN
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        dlg.getFocusId = lambda: dlg.OPTIONS_LIST_ID
        return dlg

    def test_right_chooses_move_and_left_the_pin(self):
        dlg = self.picker()
        dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_RIGHT))
        self.assertEqual(('move', 'move'), (dlg.column, dlg.props['picker.column']))
        dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_LEFT))
        self.assertEqual(('pin', 'pin'), (dlg.column, dlg.props['picker.column']))

    def test_not_while_a_row_is_being_moved(self):
        dlg = self.picker(moving=True)
        dlg._handleMoveAction = lambda action: None
        dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_RIGHT))
        self.assertEqual('pin', dlg.column)

    def test_the_choice_carries_the_button(self):
        dlg = self.picker()
        dlg.column = dlg.MOVE
        row = {'key': 'library'}

        class Item(object):
            dataSource = row

        class Options(object):
            def getSelectedItem(self):
                return Item()

        dlg.optionsList = Options()
        with mock.patch.object(dropdown.DropdownHeaderDialog, 'setChoice', lambda self: None):
            dlg.setChoice()
        self.assertEqual('move', row['column'])


class LibraryPickerColumnsTest(KodiTestCase):
    picker = LibraryPickerButtonsTest.picker

    def test_open_pin_move_left_to_right_stopping_at_the_ends(self):
        dlg = self.picker()
        dlg.column = dlg.OPEN
        seen = []
        for action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_RIGHT,
                       xbmcgui.ACTION_MOVE_RIGHT, xbmcgui.ACTION_MOVE_LEFT):
            dlg.onAction(FakeAction(action))
            seen.append(dlg.column)
        self.assertEqual(['open', 'pin', 'move', 'move', 'pin'], seen)


class ManageHubsColumnsTest(KodiTestCase):
    picker = LibraryPickerButtonsTest.picker

    def test_two_tiles_only(self):
        dlg = self.picker()
        dlg.columns = (dlg.PIN, dlg.MOVE)
        dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_LEFT))
        self.assertEqual('pin', dlg.column)
        dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_RIGHT))
        self.assertEqual('move', dlg.column)


class CardListScrollbarTest(KodiTestCase):
    """Right past the last column reaches the scrollbar, as Right from the other pickers' lists does - the only
    way to it without a mouse - and only while there is one (the list scrolls)."""
    picker = LibraryPickerButtonsTest.picker

    def press_right(self, visible):
        dlg = self.picker()
        dlg.column = dlg.MOVE
        focused = []
        dlg.setFocusId = focused.append
        with mock.patch.object(dropdown.xbmc, 'getCondVisibility', lambda cond: visible):
            dlg.onAction(FakeAction(xbmcgui.ACTION_MOVE_RIGHT))
        return dlg, focused

    def test_right_on_the_last_column_goes_to_the_scrollbar(self):
        dlg, focused = self.press_right(True)
        self.assertEqual([dlg.SCROLLBARS[dlg.OPTIONS_LIST_ID]], focused)
        self.assertEqual('move', dlg.column)

    def test_not_when_the_list_doesnt_scroll(self):
        dlg, focused = self.press_right(False)
        self.assertEqual([], focused)
        self.assertEqual('move', dlg.column)

    def test_each_list_has_its_own(self):
        self.assertEqual({250: 1152, 251: 1153}, dropdown.CardListDialog.SCROLLBARS)


class Modern2027DropdownTemplateTest(KodiTestCase):
    """Modern (2027) dropdown templates use dynamic menu.* translucent chrome with zero legacy gold."""

    def _render(self, theme):
        engine = make_engine(self.mktemp())
        engine.apply(theme, lambda at, steps, message: None)
        out = {}
        for name in ('dropdown', 'dropdown_header'):
            path = os.path.join(engine.target_dir, f'script-plex-{name}.xml')
            with open(path, encoding='utf-8') as fp:
                out[name] = fp.read()
        return out

    def test_modern2027_dropdown_templates_use_menu_chrome_and_controls(self):
        rendered = self._render('modern-2027')
        for name in ('dropdown', 'dropdown_header'):
            with self.subTest(template=name):
                xml = rendered[name]
                root = ET.fromstring(xml)
                ids = {ctrl.get('id') for ctrl in root.iter('control') if ctrl.get('id')}
                for cid in ('100', '110', '111', '112', '250', '1152'):
                    self.assertIn(cid, ids, name)

                for legacy_color in ('FFE5A00D', 'F3E5A00D', 'D3111111', '99111111', '4D000000'):
                    self.assertNotIn(legacy_color, xml, name)

                for expected in (
                    'script.plex/menu/panel-fill-15.png',
                    'script.plex/menu/panel-border-15.png',
                    'script.plex/menu/row-focus-10.png',
                    'script.plex/menu/row-border-10.png',
                    'script.plex/menu/toggle-track.png',
                    'script.plex/menu/toggle-track-border.png',
                    'script.plex/menu/toggle-knob.png',
                    'script.plex/menu/radio-ring.png',
                    'script.plex/menu/radio-dot.png',
                    'script.plex/indicators/angle-small-right.png',
                    '$INFO[Window(10000).Property(script.plex.menu.surface)]',
                    '$INFO[Window(10000).Property(script.plex.menu.border)]',
                    '$INFO[Window(10000).Property(script.plex.menu.focus)]',
                    '$INFO[Window(10000).Property(script.plex.menu.focus_border)]',
                    '$INFO[Window(10000).Property(script.plex.menu.accent)]',
                    '$INFO[Window(10000).Property(script.plex.menu.accent_focus)]',
                    '$INFO[Window(10000).Property(script.plex.menu.divider)]',
                    '$INFO[Window(10000).Property(script.plex.menu.chevron)]',
                ):
                    self.assertIn(expected, xml, name)

    def test_legacy_theme_keeps_base_dropdown_template_untouched(self):
        rendered = self._render('modern')
        self.assertIn('FFE5A00D', rendered['dropdown'])
        self.assertIn('D3111111', rendered['dropdown'])
        self.assertNotIn('script.plex/menu/panel-fill-15.png', rendered['dropdown'])


class ListHeightTest(DropdownTestCase):
    """The list is as tall as its rows are: Kodi pages one with a row clipped, and shows its scrollbar."""

    def scaled(self, ratio):
        def vscale(h, r=2):
            return round(h * ratio, r) if r > 0 else int(round(h * ratio))

        for target, name, value in (
            (dropdown.util, 'vscale', vscale),
            (dropdown.DropdownDialog, 'optionHeight', vscale(66, 0)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_every_row_fits_when_the_scale_leaves_a_fraction_of_a_pixel(self):
        # 1920x1200: the template's rows are 59.4 high, the rounded optionHeight 59
        self.scaled(0.9)
        for count, scrolls in ((5, ''), (13, ''), (14, ''), (15, '1')):
            with self.subTest(count=count):
                self.menu([option('row {0}'.format(n)) for n in range(count)], cls=dropdown.DropdownHeaderDialog)
                self.assertGreaterEqual(self.native.height, min(count, 14) * 59.4)
                self.assertLess(self.native.height, min(count, 14) * 59.4 + 1)
                self.assertEqual(self.dlg.getProperty('scroll'), scrolls)
