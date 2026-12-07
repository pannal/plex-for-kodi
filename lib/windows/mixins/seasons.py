# coding=utf-8
import math

from lib import util
from lib.util import T
from lib.windows import kodigui


class SeasonsMixin(object):
    SEASONS_CONTROL_ATTR = "subItemListControl"

    THUMB_DIMS = {
        'show': {
            'main.thumb': util.scaleResolution(347, 518),
            'item.thumb': util.scaleResolution(174, 260)
        },
        'episode': {
            'main.thumb': util.scaleResolution(347, 518),
            'item.thumb': util.scaleResolution(198, 295)
        },
        'artist': {
            'main.thumb': util.scaleResolution(519, 519),
            'item.thumb': util.scaleResolution(215, 215)
        }
    }

    def _createListItem(self, mediaItem, obj):
        mli = kodigui.ManagedListItem(
            obj.title or '',
            thumbnailImage=obj.defaultThumb.asTranscodedImageURL(*self.THUMB_DIMS[mediaItem.type]['item.thumb']),
            data_source=obj
        )
        # the Modern (2027) theme's line under a season's poster
        count = obj.leafCount.asInt()
        words = T(35057, '{} episode') if count == 1 else T(35056, '{} episodes')
        mli.setProperty('episode.count', words.format(count))
        return mli

    def getSeasonProgress(self, show, season):
        """
        calculates the season progress based on how many episodes are watched and, optionally, if there's an episode
        in progress, take that into account as well
        """
        viewed = season.viewedLeafCount.asInt()
        has_ondeck_progress = False
        for v in show.onDeck:
            if v.parentRatingKey == season.ratingKey and v.viewOffset.asInt():
                has_ondeck_progress = True
                break
        if has_ondeck_progress and viewed == season.leafCount.asInt():
            viewed -= 1
        watchedPerc = viewed / season.leafCount.asInt() * 100
        for v in show.onDeck:
            if v.parentRatingKey == season.ratingKey and v.viewOffset:
                vPerc = int((v.viewOffset.asInt() / v.duration.asFloat()) * 100)
                watchedPerc += vPerc / season.leafCount.asFloat()
        return watchedPerc > 0 and math.ceil(watchedPerc) or 0

    def fillSeasons(self, show, update=False, seasonsFilter=None, selectSeason=None, do_focus=True, seasons=None):
        try:
            if seasons is None:
                seasons = show.seasons()
        except:
            raise util.NoDataException

        if not seasons or (seasonsFilter and not seasonsFilter(seasons)):
            return False

        items = []
        idx = 0
        focus = None
        for season in seasons:
            if selectSeason and season == selectSeason:
                continue

            mli = self._createListItem(show, season)
            if mli:
                mli.setProperty('index', str(idx))
                mli.setProperty('thumb.fallback', 'script.plex/thumb_fallbacks/show.png')
                seasonWatched = season.isWatched
                has_ondeck_progress = False
                for v in show.onDeck:
                    if v.parentRatingKey == season.ratingKey and v.viewOffset.asInt():
                        has_ondeck_progress = True
                        break
                if has_ondeck_progress and season.viewedLeafCount == season.leafCount:
                    seasonWatched = False
                # The tick and count follow Plex's "played" (season.isPlayed - every episode played), not
                # seasonWatched: a re-watch in progress keeps the tick, as the official apps do - only Mark
                # Unplayed takes it away. seasonWatched's on-deck override above only decides which season the
                # row focuses on; it used to drop the tick for the on-deck re-watch's season and show a "0" count.
                played = season.isPlayed
                showCount = not played and season.unViewedLeafCount > 0
                mli.setProperty('unwatched.count', showCount and str(season.unViewedLeafCount) or '')
                mli.setBoolProperty('unwatched.count.large', showCount and season.unViewedLeafCount > 999)
                mli.setBoolProperty('watched', played)
                if not seasonWatched and focus is None and season.index.asInt() > 0:
                    focus = idx
                    mli.setProperty('progress', util.getProgressImage(None, self.getSeasonProgress(show, season)))
                items.append(mli)
                idx += 1

        subItemListControl = getattr(self, self.SEASONS_CONTROL_ATTR)
        if update:
            subItemListControl.replaceItems(items)
        else:
            subItemListControl.reset()
            subItemListControl.addItems(items)

        if focus is not None and do_focus:
            subItemListControl.setSelectedItemByPos(focus)

        return True
