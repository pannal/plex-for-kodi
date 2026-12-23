# coding=utf-8
import threading

from lib import spoiler_blur, util
from lib.data_cache import dcm
from lib.genres import GENRES_TV_BY_SYN
from plexnet import util as pnUtil


class SpoilersMixin(object):
    # off until cacheSpoilerSettings(): a screen not set up yet hides nothing
    spoilerSetting = ()
    noTitles = False
    noImages = False
    noSummaries = False

    def __init__(self, *args, **kwargs):
        self._noSpoilers = None
        self.spoilerSetting = ["unwatched"]
        self.noTitles = False
        self.noRatings = False
        self.noImages = False
        self.noResumeImages = False
        self.noSummaries = False
        self.spoilersAllowedFor = True
        # spoilerCovered(): show genres this screen has looked up (show ratingKey -> tags, empty lists too, which the
        # data cache drops), the shows being fetched and who's waiting on each, and the fetch queue
        self._spoilerGenres = {}
        self._spoilerWaiting = {}
        self._spoilerQueue = []
        self._spoilerLock = threading.Lock()
        self.cacheSpoilerSettings()

    def cacheSpoilerSettings(self):
        self.spoilerSetting = util.getSetting('no_episode_spoilers4')
        self.noTitles = 'no_unwatched_episode_titles' in self.spoilerSetting
        self.noRatings = 'hide_ratings' in self.spoilerSetting
        self.noImages = 'blur_images' in self.spoilerSetting
        self.noResumeImages = 'blur_resume_images' in self.spoilerSetting
        self.noSummaries = 'hide_summary' in self.spoilerSetting
        self.spoilersAllowedFor = util.getSetting('spoilers_allowed_genres2')

    @property
    def noSpoilers(self):
        return self.getNoSpoilers()

    def getCachedGenres(self, rating_key):
        genres = dcm.getCacheData("show_genres", rating_key)
        if genres:
            return [pnUtil.AttributeDict(tag=g) for g in genres]

    def getNoSpoilers(self, item=None, show=None):
        """
        when called without item or show, retains a global noSpoilers value, otherwise return dynamically based on item
        or show
        returns: "off" if spoilers unnecessary, otherwise "unwatched" or "funwatched"
        """
        if not item and not show and self._noSpoilers is not None:
            return self._noSpoilers

        if item and item.type != "episode":
            return "off"

        nope = "funwatched" if "in_progress" in self.spoilerSetting else "unwatched" \
            if "unwatched" in self.spoilerSetting else "off"

        if nope != "off" and self.spoilersAllowedFor:
            # instead of making possibly multiple separate API calls to find genres for episode's shows, try to get
            # a cached value instead
            genres = []
            if item or show:
                genres = self.getCachedGenres(item and item.grandparentRatingKey or show.ratingKey)

            if not genres:
                show = getattr(self, "show_", show or (item and item.show()) or None)
                if not show:
                    return "off"

            if not genres and show:
                genres = show.genres()

            for g in genres:
                main_tag = GENRES_TV_BY_SYN.get(g.tag)
                if main_tag and main_tag in self.spoilersAllowedFor:
                    nope = "off"
                    break

        if item or show:
            self._noSpoilers = nope
            return self._noSpoilers
        return nope

    def spoilerCovered(self, ep, on_known=None):
        """
        Whether ep's spoilers are hidden - an episode the settings cover: unwatched, or never played with "In
        progress", outside the allowed genres (as hideSpoilers()) - with no request on the calling thread, for a
        screen that builds many items (the playlist screen, Search). Its show's genres come from this screen's own
        record, then the data cache. When neither has them the answer is True - hiding is the safe way to be wrong -
        and they're fetched on a worker, one show at a time, which then calls on_known(ep) (on that worker, while the
        screen is open: spoilerScreenOpen()) so the item can be redone.
        """
        if getattr(ep, 'TYPE', None) != 'episode':
            return False
        if 'in_progress' in self.spoilerSetting:
            # played once already: a re-watch in progress has nothing left to spoil
            if ep.isPlayed:
                return False
        elif 'unwatched' in self.spoilerSetting:
            if ep.isWatched:
                return False
        else:
            return False
        if not self.spoilersAllowedFor:
            return True
        key = ep.get('grandparentRatingKey')
        if not key:
            return True
        key = u'{0}'.format(key)
        with self._spoilerLock:
            genres = self._spoilerGenres.get(key)
        if genres is None:
            genres = dcm.getCacheData("show_genres", key)
            if genres:
                with self._spoilerLock:
                    self._spoilerGenres[key] = list(genres)
            else:
                self._fetchShowGenres(key, ep, on_known)
                return True
        return not any(GENRES_TV_BY_SYN.get(g) in self.spoilersAllowedFor for g in genres)

    def spoilerScreenOpen(self):
        """Whether spoilerCovered()'s callbacks may still touch this screen."""
        return getattr(self, 'isOpen', True) and not getattr(self, '_closing', False)

    def _fetchShowGenres(self, key, ep, on_known):
        with self._spoilerLock:
            waiting = self._spoilerWaiting.get(key)
            if waiting is not None:
                if on_known:
                    waiting.append((ep, on_known))
                return
            self._spoilerWaiting[key] = [(ep, on_known)] if on_known else []
            self._spoilerQueue.append((key, ep))
            start = len(self._spoilerQueue) == 1
        if start:
            thread = threading.Thread(target=self._showGenresWorker, name='SpoilersMixin.genres')
            thread.daemon = True
            thread.start()

    def _showGenresWorker(self):
        while True:
            with self._spoilerLock:
                if not self._spoilerQueue:
                    return
                key, ep = self._spoilerQueue[0]
            genres = []
            try:
                if self.spoilerScreenOpen() and not util.MONITOR.abortRequested():
                    show = ep.show()
                    genres = [g.tag for g in (show and show.genres() or [])]
            except Exception as e:
                # covered, then: no exemption without the genres
                util.DEBUG_LOG("Spoilers: no genres for show {0}: {1}", key, e)
            with self._spoilerLock:
                self._spoilerGenres[key] = genres
                waiting = self._spoilerWaiting.pop(key, [])
                self._spoilerQueue.pop(0)
            for item, on_known in waiting:
                if not self.spoilerScreenOpen():
                    break
                try:
                    on_known(item)
                except Exception:
                    util.ERROR()

    def hideSpoilers(self, ep, fully_watched=None, watched=None, use_cache=True):
        """
        returns boolean on whether we should hide spoilers for the given episode
        """
        watched = watched if watched is not None else ep.isWatched
        # "In progress" hides an episode until it's been played once: a re-watch in progress (played, with a resume
        # point - not isFullyWatched) has nothing left to spoil
        fullyWatched = fully_watched if fully_watched is not None else ep.isPlayed
        nspoil = self.getNoSpoilers(item=ep if not use_cache else None)
        return ((nspoil == 'funwatched' and not fullyWatched) or
                (nspoil == 'unwatched' and not watched))

    # rows whose episodes are their own thumbnail with "use episode thumbnail" on (wideArt())
    RESUME_ROWS = ("continueWatching", "home.continue", "home.ondeck", "watchlist.continueWatching")
    _JELLYFIN_RESUME_PREFIX = "jellyfin."
    _JELLYFIN_RESUME_SUFFIX = ".continue_watching"

    @classmethod
    def isResumeRow(cls, row_identifier):
        """Whether row_identifier is a Continue Watching / On Deck row (including per-library Jellyfin resume rows)."""
        return row_identifier in cls.RESUME_ROWS or (
            isinstance(row_identifier, str)
            and row_identifier.startswith(cls._JELLYFIN_RESUME_PREFIX)
            and row_identifier.endswith(cls._JELLYFIN_RESUME_SUFFIX)
            and len(row_identifier) > len(cls._JELLYFIN_RESUME_PREFIX) + len(cls._JELLYFIN_RESUME_SUFFIX)
        )

    def wideArt(self, obj, row_identifier=None):
        """
        The image a wide (16:9) tile shows, and its image options: Home's wide rows (HomeWindow._showHub(), with_art)
        and their See more grid (see_more.Ar16x9GridWindow) both draw with it, so a tile looks the same in each.
        - an episode in a Continue Watching row with "use episode thumbnail" on: its own thumbnail, blurred while its
          spoilers are hidden and resume images are to be blurred, or its show's art or poster when blur is unavailable
        - an episode whose spoilers are hidden while images are to be blurred (spoilerCovered(): no request on this
          thread): its show's art, as its own can be a still from it (Jellyfin's and Silo's backdrops), else the poster
          it inherits
        - anything else: its art, else its poster
        """
        if getattr(obj, 'TYPE', None) == 'episode':
            if util.addonSettings.continueUseThumb and self.isResumeRow(row_identifier):
                blur = self.noResumeImages and self.hideSpoilers(obj, use_cache=False)
                if blur and not getattr(getattr(obj, 'server', None), 'blursImages', True):
                    return obj.get('grandparentArt') or obj.get('grandparentThumb'), {}
                return obj.thumb, blur and {"blur": util.addonSettings.episodeNoSpoilerBlur} or {}
            if self.noImages and self.spoilerCovered(obj):
                safe = getattr(obj, 'grandparentArt', None) or obj.defaultThumb
                ep_thumb = getattr(obj, 'thumb', None)
                if safe and ep_thumb and safe == ep_thumb and not getattr(getattr(obj, 'server', None), 'blursImages', True):
                    safe = self.spoilerFallbackArt(obj)
                return safe, {}
        return obj.defaultArt or obj.defaultThumb, {}

    def wideArtPosterFallback(self, obj, selected_thumb, row_identifier=None):
        """
        Poster fallback to layer under a wide tile's fanart when the fanart URL fails (e.g. returns 404).

        Returns a distinct, non-empty poster image when wideArt() selected fanart (obj.defaultArt, or
        grandparentArt under spoiler hiding); None otherwise. Strictly respects spoiler-hide rules so an
        unwatched episode's own thumbnail is never exposed.
        """
        if not selected_thumb:
            return None

        is_episode = getattr(obj, 'TYPE', None) == 'episode'
        if is_episode:
            if util.addonSettings.continueUseThumb and self.isResumeRow(row_identifier):
                blur = self.noResumeImages and self.hideSpoilers(obj, use_cache=False)
                if blur and not getattr(getattr(obj, 'server', None), 'blursImages', True):
                    gp_art = obj.get('grandparentArt')
                    gp_thumb = obj.get('grandparentThumb')
                    if gp_art and selected_thumb == gp_art and gp_thumb and gp_thumb != selected_thumb:
                        return gp_thumb
                return None

            if self.noImages and self.spoilerCovered(obj):
                gp_art = getattr(obj, 'grandparentArt', None)
                if not gp_art or selected_thumb != gp_art:
                    return None
                poster = getattr(obj, 'defaultThumb', None)
                ep_thumb = getattr(obj, 'thumb', None)
                if not poster or poster == selected_thumb or (ep_thumb and poster == ep_thumb):
                    return None
                return poster

        default_art = getattr(obj, 'defaultArt', None)
        if not default_art or selected_thumb != default_art:
            return None

        poster = getattr(obj, 'defaultThumb', None)
        if not poster or poster == selected_thumb:
            return None

        if is_episode:
            hide_ep_thumb = (self.noImages and self.spoilerCovered(obj)) or (
                self.isResumeRow(row_identifier) and self.noResumeImages and self.hideSpoilers(obj, use_cache=False)
            )
            ep_thumb = getattr(obj, 'thumb', None)
            if hide_ep_thumb and ep_thumb and poster == ep_thumb:
                return None

        return poster

    @staticmethod
    def _attr(ep, name):
        return ep.get(name) if hasattr(ep, 'get') else getattr(ep, name, None)

    @classmethod
    def spoilerFallbackArt(cls, ep):
        """Spoiler-safe artwork for an unwatched episode (show backdrop or show/season poster, never its still)."""
        return cls._attr(ep, 'grandparentArt') or cls._attr(ep, 'grandparentThumb') or cls._attr(ep, 'parentThumb')

    def episodeThumbURL(self, ep, width, height, blur=0, on_blurred=None):
        """Thumbnail URL for an episode, honoring spoiler blur across every backend.

        Servers with blursImages=True (Plex, Jellyfin) apply blur server-side via getImageTranscodeURL().
        Servers with blursImages=False (Silo) never return the raw unblurred episode still when blur is
        requested: they return a cached local Pillow-blurred JPEG if present, otherwise return spoiler-safe
        show artwork immediately and populate the blurred JPEG asynchronously via on_blurred(path).
        """
        thumb = self._attr(ep, 'thumb')
        if not blur:
            return thumb.asTranscodedImageURL(width, height) if thumb else ''
        server = getattr(ep, 'server', None)
        if getattr(server, 'blursImages', True):
            return thumb.asTranscodedImageURL(width, height, blur=blur) if thumb else ''
        raw_url = thumb.asTranscodedImageURL(width, height) if thumb else ''
        if raw_url:
            if spoiler_blur.native_blur_available():
                native = spoiler_blur.native_blur_url(raw_url, width, height, blur)
                if native:
                    return native
            cached = spoiler_blur.cached_path(raw_url, width, height, blur)
            if cached:
                return cached
            if on_blurred is not None:
                delivered = []

                def _deliver(path):
                    delivered.append(path)
                    on_blurred(path)

                spoiler_blur.blur_async(raw_url, width, height, blur, _deliver, server=server)
                if delivered:
                    return delivered[0]
        fallback = self.spoilerFallbackArt(ep)
        return fallback.asTranscodedImageURL(width, height) if fallback else ''

    def getThumbnailOpts(self, ep, fully_watched=None, watched=None, hide_spoilers=None):
        if not self.noImages or self.getNoSpoilers(item=ep) == "off":
            return {}
        return (hide_spoilers if hide_spoilers is not None else
                self.hideSpoilers(ep, fully_watched=fully_watched, watched=watched)) \
            and {"blur": util.addonSettings.episodeNoSpoilerBlur} or {}
