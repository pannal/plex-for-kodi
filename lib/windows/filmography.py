# -*- coding: utf-8 -*-
"""
The Modern (2027) theme's Filmography screen (Plex Uno's): every credit Discover has for a person, by type - a button per type
(Producer, Actor, Appearances...) with its count over a list of that type's credits, newest first, each marked when
it's in the selected server's library. Opened from the person screen's Filmography button
(person.PersonWindow.openFilmography()), with what it has fetched; it asks Discover itself without.
"""
from __future__ import absolute_import

from kodi_six import xbmcgui
from plexnet import plexapp

from lib import backgroundthread
from lib import util
from lib.util import T
from . import kodigui
from . import person
from . import windowutils


class FilmographyWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin):
    xmlFile = 'script-plex-filmography.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    # one per credit type Discover has for the person (Stan Lee has six), 911-918
    TYPE_BUTTON_IDS = tuple(range(911, 919))
    CREDIT_LIST_ID = 101
    PLAYER_STATUS_BUTTON_ID = 204

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        self.role = kwargs.get('role')
        # [(type, title, [person.DiscoverItem])], and the guids in the selected server's library
        self.initialGroups = kwargs.get('groups')
        self.present = set(kwargs.get('present') or ())
        self.groups = []
        self.creditType = None
        self.creditList = None
        self.server = plexapp.SERVERMANAGER.selectedServer
        self.tasks = backgroundthread.Tasks()

    def onFirstInit(self):
        self.setupSidebar()
        self.creditList = kodigui.ManagedControlList(self, self.CREDIT_LIST_ID, 8)
        # no art, and no colours of a person's own: the neutral colour panel, as the person screen's
        self.setNeutralPanel()
        self.setProperty('person.name', self.role.tag or '')
        if self.initialGroups is not None:
            self.onCredits(self.initialGroups)
            return
        self.setProperty('loading', '1')
        task = person.DiscoverCreditsTask(self.role, self.server, self.onDiscoverCredits, titled=True)
        self.tasks.add(task)
        backgroundthread.BGThreader.addTask(task)

    def onDiscoverCredits(self, groups, library_guids):
        self.present = set(library_guids or ())
        self.onCredits(groups)

    def onAction(self, action):
        if self.backFromSidebar(action):
            return
        try:
            if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                if not self.backToFirst():
                    self.doClose()
                return
        except Exception:
            util.ERROR()
        kodigui.ControlledWindow.onAction(self, action)

    def backToFirst(self):
        """Back down the list goes to its first credit before it leaves the screen."""
        if self.creditList is None or self.getFocusId() != self.CREDIT_LIST_ID:
            return False
        if not self.creditList.getSelectedPos():
            return False
        self.creditList.setSelectedItemByPos(0)
        return True

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID in self.TYPE_BUTTON_IDS:
            self.typeClicked(self.TYPE_BUTTON_IDS.index(controlID))
        elif controlID == self.CREDIT_LIST_ID:
            self.creditClicked()

    def onFocus(self, controlID):
        self.trackSidebarFocus(controlID)

    def doClose(self, **kw):
        self.tasks.kill()
        kodigui.ControlledWindow.doClose(self)

    def onCredits(self, groups):
        """A type button each, labelled with Discover's name for it and its count, and the first type's list."""
        self.groups = list(groups or ())[:len(self.TYPE_BUTTON_IDS)]
        self.setProperty('loading', '')
        self.setBoolProperty('no.credits', not self.groups)
        if not self.groups:
            return
        self.showType(0)

    def typeClicked(self, index):
        if index < len(self.groups) and self.groups[index][0] != self.creditType:
            self.showType(index)

    def showType(self, index):
        group_type, _title, items = self.groups[index]
        self.creditType = group_type
        self.labelTypeButtons(index)
        self.creditList.reset()
        self.creditList.addItems([self.createListItem(item) for item in items])

    def labelTypeButtons(self, current):
        """"Producer (126)", the type shown in the sidebar's active orange; '' hides a button with no type."""
        for i in range(len(self.TYPE_BUTTON_IDS)):
            label = ''
            if i < len(self.groups):
                label = u'{0} ({1})'.format(self.groups[i][1], len(self.groups[i][2]))
                if i == current:
                    label = u'[COLOR FFE5A00D]{0}[/COLOR]'.format(label)
            self.setProperty('type.{0}.label'.format(i), label)

    def createListItem(self, item):
        """A credit's row: the year, the title, "as" its role where it has one, and the server when it's there."""
        label = item.title
        if item.role:
            label = u'{0}  [COLOR AAFFFFFF]{1}[/COLOR]'.format(label, T(35161, 'as {0}').format(item.role))
        mli = kodigui.ManagedListItem(label, data_source=item)
        mli.setProperty('year', item.year if item.year not in ('', '0', 'None') else '')
        if item.guid in self.present and self.server is not None:
            mli.setProperty('server', T(35162, 'On {0}').format(self.server.name))
        return mli

    def creditClicked(self):
        """From the library when it's there, else from Discover (person.openDiscoverCredit())."""
        mli = self.creditList.getSelectedItem()
        if not mli or not mli.dataSource:
            return
        person.openDiscoverCredit(self, mli.dataSource, mli.dataSource.guid in self.present)
