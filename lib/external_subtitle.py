"""Confirm a Kodi external subtitle selection while its file is being attached."""
from __future__ import absolute_import

import os
from timeit import default_timer

from kodi_six import xbmc
from six.moves.urllib.parse import unquote, urlsplit

from . import kodijsonrpc


class ExternalSubtitleSelection(object):
    def __init__(self, path, playbackID):
        self.playbackID = playbackID
        resource = unquote(urlsplit(path.split('|', 1)[0]).path)
        basename = os.path.basename(resource)
        stem = os.path.splitext(basename)[0]
        self.plexStreamId = stem.isdigit() and os.path.dirname(resource).endswith('/library/streams')
        self.externalLabel = xbmc.getLocalizedString(21602)
        self.expectedName = (stem + ' ' + self.externalLabel).strip() if stem else None
        self.playerId = None
        self.before = self.read()
        self.originalIndex = ((self.before or {}).get('currentsubtitle') or {}).get('index')
        self.deadline = default_timer() + 4
        self.lastMatch = None
        self.lastFallbackTarget = None
        self.reselected = False
        self.seenEnabled = False

    def read(self):
        try:
            if self.playerId is None:
                active = kodijsonrpc.rpc.Player.GetActivePlayers() or []
                self.playerId = next((p['playerid'] for p in active if p.get('type') == 'video'), None)
            if self.playerId is not None:
                return kodijsonrpc.rpc.Player.GetProperties(
                    playerid=self.playerId, properties=['subtitles', 'currentsubtitle', 'subtitleenabled'])
        except (kodijsonrpc.JSONRPCMethod.Exception, RuntimeError, ValueError):
            pass
        return None

    def targetIndex(self, streams):
        before = (self.before or {}).get('subtitles')
        # A previous URL can have the same basename as this one (e.g. Stream.srt).
        # Do not confirm it while Kodi is still publishing the old catalogue.
        matches = [s['index'] for s in streams if self.expectedName and s.get('name') == self.expectedName]
        if len(matches) == 1:
            if self.plexStreamId or (before is not None and not any(s.get('name') == self.expectedName for s in before)):
                return matches[0]
        # Some builds supply only a generic external label. Accept one appended
        # external stream if the rest of the catalogue still matches the snapshot.
        if before is not None and streams:
            added = streams[-1]
            if (streams[:-1] == before and self.externalLabel
                    and (added.get('name') == self.externalLabel or added['index'] in matches)):
                return added['index']
        return None

    def observe(self, state):
        """Return the one Kodi action warranted by this monitor tick."""
        if default_timer() >= self.deadline:
            return 'timeout', None
        if not state:
            self.lastMatch = None
            self.lastFallbackTarget = None
            return None, None
        current = (state.get('currentsubtitle') or {}).get('index')
        target = self.targetIndex(state.get('subtitles') or [])
        enabled = state.get('subtitleenabled')
        if self.seenEnabled and enabled is False:
            return 'cancel', None
        previous, self.lastMatch = self.lastMatch, None
        fallback, self.lastFallbackTarget = self.lastFallbackTarget, None
        if target is None:
            if self.originalIndex is None:
                self.originalIndex = current
            return None, None
        if current == target:
            self.lastMatch = target
            self.seenEnabled = self.seenEnabled or enabled is True
            if previous == target:
                return 'show', target
        elif current is not None:
            if self.originalIndex is None:
                # With no pre-play snapshot, recover a fallback to Kodi's default.
                if not state['currentsubtitle'].get('isdefault'):
                    return None, None
                self.originalIndex = current
            if current != self.originalIndex:
                return 'cancel', None  # Another track was chosen while we were waiting.
            # The catalogue can publish the new file before Kodi switches to it.
            # Give that switch a tick unless we saw it switch and revert already.
            self.lastFallbackTarget = target
            if not self.reselected and (previous == target or fallback == target):
                self.reselected = True
                return 'select', target
        return None, None
