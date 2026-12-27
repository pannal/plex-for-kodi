# coding=utf-8
from __future__ import absolute_import
import datetime
import os

from functools import wraps

from . import plexobjects
from . import media
from . import plexmedia
from . import plexstream
from . import exceptions
from . import compat
from . import plexlibrary
from . import util
from . import mediachoice
from . import versions
from .mixins import AudioCodecMixin

from lib.data_cache import dcm


def _audioSelectionCacheId(rating_key):
    """Build a user-scoped identifier for the audio selection cache.

    dcm already scopes by server UUID; prefix the user ID so switching Plex
    users doesn't bleed selections across accounts.
    """
    from . import plexapp
    user_id = str(plexapp.ACCOUNT.ID or '') if plexapp.ACCOUNT else ''
    return "{}_{}".format(user_id, rating_key)
from lib.util import T, shortDF, durationToShortText
from lib.language_util import getNativeLanguages


class PlexVideoItemList(plexobjects.PlexItemList):
    def __init__(self, data, initpath=None, server=None, container=None):
        self._data = data
        self._initpath = initpath
        self._server = server
        self._container = container
        self._items = None

    @property
    def items(self):
        if self._items is None:
            if self._data is not None:
                self._items = [plexobjects.buildItem(self._server, elem, self._initpath, container=self._container) for elem in self._data]
            else:
                self._items = []

        return self._items


def forceMediaChoice(method):
    @wraps(method)
    def _impl(self, *method_args, **method_kwargs):
        # set mediaChoice if we don't have any yet, or the one we have is incomplete and the new one isn't
        media = method_kwargs.get("media", None)
        partIndex = method_kwargs.get("partIndex", 0)
        if not self.mediaChoice or not self.mediaChoice.media or not self.mediaChoice.media.hasStreams():
            if not media:
                # if we don't have a chosen media yet, check whether the user has previously chosen one
                requested = versions.requested(self)
                if requested:
                    media = versions.resolve(self, requested)
                if not media:
                    try:
                        media = self.media()[0]
                    except (TypeError, IndexError):
                        pass

            if not self.mediaChoice or media.hasStreams():
                self.setMediaChoice(media=media, partIndex=partIndex)
        return method(self, *method_args, **method_kwargs)
    return _impl


class Video(media.MediaItem, AudioCodecMixin):
    __slots__ = ("_settings",)

    TYPE = None
    manually_selected_sub_stream = False
    current_subtitle_is_embedded = False
    _current_subtitle_idx = None
    _prev_subtitle_idx = None
    _noSpoilers = False

    def __init__(self, *args, **kwargs):
        self._settings = None
        media.MediaItem.__init__(self, *args, **kwargs)
        AudioCodecMixin.__init__(self)
        self._noSpoilers = False

    def __eq__(self, other):
        return other and self.ratingKey == other.ratingKey

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash(self.ratingKey)

    def __repr__(self):
        return '<%s:%s>' % (self.__class__.__name__, self.ratingKey)

    def _setData(self, data):
        media.MediaItem._setData(self, data)
        self.images = plexobjects.PlexItemList(data, media.Image, media.Image.TYPE, server=self.server)
        self.ultraBlurColors = self._findUltraBlurColors(data)

    @property
    def clearLogo(self):
        for image in self.images:
            if image.type == 'clearLogo':
                return image.url

        return None

    @property
    def settings(self):
        if not self._settings:
            from . import plexapp
            self._settings = plexapp.PlayerSettingsInterface()

        return self._settings

    @settings.setter
    def settings(self, value):
        self._settings = value

    # overridden by Movie/Episode
    @property
    def subtitleStreams(self):
        return []

    @property
    def videoStreams(self):
        return []

    @property
    def audioStreams(self):
        return []

    @property
    def playbackSettings(self):
        return util.INTERFACE.playbackManager(self)

    def selectedVideoStream(self, fallback=False):
        if self.videoStreams:
            for stream in self.videoStreams:
                if stream.isSelected():
                    return stream
            if fallback:
                return self.videoStreams[0]
        return None

    def selectedAudioStream(self, fallback=False):
        if self.audioStreams:
            for stream in self.audioStreams:
                if stream.isSelected():
                    return stream
            if fallback:
                return self.audioStreams[0]
        return None

    def selectedSubtitleStream(self, forced_subtitles_override=False, deselect_subtitles=None,
                               fallback=False, ref="_current_subtitle_idx", force_from_plex=False):
        if ref:
            sidx = getattr(self, ref)
            if sidx is not None:
                try:
                    stream = self.subtitleStreams[sidx]
                    self.current_subtitle_is_embedded = stream.embedded
                    return stream
                except IndexError:
                    pass

        selas = self.selectedAudioStream()

        # The user understands this audio language (native-languages setting), so subtitles for it
        # are not wanted. This is the stronger, more specific signal: it gates the forced->full
        # override below (upgrading forced subs to full dialogue is meaningless when you follow the
        # audio), while the forced carve-out further down still lets forced/foreign-passage subs survive.
        audio_is_native = bool(deselect_subtitles and selas and str(selas.languageCode) in deselect_subtitles)

        if self.subtitleStreams:
            for stream in self.subtitleStreams:
                if stream.isSelected():
                    if force_from_plex:
                        if stream != force_from_plex:
                            continue
                        util.DEBUG_LOG("Subtitle stream requested to be the Plex decision, returning: {}", stream)
                        return stream

                    sel_stream = stream
                    stream_forced = sel_stream.forced_subtitle
                    if forced_subtitles_override and not audio_is_native and \
                            stream_forced and self.manually_selected_sub_stream != sel_stream.id:
                        # try finding a non-forced variant of this stream
                        possible_alt = None
                        for alt_stream in self.subtitleStreams:
                            if alt_stream.language == stream.language and alt_stream != stream \
                                    and not alt_stream.forced_subtitle:
                                if possible_alt and not possible_alt.key and alt_stream.key:
                                    possible_alt = alt_stream
                                    break
                                if not possible_alt:
                                    possible_alt = alt_stream
                        if possible_alt:
                            util.DEBUG_LOG("Selecting stream {} instead of {}", possible_alt, stream)
                            stream.setSelected(False)
                            possible_alt.setSelected(True)
                            stream_forced = False

                            sel_stream = possible_alt
                    if (not self.manually_selected_sub_stream or self.manually_selected_sub_stream != sel_stream.id) and \
                        audio_is_native and not stream_forced:
                        util.DEBUG_LOG("Not selecting {} subtitle stream because audio is {}",
                                       sel_stream.languageCode, selas.languageCode)
                        self._current_subtitle_idx = None
                        return

                    if self._current_subtitle_idx != sel_stream.typeIndex:
                        self._current_subtitle_idx = sel_stream.typeIndex
                    self.current_subtitle_is_embedded = sel_stream.embedded
                    return sel_stream
            if fallback:
                stream = self.subtitleStreams[0]
                if audio_is_native and not stream.forced_subtitle:
                    return
                if self._current_subtitle_idx != stream.typeIndex:
                    self._current_subtitle_idx = stream.typeIndex
                return stream
        return None

    def setMediaChoice(self, media=None, partIndex=0):
        try:
            media = media or self.media()[0]
        except (TypeError, IndexError):
            return

        self.mediaChoice = mediachoice.MediaChoice(media, partIndex=partIndex)

    @forceMediaChoice
    def selectStream(self, stream, _async=True, from_session=False, session_id=None, sync_to_server=True):
        # don't sync external streams to Plex server — it doesn't know about them
        if sync_to_server and not getattr(stream, 'isExternal', False):
            self.mediaChoice.part.setSelectedStream(stream.streamType.asInt(), stream.id, _async, from_session=from_session,
                                                    session_id=session_id, video=self)
        # Update any affected streams
        if stream.streamType.asInt() == plexstream.PlexStream.TYPE_AUDIO:
            for audioStream in self.audioStreams:
                if audioStream.id == stream.id:
                    audioStream.setSelected(True)
                elif audioStream.isSelected():
                    audioStream.setSelected(False)

            # remember user-initiated audio choices when external audio is in play, so the
            # selection survives video reloads (Plex doesn't track external streams).
            # Store only plain strings to avoid holding references to PlexObject-derived values.
            if sync_to_server and self._externalAudioStreams:
                rating_key = str(self.ratingKey) if self.ratingKey else None
                if rating_key:
                    if getattr(stream, 'isExternal', False):
                        data = ['external', str(stream.languageCode or ''), str(stream.codec or '')]
                    else:
                        data = ['embedded', str(stream.id)]
                    dcm.setCacheData('audio_selection', _audioSelectionCacheId(rating_key), data)
                    util.DEBUG_LOG('Cached audio selection for {}: {}', rating_key, data)
        elif stream.streamType.asInt() == plexstream.PlexStream.TYPE_SUBTITLE:
            self._current_subtitle_idx = None
            self.current_subtitle_is_embedded = False
            for subtitleStream in self.subtitleStreams:
                if subtitleStream.id == stream.id:
                    subtitleStream.setSelected(True)
                    self.current_subtitle_is_embedded = subtitleStream.embedded
                    self._current_subtitle_idx = subtitleStream.typeIndex
                elif subtitleStream.isSelected():
                    subtitleStream.setSelected(False)

    @forceMediaChoice
    def cycleSubtitles(self, forward=True, sync_to_server=False):
        """
        Only used by SeekDialog Subtitle Quick Settings to toggle subs
        @param sync_to_server: Don't persist changes to the PMS
        @return: selected stream
        """
        amount = len(self.subtitleStreams)
        if not amount:
            return False
        cur = self.selectedSubtitleStream()
        if not cur:
            # use fallback
            stream = self.selectedSubtitleStream(fallback=True)
        else:
            # set next if we're not at the end of the list
            if forward:
                if cur.typeIndex < len(self.subtitleStreams) - 1:
                    stream = self.subtitleStreams[cur.typeIndex+1]
                else:
                    stream = self.subtitleStreams[0]
            else:
                if cur.typeIndex > 0:
                    stream = self.subtitleStreams[cur.typeIndex - 1]
                else:
                    stream = self.subtitleStreams[-1]

        util.DEBUG_LOG("Selecting subtitle stream: {} (was: {})", stream, cur)
        self.selectStream(stream, sync_to_server=sync_to_server)
        return stream

    @forceMediaChoice
    def disableSubtitles(self, sync_to_server=False):
        """
        Only used by SeekDialog Subtitle Quick Settings to toggle subs
        @param sync_to_server: Don't persist changes to the PMS
        @return:
        """
        # store previously selected subtitle on disable, to be able to re-enable it from seekdialog
        self._prev_subtitle_idx = self._current_subtitle_idx
        self.selectStream(plexstream.NONE_STREAM, sync_to_server=sync_to_server)

    @forceMediaChoice
    def enableSubtitles(self, sync_to_server=False):
        """
        Only used by SeekDialog Subtitle Quick Settings to toggle subs
        @param sync_to_server: Don't persist changes to the PMS
        @return: selected stream
        """
        stream = self.selectedSubtitleStream(ref="_prev_subtitle_idx")
        if not stream:
            # use fallback
            stream = self.selectedSubtitleStream(fallback=True)
        self.selectStream(stream, sync_to_server=sync_to_server)
        return stream

    def findSubtitles(self, language="en", hearing_impaired=0, forced=0):
        if hasattr(self.server, 'searchSubtitles'):
            return self.server.searchSubtitles(self, language, hearing_impaired, forced)
        data = self.server.query('%s/subtitles' % self.key, language=language, hearingImpaired=hearing_impaired,
                                 forced=forced)
        if data:
            return [media.SubtitleStream(elem, initpath=self.initpath, server=self.server) for elem in data]
        return []

    def downloadSubtitles(self, key):
        if hasattr(self.server, 'downloadSubtitle'):
            # a Silo server's download comes back as the selected subtitle stream, or None
            return self.server.downloadSubtitle(self, key)
        self.server.query('%s/subtitles' % self.key, key=key, codec="srt", method=self.server.session.put)

    @property
    def hasSubtitle(self):
        return bool(self.selectedSubtitleStream())

    @property
    def hasSubtitles(self):
        return bool(self.subtitleStreams)

    def isVideoItem(self):
        return True

    @forceMediaChoice
    def _findStreams(self, streamtype, withMC=True):
        idx = 0
        streams = []
        source = [self.mediaChoice.media] if withMC else self.media()
        for media_ in source:
            parts = [self.mediaChoice.part] if withMC else media_.parts
            for part in parts:
                for stream in part.streams:
                    if stream.streamType.asInt() == streamtype:
                        stream.typeIndex = idx
                        streams.append(stream)
                        idx += 1
        return streams

    def analyze(self):
        """ The primary purpose of media analysis is to gather information about that media
            item. All of the media you add to a Library has properties that are useful to
            know - whether it's a video file, a music track, or one of your photos.
        """
        self.server.query('/%s/analyze' % self.key)

    def refresh(self):
        self.server.query('/library/metadata/%s/refresh' % self.ratingKey, method="put")
        self.clearCache()

    def markWatched(self, **kwargs):
        path = '/:/scrobble?key=%s&identifier=com.plexapp.plugins.library' % self.ratingKey
        # raw: an empty 200 answer is b'', and None means the request never completed (timeout, 503)
        accepted = self.server.query(path, raw=True) is not None
        self.clearCache()
        self.reload(**kwargs)
        return accepted

    def markUnwatched(self, **kwargs):
        path = '/:/unscrobble?key=%s&identifier=com.plexapp.plugins.library' % self.ratingKey
        accepted = self.server.query(path, raw=True) is not None
        self.clearCache()
        self.reload(**kwargs)
        return accepted

    def removeFromContinueWatching(self, **kwargs):
        if hasattr(self.server, 'removeFromContinueWatching'):
            self.server.removeFromContinueWatching(self)
        else:
            path = '/actions/removeFromContinueWatching?ratingKey={}'.format(self.ratingKey)
            self.server.query(path, method=self.server.session.put)
        self.reload(**kwargs)

    removeCW = removeFromContinueWatching

    # def play(self, client):
    #     client.playMedia(self)


    def _getStreamURL(self, **params):
        if self.TYPE not in ('movie', 'episode', 'track'):
            raise exceptions.Unsupported('Fetching stream URL for %s is unsupported.' % self.TYPE)
        mvb = params.get('maxVideoBitrate')
        vr = params.get('videoResolution')

        # import plexapp

        params = {
            'path': self.key,
            'offset': params.get('offset', 0),
            'copyts': params.get('copyts', 1),
            'protocol': params.get('protocol', 'hls'),
            'mediaIndex': params.get('mediaIndex', 0),
            'directStream': '1',
            'directPlay': '0',
            'X-Plex-Platform': params.get('platform', util.X_PLEX_PLATFORM),
            'X-Plex-Platform-Version': params.get('platformVersion', util.X_PLEX_PLATFORM_VERSION),
            # 'X-Plex-Platform': params.get('platform', util.INTERFACE.getGlobal('platform')),
            'maxVideoBitrate': max(mvb, 64) if mvb else None,
            'videoResolution': '{0}x{1}'.format(*vr) if vr else None
        }

        final = {}

        for k, v in params.items():
            if v is not None:  # remove None values
                final[k] = v

        streamtype = 'audio' if self.TYPE in ('track', 'album') else 'video'
        server = self.getTranscodeServer(True, self.TYPE)

        return server.buildUrl('/{0}/:/transcode/universal/start.m3u8?{1}'.format(streamtype, compat.urlencode(final)), includeToken=True)
        # path = "/video/:/transcode/universal/" + command + "?session=" + AppSettings().GetGlobal("clientIdentifier")

    @forceMediaChoice
    def resolutionString(self):
        if not self.mediaChoice:
            return ''
        res = self.mediaChoice.media.videoResolution
        if not res:
            return ''

        if res.isdigit():
            return '{0}p'.format(self.mediaChoice.media.videoResolution)
        else:
            return res.upper()

    @property
    def bestMedia(self):
        """The copy with the most pixels, the higher bitrate between equals, by height and bitrate as numbers: sorted
        by videoResolution ('4k', '1080', 'sd'), which PlexValue compares as integers, a film with two copies raised
        here and lost its captions. Raises ValueError with no media, which the captions catch."""
        return max(self.media(), key=lambda m: (int(m.get('height') or 0), int(m.get('bitrate') or 0)))

    def meta_resolutionString(self, *args, **kwargs):
        try:
            media = self.bestMedia
            if media.videoResolution.isdigit():
                return '{0}p'.format(media.videoResolution)
            else:
                return media.videoResolution.upper()
        except:
            return ''

    def meta_addedAt(self, *args, **kwargs):
        addedAt = self.get("addedAt")
        if addedAt:
            return datetime.datetime.fromtimestamp(addedAt.asFloat()).strftime(shortDF)
        return ''

    def meta_originallyAvailableAt(self, *args, **kwargs):
        val = self.get("originallyAvailableAt")
        if val:
            return datetime.datetime.strptime(val, "%Y-%m-%d").strftime(shortDF)
        return ''

    def meta_lastViewedAt(self, *args, **kwargs):
        val = self.get("lastViewedAt")
        if val:
            return datetime.datetime.fromtimestamp(val.asFloat()).strftime(shortDF)
        return ''

    def meta_contentRating(self, *args, **kwargs):
        return self.get("contentRating", '')

    def meta_duration(self, *args, **kwargs):
        return durationToShortText(self.get("duration", '').asInt(), noSpaces=True)

    def meta_viewCount(self, *args, **kwargs):
        return self.get("viewCount", '')

    def meta_mediaBitrate(self, *args, **kwargs):
        try:
            media = self.bestMedia
            bits = int(media.get("bitrate", ''))
            return util.bitrateToString(bits, multiplier=1000)
        except:
            return ''

    @forceMediaChoice
    def audioCodecString(self):
        if not self.mediaChoice:
            return ''
        codec = (self.mediaChoice.media.audioCodec or '').lower()

        return self.translateAudioCodec(codec).upper()

    @forceMediaChoice
    def videoCodecString(self):
        if not self.mediaChoice:
            return ''
        return (self.mediaChoice.media.videoCodec or '').upper()

    @property
    @forceMediaChoice
    def videoCodecRendering(self):
        if not self.mediaChoice:
            return ''
        stream = self.mediaChoice.videoStream

        if not stream:
            return ''

        return stream.videoCodecRendering

    @forceMediaChoice
    def audioChannelsString(self, translate_func=util.dummyTranslate):
        if not self.mediaChoice:
            return ''
        channels = self.mediaChoice.media.audioChannels.asInt()

        if channels == 1:
            return translate_func("Mono")
        elif channels == 2:
            return translate_func("Stereo")
        elif channels > 0:
            return "{0}.1".format(channels - 1)
        else:
            return ""

    @property
    def remainingTime(self):
        return self._remainingTime()

    def _remainingTime(self, view_offset=None):
        view_offset = view_offset if view_offset is not None else self.viewOffset.asInt()
        if not view_offset:
            return
        return (self.duration.asInt() - view_offset) // 1000

    @property
    def remainingTimeString(self):
        return self._remainingTimeString()

    def _remainingTimeString(self, view_offset=None):
        remt = self._remainingTime(view_offset=view_offset)
        if not remt:
            return ''
        seconds = remt
        hours = seconds // 3600
        minutes = (seconds - hours * 3600) // 60
        return (hours and "{}h ".format(hours) or '') + (minutes and "{}m".format(minutes) or "0m")

    def available(self):
        return any(v.isAccessible() for v in self.media())

    @property
    def combined_roles(self):
        roles = []
        if self.directors():
            roles += self.directors()[:2]
        if self.roles():
            roles += self.roles()
        return roles


class SectionOnDeckMixin(object):
    _sectionOnDeckCount = None

    def sectionOnDeck(self, offset=None, limit=None):
        query = '/library/sections/{0}/onDeck'.format(self.getLibrarySectionId())
        return plexobjects.listItems(self.server, query, offset=offset, limit=limit)

    @property
    def sectionOnDeckCount(self):
        if self._sectionOnDeckCount is None:
            self._sectionOnDeckCount = self.sectionOnDeck(0, 0).totalSize

        return self._sectionOnDeckCount


class CachableItemsMixin(object):
    @property
    def cachable(self):
        return 'items' in util.INTERFACE.getPreference('cache_requests') and not self._not_cachable

    def clearChildCaches(self, return_urls=False):
        # clear caches of this season and its items
        if not self.cachable:
            return
        cks = []
        urls = []
        for e in self.getImmediateChildren():
            cks_, urls_ = e.clearCache(return_urls=True)
            cks += cks_
            urls += urls_

        cks = list(set(cks))
        urls = list(set(urls))

        if return_urls:
            return cks, urls

        self._clearCache(cks, urls)


class PlayableVideo(CachableItemsMixin, Video, media.RelatedMixin):
    __slots__ = ("extras", "guids", "chapters")
    TYPE = None
    _videoStreams = None
    _audioStreams = None
    _subtitleStreams = None
    _externalAudioStreams = None
    _current_subtitle_idx = None
    isExtra = False

    def _setData(self, data):
        Video._setData(self, data)
        if self.isFullObject():
            self.extras = PlexVideoItemList(data.find('Extras'), initpath=self.initpath, server=self.server, container=self)
            self.guids = plexobjects.PlexItemList(data, media.Guid, media.Guid.TYPE, server=self.server)

            # the PMS Extras API can return protocol=mp4 when it doesn't make sense, mark this as an extra so the MDE
            # knows what to do
            for extra in self.extras:
                extra.isExtra = True
            self.chapters = plexobjects.PlexItemList(data, media.Chapter, media.Chapter.TYPE, server=self.server)

        self.resetStreams()

    def setMediaChoice(self, *args, **kwargs):
        """
        Reset cached streams after setting a mediaChoice
        """
        self._current_subtitle_idx = None
        super(PlayableVideo, self).setMediaChoice(*args, **kwargs)
        self.resetStreams()

    def resetStreams(self):
        self._videoStreams = None
        self._audioStreams = None
        self._subtitleStreams = None
        self._externalAudioStreams = None

    def reload(self, *args, **kwargs):
        if not kwargs.get('_soft'):
            if self.get('viewCount'):
                del self.viewCount
            if self.get('viewOffset'):
                del self.viewOffset

        fromMediaChoice = kwargs.pop("fromMediaChoice", False)
        forceSubtitlesFromPlex = kwargs.pop("forceSubtitlesFromPlex", False)

        kwargs["includeMarkers"] = 1

        # capture current IDs
        mediaID = None
        partID = None
        streamIDs = None
        reSelect = False
        requested = versions.requested(self)
        if (fromMediaChoice or requested) and self.mediaChoice and self.mediaChoice.part:
            reSelect = True
            mediaID = self.mediaChoice.media.id
            partID = self.mediaChoice.part.id
            partIDs = [part.id for part in self.mediaChoice.media.parts]
            streamIDs = {}
            if self.mediaChoice.media.hasStreams():
                if forceSubtitlesFromPlex:
                    subtitleStream = self.selectedSubtitleStream(ref=None, force_from_plex=forceSubtitlesFromPlex)
                else:
                    subtitleStream = self.selectedSubtitleStream(fallback=False,
                                                                 forced_subtitles_override=self.settings.getPreference("forced_subtitles_override", False) and util.ACCOUNT.subtitlesForced == 0,
                                                                 deselect_subtitles=getNativeLanguages(self.settings.getPreference("disable_subtitle_languages", [])))
                videoStream = self.selectedVideoStream(fallback=True)
                audioStream = self.selectedAudioStream(fallback=True)
                for stream in (videoStream, audioStream, subtitleStream):
                    if stream and stream.id:
                        streamIDs[stream.streamType] = stream.id
                if not subtitleStream:
                    # subtitles off here: None keeps them off over a server default. A track the audio language
                    # hides is still selected: that is the language policy, not a choice to keep.
                    subtitles = [s for s in self.mediaChoice.part.streams if s.streamType.asInt() == s.TYPE_SUBTITLE]
                    if subtitles and not any(s.isSelected() for s in subtitles):
                        streamIDs[subtitles[0].streamType] = None

        Video.reload(self, *args, **kwargs)

        # presentations can open with the same media ID: the one resolved (or with the same parts) is the one to restore
        wanted = None
        if requested:
            selected = versions.resolve(self, requested)
            if not selected:
                self.mediaChoice = None
                return self
            if selected.id != mediaID:
                versions.select(self, selected)
                return self
            wanted = selected
        elif reSelect:
            wanted = next((c for c in self.media if c.id == mediaID and [p.id for p in c.parts] == partIDs), None)

        # re-select selected IDs
        if reSelect:
            selMedia = None
            selPartIndex = 0
            for candidate in self.media:
                if candidate.id == mediaID and (wanted is None or candidate is wanted):
                    selMedia = candidate
                    for index, part in enumerate(candidate.parts):
                        if part.id == partID:
                            selPartIndex = index
                            # Only clear a new server default if the old track still exists, or subtitles were off.
                            retained = {s.streamType for s in part.streams
                                        if s.id and streamIDs.get(s.streamType) == s.id}
                            retained.update(kind for kind, chosen in streamIDs.items() if chosen is None)
                            for stream in part.streams:
                                if stream.streamType in retained:
                                    stream.setSelected(stream.id == streamIDs[stream.streamType])
            if selMedia and selMedia.parts:
                versions.select(self, selMedia, selPartIndex)
            else:
                self.mediaChoice = None

        return self

    def postPlay(self, **params):
        query = '/hubs/metadata/{0}/postplay'.format(self.ratingKey)
        data = self.server.query(query, params=params)
        container = plexobjects.PlexContainer(data, initpath=query, server=self.server, address=query)

        hubs = {}

        for elem in data:
            hub = plexlibrary.Hub(elem, server=self.server, container=container)
            hubs[hub.hubIdentifier] = hub
        return hubs

    def fetchExternalExtras(self):
        query = '{}/extras'.format(self.key)
        data = self.server.query(query)
        container = plexobjects.PlexContainer(data, initpath=query, server=self.server, address=query)
        items = plexobjects.PlexItemList(data, Clip, "Video", server=self.server, container=container)
        self.extras = list(items)

    @property
    def in_progress(self):
        return bool(self.get('viewOffset').asInt())

    @property
    def has_credit_markers(self):
        if hasattr(self, 'markers'):
            return bool(filter(lambda m: m.type == 'credits', self.markers))


@plexobjects.registerLibType
class Movie(PlayableVideo):
    __slots__ = ("collections", "countries", "directors", "genres", "media", "producers", "roles", "reviews",
                 "writers", "studios", "markers", "sessionKey", "user", "player", "session", "transcodeSession")
    TYPE = 'movie'

    def _setData(self, data):
        PlayableVideo._setData(self, data)
        if self.isFullObject():
            self.collections = plexobjects.PlexItemList(data, media.Collection, media.Collection.TYPE,
                                                        server=self.server)
            self.countries = plexobjects.PlexItemList(data, media.Country, media.Country.TYPE, server=self.server)
            self.directors = plexobjects.PlexItemList(data, media.Director, media.Director.TYPE, server=self.server)
            self.genres = plexobjects.PlexItemList(data, media.Genre, media.Genre.TYPE, server=self.server)
            self.ratings = plexobjects.PlexItemList(data, media.Rating, media.Rating.TYPE, server=self.server)
            self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE,
                                                       initpath=self.initpath, server=self.server, media=self)
            self.producers = plexobjects.PlexItemList(data, media.Producer, media.Producer.TYPE, server=self.server)
            self.roles = plexobjects.PlexItemList(data, media.Role, media.Role.TYPE, server=self.server,
                                                  container=self.container)
            self.studios = plexobjects.PlexItemList(data, media.Studio, media.Studio.TYPE, server=self.server,
                                                  container=self.container)
            self.reviews = plexobjects.PlexItemList(data, media.Review, media.Review.TYPE, server=self.server,
                                                    container=self.container)
            self.writers = plexobjects.PlexItemList(data, media.Writer, media.Writer.TYPE, server=self.server)
            #self.related = plexobjects.PlexItemList(data.find('Related'), plexlibrary.Hub, plexlibrary.Hub.TYPE, server=self.server, container=self)
        else:
            if data.find(media.Media.TYPE) is not None:
                self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE, initpath=self.initpath, server=self.server, media=self)

        self.markers = plexobjects.PlexItemList(data, media.Marker, media.Marker.TYPE, server=self.server)

        # data for active sessions
        self.sessionKey = plexobjects.PlexValue(data.attrib.get('sessionKey', ''), self)
        self.user = self._findUser(data)
        self.player = self._findPlayer(data)
        self.session = self._findSession(data)
        self.transcodeSession = self._findTranscodeSession(data)

    def isLibraryItem(self):
        return True

    @property
    def defaultTitle(self):
        title = self.title or ''
        if self.editionTitle:
            title = title + " \u2022 " + self.editionTitle
        return title

    @property
    def maxHeight(self):
        height = 0
        for m in self.media:
            if m.height.asInt() > height:
                height = m.height.asInt()
        return height

    @property
    def videoStreams(self):
        if self._videoStreams is None:
            self._videoStreams = self._findStreams(plexstream.PlexStream.TYPE_VIDEO)
        return self._videoStreams

    @property
    def embeddedAudioStreamCount(self):
        """Number of embedded (Plex-known) audio streams, excluding external."""
        if self._audioStreams is None:
            self._audioStreams = self._findStreams(plexstream.PlexStream.TYPE_AUDIO)
        return len(self._audioStreams)

    @property
    def audioStreams(self):
        if self._audioStreams is None:
            self._audioStreams = self._findStreams(plexstream.PlexStream.TYPE_AUDIO)
        if self._externalAudioStreams:
            return self._audioStreams + self._externalAudioStreams
        return self._audioStreams

    EXTERNAL_AUDIO_EXTENSIONS = frozenset((
        'ac3', 'dts', 'dca', 'eac3', 'aac', 'm4a', 'flac', 'mp3',
        'opus', 'ogg', 'truehd', 'pcm', 'wav', 'wma', 'mka',
    ))

    def setExternalAudioStreams(self, streams):
        """Set external audio streams. Assigns typeIndex continuing from embedded."""
        if not streams:
            self._externalAudioStreams = None
            return

        base_idx = self.embeddedAudioStreamCount
        for i, stream in enumerate(streams):
            stream.typeIndex = base_idx + i
        self._externalAudioStreams = streams
        util.DEBUG_LOG("Set {} external audio stream(s) on video (base typeIndex: {})", len(streams), base_idx)

    def _matchExternalAudio(self, ext_streams):
        """Find the best matching external audio stream.

        Single stream: always match. Multiple: prefer Plex-selected language, then native languages.
        """
        if not ext_streams:
            return None

        if len(ext_streams) == 1:
            return ext_streams[0]

        # prefer Plex-selected audio language first
        sas = self.selectedAudioStream()
        plex_lang = sas.languageCode if sas and sas.languageCode else None
        if plex_lang:
            for s in ext_streams:
                if s.languageCode == plex_lang:
                    return s

        # fall back to native languages
        native_codes = self.settings.getPreference('disable_subtitle_languages', [])
        for s in ext_streams:
            if s.languageCode in native_codes:
                return s

        return None

    def discoverExternalAudioStreams(self):
        """Scan the filesystem for external audio files alongside the video.

        Uses path mapping to find the local file, then looks for audio files with
        the same base name. Can be called at preplay time (no playback required).
        Returns the list of ExternalAudioStream objects, or empty list.
        """
        if self._externalAudioStreams is not None:
            return self._externalAudioStreams

        if not self.mediaChoice or not self.mediaChoice.part:
            return []

        mapped_url = self.mediaChoice.part.getPathMappedUrl()
        if not mapped_url:
            return []

        video_dir = os.path.dirname(mapped_url)
        video_base = os.path.splitext(os.path.basename(mapped_url))[0]

        try:
            from kodi_six import xbmcvfs
            dirs, files = xbmcvfs.listdir(video_dir)
        except:
            return []

        ext_streams = []
        kodi_idx = self.embeddedAudioStreamCount
        for f in sorted(files):
            if not f.startswith(video_base + '.'):
                continue

            # strip the video base name prefix to get e.g. "sv.dts" or just "dts"
            remainder = f[len(video_base) + 1:]
            parts = remainder.rsplit('.', 1)
            if len(parts) < 1:
                continue

            ext = parts[-1].lower()
            if ext not in self.EXTERNAL_AUDIO_EXTENSIONS:
                continue

            # parse language: "sv.dts" → lang="sv", or just "dts" → no lang
            lang_code = ''
            if len(parts) == 2 and parts[0]:
                raw_lang = parts[0].split('.')[-1]  # handle "Movie.stuff.sv.dts"
                if len(raw_lang) <= 3:
                    try:
                        from iso639 import languages
                        if len(raw_lang) == 2:
                            lang_code = languages.get(part1=raw_lang).part2t
                        else:
                            lang_code = languages.get(part2b=raw_lang).part2t
                    except:
                        lang_code = raw_lang

            stream = plexstream.ExternalAudioStream(
                language_code=lang_code,
                codec=ext,
                channels=0,
                kodi_index=kodi_idx,
                filename=f
            )
            ext_streams.append(stream)
            util.DEBUG_LOG('Discovered external audio from filesystem: {} (lang: {}, codec: {})', f, lang_code, ext)
            kodi_idx += 1

        self.setExternalAudioStreams(ext_streams if ext_streams else None)

        # preselect based on user's previous choice (if cached) or auto-match
        if ext_streams and util.INTERFACE.getPreference('use_external_audio', False):
            match = None
            rating_key = str(self.ratingKey) if self.ratingKey else None
            cached = dcm.getCacheData('audio_selection', _audioSelectionCacheId(rating_key)) if rating_key else None

            if cached:
                kind = cached[0]
                if kind == 'external':
                    _, lang, codec = cached
                    for s in ext_streams:
                        if str(s.languageCode or '') == lang and str(s.codec or '') == codec:
                            match = s
                            break
                elif kind == 'embedded':
                    # user previously chose an embedded stream — don't preselect external
                    stream_id = cached[1]
                    for s in self._audioStreams or []:
                        if str(s.id) == stream_id:
                            self.selectStream(s, sync_to_server=False)
                            util.DEBUG_LOG('Restored cached embedded audio selection for {}: id={}', rating_key, stream_id)
                            return ext_streams

            if match is None:
                match = self._matchExternalAudio(ext_streams)

            if match:
                util.DEBUG_LOG('Pre-selecting external audio: {} (cached: {})', match, bool(cached))
                self.selectStream(match, sync_to_server=False)

        return ext_streams

    @property
    def subtitleStreams(self):
        if self._subtitleStreams is None:
            self._subtitleStreams = self._findStreams(plexstream.PlexStream.TYPE_SUBTITLE)
        return self._subtitleStreams

    @property
    def actors(self):
        return self.roles

    @property
    def isWatched(self):
        return self.get('viewCount').asInt() > 0 or self.get('viewOffset').asInt() > 0

    @property
    def isPlayed(self):
        """Played at least once - Plex's own "played" (Mark Played/Unplayed), which a re-watch in progress doesn't
        undo. What the watched tick shows, as the official apps keep it through a re-watch; isFullyWatched also needs
        no resume point, for picking what to play."""
        return self.get('viewCount').asInt() > 0

    @property
    def isFullyWatched(self):
        return self.get('viewCount').asInt() > 0 and not self.get('viewOffset').asInt()

    def getStreamURL(self, **params):
        return self._getStreamURL(**params)


@plexobjects.registerLibType
class Show(CachableItemsMixin, Video, media.RelatedMixin, SectionOnDeckMixin):
    __slots__ = ("_genres", "guids", "onDeck", "locations")
    TYPE = 'show'

    def _setData(self, data):
        Video._setData(self, data)
        if self.isFullObject():
            self._genres = plexobjects.PlexItemList(data, media.Genre, media.Genre.TYPE, server=self.server)
            self.ratings = plexobjects.PlexItemList(data, media.Rating, media.Rating.TYPE, server=self.server)
            self.directors = plexobjects.PlexItemList(data, media.Director, media.Director.TYPE, server=self.server,
                                                  container=self.container)
            self.roles = plexobjects.PlexItemList(data, media.Role, media.Role.TYPE, server=self.server, container=self.container)
            self.guids = plexobjects.PlexItemList(data, media.Guid, media.Guid.TYPE, server=self.server)
            #self.related = plexobjects.PlexItemList(data.find('Related'), plexlibrary.Hub, plexlibrary.Hub.TYPE, server=self.server, container=self)
            self.extras = PlexVideoItemList(data.find('Extras'), initpath=self.initpath, server=self.server, container=self)
            self.onDeck = PlexVideoItemList(data.find('OnDeck'), initpath=self.initpath, server=self.server,
                                            container=self)
            self.locations = plexobjects.PlexItemList(data, media.Location, media.Location.TYPE, server=self.server)

    @property
    def unViewedLeafCount(self):
        return self.leafCount.asInt() - self.viewedLeafCount.asInt()

    @property
    def isWatched(self):
        if self.viewedLeafCount == self.leafCount:
            for v in self.onDeck:
                if v.viewOffset.asInt():
                    return False
            return True
        return False

    @property
    def isPlayed(self):
        """Every episode played at least once - Plex's own "played" (Mark Played/Unplayed), which a re-watch in
        progress doesn't undo. What the watched tick shows, as the official apps keep it through a re-watch; isWatched
        stays for picking what to play or focus."""
        return self.viewedLeafCount.asInt() == self.leafCount.asInt()

    @property
    def isFullyWatched(self):
        return self.isWatched

    def isLibraryItem(self):
        return True

    @property
    def defaultTitle(self):
        return self.title

    def seasons(self):
        path = self.key
        return plexobjects.listItems(self.server, path, Season.TYPE, cachable=self.cachable, cache_ref=self.cacheRef,
                                     not_cachable=self._not_cachable)

    def season(self, title):
        path = self.key
        return plexobjects.findItem(self.server, path, title)

    def episodes(self, watched=None, offset=None, limit=None):
        if getattr(self.server, 'uuid', None) == 'plexdiscover':
            return self._episodesBySeason(watched, offset, limit)
        leavesKey = '/library/metadata/%s/allLeaves' % self.ratingKey
        episodes = plexobjects.listItems(self.server, leavesKey, watched=watched, offset=offset, limit=limit,
                                         cachable=self.cachable, cache_ref=self.cacheRef,
                                         not_cachable=self._not_cachable, excludeAllLeaves=1)
        self._currentShowArt(episodes)
        return episodes

    def _currentShowArt(self, episodes):
        """allLeaves gives every episode the show's poster and background with a stamp frozen years back, where the
        show and each episode asked for alone have the current one. The stamp is what Kodi's image cache keys on, so
        the old picture would stay: replaced with the show's own. An episode's art that is its season's is left
        alone."""
        prefix = '/library/metadata/%s/' % self.ratingKey
        current = {'thumb': self.get('thumb'), 'art': self.get('art')}
        for episode in episodes or ():
            for field, kind in (('grandparentThumb', 'thumb'), ('grandparentArt', 'art'), ('art', 'art')):
                value = u'{0}'.format(episode.get(field) or '')
                now = current[kind]
                if now and value.startswith(prefix + kind + '/') and value != now:
                    episode.set(field, now)

    def _episodesBySeason(self, watched=None, offset=None, limit=None):
        """A Discover show's episodes, season by season: Discover has no allLeaves (a 404), and a show hiding its one
        season (skipChildren) opens as the show, so its episodes couldn't be listed and the show couldn't be opened.
        One request for a show of one season."""
        episodes = []
        for season in self.seasons():
            episodes.extend(season.episodes(watched=watched))
        start = offset or 0
        return episodes[start:start + limit] if limit is not None else episodes[start:]

    def episode(self, title):
        path = '/library/metadata/%s/allLeaves' % self.ratingKey
        return plexobjects.findItem(self.server, path, title)

    def all(self, unwatched=False, *args, **kwargs):
        if unwatched:
            eps = self.episodes(watched=False)
            if eps:
                return eps
        return self.episodes()

    def watched(self):
        return self.episodes(watched=True)

    def unwatched(self):
        return self.episodes(watched=False)

    def genres(self):
        genres = dcm.getCacheData("show_genres", self.ratingKey)
        if genres:
            return [media.Genre(util.AttributeDict(tag="genre", attrib={"tag": g}, virtual=True)) for g in genres]

        if not self.isFullObject():
            self.reload(soft=True)

        dcm.setCacheData("show_genres", self.ratingKey, [g.tag for g in self._genres])
        return self._genres

    def getImmediateChildren(self):
        return self.seasons()

    def clearCache(self, return_urls=False, **kwargs):
        if return_urls:
            return self.clearChildCaches(return_urls=True)
        self.clearChildCaches()


@plexobjects.registerLibType
class Season(CachableItemsMixin, Video):
    TYPE = 'season'

    def _setData(self, data):
        Video._setData(self, data)
        if self.isFullObject():
            self.extras = PlexVideoItemList(data.find('Extras'), initpath=self.initpath, server=self.server, container=self)

    @property
    def defaultTitle(self):
        return T(32303, "Season {}").format(self.index)

    @property
    def unViewedLeafCount(self):
        return self.leafCount.asInt() - self.viewedLeafCount.asInt()

    @property
    def isWatched(self):
        return self.viewedLeafCount == self.leafCount

    @property
    def isPlayed(self):
        """Every episode played at least once - Plex's own "played" (Mark Played/Unplayed), which a re-watch in
        progress doesn't undo. What the watched tick shows, as the official apps keep it through a re-watch; isWatched
        stays for picking what to play or focus."""
        return self.viewedLeafCount.asInt() == self.leafCount.asInt()

    @property
    def isFullyWatched(self):
        return self.isWatched

    def episodes(self, watched=None, offset=None, limit=None):
        path = self.key
        return plexobjects.listItems(self.server, path, watched=watched, offset=offset, limit=limit,
                                     cachable=self.cachable, cache_ref=self.cacheRef, not_cachable=self._not_cachable,
                                     excludeAllLeaves=1)

    def episode(self, title):
        path = self.key
        return plexobjects.findItem(self.server, path, title)

    def all(self, *args, **kwargs):
        return self.episodes()

    def show(self):
        return plexobjects.listItems(self.server, self.parentKey, cachable=self.cachable, cache_ref=self.cacheRef,
                                     not_cachable=self._not_cachable)[0]

    def watched(self):
        return self.episodes(watched=True)

    def unwatched(self):
        return self.episodes(watched=False)

    def getImmediateChildren(self):
        return self.episodes()

    def clearCache(self, return_urls=False, **kwargs):
        if return_urls:
            return self.clearChildCaches(return_urls=True)
        self.clearChildCaches()


@plexobjects.registerLibType
class Episode(PlayableVideo, SectionOnDeckMixin):
    __slots__ = ("_show", "_season")
    TYPE = 'episode'

    def init(self, data):
        self._show = None
        self._season = None

    def _setData(self, data):
        PlayableVideo._setData(self, data)
        # A PVR recording without EPG data has a blank title: it goes by its show's, its season's, or "Episode <n>"
        # (pannal/plex-for-kodi PR #314). A plain attribute, not a property, so item.get('title') reads it too.
        if not self.title.strip():
            fallback = self.grandparentTitle or self.parentTitle or (self.index and T(32304, "Episode {}").format(self.index))
            self.title = plexobjects.PlexValue(fallback or '', self)
        if self.isFullObject():
            self.directors = plexobjects.PlexItemList(data, media.Director, media.Director.TYPE, server=self.server)
            self.ratings = plexobjects.PlexItemList(data, media.Rating, media.Rating.TYPE, server=self.server)
            self._roles = plexobjects.PlexItemList(data, media.Role, media.Role.TYPE, server=self.server)
            self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE, initpath=self.initpath, server=self.server, media=self)
            self.writers = plexobjects.PlexItemList(data, media.Writer, media.Writer.TYPE, server=self.server)
        else:
            if data.find(media.Media.TYPE) is not None:
                self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE, initpath=self.initpath, server=self.server, media=self)

        self.markers = plexobjects.PlexItemList(data, media.Marker, media.Marker.TYPE, server=self.server)

        # data for active sessions
        self.sessionKey = plexobjects.PlexValue(data.attrib.get('sessionKey', ''), self)
        self.user = self._findUser(data)
        self.player = self._findPlayer(data)
        self.session = self._findSession(data)
        self.transcodeSession = self._findTranscodeSession(data)

    @property
    def defaultTitle(self):
        return self.grandparentTitle or self.parentTitle or self.title

    @property
    def defaultThumb(self):
        if self.settings.getPreference("hub_season_thumbnails", True):
            return self.parentThumb or self.grandparentThumb or self.thumb
        return self.grandparentThumb or self.parentThumb or self.thumb

    @property
    def videoStreams(self):
        if self._videoStreams is None:
            self._videoStreams = self._findStreams(plexstream.PlexStream.TYPE_VIDEO)
        return self._videoStreams

    @property
    def audioStreams(self):
        if self._audioStreams is None:
            self._audioStreams = self._findStreams(plexstream.PlexStream.TYPE_AUDIO)
        return self._audioStreams

    @property
    def subtitleStreams(self):
        if self._subtitleStreams is None:
            self._subtitleStreams = self._findStreams(plexstream.PlexStream.TYPE_SUBTITLE)
        return self._subtitleStreams

    @property
    def isWatched(self):
        return self.get('viewCount').asInt() > 0 or self.get('viewOffset').asInt() > 0

    @property
    def isPlayed(self):
        """Played at least once - Plex's own "played" (Mark Played/Unplayed), which a re-watch in progress doesn't
        undo. What the watched tick shows, as the official apps keep it through a re-watch; isFullyWatched also needs
        no resume point, for picking what to play."""
        return self.get('viewCount').asInt() > 0

    @property
    def isFullyWatched(self):
        return self.get('viewCount').asInt() > 0 and not self.get('viewOffset').asInt()

    @property
    def playbackSettings(self):
        return self.show().playbackSettings

    def getStreamURL(self, **params):
        return self._getStreamURL(**params)

    def season(self):
        skipParent = self.get('skipParent').asBool()
        key = self.parentKey if not skipParent else self.grandparentKey
        if not self._season:
            items = plexobjects.listItems(self.server, key, cachable=self.cachable, cache_ref=self.cacheRef,
                                          not_cachable=self._not_cachable)

            if items:
                self._season = items[0]
        return self._season

    def show(self):
        if not self._show:
            self._show = plexobjects.listItems(self.server, self.grandparentKey, cachable=self.cachable,
                                               cache_ref=self.cacheRef, not_cachable=self._not_cachable)[0]
        return self._show

    def isLibraryItem(self):
        return True

    @property
    def genres(self):
        return self.show().genres

    @property
    def roles(self):
        return self._roles or self.show().roles

    def getRelated(self, offset=None, limit=None, _max=36):
        return self.show().getRelated(offset=offset, limit=limit, _max=_max)

    def relatedKey(self, _max=36):
        return self.show().relatedKey(_max=_max)


@plexobjects.registerLibType
class Clip(PlayableVideo):
    TYPE = 'clip'

    def _setData(self, data):
        PlayableVideo._setData(self, data)
        if self.isFullObject():
            self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE, initpath=self.initpath, server=self.server, media=self)
        else:
            if data.find(media.Media.TYPE) is not None:
                self.media = plexobjects.PlexMediaItemList(data, plexmedia.PlexMedia, media.Media.TYPE, initpath=self.initpath, server=self.server, media=self)

    @property
    def isWatched(self):
        return self.get('viewCount').asInt() > 0 or self.get('viewOffset').asInt() > 0

    @property
    def isPlayed(self):
        """Played at least once - Plex's own "played" (Mark Played/Unplayed), which a re-watch in progress doesn't
        undo. What the watched tick shows, as the official apps keep it through a re-watch; isFullyWatched also needs
        no resume point, for picking what to play."""
        return self.get('viewCount').asInt() > 0

    @property
    def isFullyWatched(self):
        return self.get('viewCount').asInt() > 0 and not self.get('viewOffset').asInt()

    def getStreamURL(self, **params):
        return self._getStreamURL(**params)

    @property
    def videoStreams(self):
        if self._videoStreams is None:
            self._videoStreams = self._findStreams(plexstream.PlexStream.TYPE_VIDEO)
        return self._videoStreams

    @property
    def audioStreams(self):
        if self._audioStreams is None:
            self._audioStreams = self._findStreams(plexstream.PlexStream.TYPE_AUDIO)
        return self._audioStreams

    @property
    def subtitleStreams(self):
        if self._subtitleStreams is None:
            self._subtitleStreams = self._findStreams(plexstream.PlexStream.TYPE_SUBTITLE)
        return self._subtitleStreams
