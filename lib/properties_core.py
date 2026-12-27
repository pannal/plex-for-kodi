# coding=utf-8

from kodi_six import xbmc, xbmcgui

from lib.kodi_util import GLOBAL_PROP_BASE

def _getGlobalProperty(key, base=GLOBAL_PROP_BASE):
    return xbmc.getInfoLabel('Window(10000).Property({0})'.format(base.format(key)))

def _setGlobalProperty(key, val, base=GLOBAL_PROP_BASE):
    xbmcgui.Window(10000).setProperty(base.format(key), val)

def _setGlobalBoolProperty(key, boolean, base=GLOBAL_PROP_BASE):
    xbmcgui.Window(10000).setProperty(base.format(key), boolean and '1' or '')
