from __future__ import absolute_import

import json
import os
import random
import threading
from functools import partial

import plexnet
import six
import six.moves.urllib.error
import six.moves.urllib.parse
import six.moves.urllib.request
from kodi_six import xbmc
from kodi_six import xbmcgui
from plexnet import playqueue, plexapp
from plexnet import playlist
from plexnet import plexlibrary
from plexnet import plexobjects
from plexnet import util as pnUtil
from six.moves import range

from lib import backgroundthread
from lib import player
from lib import util, version_groups, version_ranking
from lib import shuffle
from lib.util import T
from . import busy
from . import collection
from . import dropdown
from . import itemmenu
from . import kodigui
from . import opener
from . import videoplayer
from . import optionsdialog
from . import panel_colors
from . import preplay
from . import search
from . import subitems
from . import windowutils
from .mixins.playbackbtn import PlaybackBtnMixin
from .mixins.watchlist import autoRemoveFromWatchlist, removeFromWatchlistBlind
from .mixins.common import CommonMixin

KEYS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'

MOVE_SET = frozenset(
    (
        xbmcgui.ACTION_MOVE_LEFT,
        xbmcgui.ACTION_MOVE_RIGHT,
        xbmcgui.ACTION_MOVE_UP,
        xbmcgui.ACTION_MOVE_DOWN,
        xbmcgui.ACTION_MOUSE_MOVE,
        xbmcgui.ACTION_PAGE_UP,
        xbmcgui.ACTION_PAGE_DOWN,
        xbmcgui.ACTION_FIRST_PAGE,
        xbmcgui.ACTION_LAST_PAGE,
        xbmcgui.ACTION_MOUSE_WHEEL_DOWN,
        xbmcgui.ACTION_MOUSE_WHEEL_UP
    )
)

THUMB_POSTER_DIM = util.scaleResolution(268, 402)
THUMB_AR16X9_DIM = util.scaleResolution(619, 348)
THUMB_SQUARE_DIM = util.scaleResolution(355, 355)
ART_AR16X9_DIM = util.scaleResolution(630, 355)

TYPE_KEYS = {
    'episode': {
        'fallback': 'show',
        'thumb_dim': THUMB_POSTER_DIM,
    },
    'season': {
        'fallback': 'show',
        'thumb_dim': THUMB_POSTER_DIM
    },
    'movie': {
        'fallback': 'movie',
        'thumb_dim': THUMB_POSTER_DIM,
        'art_dim': ART_AR16X9_DIM
    },
    'show': {
        'fallback': 'show',
        'thumb_dim': THUMB_POSTER_DIM,
        'art_dim': ART_AR16X9_DIM
    },
    'collection': {
        'fallback': 'movie',
        'thumb_dim': THUMB_POSTER_DIM,
        'art_dim': ART_AR16X9_DIM
    },
    'album': {
        'fallback': 'music',
        'thumb_dim': THUMB_SQUARE_DIM
    },
    'artist': {
        'fallback': 'music',
        'thumb_dim': THUMB_SQUARE_DIM
    },
    'track': {
        'fallback': 'music',
        'thumb_dim': THUMB_SQUARE_DIM
    },
    'photo': {
        'fallback': 'photo',
        'thumb_dim': THUMB_SQUARE_DIM
    },
    'clip': {
        'fallback': 'movie16x9',
        'thumb_dim': THUMB_POSTER_DIM
    },
}

TYPE_PLURAL = {
    'artist': T(32347, 'artists'),
    'album': T(32461, 'albums'),
    'movie': T(32348, 'Movies'),
    'photo': T(32349, 'photos'),
    'show': T(32350, 'Shows'),
    'episode': T(32458, 'Episodes'),
    'collection': T(32490, 'Collections'),
    'folder': T(32491, 'Folders'),
    'track': T(33644, 'Tracks'),
    # watchlist
    'movies_shows': T(34002, "Movies & Shows"),
}

SORT_KEYS = {
    'movie': {
        'titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        'addedAt': {'title': T(32351, 'By Date Added'), 'display': T(32352, 'Date Added'), 'defSortDesc': True},
        'originallyAvailableAt': {'title': T(32353, 'By Release Date'), 'display': T(32354, 'Release Date'),
                                  'defSortDesc': True, 'subDisplay': 'originallyAvailableAt', 'subDisplayExclusive': True},
        'lastViewedAt': {'title': T(32355, 'By Date Viewed'), 'display': T(32356, 'Date Viewed'), 'defSortDesc': True, 'subDisplay': 'lastViewedAt'},
        'rating': {'title': T(33107, 'By Critic Rating'), 'display': T(33108, ' Critic Rating'), 'defSortDesc': True},
        'audienceRating': {'title': T(33101, 'By Audience Rating'), 'display': T(33102, 'Audience Rating'),
                           'defSortDesc': True},
        # called "Rating" in PlexWeb, using more obvious "This is this user's rating" here
        'userRating': {'title': T(33103, 'By my Rating'), 'display': T(33104, 'My Rating'), 'defSortDesc': True},
        'contentRating': {'title': T(33105, 'By Content Rating'), 'display': T(33106, 'Content Rating'),
                          'defSortDesc': False, 'subDisplay': 'contentRating'},
        'mediaHeight': {'title': T(32361, 'By Resolution'), 'display': T(32362, 'Resolution'), 'defSortDesc': True, 'subDisplay': 'resolutionString'},
        'duration': {'title': T(32363, 'By Duration'), 'display': T(32364, 'Duration'), 'defSortDesc': True, 'subDisplay': 'duration'},
        'unwatched': {'title': T(32367, 'By Unplayed'), 'display': T(32368, 'Unplayed'), 'defSortDesc': False},
        'year': {'title': T(32377, 'Year'), 'display': T(32377, 'Year'), 'defSortDesc': True},
        'viewOffset': {'title': T(34040, 'By Progress'), 'display': T(34041, 'Progress'), 'defSortDesc': True},
        'viewCount': {'title': T(32371, 'By Play Count'), 'display': T(32372, 'Play Count'), 'defSortDesc': True, 'subDisplay': 'viewCount'},
        'mediaBitrate': {'title': T(33731, 'By Bitrate'), 'display': T(33732, 'Bitrate'), 'defSortDesc': True, 'subDisplay': 'mediaBitrate'},
        'random': {'title': T(33730, 'Randomly'), 'display': T(33730, 'Randomly'), 'defSortDesc': True},
    },
    'show': {
        'titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        'year': {'title': T(32377, "Year"), 'display': T(32377, "Year"), 'defSortDesc': True},
        'show.titleSort': {'title': T(32457, 'By Show'), 'display': T(32456, 'Show'), 'defSortDesc': False},
        'originallyAvailableAt': {'title': T(32353, 'By Release Date'), 'display': T(32354, 'Release Date'),
                                  'defSortDesc': True, 'subDisplay': 'originallyAvailableAt', 'subDisplayExclusive': True},
        'rating': {'title': T(33107, 'By Critic Rating'), 'display': T(33108, ' Critic Rating'), 'defSortDesc': True},
        'audienceRating': {'title': T(33101, 'By Audience Rating'), 'display': T(33102, 'Audience Rating'),
                           'defSortDesc': True},
        # called "Rating" in PlexWeb, using more obvious "This is this user's rating" here
        'userRating': {'title': T(33103, 'By my Rating'), 'display': T(33104, 'My Rating'), 'defSortDesc': True},
        'contentRating': {'title': T(33105, 'By Content Rating'), 'display': T(33106, 'Content Rating'),
                          'defSortDesc': True, 'subDisplay': 'contentRating'},
        'unviewedLeafCount': {'title': T(32367, 'By Unplayed'), 'display': T(32368, 'Unplayed'), 'defSortDesc': True},
        'episode.addedAt': {'title': T(33042, 'Episode Date Added'), 'display': T(33042, 'Episode Date Added'), 'defSortDesc': True},
        'addedAt': {'title': T(32351, 'By Date Added'), 'display': T(32352, 'Date Added'), 'defSortDesc': True, 'subDisplay': 'addedAt'},
        'lastViewedAt': {'title': T(32355, 'By Date Added'), 'display': T(32356, 'Date Added'), 'defSortDesc': True, 'subDisplay': 'lastViewedAt'},
        'random': {'title': T(33730, 'Randomly'), 'display': T(33730, 'Randomly'), 'defSortDesc': True},
    },
    'artist': {
        'titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        # The server's compound artist.titleSort,album.titleSort,... sort; "Album Artist" is its
        # own name for it, and for tracks it sits next to the plain track-artist sort below.
        'artist.titleSort': {'title': T(35091, 'By Album Artist'), 'display': T(35092, 'Album Artist'), 'defSortDesc': False},
        'originalTitle': {'title': T(32463, 'By Artist'), 'display': T(32462, 'Artist'), 'defSortDesc': False},
        'album.titleSort': {'title': T(34042, 'By Album'), 'display': T(34043, 'Album'), 'defSortDesc': False},
        'userRating': {'title': T(33103, 'By my Rating'), 'display': T(33104, 'My Rating'), 'defSortDesc': True},
        'addedAt': {'title': T(32351, 'By Date Added'), 'display': T(32352, 'Date Added'), 'defSortDesc': True, 'subDisplay': 'addedAt'},
        'lastViewedAt': {'title': T(32369, 'By Date Played'), 'display': T(32370, 'Date Played'), 'defSortDesc': True},
        'viewCount': {'title': T(32371, 'By Play Count'), 'display': T(32372, 'Play Count'), 'defSortDesc': True, 'subDisplay': 'viewCount'},
        'random': {'title': T(33730, 'Randomly'), 'display': T(33730, 'Randomly'), 'defSortDesc': True},
        # Track-only on the server side (like originalTitle/album.titleSort above); here because
        # sortButtonClicked()/sortDisplay() look labels up by section type, and a music section's
        # TYPE is 'artist' whatever ITEM_TYPE is.
        'lastRatedAt': {'title': T(35087, 'By Date Rated'), 'display': T(35088, 'Date Rated'), 'defSortDesc': True},
        'ratingCount': {'title': T(35089, 'By Popularity'), 'display': T(35090, 'Popularity'), 'defSortDesc': True},
    },
    'track': {
        'titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        'userRating': {'title': T(33103, 'By my Rating'), 'display': T(33104, 'My Rating'), 'defSortDesc': True},
        'artist.titleSort': {'title': T(32463, 'By Artist'), 'display': T(32462, 'Artist'), 'defSortDesc': False},
        'lastViewedAt': {'title': T(32369, 'By Date Played'), 'display': T(32370, 'Date Played'), 'defSortDesc': True},
        'viewCount': {'title': T(32371, 'By Play Count'), 'display': T(32372, 'Play Count'), 'defSortDesc': True}
    },
    'photo': {
        'addedAt': {'title': T(32351, 'By Date Added'), 'display': T(32352, 'Date Added'), 'defSortDesc': True, 'subDisplay': 'addedAt'},
        'originallyAvailableAt': {'title': T(32373, 'By Date Taken'), 'display': T(32374, 'Date Taken'),
                                  'defSortDesc': True, 'subDisplay': 'originallyAvailableAt', 'subDisplayExclusive': True},
        'photo.titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        'mediaCount': {'title': T(34042, 'By Album'), 'display': T(34043, 'Album'), 'defSortDesc': False},
    },
    'photodirectory': {},
    'collection': {},
    # watchlist
    'movies_shows': {
        'watchlistedAt': {'title': T(32351, 'By Date Added'), 'display': T(32352, 'Date Added'), 'defSortDesc': True},
        'titleSort': {'title': T(32357, 'By Title'), 'display': T(32358, 'Title'), 'defSortDesc': False},
        'firstAvailableAt': {'title': T(32353, 'By Release Date'), 'display': T(32354, 'Release Date'),
                                          'defSortDesc': True},
        'rating': {'title': T(33107, 'By Critic Rating'), 'display': T(33108, ' Critic Rating'), 'defSortDesc': True},
        'audienceRating': {'title': T(33101, 'By Audience Rating'), 'display': T(33102, 'Audience Rating'),
                           'defSortDesc': True},
    }
}

# Sort keys the addon used to persist under its own spelling, mapped to the server's (as /sorts advertises them, and
# as SORT_KEYS/serverSortOptions() key them). Applied when a stored 'sort' setting is read back; both spellings sort
# identically server-side, this keeps an old setting matching its menu entry.
LEGACY_SORT_KEYS = {
    'resolution': 'mediaHeight',
    'photos.titleSort': 'photo.titleSort',
}


ITEM_TYPE = None

# Maps a server filter key -> (string id, fallback) for localized labels. Unknown filter
# keys fall back to the server-provided title (hybrid labels).
FILTER_LABELS = {
    'year': (32377, 'Year'),
    'decade': (32378, 'Decade'),
    'genre': (32379, 'Genre'),
    'contentRating': (32380, 'Content Rating'),
    'network': (32381, 'Network'),
    'collection': (32382, 'Collection'),
    'director': (32383, 'Director'),
    'actor': (32384, 'Actor'),
    'writer': (32402, 'Writer'),
    'producer': (34031, 'Producer'),
    'country': (32385, 'Country'),
    'studio': (32386, 'Studio'),
    'resolution': (32362, 'Resolution'),
    'audioLanguage': (34032, 'Audio Language'),
    'subtitleLanguage': (34033, 'Subtitle Language'),
    'editionTitle': (34035, 'Editions'),
    'label': (32387, 'Labels'),
    'released': (34001, 'Released'),
    'make': (32388, 'Camera Make'),
    'model': (32389, 'Camera Model'),
    'aperture': (32390, 'Aperture'),
    'exposure': (32391, 'Shutter Speed'),
    'iso': (None, 'ISO'),  # no dedicated string id; 'ISO' is universal
    'lens': (32392, 'Lens'),
    'location': (34034, 'Folder Location'),
    'unwatched': (32368, 'Unplayed'),
    'hdr': (34037, 'HDR'),
    'dovi': (34036, 'DOVI'),
}


def setItemType(type_=None):
    assert type_ is not None, "Invalid type: None"
    global ITEM_TYPE
    ITEM_TYPE = type_
    util.setGlobalProperty('item.type', str(ITEM_TYPE))

def getQueryItemType(section, fallback_to_section_type=False, force_include_collections=False):
    base_type = ITEM_TYPE

    if fallback_to_section_type and not base_type:
        base_type = section.TYPE

    if not base_type:
        return

    type_ = plexobjects.SEARCHTYPES.get(base_type)

    # combine collections into types, otherwise jumpList/firstCharacter returns different results with
    # includeCollections=1
    if force_include_collections and type_ is not None and type_ != 18:
        type_ = "{},{}".format(type_, 18)
    return type_

class CreateDefaultItemsTask(backgroundthread.Task):
    def setup(self, startPos, count, totalSize, fallback, callback, key=None):
        self.startPos = startPos
        self.count = count
        self.totalSize = totalSize
        self.endPos = self.startPos + self.count
        if self.endPos > self.totalSize:
            self.endPos = self.totalSize
        self.fallback = fallback
        self.callback = callback
        self.key = key
        return self

    def contains(self, pos):
        return self.startPos <= pos < self.endPos

    def run(self):
        if self.isCanceled():
            return

        items = []
        firstMli = None
        for x in range(self.startPos, self.endPos):
            mli = kodigui.ManagedListItem('')
            mli.setProperty('thumb.fallback', self.fallback)
            mli.setProperty('index', str(x))
            if self.key:
                mli.setProperty('key', self.key)
                if x == self.startPos:  # i.e. first item
                    firstMli = mli
            items.append(mli)
        self.callback(items, self.key, firstMli)

class ChunkRequestTask(backgroundthread.Task):
    def setup(self, section, start, size, callback, filter_=None, sort=None, subDir=False, bool_filters=None):
        self.section = section
        self.start = start
        self.size = size
        self.callback = callback
        self.filter = filter_
        self.sort = sort
        self.bool_filters = bool_filters or {}
        self.subDir = subDir
        return self

    def contains(self, pos):
        return self.start <= pos <= (self.start + self.size)

    def run(self):
        if self.isCanceled():
            return

        try:
            type_ = getQueryItemType(self.section)

            if ITEM_TYPE == 'folder':
                items = self.section.folder(self.start, self.size, self.subDir)
            else:
                # supplying this type kills all results (bug: 2025/10/21)
                if type_ == plexobjects.SEARCHTYPES["photo"]:
                    type_ = None
                items = self.section.all(self.start, self.size, self.filter, self.sort, type_=type_,
                                         bool_filters=self.bool_filters)

            if self.isCanceled():
                return
            # the Modern (2027) theme's colour panel: episodes in their season's colours (panel_colors.py), before they show;
            # albums' and tracks' covers after (one request each)
            panel_colors.warm(items)
            if self.isCanceled():
                return
            self.callback(items, self.start)
            panel_colors.warmLater(items)
        except plexnet.exceptions.BadRequest:
            util.DEBUG_LOG('404 on section: {0}', repr(self.section.title))


class PhotoPropertiesTask(backgroundthread.Task):
    def setup(self, photo, callback):
        self.photo = photo
        self.callback = callback
        return self

    def run(self):
        if self.isCanceled():
            return

        try:
            self.photo.reload()
            self.callback(self.photo)
        except plexnet.exceptions.BadRequest:
            util.DEBUG_LOG('404 on photo reload: {0}', self.photo)


def realSection(section):
    """The library a section belongs to. Pinned top bar item-type views proxy one."""
    return section.__dict__.get('librarySection') or section


# The Modern (2027) theme's section tabs, over a library's grid and its rows on Home (sectionTabModes())
SECTION_TAB_LABELS = {'recommended': (35407, 'Recommended'), 'library': (35408, 'Library'),
                      'collections': (32490, 'Collections'), 'categories': (34102, 'Categories')}


# Libraries found empty, (server uuid, section key): by their rows on Home, or their grid. They get no tabs, there being
# nothing to switch between, from the moment they open next time; dropped as soon as one shows content.
_emptySections = set()


def _emptyKey(section):
    return getattr(getattr(section, 'server', None), 'uuid', None), section.key


def markSectionEmpty(section, empty):
    """Remembers whether section came back empty (_emptySections). True when that changed what's remembered: the
    caller's tabs row then follows (sectionTabModes())."""
    key = _emptyKey(section)
    if empty == (key in _emptySections):
        return False
    if empty:
        _emptySections.add(key)
    else:
        _emptySections.discard(key)
    return True


def sectionTabModes(section):
    """The tabs a section gets (SECTION_TAB_LABELS' keys): none for a pinned type's view, a virtual one, Home or an
    empty library (markSectionEmpty())."""
    if realSection(section) is not section or _emptyKey(section) in _emptySections:
        return ()
    # Home's own section and Playlists (home.VirtualSection) are no library and have no TYPE
    kind = getattr(section, 'TYPE', None)
    if kind in ('movie', 'show'):
        return 'recommended', 'library', 'collections', 'categories'
    if kind == 'artist':
        return 'recommended', 'library', 'collections'
    if kind == 'photo':
        return 'recommended', 'library'
    return ()


def fillSectionTabs(tab_list, section, modes, active):
    items = []
    for mode in modes:
        item = kodigui.ManagedListItem(T(*SECTION_TAB_LABELS[mode]), data_source=section)
        item.setProperty('item', '1')
        item.setProperty('content.mode', mode)
        item.setBoolProperty('current', mode == active)
        items.append(item)
    tab_list.reset()
    tab_list.addItems(items)
    if active in modes:
        tab_list.selectItem(modes.index(active))


class LibrarySettings(object):
    def __init__(self, section_or_server_id, ignoreLibrarySettings=False, item_type=None):
        self.ignoreLibrarySettings = ignoreLibrarySettings
        self.forcedItemType = None
        # A tab or showWholeLibrary() can override the saved type for this view.
        self._itemTypeOverride = item_type
        self.sectionType = None
        if isinstance(section_or_server_id, six.string_types):
            self.serverID = section_or_server_id
            self.sectionID = None
        else:
            self.serverID = section_or_server_id.getServer().uuid
            self.sectionID = section_or_server_id.key
            self.sectionType = getattr(section_or_server_id, 'TYPE', None)
            # a pinned item-type view always opens in its own type, no matter which type was
            # last selected while inside it
            self.forcedItemType = section_or_server_id.__dict__.get('itemType')

        self._loadSettings()

    def _loadSettings(self):
        self._settings = {}
        if self.ignoreLibrarySettings or not self.sectionID:
            if self._itemTypeOverride:
                setItemType(self._itemTypeOverride)
            return

        self._settings = self._readSettings()
        setItemType(self._itemTypeOverride or self.forcedItemType or self.getItemType() or ITEM_TYPE)

    def getItemType(self):
        if self._itemTypeOverride:
            return self._itemTypeOverride

        if not self._settings or self.sectionID not in self._settings:
            return None

        return self._settings[self.sectionID].get('ITEM_TYPE')

    def setItemType(self, item_type):
        self._itemTypeOverride = None
        setItemType(item_type)
        self._mutate(lambda entry: entry.update({'ITEM_TYPE': item_type}))

    def showWholeLibrary(self):
        """A view filtered by a genre (or director, actor...) shows the whole library's items in it, not the
        Collections tab's: the section's own type in place of a saved 'collection', for this view only. Not saved,
        so the library still opens on Collections."""
        if ITEM_TYPE == 'collection' and self.sectionType and not self.forcedItemType:
            self._itemTypeOverride = self.sectionType
            setItemType(self.sectionType)

    def _readSettings(self):
        """The server's saved blob, every section in it, as it stands now."""
        jsonString = util.getSetting('library.settings.{0}'.format(self.serverID), '')
        settings = {}
        try:
            settings = json.loads(jsonString)
        except ValueError:
            pass
        except:
            util.ERROR()
        return settings if isinstance(settings, dict) else {}

    def _mutate(self, apply_):
        """One change to this section's entry, made against the blob as it stands now: the blob holds every
        section's settings, and writing this instance's copy from when it loaded would undo whatever another
        screen saved since. Without a section there's nothing to write."""
        if not self.sectionID:
            return
        settings = self._readSettings()
        apply_(settings.setdefault(self.sectionID, {}))
        self._settings = settings
        util.setSetting('library.settings.{0}'.format(self.serverID), json.dumps(settings))

    def setSection(self, section_id):
        self.sectionID = section_id

    def getSetting(self, setting, default=None):
        if not self._settings or self.sectionID not in self._settings:
            return default

        if ITEM_TYPE not in self._settings[self.sectionID]:
            return default

        return self._settings[self.sectionID][ITEM_TYPE].get(setting, default)

    def setSetting(self, setting, value):
        def apply_(entry):
            entry.setdefault(ITEM_TYPE, {})[setting] = value

        self._mutate(apply_)


class LibraryWindow(PlaybackBtnMixin, kodigui.MultiWindow, windowutils.UtilMixin, windowutils.SidebarMixin,
                    CommonMixin):
    bgXML = 'script-plex-blank.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'

    # The Modern (2027) theme's tabs over the grid (includes/section_tabs.xml.tpl): Recommended, the section's hubs on Home;
    # Library, this grid; and where the section has them, its collections and its categories (genres)
    TAB_LIST_ID = 320
    SECTION_TAB_LABELS = SECTION_TAB_LABELS
    fromCategories = False
    tabList = None
    _scrubberKey = None

    # Needs to be an even multiple of 6(posters) and 10(small posters) and 12(list)
    # so that we fill an entire row
    CHUNK_SIZE = 240
    CHUNK_OVERCOMMIT = 6
    DEFAULT_ITEMS_CHUNK_SIZE = 250
    DEFAULT_ITEMS_CHUNK_SIZE_BIG = 500

    def __init__(self, *args, **kwargs):
        PlaybackBtnMixin.__init__(self)
        kodigui.MultiWindow.__init__(self, *args, **kwargs)
        windowutils.UtilMixin.__init__(self)
        self.section = kwargs.get('section')
        self.fromCategories = kwargs.get('from_categories', False)
        self.filter = kwargs.get('filter_')
        self.subDir = kwargs.get('subDir')
        self.keyItems = {}
        self.firstOfKeyItems = {}
        self.tasks = backgroundthread.Tasks()
        self.backgroundSet = False
        self._viewPosition = None
        self.showPanelControl = None
        self.keyListControl = None
        self.lastItem = None
        self.lastFocusID = None
        self.lastNonOptionsFocusID = None
        self.refill = False
        # Bumped every time doRefill() rebuilds showPanelControl. Used to detect that
        # the panel (and its ListItems) was replaced while a modal child window was open,
        # so we never touch a freed ListItem afterwards (see showPanelClicked).
        self._listGeneration = 0
        self.subOptionCache = {}
        self._filterTypeByKey = {}
        self.closing = False

        self.dcpjPos = 0
        self.dcpjThread = None
        self.dcpjTimeout = 0

        self.dragging = False

        self.cleared = True
        self.librarySettings = LibrarySettings(self.section,
                                               ignoreLibrarySettings=kwargs.get("ignoreLibrarySettings", False),
                                               item_type=kwargs.get('item_type'))
        if self.filter:
            # a genre (or director, actor...): the library's own items, not the Collections tab's
            self.librarySettings.showWholeLibrary()
        self.reset()

        self.lock = threading.Lock()

    def reset(self):
        PlaybackBtnMixin.reset(self)
        util.setGlobalProperty('sort', '')
        util.setGlobalProperty('sort.alpha', '')
        # Active boolean filters as {filter_key: True}. Start clean on upgrade: old
        # filter.unwatched/filter.hdr/filter.dovi keys are intentionally not read.
        self.boolFilters = self.librarySettings.getSetting('filter.bools', {}) or {}
        self.filter = self.filter or self.librarySettings.getSetting('filter', None)
        self.sort = self.librarySettings.getSetting('sort', self.section.DEFAULT_SORT)
        self.sort = LEGACY_SORT_KEYS.get(self.sort, self.sort)
        self.sortDesc = self.librarySettings.getSetting('sort.desc', self.section.DEFAULT_SORT_DESC)

        self.alreadyFetchedChunkList = set()
        self.finalChunkPosition = 0

        if self.section.TYPE == 'movies_shows':
            self.CHUNK_SIZE = min(100, util.addonSettings.libraryChunkSize)
        else:
            self.CHUNK_SIZE = util.addonSettings.libraryChunkSize

        views = viewsFor(self.section)
        viewtype = savedViewType(self.section)
        self.setWindows(views.get('all'))
        self.setDefault(views.get(viewtype))

    def setWatchlistDirty(self, *args, **kwargs):
        if self.section.TYPE == 'movies_shows':
            util.DEBUG_LOG("Library: Watchlist item state changed, setting dirty")
            self.refill = True

    @busy.dialog()
    def doClose(self, **kw):
        with self.lock:
            self.closing = True
            self.tasks.cancel()
        pnUtil.APP.off("watchlist:modified", self.setWatchlistDirty)
        util.MONITOR.off("library.back_home", self.goHomeRoot)
        kodigui.MultiWindow.doClose(self)

    def onFirstInit(self):
        self.setupSidebar()  # the Modern (2027) theme's sidebar, if this template has one
        self.setupSectionTabs()
        pnUtil.APP.on("watchlist:modified", self.setWatchlistDirty)
        util.MONITOR.on("library.back_home", self.goHomeRoot)
        if self.showPanelControl and not self.refill:
            self.showPanelControl.newControl(self)
            self.keyListControl.newControl(self)
            if self._viewPosition is None:
                self.showPanelControl.selectItem(0)
            self.setFocusId(self.VIEWTYPE_BUTTON_ID)
            self.setBoolProperty("initialized", True)
        else:
            self.doRefill()

        if self._viewPosition is not None:
            pos = self._viewPosition
            self._viewPosition = None
            if self.showPanelControl.size():
                pos = min(pos, self.showPanelControl.size() - 1)
                self.showPanelControl.selectItem(pos)
                self.requestChunk(pos)
                item = self.showPanelControl.getListItem(pos)
                if item.dataSource:
                    self.updateBackgroundFrom(item.dataSource)
                self.setFocusId(self.VIEWTYPE_BUTTON_ID)

    def doRefill(self):
        # The previous panel's ListItems are about to be freed and replaced; bump the
        # generation so any caller holding a stale ListItem reference can detect it.
        self._listGeneration += 1
        self.showPanelControl = kodigui.ManagedControlList(self, self.POSTERS_PANEL_ID, 5)

        hideFilterOptions = self.section.TYPE == 'photodirectory' or self.section.TYPE == 'collection'

        self.keyListControl = kodigui.ManagedControlList(self, self.KEY_LIST_ID, 27)
        self.setProperty('disable_playback', self.section.TYPE == 'movies_shows' and '1' or '')
        self.setProperty('subDir', self.subDir and '1' or '')
        self.setProperty('no.options', self.section.TYPE != 'photodirectory' and '1' or '')
        self.setProperty('unwatched.hascount', self.section.TYPE == 'show' and '1' or '')
        util.setGlobalProperty('sort', self.sort)
        self.updateSortIcon()
        # Seed the filter display from current state (value filter + any active booleans),
        # not just unwatched, since boolFilters persists across sessions.
        self.updateFilterDisplay()
        display = self.sortDisplay()
        if display is None:
            self.resetSort()
        else:
            self.setProperty('sort.display', display)
        self.setProperty('media.itemType', ITEM_TYPE or self.section.TYPE)
        self.setProperty('media.type', TYPE_PLURAL.get(ITEM_TYPE or self.section.TYPE, self.section.TYPE))
        self.setProperty('media', self.section.TYPE)
        self.setProperty('hide.filteroptions', hideFilterOptions and '1' or '')

        self.setTitle()
        self.setBoolProperty("initialized", True)
        result = self.fill()
        if result is not False:
            self.refill = False
        if result is False or self.getProperty('no.content') or self.getProperty('no.content.filtered'):
            if self.sidebarList is not None:
                self.setBoolProperty('content.filling', False)
                target = self.TAB_LIST_ID if self.tabList is not None and self.tabList.size() else windowutils.SIDEBAR_LIST_ID
                self.setFocusId(target)
            else:
                self.setFocusId(self.HOME_BUTTON_ID)
        else:
            self.setFocusId(self.POSTERS_PANEL_ID)

    def onReInit(self):
        # back on the grid (from the player, say): Play and "Shuffle All" take a press again
        PlaybackBtnMixin.onReInit(self)
        self._scrubberKey = None
        if self.refill:
            self.doRefill()
        if player.PLAYER.bgmPlaying:
            player.PLAYER.stopAndWait(fade=util.addonSettings.themeMusicFade, deferred=True)

    def onAction(self, action):
        if self.goHomeAction(action):
            return
        if self.backFromSidebar(action):
            return
        try:
            if self.dragging:
                if not action == xbmcgui.ACTION_MOUSE_DRAG:
                    self.dragging = False
                    self.setBoolProperty('dragging', self.dragging)

            moving = action.getId() in MOVE_SET
            if moving and not self.sidebarHasFocus(self.getFocusId()):
                pos = self.showPanelControl.getSelectedPos()
                mli = self.showPanelControl.getItemByPos(pos) if pos is not None else None
                if mli:
                    self.requestChunk(pos)

                    if util.addonSettings.dynamicBackgrounds and mli.dataSource:
                        self.updateBackgroundFrom(mli.dataSource)

                    if self.getFocusId() in (self.POSTERS_PANEL_ID, self.SCROLLBAR_ID):
                        self.updateKey(mli)
                    self.updateItem(mli, pos)
            elif action == xbmcgui.ACTION_MOUSE_DRAG:
                self.onMouseDrag(action)
            elif action == xbmcgui.ACTION_CONTEXT_MENU:
                # item action possible?
                had_action = self.itemOptions()
                if not had_action:
                    if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)):
                        self.lastNonOptionsFocusID = self.lastFocusID
                        self.setFocusId(self.OPTIONS_GROUP_ID)
                        return
                    else:
                        if self.lastNonOptionsFocusID:
                            self.setFocusId(self.lastNonOptionsFocusID)
                            self.lastNonOptionsFocusID = None
                            return
                else:
                    return
            elif self.isWatchedAction(action):
                mli = self.showPanelControl.getSelectedItem()
                if not mli or not mli.dataSource:
                    return
                self.toggleWatched(mli)
                return

            elif action in (xbmcgui.ACTION_NAV_BACK, xbmcgui.ACTION_CONTEXT_MENU):
                if not xbmc.getCondVisibility('ControlGroup({0}).HasFocus(0)'.format(self.OPTIONS_GROUP_ID)) and \
                        (not util.addonSettings.fastBack or action == xbmcgui.ACTION_CONTEXT_MENU):
                    if xbmc.getCondVisibility('Integer.IsGreater(Container(101).ListItem.Property(index),5)'):
                        self.showPanelControl.selectItem(0)
                        return

            if not moving:
                self.updateItem()

        except:
            util.ERROR()

        kodigui.MultiWindow.onAction(self, action)

    def onClick(self, controlID):
        if self.sidebarClicked(controlID):
            return
        if controlID == self.TAB_LIST_ID:
            self.sectionTabClicked()
        elif controlID == self.HOME_BUTTON_ID:
            self.goHome()
        elif controlID == self.POSTERS_PANEL_ID:
            self.showPanelClicked()
        elif controlID == self.KEY_LIST_ID:
            self.keyClicked()
        elif controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()
        elif controlID == self.PLAY_BUTTON_ID:
            self.playButtonClicked()
        elif controlID == self.SHUFFLE_BUTTON_ID:
            self.shuffleButtonClicked()
        elif controlID == self.OPTIONS_BUTTON_ID:
            self.optionsButtonClicked()
        elif controlID == self.VIEWTYPE_BUTTON_ID:
            self.viewTypeButtonClicked()
        elif controlID == self.SORT_BUTTON_ID:
            self.sortButtonClicked()
        elif controlID == self.FILTER1_BUTTON_ID:
            self.filter1ButtonClicked()
        elif controlID == self.ITEM_TYPE_BUTTON_ID:
            self.itemTypeButtonClicked()
        elif controlID == self.SEARCH_BUTTON_ID:
            self.searchButtonClicked()

    def onFocus(self, controlID):
        windowutils.restoreActiveTabOnLeave(self.tabList, self.TAB_LIST_ID, self._previousSidebarFocus, controlID)
        self.trackSidebarFocus(controlID)
        self.lastFocusID = controlID

        if controlID == self.KEY_LIST_ID:
            self.selectKey()

    def onItemChanged(self, mli):
        if not mli:
            return

        if not mli.dataSource or not mli.dataSource.TYPE == 'photo':
            return

        self.showPhotoItemProperties(mli.dataSource)

    def toggleWatched(self, mli, state=None, **kw):
        item = mli.dataSource
        watched = super(LibraryWindow, self).toggleWatched(item, state=state, **kw)
        if watched is None:
            return

        if watched:
            autoRemoveFromWatchlist(item)
        self.updateUnwatchedAndProgress(mli)

    def itemOptions(self):
        mli = self.showPanelControl.getSelectedItem()
        if not mli:
            return True

        if mli.dataSource is None:
            return True

        if kodigui.themeShipsTemplates():
            return self.modern2027ItemOptions(mli)

        if mli.dataSource.TYPE in ('episode', 'season', 'movie', 'show'):
            options = []
            ds = mli.dataSource

            if self.section.TYPE != "movies_shows":
                # we don't want mark watched for watchlist items
                if not mli.getProperty('watched'):
                    options.append({'key': 'mark_watched', 'display': T(32319, "Mark Played")})

                if (ds.isFullyWatched or ds.isWatched or
                        (ds.TYPE in ("show", "season") and 0 < ds.unViewedLeafCount < ds.leafCount)):
                    options.append({'key': 'mark_unwatched', 'display': T(32318, "Mark Unplayed")})
            else:
                options.append({'key': 'remove_from_watchlist', 'display': T(34011, "Remove from watchlist")})

            title = mli.label
            secondary = mli.label2
            if ds.TYPE in ("movie", "show"):
                secondary = mli.getProperty('year')
            elif ds.TYPE == "episode":
                title = ds.defaultTitle
                secondary = mli.getProperty('subtitle')

            label = u"{} ({})".format(six.ensure_str(title), six.ensure_str(secondary))

            choice = dropdown.showDropdown(
                options,
                pos=(660, 441),
                close_direction='none',
                set_dropdown_prop=False,
                header=T(33030, 'Choose action for: {}').format(label),
                align_items="left",
            )

            if choice and choice["key"] in ("mark_watched", "mark_unwatched", "remove_from_watchlist"):
                self.runItemChoice(mli, choice["key"], label)
            return True

    def runItemChoice(self, mli, key, label):
        """Mark Played/Unplayed or Remove from watchlist from the item menu, asked first when the setting's on."""
        if util.getSetting('home_confirm_actions'):
            button = optionsdialog.show(
                T(32319, "Mark Played") if key == "mark_watched"
                else T(34011, "Remove from watchlist")
                if key == "remove_from_watchlist" else T(32318, "Mark Unplayed"),
                label,
                T(32328, 'Yes'),
                T(32329, 'No'),
            )

            if button != 0:
                return

        if key == "mark_watched":
            self.toggleWatched(mli, state=True)

        elif key == "mark_unwatched":
            self.toggleWatched(mli, state=False)

        elif key == "remove_from_watchlist":
            ds = mli.dataSource
            wl_ref = ds.show() if ds.TYPE in ('episode', 'season') else ds
            removeFromWatchlistBlind(wl_ref.guid, wl_ref)
            self.doRefill()

    def modern2027ItemOptions(self, mli):
        """The Modern (2027) theme's item menu (itemmenu.py): PM4K's marking and Remove from watchlist, and Play/Shuffle and Go
        to for the items PM4K's menu has nothing for."""
        rows = itemmenu.options(mli, watchlist=self.section.TYPE == "movies_shows")
        if not rows:
            return True
        choice = itemmenu.choose(mli, rows, self)
        if choice in ("mark_watched", "mark_unwatched", "remove_from_watchlist"):
            self.runItemChoice(mli, choice, itemmenu.heading(mli.dataSource))
        elif choice:
            itemmenu.run(self, mli, choice)
        return True


    def updateKey(self, mli=None):
        mli = mli or self.showPanelControl.getSelectedItem()
        if not mli:
            return

        if self.lastItem != mli:
            self.lastItem = mli
            self.onItemChanged(mli)

        self._writeScrubberKey(mli.getProperty('key'))

        self.selectKey(mli)

    def _writeScrubberKey(self, key):
        if key != self._scrubberKey:
            util.setGlobalProperty('key', key)
            self._scrubberKey = key

    def selectKey(self, mli=None):
        if not mli:
            mli = self.showPanelControl.getSelectedItem()
            if not mli:
                return

        li = self.keyItems.get(mli.getProperty('key'))
        pos = li.pos() if li else None
        if pos and pos != self.keyListControl.getSelectedPosition():
            self.keyListControl.selectItem(pos)

    def sidebarSectionKey(self):
        section = getattr(self, 'section', None)
        return getattr(section, 'key', None)

    def searchButtonClicked(self):
        # a pinned item-type view searches the library it belongs to
        self.processCommand(search.dialog(self, section_id=realSection(self.section).key))

    def updateSortIcon(self):
        """The sort button's direction, for the Modern (2027) theme's two buttons: a button's texture won't read a property."""
        self.setProperty('sort.icon', self.sortDesc and 'desc' or 'asc')

    def setKeyListItems(self, items):
        """The letter scrubber's letters for this fill, and script.plex.sort.alpha, which shows it in the Modern (2027) theme:
        only a fill that gave it letters does."""
        self.keyListControl.reset()
        if items:
            self.keyListControl.addItems(items)
        util.setGlobalProperty('sort.alpha', items and '1' or '')

    def sectionTabModes(self):
        return sectionTabModes(self.section)

    def sectionFoundEmpty(self, empty):
        """The grid found the library's own items empty, or not (no filter, no item type): remembered, and the tabs
        row follows (markSectionEmpty())."""
        if markSectionEmpty(self.section, empty):
            self.setupSectionTabs()

    def setupSectionTabs(self):
        """In onFirstInit(): the Modern (2027) theme's tabs, where the template has them, the one showing marked (current)."""
        from . import windowutils
        if not windowutils.hasControl(self, self.TAB_LIST_ID):
            return
        modes = self.sectionTabModes()
        self.setBoolProperty('hide.section_tabs', not modes)
        if not modes:
            self.tabList = None
            return
        active = 'collections' if ITEM_TYPE == 'collection' else 'library'
        if self.fromCategories:
            active = 'categories'
        self.tabList = kodigui.ManagedControlList(self, self.TAB_LIST_ID, 5)
        fillSectionTabs(self.tabList, self.section, modes, active)

    def sectionTabClicked(self):
        mli = self.tabList and self.tabList.getSelectedItem()
        if not mli:
            return
        mode = mli.getProperty('content.mode')
        if mode == 'recommended':
            self.goRecommended(self.section.key)
        elif self.fromCategories:
            if mode == 'categories':
                self.doClose()
            else:
                self.closeWithCommand(mode)
        elif mode == 'categories':
            self.browseGenres()
        elif mode == 'collections':
            self.switchItemType('collection')
        elif ITEM_TYPE == 'collection':
            self.switchItemType(self.section.TYPE)

    def browseGenres(self):
        from . import genres as genres_window
        previous_type = ITEM_TYPE
        result = opener.handleOpen(genres_window.GenreBrowserWindow, section=realSection(self.section))
        if self.tabList is None:
            self.processCommand(result)
            return
        if previous_type and ITEM_TYPE != previous_type:
            setItemType(previous_type)
        if result in ('library', 'collections'):
            target = 'collection' if result == 'collections' else self.section.TYPE
            if ITEM_TYPE == target:
                self.setupSectionTabs()
            else:
                self.switchItemType(target)
        else:
            self.processCommand(result)

    def keyClicked(self):
        li = self.keyListControl.getSelectedItem()
        if not li:
            return

        mli = self.firstOfKeyItems.get(li.dataSource)
        if not mli:
            return
        pos = mli.pos()

        # This code is a little goofy but what it's trying to do is move the selected item from the
        # jumplist up to the top of the panel and then it requests the chunk for the current position
        # and the chunk for the current position + CHUNK_OVERCOMMIT.  The reason we need to potentially
        # request a different chunk is if the items on the panel are in two different chunks this code
        # will request both chunks so that we don't have blank items.  The requestChunk will only request
        # chunks that haven't already been fetched so if the current position and current position
        # plus the CHUNK_OVERCOMMIT are in the same chunk then the second requestChunk call doesn't
        # do anything.
        chunkOC = getattr(self._current, "CHUNK_OVERCOMMIT", self.CHUNK_OVERCOMMIT)
        self.showPanelControl.selectItem(pos+chunkOC)
        self.showPanelControl.selectItem(pos)
        self.requestChunk(pos)
        self.requestChunk(pos+chunkOC)

        self.setFocusId(self.POSTERS_PANEL_ID)
        self._writeScrubberKey(li.dataSource)

    def playButtonClicked(self, shuffle=False):
        if self.playBtnClicked:
            return

        self.subOptionCache = {}

        self.playBtnClicked = True
        filter_ = self.getFilterOpts()
        sort = self.getSortOpts()
        args = {}
        if filter_:
            args[filter_[0]] = filter_[1]

        if sort:
            args['sort'] = plexlibrary.sortArg(sort)

        if self.section.TYPE == 'movie':
            args['sourceType'] = '1'
        elif self.section.TYPE == 'show':
            args['sourceType'] = '2'
        elif self.section.TYPE != 'collection':
            args['sourceType'] = '8'

        # When the list is filtered by unwatched, play and shuffle button should only play unwatched videos
        if self.boolFilters.get('unwatched'):
            args['unwatched'] = '1'

        pq = playqueue.createPlayQueueForItem(self.section, options={'shuffle': shuffle}, args=args)
        opener.open(pq, auto_play=True, auto_play_open=True)

    def shuffleButtonClicked(self):
        # TV and movie libraries open the Shuffle Mode menu; other section types
        # keep the classic server-side random shuffle.
        if self.section.TYPE == 'show':
            self.shuffleModeSelected()
        elif self.section.TYPE == 'movie':
            self.movieShuffleSelected()
        else:
            self.playButtonClicked(shuffle=True)

    def movieShuffleSelected(self):
        options = [
            {'key': shuffle.MODE_UNWATCHED, 'display': T(35010, "Unwatched")},
            {'key': shuffle.MODE_REWATCH, 'display': T(35011, "Rewatch")},
            {'key': 'classic', 'display': T(35018, "Shuffle All")},
        ]
        choice = dropdown.showDropdown(
            options,
            pos=(660, 441),
            close_direction='none',
            set_dropdown_prop=False,
            header=T(35009, "Shuffle Mode"),
            select_index=0,
            align_items="left",
        )
        if not choice:
            return
        if choice['key'] == 'classic':
            self.playButtonClicked(shuffle=True)
            return
        self.startMovieShuffle(choice['key'])

    def startMovieShuffle(self, mode):
        with busy.BusyContext(delay=True, delay_time=0.2):
            movies = self.section.all(type_=1)
            pool = shuffle.eligible_movies(movies, mode)
            if not pool:
                util.messageDialog(T(35009, "Shuffle Mode"),
                                   T(35013, "No matching items are available for this shuffle mode."))
                return
            ordered = shuffle.pick(pool, len(pool))

        pl = playlist.LocalPlaylist(ordered, self.section.getServer())
        self.processCommand(videoplayer.play(play_queue=pl))

    def shuffleModeSelected(self):
        options = [
            {'key': shuffle.MODE_UNWATCHED, 'display': T(35010, "Unwatched")},
            {'key': shuffle.MODE_REWATCH, 'display': T(35011, "Rewatch")},
            {'key': shuffle.MODE_CATCHUP, 'display': T(35012, "Catchup")},
            {'key': 'classic', 'display': T(35018, "Shuffle All")},
        ]
        choice = dropdown.showDropdown(
            options,
            pos=(660, 441),
            close_direction='none',
            set_dropdown_prop=False,
            header=T(35009, "Shuffle Mode"),
            select_index=0,
            align_items="left",
        )
        if not choice:
            return
        if choice['key'] == 'classic':
            self.playButtonClicked(shuffle=True)
            return
        self.startShuffleMode(choice['key'])

    def startShuffleMode(self, mode):
        section = self.section
        threshold = util.getSetting('shuffle_catchup_episode_threshold', 3)
        series_count = util.getSetting('shuffle_catchup_series_count', 5)
        specials_mode = util.getSetting('tv_specials_order', 'default')

        items = []
        with busy.BusyContext(delay=True, delay_time=0.2):
            shows = section.all(type_=2)
            pool = shuffle.eligible_shows(shows, mode, threshold=threshold)
            if not pool:
                util.messageDialog(T(35009, "Shuffle Mode"),
                                   T(35013, "No shows are available for this shuffle mode."))
                return

            pick_count = series_count if mode == shuffle.MODE_CATCHUP else 1
            start_index = 0
            for show in shuffle.pick(pool, pick_count):
                episodes = show.all()
                if mode == shuffle.MODE_CATCHUP:
                    # Eligibility counts PMS viewedLeafCount (fully-watched leaves only),
                    # so in-progress episodes are dropped here and a show may contribute
                    # fewer episodes than its unwatched count implied. The empty-queue
                    # guard below handles the case where nothing is left to play.
                    episodes = shuffle.unwatched_episodes(episodes)
                episodes = playlist.reorder_with_specials(episodes, mode=specials_mode)
                for ep in episodes:
                    # let the player reach show metadata, mirroring episodes.py
                    ep._show = show
                if not items:
                    # first show that actually contributes: start on its own first real
                    # episode (skip a leading special), not somewhere later in the queue
                    start_index = shuffle.first_regular_index(episodes)
                items.extend(episodes)

        if not items:
            util.messageDialog(T(35009, "Shuffle Mode"),
                               T(35013, "No shows are available for this shuffle mode."))
            return

        pl = playlist.LocalPlaylist(items, section.getServer())
        pl.setCurrent(items[start_index])
        self.processCommand(videoplayer.play(play_queue=pl))

    def optionsButtonClicked(self):
        options = []
        if xbmc.getCondVisibility('Player.HasAudio + MusicPlayer.HasNext'):
            options.append({'key': 'play_next', 'display': T(32325, 'Play Next')})

        if self.section.TYPE == 'photodirectory':
            if options:
                options.append(dropdown.SEPARATOR)
            options.append({'key': 'to_section', 'display': T(32324, u'Go to {0}').format(self.section.getLibrarySectionTitle())})

        choice = dropdown.showDropdown(options, (255, 205))
        if not choice:
            return

        if choice['key'] == 'play_next':
            xbmc.executebuiltin('PlayerControl(Next)')
        elif choice['key'] == 'to_section':
            self.goHome(self.section.getLibrarySectionId())

    MODERN_HEADER_ROW_IDS = (311, 211, 310, 312, 314, 215, 212, 213, 210, 313)
    HEADER_FILTER1_BUTTON_ID = 211
    HEADER_ITEM_TYPE_BUTTON_ID = 312
    HEADER_SORT_BUTTON_ID = 210

    def _headerDropdownPos(self, legacy_pos, modern_pos, control_id=None):
        if kodigui.themeShipsTemplates():
            if control_id is not None:
                target_win = self.__dict__.get('_current') or self
                anchor = kodigui.anchorBelowControl(
                    target_win,
                    control_id,
                    origin=(105, util.vscalei(127.5)),
                    siblings=self.MODERN_HEADER_ROW_IDS,
                    default_height=util.vscalei(65),
                    offset_y=8,
                    align='top-left',
                )
                if anchor is not None:
                    return (anchor[0] + util.hscalei(12), anchor[1] + util.vscalei(10))
            return (util.hxi(modern_pos[0]), util.vscalei(modern_pos[1]))
        return legacy_pos

    def itemTypeButtonClicked(self):
        options = []

        if self.section.TYPE == 'show':
            for t in ('show', 'episode', 'collection'):
                options.append({'type': t, 'display': TYPE_PLURAL.get(t, t)})
            options.append({'type': 'browse_genres', 'display': T(34102, 'Categories')})
        elif self.section.TYPE == 'movie':
            for t in ('movie', 'collection'):
                options.append({'type': t, 'display': TYPE_PLURAL.get(t, t)})
            options.append({'type': 'browse_genres', 'display': T(34102, 'Categories')})
            options.append({'type': 'folder', 'display': TYPE_PLURAL.get('folder', 'folder')})
        elif self.section.TYPE == 'artist':
            for t in ('artist', 'album', 'collection', 'track'):
                options.append({'type': t, 'display': TYPE_PLURAL.get(t, t)})
        elif self.section.TYPE == 'movies_shows':
            for t in ('movies_shows', 'movie', 'show'):
                options.append({'type': t, 'display': TYPE_PLURAL.get(t, t)})
        else:
            return

        curType = self.librarySettings.getItemType()
        modern = kodigui.themeShipsTemplates()
        if modern:
            # the type on screen: a hub's forced type can differ from the library's saved one
            activeType = ITEM_TYPE or self.section.TYPE
            for opt in options:
                if opt['type'] != 'browse_genres':
                    opt['properties'] = {'radio': '1', 'selected': '1' if opt['type'] == activeType else ''}

        selectItem = None
        try:
            selectItem = list(filter(lambda o: o["type"] == curType, options))[0]
        except:
            pass

        pos = self._headerDropdownPos((1280, 106), (260, 198), control_id=self.HEADER_ITEM_TYPE_BUTTON_ID)
        result = dropdown.showDropdown(options, pos, with_indicator=True,
                                       select_item=not self.getBoolProperty('no.content.filtered') and selectItem or None)
        if not result:
            return

        choice = result['type']

        if choice == 'browse_genres':
            self.browseGenres()
            return

        self.switchItemType(choice)

    def switchItemType(self, choice):
        """The grid shows the section's items of this type ('collection', 'episode', ...)."""
        if choice == ITEM_TYPE:
            return

        with self.lock:
            self.tasks.cancel()
            self._listGeneration += 1

            try:
                self.showPanelControl.reset()
            except:
                util.DEBUG_LOG("Couldn't reset showPanelControl on view change")
            self.showPanelControl = None

        self.librarySettings.setItemType(choice)

        # LibrarySettings keys sort and filters by item type, so reset() below restores
        # whatever this type was left in. Only the outgoing type's in-memory filter has to
        # go, otherwise reset() would carry it over ("self.filter or <stored>").
        self.filter = None
        self.reset()
        self.updateFilterDisplay()
        util.setGlobalProperty('sort', self.sort)
        self.updateSortIcon()

        if not self.nextWindow(False):
            if self.sidebarList is not None:
                self.setupSectionTabs()
                self.doRefill()
                return
            if self.tabList:
                self.setupSectionTabs()
            self.setProperty('media.type', TYPE_PLURAL.get(ITEM_TYPE or self.section.TYPE, self.section.TYPE))
            display = self.sortDisplay()
            if display is None:
                # stored sort isn't valid for this item type
                self.resetSort()
            else:
                self.setProperty('sort.display', display)
            self.fill()

    def sortButtonClicked(self):
        desc = 'script.plex/indicators/arrow-down.png'
        asc = 'script.plex/indicators/arrow-up.png'
        ind = self.sortDesc and desc or asc

        options = []
        defSortByOption = {}

        # The static lists below are the fallback for when the server has no /sorts answer (old PMS, request
        # failed) and for the section types usesServerSorts() excludes.
        serverOptions = self.usesServerSorts() and self.serverSortOptions() or []

        if serverOptions:
            for opt in serverOptions:
                option = dict(opt, indicator=self.sort == opt['type'] and ind or '')
                defSortByOption[opt['type']] = opt['defSortDesc']
                options.append(option)
        elif self.section.TYPE == 'movie':
            searchTypes = ['titleSort', 'year', 'originallyAvailableAt', 'rating', 'audienceRating', 'userRating',
                           'contentRating', 'duration', 'viewOffset', 'viewCount', 'addedAt', 'lastViewedAt',
                           'mediaHeight', 'mediaBitrate', 'random']
            if ITEM_TYPE == 'collection':
                searchTypes = ['titleSort', 'addedAt', 'contentRating']

            for stype in searchTypes:
                option = SORT_KEYS['movie'].get(stype).copy()
                option['type'] = stype
                option['indicator'] = self.sort == stype and ind or ''
                defSortByOption[stype] = option.get('defSortDesc')
                options.append(option)
        elif self.section.TYPE == 'show':
            searchTypes = ['titleSort', 'year', 'originallyAvailableAt', 'rating', 'audienceRating', 'userRating',
                           'contentRating', 'unviewedLeafCount', 'episode.addedAt',
                           'addedAt', 'lastViewedAt', 'random']
            if ITEM_TYPE == 'episode':
                searchTypes = ['titleSort', 'show.titleSort', 'addedAt', 'originallyAvailableAt', 'lastViewedAt',
                               'rating', 'audienceRating', 'userRating', 'mediaBitrate', 'random']
            elif ITEM_TYPE == 'collection':
                searchTypes = ['titleSort', 'addedAt']

            for stype in searchTypes:
                option = SORT_KEYS['show'].get(stype, SORT_KEYS['movie'].get(stype, {})).copy()
                if not option:
                    continue
                option['type'] = stype
                option['indicator'] = self.sort == stype and ind or ''
                defSortByOption[stype] = option.get('defSortDesc')
                options.append(option)
        elif self.section.TYPE == 'artist':
            searchTypes = ['titleSort', 'userRating', 'addedAt', 'lastViewedAt', 'viewCount', 'random']
            if ITEM_TYPE == 'album':
                searchTypes = ['titleSort', 'artist.titleSort', 'addedAt', 'lastViewedAt', 'viewCount',
                               'originallyAvailableAt', 'rating', 'random']
            elif ITEM_TYPE == 'collection':
                searchTypes = ['titleSort', 'addedAt']
            elif ITEM_TYPE == 'track':
                searchTypes = ['titleSort', 'addedAt', 'lastViewedAt', 'viewCount']

            for stype in searchTypes:
                option = SORT_KEYS['artist'].get(stype, SORT_KEYS['movie'].get(stype)).copy()
                option['type'] = stype
                option['indicator'] = self.sort == stype and ind or ''
                defSortByOption[stype] = option.get('defSortDesc')
                options.append(option)
        elif self.section.TYPE == 'photo':
            searchTypes = ['addedAt', 'originallyAvailableAt', 'photo.titleSort', 'mediaCount']
            for stype in searchTypes:
                option = SORT_KEYS['photo'].get(stype, SORT_KEYS['movie'].get(stype)).copy()
                option['type'] = stype
                option['indicator'] = self.sort == stype and ind or ''
                defSortByOption[stype] = option.get('defSortDesc')
                options.append(option)
        elif self.section.TYPE == 'movies_shows':
            searchTypes = self.section.ALLOWED_SORT
            for stype in searchTypes:
                option = SORT_KEYS['movies_shows'].get(stype, SORT_KEYS['movie'].get(stype)).copy()
                option['type'] = stype
                option['indicator'] = self.sort == stype and ind or ''
                defSortByOption[stype] = option.get('defSortDesc')
                options.append(option)
        else:
            return

        selectItem = None
        try:
            selectItem = list(filter(lambda o: o["type"] == self.sort, options))[0]
        except:
            pass

        pos = self._headerDropdownPos((1280, 106), (410, 198), control_id=self.HEADER_SORT_BUTTON_ID)
        result = dropdown.showDropdown(options, pos, with_indicator=True,
                                       select_item=not self.getBoolProperty('no.content.filtered') and selectItem or None)
        if not result:
            return

        choice = result['type']

        if choice == self.sort:
            self.sortDesc = not self.sortDesc
        else:
            self.sortDesc = defSortByOption.get(choice, False)

        if choice == "random":
            self.section.clearCache()
        self.sort = choice

        self.librarySettings.setSetting('sort', self.sort)
        self.librarySettings.setSetting('sort.desc', self.sortDesc)

        util.setGlobalProperty('sort', choice)
        self.updateSortIcon()
        self.setProperty('sort.display', result['title'])

        self.sortShowPanel(choice, True)

    def viewTypeButtonClicked(self):
        if self.sidebarList is not None:
            self._viewPosition = self.showPanelControl.getSelectedPos() or 0
        for task in self.tasks:
            if task.isValid():
                task.cancel()
                self.refill = True

        with self.lock:
            self._listGeneration += 1
            self.showPanelControl.invalidate()
            win = self.nextWindow()

        util.setSetting(viewSettingKey(self.section), win.VIEWTYPE)

    def sortShowPanel(self, choice, force_refresh=False):
        if force_refresh or self.showPanelControl.size() == 0:
            self.fillShows()
            return

        # inline sorting is disabled; this code will never be reached

        if choice == 'addedAt':
            self.showPanelControl.sort(lambda i: i.dataSource.addedAt, reverse=self.sortDesc)
        elif choice == 'originallyAvailableAt':
            self.showPanelControl.sort(lambda i: i.dataSource.get('originallyAvailableAt'), reverse=self.sortDesc)
        elif choice == 'lastViewedAt':
            self.showPanelControl.sort(lambda i: i.dataSource.get('lastViewedAt'), reverse=self.sortDesc)
        elif choice == 'viewCount':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title)
            self.showPanelControl.sort(lambda i: i.dataSource.get('viewCount').asInt(), reverse=self.sortDesc)
        elif choice == 'titleSort':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title, reverse=self.sortDesc)
            self.keyListControl.sort(lambda i: i.getProperty('original'), reverse=self.sortDesc)
        elif choice == 'show.titleSort':
            self.showPanelControl.sort(lambda i: i.label, reverse=self.sortDesc)
            self.keyListControl.sort(lambda i: i.getProperty('original'), reverse=self.sortDesc)
        elif choice == 'artist.titleSort':
            self.showPanelControl.sort(lambda i: i.label, reverse=self.sortDesc)
            self.keyListControl.sort(lambda i: i.getProperty('original'), reverse=self.sortDesc)
        elif choice == 'rating':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title)
            self.showPanelControl.sort(lambda i: i.dataSource.get('rating').asFloat(), reverse=self.sortDesc)
        elif choice == 'audienceRating':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title)
            self.showPanelControl.sort(lambda i: i.dataSource.get('audienceRating').asFloat(), reverse=self.sortDesc)
        elif choice == 'userRating':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title)
            self.showPanelControl.sort(lambda i: i.dataSource.get('userRating').asFloat(), reverse=self.sortDesc)
        elif choice == 'contentRating':
            self.showPanelControl.sort(lambda i: i.dataSource.get('titleSort') or i.dataSource.title)
            self.showPanelControl.sort(lambda i: i.dataSource.get('contentRating'), reverse=self.sortDesc)
        elif choice == 'mediaHeight':
            self.showPanelControl.sort(lambda i: i.dataSource.maxHeight, reverse=self.sortDesc)
        elif choice == 'duration':
            self.showPanelControl.sort(lambda i: i.dataSource.duration.asInt(), reverse=self.sortDesc)
        elif choice == 'unviewedLeafCount':
            self.showPanelControl.sort(lambda i: i.dataSource.unViewedLeafCount, reverse=self.sortDesc)

        self.showPanelControl.selectItem(0)
        self.setFocusId(self.POSTERS_PANEL_ID)
        self.backgroundSet = False
        self.setBackground([item.dataSource for item in self.showPanelControl], 0,
                           randomize=not util.addonSettings.dynamicBackgrounds)

    def subOptionCallback(self, option):
        check = 'script.plex/home/device/check.png'
        options = None
        subKey = None
        if self.filter and self.filter.get('sub'):
            subKey = self.filter['sub']['val']

        ftype = self._filterTypeByKey.get(option['type'])
        if ftype and ftype != 'boolean':
            # cache suboptions
            ck = (self.librarySettings.getItemType() or self.section.TYPE, option['type'])
            if ck in self.subOptionCache:
                options = self.subOptionCache[ck]
            else:
                options = [{'val': o.key, 'display': o.title, 'indicator': o.key == subKey and check or ''} for o in
                            self.section.listChoices(option['type'],
                                                     libtype=self.librarySettings.getItemType() or self.section.TYPE)]
                self.subOptionCache[ck] = options

            if not options:
                options = [{'val': None, 'display': T(32375, 'No filters available'), 'ignore': True}]

        return options

    def _filterLabel(self, fkey, server_title):
        # Hybrid labels: use pm4k's localized strings for filters we have ids for
        # (keeps wording/translations consistent), and fall back to the server's
        # own title for any filter we don't recognise (e.g. atmos, codec filters).
        known = FILTER_LABELS.get(fkey)
        if known:
            sid, fallback = known
            return T(sid, fallback) if sid else fallback
        return server_title or fkey

    def filter1ButtonClicked(self):
        check = 'script.plex/home/device/check.png'
        modern = kodigui.themeShipsTemplates()
        pos = self._headerDropdownPos((980, 106), (105, 198), control_id=self.HEADER_FILTER1_BUTTON_ID)

        libtype = self.librarySettings.getItemType()
        try:
            filters = self.section.listFilters(libtype=libtype)
        except Exception:
            util.ERROR('filter1ButtonClicked: listFilters failed')
            filters = None

        self._filterTypeByKey = {}

        if not filters:
            util.DEBUG_LOG('No filters available for section {0}', self.section.key)
            dropdown.showDropdown(
                [{'val': None, 'display': T(32375, 'No filters available'), 'ignore': True}],
                pos)
            return

        # Group boolean toggles (HDR/DOVI/Atmos/Unwatched/...) at the top, separated from
        # the value filters (genre/year/...). Server order is preserved within each group.
        boolOptions = []
        valueOptions = []

        for f in filters:
            fkey = f.filter
            ftype = f.filterType
            if not fkey:
                continue
            # Folder location filtering is admin-oriented; only surface it for admins.
            if fkey == 'location' and not pnUtil.ACCOUNT.isAdmin:
                continue

            self._filterTypeByKey[fkey] = ftype
            label = self._filterLabel(fkey, f.title)

            if ftype == 'boolean':
                active = bool(self.boolFilters.get(fkey))
                if modern:
                    boolOptions.append({
                        'type': fkey,
                        'display': label,
                        'indicator': '',
                        'is_bool': True,
                        'properties': {'toggle': '1', 'checked': '1' if active else ''},
                    })
                else:
                    # Caps signals these are combinable toggles, distinct from the
                    # single-select (title-case) value categories.
                    boolOptions.append({'type': fkey, 'display': label.upper(),
                                        'indicator': active and check or '',
                                        'is_bool': True})
            else:
                active = self.filter and self.filter.get('type') == fkey
                valueOptions.append({'type': fkey, 'display': label, 'is_sub_list': True,
                                     'indicator': active and check or ''})

        options = []
        if self.filter or any(self.boolFilters.values()):
            clear_label = T(32376, 'Clear Filter') if modern else T(32376, 'CLEAR FILTER').upper()
            options.append({'type': 'clear_filter', 'display': clear_label,
                            'indicator': 'script.plex/indicators/remove.png'})
            options.append(None)  # Separator

        options.extend(boolOptions)
        if boolOptions and valueOptions:
            options.append(None)  # Separator between toggles and value filters
        options.extend(valueOptions)

        result = dropdown.showDropdown(options, pos, with_indicator=True,
                                       suboption_callback=self.subOptionCallback,
                                       select_item=not self.getBoolProperty('no.content.filtered') and self.filter or None,
                                       open_sublists=not self.getBoolProperty('no.content.filtered'))
        if not result:
            return

        choice = result['type']

        if choice == 'clear_filter':
            self.clearFilters(skip_display=True)
        elif result.get('is_bool') or self._filterTypeByKey.get(choice) == 'boolean':
            if self.boolFilters.get(choice):
                del self.boolFilters[choice]
            else:
                self.boolFilters[choice] = True
            self.librarySettings.setSetting('filter.bools', self.boolFilters)
        else:
            self.filter = result
            self.librarySettings.setSetting('filter', self.filter)

        self.updateFilterDisplay()

        if self.filter or choice == 'clear_filter' or result.get('is_bool') or self._filterTypeByKey.get(choice) == 'boolean':
            self.fill()

    def clearFilters(self, skip_display=False):
        self.filter = None
        self.boolFilters = {}
        self.librarySettings.setSetting('filter.bools', self.boolFilters)
        self.librarySettings.setSetting('filter', None)
        if not skip_display:
            self.updateFilterDisplay()

    def resetSort(self):
        self.sort = 'titleSort'
        self.sortDesc = False

        self.librarySettings.setSetting('sort', self.sort)
        self.librarySettings.setSetting('sort.desc', self.sortDesc)

        util.setGlobalProperty('sort', self.sort)
        self.updateSortIcon()
        self.setProperty('sort.display', self.sortDisplay())

    def updateFilterDisplay(self):
        boolLabels = [self._filterLabel(k, k) for k, on in self.boolFilters.items() if on]
        if self.filter:
            disp = self.filter['display']
            if self.filter.get('sub'):
                disp = u'{0}: {1}'.format(disp, self.filter['sub']['display'])
            self.setProperty('filter1.display', disp)
            self.setProperty('filter2.display', ", ".join(boolLabels))
        else:
            self.setProperty('filter2.display', '')
            if not boolLabels:
                boolLabels = [T(32345, 'All')]
            self.setProperty('filter1.display', ", ".join(boolLabels))

    def showPanelClicked(self):
        mli = self.showPanelControl.getSelectedItem()
        if not mli or not mli.dataSource:
            return

        sectionType = self.section.TYPE

        updateUnwatchedAndProgress = False
        # Remember the panel generation before we open any (modal) child window. If the
        # panel gets rebuilt while we're away (e.g. a watchlist item auto-removed on full
        # watch triggers doRefill via onReInit), `mli` below is backed by a freed ListItem
        # and must not be touched - doing so hard-crashes Kodi (SIGSEGV in
        # CGUIListItem::SetProperty).
        listGeneration = self._listGeneration

        self.subOptionCache = {}

        extra_kwargs = {}

        # watchlist
        if sectionType == 'movies_shows':
            extra_kwargs['from_watchlist'] = True
            extra_kwargs['directly_from_watchlist'] = True
            extra_kwargs['external_item'] = True

        # a card of several copies opens the one it stands for, or asks which edition (other items come back as they are)
        opened = version_groups.open_card(mli.dataSource)
        if opened is None:
            return

        if mli.dataSource.TYPE == 'collection':
            prevItemType = self.librarySettings.getItemType() or ITEM_TYPE
            self.processCommand(opener.open(mli.dataSource))
            self.librarySettings.setItemType(prevItemType)
        elif self.section.TYPE == 'show' or mli.dataSource.TYPE == 'show' or mli.dataSource.TYPE == 'season' or mli.dataSource.TYPE == 'episode':
            if ITEM_TYPE == 'episode' or mli.dataSource.TYPE == 'episode' or mli.dataSource.TYPE == 'season':
                self.openItem(mli.dataSource)
            else:
                self.processCommand(opener.handleOpen(subitems.ShowWindow, media_item=opened, parent_list=self.showPanelControl, **extra_kwargs))
            if mli.dataSource.TYPE != 'season': # NOTE: A collection with Seasons doesn't have the leafCount/viewedLeafCount until you actually go into the season so we can't update the unwatched count here
                updateUnwatchedAndProgress = True
        elif self.section.TYPE == 'movie' or mli.dataSource.TYPE == 'movie':
            datasource = opened
            if datasource.isDirectory() and kodigui.themeShipsTemplates():
                # the Modern (2027) theme's folder screen
                self.processCommand(opener.handleOpen(collection.subDirWindowFor(self.section),
                                                      section=collection.buildSubDirSection(self.section, datasource)))
            elif datasource.isDirectory():
                cls = self.section.__class__
                section = cls(self.section.data, self.section.initpath, self.section.server, self.section.container)
                sectionId = section.key
                if not sectionId.isdigit():
                    sectionId = section.getLibrarySectionId()

                section.set('librarySectionID', sectionId)
                section.key = datasource.key
                section.title = datasource.title

                self.processCommand(opener.handleOpen(LibraryWindow, windows=self._windows, default_window=self._next, section=section, filter_=self.filter, subDir=True))
                self.librarySettings.setItemType(self.librarySettings.getItemType() or ITEM_TYPE)
            else:
                self.processCommand(opener.handleOpen(preplay.PrePlayWindow if not sectionType == 'movies_shows' else preplay.PrePlayWindowWL, video=datasource, parent_list=self.showPanelControl, **extra_kwargs))
                updateUnwatchedAndProgress = True
        elif self.section.TYPE == 'artist' or mli.dataSource.TYPE == 'artist' or mli.dataSource.TYPE == 'album' or mli.dataSource.TYPE == 'track':
            if ITEM_TYPE == 'album' or mli.dataSource.TYPE == 'album' or mli.dataSource.TYPE == 'track':
                self.openItem(mli.dataSource)
            else:
                self.processCommand(opener.handleOpen(subitems.ArtistWindow, media_item=mli.dataSource, parent_list=self.showPanelControl))
        elif self.section.TYPE in ('photo', 'photodirectory'):
            self.showPhoto(mli.dataSource)

        if self._closeSignalled:
            return

        if not mli:
            return

        if self._listGeneration != listGeneration:
            # Panel was rebuilt while the child window was open; `mli` is stale. The fresh
            # panel already reflects current watched/progress state, so nothing to do.
            return

        if mli.dataSource and not mli.dataSource.exists():
            self.showPanelControl.removeItem(mli.pos())
            return

        if updateUnwatchedAndProgress:
            self.updateUnwatchedAndProgress(mli)

    def showPhoto(self, photo):
        self.subOptionCache = {}
        if isinstance(photo, plexnet.photo.Photo) or photo.TYPE == 'clip':
            self.processCommand(opener.open(photo))
        else:
            self.processCommand(opener.sectionClicked(photo))

    def updateUnwatchedAndProgress(self, mli):
        mli.dataSource.reload()
        if mli.dataSource.isWatched:
            mli.setProperty('unwatched', '')
            mli.setProperty('unwatched.count', '')
        else:
            if self.section.TYPE == 'show' or mli.dataSource.TYPE == 'show' or mli.dataSource.TYPE == 'season':
                mli.setProperty('unwatched.count', str(mli.dataSource.unViewedLeafCount))
                mli.setBoolProperty('unwatched.count.large', mli.dataSource.unViewedLeafCount > 999)
            else:
                mli.setProperty('unwatched', '1')
        mli.setBoolProperty('watched', mli.dataSource.isPlayed)
        mli.setProperty('progress', util.getProgressImage(mli.dataSource))

    def setTitle(self):
        self.setProperty('screen.title', self.section.title.upper())

        self.updateFilterDisplay()

    def updateItem(self, mli=None, pos=None):
        mli = mli or self.showPanelControl.getSelectedItem()
        if not mli or mli.dataSource:
            return

        if pos is None:
            pos = mli.pos()
        for task in self.tasks:
            if task.contains(pos):
                util.DEBUG_LOG('Moving task to front: {0}', task)
                backgroundthread.BGThreader.moveToFront(task)
                break

    def setBackground(self, items, position, randomize=True):
        if self.backgroundSet:
            return

        if randomize:
            item = random.choice(items)
            self.updateBackgroundFrom(item)
        else:
            # we want the first item of the first chunk
            if position != 0:
                return

            self.updateBackgroundFrom(items[0])
        self.backgroundSet = True

    def fill(self):
        self._scrubberKey = None
        self.backgroundSet = False

        if self.section.TYPE in ('photo', 'photodirectory'):
            return self.fillPhotos()
        else:
            return self.fillShows()

    def getFilterOpts(self):
        if not self.filter:
            return None

        if not self.filter.get('sub'):
            #util.DEBUG_LOG('Filter missing sub-filter data')
            return self.filter['type'], "1"

        if isinstance(self.filter['sub']['val'], six.string_types) and self.filter['sub']['val'].startswith("/"):
            return self.filter['type'], self.filter['sub']['val']
        return self.filter['type'], six.moves.urllib.parse.unquote_plus(self.filter['sub']['val'])

    def getSortOpts(self):
        if not self.sort:
            return None

        key = self.sort
        if self.usesServerSorts():
            # The server's canonical key rather than the short one self.sort holds: for Album Artist that's the
            # compound 'artist.titleSort,album.titleSort,album.index,...', which pins the secondary order (and what
            # :desc flips, see plexlibrary.sortArg()) to the server's own definition.
            for opt in self.serverSortOptions():
                if opt['type'] == key:
                    key = opt['serverKey']
                    break

        return (key, self.sortDesc and 'desc' or 'asc')

    def usesServerSorts(self):
        """Whether this section's sort menu comes from the server (/sorts?includeAdvanced=1) rather than the static
        lists in sortButtonClicked(): every real library section. With includeAdvanced the server's list is a superset
        of the static one for every item type (checked against PMS 1.43.4), adding the sorts the static lists lacked
        for episodes, albums and especially tracks.

        Not for: the watchlist (not a library section), folder sections (subDir - their key is a path), a section whose
        key isn't a number (a server answering /sorts in its own way keeps the static lists), and collections, where
        the server only advertises Title but Date Added and Content Rating work too."""
        return self.section.TYPE in ('movie', 'show', 'artist', 'photo') \
            and bool(self.section.key) and self.section.key.isdigit() \
            and self.librarySettings.getItemType() != 'collection'

    def serverSortOptions(self):
        """The sorts the server advertises for the current section and item type, as dropdown option dicts in server
        order, or [] when it has nothing usable (old server, request failed) so callers fall back to the static lists.

        'type' is the leading component of the server key - 'artist.titleSort' for the compound Album Artist sort - and
        is what self.sort holds and LibrarySettings persists, so every existing reader of self.sort works unchanged;
        only getSortOpts() expands it to the full 'serverKey'. Labels come from SORT_KEYS where there's a translated
        one, else the server's own title."""
        libtype = self.librarySettings.getItemType() or self.section.TYPE
        try:
            sorts = self.section.listSorts(libtype=libtype)
        except Exception:
            util.ERROR('serverSortOptions: listSorts failed')
            return []

        options = []
        seen = set()
        for srt in sorts:
            serverKey = srt.key
            if not serverKey:
                continue
            key = serverKey.split(',')[0]
            if key in seen:
                continue
            seen.add(key)
            known = SORT_KEYS[self.section.TYPE].get(key) or SORT_KEYS['movie'].get(key) or {}
            title = srt.title or key
            options.append({
                'type': key,
                'serverKey': serverKey,
                'title': known.get('title', title),
                'display': known.get('display', title),
                'defSortDesc': srt.defaultDirection == 'desc',
            })
        return options

    def sortDisplay(self):
        """The sort button's label for self.sort: the translated SORT_KEYS title where there's one, else the server's
        title for that sort, else None - the key is unknown to both, so the caller resets the sort."""
        known = SORT_KEYS.get(self.section.TYPE, {}).get(self.sort) or SORT_KEYS['movie'].get(self.sort)
        if known:
            return known['title']
        if self.usesServerSorts():
            for opt in self.serverSortOptions():
                if opt['type'] == self.sort:
                    return opt['title']
        return None


    def getDefChunkSize(self, size):
        return self.DEFAULT_ITEMS_CHUNK_SIZE if size < 1000 else self.DEFAULT_ITEMS_CHUNK_SIZE_BIG

    @property
    def thumb_fallback(self):
        return 'script.plex/thumb_fallbacks/{0}.png'.format(TYPE_KEYS.get(self.section.type, TYPE_KEYS['movie'])['fallback'])

    def fillShows(self):
        try:
            return self._fillShows()
        except plexnet.exceptions.RateLimited as error:
            self.setBoolProperty('content.filling', False)
            self.refill = True
            if not error.from_cooldown:
                util.messageDialog(T(34000, 'Watchlist'),
                                   T(35050, 'Plex is temporarily limiting Watchlist requests. Try again in {} seconds.').format(error.retry_after))
            return False

    def showEmptyGrid(self, request_failed=False):
        if self.sidebarList is not None:
            self.setProperty('items.count', '0')
        self._cancelGridTasks()
        self.showPanelControl.reset()
        self.setKeyListItems([])

        item_type = self.librarySettings.getItemType()
        if self.sidebarList is not None and item_type == self.section.TYPE:
            item_type = None
        if self.filter or any(self.boolFilters.values()) or item_type:
            self.setBoolProperty('no.content.filtered', True)
        else:
            self.setBoolProperty('no.content', True)
            if not request_failed:
                self.sectionFoundEmpty(True)

    @busy.dialog()
    def _fillShows(self):
        self.setBoolProperty('no.content', False)
        self.setBoolProperty('no.content.filtered', False)
        self.setBoolProperty('content.filling', True)
        items = []
        jitems = []
        self.keyItems = {}
        self.firstOfKeyItems = {}
        totalSize = 0
        self.alreadyFetchedChunkList = set()
        self.finalChunkPosition = 0

        type_ = getQueryItemType(self.section)
        # supplying this type kills all results (bug: 2025/10/21)
        if type_ == plexobjects.SEARCHTYPES["photo"]:
            type_ = None

        tasks = []

        # boolean filters (hdr/dovi/unwatched/inProgress/...) flow through as a dict
        bool_filters = self.boolFilters
        collections_tab = self.tabList is not None and ITEM_TYPE == 'collection'
        if collections_tab or self.sort != 'titleSort' or ITEM_TYPE in ('folder', 'episode') or self.subDir \
            or self.section.TYPE in ("collection", "movies_shows"):
            if ITEM_TYPE == 'folder':
                sectionAll = self.section.folder(0, 0, self.subDir)
            else:
                sectionAll = self.section.all(0, 0, filter_=self.getFilterOpts(), sort=self.getSortOpts(),
                                              type_=type_, bool_filters=bool_filters)

            totalSize = sectionAll.totalSize.asInt()

            if not totalSize:
                self.showEmptyGrid()
                return
            else:
                self.sectionFoundEmpty(False)
                for startPosition in range(0, totalSize, self.getDefChunkSize(totalSize)):
                    tasks.append(CreateDefaultItemsTask().setup(startPosition, self.getDefChunkSize(totalSize), totalSize, self.thumb_fallback, self._defaultItemsCallback))
        else:
            # find library collection mode setting, as we need to force-feed the collection type to the jumpList,
            # if collection_mode is 2, otherwise the returned item count differs from /all with the same parameters
            collection_mode = self.section.settings.get("collectionMode",
                                                       {"value": plexobjects.PlexValue(2)})["value"].asInt()

            jl_type = type_
            # collectionMode ("hide items which are in collections") is a movie/show library pref; music and photo
            # sections have none in /prefs, so the default of 2 above would make one up for them - and the merged type
            # it leads to makes the server 500 on the artist-joined Album Artist sort
            if self.section.TYPE != 'artist' and collection_mode == 2 \
                    and not (self.filter or self.boolFilters.get('unwatched')):
                jl_type = getQueryItemType(self.section, fallback_to_section_type=True, force_include_collections=True)

            jumpList = self.section.jumpList(filter_=self.getFilterOpts(), sort=self.getSortOpts(),
                                             type_=jl_type, bool_filters=bool_filters)

            if not jumpList:
                self.showEmptyGrid(request_failed=jumpList is None)
                if jumpList is None:
                    util.messageDialog("Error", "There was an error.")

                return

            self.sectionFoundEmpty(False)
            idx = 0
            for kidx, ji in enumerate(jumpList):
                ji_size = ji.size.asInt()
                mli = kodigui.ManagedListItem(ji.title, data_source=ji.key)
                mli.setProperty('key', ji.key)
                mli.setProperty('index', str(kidx))
                mli.setProperty('original', '{0:02d}'.format(kidx))
                self.keyItems[ji.key] = mli
                jitems.append(mli)
                totalSize += ji_size

                tasks.append(CreateDefaultItemsTask().setup(idx, ji.size.asInt(), totalSize, self.thumb_fallback, self._defaultItemsCallback, key=ji.key))
                idx += ji_size

            util.DEBUG_LOG('JumpList item size: {}', totalSize)

            self._writeScrubberKey(jumpList[0].key)

        self.setProperty("items.count", str(totalSize))

        generation = self._cancelGridTasks()
        self.versionWatchlist = None
        if self.section.TYPE == 'movies_shows' and version_ranking.enabled(plexapp.SERVERMANAGER.selectedServer, 'watchlist'):
            self.versionWatchlist = version_groups.PagedCards(totalSize)
        self.showPanelControl.reset()
        self.keyListControl.reset()

        placeholders_ready = threading.Event()
        filled = False

        page_end = min(self.CHUNK_SIZE, totalSize)
        # Fill the visible rows before parsing up to 540 movies or shows. Keep
        # subsequent pages aligned with the user's configured chunk size.
        poster_grid = self.sidebarList is not None and ITEM_TYPE in ('movie', 'show')
        initial_size = min(24, page_end) if poster_grid else self.CHUNK_SIZE

        def apply_first_page(items, start):
            placeholders_ready.wait()
            if not filled:
                return
            self._chunkCallback(items, start, generation=generation)
            if initial_size < page_end and items and len(items) < page_end:
                with self.lock:
                    if self.closing or generation != self._listGeneration:
                        return
                    remainder = self._chunkRequest(len(items), size=page_end - len(items))
                    self.tasks.add(remainder)
                    backgroundthread.BGThreader.addTasksToFront([remainder])

        first_page = self._chunkRequest(0, callback=apply_first_page, size=initial_size)
        self.tasks.add(first_page)
        retrieve_all = util.addonSettings.retrieveAllMediaUpFront
        if not retrieve_all:
            self.finalChunkPosition = ((totalSize - 1) // self.CHUNK_SIZE) * self.CHUNK_SIZE
            self.alreadyFetchedChunkList.add(0)
        backgroundthread.BGThreader.addTasksToFront([first_page])
        # Each native addItems rebinds the entire grid. Assemble the alphabetical
        # ranges offscreen, then bind them together before the first page is applied.
        first_of_key = {}

        def collect_placeholders(batch, key, first):
            items.extend(batch)
            if first is not None:
                first_of_key[key] = first

        try:
            for task in tasks:
                if self.closing or generation != self._listGeneration or util.MONITOR.abortRequested():
                    return
                task.callback = collect_placeholders if poster_grid else partial(task.callback, generation=generation)
                task.run()
            with self.lock:
                if self.closing or generation != self._listGeneration:
                    return
                if poster_grid:
                    self.firstOfKeyItems.update(first_of_key)
                    self.showPanelControl.addItems(items)
                self.setKeyListItems(jitems)
                self.showPanelControl.selectItem(0)
                self.setFocusId(self.POSTERS_PANEL_ID)
                filled = True
        finally:
            if not filled:
                first_page.cancel()
            placeholders_ready.set()

        if retrieve_all:
            rest = [self._chunkRequest(start) for start in range(self.CHUNK_SIZE, totalSize, self.CHUNK_SIZE)]
            if rest:
                self.tasks.add(rest)
                backgroundthread.BGThreader.addTasksToFront(rest)

    def _cancelGridTasks(self):
        with self.lock:
            self.tasks.cancel()
            self._listGeneration += 1
            return self._listGeneration

    def showPhotoItemProperties(self, photo):
        if photo.isFullObject():
            return

        generation = self._listGeneration

        def apply_photo(loaded):
            with self.lock:
                if not self.closing and generation == self._listGeneration:
                    self._showPhotoItemProperties(loaded)

        task = PhotoPropertiesTask().setup(photo, apply_photo)
        self.tasks.add(task)
        backgroundthread.BGThreader.addTasksToFront([task])

    def _showPhotoItemProperties(self, photo):
        mli = self.showPanelControl.getSelectedItem()
        if not mli or not mli.dataSource.TYPE == 'photo':
            for mli in self.showPanelControl:
                if mli.dataSource == photo:
                    break
            else:
                return

        mli.setProperty('camera.model', photo.media[0].model)
        mli.setProperty('camera.lens', photo.media[0].lens)

        attrib = []
        if photo.media[0].height:
            attrib.append(u'{0} x {1}'.format(photo.media[0].width, photo.media[0].height))

        orientation = photo.media[0].parts[0].orientation
        if orientation:
            attrib.append(u'{0} Mo'.format(orientation))

        container = photo.media[0].container_ or os.path.splitext(photo.media[0].parts[0].file)[-1][1:].lower()
        if container == 'jpg':
            container = 'jpeg'
        attrib.append(container.upper())
        if attrib:
            mli.setProperty('photo.dims', u' \u2022 '.join(attrib))

        settings = []
        if photo.media[0].iso:
            settings.append('ISO {0}'.format(photo.media[0].iso))
        if photo.media[0].aperture:
            settings.append('{0}'.format(photo.media[0].aperture))
        if photo.media[0].exposure:
            settings.append('{0}'.format(photo.media[0].exposure))
        mli.setProperty('camera.settings', u' \u2022 '.join(settings))
        mli.setProperty('photo.summary', photo.get('summary'))

    @busy.dialog()
    def fillPhotos(self):
        self.setBoolProperty('no.content', False)
        self.setBoolProperty('no.content.filtered', False)
        items = []
        keys = []
        self.firstOfKeyItems = {}
        idx = 0

        if self.section.TYPE == 'photodirectory':
            photos = self.section.all()
        else:
            photos = self.section.all(filter_=self.getFilterOpts(), sort=self.getSortOpts(), bool_filters=self.boolFilters)

        if not photos:
            return

        photo = random.choice(photos)
        self.updateBackgroundFrom(photo)
        thumbDim = TYPE_KEYS.get(self.section.type, TYPE_KEYS['movie'])['thumb_dim']
        fallback = 'script.plex/thumb_fallbacks/{0}.png'.format(TYPE_KEYS.get(self.section.type, TYPE_KEYS['movie'])['fallback'])

        if not photos:
            if self.filter or any(self.boolFilters.values()):
                self.setBoolProperty('no.content.filtered', True)
            else:
                self.setBoolProperty('no.content', True)
            return

        self.setProperty("items.count", photos.totalSize)

        for photo in photos:
            title = photo.title
            if photo.TYPE == 'photodirectory':
                thumb = photo.composite.asTranscodedImageURL(*thumbDim)
                mli = kodigui.ManagedListItem(title, thumbnailImage=thumb, data_source=photo)
                mli.setProperty('is.folder', '1')
            else:
                thumb = photo.defaultThumb.asTranscodedImageURL(*thumbDim)
                label2 = util.cleanLeadingZeros(photo.originallyAvailableAt.asDatetime('%d %B %Y'))
                mli = kodigui.ManagedListItem(title, label2, thumbnailImage=thumb, data_source=photo)

            mli.setProperty('thumb.fallback', fallback)
            mli.setProperty('index', str(idx))

            key = title[0].upper()
            if key not in KEYS:
                key = '#'
            if key not in keys:
                self.firstOfKeyItems[key] = mli
                keys.append(key)
            mli.setProperty('key', str(key))
            items.append(mli)
            idx += 1

        litems = []
        self.keyItems = {}
        for i, key in enumerate(keys):
            mli = kodigui.ManagedListItem(key, data_source=key)
            mli.setProperty('key', key)
            mli.setProperty('original', '{0:02d}'.format(i))
            self.keyItems[key] = mli
            litems.append(mli)

        self.showPanelControl.reset()

        self.showPanelControl.addItems(items)
        self.setKeyListItems(litems)

        if keys:
            self._writeScrubberKey(keys[0])

    def _defaultItemsCallback(self, items, key, firstMli, generation):
        if not items:
            return

        with self.lock:
            if self.closing or generation != self._listGeneration:
                return
            if key and firstMli:
                self.firstOfKeyItems[key] = firstMli
            self.showPanelControl.addItems(items)

    def _chunkCallback(self, items, start, generation=None):
        if not self.showPanelControl or not items or self.closing:
            return

        with self.lock:
            if self.closing or (generation is not None and generation != self._listGeneration):
                return
            pos = start
            self.setBackground(items, pos, randomize=not util.addonSettings.dynamicBackgrounds)
            watchlist = vars(self).get('versionWatchlist')
            if watchlist is not None:
                count = len(watchlist.positions)
                visible = watchlist.update(start, items)
                if len(visible) != count or len(visible) != len(watchlist.entries):
                    items, pos = visible, 0
                    for idx in range(len(self.showPanelControl) - 1, len(items) - 1, -1):
                        self.showPanelControl.removeItem(idx, reselect=False)
                    self.setProperty('items.count', str(len(items)))

            thumbDim = TYPE_KEYS.get(self.section.type, TYPE_KEYS['movie'])['thumb_dim']
            artDim = TYPE_KEYS.get(self.section.type, TYPE_KEYS['movie']).get('art_dim', (256, 256))
            # the Modern (2027) theme's Other Videos tiles (16:9 art) and track list rows (viewsFor())
            modern2027 = kodigui.themeShipsTemplates()
            wide = modern2027 and collection.isOtherVideos(self.section)
            trackRows = modern2027 and self.section.TYPE == 'artist'

            if not self.showPanelControl:
                return

            if ITEM_TYPE == 'episode':
                for offset, obj in enumerate(items):
                    while pos >= len(self.showPanelControl):
                        dummy = kodigui.ManagedListItem('')
                        dummy.setProperty('index', str(len(self.showPanelControl)))
                        self.showPanelControl.addItem(dummy)
                    mli = self.showPanelControl[pos]
                    if obj:
                        mli.dataSource = obj
                        mli.setProperty('index', str(pos))
                        if obj.index:
                            subtitle = u'{0} \u2022 {1}'.format(T(32310, 'S').format(obj.parentIndex),
                                                                T(32311, 'E').format(obj.index))
                            mli.setProperty('subtitle', subtitle)
                            subtitle = "\n" + subtitle
                        else:
                            subtitle = ' - ' + obj.originallyAvailableAt.asDatetime('%m/%d/%y')
                        mli.setLabel((obj.defaultTitle or ''))# + subtitle)

                        mli.setThumbnailImage(obj.defaultThumb.asTranscodedImageURL(*thumbDim))

                        mli.setProperty('summary', obj.summary)

                        #mli.setLabel2(util.durationToText(obj.fixedDuration()))
                        mli.setLabel2(subtitle)
                        mli.setProperty('art', obj.defaultArt.asTranscodedImageURL(*artDim))
                        if not obj.isWatched:
                            mli.setProperty('unwatched', '1')
                        mli.setBoolProperty('watched', obj.isPlayed)
                        mli.setProperty('initialized', '1')
                    else:
                        mli.clear()
                        if obj is False:
                            mli.setProperty('index', str(pos))
                        else:
                            mli.setProperty('index', '')

                    pos += 1

            elif ITEM_TYPE == 'album':
                for offset, obj in enumerate(items):
                    while pos >= len(self.showPanelControl):
                        dummy = kodigui.ManagedListItem('')
                        dummy.setProperty('index', str(len(self.showPanelControl)))
                        self.showPanelControl.addItem(dummy)
                    mli = self.showPanelControl[pos]
                    if obj:
                        mli.dataSource = obj
                        mli.setProperty('index', str(pos))
                        mli.setLabel(u'{0}\n{1}'.format(obj.parentTitle, obj.title))
                        # the Modern (2027) theme's tile: the title, the artist dimmed under it
                        mli.setProperty('album.title', obj.title)
                        mli.setProperty('album.artist', obj.parentTitle)
                        if trackRows:
                            setTrackRow(mli, obj)

                        mli.setThumbnailImage(obj.defaultThumb.asTranscodedImageURL(*thumbDim))

                        mli.setProperty('summary', obj.summary)

                        mli.setLabel2(obj.year)
                    else:
                        mli.clear()
                        if obj is False:
                            mli.setProperty('index', str(pos))
                        else:
                            mli.setProperty('index', '')

                    pos += 1
            else:
                for offset, obj in enumerate(items):
                    while pos >= len(self.showPanelControl):
                        dummy = kodigui.ManagedListItem('')
                        dummy.setProperty('index', str(len(self.showPanelControl)))
                        self.showPanelControl.addItem(dummy)

                    try:
                        mli = self.showPanelControl[pos]
                    except RuntimeError:
                        util.LOG("Library/ChunkCallback: {} not found", pos)
                        pos += 1
                        continue

                    if obj:
                        if watchlist is not None and mli.dataSource is obj and mli.getProperty('index') == str(pos):
                            pos += 1
                            continue
                        mli.setProperty('index', str(pos))

                        if obj.TYPE == 'track':
                            mli.setLabel("{} - {}: {}".format(obj.grandparentTitle, obj.parentTitle, obj.title))
                        else:
                            mli.setLabel(obj.defaultTitle or '')

                        if obj.TYPE == 'collection':
                            colArtDim = TYPE_KEYS.get('collection').get('art_dim', (256, 256))
                            mli.setProperty('art', obj.artCompositeURL(*colArtDim))
                            mli.setThumbnailImage(obj.server.getImageTranscodeURL(
                                obj.artCompositeURL(*tuple(2*dim for dim in thumbDim)), *thumbDim)
                            )
                        else:
                            if obj.TYPE == 'photodirectory' and obj.composite:
                                mli.setThumbnailImage(obj.composite.asTranscodedImageURL(*thumbDim))
                            elif wide and obj.TYPE == 'movie':
                                mli.setThumbnailImage(wideThumb(obj))
                            else:
                                mli.setThumbnailImage(obj.defaultThumb.asTranscodedImageURL(*thumbDim))
                        mli.dataSource = obj
                        mli.setProperty('summary', obj.get('summary'))
                        if trackRows:
                            setTrackRow(mli, obj)

                        # get secondary sort based info
                        sk_data = SORT_KEYS[self.section.TYPE].get(self.sort, {'subDisplay': None})
                        sub_display = sk_data.get('subDisplay', None)
                        sub_title = obj.get('year')
                        if sub_display:
                            if hasattr(obj, "meta_{}".format(sub_display)):
                                res = getattr(obj, "meta_{}".format(sub_display))('')
                                if res:
                                    exclusive = sk_data.get('subDisplayExclusive', False)
                                    sub_title = res
                                    if not exclusive:
                                        sub_title = "{} ({})".format(res, obj.get('year'))
                        mli.setProperty('year', sub_title)

                        if obj.TYPE != 'collection':
                            if not obj.isDirectory() and obj.get('duration').asInt():
                                mli.setLabel2(util.durationToText(obj.fixedDuration()))
                            mli.setProperty('art', obj.defaultArt.asTranscodedImageURL(*artDim))
                            if not obj.isWatched and obj.TYPE != "Directory":
                                if self.section.TYPE == 'show' or obj.TYPE == 'show' or obj.TYPE == 'season':
                                    mli.setProperty('unwatched.count', str(obj.unViewedLeafCount))
                                    mli.setBoolProperty('unwatched.count.large', obj.unViewedLeafCount > 999)
                                else:
                                    mli.setProperty('unwatched', '1')
                            elif obj.isFullyWatched and obj.TYPE != "Directory":
                                mli.setBoolProperty('watched', '1')
                            mli.setProperty('initialized', '1')

                        mli.setProperty('progress', util.getProgressImage(obj))
                    else:
                        mli.clear()
                        if obj is False:
                            mli.setProperty('index', str(pos))
                        else:
                            mli.setProperty('index', '')

                    pos += 1

            self.setBoolProperty('content.filling', False)

    def _chunkRequest(self, start, callback=None, size=None):
        callback = callback or partial(self._chunkCallback, generation=self._listGeneration)
        return ChunkRequestTask().setup(
            self.section, start, size if size is not None else self.CHUNK_SIZE, callback, filter_=self.getFilterOpts(),
            sort=self.getSortOpts(), subDir=self.subDir, bool_filters=self.boolFilters,
        )

    def requestChunk(self, start):
        if util.addonSettings.retrieveAllMediaUpFront:
            return
        watchlist = vars(self).get('versionWatchlist')
        if watchlist is not None and 0 <= start < len(watchlist.positions):
            start = watchlist.positions[start]

        # Calculate the correct starting chunk position for the item they passed in
        startChunkPosition = (start // self.CHUNK_SIZE) * self.CHUNK_SIZE
        # If we calculated a chunk position that's beyond the end chunk then just return
        if startChunkPosition > self.finalChunkPosition:
            return

        # Check if the chunk has already been requested, if not then go fetch the data
        if startChunkPosition not in self.alreadyFetchedChunkList:
            util.DEBUG_LOG('Position {0} so requesting chunk {1}', start, startChunkPosition)
            # Keep track of the chunks we've already fetched by storing the chunk's starting position
            self.alreadyFetchedChunkList.add(startChunkPosition)
            task = self._chunkRequest(startChunkPosition)

            self.tasks.add(task)
            backgroundthread.BGThreader.addTasksToFront([task])


class PostersWindow(kodigui.ControlledWindow, windowutils.UtilMixin):
    xmlFile = 'script-plex-posters.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    POSTERS_PANEL_ID = 101
    KEY_LIST_ID = 151
    SCROLLBAR_ID = 152

    OPTIONS_GROUP_ID = 200

    HOME_BUTTON_ID = 201
    SEARCH_BUTTON_ID = 202
    PLAYER_STATUS_BUTTON_ID = 204

    SORT_BUTTON_ID = 210
    FILTER1_BUTTON_ID = 211
    FILTER2_BUTTON_ID = 212
    ITEM_TYPE_BUTTON_ID = 312

    PLAY_BUTTON_ID = 301
    SHUFFLE_BUTTON_ID = 302
    OPTIONS_BUTTON_ID = 303
    VIEWTYPE_BUTTON_ID = 304

    VIEWTYPE = 'panel'
    MULTI_WINDOW_ID = 0

    ROW_SIZE = 6
    CHUNK_OVERCOMMIT = 6


class PostersCompactWindow(PostersWindow):
    xmlFile = 'script-plex-posters-compact.xml'
    VIEWTYPE = 'panel3'
    MULTI_WINDOW_ID = 3
    ROW_SIZE = 10
    CHUNK_OVERCOMMIT = 30


class PostersSmallWindow(PostersWindow):
    xmlFile = 'script-plex-posters-small.xml'
    VIEWTYPE = 'panel2'
    MULTI_WINDOW_ID = 1
    ROW_SIZE = 10
    CHUNK_OVERCOMMIT = 30


class PostersSmallCompactWindow(PostersWindow):
    xmlFile = 'script-plex-posters-small-compact.xml'
    VIEWTYPE = 'panel4'
    MULTI_WINDOW_ID = 4
    ROW_SIZE = 10
    CHUNK_OVERCOMMIT = 30


class ListView16x9Window(PostersWindow):
    xmlFile = 'script-plex-listview-16x9.xml'
    VIEWTYPE = 'list'
    MULTI_WINDOW_ID = 2
    ROW_SIZE = 0
    CHUNK_OVERCOMMIT = 12


class SquaresWindow(PostersWindow):
    xmlFile = 'script-plex-squares.xml'
    VIEWTYPE = 'panel'
    MULTI_WINDOW_ID = 0


class ListViewSquareWindow(PostersWindow):
    xmlFile = 'script-plex-listview-square.xml'
    VIEWTYPE = 'list'
    ROW_SIZE = 0
    MULTI_WINDOW_ID = 1


VIEWS_POSTER = {
    'panel': PostersWindow,
    'panel2': PostersSmallWindow,
    'panel3': PostersCompactWindow,
    'panel4': PostersSmallCompactWindow,
    'list': ListView16x9Window,
    'all': (PostersWindow, PostersCompactWindow, PostersSmallWindow, PostersSmallCompactWindow, ListView16x9Window)
}

# The two compact poster templates render the small grid in Modern. Resolve saved
# preferences for those templates, and cycle through each distinct layout once.
MODERN_POSTER_VIEWS = dict(VIEWS_POSTER, panel3=PostersSmallWindow, panel4=PostersSmallWindow,
                           all=(PostersWindow, PostersSmallWindow, ListView16x9Window))

VIEWS_SQUARE = {
    'panel': SquaresWindow,
    'list': ListViewSquareWindow,
    'all': (SquaresWindow, ListViewSquareWindow)
}


class Ar16x9Window(PostersWindow):
    """The Modern (2027) theme's grid of an Other Videos section (Plex Uno's): its 16:9 tiles, three to a row, and no other
    view."""
    xmlFile = 'script-plex-ar16x9.xml'
    VIEWTYPE = 'panel'
    MULTI_WINDOW_ID = 0
    ROW_SIZE = 3


VIEWS_AR16X9 = {
    'panel': Ar16x9Window,
    'all': (Ar16x9Window,)
}


class TrackListWindow(ListViewSquareWindow):
    """The Modern (2027) theme's list view of a music section (Plex Uno's): the Artist screen's Popular Tracks rows - title,
    artist under it, duration - without the detail pane (setTrackRow())."""
    xmlFile = 'script-plex-listview-tracks.xml'


# a music section's views under the Modern (2027) theme: the same keys, the list its track rows
VIEWS_SQUARE_MUSIC = {
    'panel': SquaresWindow,
    'list': TrackListWindow,
    'all': (SquaresWindow, TrackListWindow)
}

# an Other Videos tile's art (Plex Uno's library grid)
THUMB_WIDE_DIM = util.scaleResolution(512, 288)


def viewSettingKey(section, legacy=False):
    key = section.key if section.key.isdigit() else section.getLibrarySectionId()
    base = 'viewtype.{0}.{1}'.format(section.server.uuid, key)
    if not legacy and util.getSetting('theme', util.DEF_THEME) in util.MODERN_2027_THEMES:
        return base + '.modern2027'
    return base


def savedViewType(section):
    key = viewSettingKey(section)
    value = util.getSetting(key)
    old_key = viewSettingKey(section, legacy=True)
    if not value and key != old_key:
        return util.getSetting(old_key)
    return value


def viewsFor(section):
    """The section's views: under the Modern (2027) theme an Other Videos section's 16:9 grid alone and a music section's
    track list; PM4K's otherwise."""
    if kodigui.themeShipsTemplates():
        if collection.isOtherVideos(section):
            return VIEWS_AR16X9
        if section.TYPE == 'artist':
            return VIEWS_SQUARE_MUSIC
        if section.TYPE not in ('photo', 'photodirectory'):
            return MODERN_POSTER_VIEWS
    if section.TYPE in ('artist', 'photo', 'photodirectory'):
        return VIEWS_SQUARE
    return VIEWS_POSTER


def wideThumb(obj):
    """An Other Videos film's 16:9 tile: its art, or its thumb, a frame too."""
    return (obj.defaultArt or obj.defaultThumb).asTranscodedImageURL(*THUMB_WIDE_DIM)


def setTrackRow(mli, obj):
    """A row of the Modern (2027) theme's track list (includes/track_row.xml.tpl): a track's title, artist and duration; an
    album's or artist's title, and an album's artist, so they read as rows there too."""
    if obj.TYPE == 'track':
        mli.setProperty('track.title', obj.title or '')
        mli.setProperty('track.artist', obj.grandparentTitle or '')
        mli.setProperty('track.duration', util.simplifiedTimeDisplay(obj.duration.asInt()))
    else:
        mli.setProperty('track.title', obj.defaultTitle or '')
        mli.setProperty('track.artist', obj.parentTitle if obj.TYPE == 'album' else '')
        mli.setProperty('track.duration', '')
