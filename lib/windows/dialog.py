# coding=utf-8
from __future__ import absolute_import

from kodi_six import xbmc
from kodi_six import xbmcgui

import plexnet
from lib import menu_colors
from lib import util
from lib.windows import kodigui

GROUP = object()  # an optionGroup() row's key


def optionGroup(title=''):
    """A heading row between groups of options (title, or blank), as an option of its own: never chosen, and focus
    passes over it, so never the first or last row."""
    return (GROUP, title)


def _anchoredPanelOrigin(anchor, panel_w, panel_h):
    """Resolve an anchor tuple (x, y) or (x, y, align) into a viewport-clamped (x, y) panel top-left."""
    if len(anchor) >= 3:
        ax, ay, align = anchor[0], anchor[1], anchor[2]
    else:
        ax, ay, align = anchor[0], anchor[1], 'top-left'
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

    list_height = min(rows * window.ROW_HEIGHT, util.vscalei(window.LIST_HEIGHT))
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
        backdrop.setPosition(-window.PAD_X, -top_pad)
        if border is not None:
            border.setPosition(-window.PAD_X, -top_pad)
        shadow.setPosition(-(window.PAD_X + 40), -top_pad - util.vscalei(40))

    anchor = getattr(window, 'anchor', None)
    if anchor:
        clamped_x, clamped_y = _anchoredPanelOrigin(anchor, window.PANEL_WIDTH, panel_height)
        group_x = clamped_x + window.PAD_X
        group_y = clamped_y + top_pad
    else:
        group_x = window.FRAME_X
        group_y = util.vscalei(window.FRAME_TOP) + top_pad

    window.getControl(window.FRAME_GROUP_ID).setPosition(group_x, group_y)
    return True


class FloatingMenuFrameMixin(object):
    """Shared slim floating frame geometry constants for Modern (2027) option/settings dialogs."""
    FRAME_GROUP_ID = 200
    FRAME_BACKDROP_ID = 201
    FRAME_SHADOW_ID = 202
    FRAME_BORDER_ID = 203
    ROW_HEIGHT = util.vscalei(52)
    MAX_ROWS = 12
    LIST_HEIGHT = 624  # 12 rows of 52, then it scrolls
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
    """Handle Left (close from list) and Right (open submenu on 'more' row) for floating menus."""
    if window.getFocusId() != list_id:
        return False
    if action == xbmcgui.ACTION_MOVE_LEFT:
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
    menu = False
    holdDim = False
    radio = False
    neutralPalette = None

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
        # on_choice(key): new (options, selected_idx) to show in place of these, or None to close on key
        self.onChoice = kwargs.get('on_choice')
        self.anchor = kwargs.get('anchor')
        self.radio = bool(kwargs.get('radio'))
        neutral = kwargs.get('neutral')
        self.neutralPalette = (not self.nonPlayback) if neutral is None else bool(neutral)

    def applyMenuPalette(self, neutral=None):
        """Apply GPU tinting properties (menu.*) onto this dialog."""
        use_neutral = self.neutralPalette if neutral is None else bool(neutral)
        return menu_colors.apply_palette(self, neutral=use_neutral)

    def onFirstInit(self):
        self.optionsList = kodigui.ManagedControlList(self, self.OPTIONS_LIST_ID, 8)
        self.applyMenuPalette()
        self.setProperty('heading', self.heading or '')
        self.showOptions()
        util.CRON.registerReceiver(self)

    def onAction(self, action):
        try:
            if not xbmc.getCondVisibility('Player.HasMedia') and not self.nonPlayback:
                self.doClose()
                return
        except Exception:
            util.ERROR()

        if handleFloatingMenuAction(self, action, self.OPTIONS_LIST_ID, 'optionsList', 'setChoice'):
            return

        # Focus is tracked on every move, rounding from one end to the other only with roundRobin: a picker's
        # description (SettingsPickerDialog) follows lastSelectedItem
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
                    return

                self.lastSelectedItem = self.optionsList.control.getSelectedPosition()

        kodigui.BaseDialog.onAction(self, action)

    def onClick(self, controlID):
        if controlID == self.OPTIONS_LIST_ID:
            self.setChoice()

    def onClosed(self):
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
        if kwargs.get('beside_sidebar'):
            self.setProperty('beside_sidebar', '1')

    def fitFrame(self, rows):
        """Size and position the Modern (2027) floating frame to fit rows (up to MAX_ROWS, then it scrolls)."""
        fitFloatingFrame(self, rows, self.optionsList, has_heading=bool(getattr(self, 'heading', None)))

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
                self.options, self.selectedIdx = refreshed
                self.showOptions()
                if (is_toggle
                        and 0 <= prev_pos < len(self.options)
                        and self.options[prev_pos][0] == choice):
                    self.optionsList.setSelectedItemByPos(prev_pos)
                    self.lastSelectedItem = prev_pos
                return

        self.choice = choice
        if self.holdDim:
            kodigui.holdDialogDim()
        self.doClose()

    def showOptions(self):
        self.optionsList.reset()
        self.optionsList.addItems(self.optionItems())
        self.fitFrame(len(self.options))
        self.selectOption()

    def selectOption(self):
        if self.selectedIdx is not None:
            self.optionsList.selectItem(self.selectedIdx)

        self.setFocusId(self.OPTIONS_LIST_ID)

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
                      radio=False, neutral=None, wide=False, **kwargs):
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
        else:
            cls = SelectDialog
    w = cls.open(heading=heading, options=options, non_playback=non_playback, selected_idx=selected_idx,
                 trim=trim, on_choice=on_choice, menu=menu, nested=nested, beside_sidebar=beside_sidebar,
                 hold_dim=hold_dim, anchor=anchor, radio=radio, neutral=neutral, **kwargs)
    choice = w.choice
    del w
    util.garbageCollect()
    return choice
