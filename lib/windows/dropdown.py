# coding=utf-8
from __future__ import absolute_import

import math
import time

from kodi_six import xbmc, xbmcgui

from lib import menu_colors, util
from . import kodigui

SEPARATOR = None


class DropdownDialog(kodigui.BaseDialog):
    xmlFile = 'script-plex-dropdown.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080
    optionHeight = util.VScaledInt(66)
    optionRows = 66  # a row's height before scaling: the templates' rows are vscale() of it, not optionHeight
    # rows shown before the list scrolls (the templates size the scrollbar to match)
    maxRows = 14
    separatorHeight = util.VScaledInt(2)
    dropWidth = 360
    borderOff = -20

    GROUP_ID = 100
    OPTIONS_LIST_ID = 250
    SCROLLBAR_ID = 1152

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        self.options = kwargs.get('options')
        self.pos = kwargs.get('pos')
        self.lastSelectedItem = None
        self.optionsList = None
        self.roundRobin = kwargs.get('round_robin', True)
        self.posIsBottom = kwargs.get('pos_is_bottom')
        self.closeDirection = kwargs.get('close_direction')
        self.setDropdownProp = kwargs.get('set_dropdown_prop', False)
        self.withIndicator = kwargs.get('with_indicator', False)
        # The indicator on the right of the row rather than the left, and option rows can be headings
        # ('heading': shown, never selected), set in under one ('inset'), or show their indicator
        # dimmed ('indicator_dim'). The header dropdown's template only.
        self.indicatorRight = kwargs.get('indicator_right', False)
        self.suboptionCallback = kwargs.get('suboption_callback')
        self.closeOnPlaybackEnded = kwargs.get('close_on_playback_ended', False)
        self.closeOnlyWithBack = kwargs.get('close_only_with_back', False)
        self.alignItems = kwargs.get('align_items', 'center')
        self.optionsCallback = kwargs.get('options_callback', None)
        self.header = kwargs.get('header')
        self.selectIndex = kwargs.get('select_index')
        self.selectItem = kwargs.get('select_item')
        self.isSubList = kwargs.get('is_sub_list')
        self.openSubLists = kwargs.get('open_sublists')
        self.onCloseCallback = kwargs.get('onclose_callback')
        self.choice = None

        # Moving mode support
        self.movingItem = None  # ManagedListItem being moved
        self.initialMovingPos = None  # Original position for cancel/restore
        self.moveModeCallback = kwargs.get('move_mode_callback')  # Callback for move operations
        self.moveUpperBound = None  # First position that can't be moved to (separator boundary)
        self._justEnteredMoveMode = False  # Flag to skip the SELECT that entered move mode
        self._moveEnteredAt = 0.0
        self._adjustedX = None  # Actual x position used after viewport clamping (set in onFirstInit)
        self._adjustedY = None  # Actual y position used after overflow adjustment (set in onFirstInit)
        self._lastMoveTime = 0  # Timestamp of last UP/DOWN action for wrap debounce

    @property
    def x(self):
        if util.NEEDS_H_SCALING:
            return min(util.hxi(self.width - self.dropWidth - self.borderOff), self.pos[0])
        return min(self.width - self.dropWidth - self.borderOff, self.pos[0])

    @property
    def y(self):
        y = self.pos[1]
        if self.posIsBottom:
            y -= (len(self.options) * self.optionHeight) + 80
        return y

    def onFirstInit(self):
        if not getattr(self, '_paletteApplied', False):
            menu_colors.apply_palette(self, neutral=False)
            self._paletteApplied = True
        self.setProperty('dropdown', self.setDropdownProp and '1' or '')
        self.setProperty('header', self.header)
        optLen = len(list(filter(lambda x: x != SEPARATOR, self.options)))
        separators = len(list(filter(lambda x: x == SEPARATOR, self.options)))
        # the templates' rows are vscale()d to a fraction of a pixel: a list of the rounded optionHeight is shorter than its
        # rows, so Kodi pages it with the last one clipped (14 options at 1920x1200, where 'scroll' is False)
        row = util.vscale(self.optionRows)
        list_height = int(math.ceil(min(row * self.maxRows, optLen * row + separators * self.separatorHeight) - 0.001))
        self.setBoolProperty('scroll', optLen > self.maxRows)
        self.optionsList = kodigui.ManagedControlList(self, self.OPTIONS_LIST_ID, self.maxRows)
        self.showOptions(focus=False, select=False)
        height = list_height + util.vscalei(86)
        ol_height = list_height
        modern = kodigui.themeShipsTemplates()
        fixed_frame_h = getattr(self, 'FRAME_HEIGHT', None)

        shadowControl = self.getControl(110)
        if fixed_frame_h:
            panel_h = util.vscalei(fixed_frame_h)
            shadowControl.setHeight(panel_h + util.vscalei(80))
            self.getControl(111).setHeight(panel_h)
            if modern:
                try:
                    self.getControl(getattr(self, 'FRAME_BORDER_ID', 112)).setHeight(panel_h)
                except (RuntimeError, KeyError):
                    pass
            self._fixedFrameFitted = True
        elif self.header:
            shadowControl.setHeight(height + util.vscalei(86))
            panel_h = height + 6
            self.getControl(111).setHeight(panel_h)
            if modern:
                try:
                    self.getControl(112).setHeight(panel_h)
                except (RuntimeError, KeyError):
                    pass
        else:
            shadowControl.setHeight(height)
            if modern:
                panel_h = ol_height + util.vscalei(20)
                for ctrl_id in (111, 112):
                    try:
                        self.getControl(ctrl_id).setHeight(panel_h)
                    except (RuntimeError, KeyError):
                        pass
        # The scrollbar is sized in the templates: Kodi's getControl() can't return one, so resizing
        # it here always raised (and logged an EXCEPTION), leaving it 8 rows high beside 14.
        self.optionsList.setHeight(ol_height)

        y = self.y
        if isinstance(y, int) and y + height > self.height:
            while y + height > self.height and y > 0:
                y -= self.optionHeight
            y = max(0, y)
        if y == "middle":
            y = util.vperci(util.vscale(ol_height))

        if modern:
            panel_w = util.hscalei(640 if self.header else 324)
            panel_h = (
                util.vscalei(fixed_frame_h)
                if fixed_frame_h
                else ((height + 6) if self.header else (ol_height + util.vscalei(20)))
            )
            left_pad = util.hscalei(20 if self.header else 12)
            top_pad = util.vscalei(66) if self.header else util.vscalei(10)
            base_x = util.hxi(self.pos[0]) if (util.NEEDS_H_SCALING and self.header) else self.x
            px, py = kodigui.clampMenuRect(
                int(base_x) - left_pad,
                int(y) - top_pad,
                panel_w,
                panel_h,
                screen_w=self.width,
                screen_h=self.height,
            )
            x = px + left_pad
            y = py + top_pad
        else:
            x = util.hxi(self.pos[0]) if (util.NEEDS_H_SCALING and self.header) else self.x

        self._adjustedX = int(x)
        self._adjustedY = int(y)
        self.getControl(100).setPosition(int(x), int(y))
        if self.header:
            shadowControl.setPosition(util.hscalei(-60), util.vscalei(-106))

        self.setProperty('initialized', '1')
        self.setProperty('show', '1')
        self.setProperty('close.direction', self.closeDirection)
        self.setFocusId(self.OPTIONS_LIST_ID)
        openSubList = self._selectInitialOption()
        if self.closeOnPlaybackEnded:
            from lib import player
            player.PLAYER.on('session.ended', self.playbackSessionEnded)

        if openSubList and self.openSubLists:
            # once the item is selected, open its sublist if wanted
            self.setChoice()

    def onAction(self, action):
        try:
            pass
        except:
            util.ERROR()

        controlID = self.getFocusId()

        # Handle moving mode actions
        if self.movingItem is not None:
            if action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
                self._handleMoveAction(action)
                return
            elif action in (xbmcgui.ACTION_SELECT_ITEM, xbmcgui.ACTION_MOUSE_LEFT_CLICK):
                # Skip the trailing SELECT/click from the same press that entered move mode (only within 0.5s and
                # before any Up/Down move). Never swallow a real confirm press.
                if self._justEnteredMoveMode:
                    self._justEnteredMoveMode = False
                    if (time.monotonic() - getattr(self, '_moveEnteredAt', 0.0)) < 0.5:
                        return
                self._confirmMove()
                return
            elif action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                self._cancelMove()
                return
            # Ignore other actions while moving
            return

        if action == xbmcgui.ACTION_CONTEXT_MENU:
            # Kodi turns an Enter held for 500ms into ContextMenu, and a dropdown opened by
            # long-pressing Enter is usually followed by more of the same. Ignoring it left
            # the menu sitting there, unresponsive to the very key that opened it, so treat
            # it as a dismissal like Back: no choice, dialog closed.
            self.doClose()
            return

        if self.roundRobin and action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) and \
                controlID == self.OPTIONS_LIST_ID:
            now = time.time()
            key_held = (now - self._lastMoveTime) < 0.3
            self._lastMoveTime = now

            to_pos = None
            last_index = self.optionsList.size() - 1

            if last_index > 0:
                if action == xbmcgui.ACTION_MOVE_UP and self.lastSelectedItem in (0, None) \
                        and self.optionsList.topHasFocus():
                    to_pos = last_index

                elif action == xbmcgui.ACTION_MOVE_DOWN and self.lastSelectedItem == last_index \
                        and self.optionsList.bottomHasFocus():
                    to_pos = 0

                if to_pos is not None:
                    if key_held:
                        # Key is being held — don't wrap
                        return
                    self.optionsList.setSelectedItemByPos(to_pos)
                    self.lastSelectedItem = to_pos
                    return

                self.lastSelectedItem = self._skipHeadings(self.optionsList.control.getSelectedPosition(), action)
        elif self.suboptionCallback and action == xbmcgui.ACTION_MOVE_RIGHT:
            if self.optionsList.getSelectedItem().dataSource.get("is_sub_list"):
                self.setChoice()
                return
            elif self.getBoolProperty('scroll'):
                self.setFocusId(self.SCROLLBAR_ID)
                return

        elif controlID == self.SCROLLBAR_ID and action == xbmcgui.ACTION_SELECT_ITEM:
            self.setChoice()
            return

        kodigui.BaseDialog.onAction(self, action)

    def _skipHeadings(self, pos, action):
        """Kodi has already moved the list (a Python window's onAction runs after the control's):
        if that landed on a heading, carry on in the same direction to the next row that isn't
        one, or back the other way at the end of the list."""
        items = self.optionsList.items

        def heading(i):
            return 0 <= i < len(items) and items[i].getProperty('heading')

        if not heading(pos):
            return pos
        step = -1 if action == xbmcgui.ACTION_MOVE_UP else 1
        target = pos
        while heading(target):
            target += step
        if not 0 <= target < len(items):
            target = pos
            while heading(target):
                target -= step
        if 0 <= target < len(items):
            self.optionsList.setSelectedItemByPos(target)
            return target
        return pos

    def enterMoveMode(self, mli, skip_first_select=True):
        """Enter moving mode for the given list item."""
        if not mli:
            return False

        pos = self.optionsList.getManagedItemPosition(mli)
        if pos is None:
            return False

        # Only allow entering move mode for items within the movable range
        if self.moveUpperBound is not None and pos >= self.moveUpperBound:
            return False

        # Don't allow move mode if there's only one movable item
        if self.moveUpperBound is not None and self.moveUpperBound <= 1:
            return False

        self.movingItem = mli
        self.initialMovingPos = pos
        self._justEnteredMoveMode = skip_first_select  # Skip SELECT only for direct clicks (not sub-menu)
        self._moveEnteredAt = time.monotonic()
        mli.setProperty('moving', '1')
        self.setProperty('moving', '1')
        return True

    def _handleMoveAction(self, action):
        """Handle Up/Down arrow keys while in moving mode."""
        if not self.movingItem:
            return
        # Once the user starts moving the row, the opening select press has already passed.
        self._justEnteredMoveMode = False

        current_pos = self.optionsList.getManagedItemPosition(self.movingItem)
        if current_pos is None:
            return

        # Calculate target position
        if action == xbmcgui.ACTION_MOVE_UP:
            target_pos = current_pos - 1
        else:  # ACTION_MOVE_DOWN
            target_pos = current_pos + 1

        # Find valid position (skip separators)
        target_pos = self._findValidMovePosition(current_pos, target_pos, action)
        if target_pos is None or target_pos == current_pos:
            return

        # Move the item (keep self.options in sync with self.optionsList)
        self.optionsList.moveItem(self.movingItem, target_pos)
        if self.options and 0 <= current_pos < len(self.options) and 0 <= target_pos < len(self.options):
            self.options.insert(target_pos, self.options.pop(current_pos))
        self.optionsList.selectItem(target_pos)

        # Notify callback of move (for live position updates)
        if self.moveModeCallback:
            self.moveModeCallback('move', self.movingItem, current_pos, target_pos)

    def _findValidMovePosition(self, current_pos, target_pos, action):
        """Find a valid position to move to, staying within movable bounds."""
        # Determine the valid range for moving
        # Items can only move within positions 0 to (moveUpperBound - 1)
        upper_bound = self.moveUpperBound if self.moveUpperBound is not None else self.optionsList.size()

        # Check bounds and handle wrapping
        if target_pos < 0:
            # Wrap to last movable position
            target_pos = upper_bound - 1
        elif target_pos >= upper_bound:
            # Wrap to first position
            target_pos = 0

        return target_pos

    def _confirmMove(self):
        """Confirm the move and exit moving mode."""
        if not self.movingItem:
            return

        mli = self.movingItem
        old_pos = self.initialMovingPos
        new_pos = self.optionsList.getManagedItemPosition(mli)

        # Clear moving state
        mli.setProperty('moving', '')
        self.setProperty('moving', '')
        self.movingItem = None
        self.initialMovingPos = None

        # Notify callback of confirmed move
        if self.moveModeCallback:
            self.moveModeCallback('confirm', mli, old_pos, new_pos)

    def _cancelMove(self):
        """Cancel the move and restore original position."""
        if not self.movingItem:
            return

        mli = self.movingItem
        old_pos = self.initialMovingPos

        # Restore original position
        if old_pos is not None:
            cur_pos = self.optionsList.getManagedItemPosition(mli)
            self.optionsList.moveItem(mli, old_pos)
            if self.options and cur_pos is not None and 0 <= cur_pos < len(self.options) and 0 <= old_pos < len(self.options):
                self.options.insert(old_pos, self.options.pop(cur_pos))
            self.optionsList.selectItem(old_pos)

        # Clear moving state
        mli.setProperty('moving', '')
        self.setProperty('moving', '')
        self.movingItem = None
        self.initialMovingPos = None

        # Notify callback of cancelled move
        if self.moveModeCallback:
            self.moveModeCallback('cancel', mli, old_pos, old_pos)

    def isMoving(self):
        """Return True if currently in moving mode."""
        return self.movingItem is not None

    def onClick(self, controlID):
        # If in move mode, let onAction handle it (onClick and onAction both fire for Enter)
        if self.movingItem is not None:
            return
        if controlID == self.OPTIONS_LIST_ID:
            self.setChoice()
        else:
            self.doClose()

    def playbackSessionEnded(self, **kwargs):
        self.doClose()

    def modal(self, aggressive=False):
        try:
            kodigui.BaseDialog.modal(self, aggressive=aggressive)
        finally:
            # doClose() disconnects this too, but Back closes the dropdown without it, and the
            # player's signal then kept every OSD dropdown alive for the session (see
            # BaseDialog.modal()).
            if self.closeOnPlaybackEnded:
                from lib import player
                player.PLAYER.off('session.ended', self.playbackSessionEnded)

    def doClose(self, **kw):
        if self.closeOnPlaybackEnded:
            from lib import player
            player.PLAYER.off('session.ended', self.playbackSessionEnded)

        self.optionsList.reset()
        self.optionsList = None

        self.setProperty('show', '')
        self.setProperty('initialized', '')

        super(DropdownDialog, self).doClose()

    def onClosed(self):
        if self.onCloseCallback:
            self.onCloseCallback(self.choice)

    def setChoice(self):
        mli = self.optionsList.getSelectedItem()
        if not mli:
            return

        choice = self.options[self.optionsList.getSelectedPos()]

        if choice.get('ignore'):
            return

        if self.suboptionCallback:
            options = self.suboptionCallback(mli.dataSource)
            if options:
                sub_select = None
                if self.selectItem and self.selectItem.get("sub"):
                    sub_select = self.selectItem["sub"]

                # Position sub-menu to the right of the main list, aligned with the selected item.
                # Container(id).Position returns the cursor row within the VISIBLE area (0 = top
                # visible item), which correctly accounts for scroll — unlike getSelectedPos()
                # which returns the absolute index.
                try:
                    visual_row = int(xbmc.getInfoLabel('Container({}).Position'.format(self.OPTIONS_LIST_ID)))
                    if visual_row < 0:
                        raise ValueError('negative')
                except (ValueError, TypeError):
                    visual_row = self.optionsList.getSelectedPos()
                list_x = self._adjustedX if self._adjustedX is not None else self.x
                list_y = self._adjustedY if self._adjustedY is not None else int(self.y)
                sub_x = list_x + util.hscalei(self.dropWidth - 40)  # between content edge and shadow edge of main list
                sub_y = list_y + visual_row * self.optionHeight

                # disable scrollbar temporarily
                oldprop = self.getBoolProperty('scroll')
                self.setBoolProperty('scroll', False)
                sub = showDropdown(options, (sub_x, sub_y), close_direction='left',
                                   with_indicator=True, select_item=sub_select, is_sub_list=True,
                                   dialog_props=self.dialogProps)
                if self.dialogProps:
                    win = xbmcgui.Window(xbmcgui.getCurrentWindowId())
                    for key, value in self.dialogProps.items():
                        win.setProperty(key, value)
                self.setBoolProperty('scroll', oldprop)
                if not sub:
                    return

                choice['sub'] = sub
                mli.dataSource['sub'] = sub  # Propagate to dataSource so optionsCallback can read it

        self.choice = choice
        if self.optionsCallback:
            result = self.optionsCallback(self.optionsList, mli)
            # Check if callback wants to enter move mode
            if result == 'enter_move_mode':
                self.enterMoveMode(mli)  # skip_first_select=True (direct click)
                return
            elif result == 'enter_move_mode_sub':
                self.enterMoveMode(mli, skip_first_select=False)  # came via sub-menu
                return
            if result == 'close':
                self.doClose()
                return
            # Check if callback wants to close and reopen the dialog
            if result == 'close_and_reopen':
                self.choice = {'reopen': True}
                self.doClose()
                return
            # Check if callback wants to rebuild the list in place
            elif isinstance(result, tuple) and result[0] == 'rebuild':
                _, new_options, focus_pos = result
                self.options = new_options
                prev_select_index = self.selectIndex
                self.selectIndex = focus_pos
                self.selectItem = None
                self.showOptions()
                self.selectIndex = prev_select_index
                return

        del mli

        if not self.closeOnlyWithBack:
            self.doClose()

    def showOptions(self, focus=True, select=True):
        items = []
        options = []
        sids = None
        hadSub = False
        self.moveUpperBound = None  # Reset move boundary tracking
        first_separator_seen = False

        if self.selectItem:
            sids = self.selectItem.copy()
            sids["indicator"] = ''
            sids.pop("properties", None)
            if "sub" in sids:
                sids.pop("sub")
                hadSub = True

        for oo in self.options:
            if oo:
                o = oo.copy()
                ds = o.copy()
                # clear indicator and visual properties for the dataSource so we can find it later
                ds["indicator"] = ''
                ds.pop("properties", None)
                item = kodigui.ManagedListItem(o['display'], thumbnailImage=o.get('indicator', ''), data_source=ds)
                item.setProperty('with.indicator', self.withIndicator and '1' or '')
                item.setProperty('has.submenu', '1' if (o.get('has_submenu') or o.get('is_sub_list')) else '')
                item.setProperty('align', self.alignItems)
                item.setProperty('indicator.right', self.indicatorRight and '1' or '')
                item.setProperty('heading', '1' if o.get('heading') else '')
                item.setProperty('inset', '1' if o.get('inset') else '')
                item.setProperty('indicator.dim', '1' if o.get('indicator_dim') else '')
                for key, value in (o.get('properties') or {}).items():
                    item.setProperty(key, value)
                items.append(item)
                options.append(o)
            else:
                if items:
                    items[-1].setProperty('separator', '1')
                    # Track the first separator as the move boundary
                    # Items before this can be moved, items at/after cannot
                    if not first_separator_seen:
                        self.moveUpperBound = len(items)
                        first_separator_seen = True

        self.options = options
        self._pendingSelection = (sids, hadSub)

        if len(items) > 1:
            items[0].setProperty('first', '1')
            items[-1].setProperty('last', '1')
        elif items:
            items[0].setProperty('only', '1')

        self.optionsList.reset()
        self.optionsList.addItems(items)

        if focus:
            self.setFocusId(self.OPTIONS_LIST_ID)

        if select:
            return self._selectInitialOption()
        return False

    def _selectInitialOption(self):
        sids, hadSub = getattr(self, '_pendingSelection', (None, False))
        if self.selectIndex is not None:
            self.optionsList.setSelectedItemByPos(self.selectIndex)
            self.lastSelectedItem = self.selectIndex
        elif sids is not None:
            # select the wanted item and wait for it to actually be selected
            mli = self.optionsList.getListItemByDataSource(sids)
            if not mli:
                util.DEBUG_LOG("Dropdown: item not found: {}", sids)
                return False

            pos = self.optionsList.getManagedItemPosition(mli)
            self.optionsList.setSelectedItemByPos(pos)
            while self.optionsList and self.optionsList.getSelectedPos() != pos:
                util.MONITOR.waitFor()

            if not self.optionsList:
                util.DEBUG_LOG("Dropdown: something went wrong")
                return False

            self.lastSelectedItem = pos

            # we expect further sub-dropdowns
            if hadSub and self.suboptionCallback:
                return True
        return False


class DropdownHeaderDialog(DropdownDialog):
    xmlFile = 'script-plex-dropdown_header.xml'
    dropWidth = 660


class CardListDialog(DropdownHeaderDialog):
    """A list of rows as cards, each row up to three controls: the row itself (open), and two tiles
    on the right - a toggle (pin: the Libraries picker's pin, Manage Hubs' shown/hidden) and Move.
    A list row can't hold focusable controls, so Left and Right step between them (picker.column;
    the focused row shows the chosen one in the focus grey), and the choice stays from row to row.
    `columns` says which a dialog has, in order, the first chosen to start: the Libraries picker all
    three, Manage Hubs the two tiles. Select on Move picks the row up (the dropdown's move mode: Up
    and Down carry it, Select drops it, Back puts it back). A row without the tiles (Reset order)
    just acts; one that can't move ('nomove') shows no Move icon. options_callback gets the column
    in the row's dataSource ('column')."""
    xmlFile = 'script-plex-card_list.xml'
    OPEN = 'open'
    PIN = 'pin'
    MOVE = 'move'
    COLUMNS = (OPEN, PIN, MOVE)

    # The settings and pickers' frame (dialog.SelectDialog): 876 high from 103 - the 66 heading, then the list -
    # its shadow 40 past it all round. Across the screen it keeps its own place (pos).
    FRAME_TOP = 103
    FRAME_HEIGHT = 876
    # The template's two lists: the pickers' rows (61 apart, 13 to the 793), or, when a row has a second line (a
    # library's server), 84 apart, 9 to 756 - a list's rows are all one height
    SHORT = (250, 61, 13)
    TALL = (251, 84, 9)
    # each list's scrollbar (script-plex-card_list.xml.tpl)
    SCROLLBARS = {250: 1152, 251: 1153}

    def __init__(self, *args, **kwargs):
        DropdownHeaderDialog.__init__(self, *args, **kwargs)
        self.columns = tuple(kwargs.get('columns') or self.COLUMNS)
        tall = any(o and (o.get('properties') or {}).get('subtitle') for o in self.options)
        listID, rowHeight, self.maxRows = self.TALL if tall else self.SHORT
        self.OPTIONS_LIST_ID = listID
        self.optionHeight = util.vscalei(rowHeight)
        self.optionRows = rowHeight
        # before it's shown, so the other list never shows
        self.setProperty('tall', tall and '1' or '')
        # Over an open picker (a sidebar menu's Manage recommended rows) its dim is already behind this: none of its own
        if xbmc.getCondVisibility('Window.IsVisible(script-plex-settings_picker.xml)'):
            self.setProperty('nested', '1')

    @property
    def y(self):
        """The list's top: under the frame's 66 heading."""
        return util.vscalei(self.FRAME_TOP + 66)

    FRAME_BORDER_ID = 112

    def onFirstInit(self):
        menu_colors.apply_palette(self, neutral=False)
        self._paletteApplied = True
        self._fixedFrameFitted = False
        self.column = self.columns[0]
        self.setProperty('picker.column', self.column)
        DropdownHeaderDialog.onFirstInit(self)
        if not self._fixedFrameFitted:
            panel_h = util.vscalei(self.FRAME_HEIGHT)
            self.getControl(111).setHeight(panel_h)
            if kodigui.themeShipsTemplates():
                try:
                    self.getControl(self.FRAME_BORDER_ID).setHeight(panel_h)
                except (RuntimeError, KeyError):
                    pass
            self.getControl(110).setHeight(panel_h + util.vscalei(80))

    def onAction(self, action):
        if (self.movingItem is None and action in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT)
                and self.getFocusId() == self.OPTIONS_LIST_ID):
            step = -1 if action == xbmcgui.ACTION_MOVE_LEFT else 1
            index = self.columns.index(self.column) + step
            if index >= len(self.columns):
                # Right past the last column: the scrollbar, as Right from the other pickers' lists goes to theirs -
                # only while there is one (the list scrolls: Kodi refuses focus to a hidden one). Its Left comes
                # back (the template's onleft), to the column it left from.
                bar = self.SCROLLBARS[self.OPTIONS_LIST_ID]
                if xbmc.getCondVisibility('Control.IsVisible({0})'.format(bar)):
                    self.setFocusId(bar)
                return
            self.column = self.columns[max(0, index)]
            self.setProperty('picker.column', self.column)
            return
        DropdownHeaderDialog.onAction(self, action)

    def setChoice(self):
        mli = self.optionsList.getSelectedItem() if self.optionsList else None
        if mli and mli.dataSource is not None:
            mli.dataSource['column'] = self.column
        DropdownHeaderDialog.setChoice(self)


def showResumeMenu(offset, modern, pos, dialog_props=None, anchor=None):
    options = [
        {'key': 'resume', 'display': util.T(32429, 'Resume from {0}').format(util.timeDisplay(offset).lstrip('0').lstrip(':'))},
        {'key': 'play', 'display': util.T(32317, 'Play from beginning')}
    ]
    heading = util.T(32314, 'In Progress')
    if modern:
        return showDetailMenu(options, heading, selected_idx=0, dialog_props=dialog_props, anchor=anchor)
    return showDropdown(options, pos=pos, close_direction='none', set_dropdown_prop=False, header=heading,
                        dialog_props=dialog_props)


def showDetailMenu(options, heading=None, non_playback=True, selected_idx=None, anchor=None, **kwargs):
    """Show plain detail actions using the Modern option cards. Keep each action's original payload."""
    from . import dialog
    rows = []
    divider = False
    for option in options:
        if option is SEPARATOR:
            divider = bool(rows)
            continue
        props = dict(option.get('properties') or {})
        if divider:
            props['divider'] = '1'
        rows.append((option, option['display'], bool(option.get('indicator')), props))
        divider = False
    return dialog.showOptionsDialog(heading or util.T(33021, 'Choose action'), rows, menu=True, trim=False,
                                    non_playback=non_playback, selected_idx=selected_idx, anchor=anchor, **kwargs)


def showDropdown(
    options, pos=None,
    pos_is_bottom=False,
    close_direction='left',
    set_dropdown_prop=True,
    with_indicator=False,
    suboption_callback=None,
    close_on_playback_ended=False,
    close_only_with_back=False,
    align_items='center',
    options_callback=None,
    header=None,
    select_index=None,
    select_item=None,
    open_sublists=False,
    is_sub_list=False,
    onclose_callback=None,
    dialog_props=None,
    move_mode_callback=None,
    indicator_right=False,
    dialog_class=None,
    columns=None
):

    if dialog_class is not None:
        w = dialog_class.open(
            columns=columns, options=options, pos=pos or (660, 400),
            pos_is_bottom=pos_is_bottom,
            close_on_playback_ended=close_on_playback_ended,
            close_direction=close_direction,
            set_dropdown_prop=set_dropdown_prop,
            with_indicator=with_indicator,
            close_only_with_back=close_only_with_back,
            align_items=align_items,
            options_callback=options_callback,
            header=header,
            select_index=select_index,
            dialog_props=dialog_props,
            move_mode_callback=move_mode_callback,
            indicator_right=indicator_right,
        )
    elif header:
        pos = pos or (660, 400)
        w = DropdownHeaderDialog.open(
            options=options, pos=pos,
            pos_is_bottom=pos_is_bottom,
            close_direction=close_direction,
            set_dropdown_prop=set_dropdown_prop,
            with_indicator=with_indicator,
            suboption_callback=suboption_callback,
            close_on_playback_ended=close_on_playback_ended,
            close_only_with_back=close_only_with_back,
            align_items=align_items,
            options_callback=options_callback,
            header=header,
            select_index=select_index,
            select_item=select_item,
            open_sublists=open_sublists,
            is_sub_list=is_sub_list,
            onclose_callback=onclose_callback,
            dialog_props=dialog_props,
            move_mode_callback=move_mode_callback,
            indicator_right=indicator_right,
        )
    else:
        pos = pos or (810, 400)
        w = DropdownDialog.open(
            options=options, pos=pos,
            pos_is_bottom=pos_is_bottom,
            close_direction=close_direction,
            set_dropdown_prop=set_dropdown_prop,
            with_indicator=with_indicator,
            suboption_callback=suboption_callback,
            close_on_playback_ended=close_on_playback_ended,
            close_only_with_back=close_only_with_back,
            align_items=align_items,
            options_callback=options_callback,
            header=header,
            select_index=select_index,
            select_item=select_item,
            open_sublists=open_sublists,
            is_sub_list=is_sub_list,
            onclose_callback=onclose_callback,
            dialog_props=dialog_props,
            move_mode_callback=move_mode_callback,
            indicator_right=indicator_right,
        )
    choice = w.choice
    ref = util.windowRef(w)
    del w
    util.collectIfAlive(ref)
    return choice
