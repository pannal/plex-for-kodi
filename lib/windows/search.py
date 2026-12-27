from __future__ import absolute_import

import json
import re
import threading
import time
import unicodedata
from contextlib import nullcontext

from kodi_six import xbmcgui, xbmc
from plexnet import plexapp, plexobjects, versions

from lib import util, version_groups
from lib.util import T
from lib.kodijsonrpc import rpc
from . import copies
from . import kodigui
from . import opener
from . import optionsdialog
from . import windowutils
from .mixins.spoilers import SpoilersMixin


class HistoryItem(object):
    TYPE = 'history'

    def __init__(self, query, is_clear=False):
        self.query = query
        self.title = query
        self.is_clear = is_clear


class SearchDialog(kodigui.BaseDialog, windowutils.UtilMixin, windowutils.SidebarMixin, SpoilersMixin):
    xmlFile = 'script-plex-search.xml'
    HAS_PANEL = True
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    LETTERS = 'abcdefghijklmnopqrstuvwxyz0123456789 '
    SECTION_BUTTONS = {
        901: 'all',
        902: 'movie',
        903: 'show',
        904: 'artist',
        905: 'photo',
        # the Modern (2027) theme's type buttons
        911: 'all',
        912: 'movie',
        913: 'show',
        914: 'artist',
        915: 'photo',
        916: 'people',
    }
    # the result types each type button shows
    SECTION_TYPES = {
        'movie': ('movie',),
        'show': ('show', 'season', 'episode'),
        'artist': ('artist', 'album', 'track'),
        'photo': ('photo', 'photodirectory'),
        'people': ('actor', 'director'),
    }

    EDIT_CONTROL_ID = 650
    BUTTON_A_ID = 1001
    SEARCH_HUB_COUNT = 12  # must match core.search_hub_count in lib/templating/context.py
    HISTORY_LIST_ID = 2050
    MAX_HISTORY_ITEMS = 10

    HUBMAP = {
        'track': {'type': 'square'},
        'episode': {'type': 'ar16x9'},
        'movie': {'type': 'poster'},
        'show': {'type': 'poster'},
        'artist': {'type': 'square'},
        'album': {'type': 'square'},
        'photoalbum': {'type': 'square'},
        'photo': {'type': 'square'},
        'actor': {'type': 'circle'},
        'director': {'type': 'circle'},
        'genre': {'type': 'circle'},
        'playlist': {'type': 'square'},
    }

    SECTION_TYPE_MAP = {
        '1': {'thumb': 'script.plex/section_type/movie.png'},  # Movie
        '2': {'thumb': 'script.plex/section_type/show.png'},  # Show
        '3': {'thumb': 'script.plex/section_type/show.png'},  # Season
        '4': {'thumb': 'script.plex/section_type/show.png'},  # Episode
        '8': {'thumb': 'script.plex/section_type/music.png'},  # Artist
        '9': {'thumb': 'script.plex/section_type/music.png'},  # Album
        '10': {'thumb': 'script.plex/section_type/music.png'},  # Track
    }

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        # episodes' titles and stills in the Modern (2027) theme's grid (episodeSpoilers())
        SpoilersMixin.__init__(self)
        self.parentWindow = kwargs.get('parent_window')
        self.sectionID = kwargs.get('section_id')
        self.resultsThread = None
        self._resultsLock = threading.Lock()
        self._searchRequest = None
        self.isActive = True
        self.useKodiKbd = util.getSetting('search_use_kodi_kbd')

    def sidebarSectionKey(self):
        return windowutils.SEARCH_ENTRY

    def searchButtonClicked(self):
        pass  # the sidebar's Search entry, on Search already

    def closeWithCommand(self, command):
        """The sidebar's way back to Home (windowutils.GoHomeMixin): dialog() stops waiting, and hands the command to the
        screen beneath, which passes it on to Home as any screen's sidebar does (an option from the user menu, say)."""
        self.isActive = False
        windowutils.UtilMixin.closeWithCommand(self, command)

    def onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        # no item to take colours from: the Modern (2027) theme's neutral colour panel
        self.setNeutralPanel()
        self.hubControls = self.hubLists()
        self.historyList = kodigui.ManagedControlList(self, self.HISTORY_LIST_ID, self.MAX_HISTORY_ITEMS + 1)

        self.edit = kodigui.SafeControlEdit(self.EDIT_CONTROL_ID, 651, self, key_callback=self.updateFromEdit,
                                            grab_focus=True)
        self.edit.setCompatibleMode(rpc.Application.GetProperties(properties=["version"])["version"]["major"] < 17)
        if self.useKodiKbd:
            self.setProperty('hide.kbd', '1')
            self.setFocusId(self.EDIT_CONTROL_ID)
            xbmc.executebuiltin('Action(Select,{0})'.format(self._winID))
        else:
            self.setFocusId(self.BUTTON_A_ID)
        self.setProperty('search.section', 'all')
        self.showSearchHistory()

    def onReInit(self):
        # Re-displayed (e.g. returning from an opened result): re-evaluate the view.
        # onFirstInit only runs on the first init, so without this the history view
        # never re-renders after the dialog is shown again.
        if self.edit.getText():
            self.updateResults()
        else:
            self.showSearchHistory()

    def onAction(self, action):
        try:
            if action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_PREVIOUS_MENU):
                self.isActive = False
                if self.backFromSidebar(action):
                    return
            elif action == xbmcgui.ACTION_CONTEXT_MENU and len(self.hubControls) == 1 \
                    and self.getFocusId() == self.hubControls[0].controlID:
                # the Modern (2027) grid: Open from, for a card with copies or versions (openFrom())
                if self.openFrom():
                    return
            elif self.scrollSidebar(action):
                return
            elif action in (xbmcgui.ACTION_MOVE_DOWN, xbmcgui.ACTION_MOVE_UP):
                if self._skipEmptyRow(action):
                    return
        except:
            util.ERROR()

        kodigui.BaseDialog.onAction(self, action)

    def _skipEmptyRow(self, action):
        controlID = self.getFocusId()
        if not (2100 <= controlID < 2100 + len(self.hubControls)):
            return False
        idx = controlID - 2100
        step = 1 if action == xbmcgui.ACTION_MOVE_DOWN else -1
        nxt = idx + step
        while 0 <= nxt < len(self.hubControls):
            control = self.hubControls[nxt]
            if control and control.size() > 0:
                self.setFocusId(2100 + nxt)
                return True
            nxt += step
        return False

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if 1000 < controlID < 1037:
            self.letterClicked(controlID)
        elif controlID in self.SECTION_BUTTONS:
            self.sectionClicked(controlID)
        elif controlID == 951:
            self.deleteClicked()
        elif controlID == 952:
            self.letterClicked(1037)
        elif controlID == 953:
            self.clearClicked()
        elif 2099 < controlID < 2200:
            self.hubItemClicked(controlID)
        elif controlID == self.HISTORY_LIST_ID:
            self.historyItemClicked()

    def onFocus(self, controlID):
        self.trackSidebarFocus(controlID)
        if 2099 < controlID < 2200:
            self.setProperty('hub.focus', str(controlID - 2100))

    def updateFromEdit(self, actionID, oldVal, newVal):
        if actionID == xbmcgui.ACTION_PREVIOUS_MENU:
            self.isActive = False
            self.doClose()
            return

        self.updateQuery()

    def updateQuery(self):
        self.updateResults()

    def updateResults(self):
        query = self.edit.getText()
        with self._resultsLock:
            self._searchRequest = (time.monotonic() + 1, query)
            if self.resultsThread is None:
                self.resultsThread = threading.Thread(target=self._updateResults, name='search.update', daemon=True)
                self.resultsThread.start()

    def _updateResults(self):
        try:
            while self.isActive and not self._closing and not util.MONITOR.abortRequested():
                with self._resultsLock:
                    request = self._searchRequest
                    if request is None:
                        self.resultsThread = None
                        return
                remaining = request[0] - time.monotonic()
                if remaining > 0:
                    if util.MONITOR.waitForAbort(min(remaining, 0.1)):
                        return
                    continue
                try:
                    self._reallyUpdateResults(request)
                except Exception:  # noqa: BLE001 - A failed request must not discard a newer query.
                    util.ERROR()
                with self._resultsLock:
                    if request is self._searchRequest:
                        self._searchRequest = None
        finally:
            with self._resultsLock:
                if self.resultsThread is threading.current_thread():
                    self.resultsThread = None

    def _reallyUpdateResults(self, request):
        query = request[1]
        with self.propertyContext('searching') if query else nullcontext():
            if query:
                hubs = plexapp.SERVERMANAGER.selectedServer.hubs(count=10, search_query=query, section=self.sectionID)
                if len(self.hubControls) == 1:
                    with self._resultsLock:
                        if request is not self._searchRequest or not self.isActive or self._closing:
                            return
                    # the Modern (2027) theme's one grid: one card per title, collections as themselves
                    hubs = dedupeResults(resolveCollections(dropShowNameEpisodes(hubs, query)))
                else:
                    hubs = dedupeResults(hubs)
            with self._resultsLock:
                current = request is self._searchRequest and self.isActive and not self._closing
            # Drawn outside the lock, so typing (updateResults()) never waits for it. One worker draws, in order: a
            # newer query's results still come last.
            if current:
                if query:
                    self.showHubs(hubs)
                else:
                    self.showSearchHistory()

    def sectionClicked(self, controlID):
        section = self.SECTION_BUTTONS[controlID]
        old = self.getProperty('search.section')
        self.setProperty('search.section', section)
        if old != section:
            self.updateResults()

    def letterClicked(self, controlID):
        letter = self.LETTERS[controlID - 1001]
        self.edit.append(letter)
        self.updateQuery()

    def deleteClicked(self):
        self.edit.delete()
        self.updateQuery()

    def clearClicked(self):
        self.edit.setText('')
        self.updateQuery()

    def _historyKey(self):
        server = plexapp.SERVERMANAGER.selectedServer
        if not server:
            return None
        return 'search.history.{0}.{1}'.format(server.uuid[-8:], plexapp.ACCOUNT.ID)

    def loadSearchHistory(self):
        key = self._historyKey()
        if not key:
            return []
        try:
            return json.loads(util.getSetting(key, '[]'))[:self.MAX_HISTORY_ITEMS]
        except Exception:
            util.ERROR()
            return []

    def saveSearchHistory(self, history):
        key = self._historyKey()
        if not key:
            return
        try:
            util.setSetting(key, json.dumps(history[:self.MAX_HISTORY_ITEMS]))
        except Exception:
            util.ERROR()

    def addToHistory(self, title):
        if not title or not title.strip():
            return
        title = title.strip()
        history = self.loadSearchHistory()
        if title in history:
            history.remove(title)
        history.insert(0, title)
        self.saveSearchHistory(history)

    def clearSearchHistory(self):
        key = self._historyKey()
        if key:
            try:
                util.setSetting(key, '[]')
            except Exception:
                util.ERROR()

    def showSearchHistory(self):
        self.clearHubs()
        history = self.loadSearchHistory()
        if not history:
            self.setProperty('show.history', '')
            return
        items = []
        for query in history:
            mli = kodigui.ManagedListItem(query, data_source=HistoryItem(query))
            mli.setProperty('icon', 'script.plex/buttons/search.png')
            items.append(mli)
        clear_label = T(35005, 'Clear search history')
        clear_mli = kodigui.ManagedListItem(clear_label, data_source=HistoryItem(clear_label, is_clear=True))
        clear_mli.setProperty('icon', 'script.plex/indicators/remove.png')
        items.append(clear_mli)
        self.historyList.reset()
        self.historyList.addItems(items)
        self.setProperty('show.history', '1')

    def historyItemClicked(self):
        mli = self.historyList.getSelectedItem()
        if not mli:
            return
        item = mli.dataSource
        if getattr(item, 'is_clear', False):
            button = optionsdialog.show(
                T(35005, 'Clear search history'),
                T(35006, 'Clear all search history?'),
                T(32328, 'Yes'),
                T(32329, 'No'),
            )
            if button == 0:
                self.clearSearchHistory()
                self.showSearchHistory()
            return
        self.edit.setText(item.query)
        self.updateQuery()

    def hubItemClicked(self, hubControlID):
        for control in self.hubControls:
            if control.controlID == hubControlID:
                break
        else:
            return

        mli = control.getSelectedItem()
        if not mli:
            return
        self.openResult(mli.dataSource, control, mli)

    def openResult(self, hubItem, control=None, mli=None):
        """Open a result: the focused card's (hubItemClicked()), or one of its copies (openFrom())."""
        if hubItem.TYPE == 'playlist' and not hubItem.exists():  # Workaround for server bug
            util.messageDialog('No Access', 'Playlist not accessible by this user.')
            util.DEBUG_LOG('Search: Playlist does not exist - probably wrong user')
            return

        self.addToHistory(self.edit.getText())
        self.doClose()
        try:
            command = opener.open(hubItem)

            if control is not None and not hubItem.exists():
                control.removeManagedItem(mli)

            self.processCommand(command)
        finally:
            if not self.exitCommand:
                self.show()
            else:
                self.isActive = False

    def openFrom(self):
        """The Modern (2027) grid's context menu on a card with more than one copy (dedupeResults()) or version: which to open -
        a row for each version of each copy, its library and quality, the copy then opened with that version chosen
        (copies.chooseVersion()). True if it was one."""
        if len(self.hubControls) != 1:
            return False
        mli = self.hubControls[0].getSelectedItem()
        # not for a person: their screen gathers every library's films whichever copy opens it
        if not mli or mli.dataSource is None or mli.dataSource.TYPE in ('Role', 'Director'):
            return False
        entries = openFromEntries(mli.dataSource)
        if len(entries) < 2:
            return False
        picked = copies.chooseFrom(entries, False)
        if picked is not None:
            try:
                self.openResult(picked[0])
            finally:
                versions.forget_once()  # a pick no page took (the open failed) isn't kept for a later visit
        return True

    def hubLists(self):
        """The result lists the template has: a row per type from 2100 up (PM4K's own), or the one grid (the Modern (2027)
        theme's)."""
        lists = []
        for i in range(self.SEARCH_HUB_COUNT):
            try:
                lists.append(kodigui.ManagedControlList(self, 2100 + i, 5))
            except RuntimeError:
                break
        return lists

    def createListItem(self, hubItem, size=(256, 256)):
        if hubItem.TYPE in ('Genre', 'Director', 'Role'):
            if hubItem.TYPE == 'Genre':
                thumb = (self.SECTION_TYPE_MAP.get(hubItem.librarySectionType) or {}).get('thumb', '')
                mli = kodigui.ManagedListItem(hubItem.tag, hubItem.reasonTitle, thumbnailImage=thumb, data_source=hubItem)
                mli.setProperty('thumb.fallback', thumb)
            else:
                mli = kodigui.ManagedListItem(
                    hubItem.tag, hubItem.reasonTitle, thumbnailImage=hubItem.get('thumb').asTranscodedImageURL(*size),
                    data_source=hubItem
                )
                mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/role.png')
        else:
            if hubItem.TYPE == 'playlist':
                mli = kodigui.ManagedListItem(hubItem.tag, data_source=hubItem,
                                              thumbnailImage=hubItem.get('composite').asTranscodedImageURL(*size))
                mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/{0}.png'.format(hubItem.playlistType == 'audio' and 'music' or 'movie'))
            elif hubItem.TYPE == 'photodirectory':
                mli = kodigui.ManagedListItem(hubItem.title, data_source=hubItem,
                                              thumbnailImage=hubItem.get('composite').asTranscodedImageURL(*size))
                mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/photo.png')
            else:
                mli = kodigui.ManagedListItem(hubItem.title, data_source=hubItem,
                                              thumbnailImage=hubItem.get('thumb').asTranscodedImageURL(*size))
                if hubItem.TYPE in ('movie', 'clip'):
                    mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/movie.png')
                elif hubItem.TYPE in ('artist', 'album', 'track'):
                    mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/music.png')
                elif hubItem.TYPE in ('show', 'season', 'episode'):
                    mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/show.png')
                elif hubItem.TYPE == 'photo':
                    mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/photo.png')

        return mli

    def showHubs(self, hubs):
        self.clearHubs()
        self.opaqueBackground(on=False)
        # the Modern (2027) theme's type buttons: shown once the search has found anything it can show, whichever type is
        # chosen - one with nothing for this query can still be changed
        self.setBoolProperty('has.results', any(h.size.asInt() > 0 and (h.type in self.HUBMAP or h.type in self.GRID_HUBMAP) for h in hubs))

        allowed = self.SECTION_TYPES.get(self.getProperty('search.section'))
        if len(self.hubControls) == 1:
            self.setProperty('no.results', '' if self.showGrid(hubs, allowed) else '1')
            return

        controlID = None
        i = 0
        for h in hubs:
            if allowed and h.type not in allowed:
                continue

            if h.size.asInt() > 0:
                if i >= self.SEARCH_HUB_COUNT:
                    break
                self.opaqueBackground()
                cid = self.showHub(h, i)
                controlID = controlID or cid
                i += 1

        if controlID:
            self.setProperty('no.results', '')
        else:
            self.setProperty('no.results', '1')

    # Result types only the Modern (2027) theme's grid shows (showGrid()): a search's collections, resolved
    # (resolveCollections()), under their library's kind of type button
    GRID_HUBMAP = {'collection': {'type': 'poster'}}

    # Each art shape's size on the Modern (2027) theme's result cards (art.type)
    ART_SIZES = {'poster': (133, 200), 'square': (133, 133), 'circle': (133, 133), 'ar16x9': (133, 75)}

    def showGrid(self, hubs, allowed):
        # allowed: the type button's types, a collection's library kind among them (its librarySectionType)
        """The Modern (2027) theme's one grid: every type's results in the rows' order, those the type button allows. Whether
        it found any."""
        items = []
        for hub in hubs:
            if allowed and hub.type not in allowed and hub.type != 'collection' or hub.size.asInt() <= 0:
                continue
            info = self.HUBMAP.get(hub.type) or self.GRID_HUBMAP.get(hub.type)
            if not info:
                util.DEBUG_LOG('Unhandled hub type: {0}', hub.type)
                continue
            for hubItem in hub.items:
                if hub.type == 'collection' and allowed and hubItem.get('librarySectionType') not in allowed:
                    continue
                size = util.scaleResolution(*self.ART_SIZES[info['type']])
                mli = self.createListItem(hubItem, size=size)
                if mli and hubItem.TYPE == 'episode':
                    self.episodeSpoilers(mli, hubItem, size)
                if mli:
                    mli.setProperty('art.type', info['type'])
                    mli.setProperty('subtitle', self.subtitle(hubItem))
                    mli.setLabel2(self.typeLine(hubItem))
                    items.append(mli)
        grid = self.hubControls[0]
        grid.reset()
        grid.addItems(items)
        if items:
            self.opaqueBackground()
        return bool(items)

    def episodeSpoilers(self, mli, episode, size, redo=False):
        """An episode the spoiler settings cover: its title hidden and its still blurred, as on the Episodes screen.
        redo: its show's genres are in (spoilerCovered()), so both are set either way."""
        if not (self.noTitles or self.noImages):
            return
        covered = self.spoilerCovered(
            episode, on_known=lambda ep, mli=mli: mli.dataSource is ep and self.episodeSpoilers(mli, ep, size, True))
        if not covered and not redo:
            return
        mli.setLabel(covered and self.noTitles and T(33008, '[Spoilers removed]') or episode.title)
        blur = util.addonSettings.episodeNoSpoilerBlur if (covered and self.noImages) else 0
        if blur or redo:
            def _apply_blurred(path, mli=mli, episode=episode):
                if self.spoilerScreenOpen() and mli.dataSource is episode and self.noImages and self.spoilerCovered(episode):
                    mli.setThumbnailImage(path)

            mli.setThumbnailImage(
                self.episodeThumbURL(episode, *size, blur=blur, on_blurred=_apply_blurred if blur else None)
            )

    # A result's type, last on the line under its title in the Modern (2027) theme's grid (typeLine())
    TYPE_NAMES = {
        'movie': (35144, 'Movie'),
        'show': (32456, 'Show'),
        'season': (35146, 'Season'),
        'episode': (35145, 'Episode'),
        'artist': (32462, 'Artist'),
        'album': (34043, 'Album'),
        'track': (35147, 'Track'),
        'photo': (35148, 'Photo'),
        'photodirectory': (35149, 'Photo album'),
        'playlist': (35150, 'Playlist'),
        'Role': (32473, 'Actor'),
        'Director': (32474, 'Director'),
        'collection': (32382, 'Collection'),
    }

    def typeLine(self, hubItem):
        """The line under a result's title: what tells it apart - a film's or show's year, a season's show, an
        episode's number (its show is on the line over it, subtitle()), an album's or track's artist - then its
        type."""
        kind = hubItem.TYPE
        parts = []
        if kind in ('movie', 'show'):
            parts.append(hubItem.get('year', ''))
        elif kind == 'season':
            parts.append(hubItem.get('parentTitle', ''))
        elif kind == 'episode':
            season, episode = hubItem.get('parentIndex', ''), hubItem.get('index', '')
            if season and episode:
                parts.append(u'{0} {1}'.format(T(32310, 'S{}').format(season), T(32311, 'E{}').format(episode)))
        elif kind == 'album':
            parts.append(hubItem.get('parentTitle', ''))
        elif kind == 'track':
            parts.append(hubItem.get('grandparentTitle', ''))
        elif kind == 'collection':
            # collections aren't merged: two libraries' are different collections (resolveCollections())
            parts.append(hubItem.get('librarySectionTitle', ''))
        name = SearchDialog.TYPE_NAMES.get(kind)
        if name:
            parts.append(T(*name))
        # where a title merged from copies opens, and how many others there are (dedupeResults())
        parts.append(placesLine(hubItem))
        return u' \u00b7 '.join(u'{0}'.format(part) for part in parts if part)

    def subtitle(self, hubItem):
        """The line over the type line: an episode's show, a film's or show's edition; nothing for anything else."""
        if hubItem.TYPE == 'episode':
            return hubItem.get('grandparentTitle', '')
        if hubItem.TYPE in ('movie', 'show'):
            return u'{0}'.format(hubItem.get('editionTitle') or '')
        return ''

    def showHub(self, hub, idx):
        util.DEBUG_LOG('Showing search hub: {0} at {1}', hub.type, idx)
        info = self.HUBMAP.get(hub.type)
        if not info:
            util.DEBUG_LOG('Unhandled hub type: {0}', hub.type)
            return

        hub_id = 2100 + idx
        control = self.hubControls[idx]

        self.setProperty('hub.display.{0}'.format(hub_id), info['type'])
        self.setProperty('hub.{0}'.format(hub_id), hub.title)

        items = []
        for hubItem in hub.items:
            mli = self.createListItem(hubItem)
            if mli:
                items.append(mli)

        control.reset()
        control.addItems(items)

        return control.controlID

    def clearHubs(self):
        self.opaqueBackground(on=False)
        self.setProperty('no.results', '')
        self.setProperty('has.results', '')
        for i, control in enumerate(self.hubControls):
            control.reset()
            hub_id = 2100 + i
            self.setProperty('hub.{0}'.format(hub_id), '')
            self.setProperty('hub.display.{0}'.format(hub_id), '')
        self.setProperty('hub.focus', '')
        self.historyList.reset()
        self.setProperty('show.history', '')

    def opaqueBackground(self, on=True):
        self.parentWindow.setProperty('search.dialog.hasresults', on and '1' or '')

    def wait(self):
        while self.isActive and not util.MONITOR.waitForAbort(0.1):
            pass


def dialog(parent_window, section_id=None):
    parent_window.setProperty('search.dialog.hasresults', '')
    with parent_window.propertyContext('search.dialog'):
        try:
            w = SearchDialog.open(parent_window=parent_window, section_id=section_id)
            w.wait()
            command = w.exitCommand or ''
            del w
            return command
        finally:
            parent_window.setProperty('search.dialog.hasresults', '')


def _words(text):
    """text as lower-case words, accents dropped, for matching a query against a title."""
    text = unicodedata.normalize('NFKD', u'{0}'.format(text or ''))
    text = u''.join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r'[\W_]+', ' ', text, flags=re.UNICODE).split()


def _matches(words, text):
    """Whether every word typed is in text, as a word or the start of one ("star" in "Starling"), or anywhere in it
    ("star" in "Superstar")."""
    text = u' '.join(_words(text))
    return bool(words) and all(word in text for word in words)


def _resized(hub, items):
    hub.items = items
    hub.size = plexobjects.PlexValue(str(len(items)), hub)


def dropShowNameEpisodes(rows, query):
    """The episodes Plex sends only because their show's name matches: the show has its own result, and they fill the
    episode row (all 30 of "arrow"'s). Plex doesn't mark them; they're the episodes whose show's name has every word
    typed and whose own title hasn't. One matched some other way stays."""
    words = _words(query)
    if not words:
        return rows
    for hub in rows:
        if hub.type != 'episode':
            continue
        kept = [item for item in hub.items
                if _matches(words, item.get('title')) or not _matches(words, item.get('grandparentTitle'))]
        if len(kept) != len(hub.items):
            _resized(hub, kept)
    return rows


# How long the libraries have to answer for a search's collections (resolveCollections())
LOOKUP_TIMEOUT = 5.0


def resolveCollections(rows):
    """The search's collections as the collections themselves. Plex sends each as its tag (plexnet media.Collection):
    the tag's id, a filter key and TMDB's art - not something to open, and the tag's id isn't the collection's
    ratingKey. A library's collections whose index is the tags' ids are them: one request per library
    (/library/sections/<id>/collections?index=a,b), the libraries together. Each keeps its tag's library, for its card
    and the type buttons. One not found - gone, or its library too slow - is dropped: there'd be nothing to open."""
    hub = next((h for h in rows if h.type == 'collection'), None)
    if hub is None or not hub.items:
        return rows
    groups = {}
    for tag in hub.items:
        library = u'{0}'.format(tag.get('librarySectionID') or '')
        if library and getattr(tag, 'server', None) is not None:
            groups.setdefault(library, (tag.server, []))[1].append(tag)
    found = {}
    lock = threading.Lock()

    def ask(server, library, tags):
        try:
            collections = plexobjects.listItems(server, '/library/sections/{0}/collections'.format(library), params={
                'index': ','.join(u'{0}'.format(tag.get('id')) for tag in tags)})
            with lock:
                for collection in collections:
                    found[(library, u'{0}'.format(collection.get('index')))] = collection
        except Exception:
            util.ERROR()

    threads = []
    for library, (server, tags) in groups.items():
        thread = threading.Thread(target=ask, args=(server, library, tags), name='search.collections.' + library)
        thread.daemon = True
        thread.start()
        threads.append(thread)
    started = time.time()
    for thread in threads:
        thread.join(max(0, LOOKUP_TIMEOUT - (time.time() - started)))
    items = []
    with lock:
        for tag in hub.items:
            collection = found.get((u'{0}'.format(tag.get('librarySectionID') or ''), u'{0}'.format(tag.get('id'))))
            if collection is None:
                continue
            collection.set('librarySectionTitle', tag.get('librarySectionTitle'))
            collection.set('librarySectionType', tag.get('librarySectionType'))
            items.append(collection)
    _resized(hub, items)
    return rows


# The types whose copies are one result (dedupeResults()): the things an agent matched, by its guid; and people, who
# have none, by their plex.tv person's key (tagKey - the same in every library). Not playlists: two of one name hold
# different things. Not collections: two libraries' are different collections under one guid.
MERGED_TYPES = ('movie', 'show', 'season', 'episode', 'artist', 'album', 'track')
PEOPLE_TYPES = ('actor', 'director')


def _personKey(item):
    """What makes two people results one person: their plex.tv key. None without one."""
    return u'{0}'.format(item.get('tagKey') or '') or None


def copiesOf(item):
    """A merged result's copies, the one shown first (dedupeResults()); [] for one with none. Read from __dict__: a
    plexnet object answers any missing attribute with an empty value."""
    return item.__dict__.get('searchCopies') or []


def dedupeResults(rows):
    """Each row's copies of one thing in two libraries of the server as one result: the copy copies.pickCopy()
    chooses (part-watched first), in the place the first copy had (the best scored), the others kept with it
    (copiesOf()). Plex lists a film in two libraries twice, and a person once per library."""
    for hub in rows:
        hub_type = getattr(hub, 'type', None)
        items = getattr(hub, 'items', None) or ()
        if not items:
            continue
        if hub_type in version_groups.KINDS:
            if not version_groups.enabled(items, 'search'):
                continue
            if all(item.server is items[0].server for item in items):
                _resized(hub, version_groups.group(items, 'search'))
                continue
            if len({getattr(item.server, 'uuid', None) for item in items}) != 1:
                continue
        if hub_type in MERGED_TYPES:
            keyOf = copies.sameTitleKey
        elif hub_type in PEOPLE_TYPES:
            keyOf = _personKey
        else:
            continue
        groups, slots = {}, []
        for item in hub.items:
            key = keyOf(item)
            if key is None:
                slots.append([item])
            elif key in groups:
                groups[key].append(item)
            else:
                groups[key] = [item]
                slots.append(groups[key])
        if all(len(group) == 1 for group in slots):
            continue
        items = []
        for group in slots:
            best = copies.pickCopy(group, {})
            if len(group) > 1:
                best.searchCopies = [best] + [copy for copy in group if copy is not best]
            items.append(best)
        _resized(hub, items)
    return rows


def placesLine(item):
    """Where a result merged from copies opens - its library - and how many others there are: "Films + 1"
    (dedupeResults()). Nothing for a result with no copies, or a person: their page gathers every library's."""
    found = copiesOf(item)
    if not found or item.TYPE in ('Role', 'Director'):
        return ''
    return u'{0} + {1}'.format(item.get('librarySectionTitle') or '', len(found) - 1)


def openFromEntries(item):
    """Open from's rows for a result (SearchDialog.openFrom()): every version of each of its copies
    (copies.versionEntries())."""
    return copies.versionEntries(copiesOf(item) or [item])
