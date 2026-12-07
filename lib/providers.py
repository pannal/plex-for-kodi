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

# module: the provider's start-up module under lib; label: (string id, English fallback)
Provider = namedtuple('Provider', ('id', 'module', 'label'))

_PROVIDERS = {
    PLEX: Provider(PLEX, 'plex', (35401, 'Plex')),
    SILO: Provider(SILO, 'silo', (35402, 'Silo')),
    JELLYFIN: Provider(JELLYFIN, 'jellyfin', (35403, 'Jellyfin')),
}


def get(provider_id):
    """The provider with this id; KeyError for an unknown one."""
    return _PROVIDERS[provider_id]


def activeId():
    """The chosen provider's id, or None before one has been chosen (first start)."""
    value = util.getSetting(SETTING, '')
    return value if value in _PROVIDERS else None


def setActive(provider_id):
    get(provider_id)
    util.setSetting(SETTING, provider_id)


def load(provider_id):
    """The provider's start-up module, imported now."""
    return importlib.import_module('lib.' + get(provider_id).module)


def init(provider_id, previous=None):
    """Start the provider: True once its server and account are ready.

    previous: the server in use before the user switched to another one, for providers that support switching.
    """
    if provider_id == PLEX:
        from . import plex

        return plex.init(local=util.getSetting('local_mode', False))

    module = load(provider_id)
    return module.initAfterSwitch(previous) if previous else module.init()
