# coding=utf-8
import traceback

from lib import backgroundthread, util
from lib.i18n import T
from lib.windows import kodigui
from lib.windows import dropdown
from plexnet import plexapp, plexobjects, util as pnUtil, exceptions



def watchlistServer(manager=None):
    """The server the watchlist is on: the server manager's own watchlist server when it has one (a Silo server keeps
    its watchlist itself), otherwise plex.tv's Discover server."""
    manager = manager or plexapp.SERVERMANAGER
    return manager.getWatchlistServer() if hasattr(manager, 'getWatchlistServer') else manager.getDiscoverServer()

class WatchlistCheckBaseTask(backgroundthread.Task):
    def setup(self, server_uuid, guid, callback):
        self.server_uuid = server_uuid
        self.guid = guid
        self.callback = callback
        return self

    def getServer(self):
        return plexapp.SERVERMANAGER.getServer(self.server_uuid)


class AvailabilityCheckTask(WatchlistCheckBaseTask):
    def setup(self, *args, **kwargs):
        media_type = kwargs.pop('media_type', None)
        WatchlistCheckBaseTask.setup(self, *args)
        self.media_type = media_type
        return self

    def run(self):
        if self.isCanceled():
            return

        server = None
        found = None
        try:
            if self.isCanceled():
                return

            server = self.getServer()
            res = server.query("/library/all", guid=self.guid, type=plexobjects.searchType(self.media_type))
            if res and res.get("size", 0):
                # find ratingKey
                found = []
                for child in res:
                    if child.tag in ("Directory", "Video"):
                        rk = child.get("ratingKey")
                        if rk:
                            metadata = {"rating_key": rk, "resolution": None, "bitrate": None, "season_count": None,
                                        "available": None, "server_uuid": str(self.server_uuid), "type": self.media_type,
                                        "library_title": child.get("librarySectionTitle"),
                                        "edition": child.get("editionTitle")}

                            # find resolution for movies
                            if self.media_type == "movie":
                                for _child in child:
                                    if _child.tag == "Media":
                                        metadata["resolution"] = _child.get("videoResolution")
                                        metadata["bitrate"] = _child.get("bitrate")
                                        break
                            else:
                                metadata["season_count"] = child.get("childCount")
                            metadata["available"] = child.get("originallyAvailableAt")
                            found.append((server.name, metadata))

                if found:
                    # sort by quality
                    if self.media_type == "movie" and len(found) > 1:
                        # a copy without a bitrate counts as the lowest, rather than failing the server's whole answer
                        found.sort(key=lambda item: int(item[1]["bitrate"] or 0), reverse=True)
        except:
            util.ERROR()
            found = None
        finally:
            del server

        # always resolve the callback, otherwise the window's availability-checking state never settles
        self.callback(found or None)


class IsWatchlistedTask(WatchlistCheckBaseTask):
    def run(self):
        if self.isCanceled():
            return

        is_wl = None
        try:
            is_wl = is_watchlisted(guid=self.guid, server=self.getServer())
        except:
            util.ERROR()

        # always resolve the callback; None = state unknown, keep the old one
        self.callback(is_wl)


def is_watchlisted(guid, server):
    """
    Returns True/False for the item's watchlist state, None if the state couldn't be determined
    (e.g. discover endpoint gateway timeout).
    """
    try:
        res = server.query("/library/metadata/{}/userState".format(guid))
    except Exception as e:
        util.LOG("Watchlist: userState check for {} failed: {}", guid, repr(e))
        return None

    # some etree foo to find the watchlisted state
    if res and res.get("size", 0):
        for child in res:
            if child.tag == "UserState":
                if child.get("watchlistedAt", None):
                    return True
        return False


def wl_wrap(f):
    def wrapper(cls, item, *args, **kwargs):
        if not cls.wl_enabled:
            return

        # if watchlist not wanted, return

        return f(cls, item, *args, **kwargs)
    return wrapper


def GUIDToRatingKey(guid):
    return guid.rsplit("/")[-1]


def is_continuing_series(guid, server):
    """Is a show still being made? Discover's isContinuingSeries="1"; an ended show has no such attribute. True when
    Discover couldn't be asked: a show stays on the watchlist rather than coming off on a guess."""
    try:
        res = server.query("/library/metadata/{}".format(guid))
    except Exception as e:
        util.LOG("Watchlist: series status check for {} failed: {}", guid, repr(e))
        return True
    if res is not None:
        for child in res:
            return child.get("isContinuingSeries") == "1"
    return True


def regular_episode_count(guid, server):
    """A show's episodes outside the specials (season 0), by Discover's seasons - its show-level leafCount counts the
    specials too. None when Discover couldn't be asked."""
    try:
        res = server.query("/library/metadata/{}/children".format(guid))
    except Exception as e:
        util.LOG("Watchlist: season check for {} failed: {}", guid, repr(e))
        return None
    if res is None:
        return None
    return sum(int(child.get("leafCount") or 0) for child in res if child.get("index") != "0")


def showFinished(ref):
    """Whether a fully watched watchlist item may come off: anything but a show, yes; a show once Discover says it has
    ended and the server holds at least the episodes Discover lists outside the specials. One still being made, or
    with episodes the server hasn't got, stays on for those still to watch."""
    if ref.TYPE != 'show' or not (ref.guid and ref.guid.startswith("plex://")):
        return True
    server = pnUtil.SERVERMANAGER.getDiscoverServer()
    key = GUIDToRatingKey(ref.guid)
    if is_continuing_series(key, server):
        util.LOG("Watchlist: show {} is still running, keeping it on the watchlist", ref.ratingKey)
        return False
    expected = regular_episode_count(key, server)
    try:
        have = sum(s.leafCount.asInt() for s in ref.seasons() if s.index.asInt() != 0)
    except Exception as e:
        util.LOG("Watchlist: couldn't count the episodes of show {}: {}", ref.ratingKey, repr(e))
        have = None
    if expected is None or have is None or have < expected:
        util.LOG("Watchlist: show {} has {} of {} episodes here, keeping it on the watchlist", ref.ratingKey, have,
                 expected)
        return False
    return True


def autoRemoveFromWatchlist(item, fully_watched=None):
    """Use known session completion when supplied, otherwise verify show metadata."""
    if (not util.getUserSetting('watchlist_auto_remove', True)
            or not util.getUserSetting('use_watchlist', True) or pnUtil.ACCOUNT.isOffline):
        return

    try:
        if fully_watched is not None:
            if fully_watched and item.TYPE in ('show', 'movie') and showFinished(item):
                removeFromWatchlistBlind(item.guid, item)
            return
        ref = item
        if item.TYPE in ('episode', 'season', 'show'):
            key = (item.grandparentRatingKey if item.TYPE == 'episode' else
                   item.parentRatingKey if item.TYPE == 'season' else item.ratingKey)
            if not key:
                return
            # Episode.show() may be cached, and reload() preserves old data on
            # failure. Require a fresh, matching show with its OnDeck progress.
            data = item.server.query('/library/metadata/{}'.format(key), cachable=False, includeOnDeck=1)
            if data is None or len(data) != 1:
                return
            snapshot = data[0]
            if snapshot.get('type') != 'show' or snapshot.get('ratingKey') != str(key):
                return
            ref = plexobjects.buildItem(item.server, snapshot, initpath=None)
            if ref.leafCount.asInt() <= 0:
                return
        elif item.TYPE != 'movie':
            return

        if ref.isFullyWatched and showFinished(ref):
            removeFromWatchlistBlind(ref.guid, ref)
    except Exception:
        util.ERROR('Watchlist: Could not verify completion for automatic removal')


def removeFromWatchlistBlind(guid, ref):
    if not util.getUserSetting("use_watchlist", True) or pnUtil.ACCOUNT.isOffline:
        return

    util.DEBUG_LOG("Watchlist: Blind: Trying to blindly remove {}", guid)
    try:
        if not guid or not guid.startswith("plex://"):
            return

        server = watchlistServer()

        g = GUIDToRatingKey(guid)
        if not is_watchlisted(g, server):
            # False or None (state unknown, e.g. gateway timeout); don't touch the watchlist blindly
            return

        tries = 0
        while tries < 3:
            server.query("/actions/removeFromWatchlist", ratingKey=g, method="put")
            state = is_watchlisted(g, server)
            if state is None:
                util.LOG("Watchlist: Blind: Couldn't verify removal of {}", guid)
                return
            if not state:
                break
            util.LOG("Watchlist: Blind: Item still watchlisted, retrying ({}/3)", tries + 1)
            util.MONITOR.waitForAbort(0.1)
            tries += 1
        else:
            util.LOG("Watchlist: Blind: Action failed.")
            return
    except:
        exc = traceback.format_exc()
        util.DEBUG_LOG("Watchlist: Failed to blindly remove {}: {}", guid, exc)
    else:
        util.DEBUG_LOG("Watchlist: Possibly Removed {}", guid)
        util.showNotification(T(34077, "{} successfully removed from Watchlist").format(ref.defaultTitle),
                              time_ms=3000, header=T(34000, "Watchlist"))


class WatchlistUtilsMixin(object):
    # unset until watchlist_setup(): watchlist_reinit() does nothing on a screen that never set it up
    wl_ref = None
    wl_enabled = False

    WL_BTN_WAIT = 2302
    WL_BTN_MULTIPLE = 2303
    WL_BTN_SINGLE = 2304
    WL_BTN_UPCOMING = 2305

    WL_BTN_STATE_NOT_WATCHLISTED = 308
    WL_BTN_STATE_WATCHLISTED = 309

    WL_RELEVANT_BTNS = (302, WL_BTN_WAIT, WL_BTN_MULTIPLE, WL_BTN_SINGLE, WL_BTN_UPCOMING)

    WL_BTN_STATE_BTNS = (WL_BTN_STATE_NOT_WATCHLISTED, WL_BTN_STATE_WATCHLISTED)

    wl_availability = None

    def __init__(self, *args, **kwargs):
        super(WatchlistUtilsMixin, self).__init__()
        self.wl_availability = []
        self.is_watchlisted = False
        self.wl_enabled = False
        self.wl_ref = None
        self.wl_item_children = []

    def watchlist_setup(self, item):
        """The watchlist on or off for this screen. Returns whether it has just come on - the item's
        watchlisted state not asked for yet."""
        wasEnabled = self.wl_enabled
        self.wl_enabled = bool(util.getUserSetting("use_watchlist", True) and not pnUtil.ACCOUNT.isOffline
                               and item.guid and item.guid.startswith("plex://"))
        self.wl_ref = GUIDToRatingKey(item.guid)
        self.setBoolProperty("watchlist_enabled", self.wl_enabled)
        return self.wl_enabled and not wasEnabled

    def focusWithoutWatchlist(self, fallback):
        """A Discover item with the Watchlist off has no button in its row: its availability button comes from the
        Watchlist's check, which doesn't run, and focus was left on the hidden Play. The summary instead, or fallback
        (a show's seasons) without one. True if it was such an item."""
        # the Modern (2027) theme's row hides that button with the Watchlist off; PM4K's keeps it
        if not self.fromWatchlist or self.wl_enabled or not kodigui.themeShipsTemplates():
            return False
        from lib.windows import windowutils
        target = windowutils.SUMMARY_BUTTON_ID if self.getProperty('summary') else fallback
        kodigui.waitForVisibility(target, amount=1)
        self.setFocusId(target)
        return True

    def watchlist_reinit(self, item):
        """Shown again (onReInit()): watchlist_setup() again, as the account may have come back online
        meanwhile (MyPlexAccount.scheduleOfflineRetry()) or gone offline - set up once, a screen opened
        offline never showed the buttons. Only on a screen that set it up."""
        if self.wl_ref is None:
            return False
        return self.watchlist_setup(item)

    @wl_wrap
    def wl_item_verbose(self, meta):
        """A server's copy as the AVAILABILITY row tells it: a film's resolution and bitrate, a show's seasons. Only what
        the server gave: a server can list the item without them (AvailabilityCheckTask leaves them None), then ''."""
        if meta["type"] == "movie":
            resolution, bitrate = meta.get("resolution"), meta.get("bitrate")
            res = resolution and (resolution.upper() if "k" in resolution else "{}p".format(resolution))
            rate = bitrate and pnUtil.bitrateToString(int(bitrate) * 1024)
            return '{} ({})'.format(res, rate) if res and rate else res or rate or ''
        seasons = meta.get("season_count")
        if not seasons:
            return ''
        return (T(34006, '{} season') if int(seasons) == 1 else T(34003, '{} seasons')).format(seasons)

    def wl_server_verbose(self, server_name, meta):
        """One server in the AVAILABILITY row: its name, and what it has when it said."""
        verbose = self.wl_item_verbose(meta)
        return "{}: {}".format(server_name, verbose) if verbose else server_name

    @wl_wrap
    def wl_item_opener(self, ref, item_open_callback, selected_item=None):
        if len(self.wl_availability) > 1 and not selected_item:
            # choose
            options = []
            for idx, tup in enumerate(self.wl_availability):
                server, meta = tup
                verbose = self.wl_item_verbose(meta)
                if meta.get('edition'):
                    verbose = ' - '.join(filter(None, [meta['edition'], verbose]))
                place = '{0}/{1}'.format(server, meta["library_title"])
                options.append({'key': idx,
                                'display': '{0}, {1} '.format(place, verbose) if verbose else place
                              })

            choice = dropdown.showDropdown(
                options=options,
                pos=(660, 441),
                close_direction='none',
                set_dropdown_prop=False,
                header=T(34004, 'Choose server'),
                dialog_props=self.dialogProps,
                align_items="left"
            )

            if not choice:
                return

            return self.wl_item_opener(ref, item_open_callback, selected_item=self.wl_availability[choice['key']][1])

        item_meta = selected_item or self.wl_availability[0][1]
        rk = item_meta.get("rating_key", None)
        if rk:
            server_differs = item_meta["server_uuid"] != plexapp.SERVERMANAGER.selectedServer.uuid
            server = orig_srv = plexapp.SERVERMANAGER.selectedServer

            if server_differs:
                server = plexapp.SERVERMANAGER.getServer(item_meta["server_uuid"])

            try:
                if server_differs:
                    # fire event to temporarily change server
                    util.LOG("Temporarily changing server source to: {}", server.name)
                    plexapp.util.APP.trigger('change:tempServer', server=server)

                item_open_callback(item=rk, inherit_from_watchlist=False, server=server, is_watchlisted=True,
                                   directly_from_watchlist=True,
                                   came_from=self.wl_ref)
            finally:
                if server_differs:
                    util.LOG("Reverting to server source: {}", orig_srv.name)
                    plexapp.util.APP.trigger('change:tempServer', server=orig_srv)

            self.checkIsWatchlisted(ref)

    @wl_wrap
    def wl_auto_remove(self, ref):
        util.LOG("Watchlist: DEBUG: %s, %s, %s %s" % (ref.ratingKey, self.is_watchlisted, ref.isFullyWatched, util.getUserSetting('watchlist_auto_remove', True)))
        if self.is_watchlisted and ref.isFullyWatched and util.getUserSetting('watchlist_auto_remove', True) \
                and showFinished(ref):
            # _modifyWatchlist returns the new watchlisted state; anything other than False means
            # the removal couldn't be verified (e.g. gateway timeout)
            if self.removeFromWatchlist(ref) is not False:
                util.LOG("Watchlist: Couldn't auto-remove item {} from watchlist", ref.ratingKey)
                return
            util.LOG("Watchlist: Item {} is fully watched, removed from watchlist", ref.ratingKey)
            util.showNotification(T(34077, "{} successfully removed from Watchlist").format(ref.defaultTitle),
                                  time_ms=3000, header=T(34000, "Watchlist"))
            return True
        elif not ref.isFullyWatched:
            util.LOG("Watchlist: Item {} is not fully watched, skipping", ref.ratingKey)

    @wl_wrap
    def watchlistItemAvailable(self, item, shortcut_watchlisted=False):
        """
        Is a watchlisted item available on any of the user's Plex servers?
        :param item:
        :return:
        """

        if shortcut_watchlisted:
            self.is_watchlisted = True
            self.setBoolProperty("is_watchlisted", True)
        self.setBoolProperty("wl_availability_checking", True)
        self.wl_checking_servers = len(list(pnUtil.SERVERMANAGER.connectedServers))
        self.wl_play_button_id = self.WL_BTN_WAIT

        def wl_set_btn():
            if not self.lastFocusID or self.lastFocusID in self.WL_RELEVANT_BTNS:
                change_to = None
                if self.wl_checking_servers:
                    change_to = self.WL_BTN_WAIT
                elif len(self.wl_availability) > 1:
                    change_to = self.WL_BTN_MULTIPLE
                elif len(self.wl_availability) == 1:
                    change_to = self.WL_BTN_SINGLE
                elif not self.wl_availability:
                    change_to = self.WL_BTN_UPCOMING

                if change_to and self.wl_play_button_id != change_to:
                    self.wl_play_button_id = change_to
                    # wait for visibility
                    kodigui.waitForVisibility(self.wl_play_button_id)
                    self.focusPlayButton(extended=True)

        wl_set_btn()

        def wl_av_callback(data):
            if data:
                self.wl_availability += data
                for server_name, metadata in data:
                    util.DEBUG_LOG("Watchlist availability: {}: {}", server_name, metadata)
                    self.wl_item_children.append(metadata['rating_key'])

            self.setBoolProperty("wl_availability", len(self.wl_availability) == 1)
            self.setBoolProperty("wl_availability_multiple", len(self.wl_availability) > 1)
            self.wl_checking_servers -= 1
            if self.wl_checking_servers == 0:
                self.setBoolProperty("wl_availability_checking", False)
            try:
                if self.wl_availability:
                    compute = ", ".join(self.wl_server_verbose(sn, meta) for sn, meta in self.wl_availability)
                    self.setProperty("wl_server_availability_verbose", compute)
            finally:
                # the button row's focus, whatever the row's text came to: this check is what focuses it on a
                # watchlist screen, which had nothing focused and dead arrow keys when the text failed
                wl_set_btn()

        for cserver in pnUtil.SERVERMANAGER.connectedServers:
            task = AvailabilityCheckTask().setup(cserver.uuid, item.guid, wl_av_callback, media_type=item.type)
            backgroundthread.BGThreader.addTask(task)

    @wl_wrap
    def checkIsWatchlisted(self, item):
        """
        Is an item on the user's watch list?
        :param item:
        :return:
        """

        if not self.wl_enabled:
            return False

        def callback(state):
            if state is None:
                util.LOG("Watchlist: Couldn't parse watchlist response, assuming old state")
                return
            self.is_watchlisted = state
            self.setBoolProperty("is_watchlisted", state)
            util.DEBUG_LOG("Watchlist state for item {}: {}", item.ratingKey, state)

        wl_rk = GUIDToRatingKey(item.guid)
        task = IsWatchlistedTask().setup('plexdiscover', wl_rk, callback)
        backgroundthread.BGThreader.addTask(task)

    def _modifyWatchlist(self, item, method="addToWatchlist"):
        server = watchlistServer()

        try:
            g = GUIDToRatingKey(item.guid)
            tries = 0
            wl_action_failed = False
            while tries < 3:
                server.query("/actions/{}".format(method), ratingKey=g, method="put")
                is_wl = is_watchlisted(g, server)
                if is_wl is None:
                    # couldn't verify the action (e.g. gateway timeout); don't claim success, don't keep retrying
                    util.LOG("Watchlist: Couldn't verify action {} for {}", method, item.ratingKey)
                    wl_action_failed = True
                    break
                if (is_wl and method == "addToWatchlist") or (not is_wl and method == "removeFromWatchlist"):
                    break
                util.LOG("Watchlist: Action didn't succeed, retrying ({}/3)", tries + 1)
                util.MONITOR.waitForAbort(0.1)
                tries += 1
            else:
                util.LOG("Watchlist: Action failed.")
                wl_action_failed = True

            if wl_action_failed:
                return self.is_watchlisted

            util.LOG("Watchlist action {} for {} succeeded", method, item.ratingKey)
            self.is_watchlisted = method == "addToWatchlist"
            self.setBoolProperty("is_watchlisted", method == "addToWatchlist")
            pnUtil.APP.trigger("watchlist:modified")
            return method == "addToWatchlist"
        except exceptions.BadRequest:
            util.LOG("Watchlist action {} for {} failed", method, item.ratingKey)
            return self.is_watchlisted

    @wl_wrap
    def addToWatchlist(self, item):
        return self._modifyWatchlist(item)

    @wl_wrap
    def removeFromWatchlist(self, item):
        return self._modifyWatchlist(item, method="removeFromWatchlist")

    @wl_wrap
    def toggleWatchlist(self, item):
        return self._modifyWatchlist(item, method="removeFromWatchlist" if self.is_watchlisted else "addToWatchlist")
