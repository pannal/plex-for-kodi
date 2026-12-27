from kodi_six import xbmcgui

from lib import util

from . import kodigui
from .signin_qr import qrImage


class PinLoginWindow(kodigui.BaseWindow):
    xmlFile = "script-plex-silo_signin.xml"
    path = util.ADDON.getAddonInfo("path")
    theme = "Main"
    res = "1080i"
    width = 1920
    height = 1080

    MODE_CONNECT = "connect"
    MODE_SIGNIN = "signin"

    USERNAME_ID = 201
    PASSWORD_ID = 202
    SIGN_IN_ID = 203
    CHANGE_ID = 204
    CHANGE_TYPE_ID = 205

    ADDRESS_ID = 301
    CONNECT_ID = 302
    CANCEL_ID = 303
    DISCOVERED_LIST_ID = 310

    # what the user did on the card, read by lib/silo.py while it waits; changeType: Back to media center selection
    abort = cancelled = submitted = change = changeType = False
    username = password = address = ""
    mode = MODE_SIGNIN
    stored = None
    connector = None
    closeOnConnect = True
    discovered = ()
    selectedDiscoveredIndex = 0
    _initialAddress = ""

    def _focusActiveMode(self):
        if self.mode == self.MODE_CONNECT:
            self._focusConnect()
        else:
            self._focusSignIn(bool(self.getProperty("password.enabled")))

    def onFirstInit(self):
        self._syncDiscoveredControl()
        self._focusActiveMode()

    def onReInit(self):
        self._focusActiveMode()

    def _safeSetFocus(self, controlID):
        try:
            self.setFocusId(controlID)
        except RuntimeError:
            pass  # not on screen yet: onFirstInit() sets focus once shown

    def _focusConnect(self):
        target = (
            self.DISCOVERED_LIST_ID
            if (self.discovered and not self._initialAddress)
            else self.ADDRESS_ID
        )
        self._safeSetFocus(target)

    def _focusSignIn(self, passwordEnabled):
        # when password sign-in is disabled, the username field is hidden: Change is the card's focus target
        self._safeSetFocus(self.USERNAME_ID if passwordEnabled else self.CHANGE_ID)

    def setConnect(
        self, address="", discovered=(), error="", changeType=False, allowCancel=True
    ):
        """Switch the card to Server Connect mode with optional pre-filled address and LAN-discovered servers."""
        self.mode = self.MODE_CONNECT
        self.stored = None
        self.abort = self.cancelled = self.submitted = self.change = self.changeType = (
            False
        )
        self._initialAddress = (address or "").strip()
        self.address = self._initialAddress
        self.setProperty("mode", self.MODE_CONNECT)
        self.setProperty("error", error or "")
        self.setProperty("password.enabled", "")
        self.setProperty("password", "")
        self.setProperty("pin", "")
        self.setProperty("qr", "")
        self.setProperty("instructions", "")
        self.setProperty("change.type", "1" if changeType else "")
        self.setProperty("cancel.enabled", "1" if allowCancel else "")
        for name, label in (
            ("connect.heading", util.T(35640, "Connect to Silo")),
            (
                "connect.subtitle",
                util.T(35644, "Connect to your Silo server to get started."),
            ),
            ("address", util.T(35641, "Server address")),
            ("address.hint", util.T(35642, "http://192.168.1.10:8090")),
            ("connect", util.T(35360, "Connect")),
            ("cancel", util.T(32337, "Cancel")),
            ("discovered", util.T(35308, "Silo servers on your network")),
            ("changetype", util.T(35422, "Back to media center selection")),
        ):
            self.setProperty("label." + name, label)
        self.setDiscovered(discovered)
        self._focusConnect()

    def setDiscovered(self, discovered):
        """Populate the inline LAN-discovered Silo server list and pre-fill the address if empty."""
        self.discovered = tuple(discovered or ())
        self.selectedDiscoveredIndex = 0
        if self.discovered and not self.address:
            self.address = self.discovered[0].baseUrl
        self.setProperty("address", self.address)
        self.setProperty("discovered.has", "1" if self.discovered else "")
        self._syncDiscoveredControl()

    def _syncDiscoveredControl(self):
        try:
            ctrl = self.getControl(self.DISCOVERED_LIST_ID)
        except (RuntimeError, AttributeError):
            return
        ctrl.reset()
        for server in self.discovered:
            item = xbmcgui.ListItem(
                label=server.name or server.baseUrl, label2=server.baseUrl
            )
            item.setProperty("address", server.baseUrl)
            ctrl.addItem(item)

    def _selectedDiscovered(self):
        if not self.discovered:
            return None
        try:
            pos = self.getControl(self.DISCOVERED_LIST_ID).getSelectedPosition()
        except (RuntimeError, AttributeError):
            pos = self.selectedDiscoveredIndex
        if 0 <= pos < len(self.discovered):
            return self.discovered[pos]
        return None

    def _connect(self):
        if self.connector is None:
            return
        self.setProperty("error", "")
        with self.propertyContext("busy"):
            stored, error = self.connector(self.address)
        if stored is None:
            self.setProperty("error", error or "")
        else:
            self.stored = stored
            if self.closeOnConnect:
                self.doClose()

    def setOptions(self, options, address, username):
        """The server's name and subtitle (silonet.server_info.LoginOptions), its address and the last username."""
        wasConnect = self.mode == self.MODE_CONNECT
        self.mode = self.MODE_SIGNIN
        if wasConnect:
            self.abort = self.cancelled = self.submitted = self.change = (
                self.changeType
            ) = False
        self.address = address
        self.username = username
        self.password = ""
        self.setProperty("mode", self.MODE_SIGNIN)
        self.setProperty("error", "")
        self.setProperty("password", "")
        self.setProperty("pin", "")
        self.setProperty("qr", "")
        self.setProperty("instructions", "")
        self.setProperty("server.name", options.name or util.T(32460, "Sign In"))
        self.setProperty("subtitle", options.subtitle)
        self.setProperty("address", address)
        self.setProperty("username", username)
        self.setProperty("password.enabled", "1" if options.password else "")
        for name, label in (
            ("username", util.T(35301, "Username")),
            ("password", util.T(35302, "Password")),
            ("signin", util.T(32460, "Sign In")),
            ("password.heading", util.T(35309, "Sign in with your password")),
            ("phone", util.T(35304, "Use your phone instead")),
            ("server", util.T(35305, "Server")),
            ("change", util.T(35306, "Change")),
            ("changetype", util.T(35422, "Back to media center selection")),
        ):
            self.setProperty("label." + name, label)
        if not options.password or wasConnect:
            self._focusSignIn(bool(options.password))

    def showError(self, message):
        """A failed password sign-in: the message, and the password to type again."""
        self.password = ""
        self.setProperty("password", "")
        self.setProperty("error", message)

    def setCode(self, code):
        """Silo's sign-in code (silonet.auth.DeviceCode): eight digits and the page to enter them on."""
        from silonet.auth import formatUserCode

        self.setProperty("heading", util.T(32460, "Sign In"))
        self.setProperty(
            "instructions",
            util.T(
                35243, "On a phone or computer, open {link} and enter this code:"
            ).format(link=code.verificationUri),
        )
        self.setProperty("pin", formatUserCode(code.userCode))
        self.setProperty("qr", qrImage(code.verificationUriComplete))

    def onClick(self, controlID):
        if controlID == self.CHANGE_TYPE_ID:
            self.changeType = True
            if self.mode == self.MODE_CONNECT and self.closeOnConnect:
                self.doClose()
            return
        if self.mode == self.MODE_CONNECT:
            if controlID == self.ADDRESS_ID:
                self.setProperty("error", "")
                entered = xbmcgui.Dialog().input(
                    util.T(35641, "Server address"), self.address
                )
                if entered:
                    self.address = entered.strip()
                    self.setProperty("address", self.address)
                self._safeSetFocus(self.ADDRESS_ID)
            elif controlID == self.CONNECT_ID:
                self._connect()
            elif controlID == self.DISCOVERED_LIST_ID:
                picked = self._selectedDiscovered()
                if picked is not None:
                    self.address = picked.baseUrl
                    self.setProperty("address", self.address)
                    self._connect()
            elif controlID == self.CANCEL_ID:
                self.cancelled = True
                if self.closeOnConnect:
                    self.doClose()
            return

        if controlID in (self.USERNAME_ID, self.PASSWORD_ID, self.SIGN_IN_ID):
            self.setProperty(
                "error", ""
            )  # the last sign-in's, gone once the user tries again
        if controlID == self.USERNAME_ID:
            self.username = (
                xbmcgui.Dialog().input(util.T(35301, "Username"), self.username)
                or self.username
            )
            self.setProperty("username", self.username)
            self._safeSetFocus(self.USERNAME_ID)
        elif controlID == self.PASSWORD_ID:
            self.password = xbmcgui.Dialog().input(
                util.T(35302, "Password"), option=xbmcgui.ALPHANUM_HIDE_INPUT
            )
            self.setProperty("password", "\N{BULLET}" * len(self.password))
            self._safeSetFocus(self.PASSWORD_ID)
        elif controlID == self.SIGN_IN_ID:
            self.submitted = True
        elif controlID == self.CHANGE_ID:
            self.change = True

    def onCloseSignal(self, *args, **kwargs):
        self.abort = True
        kodigui.BaseWindow.onCloseSignal(self, *args, **kwargs)

    def onAction(self, action):
        try:
            if (
                action == xbmcgui.ACTION_NAV_BACK
                or action == xbmcgui.ACTION_PREVIOUS_MENU
            ):
                if (
                    self.mode == self.MODE_CONNECT
                    and not self.closeOnConnect
                    and self.getProperty("cancel.enabled")
                ):
                    self.cancelled = True
                    return
                self.abort = True
        except Exception:  # noqa: BLE001
            util.ERROR()

        kodigui.BaseWindow.onAction(self, action)
