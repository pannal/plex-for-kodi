# -*- coding: utf-8 -*-
"""
The Modern (2027) theme's item menu (Plex Uno's): the menu key on a grid tile - the library grid's (LibraryWindow.itemOptions())
and the Collection and folder screens' (collection.BoundedGridWindow.itemMenu()) - in the option picker, headed by the
item:
- a film, show, season or episode: Mark Played/Unplayed - or Remove from watchlist on the Watchlist's grid - and Go To
  Show for a season or episode;
- a collection, artist, album or playlist: Play and Shuffle, and Go to Artist for an album;
- a track: Go to Album, Go to Artist.
Anything else (a photo, a folder, an empty collection) has none, and the key does nothing there. The screens run Mark
Played/Unplayed and Remove from watchlist themselves, as each redraws its own tiles; run() the rest.
"""
from __future__ import absolute_import

from plexnet import playqueue

from lib import util
from lib.util import T
from . import opener
from .dialog import showOptionsDialog

VIDEO_TYPES = ('episode', 'season', 'movie', 'show')
# played as a whole, a server play queue of it: Play/Shuffle
PLAYABLE_TYPES = ('collection', 'artist', 'album', 'playlist')


def collectionPlayable(collection):
    """Something in it, of a type a play queue can be made from (playqueue.PlayQueueFactory - video or audio)."""
    return (collection.get('childCount').asInt() > 0 and
            bool(playqueue.PlayQueueFactory().getContentType(collection)))


def playable(item):
    """An artist or album always: a library's have tracks, and the grid's album listing carries no leafCount."""
    if item.TYPE == 'collection':
        return collectionPlayable(item)
    if item.TYPE == 'playlist':
        return item.get('leafCount').asInt() > 0
    return item.TYPE in ('artist', 'album')


def playItem(window, item, shuffle=False):
    """The whole of item as a server play queue, in its own order or shuffled, the way Plex's own clients play one."""
    pq = playqueue.createPlayQueueForItem(item, options={'shuffle': shuffle})
    if not pq:
        util.DEBUG_LOG('itemmenu: no play queue for {}', item)
        return
    window.processCommand(opener.open(pq))


def options(mli, watchlist=False):
    """The menu's rows for mli's item, (key, label); none for an item it has nothing for."""
    ds = mli.dataSource
    if ds.TYPE in VIDEO_TYPES:
        if watchlist:
            # we don't want mark watched for watchlist items
            return [('remove_from_watchlist', T(34011, "Remove from watchlist"))]
        rows = []
        if not mli.getProperty('watched'):
            rows.append(('mark_watched', T(32319, "Mark Played")))
        if (ds.isFullyWatched or ds.isWatched or
                (ds.TYPE in ("show", "season") and 0 < ds.unViewedLeafCount < ds.leafCount)):
            rows.append(('mark_unwatched', T(32318, "Mark Unplayed")))
        if ds.TYPE in ('episode', 'season'):
            rows.append(('to_show', T(32323, "Go To Show")))
        return rows

    rows = []
    if ds.TYPE in PLAYABLE_TYPES and playable(ds):
        rows += [('play', T(33020, 'Play')), ('shuffle', T(32935, 'Shuffle'))]
    if ds.TYPE == 'track':
        rows.append(('to_album', T(32300, 'Go to Album')))
    if ds.TYPE in ('album', 'track'):
        rows.append(('to_artist', T(32301, 'Go to Artist')))
    return rows


def seasonEpisode(item):
    """"S1 \u2022 E2", as the rows show it."""
    if not item.get('index'):
        return ''
    return u'{0} \u2022 {1}'.format(T(32310, 'S').format(item.get('parentIndex')),
                                    T(32311, 'E').format(item.get('index')))


def heading(item):
    """The menu's heading: "Title (Year)" for a film or show, "Show (Season 2)" for a season, "Show (S1 \u2022 E2)"
    for an episode."""
    if item.TYPE == 'episode':
        title, extra = item.get('grandparentTitle') or item.defaultTitle, seasonEpisode(item)
    elif item.TYPE == 'season':
        title, extra = item.get('parentTitle'), item.defaultTitle
    else:
        title, extra = item.defaultTitle, item.get('year')
    title, extra = u'{0}'.format(title or ''), u'{0}'.format(extra or '')
    return u'{0} ({1})'.format(title, extra) if title and extra else title or extra


def choose(mli, rows, window):
    """The picker for rows, headed by mli's item: the key chosen, or None."""
    return showOptionsDialog(heading(mli.dataSource), rows, non_playback=True, menu=True,
                             dialog_props=getattr(window, 'carriedProps', None))


# the rating key each "Go to" opens, from the item the menu's for
_GO_TO_KEYS = {
    'to_show': lambda ds: ds.get('grandparentRatingKey') if ds.TYPE == 'episode' else ds.get('parentRatingKey'),
    'to_album': lambda ds: ds.get('parentRatingKey'),
    'to_artist': lambda ds: ds.get('grandparentRatingKey') if ds.TYPE == 'track' else ds.get('parentRatingKey'),
}


def run(window, mli, choice, **open_kwargs):
    """Play/Shuffle and the Go to rows, from window; True if choice was one of them. open_kwargs go to what a Go to
    opens."""
    ds = mli.dataSource
    if choice in ('play', 'shuffle'):
        playItem(window, ds, shuffle=choice == 'shuffle')
        return True
    if choice in _GO_TO_KEYS:
        key = _GO_TO_KEYS[choice](ds)
        if key:
            window.processCommand(opener.open(u'{0}'.format(key), server=ds.getServer(), **open_kwargs))
        return True
    return False
