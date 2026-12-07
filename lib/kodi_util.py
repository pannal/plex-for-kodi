# coding=utf-8

import os
import sys
import platform

# noinspection PyUnresolvedReferences
from kodi_six import xbmc, xbmcgui, xbmcvfs, xbmcaddon

ADDON = xbmcaddon.Addon()
# the running add-on's own ID, so a copy installed under another ID starts, stops and reads strings from itself
ADDON_ID = ADDON.getAddonInfo('id')
# the stock add-on's ID: PM4K, which may be installed beside this copy
STOCK_ADDON_ID = 'script.plexmod'


def serviceProp(name, addon_id=ADDON_ID):
    """The service's global property name for this copy. script.plex.* is shared by every installed copy, so a renamed
    copy keeps its own: with a shared service.started, whichever copy's service ran second at boot took itself for a
    restart after an update and skipped its kiosk start. The stock ID keeps the plain names."""
    return name if addon_id == STOCK_ADDON_ID else '{0}.{1}'.format(name, addon_id)


def globalPropPrefix(addon_id=ADDON_ID):
    """The prefix of this copy's global properties on Kodi's Home window, which every add-on shares. The stock add-on
    keeps script.plex; a renamed copy uses its own ID, so a copy running beside it never reads or overwrites them."""
    return STOCK_PROP_PREFIX if addon_id == STOCK_ADDON_ID else addon_id


def instanceLockName(addon_id=ADDON_ID):
    """The single-instance lock's name. Its file sits in Kodi's temp folder, which every copy shares: with one name,
    starting a renamed copy while the stock add-on ran only brought the stock add-on back."""
    return 'pm4k' if addon_id == STOCK_ADDON_ID else addon_id


STOCK_PROP_PREFIX = 'script.plex'
GLOBAL_PROP_PREFIX = globalPropPrefix()
GLOBAL_PROP_BASE = GLOBAL_PROP_PREFIX + '.{0}'
INSTANCE_LOCK_NAME = instanceLockName()

SERVICE_STARTED_PROP = serviceProp('service.started')
SERVICE_VERSION_PROP = serviceProp('service.version')

_build = None
# buildversion looks like: XX.X[-TAG] (a+.b+.c+) (.+); there are kodi builds that don't set the build version
sys_ver = xbmc.getInfoLabel('System.BuildVersion')
_ver = sys_ver

try:
    if ' ' in sys_ver and '(' in sys_ver:
        _ver, _build = sys_ver.split()[:2]

    _splitver = _ver.split(".")
    KODI_VERSION_MAJOR, KODI_VERSION_MINOR = int(_splitver[0].split("-")[0].strip()), \
                                             int(_splitver[1].split(" ")[0].split("-")[0].strip())
except:
    xbmc.log('{}: Couldn\'t determine Kodi version, assuming 19.4. Got: {}'.format(ADDON_ID, sys_ver), xbmc.LOGINFO)
    # assume something "old"
    KODI_VERSION_MAJOR = 19
    KODI_VERSION_MINOR = 4

_bmajor, _bminor, _bpatch = (KODI_VERSION_MAJOR, KODI_VERSION_MINOR, 0)
parsedBuild = False
if _build:
    try:
        _bmajor, _bminor, _bpatch = _build[1:-1].split(".")
        parsedBuild = True
    except:
        pass
if not parsedBuild:
    xbmc.log('{}: Couldn\'t determine build version, falling back to Kodi version'.format(ADDON_ID), xbmc.LOGINFO)

# calculate a comparable build number
KODI_BUILD_NUMBER = int("{0}{1:02d}{2:03d}".format(_bmajor, int(_bminor), int(_bpatch)))

FROM_KODI_REPOSITORY = ADDON.getAddonInfo('name') == "PM4K for Plex"


def updaterEnabled(addon_id=ADDON_ID, from_kodi_repository=FROM_KODI_REPOSITORY):
    """The self-updater installs PM4K's own script.plexmod releases, so only the stock add-on runs it, and only when
    it wasn't installed from the Kodi repository (Kodi updates that copy itself)."""
    return not from_kodi_repository and addon_id == STOCK_ADDON_ID


UPDATER_ENABLED = updaterEnabled()

try:
    PYTHON_VERSION = platform.python_version()
    PYTHON_VERSION_TUPLE = tuple(map(int, platform.python_version_tuple()))
except:
    # assume something old
    PYTHON_VERSION = "3.8.15"
    PYTHON_VERSION_TUPLE = (3, 8, 15)


# no GIL anymore?
ENABLE_HIGH_CONCURRENCY = False
try:
    ENABLE_HIGH_CONCURRENCY = not sys._is_gil_enabled()  # novm: Python 3.13+, guarded
except:
    pass


if KODI_VERSION_MAJOR > 18:
    translatePath = xbmcvfs.translatePath
else:
    translatePath = xbmc.translatePath


def installationId():
    # Kodi replaces the add-on directory on installation, even for a same-version ZIP.
    try:
        manifest = os.stat(os.path.join(translatePath(ADDON.getAddonInfo('path')), 'addon.xml'))
    except OSError:
        return ''
    return '{}:{}:{}:{}'.format(ADDON.getAddonInfo('version'), manifest.st_dev, manifest.st_ino, manifest.st_mtime_ns)


INSTALLATION_ID = installationId()
ICON_PATH = translatePath(ADDON.getAddonInfo('icon'))


def ensureHome():
    if xbmcgui.getCurrentWindowId() != 10000:
        xbmc.log("Switching to home screen before starting addon: {}".format(xbmcgui.getCurrentWindowId()),
                 xbmc.LOGINFO)
        xbmc.executebuiltin('Action(back)')
        xbmc.executebuiltin('Dialog.Close(all,1)')
        xbmc.executebuiltin('ActivateWindow(home)')
        ct = 0
        while xbmcgui.getCurrentWindowId() != 10000 and ct <= 50:
            xbmc.Monitor().waitForAbort(0.1)
            ct += 1
        if ct > 50:
            xbmc.log("Still active window: {}", xbmc.LOGINFO)
