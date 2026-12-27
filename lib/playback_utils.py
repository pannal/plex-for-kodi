# coding=utf-8
import json
import os
from copy import deepcopy
from collections import namedtuple, OrderedDict

from kodi_six import xbmcvfs
from plexnet import plexapp, versions

from lib import util



ADDON = util.ADDON


PlaybackSettings = namedtuple("PlaybackSettings", (
    "binge_mode", "auto_skip_intro", "auto_skip_credits", "show_intro_skip_early",
    "skip_post_play_tv", "media_version", "auto_sync",
))
# Preserve the on-disk keys in the same order as the settings above.
ATTR_MAP = dict(zip(("b", "i", "c", "e", "p", "v", "s"), PlaybackSettings._fields))

VIRTUAL_ATTRS = ("media_version",)

# I know dicts are ordered in py3, but we want to be compatible with py2.
TRANS_MAP = OrderedDict((
    ("binge_mode", 33618),
    ("auto_skip_intro", 32522),
    ("auto_skip_credits", 32526),
    ("show_intro_skip_early", 33505),
    ("skip_post_play_tv", 32973),
    ("auto_sync", 33655),
))

ATTR_MAP_REV = dict((v, k) for k, v in ATTR_MAP.items())


class PlaybackManager(object):
    """
    Manages the playback settings for individual shows; falls back to the global default if no specifics set
    """
    version = 1
    _data = None
    # each saved file's media and part IDs and provider, beside "data": "v" keeps the plain media ID older releases read
    _files = None
    _currentServerUUID = None
    _currentUserID = None
    # whether the last change (__call__()) reached the file; its in-memory data holds for the session either way
    lastSaveOk = True

    transMap = TRANS_MAP

    dataPath = os.path.join(util.translatePath(ADDON.getAddonInfo("profile")), "playback_settings.json")

    # this could be a property, but w/e
    glob = None

    def __init__(self):
        self.reset()
        # bind settings change signals
        for k, v in ATTR_MAP.items():
            if k in VIRTUAL_ATTRS:
                continue
            plexapp.util.APP.on('change:{}'.format(v), lambda **kwargs: self.setGlob(**kwargs))

        plexapp.util.APP.on('change:selectedServer', lambda **kwargs: self.setServerUUID(**kwargs))
        plexapp.util.APP.on('change:tempServer', lambda **kwargs: self.setServerUUID(**kwargs))
        plexapp.util.APP.on("loaded:cached_user", lambda **kwargs: self.setUserID(**kwargs))
        plexapp.util.APP.on("change:user", lambda **kwargs: self.setUserID(**kwargs))
        plexapp.util.APP.on('init', lambda **kwargs: self.setUserID(**kwargs))

    def deinit(self):
        # unbind settings change signals
        for k, v in ATTR_MAP.items():
            if k in VIRTUAL_ATTRS:
                continue
            plexapp.util.APP.off('change:{}'.format(v), lambda **kwargs: self.setGlob(**kwargs))

        plexapp.util.APP.off('change:selectedServer', lambda **kwargs: self.setServerUUID(**kwargs))
        plexapp.util.APP.off('change:tempServer', lambda **kwargs: self.setServerUUID(**kwargs))
        plexapp.util.APP.off("loaded:cached_user", lambda **kwargs: self.setUserID(**kwargs))
        plexapp.util.APP.off("change:user", lambda **kwargs: self.setUserID(**kwargs))
        plexapp.util.APP.off('init', lambda **kwargs: self.setUserID(**kwargs))

    def __call__(self, obj, key=None, value=None, kv_dict=None):
        # shouldn't happen
        if not self._currentServerUUID:
            util.DEBUG_LOG("APP.PlaybackManager, something's wrong: ServerUUID: {}, UserID: {}",
                           self._currentServerUUID, self._currentUserID)
            return

        csid = self._currentServerUUID
        cuid = self._currentUserID
        identity = None
        if key == 'media_version' and value:
            if not cuid or obj.server.uuid != csid:
                return self.glob
            choice = obj.mediaChoice
            if choice and choice.media and choice.media.id == value:
                identity = dict(versions.identity(choice.media), provider=versions.provider(obj.server))

        # set
        if (key is not None and value is not None) or kv_dict is not None:
            # prepare value dict
            if csid not in self._data:
                self._data[csid] = {}

            if cuid not in self._data[csid]:
                self._data[csid][cuid] = {}

            ukv = {key: value} if not kv_dict else kv_dict
            before = self.itemState(obj) if 'media_version' in ukv else None

            if obj.ratingKey not in self._data[csid][cuid]:
                self._data[csid][cuid][obj.ratingKey] = {}

            for k, v in ukv.items():
                # don't write globals into the storage
                if v != getattr(self.glob, k):
                    self._data[csid][cuid][obj.ratingKey][ATTR_MAP_REV[k]] = v
                else:
                    # new val set to global default, delete specific val
                    if ATTR_MAP_REV[k] in self._data[csid][cuid][obj.ratingKey]:
                        del self._data[csid][cuid][obj.ratingKey][ATTR_MAP_REV[k]]

            # empty specific settings? clean up
            if not self._data[csid][cuid][obj.ratingKey]:
                del self._data[csid][cuid][obj.ratingKey]

            if 'media_version' in ukv:
                kept = ukv['media_version'] != self.glob.media_version
                self._setFileIdentity(csid, cuid, obj.ratingKey, identity if kept else None)

            self.lastSaveOk = self.save()
            if before and not self.lastSaveOk:
                # a version choice that wasn't written isn't kept either: the next write of the file would save it
                self.restoreItem(before, save=False)
            return self.glob._replace(**ukv)

        if not obj.ratingKey:
            return self.glob

        # get
        data = self._data.get(csid, {}).get(cuid, {}).get(obj.ratingKey, None)
        if data:
            return self.glob._replace(**dict((ATTR_MAP[k], v) for k, v in data.items()))
        return self.glob

    def itemState(self, obj):
        """What this profile keeps for obj, for restoreItem() to put back when a write that goes with a change fails."""
        csid, cuid, ratingKey = self._currentServerUUID, self._currentUserID, obj.ratingKey
        return (csid, cuid, ratingKey,
                deepcopy(self._data.get(csid, {}).get(cuid, {}).get(ratingKey)),
                deepcopy((self._files or {}).get(csid, {}).get(cuid, {}).get(ratingKey)))

    def restoreItem(self, state, save=True):
        """Put back what itemState() read; False when that couldn't be written."""
        csid, cuid, ratingKey, data, identity = state
        items = self._data.setdefault(csid, {}).setdefault(cuid, {})
        if data:
            items[ratingKey] = data
        else:
            items.pop(ratingKey, None)
        self._setFileIdentity(csid, cuid, ratingKey, identity)
        if save:
            self.lastSaveOk = self.save()
        return self.lastSaveOk is not False

    def _setFileIdentity(self, csid, cuid, ratingKey, identity):
        if self._files is None:
            self._files = {}
        if identity:
            self._files.setdefault(csid, {}).setdefault(cuid, {})[ratingKey] = identity
            return
        items = self._files.get(csid, {}).get(cuid, {})
        if items.pop(ratingKey, None) is not None and not items:
            del self._files[csid][cuid]
            if not self._files[csid]:
                del self._files[csid]

    def mediaVersion(self, ratingKey):
        """The media ID saved as this profile's file for the item, '' for none."""
        saved = (self._data or {}).get(self._currentServerUUID, {}).get(self._currentUserID, {}).get(ratingKey, {})
        value = saved.get('v')
        if isinstance(value, dict):
            value = value.get('media')
        return str(value) if value else ''

    def fileIdentity(self, obj):
        """The saved file's media and part IDs and provider, while they still describe the saved media ID: a release
        that doesn't know them writes a plain ID and drops them, and its choice wins."""
        ratingKey = obj.ratingKey
        identity = (self._files or {}).get(self._currentServerUUID, {}).get(self._currentUserID, {}).get(ratingKey)
        if identity and identity.get('media') and identity.get('media') == self.mediaVersion(ratingKey):
            return dict(identity)
        return None

    def _splitIdentities(self, data):
        """A file saved as an object in "v" (development builds) becomes the plain ID plus its identity beside "data"."""
        moved = False
        for csid, users in data.items():
            for cuid, items in users.items():
                for ratingKey, entry in items.items():
                    value = entry.get('v')
                    if not isinstance(value, dict):
                        continue
                    moved = True
                    if value.get('media'):
                        entry['v'] = str(value['media'])
                        self._setFileIdentity(csid, cuid, ratingKey, dict(value, media=str(value['media'])))
                    else:
                        del entry['v']
        return moved

    def reset(self):
        self._data = self.load()
        if plexapp.SERVERMANAGER and plexapp.SERVERMANAGER.selectedServer:
            self.setServerUUID()

        if plexapp.ACCOUNT:
            self.setUserID()
        self.setGlob()

    def setGlob(self, skey=None, value=None, **kwargs):
        if skey is not None and value is not None:
            self.glob = self.glob._replace(**{skey: value})
        else:
            self.glob = PlaybackSettings(**dict((k, util.getUserSetting(k)) for k in ATTR_MAP.values()))

    def setServerUUID(self, server=None):
        if not server and not plexapp.SERVERMANAGER.selectedServer:
            return
        self._currentServerUUID = (server if server is not None else plexapp.SERVERMANAGER.selectedServer).uuid

    def setUserID(self, account=None, reallyChanged=False):
        if not account and not plexapp.ACCOUNT:
            return
        self._currentUserID = (account if account is not None and reallyChanged else plexapp.ACCOUNT).ID
        self.setGlob()

    def load(self):
        # new load method, v1
        self._files = {}
        if os.path.isfile(self.dataPath):
            try:
                f = xbmcvfs.File(self.dataPath)
                try:
                    obj = json.loads(f.read())
                finally:
                    f.close()

                version = obj["version"]
                data = obj["data"]
                # older releases read only "version" and "data", and write back only those
                files = obj.get("files")
            except:
                util.ERROR("Couldn't load playback_settings.json")
                return {}
            self._files = files if isinstance(files, dict) else {}

            if version < self.version:
                migratedAny = False
                for v in range(version + 1, self.version + 1):
                    migFunc = "migrateV{}".format(v)
                    if hasattr(self, migFunc):
                        migResult, data = getattr(self, migFunc)(data)
                        if migResult:
                            util.DEBUG_LOG("Migrated playback_settings.json to format v{}", v)
                            migratedAny = True
                if migratedAny:
                    self.save(data=data)

            if self._splitIdentities(data):
                self.save(data=data)

            return data

        else:
            # migrate legacy data
            jstring = plexapp.util.INTERFACE.getRegistry("BingeModeSettings")
            if not jstring:
                # fallback
                jstring = plexapp.util.INTERFACE.getRegistry("AutoSkipSettings")
            if not jstring:
                return {}

            try:
                util.DEBUG_LOG("Loading old BingeModeSettings")
                obj = json.loads(jstring)
                migData = {}
                # migrate old BM settings into new format
                for serverID, userIDs in obj.items():
                    migData[serverID] = {}
                    for userID, ratingKeys in userIDs.items():
                        migData[serverID][userID] = {}
                        for ratingKey, value in ratingKeys.items():
                            migData[serverID][userID][ratingKey] = {"b": value}

                # plexapp.util.INTERFACE.clearRegistry("BingeModeSettings")
                self.save(data=migData)
                return migData
            except:
                util.DEBUG_LOG("Couldn't parse old BingeModeSettings")
            return {}

    def save(self, data=None):
        """False when playback_settings.json couldn't be written."""
        try:
            f = xbmcvfs.File(self.dataPath, "w")
            try:
                obj = {"version": self.version, "data": data or self._data}
                if self._files:
                    obj["files"] = self._files
                # Kodi's File.write() reports a failed write by returning False, not by raising
                if f.write(json.dumps(obj)) is False:
                    raise IOError("write failed")
            finally:
                f.close()
        except:
            util.ERROR("Couldn't write playback_settings.json")
            return False
        return True
