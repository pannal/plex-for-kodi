# coding=utf-8

from kodi_six import xbmcvfs

from lib.util import LOG, ERROR
from lib.kodi_util import ADDON_ID


class AdvancedSettings(object):
    _data = None

    def __init__(self):
        self.load()

    def __bool__(self):
        return bool(self._data)

    __nonzero__ = __bool__

    def getData(self):
        return self._data

    def load(self):
        if xbmcvfs.exists("special://profile/advancedsettings.xml"):
            try:
                f = xbmcvfs.File("special://profile/advancedsettings.xml")
                try:
                    self._data = f.read()
                finally:
                    f.close()
            except:
                LOG('{}: No advancedsettings.xml found', ADDON_ID)

    def write(self, data=None):
        data = data or self._data
        if not data:
            return

        try:
            f = xbmcvfs.File("special://profile/advancedsettings.xml", "w")
            try:
                # Kodi's File.write() reports a failed write by returning False, not by raising
                if f.write(data) is False:
                    raise IOError("write failed")
            finally:
                f.close()
        except:
            ERROR("Couldn't write advancedsettings.xml")
            return False
        self._data = data
        return True


adv = AdvancedSettings()
