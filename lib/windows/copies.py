# coding=utf-8
"""
Copies of one title in two libraries of the server: what makes two items the same title, and which
copy opens. The uno theme's Search (search.dedupeResults()) shows one card per title. Ported from
Plex Uno's copies.py, which also spans servers; here serverOrder is the one selected server.
"""
from __future__ import absolute_import


def sameTitleKey(item):
    """What makes two items copies of one title: the agent's guid, less any language suffix
    (?lang=en - an older agent's, so the same film in libraries of two languages matches). None -
    a title of its own - for one with no guid or a server-only one: local:// and a library with no
    agent's (tv.plex.agents.none://98691, checked live) are just the item's number on its server,
    and the same number on another server is another video. An edition is a title of its own (the user,
    2026-10-23): Plex gives it its film's guid - Deadpool 2's Super Duper Cut shares the plain film's, checked
    live - so its editionTitle goes in the key, and Search shows the two apart."""
    guid = u'{0}'.format(item.get('guid') or '')
    if not guid or guid.startswith('local://') or '.agents.none://' in guid:
        return None
    key = guid.split('?', 1)[0]
    edition = u'{0}'.format(item.get('editionTitle') or '')
    return u'{0}#edition={1}'.format(key, edition) if edition else key


def _versions(item):
    """An item's versions (its Media), [] for one with none (a show, a person)."""
    try:
        return list(item.media or [])
    except Exception:
        return []


def _int(value):
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _quality(item):
    """A copy's best version's (width, bitrate), for pickCopy(); (0, 0) if it has none. The best,
    not the first: Plex's order is its own, and a copy with a 4K version second was judged by its
    1080p (the user, 2026-10-07). Read with _int(): a video's versions (plexmedia.PlexMedia)
    answer get() with plain strings."""
    return max([(_int(media.get('width')), _int(media.get('bitrate'))) for media in _versions(item)] or [(0, 0)])


def pickCopy(copies, serverOrder, positions=None):
    """Which copy of a title opens (the user, 2026-10-06): one part-watched - of several, the one
    watched last (as Continue Watching keeps, home.mergeContinueWatching()); then the one in the
    library highest in the sidebar - pinned beats unpinned whatever the quality: a library pinned,
    and pinned high, is the one watched from (positions: {(server uuid, library key): place},
    sidebar_model.entryPositions()); then the best quality; then the one on the server first in the
    sidebar (serverOrder: uuid -> place); then the first. The others are on Open from."""
    positions = positions or {}
    # past every pinned library: a place is the entry's index in the whole sidebar, Watchlist and
    # Playlists included, so it can be higher than the number of libraries
    unpinned = max(positions.values()) + 1 if positions else 0

    def rank(indexed):
        i, item = indexed
        partWatched = bool(item.get('viewOffset').asInt())
        viewed = item.get('lastViewedAt').asInt() if partWatched else 0
        width, bitrate = _quality(item)
        uuid = getattr(getattr(item, 'server', None), 'uuid', None)
        place = positions.get((uuid, u'{0}'.format(item.get('librarySectionID') or '')), unpinned)
        return (not partWatched, -viewed, place, -width, -bitrate,
                serverOrder.get(uuid, len(serverOrder)), i)
    return min(enumerate(copies), key=rank)[1]
