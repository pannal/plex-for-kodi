"""
Watch together on Plex: Plex Watch Together, a room on together.plex.tv kept in step over Plex's sync relay
(plexnet.watchtogether and plexnet.syncplay, from pannal/plex-for-kodi PR #300 by Michiel van Baak Jansen).

A host starts a room from an item's screen (hostItem()): picks who to invite, waits on the room's screen while they
get ready, and starts it for everyone (or it starts once everyone is ready). A guest picks one of the rooms this
account is in from Home's user menu (openRoom()) and watches the room's item from where the room is. Party keeps Kodi's player with the room: every member sends where it is once a second, and the last
one to change something wins. The room's pause and play and a member's seek run here; a drift the relay's position
shows is caught up by a seek forward when behind, or a slower tempo when a little ahead (Kodi 21+), never by a seek
back (the member behind catches up on its side). A pause, play or seek here goes out to the room at once, and this
member is ready (for the host to start) once the room's item has loaded here.

The room lives on plex.tv: Leave room takes this account out of it; Home closing only takes this Kodi off the relay,
and the room stays in Home's Watch together until it ends.
"""

import json
import threading
import time

from kodi_six import xbmc
from plexnet import plexapp, plexpeople, syncplay, watchtogether

from lib import plex, util
from lib.i18n import T
from lib.room_player import RoomPlayer

ECHO = 1.5  # seconds after a change from the room in which the player's own event of that kind is its, not the user's
LOCAL_GRACE = 1.5  # seconds after a change here in which the room's States don't undo it (it hasn't landed yet)
IN_STEP = 2.0  # seconds from the room within which this member's position may become the room's
SEEK_COOLDOWN = 3.0  # seconds between seeks for the room: one more on a refill would stack on it
TEMPO_TRIES = 2  # refused tempo changes before the tempo is given up for the room
TICK = 1.0  # seconds between reports
FIRST_STATE = 2.0  # seconds a join waits for the room's first State, to start its item where the room is

# the room this Kodi is in, if any (one at a time)
CURRENT = None


def parse_source_uri(uri):
    """
    A room's sourceUri as (the machine identifier of the server its item is on, the item's rating key), or (None, None)
    when it names no server's item: server://<machine>/.../library/metadata/<key>, bare or inside provider://...
    (from PR #300's lib/windows/watchtogether.py).
    """
    if not uri or 'server://' not in uri:
        return None, None
    rest = uri.rsplit('server://', 1)[1]
    machine, _, path = rest.partition('/')
    marker = 'library/metadata/'
    at = path.find(marker)
    if not machine or at < 0:
        return None, None
    ratingKey = path[at + len(marker):].split('/')[0].split('?')[0]
    if not ratingKey:
        return None, None
    return machine, ratingKey


def identity():
    """This Kodi and account as the relay knows them, the device name cut to fit the relay's 150 bytes."""
    name = plex.getFriendlyName() or 'Kodi'
    while True:
        try:
            return syncplay.build_identity(plex.CLIENT_ID, name, plexapp.ACCOUNT.ID)
        except ValueError:
            if len(name) <= 1:
                raise
            name = name[:-1]


def _userId(key):
    """A relay identity's account id, or None."""
    try:
        userId = json.loads(syncplay.strip_identity(key)).get('userID')
    except (ValueError, TypeError, AttributeError):
        return None
    return None if userId is None else str(userId)


class Party:
    """
    The room as this Kodi takes part in it: its members' States applied to the player (onState(), on the
    supervisor's thread), the player's own changes sent to it (onLocal*()), and a report once a second (tick()).
    """

    def __init__(self, room, ratingKey, player, supervisor, clock=time.monotonic, hosting=False, selfId=None):
        self.room, self.ratingKey, self.player, self.supervisor = room, ratingKey, player, supervisor
        self.clock = clock
        self.hosting, self.selfId = hosting, None if selfId is None else str(selfId)
        self.startedHere = False  # the host started the room
        self._starting = False  # ... and its play hasn't gone out yet: it does once the item plays here
        self.ended = None
        self.version = 0  # counts the room's changes: its screen redraws on a new one
        self.remote, self.heardAt = None, None  # the last member's State, and when it came
        self.heard = threading.Event()  # set by the first State
        self._echo = {}  # kind of change from the room ('pause', 'play', 'seek') -> until when its echo is expected
        self._localAt = self._seekAt = float('-inf')
        self._tempo, self._tempoRefusals = 1.0, 0
        self._stop = threading.Event()

    def roomItemPlaying(self):
        return self.player.playingKey() == self.ratingKey

    def started(self):
        """Whether the room has started: a State says it plays, or has moved from its start (no State yet: not known)."""
        remote = self.remote
        return remote is not None and not (remote.get('paused') and (remote.get('position') or 0) < 1)

    def position(self):
        """Where the room is by now, as its last State tells (its start before one came)."""
        if self.remote is None:
            return 0.0
        position = float(self.remote.get('position') or 0.0)
        if not self.remote.get('paused'):
            position += max(0.0, self.clock() - self.heardAt)
        return position

    def over(self):
        """The room ended, or this Kodi left it: the player is the user's own again."""
        return self.ended is not None or self._stop.is_set()

    def others(self):
        """The account ids of everyone in the room but this one."""
        return [str(userId) for userId in self.room.user_ids if str(userId) != self.selfId]

    def everyoneReady(self):
        """Whether everyone else in the room is on the relay and ready (the host may start it then)."""
        session = self.supervisor.session
        others = self.others()
        return bool(others) and syncplay.members_ready(others, session.roster if session is not None else {})

    # the host's start
    def startRoom(self):
        """The host starts the room: its play goes out as soon as the room's item plays here."""
        self.startedHere = self._starting = True
        self.version += 1

    def _announceStart(self):
        if not self._starting or self.over() or not self.roomItemPlaying():
            return
        self._starting = False
        self.supervisor.mark_synced()  # the room's position is the host's from now
        self._sendNow(False, self.player.position())
        self.supervisor.set_ready(True, manually=True)

    def onLocalStart(self):
        """The player started something: the host's start goes out once it's the room's item."""
        self._announceStart()

    # the room's States
    def onState(self, remote):
        """A member's State. Never raises: an exception on the supervisor's thread drops the relay connection."""
        if self.over():
            return
        try:
            self._apply(remote)
        except Exception:  # noqa: BLE001 - see above
            util.ERROR()

    def _apply(self, remote):
        before = (self.started(), bool(self.remote and self.remote.get('paused')))
        now = self.clock()
        self.remote, self.heardAt = dict(remote), now
        self.heard.set()
        if (self.started(), bool(remote.get('paused'))) != before:
            self.version += 1
        if self._starting or now - self._localAt < LOCAL_GRACE or not self.roomItemPlaying():
            return  # the host's start, or a change here, hasn't landed yet: the room's older state would undo it
        sup = self.supervisor
        session = sup.session
        local = self.player.position()
        target = float(remote.get('position') or 0.0)
        paused = remote.get('paused')
        if abs(local - target) < IN_STEP:
            sup.mark_synced()  # this member's position is the room's now: it may go out
        delay = session.latency.forward_delay if session is not None else 0.0
        action = syncplay.sync_action(local, target, paused, delay)
        applied, published = False, target
        if paused is not None and bool(paused) != self.player.isPaused():
            self._echo['pause' if paused else 'play'] = now + ECHO
            self.player.setPaused(bool(paused))
            self._setTempo(1.0)
            applied = True
        seekOk = not self.player.isBuffering() and now - self._seekAt >= SEEK_COOLDOWN
        if remote.get('doSeek') and seekOk:
            self._seek(target, now)  # a member's seek: run even inside the drift band
            applied = True
        elif action and action[0] == 'seek' and seekOk:
            if action[1] > local:
                # behind the room: catch up. Never back: the member behind sees the room ahead and catches up itself
                self._seek(action[1], now)
                applied, published = True, action[1]
        elif action and action[0] == 'tempo':
            self._setTempo(action[1])
        else:
            self._setTempo(1.0)
        if applied:
            # what was applied goes out as this member's: Kodi reports a pause or a seek a few ms late, and the room
            # would flip back on its old state
            sup.outbound_state(
                {
                    'position': published,
                    'paused': bool(paused) if paused is not None else self.player.isPaused(),
                    'doSeek': False,
                }
            )

    def _seek(self, target, now):
        self._echo['seek'] = now + ECHO
        self._seekAt = now
        self.player.seek(target)
        self._setTempo(1.0)

    def _setTempo(self, rate):
        """The player's tempo, given up for the room once it refused it twice (Kodi before 21, or a player without it)."""
        if rate == self._tempo or (rate != 1.0 and self._tempoRefusals >= TEMPO_TRIES):
            return
        result = self.player.setTempo(rate)
        if result:
            self._tempo, self._tempoRefusals = rate, 0
        elif result is False:
            self._tempoRefusals += 1

    # the player's own changes
    def _ignored(self, kind):
        return self.over() or self.clock() < self._echo.get(kind, float('-inf')) or not self.roomItemPlaying()

    def _sendNow(self, paused, position):
        """A change here goes out at once, and the room's States hold off until it has landed."""
        self._localAt = self.clock()
        self.supervisor.outbound_state({'position': position, 'paused': bool(paused), 'doSeek': False})
        self.supervisor.send_now()

    def onLocalPause(self, paused):
        if self._ignored('pause' if paused else 'play'):
            return
        self._sendNow(paused, self.player.position())
        if not paused:
            self.supervisor.set_ready(True, manually=True)  # play pressed here: ready

    def onLocalSeek(self, position):
        if self._ignored('seek'):
            return
        self.supervisor.request_seek()  # the next State says it's a seek, not only a position
        self._sendNow(self.player.isPaused(), position)

    # reports
    def tick(self):
        """
        One report: where the room's item is here (not right after a change from the room: Kodi's state lags what was
        applied), or the room's own place, paused, away from it; and this member ready once the room's item has
        loaded here and doesn't buffer (a host waiting to start the room is ready).
        """
        sup = self.supervisor
        self._announceStart()  # in case Kodi's start event was missed
        ready = self.roomItemPlaying()
        if ready:
            if self.clock() >= max(self._echo.values(), default=float('-inf')):
                sup.outbound_state(
                    {'position': self.player.position(), 'paused': self.player.isPaused(), 'doSeek': False}
                )
            ready = not self.player.isBuffering()
        else:
            session = sup.session
            position = session.remote.get('position', 0) if session is not None else 0
            sup.outbound_state({'position': position, 'paused': True, 'doSeek': False})
            ready = self.hosting and not self.startedHere
        sup.set_ready(ready)

    def run(self):
        """Report until the room ends or this Kodi leaves it (its own thread: start())."""
        while not self._stop.wait(TICK) and not util.MONITOR.abortRequested():
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - one failed report must not end the reports
                util.ERROR()

    def start(self):
        threading.Thread(target=self.run, name='plex.watchtogether', daemon=True).start()

    def stop(self):
        self._stop.set()
        self._setTempo(1.0)

    # the room
    def onGone(self):
        """The room ended, or this account is no longer in it. Playback goes on, on its own."""
        if self.ended is not None:
            return
        self.ended = 'gone'
        self.stop()
        self.player.notify(T(35416, 'The Watch Together room has ended'))
        self.version += 1

    def onRoster(self, room):
        self.room = room
        self.version += 1

    def onReady(self, key, ready):
        self.version += 1

    def onEvent(self, kind, key):
        self.version += 1


class KodiPlayer(RoomPlayer):
    """
    Kodi's player as a Plex room sees it (lib/room_player.py), on PM4K's playback: its time counted the way PM4K counts
    it, its seeks through PM4K's seek dialog, Kodi 21's tempo, and its own events handed to the party.
    """

    def __init__(self, server):
        super().__init__(server, T(35330, 'Watch together'))
        self.party = None

    @staticmethod
    def _playback():
        from lib import player

        return player.PLAYER

    def position(self):
        """Where the item is: Kodi counts a transcode from where the server began it, a part from that part's start."""
        seconds = super().position()
        playback = self._playback()
        handler = getattr(playback, 'handler', None)
        if handler is None:
            return seconds
        if getattr(handler, 'isTranscoded', False):
            return seconds + (getattr(handler, 'baseOffset', 0) or 0)
        return seconds + (getattr(getattr(playback, 'playerObject', None), 'startOffset', 0) or 0)

    def seek(self, seconds):
        """Through PM4K's seek dialog while it plays (it owns the seek: a transcode restarts where it lands)."""
        seekDialog = getattr(getattr(self._playback(), 'handler', None), 'dialog', None)
        if seekDialog:
            seekDialog.doSeek(int(max(0.0, seconds) * 1000))
        else:
            super().seek(seconds)

    def isBuffering(self):
        return bool(xbmc.getCondVisibility('Player.Seeking') or xbmc.getCondVisibility('Player.Caching'))

    def setTempo(self, rate):
        """
        Kodi's playback tempo, its pitch kept (Player.SetTempo, Kodi 21+): True when set, False when this Kodi or its
        player can't, None when not now (it seeks or buffers, or no video plays).
        """
        if util.KODI_VERSION_MAJOR < 21:
            return False
        if self.isBuffering():
            return None
        try:
            players = util.rpc.Player.GetActivePlayers() or []
            playerId = next((p.get('playerid') for p in players if p.get('type') == 'video'), None)
            if playerId is None:
                return None
            util.rpc.Player.SetTempo(playerid=playerId, tempo=rate)
        except Exception:  # noqa: BLE001 - Kodi 21.0 refuses it on some players: no tempo there
            return False
        return True

    def onAVStarted(self):
        if self.party:
            self.party.onLocalStart()

    def onPlayBackPaused(self):
        if self.party:
            self.party.onLocalPause(True)

    def onPlayBackResumed(self):
        if self.party:
            self.party.onLocalPause(False)

    def onPlayBackSeek(self, time, seekOffset):
        if self.party:
            self.party.onLocalSeek(time / 1000.0)


class Session:
    """The room this Kodi is in: its relay connection (the supervisor), its party, and the player's events."""

    def __init__(self, room, api, server, ratingKey, supervisor, hosting=False, selfId=None, video=None):
        self.room, self.api, self.server, self.ratingKey = room, api, server, ratingKey
        self.supervisor = supervisor
        self._video = video  # the host's item, already loaded
        self.player = KodiPlayer(server)
        self.party = Party(room, ratingKey, self.player, supervisor, hosting=hosting, selfId=selfId)
        self.player.party = self.party
        supervisor.on_state = self.party.onState
        supervisor.on_roster = self.party.onRoster
        supervisor.on_ready = self.party.onReady
        supervisor.on_event = self.party.onEvent
        supervisor.on_gone = self.party.onGone

    def begin(self):
        self.supervisor.start()
        self.party.start()

    def video(self):
        """The room's item, or None when its server doesn't have it (or didn't answer)."""
        if self._video is not None:
            return self._video
        try:
            return self.server.getObject('/library/metadata/' + self.ratingKey)
        except Exception as e:  # noqa: BLE001 - whatever failed, it can't play here
            util.LOG("Watch together: the room's item didn't load: {0}", e.__class__.__name__)
            return None

    def disconnect(self):
        """Off the relay (its members see this Kodi leave), still in the room."""
        global CURRENT
        self.party.stop()
        self.player.party = None
        self.supervisor.stop()
        if CURRENT is self:
            CURRENT = None

    def leave(self):
        """Out of the room: off the relay, and this account out of it on plex.tv (unless it's gone already)."""
        self.disconnect()
        if self.party.ended is not None:
            return
        try:
            self.api.leave(self.room.id)
        except watchtogether.WatchTogetherError as e:
            # the class only: the room's id is its only secret
            util.LOG('Watch together: leaving the room failed: {0}', e.__class__.__name__)

    @property
    def active(self):
        return not self.party.over()


def current():
    """The room this Kodi is in, or None."""
    if CURRENT is None or not CURRENT.active:
        return None
    return CURRENT


def leaveCurrent():
    """Home closing for another session: off the relay; the room stays this account's."""
    if CURRENT is not None:
        CURRENT.disconnect()


def sourceOf(room):
    """
    The room's item here: (the server it's on, its rating key), or None when it's on no server this Kodi knows - one
    it can't reach, or Plex's own films and shows.
    """
    machine, ratingKey = parse_source_uri(room.source_uri)
    if not machine:
        return None
    server = (getattr(plexapp.SERVERMANAGER, 'serversByUuid', None) or {}).get(machine)
    return None if server is None else (server, ratingKey)


def _begin(room, api, server, ratingKey, hosting=False, video=None):
    global CURRENT
    if CURRENT is not None:
        CURRENT.disconnect()
    supervisor = watchtogether.SessionSupervisor(
        room,
        identity(),
        plexapp.ACCOUNT.authToken,
        watchtogether.RelayLink,
        abort=util.MONITOR.abortRequested,
        log=util.DEBUG_LOG,
    )
    CURRENT = Session(
        room, api, server, ratingKey, supervisor, hosting=hosting, selfId=plexapp.ACCOUNT.ID, video=video
    )
    CURRENT.begin()
    return CURRENT


def _notify(text):
    util.showNotification(text, header=T(35330, 'Watch together'))


def openRoom(play, pick=None, screen=None, ask=None, api=None):
    """
    Home's Watch together on Plex: the screen of the room this Kodi is in, or the rooms this account is in to join one
    and watch its item (runParty()). play(video, seconds) plays an item, blocking while it plays; pick(heading,
    options) -> the chosen option's key, or None.
    """
    session = current()
    if session is not None:
        runParty(session, play, screen=screen, ask=ask, watch=False)
        return
    api = api or watchtogether.RoomsApi(plexapp.ACCOUNT.authToken)
    try:
        rooms = [room for room in api.rooms() if not room.ended()]
    except watchtogether.WatchTogetherError as e:
        util.LOG('Watch together: listing rooms failed: {0}', e.__class__.__name__)
        _notify(T(35409, "Couldn't load Watch Together rooms"))
        return
    if not rooms:
        _notify(T(35410, "You're not in any Watch Together room"))
        return
    byKey, options = {}, []
    for room in rooms:
        key = 'join:' + str(room.id)
        byKey[key] = room
        count = len(room.participants)
        people = T(35346, '1 participant') if count == 1 else T(35347, '{0} participants').format(count)
        options.append((key, (room.title or '', people), False))
    room = byKey.get((pick or _pick)(T(35330, 'Watch together'), options))
    if room is None:
        return
    source = sourceOf(room)
    if source is None:
        _notify(T(35411, "This room plays something from a server you can't reach"))
        return
    session = _begin(room, api, *source)
    session.party.heard.wait(FIRST_STATE)
    runParty(session, play, screen=screen, ask=ask)


def runParty(session, play, screen=None, ask=None, watch=True):
    """
    The room on the main thread: its item from where the room is (watch), then - stopped, and staying - the room's
    screen, until this Kodi leaves the room, the room ends, or Back from the screen (the room goes on; Home's Watch
    together comes back to it). screen(session) -> 'play', 'start' (the host starts the room), 'leave' or None;
    ask(text) -> bool.
    """
    screen = screen or _screen
    ask = ask or _ask
    while session.active:
        if watch:
            video = session.video()
            if video is None:
                _notify(T(32313, 'This item is currently unavailable.'))
            else:
                play(video, session.party.position())
                if not session.active:
                    return
                if ask(T(35417, 'Leave the room?')):
                    session.leave()
                    return
        how = screen(session)
        if how == 'leave':
            session.leave()
            return
        if how == 'start':
            session.party.startRoom()
        elif how != 'play':
            return
        watch = True


def _pick(heading, options):
    from lib.windows.dialog import showOptionsDialog

    return showOptionsDialog(heading, options, non_playback=True)


def _screen(session):
    from lib.windows import plexroomdialog

    return plexroomdialog.show(session)


def _ask(text):
    from lib.windows import optionsdialog

    return optionsdialog.show(T(35330, 'Watch together'), text, T(32328, 'Yes'), T(32329, 'No')) == 0


def partyRows(party):
    """
    The room's screen as SelectDialog options, (key, label, ticked): what it plays and how, Play (or, for a host who
    hasn't started it, how many are ready and Start for everyone) and Leave room, and who's in it - the host, ready
    (its item loaded), joined (on the relay) or only invited.
    """
    from lib.windows.dialog import optionGroup

    session = party.supervisor.session
    roster = dict(session.roster) if session is not None else {}
    ready = syncplay.ready_member_ids(roster)
    joined = {userId for userId in map(_userId, roster) if userId is not None}
    title = party.room.title or ''
    if party.hosting and not party.startedHere:
        others = party.others()
        count = T(35281, '{0} of {1} ready').format(len(set(others) & ready), len(others))
        status, action = (T(35279, 'Up next: {0}').format(title), count), ('start', T(35282, 'Start for everyone'))
    elif not party.started():
        status, action = (title, T(35412, 'Waiting for the host to start')), ('play', T(35337, 'Play'))
    elif party.remote.get('paused'):
        status, action = (T(35344, 'Paused: {0}').format(title), ''), ('play', T(35337, 'Play'))
    else:
        status, action = (T(35343, 'Playing: {0}').format(title), ''), ('play', T(35337, 'Play'))
    rows = [
        ('status', status, False),
        action + (False,),
        ('leave', T(35413, 'Leave room'), False),
        optionGroup(T(35340, 'Participants')),
    ]
    for user in party.room.participants:
        userId = str(user.get('id'))
        if party.hosting and userId == party.selfId:
            state = T(35287, 'Host')
        elif userId in ready:
            state = T(35288, 'Ready')
        elif userId in joined:
            state = T(35415, 'Joined')
        else:
            state = T(35414, 'Invited')
        rows.append(('member', (user.get('title') or user.get('username') or '', state), False))
    return rows


def choose(session, key):
    """A room screen choice: True when the screen stays open, False when it closes on it (Play, Start, Leave room)."""
    return key not in ('play', 'start', 'leave')


def hostItem(video, play, invitees=None, pickPeople=None, screen=None, ask=None, api=None):
    """
    An item's Watch together on Plex: a new room on it with the people picked to invite, then its screen, where the
    host starts it (runParty()). In this item's room already, its screen; in another, it's left first if the user
    says so. invitees(video) -> plexpeople.Invitee list; pickPeople(heading, people) -> the chosen ones.
    """
    ask = ask or _ask
    server = getattr(video, 'server', None)
    machine = getattr(server, 'uuid', None)
    ratingKey = str(video.ratingKey)
    if not machine:
        _notify(T(35421, "This item can't be watched together"))
        return
    session = current()
    if session is not None:
        if parse_source_uri(session.room.source_uri) == (machine, ratingKey):
            runParty(session, play, screen=screen, ask=ask, watch=False)
            return
        if not ask(T(35417, 'Leave the room?')):
            return
        session.leave()
    people = (invitees or _invitees)(video)
    if not people:
        _notify(T(35420, 'No one to invite'))
        return
    chosen = (pickPeople or _pickPeople)(T(35418, 'Invite people'), people)
    if not chosen:
        return
    api = api or watchtogether.RoomsApi(plexapp.ACCOUNT.authToken)
    sourceUri = f'server://{machine}/com.plexapp.plugins.library/library/metadata/{ratingKey}'
    try:
        room = api.create(sourceUri, video.title, users=[person.id for person in chosen])
    except watchtogether.WatchTogetherError as e:
        util.LOG('Watch together: making the room failed: {0}', e.__class__.__name__)
        _notify(T(35349, "Couldn't start Watch together"))
        return
    session = _begin(room, api, server, ratingKey, hosting=True, video=video)
    runParty(session, play, screen=screen, ask=ask, watch=False)


def _accountId(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def invitees(video):
    """
    Who can be invited to watch video together: this account's Home users, and its Plex friends who can reach the
    item's server (plexnet.plexpeople) - the Home users alone when plex.tv doesn't answer.
    """
    account = plexapp.ACCOUNT
    plexpeople.CLIENT_ID = plex.CLIENT_ID
    plexpeople.VERSION = util.ADDON.getAddonInfo('version')
    home = []
    for user in account.homeUsers or []:
        userId = _accountId(user.get('id'))
        if userId is not None:
            home.append(
                {'id': userId, 'title': user.get('title') or user.get('username') or '', 'thumb': user.get('thumb') or ''}
            )
    selfId = _accountId(account.ID)
    owned = bool(getattr(video.server, 'owned', False))
    try:
        return plexpeople.eligible_invitees(account.authToken, video.server.uuid, owned, home, self_id=selfId)
    except Exception:  # noqa: BLE001 - whatever failed, the Home users can still be invited
        util.ERROR()
        return [plexpeople.Invitee(h['id'], h['title'], h['thumb'], not owned) for h in home if h['id'] != selfId]


def _invitees(video):
    from lib.windows import busy

    return busy.dialog()(invitees)(video)


def _pickPeople(heading, people):
    from kodi_six import xbmcgui

    labels = [
        T(35419, '{0} (may not have this server)').format(person.title) if person.access_unknown else person.title
        for person in people
    ]
    chosen = xbmcgui.Dialog().multiselect(heading, labels)
    return [people[i] for i in chosen or ()]
