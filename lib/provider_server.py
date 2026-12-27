"""
What a Silo and a Jellyfin server share as PM4K's screens and player see them: ProviderServer, the defaults and answers
every non-Plex server gives the same way (silonet.server.SiloServer and jellynet.server.JellyfinServer build on it),
and ProviderServerManager, what plexapp.SERVERMANAGER is for Plex, for the one server a Silo or Jellyfin session has.
"""

from plexnet.signalsmixin import SignalsMixin


class ProviderConnection:
    """A server's one connection, its base URL: what plexnet reads of PlexServer.activeConnection."""

    def __init__(self, address):
        self.address = address


class ProviderServer(SignalsMixin):
    gone = False
    owned = True
    allowsMediaDeletion = False  # no deleting through these servers (pre-play's More menu reads it)
    pendingReachabilityRequests = 0  # Plex's connection tests; these servers have one address
    # What Plex Uno's media decision engine asks a server (plexnet mediadecisionengine.py). The server decides each
    # attempt itself (silonet.playback, jellynet.playback), so these only let the engine pick a version and its tracks.
    supportsVideoTranscoding = True
    supportsVideoRemuxOnly = False
    supportsAudioTranscoding = True
    # the player's playback info panel (seekdialog.py) reads this and anyLANConnection; the playing item's session
    # comes from findVideoSession(), as these servers list no Plex sessions
    sessions = ()
    # theme music (lib/windows/mixins/thememusic.py) downloads a theme first unless the server is local
    isLocal = False

    # What PM4K's screens and player ask of a server that these servers answer the same way every time
    DEFER_HUBS = False  # home rows load with the screen
    anyPDHostNotResolvable = False  # plex.direct host mapping: Plex only
    currentHubs = None  # Home keeps the rows it showed for a server here
    prefs = {}  # Plex server preferences (played threshold and such): these servers have none to read
    supportsPhotoTranscoding = False
    synced = False
    icon = iconmod = iconmod2 = ''  # the server list's Plex device icons

    def __init__(self, stored, client, baseUrl):
        SignalsMixin.__init__(self)  # the seek dialog's timeline and stream-terminated callbacks
        self.stored = stored
        self.client = client
        self.uuid = stored.serverId
        self.name = stored.name or stored.baseUrl
        self.activeConnection = ProviderConnection(baseUrl)
        self.session = client.session  # plexnet passes its methods to query() (method=server.session.put)

    @property
    def isSecure(self):
        return self.activeConnection.address.startswith('https://')

    def hasHubs(self):
        return True

    def isSecondary(self):
        return False

    def getToken(self):
        return ''  # the requests carry the client's own authorization (SiloClient's bearer token, JellyfinClient's)

    def isRequestToServer(self, url):
        """Whether url points at this server (plexnet asks this of a server before treating a URL as its own)."""
        return bool(url) and url.startswith(self.activeConnection.address)

    def isReachable(self, onlySupported=True):
        return True

    def updateReachability(self, force=True, allowFallback=False):
        pass  # no connection to test: a request that fails says so itself

    def playlists(self):
        return []  # Silo has no playlists, and Jellyfin's aren't mapped

    @property
    def library(self):
        """The library (its sections), as PlexServer.library: a property PM4K's Home reads."""
        from plexnet import plexlibrary

        return plexlibrary.Library(self.query('/library/'), server=self)


def videoPart(video):
    """The part (file) the video plays: its chosen version's, else its first."""
    from plexnet.plexobjects import PlexValue

    choice = getattr(video, 'mediaChoice', None)
    if choice is not None and getattr(choice, 'part', None) is not None:
        return choice.part
    media = getattr(video, 'media', None)
    if isinstance(media, PlexValue):
        return None  # an item not loaded with its files (a card): plexnet's stand-in for an attribute it lacks
    media = media() if callable(media) else media
    if media and media[0].parts:
        return media[0].parts[0]
    return None


class ProviderServerManager(SignalsMixin):
    """
    What plexapp.SERVERMANAGER is for Plex, for the one server of a Silo or Jellyfin session. These servers have no
    plex.tv discovery, reachability polling or Discover service, so those calls the screens still make do nothing.
    """

    def __init__(self, servers, watchlist=False):
        """watchlist: the server keeps the Watchlist itself (Silo, decision D18); Jellyfin has none."""
        SignalsMixin.__init__(self)
        self.servers = list(servers)
        self.selectedServer = self.servers[0] if self.servers else None
        self.watchlist = watchlist

    @property
    def serversByUuid(self):
        return {s.uuid: s for s in self.servers}

    @property
    def connectedServers(self):
        return list(self.servers)

    def getServers(self):
        return list(self.servers)

    def getServer(self, uuid):
        return self.serversByUuid.get(uuid)

    def getDiscoverServer(self):
        return None  # plex.tv's Discover; these servers have none

    def getWatchlistServer(self):
        """The server whose watchlist the Watchlist screen and buttons use (decision D18): the selected one, when it
        keeps one."""
        return self.selectedServer if self.watchlist else None

    def periodicReachabilityCheck(self, *args, **kwargs):
        pass
