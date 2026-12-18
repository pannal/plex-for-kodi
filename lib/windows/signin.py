from __future__ import absolute_import

from kodi_six import xbmcgui

from lib import util
from . import kodigui
from .signin_qr import qrImage

# www.plex.tv's link page fills its code box in from token: a phone's camera opens it ready to submit. Since
# December 2026 plex.tv/link itself goes on to watch.plex.tv, which Plex's Android app takes over and leaves blank,
# so the QR code opens the page's language copies www.plex.tv still serves, in Kodi's language (English otherwise)
LINK_URL = 'https://www.plex.tv/{0}/link/?token={1}'
LINK_LANGUAGES = ('de', 'en-au', 'en-ca', 'en-gb', 'es', 'fr', 'hi', 'ja', 'ko', 'nl', 'pt', 'pt-br', 'ru', 'sv', 'zh')
LINK_DEFAULT_LANGUAGE = 'en-gb'


def linkLanguage():
    """The link page's language: Kodi's with its region (pt-br), then without (de), else English."""
    try:
        accept, base = util.getLanguageCode()
    except Exception:
        return LINK_DEFAULT_LANGUAGE
    for code in (accept.split(',')[0].lower(), base.lower()):
        if code in LINK_LANGUAGES:
            return code
    return LINK_DEFAULT_LANGUAGE


class SignInBackground(kodigui.BaseWindow):
    xmlFile = 'script-plex-signin_background.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080


class SignInMessage(kodigui.BaseWindow):
    xmlFile = 'script-plex-signin_blank.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    SCREEN_BUTTON_ID = 100

    def __init__(self, *args, **kwargs):
        self.message = kwargs.get('message')
        kodigui.BaseWindow.__init__(self, *args, **kwargs)

    def onFirstInit(self):
        self.setProperty('message', self.message)

    def onClick(self, controlID):
        if controlID == self.SCREEN_BUTTON_ID:
            self.doClose()


class SignInPlexPass(kodigui.BaseWindow):
    xmlFile = 'script-plex-plex_pass.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    RETRY_BUTTON_ID = 100

    def __init__(self, *args, **kwargs):
        self.retry = False
        kodigui.BaseWindow.__init__(self, *args, **kwargs)

    def onAction(self, action):
        if action == xbmcgui.ACTION_SELECT_ITEM:
            self.retry = True
            self.doClose()

    def onClick(self, controlID):
        if controlID == self.RETRY_BUTTON_ID:
            self.retry = True
            self.doClose()


class PinLoginWindow(kodigui.BaseWindow):
    xmlFile = 'script-plex-pin_login.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    LOCAL_BUTTON_ID = 101
    CHANGE_TYPE_BUTTON_ID = 102

    def __init__(self, *args, **kwargs):
        # what the user did, read by lib/plex.py's authorize() while it waits for the code to be linked
        self.abort = False
        self.goLocal = False  # Use a local server
        self.changeType = False  # Change server type: back to the server picker (providers.start())
        kodigui.BaseWindow.__init__(self, *args, **kwargs)

    def setPin(self, pin):
        self.setProperty('pin.image.0', 'script.plex/sign_in/digits/{0}.png'.format(pin[0].upper()))
        self.setProperty('pin.image.1', 'script.plex/sign_in/digits/{0}.png'.format(pin[1].upper()))
        self.setProperty('pin.image.2', 'script.plex/sign_in/digits/{0}.png'.format(pin[2].upper()))
        self.setProperty('pin.image.3', 'script.plex/sign_in/digits/{0}.png'.format(pin[3].upper()))
        self.setProperty('qr', qrImage(LINK_URL.format(linkLanguage(), pin.upper())))

    def setLinking(self):
        self.setProperty('linking', '1')
        self.setProperty('qr', '')
        self.setProperty('pin.image.0', '')
        self.setProperty('pin.image.1', '')
        self.setProperty('pin.image.2', '')
        self.setProperty('pin.image.3', '')

    def onAction(self, action):
        try:
            if action == xbmcgui.ACTION_NAV_BACK or action == xbmcgui.ACTION_PREVIOUS_MENU:
                self.abort = True
        except:
            util.ERROR()

        kodigui.BaseWindow.onAction(self, action)

    def onClick(self, controlID):
        if controlID == self.LOCAL_BUTTON_ID:
            self.goLocal = True
        elif controlID == self.CHANGE_TYPE_BUTTON_ID:
            self.changeType = True


class ExpiredWindow(kodigui.BaseWindow):
    xmlFile = 'script-plex-refresh_code.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    REFRESH_BUTTON_ID = 100

    def __init__(self, *args, **kwargs):
        self.refresh = False
        kodigui.BaseWindow.__init__(self, *args, **kwargs)

    def onFirstInit(self):
        self.refreshButton = self.getControl(self.REFRESH_BUTTON_ID)

    def onClick(self, controlID):
        if controlID == self.REFRESH_BUTTON_ID:
            self.refresh = True
            self.doClose()
