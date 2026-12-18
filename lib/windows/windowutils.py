from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import util
from lib.util import T
from . import dropdown
from . import kodigui
from . import opener

HOME = None
_restartingForSkinReload = False


def restartAfterSkinReload(reason):
    """Closes Home with its closeOption at "restart": the add-on runs again from a clean state. For a skin reload with
    us open, noticed either by the monitor (GUI.OnSkinLoaded: Kodi 22) or by a window finding its controls rebuilt
    (kodigui.XMLBase.onInit(), stock Kodi 21). Only the first one to notice restarts."""
    global _restartingForSkinReload
    if _restartingForSkinReload or HOME is None:
        return
    _restartingForSkinReload = True
    util.LOG("Skin reload: restarting the addon ({0})", reason)
    HOME.closeOption = "restart"
    HOME.doClose()

# The Modern (2027) theme's sidebar (includes/sidebar.xml.tpl) on a screen other than Home; Home's own sidebar uses its section
# list and its server and user buttons (101, 201, 202)
SIDEBAR_GROUP_ID = 9000
SIDEBAR_LIST_ID = 9001
SIDEBAR_USER_BUTTON_ID = 9002
SIDEBAR_SERVER_BUTTON_ID = 9003
SEARCH_ENTRY = 'search'  # sidebarSectionKey() of a screen that is Search
# The user menu's options a screen other than Home runs where it is (SidebarMixin.showSidebarUserMenu()): each opens a
# dialog over it, or nothing. The rest close the screens back to Home, which runs them (home.py doUserOption()): they
# sign out, switch user or server, restart, leave, or play (Watch together's player opens over Home).
USER_OPTIONS_IN_PLACE = ('settings', 'refresh_users', 'local_users')
SIDEBAR_ICONS = ('movie', 'show', 'artist', 'photo', 'playlists', 'watchlist')
SIDEBAR_USER_PROPERTIES = ('user.name', 'user.avatar', 'user.avatar.letter', 'server.name', 'server.icon',
                           'server.iconmod')
_SIDEBAR_FOCUS = ['']  # script.plex.sidebar_focus as last written: one global property for every window


class GoHomeMixin():
    def goHome(self, section=None, with_root=False):
        HOME.go_root = with_root

        if section:
            self.closeWithCommand('HOME:{0}'.format(section))
        else:
            self.closeWithCommand('HOME')

        HOME.show()

    def goRecommended(self, section_key, focus_sidebar=False):
        if focus_sidebar:
            # Kodi restores Home's old native sidebar cursor as it reactivates.
            HOME.go_root = False
            HOME._goRootHoldUntil = 0
            HOME._sidebarReturnSection = section_key
        else:
            HOME.selectRecommended(section_key)
        self.closeWithCommand('HOME')
        HOME.show()

    def goHomeRoot(self, *args, **kwargs):
        HOME.go_root = True
        self.closeWithCommand('HOME')
        HOME.show()


def hasControl(window, control_id):
    """Whether the window's template has the control: how a screen finds out which theme's layout it has. The controls
    asked about are the Modern (2027) theme's: under a theme without templates of its own, Kodi isn't asked (it logs every
    miss)."""
    if not kodigui.themeShipsTemplates():
        return False
    try:
        window.getControl(control_id)
    except RuntimeError:
        return False
    return True


def prepareSeasonTabPages(items):
    """Prepare the seven labels around each page once. Kodi can then wrap without animating the text."""
    count = len(items)
    labels = [item.getLabel() for item in items]
    active = next((i for i, item in enumerate(items) if item.getProperty('current')), -1)
    for index, item in enumerate(items):
        start = min(index // 7 * 7, max(0, count - 7))
        item.setProperty('tab.focus', str(index - start))
        item.setProperty('tab.active', str(active - start))
        item.setBoolProperty('tab.before', start > 0)
        item.setBoolProperty('tab.after', start + 7 < count)
        for slot, label in enumerate(labels[start:start + 7]):
            item.setProperty('tab.label.{}'.format(slot), label)
            item.setProperty('tab.index.{}'.format(slot), str(start + slot))


def restoreActiveTabOnLeave(tabs, tab_id, previous, focus):
    """Park the native cursor on the open tab when focus leaves the header."""
    # The visible, auto-width mouse buttons mirror the native list (tab_layout.xml.tpl).
    buttons = range(7400, 7407)
    if tabs is None or (previous != tab_id and previous not in buttons) or focus == tab_id or focus in buttons:
        return False
    selected = tabs.getSelectedItem()
    if selected is None or not selected.getProperty('current'):
        for position, tab in enumerate(tabs):
            if tab.getProperty('current'):
                tabs.selectItem(position)
                break
    return True


def setSidebarFocus(value):
    """script.plex.sidebar_focus, which the sidebar's rows read (includes/sidebar.xml.tpl): "list" while its list has
    focus, "other" while one of its buttons has, else empty. A global property, as a list row's controls have no window
    of their own to ask; written only when it changes."""
    if value != _SIDEBAR_FOCUS[0]:
        _SIDEBAR_FOCUS[0] = value
        util.setGlobalProperty('sidebar_focus', value)


def librarySectionKey(item):
    """The key of the library an item is in, as Home's section list has it; None when it isn't known."""
    key = getattr(item, 'librarySectionID', None)
    return str(key) if key else None


class SidebarMixin(object):
    """The Modern (2027) theme's sidebar on a screen other than Home: Search, Home and the sections Home's section list shows,
    in its order, the screen's own one marked active. A click goes back to Home on that section, which swaps its rows
    in place: no screen is stacked for it. The user button opens Home's user menu over this screen
    (showSidebarUserMenu()), the server button goes back to Home's server list. A screen whose template has no sidebar
    (PM4K's own) does none of this."""
    sidebarList = None
    _previousSidebarFocus = None

    def sidebarSectionKey(self):
        """The key of the section this screen shows, marked active in the sidebar; SEARCH_ENTRY for Search; or None."""
        return None

    def setupSidebar(self):
        """In onFirstInit(): fill the sidebar if the template has one. False when it hasn't."""
        if not hasControl(self, SIDEBAR_LIST_ID):
            return False
        setSidebarFocus('')
        self.sidebarList = kodigui.ManagedControlList(self, SIDEBAR_LIST_ID, 12)
        self.buildSidebar()
        if HOME:
            for key in SIDEBAR_USER_PROPERTIES:
                self.setProperty(key, HOME.getProperty(key))
        return True

    def buildSidebar(self):
        from . import home
        self._sidebarRevision = getattr(HOME, 'sidebarRevision', 0)
        active = self.sidebarSectionKey()
        search = kodigui.ManagedListItem(T(32431, 'Search'), iconImage='script.plex/buttons/search.png')
        search.setProperty('is.search', '1')
        search.setProperty('item', '1')
        if active == SEARCH_ENTRY:
            search.setProperty('is.active', '1')
        items = [search]
        for mli in (HOME.sectionList if HOME else ()):
            section = mli.dataSource
            if section is None:
                continue
            if section is home.home_section:
                item = section.createListItem()
            else:
                kind = 'playlists' if section is home.playlists_section else \
                    'watchlist' if section is home.watchlist_section else getattr(section, 'type', '')
                icon = 'script.plex/home/type/{0}.png'.format(kind if kind in SIDEBAR_ICONS else 'home')
                item = kodigui.ManagedListItem(section.title, iconImage=icon, data_source=section)
                item.setProperty('item', '1')
                # Home's path-mapping dots (home.py showSections() and its share probe): mapped, and the share down
                for key in ('is.mapped', 'is.mapped.broken'):
                    item.setProperty(key, mli.getProperty(key))
            if active not in (None, SEARCH_ENTRY) and getattr(section, 'key', None) == active:
                item.setProperty('is.active', '1')
            items.append(item)
        self.sidebarList.reset()
        self.sidebarList.addItems(items)
        pos = next((i for i, item in enumerate(items) if item.getProperty('is.active')), None)
        if pos is not None:
            self.sidebarList.selectItem(pos)

    def sidebarClicked(self, controlID):
        """In onClick(): True when the click was the sidebar's, and handled."""
        if controlID == SIDEBAR_LIST_ID and self.sidebarList:
            mli = self.sidebarList.getSelectedItem()
            if mli:
                if mli.getProperty('is.search'):
                    self.searchButtonClicked()
                elif mli.getProperty('is.home'):
                    self.goHomeRoot()
                else:
                    self.goRecommended(mli.dataSource.key, focus_sidebar=True)
            return True
        if controlID == SIDEBAR_USER_BUTTON_ID:
            self.showSidebarUserMenu()
            return True
        if controlID == SIDEBAR_SERVER_BUTTON_ID:
            self.goHome('@server')
            return True
        return False

    def showSidebarUserMenu(self):
        """The user button: Home's user menu, the options of the server type on, over this screen. Back from it leaves
        the screen as it was; an option of USER_OPTIONS_IN_PLACE runs here, the rest on Home ('HOME:@user:<option>')."""
        from . import dialog

        handled_in_cascade = []
        if dialog.submenuStyle() == dialog.SUBMENU_CASCADE:
            def on_cascade_choice(option):
                if option not in ('settings', 'local_users'):
                    return None
                if option == 'settings':
                    from . import settings
                    go_home = settings.openWindow() == 'HOME'
                    if HOME._applyTheme or go_home:
                        handled_in_cascade.append('go_home')
                        return None
                else:
                    from lib import localmode
                    localmode.seedUsersFromServer(reselect=True)
                if dialog.submenuStyle() != dialog.SUBMENU_CASCADE:
                    handled_in_cascade.append('done')
                    return None
                rows = HOME._userMenuRows()
                idx = next((i for i, r in enumerate(rows) if r[0] == option), 0)
                return rows, idx

            choice = HOME.pickUserOption(on_choice=on_cascade_choice)
            if 'go_home' in handled_in_cascade:
                self.goHomeRoot()
                return
            if 'done' in handled_in_cascade:
                return
        else:
            choice = HOME.pickUserOption()

        if not choice:
            return
        if choice not in USER_OPTIONS_IN_PLACE:
            self.goHome('@user:{0}'.format(choice))
            return
        if choice == 'settings':
            from . import settings
            go_home = settings.openWindow() == 'HOME'
            if HOME._applyTheme or go_home:
                # a new theme: Home draws the screens again in it (HomeWindow.onReInit())
                self.goHomeRoot()
        elif choice == 'refresh_users':
            from plexnet import plexapp
            plexapp.ACCOUNT.updateHomeUsers(refreshSubscription=True)
        else:
            from lib import localmode
            localmode.seedUsersFromServer(reselect=True)

    def showPlayChoices(self, *, in_progress=False, shuffle=False, streams=False, multiple=False, play=None):
        """play: (label, callback) entries for the Play and Resume ones, for a screen without Resume and Restart buttons"""
        if play:
            choices = list(play)
        elif in_progress:
            choices = [(T(32316, 'Resume'), lambda: self.onClick(self.RESUME_BUTTON_ID)),
                       (T(32317, 'Play from beginning'), lambda: self.onClick(self.RESTART_BUTTON_ID))]
        else:
            choices = [(T(33020, 'Play'), lambda: self.onClick(self.PLAY_BUTTON_ID))]
        if shuffle:
            choices.append((T(32935, 'Shuffle'), lambda: self.onClick(self.SHUFFLE_BUTTON_ID)))
        if multiple:
            choices.append((T(32450, 'Choose Version'), self.mediaButtonClicked))
        if streams:
            choices.append((T(35060, 'Media settings'), self.settingsButtonClicked))
        choice = dropdown.showDetailMenu([{'key': key, 'display': label} for key, (label, _) in enumerate(choices)],
                                         heading=T(33020, 'Play'))
        if choice:
            choices[choice['key']][1]()

    def backFromSidebar(self, action):
        if action not in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU) or self.sidebarList is None:
            return False
        if self.getFocusId() not in (SIDEBAR_LIST_ID, SIDEBAR_USER_BUTTON_ID, SIDEBAR_SERVER_BUTTON_ID):
            return False
        self.goHomeRoot()
        return True

    def sidebarHasFocus(self, controlID):
        return self.sidebarList is not None and controlID in (
            SIDEBAR_GROUP_ID, SIDEBAR_LIST_ID, SIDEBAR_USER_BUTTON_ID, SIDEBAR_SERVER_BUTTON_ID)

    def trackSidebarFocus(self, controlID):
        """In onFocus(), first: tells the sidebar's rows where focus is (setSidebarFocus())."""
        if controlID == SIDEBAR_LIST_ID:
            if self.sidebarList is not None and self._sidebarRevision != getattr(HOME, 'sidebarRevision', 0):
                self.buildSidebar()
            if self.sidebarList:
                if self._previousSidebarFocus == SIDEBAR_SERVER_BUTTON_ID:
                    self.sidebarList.selectItem(self.sidebarList.size() - 1)
                elif self._previousSidebarFocus == SIDEBAR_USER_BUTTON_ID:
                    self.sidebarList.selectItem(0)
            setSidebarFocus('list')
        elif controlID in (SIDEBAR_GROUP_ID, SIDEBAR_USER_BUTTON_ID, SIDEBAR_SERVER_BUTTON_ID):
            setSidebarFocus('other')
        else:
            setSidebarFocus('')
        self._previousSidebarFocus = controlID


# The Modern (2027) theme's button over a screen's summary box, which opens the whole summary (UtilMixin.setupSummary())
SUMMARY_BUTTON_ID = 350


class UtilMixin(GoHomeMixin):
    _rowFocused = False
    hasSummaryButton = False
    _summaryText = ''

    def setupSummary(self):
        """The Modern (2027) theme's summary button over the summary box (350): the box then shows the summary cut to fit, the
        button opens the whole of it (showFullSummary())."""
        self.hasSummaryButton = hasControl(self, SUMMARY_BUTTON_ID)

    def setSummary(self, text):
        self._summaryText = text or ''
        self.setProperty('summary', util.summaryForBox(text) if self.hasSummaryButton else self._summaryText)

    def showFullSummary(self, title):
        from . import info
        info.showSummary(title, self._summaryText)

    def __init__(self):
        self.exitCommand = None

    def setRowFocused(self, focused):
        """row.focused: focus is down in the screen's rows, which the Modern (2027) theme dims the backdrop behind. Written only
        when it changes."""
        if focused != self._rowFocused:
            self._rowFocused = focused
            self.setProperty('row.focused', focused and '1' or '')

    def openItem(self, obj, **kwargs):
        self.processCommand(opener.open(obj, **kwargs))

    def openWindow(self, window_class, **kwargs):
        self.processCommand(opener.handleOpen(window_class, **kwargs))

    def processCommand(self, command):
        if command and command.startswith('HOME'):
            self.exitCommand = command
            self.doClose()
        elif command and command == "NODATA":
            raise util.NoDataException

    def closeWithCommand(self, command):
        self.exitCommand = command
        self.doClose()

    def showAudioPlayer(self, **kwargs):
        from . import musicplayer
        self.processCommand(opener.handleOpen(musicplayer.MusicPlayerWindow, **kwargs))

    def getNextShowEp(self, pl, items, title):
        revitems = list(reversed(items))
        in_progress = [i for i in revitems if i.get('viewOffset').asInt()]
        if in_progress:
            n = in_progress[0]
            pl.setCurrent(n)

            if not util.getSetting('assume_resume'):
                choice = dropdown.showDropdown(
                    options=[
                        {'key': 'resume', 'display': T(32429, 'Resume from {0}').format(
                            util.timeDisplay(n.viewOffset.asInt()).lstrip('0').lstrip(':'))},
                        {'key': 'play', 'display': T(32317, 'Play from beginning')}
                    ],
                    pos=(660, 441),
                    set_dropdown_prop=False,
                    header=u'{0} - {1} \u2022 {2}'.format(title,
                                                          T(32310, 'S').format(n.parentIndex),
                                                          T(32311, 'E').format(n.index))
                )

                if not choice:
                    return None

                if choice['key'] == 'resume':
                    return True
            else:
                return True
            return False

        watched = False
        for (k, i) in enumerate(revitems):
            if watched:
                try:
                    pl.setCurrent(revitems[k-2])
                    return False
                except IndexError:
                    break
            if i.get('viewCount').asInt() > 0:
                watched = True

        non_special = [i for i in revitems if i.get('parentIndex').asInt() and i.get('viewCount').asInt() == 0]
        use = items[0]
        if non_special:
            use = non_special[-1]
        pl.setCurrent(use)
        return False



def shutdownHome():
    global HOME
    if HOME:
        HOME.shutdown()
    del HOME
    HOME = None
