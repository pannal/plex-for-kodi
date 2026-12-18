"""
Kodi's player as a watch-together room sees it - Silo's watch party (lib/watch_together.py), Jellyfin's SyncPlay
(lib/syncplay.py): what plays (PM4K's player's item, on the room's server), its position and pause, and the room's
seeks and pauses. Each room's own subclass hands Kodi's player events (onAVStarted, onPlayBackPaused, ...) to it.
"""

from kodi_six import xbmc

from lib import util


class RoomPlayer(xbmc.Player):
    def __init__(self, server, header):
        """server: the room's server; header: the room's name on its notices."""
        super().__init__()
        self.server, self.header = server, header

    def playingKey(self):
        """The rating key of the video playing, when it's from the room's server."""
        from lib import player

        video = player.PLAYER.video if self.isPlayingVideo() else None
        if video is None or getattr(video, 'server', None) is not self.server:
            return None
        return str(video.ratingKey)

    def position(self):
        try:
            return self.getTime()
        except RuntimeError:
            return 0.0

    def isPaused(self):
        return bool(xbmc.getCondVisibility('Player.Paused'))

    def seek(self, seconds):
        self.seekTime(max(0.0, seconds))

    def setPaused(self, paused):
        if self.isPaused() != paused:
            self.pause()

    def notify(self, text):
        util.showNotification(text, header=self.header)


def player_for(window):
    """play(video, seconds) for a room: the item from seconds in, in the player window over window, blocking while it
    plays."""

    def play(video, seconds):
        from lib.windows import videoplayer

        video.set('viewOffset', int(seconds * 1000))
        window.processCommand(videoplayer.play(video=video, resume=seconds >= 1, context=window))

    return play
