from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import util
from . import kodigui


class PinLoginWindow(kodigui.BaseWindow):
    """Connect to Server: the Jellyfin server's address (Host), then Connect, or Cancel. connector(host) answers Connect
    with (StoredServer, '') or (None, why): the screen stays open with the reason until a server answers."""

    xmlFile = 'script-plex-jellyfin_signin.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    HOST_ID = 201
    CONNECT_ID = 203
    CANCEL_ID = 204
    CHANGE_TYPE_ID = 205  # Change server type, shown at start-up only (window property change.type)

    host = ''
    stored = None
    connector = None
    changeType = False

    def setHost(self, host, error=''):
        """The Host to show (an address to connect to, or none yet) and why the last one failed, if it did."""
        self.host = host or ''
        self.setProperty('host', self.host)
        self.setProperty('error', error or '')
        for name, label in (
            ('title', util.T(35357, 'Connect to Server')),
            ('host', util.T(35358, 'Host')),
            ('hint', util.T(35359, '192.168.1.100:8096 or https://myserver.com')),
            ('connect', util.T(35360, 'Connect')),
            ('cancel', util.T(32337, 'Cancel')),
            ('changetype', util.T(35422, 'Back to media center selection')),
        ):
            self.setProperty('label.' + name, label)

    def setFound(self, found):
        """A Jellyfin server found on the network fills in the Host, unless one is there already."""
        if found is None or self.host:
            return
        self.setHost(found.url)
        self.setProperty('found', util.T(35361, 'Found {name} on your network').format(name=found.name))
        try:
            self.setFocusId(self.CONNECT_ID)  # one press connects
        except RuntimeError:
            pass  # not on screen yet: the Host keeps the focus

    def onClick(self, controlID):
        if controlID == self.HOST_ID:
            host = xbmcgui.Dialog().input(util.T(35358, 'Host'), self.host)
            if host:
                self.host = host.strip()
                self.setProperty('host', self.host)
                self.setProperty('error', '')
                self.setProperty('found', '')
        elif controlID == self.CONNECT_ID:
            self.setProperty('error', '')
            with self.propertyContext('busy'):
                stored, error = self.connector(self.host)
            if stored is None:
                self.setProperty('error', error)
            else:
                self.stored = stored
                self.doClose()
        elif controlID == self.CHANGE_TYPE_ID:
            self.changeType = True
            self.doClose()
        elif controlID == self.CANCEL_ID:
            self.doClose()