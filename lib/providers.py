"""
The server types the add-on can start with, and the one it starts with.

One setting, server_type, names the provider; unset (first start) or an unknown value means no provider has been
chosen yet. Plex starts through lib.plex as before; every other provider has its own module with init() and
initAfterSwitch(previous), imported only when that provider starts, so a Plex start never imports Silo's or
Jellyfin's code.
"""

import importlib
from collections import namedtuple

from . import util

PLEX = 'plex'
SILO = 'silo'
JELLYFIN = 'jellyfin'
ORDER = (SILO, PLEX, JELLYFIN)  # left to right on the server picker
DEFAULT = PLEX
SETTING = 'server_type'
PENDING = 'server_type_pending'  # Change server type's choice, for the next run to start (start())
# Window(10000) script.plex.server_type: the type starting or in use, which the skin draws its logos by
# (script.plex/<home|user_select|splash>/<type>.png)
SKIN_PROPERTY = 'server_type'
CHANGE_TYPE = 'change_server_type'  # a sign-in screen's answer for its Change server type button


class ChangeServerType(Exception):
    """Change server type on a server type's sign-in screen: start() goes back to the server picker on its tile."""

# module: the provider's start-up module under lib; label: (string id, English fallback); hiddenSections and
# hiddenSettings: the settings screen's sections and settings the server type doesn't read, hidden there (their
# defaults stay, for the code that still reads them)
Provider = namedtuple('Provider', ('id', 'module', 'label', 'hiddenSections', 'hiddenSettings'))

# plex.tv and Plex server connections
_PLEX_SECTIONS = frozenset(('network',))
# read only by a Plex server's transcoder (subtitles burned in, SSA styling), its subtitle auto-sync, its cinema
# trailers and pre-rolls, and its request cache
_PLEX_SETTINGS = frozenset(('burn_subtitles', 'burn_ssa', 'auto_sync', 'preplay_preroll', 'preplay_preroll_first',
                            'preplay_trailers', 'cache_requests', 'persist_requests_cache'))

_PROVIDERS = {
    PLEX: Provider(PLEX, 'plex', (35401, 'Plex'), frozenset(), frozenset()),
    # a Silo server keeps its own watchlist
    SILO: Provider(SILO, 'silo', (35402, 'Silo'), _PLEX_SECTIONS, _PLEX_SETTINGS),
    # Jellyfin has no watchlist
    JELLYFIN: Provider(JELLYFIN, 'jellyfin', (35403, 'Jellyfin'), _PLEX_SECTIONS,
                       _PLEX_SETTINGS | {'use_watchlist', 'watchlist_auto_remove'}),
}


def get(provider_id):
    """The provider with this id; KeyError for an unknown one."""
    return _PROVIDERS[provider_id]


def active():
    """The provider in use: the chosen one, or Plex before one has been chosen."""
    return get(activeId() or DEFAULT)


def activeId():
    """The chosen provider's id, or None before one has been chosen (first start)."""
    value = util.getSetting(SETTING, '')
    return value if value in _PROVIDERS else None


def setActive(provider_id):
    get(provider_id)
    util.setSetting(SETTING, provider_id)


def setPending(provider_id):
    """Change server type: the next add-on run starts provider_id, and saves it once it's ready (start())."""
    get(provider_id)
    util.setSetting(PENDING, provider_id)


def start(pick, previous=None):
    """Start the server type to use: True once one is ready, False when the user gave up on a first start.

    pick(focused): the server picker on focused's tile, answering the type chosen or None (Back); only called when a
    choice is needed, so a normal start never loads it. A saved type starts as before (on Switch server's new server:
    previous). On first start, or with a type Change server type left pending, the chosen type starts and is saved
    once ready; one given up or failed goes back to the picker on its tile, where Back starts the saved type again,
    or ends a first start. Change server type on a sign-in screen (ChangeServerType) goes back to the picker on that
    type's tile, the saved type's included.
    """
    saved = activeId()
    pending = util.getSetting(PENDING, '')
    if pending:
        util.setSetting(PENDING, '')
    chosen = pending if pending in _PROVIDERS else None
    if chosen is None:
        if not saved:
            chosen = pick(DEFAULT)
        else:
            ready = _initOrChange(saved, previous)
            if ready != CHANGE_TYPE:
                return ready
            chosen = pick(saved)

    while True:
        while chosen:
            ready = _initOrChange(chosen)
            if ready and ready != CHANGE_TYPE:
                setActive(chosen)
                return True
            chosen = pick(chosen)
        if not saved:
            return False
        ready = _initOrChange(saved)
        if ready != CHANGE_TYPE:
            return ready
        chosen = pick(saved)


def _initOrChange(provider_id, previous=None):
    """init(), or CHANGE_TYPE when the user asked for another server type on its sign-in screen."""
    try:
        return init(provider_id, previous)
    except ChangeServerType:
        util.DEBUG_LOG('Start-up: {} sign-in left for the server picker', provider_id)
        return CHANGE_TYPE


def load(provider_id):
    """The provider's start-up module, imported now."""
    return importlib.import_module('lib.' + get(provider_id).module)


def init(provider_id, previous=None):
    """Start the provider: True once its server and account are ready.

    previous: the server in use before the user switched to another one, for providers that support switching.
    """
    util.setGlobalProperty(SKIN_PROPERTY, provider_id)
    if provider_id == PLEX:
        from . import plex

        return plex.init(local=util.getSetting('local_mode', False))

    from plexnet import util as pnUtil

    pnUtil.LOCAL_MODE = False
    module = load(provider_id)
    ready = module.initAfterSwitch(previous) if previous else module.init()
    if ready:
        _announce()
    return ready


def _announce():
    """Tell PM4K's playback settings and data cache the server and account a Silo or Jellyfin start set up
    (plexapp.SERVERMANAGER, plexapp.ACCOUNT): Plex's server manager sends change:selectedServer itself. Its account's
    change:user is not sent, as Plex's server manager would answer it with a plex.tv refresh."""
    from plexnet import plexapp

    server = getattr(plexapp.SERVERMANAGER, 'selectedServer', None)
    if server is not None:
        plexapp.util.APP.trigger('change:selectedServer', server=server)
    if plexapp.ACCOUNT is not None:
        plexapp.util.INTERFACE.playbackManager.setUserID(plexapp.ACCOUNT, reallyChanged=True)
