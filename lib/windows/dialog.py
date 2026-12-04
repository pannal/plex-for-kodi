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

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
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

        if self.roundRobin and action in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN) and \
                self.getFocusId() == self.OPTIONS_LIST_ID:
            to_pos = None
            last_index = self.optionsList.size() - 1

            if last_index > 0:
                if action == xbmcgui.ACTION_MOVE_UP and self.lastSelectedItem == 0 and self.optionsList.topHasFocus():
                    to_pos = last_index

                elif action == xbmcgui.ACTION_MOVE_DOWN and self.lastSelectedItem == last_index \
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

    def isGroup(self, pos):
        return 0 <= pos < len(self.options) and self.options[pos][0] is GROUP

    def firstOption(self):
        return next((i for i in range(len(self.options)) if not self.isGroup(i)), 0)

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
        self.doClose()

    def showOptions(self):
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
            items.append(item)

        self.optionsList.reset()
        self.optionsList.addItems(items)

        if self.selectedIdx is not None:
            self.optionsList.selectItem(self.selectedIdx)

        self.setFocusId(self.OPTIONS_LIST_ID)


def showOptionsDialog(heading, options, non_playback=False, selected_idx=None, trim=True, on_choice=None):
    w = SelectDialog.open(heading=heading, options=options, non_playback=non_playback, selected_idx=selected_idx,
                          trim=trim, on_choice=on_choice)
    choice = w.choice
    del w
    util.garbageCollect()
    return choice
