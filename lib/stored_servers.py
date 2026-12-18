"""
The Silo or Jellyfin servers this Kodi knows (lib/silo.py, lib/jellyfin.py), kept in a setting as JSON with the one
start-up opens stored last, and the user menu's Switch server picker over them.
"""

import json

from . import util
from .util import T
from .windows.dialog import showOptionsDialog

ADD_SERVER = 'add'  # ServerList.pick()'s Add server row


class StoredServer:
    def __init__(self, baseUrl, serverId, name=None, version=None):
        self.baseUrl = baseUrl
        self.serverId = serverId
        self.name = name
        self.version = str(version or '')  # Jellyfin's, from its probe; Silo stores none

    def toJson(self):
        data = {'base_url': self.baseUrl, 'server_id': self.serverId, 'name': self.name}
        if self.version:
            data['version'] = self.version
        return data


def normalizeUrl(address):
    """What people type, as a base URL: http:// unless they said otherwise, no trailing slash."""
    address = address.strip().rstrip('/')
    return address if '://' in address else 'http://' + address


class ServerList:
    """The servers stored in one setting; start-up opens the one stored last."""

    def __init__(self, setting):
        self.setting = setting

    def all(self):
        try:
            data = json.loads(util.getSetting(self.setting, '') or '[]')
        except ValueError:
            data = []
        return [
            StoredServer(d['base_url'], d['server_id'], d.get('name'), version=d.get('version'))
            for d in data
            if isinstance(d, dict) and d.get('base_url') and d.get('server_id')
        ]

    def save(self, servers):
        util.setSetting(self.setting, json.dumps([s.toJson() for s in servers]))

    def store(self, stored):
        """Store a server as the one start-up opens; the same server at another address replaces its old one."""
        self.save([s for s in self.all() if s.serverId != stored.serverId] + [stored])

    def use(self, serverId):
        """Make a stored server the one start-up opens."""
        servers = self.all()
        self.save([s for s in servers if s.serverId != serverId] + [s for s in servers if s.serverId == serverId])

    def pick(self, add, anchor=None, beside_sidebar=False):
        """
        Switch server picker: the stored servers, the one in use selected, then Add server, which asks add()
        for a new one (its StoredServer, or None). The ID of the server in use when the user picked or added another
        one, which start-up then opens (initAfterSwitch()); else None.
        """
        servers = self.all()
        current = servers[-1].serverId if servers else None
        options = [(s.serverId, f'{s.name or s.baseUrl} ({s.baseUrl})') for s in servers]
        kwargs = {
            'non_playback': True,
            'selected_idx': len(servers) - 1 if servers else None,
        }
        if anchor is not None:
            kwargs['anchor'] = anchor
        if beside_sidebar:
            kwargs['beside_sidebar'] = True
        choice = showOptionsDialog(
            T(35311, 'Switch server'),
            options + [(ADD_SERVER, T(35312, 'Add server'))],
            **kwargs,
        )
        if choice is None or choice == current:
            return None
        if choice != ADD_SERVER:
            self.use(choice)
            return current
        added = add()
        return current if added is not None and added.serverId != current else None
