from __future__ import absolute_import

import os
import datetime

from kodi_six import xbmcgui
from plexnet.video import Episode, Movie, Clip

from lib import menu_colors, util
from lib.util import T
from . import kodigui
from . import windowutils
from lib import seamless_branching


def split2len(s, n):
    def _f(s, n):
        while s:
            yield s[:n]
            s = s[n:]
    return list(_f(s, n))


def formatMediaDetails(video, leading_newlines=0, hide_chapter_names=False, split_at=44):
    """
    A video's technical details - its files and parts (name, size, duration), each stream (video, audio, subtitles),
    chapters, markers - or '' when it has none: InfoWindow's, under its summary, and the Modern (2027) theme's media details
    popup's (MediaDetailsDialog). split_at: a file name has no spaces to wrap at, so it's split at that many
    characters of its text box's width (the popup's 590; InfoWindow's 950 takes 74). hide_chapter_names: an episode
    the spoiler settings cover.
    """
    if not isinstance(video, (Episode, Movie, Clip)):
        return ''

    medias = video.media()
    if not medias:
        return ''

    mediaCount = len(medias)
    onlyOneMedia = mediaCount == 1
    partCount = sum(len(m.parts) for m in medias)
    pcInfo = []
    if not onlyOneMedia:
        pcInfo.append("Files: {}".format(mediaCount))
    if partCount > 1:
        pcInfo.append("Parts: {}".format(partCount))
    pcInfoStr = ", ".join(pcInfo)

    addMedia = ["{}Media{}\n".format("\n" * leading_newlines, " ({})".format(pcInfoStr) if pcInfoStr else "")]
    for media_ in medias:
        if not media_.isAccessible():
            addMedia.append("Unavailable: {}\n\n".format(", ".join(os.path.basename(pf.file) for pf in media_.parts)))
            continue

        for part in media_.parts:
            if not part:
                addMedia.append("Unavailable: {}".format(os.path.basename(part.file)))
                continue

            pmFolder = part.getPathMappedUrl(return_only_folder=True)
            addMedia.append("File: ")
            splitFnAt = split_at
            fnLen = len(os.path.basename(part.file))
            appended = False
            for s in split2len(os.path.basename(part.file), splitFnAt):
                if fnLen > splitFnAt and not appended:
                    addMedia.append("{}\n".format(s))
                    appended = True
                    continue
                addMedia.append("{}\n".format(s))
            if pmFolder:
                addMedia.append("Mapped via: {}\n".format(pmFolder))
            addMedia.append("Added: {}\n".format(datetime.datetime.fromtimestamp(
                video.addedAt.asFloat()).strftime("{} {}".format(util.shortDF, util.timeFormat))))
            addMedia.append("Duration: {}, Size: {}\n".format(util.durationToShortText(int(part.duration)),
                                                              util.simpleSize(int(part.size))))

            subs = []
            subsOver = 0
            for stream in part.streams:
                streamtype = stream.streamType.asInt()
                # video
                if streamtype == 1:
                    dovi = ""
                    if stream.DOVIPresent:
                        dovi = "Level: {}, Profile: {}, Version: {}, " \
                               "BL: {}{}, EL: {}, RPU: {}".format(stream.DOVILevel,
                                                                  stream.DOVIProfile,
                                                                  stream.DOVIVersion,
                                                                  stream.DOVIBLPresent,
                                                                  stream.DOVIBLPresent and
                                                                  " (compat ID: {})".format(stream.DOVIBLCompatID)
                                                                  or "",
                                                                  stream.DOVIELPresent,
                                                                  stream.DOVIRPUPresent)
                    addMedia.append("Video: {}x{}, {} {}/{}bit/{}/{}@{} kBit, {} fps{}\n".format(
                        stream.width, stream.height, stream.videoCodecRendering, stream.codec.upper(),
                        stream.bitDepth, stream.chromaSubsampling, stream.colorPrimaries, stream.bitrate,
                        stream.frameRate, dovi and "\nDoVi: {}\n".format(dovi) or ""))
                # audio
                elif streamtype == 2:
                    imdb_id = seamless_branching.sbm.get_imdb_id(video)
                    is_sb = (seamless_branching.sbm.is_seamless_branching_movie(imdb_id, stream, force_detection=True)
                             and " (SB!)" or "")
                    addMedia.append("Audio: {}{}, {}/{}ch@{} kBit, {} Hz{}\n".format(
                        stream.language,
                        " (default)" if stream.default else "",
                        stream.codec.upper(),
                        stream.channels, stream.bitrate,
                        stream.samplingRate,
                        is_sb))
                # subtitle
                elif streamtype == 3:
                    if len(subs) > 4:
                        subsOver += 1
                        continue
                    subs.append("{} ({})".format(stream.language, stream.codec.upper()))

            if subs:
                addMedia.append("Subtitles: {}{}\n".format(", ".join(subs),
                                                           subsOver and " (+{})".format(subsOver) or ''))
        if not onlyOneMedia:
            addMedia.append("--------------\n")

    chapters = []
    chOver = 0
    for index, chapter in enumerate(video.chapters):
        if len(chapters) > 4:
            chOver += 1
            continue
        chapters.append(not hide_chapter_names and chapter.tag or "Chapter #{}".format(str(index+1)))

    if chapters:
        addMedia.append("Chapters: {}{}\n".format(", ".join(chapters), chOver and " (+{})".format(chOver) or ''))

    if video.markers:
        addMedia.append("Markers: {}".format(", ".join(name for off, name in sorted(
            (int(marker.startTimeOffset), marker.type) for marker in video.markers))))

    return "".join(addMedia)


class InfoWindow(kodigui.ControlledWindow, windowutils.UtilMixin):
    xmlFile = 'script-plex-info.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    PLAYER_STATUS_BUTTON_ID = 204

    THUMB_DIM_POSTER = util.scaleResolution(519, 469)
    THUMB_DIM_SQUARE = util.scaleResolution(519, 519)

    def __init__(self, *args, **kwargs):
        kodigui.ControlledWindow.__init__(self, *args, **kwargs)
        self.title = kwargs.get('title')
        self.subTitle = kwargs.get('sub_title')
        self.thumb = kwargs.get('thumb')
        self.thumb_opts = kwargs.get('thumb_opts', {})
        self.thumbFallback = kwargs.get('thumb_fallback')
        self.info = kwargs.get('info')
        self.background = kwargs.get('background')
        self.isSquare = kwargs.get('is_square')
        self.is16x9 = kwargs.get('is_16x9')
        self.isPoster = not (self.isSquare or self.is16x9)
        self.thumbDim = self.isSquare and self.THUMB_DIM_SQUARE or self.THUMB_DIM_POSTER
        self.video = kwargs.get('video')

    def getVideoInfo(self):
        """
        Append media/part/stream info to summary
        """
        details = formatMediaDetails(self.video, leading_newlines=4, split_at=74)
        return "".join([self.info, details]) if details else self.info
    def onFirstInit(self):
        if kodigui.themeShipsTemplates():
            menu_colors.apply_palette(self, neutral=False)
        self.setProperty('is.poster', self.isPoster and '1' or '')
        self.setProperty('is.square', self.isSquare and '1' or '')
        self.setProperty('is.16x9', self.is16x9 and '1' or '')
        self.setProperty('title.main', self.title)
        self.setProperty('title.sub', self.subTitle)
        self.setProperty('thumb.fallback', self.thumbFallback)
        self.setProperty('thumb', self.thumb.asTranscodedImageURL(*self.thumbDim, **self.thumb_opts))
        self.setProperty('info', self.getVideoInfo())
        self.setProperty('background', self.background)

    def onClick(self, controlID):
        if controlID == self.PLAYER_STATUS_BUTTON_ID:
            self.showAudioPlayer()


class MediaDetailsDialog(kodigui.BaseDialog):
    """The Modern (2027) theme's media details popup (Info, on pre-play and the episodes screen): formatMediaDetails() in a
    scrolling box, where PM4K's own theme opens the full-screen InfoWindow."""
    xmlFile = 'script-plex-media_details_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        self.video = kwargs.get('video')
        self.hideChapterNames = kwargs.get('hide_chapter_names', False)

    def onAction(self, action):
        if action == xbmcgui.ACTION_SELECT_ITEM:
            self.doClose()
            return
        kodigui.BaseDialog.onAction(self, action)

    def onFirstInit(self):
        menu_colors.apply_palette(self, neutral=False)
        self.setProperty('heading', T(35059, 'File info'))
        self.setProperty('info', formatMediaDetails(self.video, hide_chapter_names=self.hideChapterNames))
        self.setProperty('initialized', '1')
        # the text box isn't in Kodi's focus chain, its scrollbar (101) is: focused, so a long one scrolls
        self.setFocusId(101)


def showMediaDetails(video, hide_chapter_names=False):
    w = MediaDetailsDialog.open(video=video, hide_chapter_names=hide_chapter_names)
    ref = util.windowRef(w)
    del w
    util.collectIfAlive(ref)


class SummaryDialog(kodigui.BaseDialog):
    """The Modern (2027) theme's summary popup: a title (and, for an episode, its own name under it) over the whole summary,
    opened from the summary box's button (windowutils.UtilMixin.showFullSummary())."""
    xmlFile = 'script-plex-artist_info_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        self.title = kwargs.get('title')
        self.subtitle = kwargs.get('subtitle')
        self.info = kwargs.get('info')

    def onAction(self, action):
        if action == xbmcgui.ACTION_SELECT_ITEM:
            self.doClose()
            return
        kodigui.BaseDialog.onAction(self, action)

    def onFirstInit(self):
        menu_colors.apply_palette(self, neutral=False)
        self.setProperty('title', self.title or '')
        self.setProperty('subtitle', self.subtitle or '')
        self.setProperty('info', util.widenParagraphBreaks(self.info) if self.info else '')
        self.setProperty('initialized', '1')
        # the summary's scrollbar takes focus so a long one scrolls: under a one- or two-line heading (101 with a
        # subtitle, 102 without), shown by the subtitle property just set - focus is refused until it shows
        scrollbar = 101 if self.subtitle else 102
        kodigui.waitForVisibility(scrollbar, amount=1)
        self.setFocusId(scrollbar)


def showSummary(title, info, subtitle=None):
    w = SummaryDialog.open(title=title, subtitle=subtitle, info=info)
    ref = util.windowRef(w)
    del w
    util.collectIfAlive(ref)
