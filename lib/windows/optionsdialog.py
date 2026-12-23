from __future__ import absolute_import

from threading import Timer

import math

from lib import menu_colors
from lib import skin_fonts
from lib import util
from . import kodigui


class OptionsDialog(kodigui.BaseDialog):
    xmlFile = 'script-plex-options_dialog.xml'
    path = util.ADDON.getAddonInfo('path')
    theme = 'Main'
    res = '1080i'
    width = 1920
    height = 1080

    GROUP_ID = 100
    BUTTON_IDS = (1001, 1002, 1003)

    DEFAULT_ID = 1001

    # The Modern (2027) theme's frame (fitFrame()), in the template's skin pixels: 640 wide; the heading's 66; the message's
    # lines of font10, 28 apart - up to 12, then it scrolls; 20; the answers' 55; 20
    FRAME_GROUP_ID = 200
    FRAME_BACKDROP_ID = 201
    FRAME_SHADOW_ID = 202
    # the answers' grouplist (100) sits in this plain group: Kodi's Python can't fetch a grouplist
    BUTTONS_GROUP_ID = 203
    FRAME_BORDER_ID = 204
    MESSAGE_ID = 300
    FRAME_WIDTH = 640
    HEADING = 66
    LINE_HEIGHT = 28
    # the message box reaches this far past its last line, so a g or y on it keeps its tail
    DESCENDER_ROOM = 4
    MAX_LINES = 12
    GAP = 20
    BUTTONS = 55

    def __init__(self, *args, **kwargs):
        kodigui.BaseDialog.__init__(self, *args, **kwargs)
        self.header = kwargs.get('header')
        self.info = kwargs.get('info')
        self.button0 = kwargs.get('button0')
        self.button1 = kwargs.get('button1')
        self.button2 = kwargs.get('button2')
        self.actionCallback = kwargs.get('action_callback')
        self.buttonChoice = None
        self.select = kwargs.get('select', 0)
        self.delayButtons = kwargs.get('delay_buttons', False)
        self.closeTimeout = kwargs.get('close_timeout', None)
        self._close_timer = None

    def onFirstInit(self):
        self.setProperty('header', self.header)
        self.setProperty('info', self.info)
        self.setProperty('delay_buttons', bool(self.delayButtons) and '1' or '')

        if self.button2:
            self.setProperty('button.2', self.button2)

        if self.button1:
            self.setProperty('button.1', self.button1)

        if self.button0:
            self.setProperty('button.0', self.button0)

        if kodigui.themeShipsTemplates():
            # the Modern (2027) theme's box, tinted, sized and placed before it's shown (initialized)
            menu_colors.apply_palette(self, neutral=False)
            self.fitFrame()
        self.setBoolProperty('initialized', True)

        if not self.delayButtons:
            self.setup_buttons()

        if self.delayButtons:
            Timer(self.delayButtons, self.setup_buttons).start()

        if self.closeTimeout:
            self._close_timer = Timer(self.closeTimeout, self.doClose)
            self._close_timer.start()


    def fitFrame(self):
        """The Modern (2027) theme's box: the message box as tall as the message's lines, the answers under it and the panel and
        shadow round both, centred on the screen. No message (an action's confirm, its heading alone), no message box:
        the answers straight under the heading."""
        if (self.info or '').strip():
            lines = max(1, min(util.wrappedLines(self.info), self.MAX_LINES))
            # the skin's own lines, where they are taller than Inter's
            message = int(math.ceil(lines * skin_fonts.line_height('font10', self.LINE_HEIGHT)))
            gap = self.GAP
        else:
            message = gap = 0
        height = self.HEADING + message + gap + self.BUTTONS + self.GAP
        try:
            msg_h = util.vscale_text_h(message + self.DESCENDER_ROOM)
            self.getControl(self.MESSAGE_ID).setHeight(msg_h if message else 0)
            self.getControl(self.BUTTONS_GROUP_ID).setPosition(util.hscalei(20), util.vscalei(self.HEADING + message + gap))
            self.getControl(self.FRAME_BACKDROP_ID).setHeight(util.vscalei(height))
            self.getControl(self.FRAME_BORDER_ID).setHeight(util.vscalei(height))
            self.getControl(self.FRAME_SHADOW_ID).setHeight(util.vscalei(height + 80))
            self.getControl(self.FRAME_GROUP_ID).setPosition((self.width - util.hscalei(self.FRAME_WIDTH)) // 2,
                                                             (self.height - util.vscalei(height)) // 2)
        except (RuntimeError, SystemError) as e:
            # the template's start, a one-line message, stays
            util.LOG('OptionsDialog: no frame controls to fit: {}', e)

    def setup_buttons(self):
        self.setProperty('enable_buttons', '1')
        if self.delayButtons:
            util.MONITOR.waitForAbort(0.1)
            self.setFocusId(self.BUTTON_IDS[self.select])

    def onAction(self, action):
        controlID = self.getFocusId()
        actionID = action.getId()

        if self.actionCallback:
            res = self.actionCallback(self, actionID, controlID)
            if res:
                return

        kodigui.BaseDialog.onAction(self, action)

    def doClose(self, **kw):
        if self._close_timer and self._close_timer.is_alive():
            self._close_timer.cancel()

        super(OptionsDialog, self).doClose()

    def onClick(self, controlID):
        if controlID in self.BUTTON_IDS:
            self.buttonChoice = self.BUTTON_IDS.index(controlID)
            self.doClose()


class BigOptionsDialog(OptionsDialog):
    xmlFile = 'script-plex-options_dialog_big.xml'


def show(header, info, button0=None, button1=None, button2=None, action_callback=None, dialog_props=None, select=0,
         delay_buttons=None, big=False, close_timeout=None):
    cls = big and BigOptionsDialog or OptionsDialog
    w = cls.open(header=header, info=info, button0=button0, button1=button1, button2=button2, select=select,
                 action_callback=action_callback, dialog_props=dialog_props, delay_buttons=delay_buttons,
                 close_timeout=close_timeout)
    choice = w.buttonChoice
    del w
    util.garbageCollect()
    return choice
