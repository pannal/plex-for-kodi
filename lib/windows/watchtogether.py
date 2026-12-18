# coding=utf-8
"""
Watch together: Plex's Watch Together rooms (lib/plex_watch_together.py), Silo's watch party (lib/watch_together.py),
Jellyfin's SyncPlay groups (lib/syncplay.py). Home's user menu opens the room; an item's screen (pre-play, an episode)
puts the item on in it (on Plex, hosts a room on it). Each is imported only when used.
"""
from __future__ import absolute_import

from lib import providers, room_player


def offered():
    """Whether Home offers Watch together: on Silo and Jellyfin, and on Plex with a plex.tv account (its rooms are
    there)."""
    provider = providers.activeId()
    if provider == providers.PLEX:
        from plexnet import plexapp

        return bool(plexapp.ACCOUNT.isSignedIn and not plexapp.ACCOUNT.isOffline)
    return provider in (providers.SILO, providers.JELLYFIN)


def offers(video):
    """Whether an item's screen offers Watch together for video: a film or episode, where Home offers it."""
    return offered() and video.type in ('movie', 'episode')


def openRoom(server, window):
    """Home's Watch together: Plex's rooms (the one this Kodi is in, or one to join), Jellyfin's SyncPlay groups, or
    Silo's watch party (join one by its code, or the one this profile is in). window is the screen the player opens
    over."""
    if providers.activeId() == providers.PLEX:
        from lib import plex_watch_together, watch_together
        plex_watch_together.openRoom(room_player.player_for(window))
        return

    if providers.activeId() == providers.JELLYFIN:
        from lib import syncplay
        syncplay.open_syncplay(server, room_player.player_for(window))
        return

    from lib import watch_together
    party = watch_together.current(server)
    if party is None:
        watch_together.joinParty(server, room_player.player_for(window))
    else:
        watch_together.runParty(party, room_player.player_for(window))


def start(video, window):
    """An item's Watch together: a Watch Together room on it, with the people the host invites (Plex), a SyncPlay group
    plays video (Jellyfin), or the party this profile hosts has it up next, with the file the server chose for it, or
    None for Silo to pick (Silo)."""
    if providers.activeId() == providers.PLEX:
        from lib import plex_watch_together, watch_together
        plex_watch_together.hostItem(video, room_player.player_for(window))
        return

    if providers.activeId() == providers.JELLYFIN:
        from lib import syncplay
        syncplay.start_with_item(video, room_player.player_for(window))
        return

    from lib import watch_together
    watch_together.pickItem(video, video.getServer().fileId(video), room_player.player_for(window))


def leave():
    """Home closing for another session: the room in progress ends for this Kodi, and a room it hosts for everyone (a
    Plex room only loses this Kodi's connection: it stays this account's)."""
    provider = providers.activeId()
    if provider == providers.PLEX:
        from lib import plex_watch_together
        plex_watch_together.leaveCurrent()
    elif provider == providers.JELLYFIN:
        from lib import syncplay
        syncplay.leaveCurrent()
    elif provider == providers.SILO:
        from lib import watch_together
        watch_together.leaveCurrent()
