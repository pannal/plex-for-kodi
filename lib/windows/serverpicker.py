# coding=utf-8
"""
The server picker: a tile per server type (lib/providers.py ORDER: Silo, Plex, Jellyfin), the focused one sharp in a
rounded card with its two prompts, the others blurred and dimmed beside it; the logos never move. One list control
with one layout per state (script-plex-server_picker.xml). First start opens it before any server type starts
(providers.start()); Home's user menu opens it as Change server type. Imported only when shown.
"""
from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import providers
from lib import util
from lib.util import T
from . import kodigui

MEDIA = 'script.plex/server_picker/'
ACCENTS = {  # the focused card's glow
    providers.SILO: 'FF2F6BFF',
    providers.PLEX: 'FFE5A00D',
    providers.JELLYFIN: 'FFAA5CC3',
}


class ServerPickerWindow(kodigui.BaseWindow):
    xmlFile = 'script-plex-server_picker.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    LIST_ID = 100

    def __init__(self, *args, **kwargs):
        kodigui.BaseWindow.__init__(self, *args, **kwargs)
        self.focused = kwargs.get('focused') or providers.DEFAULT
        self.choice = None

    def onFirstInit(self):
        self.tiles = kodigui.ManagedControlList(self, self.LIST_ID, len(providers.ORDER))
        items = []
        last = len(providers.ORDER) - 1
        for index, provider_id in enumerate(providers.ORDER):
            label_id, label = providers.get(provider_id).label
            item = kodigui.ManagedListItem(T(label_id, label), data_source=provider_id)
            item.setProperty('art', MEDIA + provider_id + '.jpg')
            item.setProperty('blur', MEDIA + provider_id + '-blur.jpg')
            item.setProperty('logo', MEDIA + provider_id + '-logo.png')
            item.setProperty('accent', ACCENTS[provider_id])
            # the first and last cards move inward to stay on screen (script-plex-server_picker.xml)
            item.setProperty('edge', 'left' if index == 0 else 'right' if index == last else '')
            items.append(item)
        self.tiles.addItems(items)
        self.tiles.selectItem(providers.ORDER.index(self.focused))
        self.setFocusId(self.LIST_ID)

    def onAction(self, action):
        if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
            self.doClose()
            return
        kodigui.BaseWindow.onAction(self, action)

    def onClick(self, controlID):
        if controlID == self.LIST_ID:
            mli = self.tiles.getSelectedItem()
            if mli:
                self.choice = mli.dataSource
                self.doClose()


def pick(focused=None):
    """Show the picker on focused's tile (Plex's by default): the server type chosen, or None (Back)."""
    w = ServerPickerWindow.open(focused=focused)
    choice = w.choice
    del w
    return choice
