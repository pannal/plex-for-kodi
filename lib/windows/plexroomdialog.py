# coding=utf-8
"""
A Plex Watch Together room's screen: what the room plays and how, Play (its item, from where the room is) and Leave
room (or, for its host, Start for everyone), and who's in it. The option picker (dialog.SelectDialog), redrawn as the
room changes and closed by itself when the room ends, or - for its host - when everyone is ready to start
(plex_watch_together.runParty() takes it from there). Its rows and choices are plex_watch_together's.
"""

from lib import plex_watch_together
from lib.i18n import T

from . import dialog


class PlexRoomDialog(dialog.SelectDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.session = kwargs.get('session')
        self.shownVersion = self.session.party.version

    def tick(self):
        session = self.session
        if not session.active:
            self.choice = None
            self.doClose()
            return
        party = session.party
        if party.hosting and not party.startedHere and party.everyoneReady():
            self.choice = 'start'
            self.doClose()
            return
        if session.party.version != self.shownVersion:
            self.shownVersion = session.party.version
            position = self.optionsList.getSelectedPosition()
            self.options = plex_watch_together.partyRows(session.party)
            self.selectedIdx = max(0, min(position, len(self.options) - 1))
            self.showOptions()


def show(session):
    """The room's screen, until it closes: 'play', 'start', 'leave', or None (Back, or the room ended)."""

    def onChoice(key):
        if plex_watch_together.choose(session, key):
            return plex_watch_together.partyRows(session.party), None
        return None

    w = PlexRoomDialog.open(
        heading=T(35355, 'Watch together · {0}').format(session.room.title or ''),
        options=plex_watch_together.partyRows(session.party),
        non_playback=True,
        menu=True,
        on_choice=onChoice,
        session=session,
    )
    choice = w.choice
    del w
    return choice
