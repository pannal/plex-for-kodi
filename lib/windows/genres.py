# coding=utf-8
from __future__ import absolute_import

from plexnet import plexobjects

from lib import util
from lib.util import T
from . import kodigui
from . import opener
from . import search
from . import windowutils


class GenreBrowserWindow(kodigui.ControlledWindow, windowutils.UtilMixin, windowutils.SidebarMixin):
    xmlFile = 'script-plex-genres.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    GENRE_PANEL_ID = 101

    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202
    PLAYER_STATUS_BUTTON_ID = 204
    tabList = None
    TAB_LIST_ID = 320

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        self.section = kwargs.get('section')
        self.exitCommand = None

    def onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.setupSectionTabs()
        self.genreListControl = kodigui.ManagedControlList(self, self.GENRE_PANEL_ID, 5)
        self.setProperty('screen.title', u'{0} \u00b7 {1}'.format(
            self.section.title.upper(), T(34102, 'Categories').upper()
        ))
        self.fillGenres()
        self.setBoolProperty('initialized', True)
        self.setFocusId(self.TAB_LIST_ID if self.tabList and not self.genreListControl else self.GENRE_PANEL_ID)

    def fillGenres(self):
        if self.section.key.startswith('/'):
            path = '{0}/categories'.format(self.section.key)
        else:
            path = '/library/sections/{0}/categories'.format(self.section.key)

        categories = plexobjects.listItems(self.section.server, path, bytag=True)
        if not categories:
            return

        items = []
        for cat in categories:
            mli = kodigui.ManagedListItem(str(cat.title))
            mli.dataSource = cat
            if cat.__dict__.get('thumb'):
                mli.setThumbnailImage(cat.thumb.asURL(includeToken=True))
            items.append(mli)

        self.genreListControl.addItems(items)
        self.setProperty('items.count', str(len(items)))

    def doClose(self, **kw):
        kodigui.ControlledWindow.doClose(self)

    def sidebarSectionKey(self):
        return self.section.key

    def setupSectionTabs(self):
        from . import library
        if windowutils.hasControl(self, self.TAB_LIST_ID):
            modes = library.sectionTabModes(self.section)
            self.setBoolProperty('hide.section_tabs', not modes)
            if modes:
                self.tabList = kodigui.ManagedControlList(self, self.TAB_LIST_ID, 5)
                library.fillSectionTabs(self.tabList, self.section, modes, 'categories')

    def sectionTabClicked(self):
        item = self.tabList and self.tabList.getSelectedItem()
        if item:
            mode = item.getProperty('content.mode')
            if mode == 'recommended':
                self.goRecommended(self.section.key)
            elif mode in ('library', 'collections'):
                self.closeWithCommand(mode)

    def searchButtonClicked(self):
        self.processCommand(search.dialog(self, section_id=self.section.key))

    def onFocus(self, controlID):
        windowutils.restoreActiveTabOnLeave(self.tabList, self.TAB_LIST_ID, self._previousSidebarFocus, controlID)
        self.trackSidebarFocus(controlID)

    def onAction(self, action):
        if not self.backFromSidebar(action):
            super(GenreBrowserWindow, self).onAction(action)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID == self.TAB_LIST_ID:
            self.sectionTabClicked()
        elif controlID == self.GENRE_PANEL_ID:
            self.genreClicked()

    def genreClicked(self):
        mli = self.genreListControl.getSelectedItem()
        if not mli or not mli.dataSource:
            return
        cat = mli.dataSource
        # key is e.g. "/library/sections/2/all?genre=5" — extract the numeric genre ID
        key_str = str(cat.key)
        genre_id = key_str.split('genre=')[-1].split('&')[0] if 'genre=' in key_str else key_str
        filter_ = {'type': 'genre', 'display': T(32379, 'Genre'), 'sub': {'val': genre_id, 'display': str(cat.title)}}
        if not self.tabList:
            self.processCommand(opener.sectionClicked(self.section, filter_=filter_))
            return
        result = opener.sectionClicked(self.section, filter_=filter_, from_categories=True)
        if result in ('library', 'collections'):
            self.closeWithCommand(result)
        else:
            self.processCommand(result)
