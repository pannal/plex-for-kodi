# coding=utf-8
"""
Watch together on a Silo or Jellyfin server: Silo's watch party (lib/watch_together.py), Jellyfin's SyncPlay groups
(lib/syncplay.py). Home's user menu opens the room; an item's screen (pre-play, an episode) puts the item on in it.
Both are imported only when used, so a Plex start never loads them.
"""
from __future__ import absolute_import

from lib import providers


def offered():
    """Whether the server type has Watch together (Plex has none)."""
    return providers.activeId() in (providers.SILO, providers.JELLYFIN)


def offers(video):
    """Whether an item's screen offers Watch together for video: a film or episode, on a server type that has it."""
    return offered() and video.type in ('movie', 'episode')


def openRoom(server, window):
    """Home's Watch together: Jellyfin's SyncPlay groups, or Silo's watch party (join one by its code, or the one this
    profile is in). window is the screen the player opens over."""
    if providers.activeId() == providers.JELLYFIN:
        from lib import syncplay
        syncplay.open_syncplay(server, syncplay.player_for(window))
        return

    from lib import watch_together
    party = watch_together.current(server)
    if party is None:
        watch_together.joinParty(server, watch_together.playerFor(window))
    else:
        watch_together.runParty(party, watch_together.playerFor(window))


def start(video, window):
    """An item's Watch together: a SyncPlay group plays video (Jellyfin), or the party this profile hosts has it up
    next, with the file the server chose for it, or None for Silo to pick (Silo)."""
    if providers.activeId() == providers.JELLYFIN:
        from lib import syncplay
        syncplay.start_with_item(video, syncplay.player_for(window))
        return

    from lib import watch_together
    watch_together.pickItem(video, video.getServer().fileId(video), watch_together.playerFor(window))


def leave():
    """Home closing for another session: the room in progress ends for this Kodi, and a room it hosts for everyone."""
    provider = providers.activeId()
    if provider == providers.JELLYFIN:
        from lib import syncplay
        syncplay.leaveCurrent()
    elif provider == providers.SILO:
        from lib import watch_together
        watch_together.leaveCurrent()
