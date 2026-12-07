# coding=utf-8
from __future__ import absolute_import

from kodi_six import xbmc
from kodi_six import xbmcgui

import plexnet
from lib import util
from lib.windows import kodigui

GROUP = object()  # an optionGroup() row's key


def optionGroup(title=''):
    """A heading row between groups of options (title, or blank), as an option of its own: never chosen, and focus
    passes over it, so never the first or last row."""
    return (GROUP, title)


class SelectDialog(kodigui.BaseDialog, util.CronReceiver):
    xmlFile = 'script-plex-settings_select_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    OPTIONS_LIST_ID = 100
    # the Modern (2027) theme's card frame (includes/option_card_frame.xml.tpl), sized to the options; PM4K's template has none
    FRAME_GROUP_ID = 200
    FRAME_BACKDROP_ID = 201
    FRAME_SHADOW_ID = 202
    ROW_HEIGHT = util.vscalei(61)  # the frame's row pitch (55 cards, 6 apart)
    FRAME_X = 1290  # the backdrop's right edge, 20 past the 600 list, at 1910
    FRAME_TOP = 103
    FRAME_HEIGHT = 876
    LIST_HEIGHT = 793  # 13 rows, then it scrolls
    hasFrame = None
    menu = False
    holdDim = False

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

    def onFirstInit(self):
        self.optionsList = kodigui.ManagedControlList(self, self.OPTIONS_LIST_ID, 8)
        self.setProperty('heading', self.heading)
        self.showOptions()
        util.CRON.registerReceiver(self)

    def onAction(self, action):
        try:
            if not xbmc.getCondVisibility('Player.HasMedia') and not self.nonPlayback:
                self.doClose()
                return
        except:
            util.ERROR()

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
        """The Modern (2027) frame's list as many rows high as there are, up to 13 (then it scrolls); no frame, nothing to do."""
        if self.hasFrame is None:
            self.hasFrame = False
            # only the Modern (2027) theme has the frame: PM4K's themes don't ask Kodi, which logs every miss
            if kodigui.themeShipsTemplates():
                try:
                    self.getControl(self.FRAME_GROUP_ID)
                    self.hasFrame = True
                except RuntimeError:
                    pass
        if not self.hasFrame:
            return
        header = util.vscalei(66)
        height = util.vscalei(self.FRAME_HEIGHT)
        self.optionsList.setHeight(min(rows * self.ROW_HEIGHT, util.vscalei(self.LIST_HEIGHT)))
        self.getControl(self.FRAME_BACKDROP_ID).setHeight(height)
        self.getControl(self.FRAME_SHADOW_ID).setHeight(height + util.vscalei(80))
        self.getControl(self.FRAME_GROUP_ID).setPosition(self.FRAME_X, util.vscalei(self.FRAME_TOP) + header)

    def isGroup(self, pos):
        return 0 <= pos < len(self.options) and self.options[pos][0] is GROUP

    def setChoice(self):
        mli = self.optionsList.getSelectedItem()
        if not mli:
            return

        choice = self.options[self.optionsList.getSelectedPosition()][0]
        if choice is GROUP:
            return  # a mouse's click on a heading row

        if self.onChoice:
            refreshed = self.onChoice(choice)
            if refreshed is not None:
                self.options, self.selectedIdx = refreshed
                self.showOptions()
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
        Modern (2027) theme's 'more' for one that opens more choices, a settings row's 'description']])."""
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
            elif len(self.options) > 1 and len(items) == self.selectedIdx:
                item.setProperty('selected', '1')  # the current choice, for a template to mark (the Modern (2027) theme ticks it)
            if self.menu:
                item.setProperty('menu', '1')
            for key, value in (option[3] if len(option) > 3 else {}).items():
                item.setProperty(key, value)
            items.append(item)
        return items


class SidebarMenuDialog(SelectDialog):
    """A section's menu beside the Modern (2027) theme's sidebar (HomeWindow._showSectionMenu()): the option picker without the
    zorder that keeps the others above the video player's OSD, so what its rows open over it (Manage Hubs, Kodi's
    folder browser) opens on top (script-plex-sidebar_menu.xml.tpl)."""
    xmlFile = 'script-plex-sidebar_menu.xml'

    def fitFrame(self, rows):
        super(SidebarMenuDialog, self).fitFrame(rows)
        if self.hasFrame:
            height = util.vscalei(83) + min(rows * self.ROW_HEIGHT, util.vscalei(self.LIST_HEIGHT))
            self.getControl(self.FRAME_BACKDROP_ID).setHeight(height)
            self.getControl(self.FRAME_SHADOW_ID).setHeight(height + util.vscalei(80))


class UserMenuDialog(SelectDialog):
    """The Modern (2027) theme's user menu, beside the sidebar (script-plex-user_menu.xml.tpl): the picker's cards in a frame of
    their own, with no heading, as tall as its options - its panel's top at 42, where PM4K's in-screen dropdown
    started, and the list at 345, beside the sidebar's rail."""
    xmlFile = 'script-plex-user_menu.xml'

    FRAME_X = 345  # the list's left, 20 inside the panel's
    FRAME_TOP = 42  # the panel's top
    PAD = 17  # panel above the first row and below the last (their cards 3 in: 20 to each)

    def fitFrame(self, rows):
        """The panel round the rows, up to the template's 13 (then it scrolls)."""
        listHeight = min(rows * self.ROW_HEIGHT, util.vscalei(self.LIST_HEIGHT))
        height = listHeight + util.vscalei(2 * self.PAD)
        self.optionsList.setHeight(listHeight)
        self.getControl(self.FRAME_BACKDROP_ID).setHeight(height)
        self.getControl(self.FRAME_SHADOW_ID).setHeight(height + util.vscalei(80))
        self.getControl(self.FRAME_GROUP_ID).setPosition(self.FRAME_X, util.vscalei(self.FRAME_TOP + self.PAD))


def showOptionsDialog(heading, options, non_playback=False, selected_idx=None, trim=True, on_choice=None, menu=False,
                      nested=False, beside_sidebar=False, hold_dim=False, user_menu=False, cls=None, **kwargs):
    """user_menu: the Modern (2027) theme's user menu (UserMenuDialog). cls: a SelectDialog of another kind to open (the Modern (2027)
    theme's settings pickers: settings.SettingsPickerDialog), kwargs any more of its own."""
    cls = cls or (UserMenuDialog if user_menu else SelectDialog)
    w = cls.open(heading=heading, options=options, non_playback=non_playback, selected_idx=selected_idx,
                 trim=trim, on_choice=on_choice, menu=menu, nested=nested, beside_sidebar=beside_sidebar,
                 hold_dim=hold_dim, **kwargs)
    choice = w.choice
    del w
    util.garbageCollect()
    return choice
