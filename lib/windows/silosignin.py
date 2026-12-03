from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import util
from . import kodigui
from .signin_qr import qrImage


class PinLoginWindow(kodigui.BaseWindow):
    xmlFile = 'script-plex-silo_signin.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    USERNAME_ID = 201
    PASSWORD_ID = 202
    SIGN_IN_ID = 203
    CHANGE_ID = 204
    CHANGE_TYPE_ID = 205

    # what the user did on the card, read by lib/silo.py's signIn() while it waits; changeType: Change server type
    abort = submitted = change = changeType = False
    username = password = ''

    def setOptions(self, options, address, username):
        """The server's name and subtitle (silonet.server_info.LoginOptions), its address and the last username."""
        self.username = username
        self.setProperty('server.name', options.name or util.T(32460, 'Sign In'))
        self.setProperty('subtitle', options.subtitle)
        self.setProperty('address', address)
        self.setProperty('username', username)
        self.setProperty('password.enabled', '1' if options.password else '')
        if not options.password:
            # the username field the card starts on is hidden: Change is its one button then
            self.setFocusId(self.CHANGE_ID)
        for name, label in (
            ('username', util.T(35301, 'Username')),
            ('password', util.T(35302, 'Password')),
            ('signin', util.T(32460, 'Sign In')),
            ('password.heading', util.T(35309, 'Sign in with your password')),
            ('phone', util.T(35304, 'Use your phone instead')),
            ('server', util.T(35305, 'Server')),
            ('change', util.T(35306, 'Change')),
            ('changetype', util.T(35422, 'Back to media center selection')),
        ):
            self.setProperty('label.' + name, label)

    def showError(self, message):
        """A failed password sign-in: the message, and the password to type again."""
        self.password = ''
        self.setProperty('password', '')
        self.setProperty('error', message)

    def setCode(self, code):
        """Silo's sign-in code (silonet.auth.DeviceCode): eight digits and the page to enter them on."""
        from silonet.auth import formatUserCode
        self.setProperty('heading', util.T(32460, 'Sign In'))
        self.setProperty('instructions', util.T(35243, 'On a phone or computer, open {link} and enter this code:').format(
            link=code.verificationUri))
        self.setProperty('pin', formatUserCode(code.userCode))
        self.setProperty('qr', qrImage(code.verificationUriComplete))

    def onClick(self, controlID):
        if controlID in (self.USERNAME_ID, self.PASSWORD_ID, self.SIGN_IN_ID):
            self.setProperty('error', '')  # the last sign-in's, gone once the user tries again
        if controlID == self.USERNAME_ID:
            self.username = xbmcgui.Dialog().input(util.T(35301, 'Username'), self.username) or self.username
            self.setProperty('username', self.username)
        elif controlID == self.PASSWORD_ID:
            self.password = xbmcgui.Dialog().input(util.T(35302, 'Password'), option=xbmcgui.ALPHANUM_HIDE_INPUT)
            self.setProperty('password', '\N{BULLET}' * len(self.password))
        elif controlID == self.SIGN_IN_ID:
            self.submitted = True
        elif controlID == self.CHANGE_ID:
            self.change = True
        elif controlID == self.CHANGE_TYPE_ID:
            self.changeType = True

    def onAction(self, action):
        try:
            if action == xbmcgui.ACTION_NAV_BACK or action == xbmcgui.ACTION_PREVIOUS_MENU:
                self.abort = True
        except:
            util.ERROR()

        kodigui.BaseWindow.onAction(self, action)