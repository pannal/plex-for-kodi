# -*- coding: utf-8 -*-
from __future__ import absolute_import

import colorsys
import gc
import hashlib
import weakref
import os
import sys
import re
import json
import threading
import math
import time
import datetime
import contextlib
import subprocess
import unicodedata
import pprint
import textwrap

import six.moves.urllib.request, six.moves.urllib.parse, six.moves.urllib.error
import six
import struct
import requests

import plexnet.util

from .kodijsonrpc import rpc
from . import colors
# noinspection PyUnresolvedReferences
from .exceptions import NoDataException
from .logging import log, DEBUG_LOG, LOG, ERROR, setShutdown, showNotification
# noinspection PyUnresolvedReferences
from .i18n import T, TRANSLATED_ROLES
from . import aspectratio
# noinspection PyUnresolvedReferences
from .kodi_util import (ADDON, ADDON_ID, xbmc, xbmcvfs, xbmcaddon, xbmcgui, translatePath, KODI_VERSION_MAJOR, KODI_VERSION_MINOR,
                        KODI_BUILD_NUMBER, FROM_KODI_REPOSITORY, UPDATER_ENABLED, PYTHON_VERSION,
                        ENABLE_HIGH_CONCURRENCY)
from .properties import setGlobalProperty, setGlobalBoolProperty, waitForGPEmpty, waitForConsumption, getGlobalProperty
# noinspection PyUnresolvedReferences
from .addonsettings import addonSettings, AddonSettings
from .settings_util import getSetting, getUserSetting, setSetting, USER_SETTINGS, JSON_SETTINGS, DEFAULT_SETTINGS
from .os_utils import fast_iglob
from .monitor import MONITOR


DEBUG = True

SKIN_PLEXTUARY = "skin.plextuary" in xbmc.getSkinDir()
PROFILE = translatePath(ADDON.getAddonInfo('profile'))


DEF_THEME = "modern-2027"
MODERN_2027_THEMES = (DEF_THEME, "modern-2027-compact")
THEME_VERSION = 211

# The Modern (2027) themes' IDs before the rename, and the IDs they became
LEGACY_THEME_IDS = {"uno": DEF_THEME, "uno-compact": "modern-2027-compact"}


def migrateThemeSetting():
    """A theme saved under its ID from before the Modern (2027) rename names no theme any more: move it to the new ID."""
    theme = getSetting('theme', DEF_THEME)
    if theme in LEGACY_THEME_IDS:
        setSetting('theme', LEGACY_THEME_IDS[theme])


migrateThemeSetting()

UI_INTERVAL = 1 / float(addonSettings.uiWaitRate)

MONITOR.wait_interval = UI_INTERVAL

xbmc.log('{5}: Kodi {0}.{1} (build {2}, Python: {3}, '
         'High concurrency possible: {4})'.format(KODI_VERSION_MAJOR, KODI_VERSION_MINOR, KODI_BUILD_NUMBER,
                                         PYTHON_VERSION, ENABLE_HIGH_CONCURRENCY, ADDON_ID),
         xbmc.LOGINFO)

xbmc.log('{2}: UI wait rate is {0} ({1} Hz)'.format(UI_INTERVAL, addonSettings.uiWaitRate, ADDON_ID),
         xbmc.LOGINFO)

def getChannelMapping():
    data = rpc.Settings.GetSettings(filter={"section": "system", "category": "audio"})["settings"]
    return list(filter(lambda i: i["id"] == "audiooutput.channels", data))[0]["options"]


# retrieve labels for mapping audio channel settings values
try:
    CHANNELMAPPING = dict((t["value"], t["label"]) for t in getChannelMapping())
except:
    CHANNELMAPPING = None


def getLanguageCode(add_def=None):
    data = rpc.Settings.GetSettingValue(setting='locale.language')['value'].replace('resource.language.', '')
    lang = ""
    if "_" in data:
        base, variant = data.split("_")
        lang += "{}-{},{}".format(base, variant.upper(), base)
    else:
        lang = base = data
    if add_def and lang not in add_def:
        lang += ",{}".format(add_def)
    return lang, base


try:
    ACCEPT_LANGUAGE_CODE, LANGUAGE_CODE = getLanguageCode(add_def='en-US,en')
except:
    ACCEPT_LANGUAGE_CODE, LANGUAGE_CODE = ('en-US,en', 'en')


try:
    DISPLAY_RESOLUTION = [xbmcgui.getScreenWidth(), xbmcgui.getScreenHeight()]
except:
    LOG('Couldn\'t determine display resolution')
    DISPLAY_RESOLUTION = [1920, 1080]


CURRENT_AR = DISPLAY_RESOLUTION[0] / float(DISPLAY_RESOLUTION[1]) if DISPLAY_RESOLUTION[1] else (1920 / 1080.0)
NEEDS_V_SCALING = aspectratio.needs_v_scaling(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1])
NEEDS_H_SCALING = aspectratio.needs_h_scaling(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1])
NEEDS_SCALING = NEEDS_V_SCALING or NEEDS_H_SCALING


def refreshDisplayResolution():
    """Re-read the active display/window resolution and update cached aspect-ratio state. Returns True if changed."""
    global DISPLAY_RESOLUTION, CURRENT_AR, NEEDS_V_SCALING, NEEDS_H_SCALING, NEEDS_SCALING
    try:
        res = [xbmcgui.getScreenWidth(), xbmcgui.getScreenHeight()]
    except Exception:
        return False
    if not res[0] or not res[1]:
        return False
    changed = res != DISPLAY_RESOLUTION
    DISPLAY_RESOLUTION = res
    CURRENT_AR = res[0] / float(res[1])
    NEEDS_V_SCALING = aspectratio.needs_v_scaling(res[0], res[1])
    NEEDS_H_SCALING = aspectratio.needs_h_scaling(res[0], res[1])
    NEEDS_SCALING = NEEDS_V_SCALING or NEEDS_H_SCALING
    aspectratio.V_AR_RATIO = None
    aspectratio.H_AR_RATIO = None
    try:
        from lib import skin_fonts
        skin_fonts.set_skin_resolution(skin_fonts.active_skin_resolution(res))
    except Exception:
        pass
    return changed

HOME_BUTTON_MAPPED = None

HUB_ITEM_STATES = {}


def homeButtonMapped(*args, **kwargs):
    global HOME_BUTTON_MAPPED
    data = getSetting('map_button_home', None)
    HOME_BUTTON_MAPPED = data if data != "None" else None


homeButtonMapped()


DEBUG = addonSettings.debug


hasCustomBGColour = False
useSolidBackground = False
if KODI_VERSION_MAJOR > 18:
    useSolidBackground = not addonSettings.dynamicBackgrounds and addonSettings.backgroundColour
    hasCustomBGColour = useSolidBackground and addonSettings.backgroundColour != "-"


def getAdvancedSettings():
    # yes, global, hang me!
    global addonSettings
    addonSettings = AddonSettings()


def reInitAddon():
    global ADDON
    # reinit the ADDON reference so we get the updated addon settings
    ADDON = xbmcaddon.Addon()
    getAdvancedSettings()
    populateTimeFormat()


def videoIsPlaying():
    return xbmc.getCondVisibility('Player.HasVideo')


def messageDialog(heading='Message', msg=''):
    from .windows import optionsdialog
    optionsdialog.show(heading, msg, 'OK')


def showTextDialog(heading, text):
    t = TextBox()
    t.setControls(heading, text)


def sortTitle(title):
    return title.startswith('The ') and title[4:] or title


# About this many characters of font10 to a line of the Modern (2027) theme's 590-wide message boxes (wrappedLines())
WRAP_CHARS = 52


def wrappedLines(text, width=WRAP_CHARS):
    """How many lines text takes in a message box, wrapped at word boundaries at about width characters: Kodi's
    formatting tags ([B], [COLOR ...]) take no room, an empty line still one. Plex Uno measures the glyphs; a count of
    characters errs a line either way."""
    lines = 0
    for para in re.sub(r'\[/?[A-Z]+[^\]]*\]', '', text or '').split('\n'):
        lines += max(1, len(textwrap.wrap(para, width)))
    return lines


def widenParagraphBreaks(text):
    """A summary for a big block of prose: every paragraph break a blank line, as sources differ (some double their
    breaks, some don't, some put a stray space on the blank line), and a typewriter "--" an en dash."""
    if not text:
        return text
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'(?m)^[ \t]+$', '', text)
    text = normalizeDashes(text)
    return re.sub(r'(?<!\n)\n(?!\n)', '\n\n', text)


def normalizeDashes(text):
    """A typewriter double hyphen ("the Beatles -- and their story") as an en dash: Kodi draws two hyphens with a gap.
    Only runs of exactly two, so "---" rules and hyphenated words are left alone."""
    return re.sub(r'(?<!-)--(?!-)', u'\u2013', text)


def durationToText(seconds):
    """
    Converts seconds to a short user friendly string
    Example: 143 -> 2m 23s
    """
    days = int(seconds / 86400000)
    if days:
        return '{0} day{1}'.format(days, days > 1 and 's' or '')
    left = seconds % 86400000
    hours = int(left / 3600000)
    if hours:
        hours = '{0} hr{1} '.format(hours, hours > 1 and 's' or '')
    else:
        hours = ''
    left = left % 3600000
    mins = int(left / 60000)
    if mins:
        return hours + '{0} min{1}'.format(mins, mins > 1 and 's' or '')
    elif hours:
        return hours.rstrip()
    secs = int(left % 60000)
    if secs:
        secs /= 1000
        return '{0} sec{1}'.format(secs, secs > 1 and 's' or '')
    return '0 seconds'


def durationToShortText(ms, shortHourMins=False, shortSeconds=False, noSpaces=False):
    """
    Converts seconds to a short user friendly string
    Example: 143 -> 2m 23s
    """
    days = int(ms / 86400000)
    if days:
        return '{0}{1}d'.format(days, "" if noSpaces else " ")
    left = ms % 86400000
    hours = int(left / 3600000)
    if hours:
        hours_s = '{0}{1}h '.format(hours, "" if noSpaces else " ")
    else:
        hours_s = ''
    left = left % 3600000
    mins = int(left / 60000)
    if mins:
        if shortHourMins and hours:
            return '{0}:{1}{2}h'.format(hours, mins, "" if noSpaces else " ")
        return hours_s + '{0}{1}m'.format(mins, "" if noSpaces else " ")
    elif hours_s:
        return hours_s.rstrip()
    secs = int(left % 60000)
    if secs:
        secs /= 1000
        return '{0}{1}s'.format(round(secs) if shortSeconds and round(secs) == int(secs) else secs, "" if noSpaces else " ")
    return noSpaces and '0s' or '0 s'


def durationToHoursMinutes(ms):
    """Total runtime as hours and minutes ("146h 39m", "3h", "25m"), never rolling over into days, for playlist totals
    that often run past one. '' for none."""
    if not ms:
        return ''
    hours, mins = divmod(int(ms) // 60000, 60)
    return ' '.join(p for p in (hours and '{0}h'.format(hours), mins and '{0}m'.format(mins)) if p)


def playlistSubtitle(playlistType, count, duration):
    """A playlist's line under its title: its item count in its own kind's word ("24 tracks", "12 videos"), then the
    total runtime after a bullet when there is one."""
    if playlistType == 'audio':
        text = T(35074, '{} track') if count == 1 else T(35073, '{} tracks')
    elif playlistType == 'video':
        text = T(35157, '{} video') if count == 1 else T(35156, '{} videos')
    else:
        text = T(35158, '{} item') if count == 1 else T(35055, '{0} items')
    parts = [text.format(count)]
    runtime = durationToHoursMinutes(duration)
    if runtime:
        parts.append(runtime)
    return u' \u2022 '.join(parts)


def standInThumb(fallback):
    """A stand-in image (a skin path such as script.plex/thumb_fallbacks/music.png) as an item's own thumb, by its
    absolute path: Kodi only draws an image's fallback when the image that failed isn't the fallback itself."""
    return os.path.join(translatePath(ADDON.getAddonInfo('path')), 'resources', 'skins', 'Main', 'media',
                        *fallback.split('/'))


# The hero's summary box (three lines of font10, 813 wide) holds about this many characters
SUMMARY_BOX_CHARS = 330


def summaryForBox(text, limit=SUMMARY_BOX_CHARS, joiner=u'\n'):
    """A summary for a small summary box: tabs flattened, blank lines dropped, and cut at a word before `limit`
    with an ellipsis. Kodi lays a textbox's text out whole each time it changes, and the hero's changes on every move
    along a row. `joiner` goes between the paragraphs: a space runs them together for a box of a few lines."""
    if not text:
        return ''
    text = joiner.join(line.strip() for line in str(text).replace('\t', ' ').splitlines() if line.strip())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    if ' ' in cut:
        cut = cut.rsplit(None, 1)[0]
    return cut.rstrip(u' ,;:-') + u'\u2026'


def remainingTimeToShortText(ms):
    """Time left as the Modern (2027) theme's Resume button shows it: minutes up to 90 ("82m"), then hours and minutes
    ("1h35m"), no spaces."""
    mins = int(round(ms / 60000.0))
    if mins <= 90:
        return '{0}m'.format(mins)
    return '{0}h{1}m'.format(mins // 60, mins % 60)


def classificationLabel(rating):
    """Keep the supplied classification system when reducing a server rating for the hero."""
    value = str(rating or '').strip()
    fsk = re.fullmatch(r'(?:(?:de|deu|germany|deutschland)[/: -]+(?:fsk[ -]*)?|fsk[ -]*)(0|6|12|16|18)', value, re.I)
    if fsk:
        return 'FSK ' + fsk.group(1)
    return value.split('/', 1)[-1].strip()


def cleanLeadingZeros(text):
    if not text:
        return ''
    return re.sub(r'(?<= )0(\d)', r'\1', text)


def removeDups(dlist):
    return [ii for n, ii in enumerate(dlist) if ii not in dlist[:n]]


SIZE_NAMES = ("B", "KB", "MB", "GB", "TB", "PB", "EB", "ZB", "YB")


def simpleSize(size):
    """
    Converts bytes to a short user friendly string
    Example: 12345 -> 12.06 KB
    """
    s = 0
    i = 0
    if size > 0:
        i = int(math.floor(math.log(size, 1024)))
        p = math.pow(1024, i)
        s = round(size / p, 2)
    if s > 0:
        return '%s %s' % (s, SIZE_NAMES[i])
    else:
        return '0B'


def timeDisplay(ms, cutHour=False):
    h = ms / 3600000
    m = (ms % 3600000) / 60000
    s = (ms % 60000) / 1000
    if h >= 1 or not cutHour:
        return '{0:0>2}:{1:0>2}:{2:0>2}'.format(int(h), int(m), int(s))
    return '{0:0>2}:{1:0>2}'.format(int(m), int(s))


def simplifiedTimeDisplay(ms):
    left, right = timeDisplay(ms).rsplit(':', 1)
    left = left.lstrip('0:') or '0'
    return left + ':' + right


def shortenText(text, size):
    if len(text) < size:
        return text

    return u'{0}\u2026'.format(text[:size - 1])


def scaleResolution(w, h, by=None):
    if by is None:
        by = addonSettings.posterResolutionScalePerc

    if 0 < by != 100.0:
        px = w * h * (by / 100.0)
        wratio = h / float(w)
        hratio = w / float(h)
        return int(round((px / wratio) ** .5)), int(round((px / hratio) ** .5))
    return w, h


def vscale(h, r=2):
    if not NEEDS_SCALING:
        return h
    ratio = aspectratio.V_AR_RATIO
    if ratio is None:
        ratio = aspectratio.v_ar_ratio(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1])
    if ratio == 1.0:
        return h
    return round(ratio * h, r) if r > 0 else int(round(ratio * h, r))


def vscalei(h):
    return vscale(h, r=0)


class VScaledInt(object):
    """Non-data descriptor returning vscalei(base) dynamically so class constants survive resolution changes."""

    def __init__(self, base):
        self.base = base

    def __get__(self, instance, owner=None):
        return vscalei(self.base)


def vscale_text_h(h):
    """Un-zoomed height for a vertically scaled textbox, compensating for active skin font zoom."""
    if not NEEDS_V_SCALING:
        return vscalei(h)
    try:
        from lib import skin_fonts
        skin_res = skin_fonts.skin_resolution()
    except Exception:
        skin_res = None
    _, zy = aspectratio.font_zoom_factors(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1], skin_res)
    if zy < 1.0:
        return int(round(vscale(h) / zy))
    return vscalei(h)


def hscale(w, r=2):
    if not NEEDS_H_SCALING:
        return w
    ratio = aspectratio.H_AR_RATIO
    if ratio is None:
        ratio = aspectratio.h_ar_ratio(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1])
    return round(ratio * w, r) if r > 0 else int(round(ratio * w, r))


def hscalei(w):
    return hscale(w, r=0)


def hx(x, r=2):
    if not NEEDS_H_SCALING:
        return x
    val = aspectratio.h_x_offset(DISPLAY_RESOLUTION[0], DISPLAY_RESOLUTION[1]) + hscale(x, r=4)
    return round(val, r) if r > 0 else int(round(val, r))


def hxi(x):
    return hx(x, r=0)


def vperc(height, perc=50, ref=1080, rel=50, r=2):
    ret = perc * ref / 100.0 - height * rel / 100
    if r > 0:
        return round(ret, r)
    return int(round(ret, r))


def vperci(height, perc=50, ref=1080, rel=50):
    return vperc(height, perc=perc, ref=ref, rel=rel, r=0)


class TextBox:
    # constants
    WINDOW = 10147
    CONTROL_LABEL = 1
    CONTROL_TEXTBOX = 5

    def __init__(self, *args, **kwargs):
        # activate the text viewer window
        xbmc.executebuiltin("ActivateWindow(%d)" % (self.WINDOW, ))
        # get window
        self.win = xbmcgui.Window(self.WINDOW)
        # give window time to initialize
        xbmc.sleep(1000)

    def setControls(self, heading, text):
        # set heading
        self.win.getControl(self.CONTROL_LABEL).setLabel(heading)
        # set text
        self.win.getControl(self.CONTROL_TEXTBOX).setText(text)


class SettingControl(object):
    def __init__(self, setting, log_display, disable_value=''):
        self.setting = setting
        self.logDisplay = log_display
        self.disableValue = disable_value
        self._originalMode = None
        self.store()

    def disable(self):
        rpc.Settings.SetSettingValue(setting=self.setting, value=self.disableValue)
        DEBUG_LOG('{0}: DISABLED'.format(self.logDisplay))

    def set(self, value):
        rpc.Settings.SetSettingValue(setting=self.setting, value=value)
        DEBUG_LOG('{0}: SET={1}'.format(self.logDisplay, value))

    def store(self):
        try:
            self._originalMode = rpc.Settings.GetSettingValue(setting=self.setting).get('value')
            DEBUG_LOG('{0}: Mode stored ({1})'.format(self.logDisplay, self._originalMode))
        except:
            ERROR()

    def restore(self):
        if self._originalMode is None:
            return
        rpc.Settings.SetSettingValue(setting=self.setting, value=self._originalMode)
        DEBUG_LOG('{0}: RESTORED'.format(self.logDisplay))

    @property
    def original(self):
        return self._originalMode

    @contextlib.contextmanager
    def suspend(self):
        self.disable()
        yield
        self.restore()

    @contextlib.contextmanager
    def save(self):
        yield
        self.restore()


def timeInDayLocalSeconds():
    now = datetime.datetime.now()
    sod = datetime.datetime(year=now.year, month=now.month, day=now.day)
    sod = int(time.mktime(sod.timetuple()))
    return int(time.time() - sod)


def getKodiSkipSteps():
    try:
        return rpc.Settings.GetSettingValue(setting="videoplayer.seeksteps")["value"]
    except:
        return


def getKodiSlideshowInterval():
    try:
        return rpc.Settings.GetSettingValue(setting="slideshow.staytime")["value"]
    except:
        return 3


kodiSkipSteps = getKodiSkipSteps()
slideshowInterval = getKodiSlideshowInterval()


CRON = None


class CronReceiver():
    def tick(self):
        pass

    def halfHour(self):
        pass

    def day(self):
        pass


class Cron(threading.Thread):
    def __init__(self, interval):
        threading.Thread.__init__(self, name='CRON')
        self.stopped = threading.Event()
        self.force = threading.Event()
        self.interval = interval
        self._lastHalfHour = self._getHalfHour()
        self._receivers = []

        global CRON

        CRON = self

    def __enter__(self):
        self.start()
        DEBUG_LOG('Cron started with interval: {}'.format(self.interval))
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()
        self.join()

    def _wait(self):
        ct = 0
        while ct < self.interval:
            xbmc.sleep(100)
            ct += 0.1
            if self.force.isSet():
                self.force.clear()
                return True
            if MONITOR.abortRequested() or self.stopped.isSet():
                return False
        return True

    def forceTick(self):
        self.force.set()

    def stop(self):
        self.stopped.set()

    def run(self):
        while self._wait():
            self._tick()
        DEBUG_LOG('Cron stopped')

    def _getHalfHour(self):
        tid = timeInDayLocalSeconds() / 60
        return tid - (tid % 30)

    def _tick(self):
        receivers = list(self._receivers)
        receivers = self._halfHour(receivers)
        for r in receivers:
            try:
                r.tick()
            except:
                ERROR()

    def _halfHour(self, receivers):
        hh = self._getHalfHour()
        if hh == self._lastHalfHour:
            return receivers
        try:
            receivers = self._day(receivers, hh)
            ret = []
            for r in receivers:
                try:
                    if not r.halfHour():
                        ret.append(r)
                except:
                    ret.append(r)
                    ERROR()
            return ret
        finally:
            self._lastHalfHour = hh

    def _day(self, receivers, hh):
        if hh >= self._lastHalfHour:
            return receivers
        ret = []
        for r in receivers:
            try:
                if not r.day():
                    ret.append(r)
            except:
                ret.append(r)
                ERROR()
        return ret

    def registerReceiver(self, receiver):
        if receiver not in self._receivers:
            DEBUG_LOG('Cron: Receiver added: {0}'.format(receiver))
            self._receivers.append(receiver)

    def cancelReceiver(self, receiver):
        if receiver in self._receivers:
            DEBUG_LOG('Cron: Receiver canceled: {0}'.format(receiver))
            self._receivers.pop(self._receivers.index(receiver))


def getTimeFormat():
    """
    Generic:
    Use locale.timeformat setting to get and make use of the format.

    Possible values:
    HH:mm:ss -> %H:%M:%S
    regional -> legacy
    H:mm:ss  -> %-H:%M:%S

    Legacy: Not necessarily true for Omega?; regional spices things up (depending on Kodi version?)
    Get global time format.
    Kodi's time format handling is weird, as they return incompatible formats for strftime.
    %H%H can be returned for manually set zero-padded values, in case of a regional zero-padded hour component,
    only %H is returned.

    For now, sail around that by testing the current time for padded hour values.

    Tests of the values returned by xbmc.getRegion("time") as of Kodi Nexus (I believe):
    %I:%M:%S %p = h:mm:ss, non-zero-padded, 12h PM
    %I:%M:%S = 12h, h:mm:ss, non-zero-padded, regional
    %I%I:%M:%S = 12h, zero padded, hh:mm:ss
    %H%H:%M:%S = 24h, zero padded, hh:mm:ss
    %H:%M:%S = 24h, zero padded, regional, regional (central europe)

    :return: tuple of strftime-compatible format, boolean padHour
    """

    fmt = None
    nonPadHF = "%-H" if sys.platform != "win32" else "%#H"
    nonPadIF = "%-I" if sys.platform != "win32" else "%#I"

    try:
        fmt = rpc.Settings.GetSettingValue(setting="locale.timeformat")["value"]
    except:
        DEBUG_LOG("Couldn't get locale.timeformat setting, falling back to legacy detection")

    if fmt and fmt != "regional":
        # HH = padded 24h
        # hh = padded 12h
        # H = unpadded 24h
        # h = unpadded 12h

        # handle non-padded hour first
        if fmt.startswith("H:") or fmt.startswith("h:"):
            adjustedFmt = fmt.replace("H", nonPadHF).replace("h", nonPadIF)
        else:
            adjustedFmt = fmt.replace("HH", "%H").replace("hh", "%I")

        padHour = adjustedFmt.startswith("%H") or adjustedFmt.startswith("%I")

    else:
        DEBUG_LOG("Regional time format detected, falling back to legacy detection of hour-padding")
        # regional is weirdly always unpadded (unless the broken %H%H/%I%I notation is used
        origFmt = xbmc.getRegion('time')

        adjustedFmt = origFmt.replace("%H%H", "%H").replace("%I%I", "%I")

        # Checking for %H%H or %I%I only would be the obvious way here to determine whether the hour should be padded,
        # but the formats returned for regional settings with padding might only have %H in them.
        # Use a fallback (unreliable).
        currentTime = xbmc.getInfoLabel('System.Time')
        padHour = "%H%H" in origFmt or "%I%I" in origFmt or (currentTime[0] == "0" and currentTime[1] != ":")

    # Kodi Omega on Android seems to have borked the regional format returned separately
    # (not happening on Windows at least). Format returned can be "%H:mm:ss", which is incompatible with strftime; fix.
    adjustedFmt = adjustedFmt.replace("mm", "%M").replace("ss", "%S").replace("xx", "%p")
    if "%M" not in adjustedFmt and "M" in adjustedFmt:
        adjustedFmt = adjustedFmt.replace("M", "%M")
    adjustedFmtKN = adjustedFmt.replace("%M", "mm").replace("%H", "hh").replace("%I", "h").replace("%S", "ss").\
        replace("%p", "xx").replace(nonPadIF, "h").replace(nonPadHF, "h")

    return adjustedFmt,  adjustedFmtKN, padHour


timeFormat, timeFormatKN, padHour = getTimeFormat()


def getShortDateFormat():
    try:
        fromAPI = rpc.Settings.GetSettingValue(setting="locale.shortdateformat")["value"]
        if fromAPI == "regional":
            return xbmc.getRegion('dateshort').replace('%-d', '%d')
        else:
            nonPad = "%#" if sys.platform == "win32" else "%-"
            tokens = {"DD": "%d", "D": nonPad + "d", "MM": "%m", "M": nonPad + "m",
                      "mmm": "%b", "YYYY": "%Y", "YY": "%y"}
            # Match longest tokens first, in one pass, without reprocessing strftime directives.
            return re.sub(r"YYYY|YY|mmm|DD|D|MM|M", lambda match: tokens[match.group(0)], fromAPI)
    except:
        DEBUG_LOG("Couldn't get locale.shortdateformat setting, falling back to MM/DD/YYYY")
        return "%d/%m/%Y"


shortDF = getShortDateFormat()

# get mounts
KODI_SOURCES = []


def getKodiSources():
    try:
        data = rpc.Files.GetSources(media="files")["sources"]
    except:
        LOG("Couldn't parse Kodi sources")
    else:
        for d in data:
            f = d["file"]
            if f.startswith("smb://") or f.startswith("nfs://") or f.startswith("/") or ':\\\\' in f:
                KODI_SOURCES.append(d)
        LOG("Parsed {} Kodi sources: {}".format(len(KODI_SOURCES), KODI_SOURCES))


if getSetting('path_mapping', True):
    getKodiSources()


def populateTimeFormat():
    global timeFormat, timeFormatKN, padHour
    timeFormat, timeFormatKN, padHour = getTimeFormat()


def getPlatform():
    for key in [
        'System.Platform.Android',
        'System.Platform.Linux.RaspberryPi',
        'System.Platform.Linux',
        'System.Platform.Windows',
        'System.Platform.OSX',
        'System.Platform.IOS',
        'System.Platform.Darwin',
        'System.Platform.ATV2'
    ]:
        if xbmc.getCondVisibility(key):
            return key.rsplit('.', 1)[-1]


platform = getPlatform()
platform_version = None
device = None
vendor = None
model = None


CE_U3K_SB_LAV_MIN = 20251220132748  # B9
CE_AVD_SB_LAV_MIN = 20251221124544  # R2
CE_P3I_EMBED_FIXED = 20260204135007 # T2
CE_SAMURIHL_EMBED_FIXED = 20261214203339  # RC1
CE_SAMURIHL_VS10_MIN = 20261223223935  # RC5+ (strictly after RC4 20261223223934)
CE_SB_LAV_SWITCH = False
CE_NEEDS_EMBEDDED_SEEKBACK = True
CE_NEEDS_HOME_ON_SCREENSAVER = True
CE_VS10 = False  # VS10 output mode switching (CoreELEC Amlogic builds: U3k, avdvplus, p3i, CPM, samurihl)

def getCoreELEC():
    global platform, device, platform_version, vendor, model, CE_SB_LAV_SWITCH, CE_NEEDS_EMBEDDED_SEEKBACK, \
           CE_NEEDS_HOME_ON_SCREENSAVER, CE_VS10
    try:
        stdout = subprocess.check_output('lsb_release', shell=True).decode()
        match = re.search(r'CoreELEC', stdout)
        if match:
            if "U3k" in stdout:
                CE_VS10 = True
                try:
                    CE_SB_LAV_SWITCH = int(stdout.split("U3k_")[-1]) >= CE_U3K_SB_LAV_MIN
                    if CE_SB_LAV_SWITCH:
                        LOG("CoreELEC U3k build with LAV filters found. List-based fixing seamless branching possible.")
                except:
                    pass

            elif "avdvplus" in stdout:
                CE_VS10 = True
                try:
                    CE_SB_LAV_SWITCH = int(stdout.split("avdvplus_")[-1]) >= CE_AVD_SB_LAV_MIN
                    if CE_SB_LAV_SWITCH:
                        LOG("CoreELEC avdvplus build with LAV filters found. List-based fixing seamless branching possible.")
                except:
                    pass

            elif "p3i_" in stdout:
                CE_VS10 = True
                CE_SB_LAV_SWITCH = True
                CE_NEEDS_HOME_ON_SCREENSAVER = False
                LOG("CoreELEC p3i build with LAV filters found. List-based fixing seamless branching possible.")
                CE_NEEDS_EMBEDDED_SEEKBACK = int(stdout.split("_")[-1]) < CE_P3I_EMBED_FIXED
                if not CE_NEEDS_EMBEDDED_SEEKBACK:
                    LOG("CoreELEC p3i build with built-in embedded subtitle fix found. Disabling our fix.")

            elif "CPM" in stdout:
                CE_VS10 = True
                LOG("CoreELEC CPM build found. VS10 mode switching available.")

            elif "samurihl" in stdout:
                try:
                    build_ts = int(stdout.split("samurihl_")[-1])
                    CE_VS10 = build_ts >= CE_SAMURIHL_VS10_MIN
                    if CE_VS10:
                        LOG("CoreELEC samurihl build found. VS10 mode switching available.")
                    CE_NEEDS_EMBEDDED_SEEKBACK = build_ts < CE_SAMURIHL_EMBED_FIXED
                    if not CE_NEEDS_EMBEDDED_SEEKBACK:
                        LOG("CoreELEC samurihl build with built-in embedded subtitle fix found. Disabling our fix.")
                except ValueError:
                    pass

            platform = "Linux"
            try:
                model = subprocess.check_output(['cat', '/proc/device-tree/model']).decode().strip("\0 \n\r")
                vendor, device = model.split()
            except:
                pass
            try:
                platform_version = stdout.split(":")[1].strip()
            except:
                pass

            if model:
                #device = ("{} ({})".format(model, stdout.strip("\0 \n\r")).replace("\0", "")
                #          .replace("\n", "").replace("\r", ""))
                device = "{} (CoreELEC)".format(model).replace("\0", "").replace("\n", "").replace("\r", "")
            return True

    except:
        pass
    return False

def getLibreELEC():
    try:
        with open('/etc/os-release', 'r') as f:
            if re.search(r'(?im)^(?:ID|NAME)=["\']?LibreELEC["\']?\s*$', f.read()):
                return True
    except Exception:
        pass
    return False


def getWebOS():
    try:
        stdout = subprocess.check_output('uname -a', shell=True).decode()
        match = re.search(r'webos', stdout, re.IGNORECASE)
        if match:
            return True

    except:
        pass
    return False


def getPlatformFlavor():
    flavor = 'default'
    if platform in ['Linux', 'RaspberryPi']:
        flavor = (
            "CoreELEC" if getCoreELEC()
            else "LibreELEC" if getLibreELEC()
            else "LG WebOS" if getWebOS()
            else 'default'
        )

    if flavor != 'default':
        LOG("{} detected".format(flavor))
    return flavor


def isAltSeekRecommended(flavor=None):
    if flavor is None:
        flavor = platformFlavor
    return flavor in ('CoreELEC', 'LG WebOS')


def isELEC():
    return platformFlavor in ('CoreELEC', 'LibreELEC')


platformFlavor = getPlatformFlavor()
altSeekRecommended = isAltSeekRecommended(platformFlavor)


def getRunningAddons():
    try:
        return xbmcvfs.listdir('addons://running/')[1]
    except:
        return []


def getUserAddons():
    try:
        return xbmcvfs.listdir('addons://user/all')[1]
    except:
        return []


USER_ADDONS = getUserAddons()


SLUGIFY_RE1 = re.compile(r'[^\w\s-]')
SLUGIFY_RE2 = re.compile(r'[-\s]+')


def slugify(value):
    """
    Converts to lowercase, removes non-word characters (alphanumerics and
    underscores) and converts spaces to hyphens. Also strips leading and
    trailing whitespace.
    """
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode('ascii')
    value = SLUGIFY_RE1.sub('', value).strip().lower()
    return SLUGIFY_RE2.sub('-', value)


def getProgressImage(obj, perc=None, view_offset=None):
    if not obj and not perc:
        return ''

    if obj:
        if not view_offset:
            view_offset = obj.get('viewOffset') and obj.viewOffset.asInt()
        if not view_offset or not obj.get('duration'):
            return ''
        try:
            view_offset = int(view_offset)
        except ValueError:
            return ''
        pct = int((view_offset / obj.duration.asFloat()) * 100)
    else:
        pct = perc
    pct = pct - pct % 2  # Round to even number - we have even numbered progress only
    pct = max(pct, 2)
    return 'script.plex/progress/{0}.png'.format(pct)


# Hue offset per corner, applied to _fakeBackgroundPanelCorners()'s single hashed base hue - a
# small spread rather than one flat wash, so a faked panel still reads as a soft gradient like a
# real one. Kept subtle (max 0.08 = ~29 degrees) so adjacent corners stay harmonious, not clashing.
_FAKE_CORNER_HUE_OFFSETS = (('topLeft', -0.04), ('topRight', 0.04), ('bottomLeft', -0.08), ('bottomRight', 0.08))


def _fakeBackgroundPanelCorners(seed, maxValue=0.3, saturation=0.4):
    """Deterministic, neutral-but-colorful stand-in for real ultraBlurColors - used when an item
    has none (Photo/PhotoDirectory/most Music items, or any item the server just didn't return it
    for). A flat black/default panel reads as dull next to titles that do have real per-item
    color, so this hashes a stable identifier (the item's ratingKey, ideally) into a base hue and
    spreads it gently across the 4 corners (see _FAKE_CORNER_HUE_OFFSETS) - same HSV value clamp
    and a similarly modest fixed saturation as the real path, so a faked panel reads as "the same
    kind of tasteful dark panel", not a visually distinct fallback. md5, not the builtin hash():
    Python's string hash is randomized per-process (PYTHONHASHSEED) unless disabled, which would
    make the same item's fake color change every time Kodi restarts - md5 is stable forever, so a
    given item always gets the same color, no flicker across sessions or hub-row scrolling.
    """
    base_hue = (int(hashlib.md5(str(seed).encode('utf-8')).hexdigest(), 16) % 360) / 360.0
    result = {}
    for corner, offset in _FAKE_CORNER_HUE_OFFSETS:
        r, g, b = colorsys.hsv_to_rgb((base_hue + offset) % 1.0, saturation, maxValue)
        result[corner] = 'FF{:02X}{:02X}{:02X}'.format(round(r * 255), round(g * 255), round(b * 255))
    return result


def backgroundPanelCorners(ultraBlurColors, seed=None, maxValue=0.3):
    """
    The Modern (2027) theme's colour panel's 4 corner colours (lib/panel_texture.py), from the item's ultraBlurColors - the server's
    per-corner colours for its art - rather than pixels of the art itself (Kodi's Python has no image library).

    Each corner's HSV *value* (not HSL lightness) goes through softPanelValue(): dark colours as they are, bright
    ones rolled off, so the panel never glares while a bright corner still reads brighter than a middling one.

    Returns a dict of up to 4 ARGB hex strings keyed 'topLeft'/'topRight'/'bottomLeft'/'bottomRight'. When the item
    has no ultraBlurColors data at all: falls back to _fakeBackgroundPanelCorners(seed) if a seed was given (value
    maxValue), otherwise returns {} - no panel, the window's own colour.
    """
    if not ultraBlurColors:
        if seed is not None:
            return _fakeBackgroundPanelCorners(seed, maxValue=maxValue)
        return {}

    result = {}
    for corner in ('topLeft', 'topRight', 'bottomLeft', 'bottomRight'):
        rgbHex = ultraBlurColors.get(corner)
        if not rgbHex:
            continue
        try:
            r, g, b = (int(rgbHex[i:i + 2], 16) for i in (0, 2, 4))
        except (ValueError, TypeError):
            continue
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        v = softPanelValue(v)
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        result[corner] = 'FF{:02X}{:02X}{:02X}'.format(round(r * 255), round(g * 255), round(b * 255))
    return result


# The colour panel's brightness curve for the server's corner colours: HSV value unchanged up to the knee, then
# rolled off towards knee + rolloff. Chosen on 2026-11-03 against Animal's 715 films and shows: their median panel
# lands halfway between the old hard 0.3 cap's and Plex's own current apps' (which apply no limit at all), while
# unlike a raised hard cap a bright corner still reads brighter than a middling one.
SOFT_PANEL_KNEE = 0.15
SOFT_PANEL_ROLLOFF = 0.342


def softPanelValue(v):
    if v <= SOFT_PANEL_KNEE:
        return v
    return SOFT_PANEL_KNEE + SOFT_PANEL_ROLLOFF * math.tanh((v - SOFT_PANEL_KNEE) / SOFT_PANEL_ROLLOFF)


def backgroundFromArt(art, width=1920, height=1080, background=colors.noAlpha.Background, blur=None, opacity=None):
    """The background's transcode of art: blurred and dimmed by the background settings, unless told otherwise (the
    Modern (2027) theme's hero art is sharp and opaque)."""
    if not art:
        return

    w, h = scaleResolution(width, height, by=addonSettings.backgroundResolutionScalePerc)
    return art.asTranscodedImageURL(
        w, h,
        blur=addonSettings.backgroundArtBlurAmount2 if blur is None else blur,
        opacity=addonSettings.backgroundArtOpacityAmount2 if opacity is None else opacity,
        background=background
    )


# Below this width/height a logo reads as a badge rather than a wordmark, and stacked lockups get scaled
# down until they're unreadable - the plain title looks better. "The Mandalorian and Grogu" is about 2:1.
CLEAR_LOGO_MIN_RATIO = 2.5


def clearLogoAspect(item, logo, cache_only=False):
    """
    The logo's width/height, or None when it can't be measured.

    Plex sends no dimensions with the Image element, so this asks the transcoder for a 64px copy - a couple
    of kilobytes - and reads them straight out of the PNG header. Cached against the logo's own URL, which
    carries the art's timestamp, so it costs one request the first time an item is seen, nothing afterwards,
    and re-measures by itself when the artwork changes.
    """
    from lib.data_cache import dcm

    # A lookup on a worker can finish after a server switch.
    server_uuid = getattr(getattr(item, 'server', None), 'uuid', None)
    cached = dcm.getCacheData('clear_logo_aspect', str(logo), server_uuid=server_uuid)
    if cached or cache_only:
        return cached

    try:
        head = requests.get(logo.asTranscodedImageURL(64, 64, format='png', minSize=0),
                            headers=plexnet.util.BASE_HEADERS.copy(), timeout=5).content[:24]
        if head[:8] != b'\x89PNG\r\n\x1a\n':
            return None
        w, h = struct.unpack('>II', head[16:24])
    except Exception:
        DEBUG_LOG("Couldn't measure clear logo: {0}", lambda: str(logo))
        return None

    if not h:
        return None

    ratio = round(w / float(h), 3)
    dcm.setCacheData('clear_logo_aspect', str(logo), ratio, server_uuid=server_uuid)
    return ratio


def clearLogoFrom(item, width, height, cache_only=False, *, allow_tall=False):
    """
    The item's clear logo scaled to its control, or '' when it has none or the user doesn't want them.

    Kodi loads background textures at screen size and minifies them on the GPU, so handing it the full-size
    logo gives visibly jagged edges - the server has to do the resizing. png rather than the transcoder's
    default, so the alpha channel survives.

    minSize is off, unlike everywhere else: it makes the server scale until the box is covered and crop the
    overflow, which is what you want for a poster and never for a logo - a wide wordmark would be blown up
    until its height filled the box and then have its sides cut off. Off means fit inside the box instead.

    Tall hero boxes accept any aspect ratio and need no measurement request.
    """
    if not getSetting('clear_logos', True):
        return ''

    # anything that isn't a Video (artists, albums) has no clearLogo and yields an empty PlexValue here
    logo = getattr(item, 'clearLogo', None)
    if not logo:
        return ''

    # a signed link that has run out (Silo's: SiloServer.imageExpired()) loads nothing, and the skins hide the
    # title while there's a logo: the title instead
    server = getattr(item, 'server', None)
    if getattr(server, 'imageExpired', None) and server.imageExpired(logo):
        return ''

    # too square to read as a wordmark: fall back to the written title. Unmeasurable logos are shown, so a
    # server that won't answer the probe costs nothing more than the odd squarish logo slipping through. A server
    # that hands its images back full size (Silo: resizesImages) has no small copy to probe: shown unmeasured.
    if not allow_tall and getattr(server, 'resizesImages', True):
        ratio = clearLogoAspect(item, logo, cache_only=cache_only)
        if cache_only and ratio is None:
            return None
        if ratio is not None and ratio < CLEAR_LOGO_MIN_RATIO:
            return ''

    return logo.asTranscodedImageURL(width, height, format='png', minSize=0)


def trackIsPlaying(track):
    return xbmc.getCondVisibility('String.StartsWith(MusicPlayer.Comment,{0})'.format('PLEX-{0}:'.format(track.ratingKey)))


def addURLParams(url, params):
        if '?' in url:
            url += '&'
        else:
            url += '?'
        url += six.moves.urllib.parse.urlencode(params)
        return url


OSS_CHUNK = 65536


def getOpenSubtitlesHash(size, url):
    long_long_format = "q"  # long long
    byte_size = struct.calcsize(long_long_format)
    hash_ = filesize = size
    if filesize < OSS_CHUNK * 2:
        return

    buffer = b''
    for _range in ((0, OSS_CHUNK), (filesize-OSS_CHUNK, filesize)):
        try:
            r = requests.get(url, headers={"range": "bytes={0}-{1}".format(*_range)}, stream=True)
        except:
            return ''
        buffer += r.raw.read(OSS_CHUNK)

    for x in range(int(OSS_CHUNK / byte_size) * 2):
        size = x * byte_size
        (l_value,) = struct.unpack(long_long_format, buffer[size:size + byte_size])
        hash_ += l_value
        hash_ = hash_ & 0xFFFFFFFFFFFFFFFF

    return format(hash_, "016x")

SETTING_RE = re.compile(r'<setting id="(?P<name>.+?)"[^>]*?>', re.MULTILINE | re.DOTALL)


def dumpSettings():
    from .windows import settings
    from collections import OrderedDict

    sections = set(settings.Settings.SECTION_IDS) - {"about", "player_user"}

    main_settings_dict = OrderedDict([(k,
                                       OrderedDict([(s.ID, (s.get(as_code=True), s.default))
                                                    for s in settings.Settings.SETTINGS[k][1]
                                                    if s is not None and not s.userAware])) for k in sections])
    main_revmap = {k: i for i in sections for k in main_settings_dict[i].keys()}
    adv_settings_dict = OrderedDict([(s, (getSetting(s, d), d)) for s, d in AddonSettings._proxiedSettings])

    try:
        f = xbmcvfs.File(os.path.join(translatePath(ADDON.getAddonInfo("profile")), "settings.xml"))
        try:
            data = f.read()
        finally:
            f.close()
        all_settings = SETTING_RE.findall(data)
    except:
        LOG('{}: No settings.xml found', ADDON_ID)
        return

    final = OrderedDict({"settings": OrderedDict((k, []) for k in sections), "addon_settings": [], "unspecified": []})

    for s in all_settings[:]:
        # get setting from main settings
        sec = main_revmap.get(s)

        if sec:
            ms = main_settings_dict[sec][s]
            try:
                v = json.loads(ms[0], default=ms[0])
            except:
                v = ms[0]
            final["settings"][sec].append({s: {"value": v, "default": ms[1], "changed": v != ms[1]}})
            all_settings.remove(s)
            continue
        advs = adv_settings_dict.get(s)
        if advs:
            try:
                v = json.loads(advs[0], default=advs[0])
            except:
                v = advs[0]
            final["addon_settings"].append({s: {"value": v, "default": advs[1], "changed": v != advs[1]}})
            all_settings.remove(s)
            continue

    # per-device report corrections are free text the viewer typed (windows/playback_support.py)
    all_settings = [s for s in all_settings if not s.startswith("playback.support.")]
    remove_keys = ("xml_cache.mpaResources",)
    for key in remove_keys:
        all_settings.remove(key)

    def decode(v):
        try:
            return json.loads(v)
        except:
            return v

    final["unspecified"] += [{s: decode(getSetting(s))} for s in all_settings]
    final = plexnet.util.cleanObjTokens(final,
                                        mask_keys=("token", "authToken", "uuid", "name", "ID", "thumb", "email", "id",
                                                   "title", "username", "address"),
                                        dict_cls=OrderedDict)

    DEBUG_LOG("Settings dump: {}", pprint.pformat(final, compact=True))


def garbageCollect():
    gc.collect(2)



def windowRef(window):
    """A weak reference to a window or dialog about to be closed and dropped, for
    collectIfAlive(). None when it can't be weakly referenced, which collectIfAlive() treats as
    still alive."""
    try:
        return weakref.ref(window)
    except TypeError:
        return None


def collectIfAlive(ref):
    """Collect only if a closed window or dialog outlived its caller's last reference.

    Kodi destroys a Python window's native side only once the Python object is freed, and hands
    Python windows a fixed range of IDs, so one caught in a reference cycle lingers until a full
    collection, and Python rarely runs one on its own. Every close used to force one just in case:
    100-300 ms on the AM6B, stopping every Python thread, in the middle of closing a menu (E4 in
    the navigation review). Refcounting frees a window without cycles the moment its caller drops
    it, so this only collects when the weak reference says that didn't happen, and logs which
    window it was so the cycle can be found.
    """
    window = ref() if ref is not None else True
    if window is None:
        return
    name = type(window).__name__ if ref is not None else 'window'
    del window
    DEBUG_LOG("Closed {0} still referenced, collecting, by: {1}", name,
              _describeReferrers(ref) if ref is not None else 'unknown')
    gc.collect(2)
    if ref is not None and ref() is not None:
        DEBUG_LOG("Closed {0} still referenced after collecting, by: {1}", name, _describeReferrers(ref))


def _describeReferrers(ref):
    """What still refers to a closed window, for collectIfAlive()'s log: each referrer's type, a
    bound method's name and what holds it, an instance attribute's owner and name."""
    import sys
    window = ref()
    here = sys._getframe()
    out = []
    # Plain loops: a comprehension naming window would hold it in a closure cell on older Pythons,
    # which would then show up as a referrer.
    referrers = gc.get_referrers(window)
    for r in referrers:
        if r is here:
            continue
        kind = type(r).__name__
        if kind == 'method':
            holders = []
            for h in gc.get_referrers(r):
                if h is not here and h is not referrers:
                    holders.append(type(h).__name__)
            out.append('{0}.{1} (held by {2})'.format(type(window).__name__, r.__func__.__name__,
                                                     ', '.join(holders) or 'nothing'))
        elif isinstance(r, dict):
            owner = 'dict'
            for o in gc.get_referrers(r):
                if getattr(o, '__dict__', None) is r:
                    owner = type(o).__name__
                    break
            keys = []
            for k, v in r.items():
                if v is window:
                    keys.append(str(k))
            out.append('{0}.{1}'.format(owner, '/'.join(keys[:3])))
        else:
            out.append(kind)
    del referrers
    out.append('refcount {0}'.format(sys.getrefcount(window) - 2))
    del window
    return '; '.join(out)

def cleanupCacheFolder():
    try:
        base = translatePath("special://temp")
        for f in fast_iglob(os.path.join(base, "theme_*.mp3")):
            fn = os.path.join(base, f)
            DEBUG_LOG("Removing leftover cached file: {}", fn)
            xbmcvfs.delete(fn)
    except:
        pass


def shutdown():
    global MONITOR, ADDON, T
    setShutdown()
    del MONITOR
    del T
    del ADDON
