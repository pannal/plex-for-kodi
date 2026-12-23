# coding=utf-8
from __future__ import absolute_import

import math

from kodi_six import xbmc
from kodi_six import xbmcgui

import plexnet
from lib import menu_colors
from lib import skin_fonts
from lib import util
from lib.windows import kodigui

GROUP = object()  # an optionGroup() row's key


def optionGroup(title=''):
    """A heading row between groups of options (title, or blank), as an option of its own: never chosen, and focus
    passes over it, so never the first or last row."""
    return (GROUP, title)


anchorBelowControl = kodigui.anchorBelowControl
anchorAboveControl = kodigui.anchorAboveControl

# Modern (2027) server choice dialog anchored bottom-left beside the bottom sidebar server logo button (x=325, y=1056)
SERVER_MENU_ANCHOR = (325, 1056, 'bottom-left')

SUBMENU_REPLACE = 'replace'
SUBMENU_CASCADE = 'cascade'
CASCADE_GAP = 16
# Active Modern (2027) floating menus in open order (bottom -> top) so nested menus consistently
# either hide their parent cleanly (replace) or fan outward beside it (cascade).
OPEN_FLOATING_MENUS = []


def submenuStyle():
    """Configured Modern (2027) nested submenu behavior: 'replace' (default) or 'cascade'."""
    style = util.getSetting('submenu_style', SUBMENU_REPLACE)
    return SUBMENU_CASCADE if style == SUBMENU_CASCADE else SUBMENU_REPLACE


def _parentFloatingMenu(window):
    """The open floating menu immediately beneath window, or None if window is top-level."""
    if window in OPEN_FLOATING_MENUS:
        idx = OPEN_FLOATING_MENUS.index(window)
        return OPEN_FLOATING_MENUS[idx - 1] if idx > 0 else None
    return OPEN_FLOATING_MENUS[-1] if OPEN_FLOATING_MENUS else None


def registerFloatingMenu(window):
    """Push window onto OPEN_FLOATING_MENUS and mark its parent covered (and hidden in replace mode)."""
    if window in OPEN_FLOATING_MENUS:
        OPEN_FLOATING_MENUS.remove(window)
    parent = OPEN_FLOATING_MENUS[-1] if OPEN_FLOATING_MENUS else None
    OPEN_FLOATING_MENUS.append(window)
    if parent is not None:
        parent.setProperty('covered', '1')
        if submenuStyle() == SUBMENU_REPLACE:
            parent.setProperty('submenu.hidden', '1')


def unregisterFloatingMenu(window):
    """Pop window from OPEN_FLOATING_MENUS and restore the newly exposed top menu."""
    if window in OPEN_FLOATING_MENUS:
        OPEN_FLOATING_MENUS.remove(window)
    if OPEN_FLOATING_MENUS:
        top = OPEN_FLOATING_MENUS[-1]
        top.setProperty('covered', '')
        top.setProperty('submenu.hidden', '')


def syncFloatingMenuVisibility():
    """Re-apply Replace/Cascade visibility and geometry to OPEN_FLOATING_MENUS after a live style switch."""
    if not OPEN_FLOATING_MENUS:
        return
    hide_parents = submenuStyle() == SUBMENU_REPLACE
    for dlg in OPEN_FLOATING_MENUS[:-1]:
        dlg.setProperty('submenu.hidden', '1' if hide_parents else '')
    OPEN_FLOATING_MENUS[-1].setProperty('submenu.hidden', '')
    for dlg in OPEN_FLOATING_MENUS:
        if getattr(dlg, '_closing', False):
            continue
        fit = getattr(dlg, 'fitFrame', None)
        if callable(fit):
            options = getattr(dlg, 'options', None)
            if options is not None:
                fit(len(options))
        else:
            fit_list = getattr(dlg, 'fitList', None)
            settings_list = getattr(dlg, 'settingsList', None)
            if callable(fit_list) and settings_list is not None:
                fit_list(settings_list.size())
        fit_desc = getattr(dlg, 'fitDescription', None)
        if callable(fit_desc):
            fit_desc()
        fit_detail = getattr(dlg, 'fitDetailCard', None)
        if callable(fit_detail):
            fit_detail()


def closeAllFloatingMenus(extra=None):
    """Close every open floating menu from top to bottom (e.g. mapped Home button unwind)."""
    dialogs = list(reversed(OPEN_FLOATING_MENUS))
    if extra is not None and extra not in dialogs:
        dialogs.insert(0, extra)
    for dlg in dialogs:
        dlg.doClose()


def _cascadedPanelOrigin(parent, panel_w, panel_h):
    """Compute viewport-clamped (x, y, direction) placing a child menu outward beside parent."""
    px, py, pw, ph = parent._frameRect
    cascade_dir = getattr(parent, '_cascadeDir', None)
    if cascade_dir not in ('left', 'right'):
        cascade_dir = 'left' if (px + pw / 2.0) > 960 else 'right'

    cascade_gap = util.hscalei(CASCADE_GAP)
    if cascade_dir == 'left':
        raw_x = px - cascade_gap - panel_w
    else:
        raw_x = px + pw + cascade_gap

    parent_anchor = getattr(parent, 'anchor', None)
    bottom_aligned = (
        isinstance(parent_anchor, (tuple, list))
        and len(parent_anchor) >= 3
        and parent_anchor[2] in ('bottom-left', 'bottom-right')
    )
    if bottom_aligned:
        raw_y = py + ph - panel_h
    else:
        raw_y = py

    clamped_x, clamped_y = kodigui.clampMenuRect(raw_x, raw_y, panel_w, panel_h)
    return clamped_x, clamped_y, cascade_dir


def _anchoredPanelOrigin(anchor, panel_w, panel_h):
    """Resolve an anchor tuple (x, y) or (x, y, align) into a viewport-clamped (x, y) panel top-left."""
    if len(anchor) >= 3:
        ax, ay, align = anchor[0], anchor[1], anchor[2]
    else:
        ax, ay, align = anchor[0], anchor[1], 'top-left'
    if util.NEEDS_H_SCALING and anchor in (SERVER_MENU_ANCHOR, (1904, 976, 'bottom-right')):
        ax = util.hxi(ax)
    if align == 'top-right':
        raw_x, raw_y = ax - panel_w, ay
    elif align == 'bottom-left':
        raw_x, raw_y = ax, ay - panel_h
    elif align == 'bottom-right':
        raw_x, raw_y = ax - panel_w, ay - panel_h
    else:
        raw_x, raw_y = ax, ay
    return kodigui.clampMenuRect(raw_x, raw_y, panel_w, panel_h)


def fitFloatingFrame(window, rows, list_control, has_heading=True):
    """Size and position a Modern (2027) floating menu frame (controls 200-203) to tightly wrap its rows.

    Returns True when the Modern (2027) frame exists and was fitted, False on legacy PM4K templates.
    """
    if getattr(window, 'hasFrame', None) is None:
        window.hasFrame = False
        # only the Modern (2027) theme ships the floating frame: PM4K's themes don't ask Kodi, which logs every miss
        if kodigui.themeShipsTemplates():
            try:
                window.getControl(window.FRAME_GROUP_ID)
                window.hasFrame = True
            except RuntimeError:
                pass
    if not window.hasFrame:
        return False

    row_height = util.vscalei(64) if window.ROW_HEIGHT == FloatingMenuFrameMixin.ROW_HEIGHT else window.ROW_HEIGHT
    panel_w = util.hscalei(window.PANEL_WIDTH)
    pad_x = util.hscalei(window.PAD_X)
    shadow_pad_x = util.hscalei(window.PAD_X + 40)

    list_height = min(rows * row_height, util.vscalei(window.LIST_HEIGHT))
    top_pad = util.vscalei(window.HEADER_HEIGHT if has_heading else window.PAD_Y)
    bottom_pad = util.vscalei(window.PAD_Y)
    panel_height = list_height + top_pad + bottom_pad

    list_control.setHeight(list_height)
    backdrop = window.getControl(window.FRAME_BACKDROP_ID)
    backdrop.setHeight(panel_height)
    try:
        border = window.getControl(window.FRAME_BORDER_ID)
    except RuntimeError:
        border = None
    if border is not None:
        border.setHeight(panel_height)
    shadow = window.getControl(window.FRAME_SHADOW_ID)
    shadow.setHeight(panel_height + util.vscalei(80))

    if not has_heading and window.HEADER_HEIGHT != window.PAD_Y:
        backdrop.setPosition(-pad_x, -top_pad)
        if border is not None:
            border.setPosition(-pad_x, -top_pad)
        shadow.setPosition(-shadow_pad_x, -top_pad - util.vscalei(40))

    parent = _parentFloatingMenu(window)
    if submenuStyle() == SUBMENU_CASCADE and parent is not None and getattr(parent, '_frameRect', None):
        clamped_x, clamped_y, cascade_dir = _cascadedPanelOrigin(parent, panel_w, panel_height)
        window._cascadeDir = cascade_dir
        if getattr(window, '_besideSidebar', False):
            window._besideSidebar = False
            window.setProperty('beside_sidebar', '')
        group_x = clamped_x + pad_x
        group_y = clamped_y + top_pad
        panel_x = clamped_x
    else:
        anchor = getattr(window, 'anchor', None)
        window._cascadeDir = None
        if anchor:
            clamped_x, clamped_y = _anchoredPanelOrigin(anchor, panel_w, panel_height)
            group_x = clamped_x + pad_x
            group_y = clamped_y + top_pad
            panel_x = clamped_x
        else:
            if getattr(window, '_wantsBesideSidebar', False) and not getattr(window, '_besideSidebar', False):
                window._besideSidebar = True
                window.setProperty('beside_sidebar', '1')
            group_x = util.hxi(window.FRAME_X)
            group_y = util.vscalei(window.FRAME_TOP) + top_pad
            panel_x = util.hxi(325) if getattr(window, '_besideSidebar', False) else (group_x - pad_x)

    window._frameRect = (panel_x, group_y - top_pad, panel_w, panel_height)
    window._listTop = group_y
    window.getControl(window.FRAME_GROUP_ID).setPosition(group_x, group_y)
    return True


class FloatingMenuFrameMixin(object):
    """Shared slim floating frame geometry constants for Modern (2027) option/settings dialogs."""
    FRAME_GROUP_ID = 200
    FRAME_BACKDROP_ID = 201
    FRAME_SHADOW_ID = 202
    FRAME_BORDER_ID = 203
    ROW_HEIGHT = util.VScaledInt(64)
    MAX_ROWS = 10
    LIST_HEIGHT = 640  # 10 rows of 64, then it scrolls
    LIST_WIDTH = 400
    PAD_X = 12
    PAD_Y = 10
    HEADER_HEIGHT = 46
    PANEL_WIDTH = 424
    FRAME_X = 1484  # panel right edge at 1896 (24px margin)
    FRAME_TOP = 103
    hasFrame = None
    anchor = None


def handleFloatingMenuAction(window, action, list_id, list_attr, activate_attr):
    """Handle Left (navigate back or close from list) and Right (open submenu on 'more' row) for floating menus."""
    if window.getFocusId() != list_id:
        return False
    if action == xbmcgui.ACTION_MOVE_LEFT:
        on_back = getattr(window, 'onBack', None)
        if on_back is not None:
            refreshed = on_back()
            if refreshed is not None:
                window._applyRefreshed(refreshed)
                window.showOptions()
                return True
        window.doClose()
        return True
    if action == xbmcgui.ACTION_MOVE_RIGHT:
        list_control = getattr(window, list_attr, None)
        mli = list_control.getSelectedItem() if list_control is not None else None
        if mli and mli.getProperty('more'):
            getattr(window, activate_attr)()
            return True
    return False


class SelectDialog(kodigui.BaseDialog, util.CronReceiver, FloatingMenuFrameMixin):
    xmlFile = 'script-plex-settings_select_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    OPTIONS_LIST_ID = 100
    DETAIL_GROUP_ID = 320
    DETAIL_BACKDROP_ID = 321
    DETAIL_SHADOW_ID = 322
    DETAIL_FILE_ID = 323
    DETAIL_BORDER_ID = 324
    DETAIL_WIDTH = 440
    DETAIL_GAP = 16
    DETAIL_WRAP_CHARS = 34
    DETAIL_LINE_HEIGHT = 24
    DETAIL_MAX_FILE_LINES = 4
    menu = False
    holdDim = False
    radio = False
    neutralPalette = None
    hasDetailCard = None

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        self.applyLook(kwargs)
        self.heading = kwargs.get('heading')
        self.options = kwargs.get('options')
        self.selectedIdx = kwargs.get('selected_idx')
        self.choice = None
        self.nonPlayback = kwargs.get('non_playback')
        self.lastSelectedItem = self.selectedIdx if self.selectedIdx is not None else 0
        self.roundRobin = kwargs.get('round_robin', True)
        self.trim = kwargs.get('trim', True)
        # on_choice(key): new (options, selected_idx[, heading]) to show in place of these, or None to close on key
        self.onChoice = kwargs.get('on_choice')
        # on_back(): new (options, selected_idx[, heading]) to return to a parent level, or None to close
        self.onBack = kwargs.get('on_back')
        self.anchor = kwargs.get('anchor')
        if self.anchor and not kwargs.get('beside_sidebar'):
            from . import windowutils
            windowutils.setSidebarFocus('')
        self.radio = bool(kwargs.get('radio'))
        neutral = kwargs.get('neutral')
        self.neutralPalette = (not self.nonPlayback) if neutral is None else bool(neutral)
        if self.neutralPalette and kodigui.themeShipsTemplates():
            self.applyMenuPalette(neutral=True)
        self._detailKey = None
        self._detailPos = None
        self._detailSize = None
        self.hasDetailCard = None

    def applyMenuPalette(self, neutral=None):
        """Apply GPU tinting properties (menu.*) onto this dialog."""
        use_neutral = self.neutralPalette if neutral is None else bool(neutral)
        return menu_colors.apply_palette(self, neutral=use_neutral)

    def onFirstInit(self):
        registerFloatingMenu(self)
        self.optionsList = kodigui.ManagedControlList(self, self.OPTIONS_LIST_ID, 8)
        self.applyMenuPalette()
        self.setProperty('heading', self.heading or '')
        self.showOptions(focus=False)
        self.setProperty('initialized', '1')
        self.selectOption()
        util.CRON.registerReceiver(self)

    def onAction(self, action):
        try:
            if not xbmc.getCondVisibility('Player.HasMedia') and not self.nonPlayback:
                self.doClose()
                return
        except Exception:
            util.ERROR()

        if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK) and getattr(self, 'onBack', None):
            refreshed = self.onBack()
            if refreshed is not None:
                self._applyRefreshed(refreshed)
                self.showOptions()
                return

        if handleFloatingMenuAction(self, action, self.OPTIONS_LIST_ID, 'optionsList', 'setChoice'):
            return

        # Focus is tracked on every move, rounding from one end to the other only with roundRobin: a picker's
        # description (SettingsPickerDialog) or detail card follows lastSelectedItem
        if action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) and \
                self.getFocusId() == self.OPTIONS_LIST_ID:
            to_pos = None
            last_index = self.optionsList.size() - 1

            if last_index > 0:
                if self.roundRobin and action == xbmcgui.ACTION_MOVE_UP and self.lastSelectedItem == 0 \
                        and self.optionsList.topHasFocus():
                    to_pos = last_index

                elif self.roundRobin and action == xbmcgui.ACTION_MOVE_DOWN and self.lastSelectedItem == last_index \
                        and self.optionsList.bottomHasFocus():
                    to_pos = 0

                else:
                    # Kodi has made the move by now: on past a group row
                    pos = self.optionsList.control.getSelectedPosition()
                    if self.isGroup(pos):
                        to_pos = pos - 1 if action == xbmcgui.ACTION_MOVE_UP else pos + 1
                        if not 0 <= to_pos <= last_index or self.isGroup(to_pos):
                            to_pos = self.lastSelectedItem

                if to_pos is not None:
                    self.optionsList.setSelectedItemByPos(to_pos)
                    self.lastSelectedItem = to_pos
                    self.fitDetailCard()
                    return

                self.lastSelectedItem = self.optionsList.control.getSelectedPosition()

        kodigui.BaseDialog.onAction(self, action)
        if action not in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) and \
                self.getFocusId() == self.OPTIONS_LIST_ID:
            control = getattr(self.optionsList, 'control', None)
            if control is not None:
                pos = control.getSelectedPosition()
                if isinstance(pos, int) and 0 <= pos < len(self.options):
                    self.lastSelectedItem = pos
        self.fitDetailCard()

    def onClick(self, controlID):
        if controlID == self.OPTIONS_LIST_ID:
            self.setChoice()

    def onClosed(self):
        unregisterFloatingMenu(self)
        util.CRON.cancelReceiver(self)

    def tick(self):
        if self.nonPlayback:
            return

        if not xbmc.getCondVisibility('Player.HasMedia'):
            self.doClose()
            return

    def applyLook(self, kwargs):
        """The Modern (2027) theme's picker looks: menu (a screen's first pop-up, its rows actions), nested (a picker over
        another), beside_sidebar (a sidebar section's menu); hold_dim keeps the dim over the gap to what a choice opens
        next (kodigui.holdDialogDim())."""
        self.menu = bool(kwargs.get('menu'))
        self.holdDim = bool(kwargs.get('hold_dim'))
        if kwargs.get('nested'):
            self.setProperty('nested', '1')
        self._wantsBesideSidebar = bool(kwargs.get('beside_sidebar') and not kwargs.get('anchor'))
        if self._wantsBesideSidebar:
            if not (submenuStyle() == SUBMENU_CASCADE and OPEN_FLOATING_MENUS):
                self._besideSidebar = True
                self.setProperty('beside_sidebar', '1')

    def fitFrame(self, rows):
        """Size and position the Modern (2027) floating frame to fit rows (up to MAX_ROWS, then it scrolls)."""
        fitFloatingFrame(self, rows, self.optionsList, has_heading=bool(getattr(self, 'heading', None)))

    def _focusedDetailRowY(self, pos):
        list_top = getattr(self, '_listTop', None)
        if list_top is None:
            top_pad = util.vscalei(self.HEADER_HEIGHT if getattr(self, 'heading', None) else self.PAD_Y)
            list_top = util.vscalei(self.FRAME_TOP) + top_pad
        row_offset = max(0, pos)
        if len(self.options) > self.MAX_ROWS:
            if pos <= 0:
                row_offset = 0
            elif pos >= len(self.options) - 1:
                row_offset = self.MAX_ROWS - 1
            else:
                try:
                    vis = int(xbmc.getInfoLabel(f'Container({self.OPTIONS_LIST_ID}).Position'))
                    if 0 <= vis < self.MAX_ROWS:
                        row_offset = vis
                    else:
                        row_offset = min(row_offset, self.MAX_ROWS - 1)
                except (ValueError, TypeError):
                    row_offset = min(row_offset, self.MAX_ROWS - 1)
        else:
            row_offset = min(row_offset, max(0, len(self.options) - 1))
        return list_top + row_offset * self.ROW_HEIGHT

    def fitDetailCard(self):
        """Update and position the optional row-tracking side detail card (controls 320-324) beside the focused row."""
        if getattr(self, '_closing', False):
            return
        pos = getattr(self, 'lastSelectedItem', 0)
        option = self.options[pos] if isinstance(pos, int) and 0 <= pos < len(self.options) else ()
        props = option[3] if len(option) > 3 and isinstance(option[3], dict) else {}
        title = props.get('detail.title', '')
        tech = props.get('detail.tech', '')
        file_name = props.get('detail.file', '')
        key = (title, tech, file_name)
        prev_key = getattr(self, '_detailKey', None)

        if not title:
            if prev_key and prev_key[0]:
                self.setProperty('detail.title', '')
                self.setProperty('detail.tech', '')
                self.setProperty('detail.file', '')
            self._detailKey = key
            return

        if getattr(self, 'hasDetailCard', None) is None:
            self.hasDetailCard = False
            if getattr(self, 'hasFrame', False):
                try:
                    self.getControl(self.DETAIL_GROUP_ID)
                    self.hasDetailCard = True
                except (RuntimeError, SystemError):
                    pass

        if self.hasDetailCard:
            file_y = 72 if tech else 46
            if file_name:
                lines = max(
                    1,
                    min(util.wrappedLines(file_name, width=self.DETAIL_WRAP_CHARS), self.DETAIL_MAX_FILE_LINES),
                )
                # Use the skin's actual line height when font8 falls back to a taller font (e.g. Estuary's font10).
                line_h = skin_fonts.line_height('font8', self.DETAIL_LINE_HEIGHT)
                file_h = int(math.ceil(lines * line_h)) + 8
                card_h = file_y + file_h + 18
            else:
                file_h = 0
                card_h = 80 if tech else 56

            if (card_h, file_y, file_h) != getattr(self, '_detailSize', None):
                self._detailSize = (card_h, file_y, file_h)
                try:
                    scaled_h = util.vscalei(card_h)
                    self.getControl(self.DETAIL_BACKDROP_ID).setHeight(scaled_h)
                    self.getControl(self.DETAIL_BORDER_ID).setHeight(scaled_h)
                    self.getControl(self.DETAIL_SHADOW_ID).setHeight(scaled_h + util.vscalei(80))
                    if file_h:
                        file_ctrl = self.getControl(self.DETAIL_FILE_ID)
                        file_ctrl.setPosition(util.hscalei(20), util.vscalei(file_y))
                        file_ctrl.setHeight(util.vscale_text_h(file_h))
                except (RuntimeError, SystemError):
                    pass

            frame_rect = getattr(self, '_frameRect', None)
            detail_w = util.hscalei(self.DETAIL_WIDTH)
            detail_gap = util.hscalei(self.DETAIL_GAP)
            if frame_rect:
                panel_x, _, panel_w, _ = frame_rect
            else:
                panel_x, panel_w = util.hxi(self.FRAME_X - self.PAD_X), util.hscalei(self.PANEL_WIDTH)
            right_x = panel_x + panel_w + detail_gap
            max_right = util.hxi(1920 - 24) if util.NEEDS_H_SCALING else (1920 - 24)
            if right_x + detail_w <= max_right:
                card_x = right_x
            else:
                card_x = panel_x - detail_gap - detail_w
            target_y = self._focusedDetailRowY(pos)
            clamped = kodigui.clampMenuRect(card_x, target_y, detail_w, util.vscalei(card_h))
            if clamped != getattr(self, '_detailPos', None):
                self._detailPos = clamped
                try:
                    self.getControl(self.DETAIL_GROUP_ID).setPosition(clamped[0], clamped[1])
                except (RuntimeError, SystemError):
                    pass

        if key != prev_key:
            self._detailKey = key
            self.setProperty('detail.tech', tech)
            self.setProperty('detail.file', file_name)
            self.setProperty('detail.title', title)

    def _applyRefreshed(self, refreshed):
        if len(refreshed) >= 3:
            self.options, self.selectedIdx, self.heading = refreshed[0], refreshed[1], refreshed[2]
            self.setProperty('heading', self.heading or '')
        else:
            self.options, self.selectedIdx = refreshed
        self.lastSelectedItem = self.selectedIdx if self.selectedIdx is not None else 0

    def isGroup(self, pos):
        return 0 <= pos < len(self.options) and self.options[pos][0] is GROUP

    def setChoice(self):
        mli = self.optionsList.getSelectedItem()
        if not mli:
            return

        prev_pos = self.optionsList.getSelectedPosition()
        prev_option = self.options[prev_pos]
        choice = prev_option[0]
        if choice is GROUP:
            return  # a mouse's click on a heading row

        if self.onChoice:
            is_toggle = bool(
                len(prev_option) > 3 and isinstance(prev_option[3], dict) and prev_option[3].get('toggle')
            ) or (bool(mli.getProperty('toggle')) if hasattr(mli, 'getProperty') else False)
            refreshed = self.onChoice(choice)
            if refreshed is not None:
                self._applyRefreshed(refreshed)
                restore_toggle = (
                    is_toggle
                    and 0 <= prev_pos < len(self.options)
                    and self.options[prev_pos][0] == choice
                )
                self.showOptions(focus=not restore_toggle)
                if restore_toggle:
                    self.optionsList.setSelectedItemByPos(prev_pos)
                    self.lastSelectedItem = prev_pos
                    self.setFocusId(self.OPTIONS_LIST_ID)
                    self.fitDetailCard()
                return

        self.choice = choice
        if self.holdDim:
            kodigui.holdDialogDim()
        self.doClose()

    def showOptions(self, focus=True):
        self.optionsList.reset()
        self.optionsList.addItems(self.optionItems())
        self.fitFrame(len(self.options))
        if self.selectedIdx is not None:
            self.lastSelectedItem = self.selectedIdx
        elif not isinstance(getattr(self, 'lastSelectedItem', None), int) or self.lastSelectedItem >= len(self.options):
            self.lastSelectedItem = 0
        if focus:
            self.selectOption()

    def selectOption(self):
        if self.selectedIdx is not None:
            self.optionsList.selectItem(self.selectedIdx)

        self.setFocusId(self.OPTIONS_LIST_ID)
        self.fitDetailCard()

    def optionItems(self):
        """The options' rows. An option is (choice, title or (title, value)[, ticked[, its row's own properties - the
        Modern (2027) theme's 'more', 'toggle', 'checked', 'radio', 'divider', 'description']])."""
        items = []
        for option in self.options:
            ds, title1 = option[0], option[1]
            if ds is GROUP:
                item = kodigui.ManagedListItem(title1 or '', data_source=None)
                item.setProperty('group', '1')
                items.append(item)
                continue
            title2 = ''
            if isinstance(title1, (list, set, tuple)):
                title1, title2 = title1
            item = kodigui.ManagedListItem(title1, self.trim and plexnet.util.trimString(title2, limit=40) or title2,
                                           data_source=ds)
            if len(option) > 2:
                # its own tick, in a list of switches rather than one choice
                item.setProperty('current', '1' if option[2] else '')
            else:
                if self.radio:
                    item.setProperty('radio', '1')
                if (self.radio or len(self.options) > 1) and len(items) == self.selectedIdx:
                    item.setProperty('selected', '1')
            if self.menu:
                item.setProperty('menu', '1')
            for key, value in (option[3] if len(option) > 3 else {}).items():
                item.setProperty(key, value)
            items.append(item)
        return items


class WideSelectDialog(SelectDialog):
    """Wider (~480px) option picker for long Audio and Subtitles track titles in Modern (2027)."""
    xmlFile = 'script-plex-wide_select_dialog.xml'
    LIST_WIDTH = 456
    PANEL_WIDTH = 480
    FRAME_X = 1428


class SidebarMenuDialog(SelectDialog):
    """A section's menu beside the Modern (2027) theme's sidebar (HomeWindow._showSectionMenu()): the option picker without the
    zorder that keeps the others above the video player's OSD, so what its rows open over it (Manage Hubs, Kodi's
    folder browser) opens on top (script-plex-sidebar_menu.xml.tpl)."""
    xmlFile = 'script-plex-sidebar_menu.xml'


class UserMenuDialog(SelectDialog):
    """The Modern (2027) theme's compact user menu beside the sidebar (script-plex-user_menu.xml.tpl): no heading,
    panel left edge at 325 (list at 337) and top at 42."""
    xmlFile = 'script-plex-user_menu.xml'

    LIST_WIDTH = 300
    PANEL_WIDTH = 324
    HEADER_HEIGHT = 10
    FRAME_X = 337  # list left, 12 inside the panel's 325 left edge
    FRAME_TOP = 42


def showOptionsDialog(heading, options, non_playback=False, selected_idx=None, trim=True, on_choice=None, menu=False,
                      nested=False, beside_sidebar=False, hold_dim=False, user_menu=False, cls=None, anchor=None,
                      radio=False, neutral=None, wide=False, on_back=None, **kwargs):
    """Open an option picker dialog.

    user_menu: compact Modern (2027) user menu beside the sidebar.
    wide: wider (~480px) Modern (2027) picker for Audio/Subtitles track names (falls back to SelectDialog on PM4K).
    cls: a SelectDialog subclass (such as settings.SettingsPickerDialog or SidebarMenuDialog).
    """
    if cls is None:
        if user_menu:
            cls = UserMenuDialog
        elif wide and kodigui.themeShipsTemplates():
            cls = WideSelectDialog
        elif beside_sidebar and kodigui.themeShipsTemplates():
            cls = SidebarMenuDialog
        else:
            cls = SelectDialog
    w = cls.open(heading=heading, options=options, non_playback=non_playback, selected_idx=selected_idx,
                 trim=trim, on_choice=on_choice, on_back=on_back, menu=menu, nested=nested,
                 beside_sidebar=beside_sidebar, hold_dim=hold_dim, anchor=anchor, radio=radio,
                 neutral=neutral, **kwargs)
    try:
        choice = w.choice
    finally:
        unregisterFloatingMenu(w)
    del w
    util.garbageCollect()
    return choice
