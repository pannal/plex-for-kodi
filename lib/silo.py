"""
SM4K's Silo session: its server (found on the network or typed in) and signing in on the sign-in card (silonet.auth)
through PM4K's PIN window.
"""

import json

from kodi_six import xbmc
from plexnet import plexapp
from plexnet import util as pnUtil
from silonet import auth, discovery
from silonet.account import SiloAccount
from silonet.client import Credentials, DeviceIdentity, SiloClient
from silonet.errors import (
    SiloAuthError,
    SiloError,
    SiloIncompatible,
    SiloRateLimited,
    SiloUnavailable,
)
from silonet.server import SiloServer
from silonet.server_info import LoginOptions, loginOptions, probe

from . import providers, util
from .provider_server import ProviderServerManager
from .stored_servers import ServerList, StoredServer, normalizeUrl
from .util import T
from .windows import silosignin as signin

SERVERS_SETTING = "silo_servers_json"
CREDENTIALS_SETTING = "silo_credentials_json"
USERNAME_SETTING = (
    "silo_username"  # the last username signed in with; never the password
)
CHANGE = "change"  # signIn(): the user asked for another server address

# how often a wait checks for Back while it sleeps
WAIT_STEP = 0.1

FAILURES = {
    "denied": (35244, "Sign-in was refused."),
    "expired": (35245, "The code expired before it was approved. Please try again."),
}


SERVERS = ServerList(SERVERS_SETTING)


def addServer(address, device, session=None, serverId=None):
    """Probe the address and store the server; the same server at a new address replaces its old one. serverId: the
    server expected there; another one raises SiloIncompatible."""
    baseUrl = normalizeUrl(address)
    info = probe(baseUrl, device, session=session)
    if serverId and info.serverId != serverId:
        raise SiloIncompatible(0, "other_server", f"{baseUrl} is another server")
    stored = StoredServer(baseUrl, info.serverId, info.name)
    SERVERS.store(stored)
    util.DEBUG_LOG(
        "Silo: stored server {} ({})", stored.name or "unnamed", info.serverVersion
    )
    return stored


def relocate(stored, device, session=None):
    """The stored server at a new address, found on the network under its ID (silonet.discovery) and stored there; None
    when it isn't found."""
    for found in discovery.find():
        if found.serverId == stored.serverId and found.baseUrl != stored.baseUrl:
            try:
                return addServer(
                    found.baseUrl, device, session=session, serverId=stored.serverId
                )
            except SiloError:
                return None
    return None


def pickServer(device, session=None, dialog_props=None, anchor=None, beside_sidebar=False):
    """
    Switch server picker (ServerList.pick()), Add server asking for a Silo server: the ID of the server in use
    when the user picked or added another one, which start-up then opens (initAfterSwitch()); else None.
    """
    return SERVERS.pick(
        lambda: addServerDialog(device, session=session, dialog_props=dialog_props),
        anchor=anchor,
        beside_sidebar=beside_sidebar,
    )


def _windowClosed(window):
    return (
        not getattr(window, "isOpen", True)
        or (callable(getattr(window, "closing", None)) and window.closing())
        or getattr(window, "_closeSignalled", False)
    )


def addServerDialog(
    device,
    session=None,
    address="",
    dialog_props=None,
    changeType=False,
    allowCancel=True,
    window=None,
):
    """Connect to a Silo server inside the skinned Silo card until one answers (its StoredServer), Cancel/Back (None),
    or Back to media center selection (raises providers.ChangeServerType when changeType=True). When window is passed,
    transitions that open PinLoginWindow into connect mode in place without closing it on success.
    """
    found = discovery.find()

    def connect(addr):
        addr = (addr or "").strip()
        if not addr:
            return None, T(35643, "Enter the address of your Silo server.")
        try:
            return addServer(addr, device, session=session), ""
        except SiloUnavailable:
            return None, T(35248, "Could not reach a Silo server at {address}.").format(
                address=addr
            )
        except SiloIncompatible:
            return None, T(
                35249, "{address} is not a Silo server SiloMod can use."
            ).format(address=addr)

    ownsWindow = window is None
    if ownsWindow:
        window = signin.PinLoginWindow.create(show=False)
    window.connector = connect
    window.closeOnConnect = ownsWindow
    window.setConnect(
        address=address,
        discovered=found,
        changeType=changeType,
        allowCancel=allowCancel,
    )
    if ownsWindow:
        window.modal()
    else:
        while not _windowClosed(window) and not (
            window.stored or window.cancelled or window.abort or window.changeType
        ):
            if util.MONITOR.waitForAbort(WAIT_STEP):
                break
    stored, leave = window.stored, window.changeType
    if leave:
        if not ownsWindow:
            window.doClose()
        raise providers.ChangeServerType()
    return stored


def signIn(client, address, reachable=True, window=None):
    """The sign-in card until someone signs in: the session (auth.PollResult from an approved code, auth.Tokens from a
    password), CHANGE when the user asked for another server address, or None when they gave up; Change server type
    raises providers.ChangeServerType. reachable=False: the card only says it can't reach the server, with Change.
    """
    ownsWindow = window is None
    if ownsWindow:
        window = signin.PinLoginWindow.create()
    options = loginOptions(client) if reachable else LoginOptions(None, "", False)
    window.setOptions(options, address, util.getSetting(USERNAME_SETTING, ""))
    session = []

    def signInWithPassword():
        window.submitted = False
        try:
            session.append(auth.passwordLogin(client, window.username, window.password))
        except SiloAuthError:
            window.showError(T(35303, "Wrong username or password."))
        except SiloRateLimited:
            window.showError(
                T(35314, "Too many sign-in attempts. Wait a moment and try again.")
            )
        except SiloError:
            window.showError(
                T(
                    35252,
                    "Can't reach the Silo server. Check your connection and try again.",
                )
            )
        else:
            util.setSetting(USERNAME_SETTING, window.username)
        return bool(session)

    def wait(seconds):
        for _ in range(max(1, int(seconds / WAIT_STEP))):
            if window.submitted and signInWithPassword():
                return False  # the code it no longer needs is withdrawn
            if (
                window.abort
                or window.change
                or window.changeType
                or _windowClosed(window)
                or util.MONITOR.waitForAbort(WAIT_STEP)
            ):
                return False
        return not (
            window.abort or window.change or window.changeType or _windowClosed(window)
        )

    try:
        if reachable:
            result = auth.signInWithCode(
                auth.DeviceLogin(client), client.device.name, window.setCode, wait
            )
        else:
            window.showError(
                T(35248, "Could not reach a Silo server at {address}.").format(
                    address=address
                )
            )
            window.setFocusId(window.CHANGE_ID)
            while wait(1):
                pass
            result = None
    finally:
        if ownsWindow:
            window.doClose()

    if session:
        return session[0]
    if window.changeType:
        raise providers.ChangeServerType()
    if window.change:
        return CHANGE
    if result is None or result.status == "approved":
        return result
    util.DEBUG_LOG("Silo sign-in ended: {}", result.status)
    msgId, msg = FAILURES.get(
        result.status, (35246, "Couldn't sign in. Please try again.")
    )
    util.messageDialog(T(32427, "Failed"), T(msgId, msg))
    return None


def deviceIdentity():
    """This Kodi as Silo sees it: PM4K's client ID (plexnet creates it on first run) and Kodi's device name."""
    name = xbmc.getInfoLabel("System.FriendlyName") or "Kodi"
    return DeviceIdentity(
        pnUtil.X_PLEX_IDENTIFIER, name, "kodi", util.ADDON.getAddonInfo("version")
    )


def storedSessions():
    """Each server's stored session by its ID. One stored before there could be several is a single object."""
    try:
        data = json.loads(util.getSetting(CREDENTIALS_SETTING, "") or "[]")
    except ValueError:
        data = []
    if isinstance(data, dict):
        data = [data]
    return (
        {d.get("server_id"): d for d in data if isinstance(d, dict)}
        if isinstance(data, list)
        else {}
    )


def saveCredentials(serverId, credentials, user):
    sessions = storedSessions()
    sessions[serverId] = {
        "server_id": serverId,
        "access_token": credentials.accessToken,
        "refresh_token": credentials.refreshToken,
        "profile_id": credentials.profileId,
        "profile_token": credentials.profileToken,
        "user": {"role": user.get("role"), "username": user.get("username")},
    }
    util.setSetting(CREDENTIALS_SETTING, json.dumps(list(sessions.values())))


def loadCredentials(serverId):
    """The stored session for this server, saved again whenever a refresh rotates it; and the account's user."""
    data = storedSessions().get(serverId) or {}
    user = dict(data.get("user") or {})
    credentials = Credentials(
        data.get("access_token"),
        data.get("refresh_token"),
        data.get("profile_id"),
        data.get("profile_token"),
    )
    credentials.onChange = lambda changed: saveCredentials(serverId, changed, user)
    return credentials, user


def chooseProfile(account):
    """
    Whether Home opens as the acting profile or the profile picker comes first (account.isAuthenticated, which
    lib/main.py reads), as Plex's account decided it. A code sign-in for the whole account binds no profile: the only
    profile is taken when there is just one (the picker still asks for its PIN), else the picker shows. A stored
    profile is kept with Automatically Sign In, or when it is the only one and has no PIN.
    """
    credentials = account.client.credentials
    if credentials.profileId and account.getHomeUser(credentials.profileId) is None:
        credentials.profileId = credentials.profileToken = (
            None  # removed since: choose again
        )
        account.isAuthenticated = False
    if account.isProtected and not credentials.profileToken:
        account.isAuthenticated = False
        return
    if account.isAuthenticated:
        return
    if not credentials.profileId and len(account.homeUsers) == 1:
        only = account.homeUsers[0]
        if only.isProtected:
            credentials.profileId = only.id
        else:
            account.switchHomeUser(only.id)
        return
    account.isAuthenticated = bool(credentials.profileId) and bool(
        util.getSetting("auto_signin", False)
        or (len(account.homeUsers) <= 1 and not account.isProtected)
    )


def initAfterSwitch(previousId, session=None):
    """Start-up on the server just picked (pickServer()). Given up on (Back on its sign-in card, or out of reach),
    start-up on the one the user came from instead."""
    if init(session):
        return True
    SERVERS.use(previousId)
    return init(session)


def init(session=None):
    """
    Get SM4K ready to open Home: a server (asked for on first run), a session (signed in with a code when there is
    none or it ended), and the account and server manager PM4K's screens use. False when the user gave up or the
    server can't be reached.
    """
    device = deviceIdentity()
    window = None
    try:
        servers = SERVERS.all()
        if servers:
            stored = servers[-1]
        else:
            window = signin.PinLoginWindow.create()
            stored = addServerDialog(
                device,
                session=session,
                changeType=True,
                allowCancel=False,
                window=window,
            )
            if stored is None:
                return False

        while True:
            credentials, user = loadCredentials(stored.serverId)
            client = SiloClient(stored.baseUrl, device, credentials, session=session)
            account = SiloAccount(client, user)
            try:
                if not credentials.accessToken:
                    if window is None:
                        window = signin.PinLoginWindow.create()
                    result = signIn(client, stored.baseUrl, window=window)
                    if result == CHANGE:
                        changed = addServerDialog(
                            device,
                            session=session,
                            address=stored.baseUrl,
                            changeType=True,
                            allowCancel=True,
                            window=window,
                        )
                        if changed is not None:
                            stored = changed
                        elif window.abort or _windowClosed(window):
                            return False
                        continue
                    if result is None:
                        return False
                    user.clear()
                    user.update(result.user)
                    credentials.accessToken, credentials.refreshToken = (
                        result.accessToken,
                        result.refreshToken,
                    )
                    credentials.profileId, credentials.profileToken = (
                        result.profileId,
                        result.profileToken,
                    )
                    saveCredentials(stored.serverId, credentials, user)
                    account.isAuthenticated = bool(
                        result.profileId
                    )  # a session bound to one profile goes home as it
                if window is not None:
                    window.doClose()
                    window = None
                account.updateHomeUsers()
                break
            except SiloAuthError:
                util.DEBUG_LOG("Silo: the session ended, signing in again")
                credentials.accessToken = credentials.refreshToken = (
                    credentials.profileToken
                ) = None
                saveCredentials(stored.serverId, credentials, user)
            except SiloUnavailable:
                # a server whose address changed answers on the network under its ID; else the card says so, with Change
                if relocate(stored, device, session=session):
                    return init(session)
                if window is not None:
                    result = signIn(
                        client, stored.baseUrl, reachable=False, window=window
                    )
                else:
                    result = signIn(client, stored.baseUrl, reachable=False)
                if result == CHANGE:
                    if window is None:
                        window = signin.PinLoginWindow.create()
                    changed = addServerDialog(
                        device,
                        session=session,
                        address=stored.baseUrl,
                        changeType=True,
                        allowCancel=True,
                        window=window,
                    )
                    if changed is not None:
                        stored = changed
                    elif window.abort or _windowClosed(window):
                        return False
                    continue
                return False
            except SiloError:
                if window is not None:
                    window.doClose()
                    window = None
                util.messageDialog(
                    T(32427, "Failed"),
                    T(
                        35252,
                        "Can't reach the Silo server. Check your connection and try again.",
                    ),
                )
                return False
    finally:
        if window is not None:
            window.doClose()

    chooseProfile(account)
    plexapp.ACCOUNT = pnUtil.ACCOUNT = account
    plexapp.SERVERMANAGER = pnUtil.SERVERMANAGER = ProviderServerManager(
        [SiloServer(stored, client)], watchlist=True
    )
    return True
