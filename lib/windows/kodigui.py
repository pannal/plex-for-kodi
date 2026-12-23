# -*- coding: utf-8 -*-
from __future__ import absolute_import

import collections
import copy
import functools
import threading
import time
import traceback
import os
import weakref

from kodi_six import xbmc
from kodi_six import xbmcgui
from six.moves import range
from six.moves import zip

from .. import menu_colors
from .. import panel_texture
from . import panel_colors
from .. import util
from ..kodi_util import GLOBAL_PROP_BASE

from plexnet import plexapp

MONITOR = None

# Guards a window's panel colours against its rest timer painting colours since left (BaseFunctions._setPanelCorners())
_PANEL_LOCK = threading.Lock()
# Immutable snapshot of the active screen's 4 panel corner colours for floating dialogs (menu_colors), without holding window refs
_activePanelColors = ()


def activePanelColors():
    """Return the active screen's last panel corner colours as an immutable tuple."""
    with _PANEL_LOCK:
        return _activePanelColors


def setActivePanelColors(values):
    """Record the active screen's panel corner colours (immutable tuple of ARGB strings)."""
    global _activePanelColors
    snapshot = tuple(values or ())
    with _PANEL_LOCK:
        _activePanelColors = snapshot


def _activateDialogPanelColors(dialog, values):
    """Activate a panel-bearing dialog's colours, snapshotting the underlying host's first when unset."""
    global _activePanelColors
    snapshot = tuple(values or ())
    with _PANEL_LOCK:
        if dialog._panelUnder is None:
            dialog._panelUnder = _activePanelColors
        _activePanelColors = snapshot


def clampMenuRect(x, y, width, height, screen_w=1920, screen_h=1080, margin=24):
    """Clamp an anchored floating menu's top-left (x, y) inside the viewport with margin."""
    min_x = util.hxi(margin) if util.NEEDS_H_SCALING else margin
    max_right = util.hxi(screen_w - margin) if util.NEEDS_H_SCALING else (screen_w - margin)
    max_x = max(min_x, max_right - width)
    max_y = max(margin, screen_h - height - margin)
    return (
        max(min_x, min(int(x), int(max_x))),
        max(margin, min(int(y), int(max_y))),
    )


def _controlIsVisible(window, control_id):
    """Return (visible, ctrl) where visible is True/False or None if unavailable."""
    ctrl = None
    try:
        ctrl = window.getControl(control_id)
    except Exception:
        ctrl = None
    if ctrl is not None:
        try:
            vis = ctrl.isVisible()
            if isinstance(vis, bool):
                return vis, ctrl
        except Exception:
            pass
    try:
        cond = xbmc.getCondVisibility('Control.IsVisible({0})'.format(control_id))
        if cond:
            return True, ctrl
    except Exception:
        pass
    return (False, ctrl) if ctrl is not None else (None, None)


def _controlMetric(ctrl, method_name):
    if ctrl is None:
        return None
    try:
        val = getattr(ctrl, method_name)()
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return int(val)
    except Exception:
        pass
    return None


def _controlPosition(ctrl):
    if ctrl is None:
        return None
    try:
        pos = ctrl.getPosition()
        if isinstance(pos, (tuple, list)) and len(pos) >= 2:
            x, y = pos[0], pos[1]
            if (isinstance(x, (int, float)) and not isinstance(x, bool)
                    and isinstance(y, (int, float)) and not isinstance(y, bool)):
                return int(x), int(y)
    except Exception:
        pass
    x = _controlMetric(ctrl, 'getX')
    y = _controlMetric(ctrl, 'getY')
    if x is not None and y is not None:
        return x, y
    return None


def _liveControlWindow(window):
    """Return a fresh xbmcgui.Window(win_id) proxy so getControl() reads live native dimensions.

    Kodi's Window::GetControlById() caches Python Control wrappers in vecControls, freezing
    dwWidth/dwHeight/dwPosX/dwPosY at first lookup. Constructing a temporary xbmcgui.Window(win_id)
    starts with an empty vecControls so getControl() snapshots current native dimensions after
    auto-width controls resize (e.g. library filter labels). Falls back to `window` when `_winID`
    is unavailable or stubbed.
    """
    if isinstance(window, MultiWindow):
        cur = window.__dict__.get('_current')
        if cur is None:
            return window
        window = cur
    win_id = getattr(window, '_winID', None)
    if isinstance(win_id, int) and not isinstance(win_id, bool) and win_id > 0:
        try:
            probe = xbmcgui.Window(win_id)
            if hasattr(probe, 'getControl'):
                return probe
        except Exception:
            pass
    return window


def controlScreenRect(window, control_id, origin=None, siblings=(), itemgap=0,
                      default_width=0, default_height=0, inset_x=0, inset_y=0):
    """Resolve `control_id`'s live screen rect (x, y, width, height) in 1080p skin coords.

    For horizontal grouplists (`siblings` non-empty), sums live rendered widths (+ `itemgap`)
    of visible siblings preceding `control_id` from `origin` (Kodi's CGUIControlGroupList
    offsets children at render time via GfxContext::SetOrigin rather than updating dwPosX).
    For standalone controls, adds `origin` (if given) to `ctrl.getPosition()`.
    Returns None when neither live control metrics nor live sibling visibility is available.
    """
    if window is None:
        return None
    probe = _liveControlWindow(window)
    try:
        target = probe.getControl(control_id)
    except Exception:
        target = None

    if siblings and control_id in siblings:
        if origin is None:
            return None
        ox, oy = util.hxi(origin[0]), int(origin[1])
        scaled_gap = util.hscalei(itemgap)
        scaled_def_w = util.hscalei(default_width)
        scaled_inset_x = util.hscalei(inset_x)
        x = ox
        has_live = target is not None and (
            _controlMetric(target, 'getWidth') is not None
            or _controlMetric(target, 'getHeight') is not None
            or isinstance(_controlIsVisible(probe, control_id)[0], bool)
        )
        for sid in siblings:
            if sid == control_id:
                break
            vis, sib = _controlIsVisible(probe, sid)
            if vis is not None:
                has_live = True
            if not vis:
                continue
            w = _controlMetric(sib, 'getWidth')
            if w is None or w <= 0:
                w = scaled_def_w
            if w > 0:
                x += w + scaled_gap
        if not has_live:
            return None
        w = _controlMetric(target, 'getWidth')
        if w is None or w <= 0:
            w = scaled_def_w
        h = int(default_height) if default_height else (_controlMetric(target, 'getHeight') or 0)
        return (x + scaled_inset_x, oy + int(inset_y), w, h)

    pos = _controlPosition(target)
    if pos is None:
        return None
    ox, oy = (util.hxi(origin[0]), int(origin[1])) if origin is not None else (0, 0)
    scaled_def_w = util.hscalei(default_width)
    scaled_inset_x = util.hscalei(inset_x)
    w = _controlMetric(target, 'getWidth')
    if w is None or w <= 0:
        w = scaled_def_w
    h = int(default_height) if default_height else (_controlMetric(target, 'getHeight') or 0)
    return (ox + pos[0] + scaled_inset_x, oy + pos[1] + int(inset_y), w, h)


def _scaleFallbackAnchor(fallback):
    if fallback is None or not util.NEEDS_H_SCALING:
        return fallback
    if len(fallback) >= 3:
        return (util.hxi(fallback[0]), fallback[1], fallback[2])
    return (util.hxi(fallback[0]), fallback[1])


def anchorBelowControl(window, control_id, offset_x=0, offset_y=8, align='top-left',
                       origin=None, siblings=(), itemgap=0,
                       default_width=0, default_height=0, inset_x=0, inset_y=0,
                       fallback=None):
    """Return a viewport-clamped (x, y, align) anchor positioned directly below `control_id`."""
    rect = controlScreenRect(
        window, control_id, origin=origin, siblings=siblings, itemgap=itemgap,
        default_width=default_width, default_height=default_height,
        inset_x=inset_x, inset_y=inset_y,
    )
    if rect is None:
        return _scaleFallbackAnchor(fallback)
    x, y, w, h = rect
    dx = util.hscalei(offset_x)
    ax = (x + w + dx) if align.endswith('right') else (x + dx)
    ay = y + h + util.vscalei(offset_y)
    cx, cy = clampMenuRect(ax, ay, 0, 0)
    return (cx, cy, align)


def anchorAboveControl(window, control_id, offset_x=0, offset_y=8, align='bottom-left',
                       origin=None, siblings=(), itemgap=0,
                       default_width=0, default_height=0, inset_x=0, inset_y=0,
                       fallback=None):
    """Return a viewport-clamped (x, y, align) anchor positioned directly above `control_id`."""
    rect = controlScreenRect(
        window, control_id, origin=origin, siblings=siblings, itemgap=itemgap,
        default_width=default_width, default_height=default_height,
        inset_x=inset_x, inset_y=inset_y,
    )
    if rect is None:
        return _scaleFallbackAnchor(fallback)
    x, y, w, _h = rect
    dx = util.hscalei(offset_x)
    ax = (x + w + dx) if align.endswith('right') else (x + dx)
    ay = y - util.vscalei(offset_y)
    cx, cy = clampMenuRect(ax, ay, 0, 0)
    return (cx, cy, align)


def _panelRested(ref, values):
    """The panel for values, on the rest timer's thread, unless the colours have moved on since or the window has gone.
    Where the dither is baked in, the small texture crossfades in first and the bake follows once that fade is over: a
    crossfade between two bakes reads both full-screen images on every frame, which on a 4K Mali-G52 cost a tenth of the
    frame rate on a slow scroll (2026-12-03). The bake's own fade is over the same colours: only the grain fades in.
    The bake (0.1 s) holds no window, so one closed meanwhile goes the moment it is dropped (_startPanelTimer())."""
    window = ref()
    if window is None or not window._paintRested(values):
        return
    del window
    started = time.time()
    baked = panel_texture.bake(values)
    window = ref()
    if baked and window is not None:
        window._fadeInBake(values, baked, started)


def _panelBakeFadedIn(ref, values, baked):
    window = ref()
    if window is not None:
        window._bakeFadedIn(values, baked)


def themeShipsTemplates():
    """Whether the active theme or a parent supplies its own window templates."""
    from ..templating.context import TEMPLATE_CONTEXTS, theme_lineage
    theme = util.getSetting('theme', util.DEF_THEME)
    root = os.path.join(util.translatePath(util.ADDON.getAddonInfo('path')), 'resources', 'skins', 'Main',
                        '1080i', 'templates', 'themes')
    return any(os.path.isdir(os.path.join(root, name)) for name in theme_lineage(theme, TEMPLATE_CONTEXTS['themes']))


def forwardSelectDialogAction(action):
    # A playback overlay opened after Kodi's chooser can receive its remote input.
    if not xbmc.getCondVisibility('Window.IsActive(selectdialog)'):
        return False

    command = {
        xbmcgui.ACTION_MOVE_UP: 'Up',
        xbmcgui.ACTION_MOVE_DOWN: 'Down',
        xbmcgui.ACTION_MOVE_LEFT: 'Right',  # Preserve the seek dialog's horizontal navigation.
        xbmcgui.ACTION_MOVE_RIGHT: 'Left',
        xbmcgui.ACTION_SELECT_ITEM: 'Select',
        xbmcgui.ACTION_PREVIOUS_MENU: 'Back',
        xbmcgui.ACTION_NAV_BACK: 'Back',
    }.get(action.getId())
    if command is None:
        return False
    xbmc.executebuiltin('Action({0},selectdialog)'.format(command))
    return True


class BaseFunctions(object):
    xmlFile = ''
    path = ''
    theme = ''
    res = '720p'
    width = 1280
    height = 720

    usesGenerate = False
    lastWinID = None
    lastDialogID = None

    # the Modern (2027) theme's colour panel (hasPanel()), on windows and dialogs alike, rebound per one as it's found and
    # painted
    _hasPanel = None
    _panelColors = ('', '', '', '')
    _panelTexture = ''
    _panelTimer = None
    # The colour panel holds while the focus moves, and changes once the focus has rested this long (seconds)
    PANEL_REST = 0.3
    # The panel's own crossfade, its <fadetime> (includes/background_panel.xml.tpl), in seconds
    PANEL_FADE = 0.2

    PANEL_TEXTURE_CONTROLS = (2109,)
    _panelControlID = PANEL_TEXTURE_CONTROLS[0]
    PANEL_CORNERS = ('topLeft', 'topRight', 'bottomLeft', 'bottomRight')
    # The Modern (2027) theme's colour panel for a screen with no item colours of its own: mostly black, top left and bottom
    # right lifted a touch with a faint cool cast (setNeutralPanel())
    NEUTRAL_PANEL_CORNERS = {'topLeft': 'FF2C2C31', 'topRight': 'FF080808',
                             'bottomLeft': 'FF080808', 'bottomRight': 'FF222226'}

    def hasPanel(self):
        """Whether this window's template draws the colour panel under sharp hero art (the Modern (2027) theme) rather than
        PM4K's blurred full-screen background. Known once the window has loaded."""
        if self._hasPanel is None:
            if not getattr(self, 'started', False):
                return False
            self._hasPanel = False
            if themeShipsTemplates():
                for control_id in self.PANEL_TEXTURE_CONTROLS:
                    try:
                        self.getControl(control_id)
                    except (RuntimeError, AttributeError):
                        continue
                    self._panelControlID = control_id
                    self._hasPanel = True
                    break
        return self._hasPanel

    def updatePanelFrom(self, ds):
        """The colour panel from ds alone, for a screen that shows no hero art: the server's corner colours for its
        art (panel_colors.coloursFor(): an episode's season's, an album's cover's), or a stand-in hashed from the
        item when it has none."""
        if util.addonSettings.dynamicBackgrounds and ds is not None:
            self._setPanelCorners(util.backgroundPanelCorners(panel_colors.coloursFor(ds),
                                                              seed=ds.get('ratingKey') or ds.get('title')))

    def setNeutralPanel(self):
        """NEUTRAL_PANEL_CORNERS in the colour panel: for a screen with no item to take colours from."""
        if util.addonSettings.dynamicBackgrounds:
            self._setPanelCorners(self.NEUTRAL_PANEL_CORNERS)

    def _setPanelCorners(self, corners):
        """The colour panel for these corner colours: one texture drawn from them (lib/panel_texture.py), which
        crossfades from the last one by itself (its <fadetime>). The first colours, and none, show at once; later ones
        once the focus has rested (PANEL_REST), so the panel changes and crossfades once per stop, not on every move.
        Where the dither is baked in (panel_texture.BAKE), the bake follows once the small texture has crossfaded in
        (_panelRested())."""
        if getattr(self, 'started', False) and not self.hasPanel():
            return
        global _activePanelColors
        values = tuple(corners.get(corner, '') for corner in self.PANEL_CORNERS)
        update_active = not getattr(self, '_closing', False)
        if update_active and getattr(self, 'started', False):
            win_id = getattr(self, '_winID', None)
            # a dialog's _winID is the dialog ID it opened with (BaseDialog._onInit()), a window's its window ID
            if isinstance(self, xbmcgui.WindowXMLDialog):
                current = xbmcgui.getCurrentWindowDialogId()
            else:
                current = xbmcgui.getCurrentWindowId()
                if xbmcgui.getCurrentWindowDialogId() not in (0, 9999):
                    update_active = False
            if update_active and win_id and current != win_id:
                update_active = False
        with _PANEL_LOCK:
            if update_active:
                if isinstance(self, BaseDialog) and self._panelUnder is None:
                    # the screen beneath's colours, back once this dialog closes (BaseDialog.doClose())
                    self._panelUnder = _activePanelColors
                _activePanelColors = values
            if values == self._panelColors:
                return
            first = not self._panelTexture
            self._panelColors = values
            if self._panelTimer is not None:
                self._panelTimer.cancel()
                self._panelTimer = None
            if first or not any(values):
                self._paintPanelTexture(panel_texture.textureFor(values))
                if any(values) and panel_texture.mode() == panel_texture.BAKE:
                    self._restPanel(values, 0)
            else:
                self._restPanel(values, self.PANEL_REST)
        if (
            getattr(self, 'started', False)
            and not getattr(self, '_closing', False)
            and self._panelColors == values
        ):
            menu_colors.publishWindowPalette(self, corners=values, publish_global=update_active)

    def _restPanel(self, values, delay):
        self._startPanelTimer(delay, _panelRested, values)

    def _startPanelTimer(self, delay, step, *args):
        """step(a weak reference to this window, *args) on a timer thread after delay. Weak, as the window keeps the
        timer (_panelTimer): a timer holding the window too made a cycle only a full collection frees, long after the
        window closed, and Kodi leaves a Python window only once the object is freed. The library's grid then went
        after its background had, and Kodi fell back to its own Home with the add-on still running (2026-12-03)."""
        timer = threading.Timer(delay, step, (weakref.ref(self),) + args)
        timer.daemon = True
        self._panelTimer = timer
        timer.start()

    def _paintRested(self, values):
        """The small texture for values once the focus has rested (_panelRested()), unless the colours have moved on
        since. Whether the bake follows."""
        if values != self._panelColors:
            return False
        with _PANEL_LOCK:
            if values != self._panelColors:
                return False
            small = panel_texture.textureFor(values)
            if small != self._panelTexture:  # the first colours' is already fading in
                self._paintPanelTexture(small)
        return panel_texture.mode() == panel_texture.BAKE

    def _fadeInBake(self, values, baked, started):
        """The bake for values once its small texture has crossfaded in (PANEL_FADE from started), unless the colours
        have moved on since."""
        with _PANEL_LOCK:
            if values == self._panelColors:
                self._startPanelTimer(max(0.0, self.PANEL_FADE - (time.time() - started)), _panelBakeFadedIn,
                                      values, baked)

    def _bakeFadedIn(self, values, baked):
        """The bake for values, once its small texture has crossfaded in, unless the colours have moved on since."""
        with _PANEL_LOCK:
            if values == self._panelColors:
                self._paintPanelTexture(baked)

    def _paintPanelTexture(self, path=None):
        """The colour panel's texture straight onto its image with setImage(), not through
        $INFO[Window.Property(...)]: Kodi resolves that against the topmost modal dialog while one is open, so every
        dialog would lose the panel. '' clears it, showing the window's own colour. Not through Kodi's texture
        cache: each set of colours is its own file. path: None repaints the remembered one."""
        if path is not None:
            self._panelTexture = path
            panel_texture.showing(self, path)
        elif not self._panelTexture:
            return
        if not self.hasPanel():
            return  # not loaded yet (repaintPanel() at first init), or PM4K's template
        try:
            self.getControl(self._panelControlID).setImage(self._panelTexture, False)
        except (RuntimeError, TypeError):
            pass  # The window may have closed since hasPanel() checked its control.

    def repaintPanel(self):
        """The colour panel's texture again, once the window's controls exist."""
        self._paintPanelTexture()

    def __init__(self):
        self.isOpen = True

    def onWindowFocus(self):
        # Not automatically called. Can be used by an external window manager
        pass

    def onClosed(self):
        pass

    def _releaseLastWinID(self):
        pass

    @classmethod
    def open(cls, **kwargs):
        path = cls.path
        aggressive = kwargs.pop('aggressive', False)
        if os.getenv("INSTALLATION_DIR_AVOID_WRITE"):
            path = util.PROFILE
        window = cls(cls.xmlFile, path, cls.theme, cls.res, **kwargs)
        window.modal(aggressive=aggressive)
        return window

    @classmethod
    def create(cls, show=True, **kwargs):
        # Use the user addon data directory in installations where the extension installation directory is not writable
        path = cls.path
        if os.getenv("INSTALLATION_DIR_AVOID_WRITE"):
            path = util.PROFILE
        window = cls(cls.xmlFile, path, cls.theme, cls.res, **kwargs)

        if show:
            window.show()
            if xbmcgui.getCurrentWindowId() < 13000:
                window.isOpen = False
                return window

        window.isOpen = xbmcgui.getCurrentWindowId() >= 13000
        return window

    def modal(self, aggressive=False):
        self.isOpen = True
        try:
            self.doModal(aggressive=aggressive)
        except SystemExit:
            pass
        self.onClosed()
        self._releaseLastWinID()
        self.isOpen = False

    def activate(self):
        if not self._winID:
            self._winID = xbmcgui.getCurrentWindowId()
        xbmc.executebuiltin('ReplaceWindow({0})'.format(self._winID))

    def mouseXTrans(self, val):
        return int((val / self.getWidth()) * self.width)

    def mouseYTrans(self, val):
        return int((val / self.getHeight()) * self.height)

    def closing(self):
        return self._closing

    @classmethod
    def generate(self):
        return None

    def setProperties(self, prop_list, val_list_or_val):
        if isinstance(val_list_or_val, list) or isinstance(val_list_or_val, tuple):
            val_list = val_list_or_val
        else:
            val_list = [val_list_or_val] * len(prop_list)

        for prop, val in zip(prop_list, val_list):
            self.setProperty(prop, val)

    def propertyContext(self, prop, val='1'):
        return WindowProperty(self, prop, val)

    def setBoolProperty(self, key, boolean):
        self.setProperty(key, boolean and '1' or '')

    def getBoolProperty(self, key):
        return self.getProperty(key) == '1'

    def waitForVisibility(self, control):
        return waitForVisibility(control)

    def waitAndSetFocus(self, control):
        self.waitForVisibility(control)
        self.setFocusId(control)


LAST_BG_URL = None
BG_NA = "script.plex/home/background-fallback_black.png"


DIALOG_DIM_HELD = False


def holdDialogDim():
    """Keep the pickers' dim on the screen (the Modern (2027) theme's includes/dialog_gap_dim.xml.tpl) while a dialog closes for
    another to follow - a menu's action that confirms first, say. Released by the next window or dialog's init, and by
    releaseDialogDim() once the action's done."""
    global DIALOG_DIM_HELD
    DIALOG_DIM_HELD = True
    util.setGlobalProperty('dialog_dim', '1')


def releaseDialogDim():
    global DIALOG_DIM_HELD
    if DIALOG_DIM_HELD:
        DIALOG_DIM_HELD = False
        util.setGlobalProperty('dialog_dim', '')


def applyCarriedProps(window, props):
    """Properties carried into a new window or dialog (window_props/dialog_props) go to it and to the window on screen
    underneath: Home's hub-row labels (carriedProps) must survive on the window beneath a dialog."""
    under = xbmcgui.Window(xbmcgui.getCurrentWindowId())
    for key, value in props.items():
        under.setProperty(key, value)
        window.setProperty(key, value)


# A remote button mapped to a builtin (the power key's ShutDown(), say) reaches the top window as
# this action before Kodi runs the builtin itself, on its main thread (CApplication::OnAction()).
ACTION_BUILT_IN_FUNCTION = getattr(xbmcgui, 'ACTION_BUILT_IN_FUNCTION', 122)


def _matchesHomeButton(action):
    mapped = util.HOME_BUTTON_MAPPED
    if mapped is None:
        return False
    getButtonCode = getattr(action, 'getButtonCode', None)
    if getButtonCode is None:
        return False
    try:
        return getButtonCode() == int(mapped)
    except (TypeError, ValueError):
        return False


def _skippingBuiltins(onAction):
    """onAction, minus builtin actions (_WindowType.__new__(), MultiWindowView). Live-caught 2026-10-03 on
    the AM6B: the power key on an Episodes screen froze Kodi. Its onAction() asked the episode list
    for its selection while Kodi was running the suspend, and the two waited on each other - the
    list call holds the GIL while it waits for Kodi's main thread (a control from getControl() has
    no language hook, so nothing releases it: Kodi's PythonSwig.cpp.template sets one up for
    constructors and module functions only), and Kodi's main thread waited for the GIL. Kodi
    handles a builtin itself, and none of our windows act on one, except a user's mapped Home
    button (e.g. RunScript(pm4k_home.py)), whose exact button code is checked first."""
    @functools.wraps(onAction)
    def onActionSkippingBuiltins(self, action):
        if (isinstance(self, XMLBase)
                and not getattr(self, '_ignoreInput', False)
                and not getattr(self, '_shuttingDown', False)
                and not getattr(self, '_skipNextAction', False)
                and not getattr(self, 'movingSection', None)
                and not getattr(self, 'changingServer', False)
                and XMLBase.goHomeAction(self, action)):
            return
        # getattr: our own code passes a bare action ID now and then (EpisodesWindow)
        getId = getattr(action, 'getId', None)
        if getId is not None and getId() == ACTION_BUILT_IN_FUNCTION:
            return
        return onAction(self, action)
    onActionSkippingBuiltins._skipsBuiltins = True
    return onActionSkippingBuiltins


def _needsBuiltinSkip(onAction):
    return onAction is not None and not getattr(onAction, '_skipsBuiltins', False)


class _WindowType(type(xbmcgui.WindowXML)):
    """XMLBase's metaclass: every window's own onAction skips builtin actions - see
    _skippingBuiltins(). One inherited from a class that isn't a window (a mixin listed first, like
    MultiWindowView) has to be wrapped where it's defined; an unwrapped one fails at import.

    It's wrapped while the class is built, never set on it afterwards. Kodi 22's xbmcgui is built
    by stock SWIG, and the window types' metatype (SWIG's SwigPyObjectType, which this subclasses
    there; plain type on Kodi 21) refuses any class attribute set after the class exists: "cannot
    modify read-only attribute 'lib.windows.kodigui.BaseWindow.onAction'", and the add-on didn't
    start at all (reported 2026-10-16 on CoreELEC, Kodi 22.0 RC1)."""

    def __new__(mcs, name, bases, namespace, **kwargs):
        onAction = namespace.get('onAction')
        if _needsBuiltinSkip(onAction):
            namespace['onAction'] = _skippingBuiltins(onAction)
        cls = super(_WindowType, mcs).__new__(mcs, name, bases, namespace, **kwargs)
        if _needsBuiltinSkip(getattr(cls, 'onAction', None)):
            raise TypeError('{0}.onAction comes from a class that is not a window; wrap it with '
                            '_skippingBuiltins() where it is defined'.format(name))
        return cls


class XMLBase(object, metaclass=_WindowType):
    defer_init = False
    defer_init_time = 0.25

    # A hidden list in base.xml.tpl, given one item at a window's first init. On stock Kodi 21 a skin reload (a skin
    # update, or a manual reload) rebuilds our open windows' controls from the XML without telling us - no
    # GUI.OnSkinLoaded before Kodi 22 - and re-inits the active one: its lists come back empty and every control
    # object we hold is freed, so the next one we touch crashes Kodi. The marker coming back empty is how we notice.
    SKIN_RELOAD_MARKER_ID = 667

    def onInit(self, count=0):
        if self.started and not count and self._controlsRebuilt():
            # before anything below touches a control: restart, as for the monitor's reload notice
            from . import windowutils
            windowutils.restartAfterSkinReload('{0} rebuilt'.format(type(self).__name__))
            return
        if not self.started:
            if self.defer_init:
                util.DEBUG_LOG("Kodigui: Deferring init of {} for {}s", self, self.defer_init_time)
                util.MONITOR.waitForAbort(self.defer_init_time)
            try:
                self.getControl(666)
            except RuntimeError as e:
                if e.args and "Non-Existent Control" in e.args[0]:
                    if count < 8:
                        # retry
                        xbmc.sleep(250)
                        return self.onInit(count=count+1)

                    util.ERROR("Possibly broken XML file: {}, triggering recompilation.".format(self.xmlFile))
                    util.showNotification("Recompiling templates", time_ms=1000,
                                          header="Possibly broken XML file(s)")

                    try:
                        if xbmc.Player().isPlaying():
                            try:
                                xbmc.Player().stop()
                            except:
                                pass

                        tries = 0
                        while xbmc.Player().isPlaying() and tries < util.MONITOR.waitAmount(5):
                            util.MONITOR.waitFor()
                            tries += 1
                    except:
                        pass

                    xbmc.sleep(1000)

                    if self.__class__.__name__ == "HomeWindow":
                        try:
                            self._errored = True
                            self.closeWRecompileTpls()
                        except Exception:
                            pass
                    elif self.__class__.__name__ == "BackgroundWindow":
                        try:
                            self._errored = True
                            self.doClose()
                        except Exception:
                            pass
                    else:
                        try:
                            self._errored = True
                            self.doClose()
                        finally:
                            from . import windowutils
                            windowutils.HOME.closeWRecompileTpls()
                    return
                raise
            self._markControls()
        self._onInit()

    def _markControls(self):
        try:
            self.getControl(self.SKIN_RELOAD_MARKER_ID).addItem(xbmcgui.ListItem())
            self._marked = True
        except RuntimeError:
            # compiled before the marker existed: no check for this window
            self._marked = False

    def _controlsRebuilt(self):
        # Kodi's own count, never self.getControl(): Kodi hands back the control object cached on the first call,
        # which the reload freed. Container() reads the topmost window or dialog; one without the marker gives ''.
        if not getattr(self, '_marked', False):
            return False
        # only when that topmost one is this window: one re-inited under another (the background window at startup,
        # Home on top and not yet marked) would read the other's
        if isinstance(self, xbmcgui.WindowXMLDialog):
            if xbmcgui.getCurrentWindowDialogId() != self._winID:
                return False
        elif xbmcgui.getCurrentWindowId() != self._winID or xbmcgui.getCurrentWindowDialogId() != 9999:
            return False
        return xbmc.getInfoLabel('Container({0}).NumItems'.format(self.SKIN_RELOAD_MARKER_ID)) == '0'

    def goHomeAction(self, action):
        if _matchesHomeButton(action) and hasattr(self, "goHome"):
            util.DEBUG_LOG("Kodigui: Going home action")
            self.goHome(with_root=True)
            return True
        return


class BaseWindow(XMLBase, xbmcgui.WindowXML, BaseFunctions):
    __slots__ = ("_closing", "_winID", "_parentWinID", "started", "finishedInit", "dialogProps", "isOpen", "_errored",
                 "_closeSignalled")
    supportsAutoPlay = False
    # Home and the background window are the stack's roots: they record no parent to restore
    isRootWindow = False

    # the Modern (2027) theme's hero art as last written (windowSetBackground())
    _bgURL = None
    _headerArt = None
    _headerAppearance = (None, None, None)

    def __init__(self, *args, **kwargs):
        BaseFunctions.__init__(self)
        self._closing = False
        self._errored = False
        self._closeSignalled = False
        self._winID = None
        self._parentWinID = None
        self.started = False
        self.finishedInit = False
        self.dialogProps = kwargs.get("dialog_props", None)

        carryProps = kwargs.get("window_props", None)
        if carryProps:
            applyCarriedProps(self, carryProps)
        self.setBoolProperty('is_plextuary', util.SKIN_PLEXTUARY)
        if themeShipsTemplates():
            menu_colors.apply_palette(
                self,
                neutral=False,
                publish_global=not bool(util.getGlobalProperty('menu.surface')),
            )

    def onCloseSignal(self, *args, **kwargs):
        self._closeSignalled = True
        self.doClose(force=True)

    def _onInit(self):
        global LAST_BG_URL
        prevWinID = BaseFunctions.lastWinID
        self._winID = xbmcgui.getCurrentWindowId()
        if (not self.started and getattr(self, '_parentWinID', None) is None
                and prevWinID and prevWinID > 13000 and prevWinID != self._winID
                and not self.isRootWindow):
            self._parentWinID = prevWinID
        BaseFunctions.lastWinID = self._winID
        self.setProperty('use_solid_background', util.useSolidBackground and '1' or '')
        if util.useSolidBackground:
            bgColour = util.addonSettings.backgroundColour if util.addonSettings.backgroundColour != "-" \
                else "ff000000"

            if util.addonSettings.customBackgroundColour:
                try:
                    cbgColour = util.addonSettings.customBackgroundColour.strip("#").strip().lower()
                    cbgclen = len(cbgColour)
                    if cbgclen < 6 or cbgclen > 8:
                        # invalid color
                        util.LOG("Invalid custom background colour: {}".format(util.addonSettings.customBackgroundColour))
                    else:
                        if cbgclen == 6:
                            cbgColour = "ff{}".format(cbgColour)
                        bgColour = cbgColour
                except:
                    pass

            self.setProperty('background_colour', "0x%s" % bgColour.lower())
            self.setProperty('background_colour_opaque', "0x%s" % bgColour.lower())
        else:
            # set background color to 0 to avoid kodi UI BG clearing, improves performance
            if util.addonSettings.dbgCrossfade:
                self.setProperty('background_colour', "0x00000000")
            else:
                self.setProperty('background_colour', "0xff111111")
            self.setProperty('background_colour_opaque', "0xff111111")

        self.setBoolProperty('use_bg_fallback', util.addonSettings.useBgFallback)
        self.setBoolProperty('dynamic_backgrounds', util.addonSettings.dynamicBackgrounds)

        try:
            no_dialog = xbmcgui.getCurrentWindowDialogId() in (0, 9999)
            if self.started:
                if self._panelColors and any(self._panelColors) and no_dialog:
                    setActivePanelColors(self._panelColors)
                if self.hasPanel():
                    menu_colors.publishWindowPalette(self, corners=self._panelColors, publish_global=no_dialog)
                if hasattr(self, "onReInit"):
                    self.onReInit()
            else:
                self.started = True
                # the colour panel, now there's a control to paint; PM4K's background carries over from the last screen
                self.repaintPanel()
                if self.hasPanel():
                    menu_colors.publishWindowPalette(self, corners=self._panelColors, publish_global=no_dialog)
                if LAST_BG_URL and not self.hasPanel():
                    self.windowSetBackground(LAST_BG_URL)

                if not self.isRootWindow:
                    plexapp.util.APP.on('close.windows', self.onCloseSignal)

                # a menu's action opened this: see holdDialogDim()
                releaseDialogDim()

                if hasattr(self, "onFirstInit"):
                    self.onFirstInit()
                self.finishedInit = True
            util.setGlobalProperty('active_window', self.__class__.__name__)

        except util.NoDataException:
            self.exitCommand = "NODATA"
            self.doClose()

    def handleBack(self):
        """Back handled within the screen (a row reset, the extras retracting): True when it was, else Back leaves."""
        return False

    def onAction(self, action):
        if XMLBase.goHomeAction(self, action):
            return
        xbmcgui.WindowXML.onAction(self, action)

    def onReInit(self):
        pass

    def doAutoPlay(self, blind=False):
        pass

    def onBlindClose(self):
        pass

    def waitForOpen(self, base_win_id=None):
        def not_open():
            return (not base_win_id and not self.isOpen) or (base_win_id and xbmcgui.getCurrentWindowId() < base_win_id)

        if not not_open():
            util.DEBUG_LOG("Window {} opened: {}", self, self.isOpen)
            return True

        tries = 0
        while not_open() and tries < util.MONITOR.waitAmount(120, interval=1.0):
            if tries == 0:
                util.LOG("Couldn't open window {}, other dialog open? Retrying for 120s. ({}, {}, {})", self, base_win_id, xbmcgui.getCurrentWindowId(), self.isOpen)
            if util.MONITOR.abortRequested():
                util.LOG("Couldn't open window {}, abort requested ({}, {}, {})", self, base_win_id, xbmcgui.getCurrentWindowId(), self.isOpen)
                break
            self.show()
            if not not_open():
                break
            if not self.isOpen:
                tries += 1
                util.MONITOR.waitFor(1.0)
            else:
                break

        util.DEBUG_LOG("Window {} opened: {}", self, self.isOpen)

        return self.isOpen

    def setProperty(self, key, value):
        if getattr(self, '_closing', False):
            return

        # Written to this window only. A second write through xbmcgui.Window(self._winID) made three GUI-locked calls
        # of one, and before the window was open _winID fell back to whichever window was on screen, which then got it
        # instead. getProperty() already reads from this window.
        try:
            xbmcgui.WindowXML.setProperty(self, key, value)
        except RuntimeError:
            util.DEBUG_LOG('kodigui.BaseWindow.setProperty: Missing window ({}) ({})', getattr(self, '_winID', None), key)

    def setCondFocusId(self, focus):
        if self.getFocusId() != focus:
            self.setFocusId(focus)

    def updateBackgroundFrom(self, ds):
        if not util.addonSettings.dynamicBackgrounds or ds is None:
            return
        if self.hasPanel():
            # `ds is not None`: a playlist not yet opened is falsy (no items) and still has its panel
            self.updatePanelFrom(ds)
            return self.windowSetBackground(self.heroArtFor(ds))
        if ds:
            return self.windowSetBackground(util.backgroundFromArt(ds.get('art', ds.get('parentArt', ds.get('grandparentArt', None))), width=self.width, height=self.height))

    # the hero art: a plain 16:9 transcode, sharp and at full strength; the box crops it in the skin
    HERO_ART_SIZE = (1280, 720)
    # Plex's own Various Artists entry - the same guid on every server, unlike its ratingKey
    VARIOUS_ARTISTS_GUID = 'plex://artist/5d07bbfc403c6402904a5ec9'

    def heroArtFor(self, ds):
        """The hero art's URL for ds: the first of its own, its parent's and its grandparent's art, or '' for none.
        Checked one at a time: PlexObject.get() wraps a missing key's default in a PlexValue, and PlexValue(None)
        is the truthy string "None"."""
        art = None
        hide_ep_art = (
            getattr(ds, 'TYPE', None) == 'episode'
            and getattr(self, 'noImages', False)
            and hasattr(self, 'spoilerCovered')
            and self.spoilerCovered(ds)
        )
        keys = ('grandparentArt', 'parentArt') if hide_ep_art else ('art', 'parentArt', 'grandparentArt')
        for key in keys:
            candidate = ds.get(key)
            if candidate:
                art = candidate
                break
        if art and self._borrowsVariousArtistsArt(ds, art):
            art = None
        return util.backgroundFromArt(art, width=self.HERO_ART_SIZE[0], height=self.HERO_ART_SIZE[1], blur=0,
                                      opacity=100) or ''

    def _borrowsVariousArtistsArt(self, ds, art):
        """Whether art is the Various Artists entry's own background, handed down to one of its albums or tracks: a
        collage of compilation covers, which reads as noise behind any one album, so those show the panel alone. An
        album or track without a background of its own gets the artist's in its own art field, so the path's
        metadata id tells the two apart."""
        for guid_key, key_key in (('parentGuid', 'parentRatingKey'), ('grandparentGuid', 'grandparentRatingKey')):
            if ds.get(guid_key) == self.VARIOUS_ARTISTS_GUID:
                return str(art).startswith('/library/metadata/{0}/'.format(ds.get(key_key)))
        return False

    def setupArtworkHeader(self, cache_dir=None):
        from . import header_art
        if util.useSolidBackground:
            solid = self.getProperty('background_colour').lower()
            rgb = solid[4:] if solid.startswith('0xff') else ''
            self.setProperty('clock.solid_ink', header_art.solidInk(rgb))
        else:
            self._headerArt = header_art.HeaderArtSampler(self._showHeaderArt, util.vscale(1, 5), cache_dir)

    def _setHeaderInk(self, appearance):
        for key, old, new in zip(('clock.ink', 'wordmark.ink', 'header.tint'), self._headerAppearance, appearance):
            if old != new:
                if key == 'header.tint' and new:
                    self.setProperty('header.tint.texture', new)
                self.setProperty(key, new)
        self._headerAppearance = appearance

    def _showHeaderArt(self, art, appearance):
        self._setHeaderInk(appearance)
        self._setHeroBackground(art)

    def _setHeroBackground(self, value):
        if self._bgURL != value:
            self.setProperty('background', value)
            self._bgURL = value

    def windowSetBackground(self, value):
        if self.hasPanel():
            value = value or ''
            if self._headerArt is None:
                self._setHeroBackground(value)
            else:
                self._headerArt.select(value)
            return value

        if not util.addonSettings.dbgCrossfade:
            if not value:
                return
            self.setProperty("background_static", value)
            return value

        global LAST_BG_URL

        if not value:
            bg = LAST_BG_URL or BG_NA
            self.setProperty("background_static", bg)
            self.setProperty("background", BG_NA)
            LAST_BG_URL = BG_NA
            return BG_NA

        cur1 = self.getProperty('background')
        if not cur1:
            self.setProperty("background_static", value)
            self.setProperty("background", value)

        elif LAST_BG_URL != value:
            self.setProperty("background_static", LAST_BG_URL)
            self.setProperty("background", value)

        LAST_BG_URL = value
        return value

    def _parentRestoreTarget(self):
        if self.isRootWindow:
            return None
        from . import windowutils
        home = windowutils.HOME
        win_id = getattr(self, '_winID', None)
        home_id = (
            home._winID
            if (home and not getattr(home, '_closing', False)
                and getattr(home, '_winID', None) and home._winID > 13000 and home._winID != win_id)
            else None
        )
        parent_id = getattr(self, '_parentWinID', None)
        if parent_id and parent_id > 13000 and parent_id != win_id:
            if home and getattr(home, '_winID', None) == parent_id and getattr(home, '_closing', False):
                return None
            parent_xml = xbmc.getInfoLabel('Window({}).Property(xmlfile)'.format(parent_id))
            if parent_xml.endswith('script-plex-background.xml'):
                parent_id = None
            elif not parent_xml and home_id and parent_id != home_id:
                home_xml = xbmc.getInfoLabel('Window({}).Property(xmlfile)'.format(home_id))
                if home_xml:
                    parent_id = None
            if parent_id:
                return parent_id
        return home_id

    def _releaseLastWinID(self):
        win_id = getattr(self, '_winID', None)
        if win_id and BaseFunctions.lastWinID == win_id:
            target = self._parentRestoreTarget()
            if target:
                BaseFunctions.lastWinID = target

    def _restoreParentIfLost(self, was_active):
        if not was_active or getattr(self, '_closeSignalled', False):
            return
        if (getattr(self, 'exitCommand', None) or '').startswith('HOME'):
            return
        if xbmcgui.getCurrentWindowId() != 10000:
            return
        target = self._parentRestoreTarget()
        if not target:
            return
        from . import windowutils
        home = windowutils.HOME
        if home and not getattr(home, '_closing', False) and getattr(home, '_winID', None) == target:
            home.show()
        else:
            xbmc.executebuiltin('ReplaceWindow({0})'.format(target))

    def doClose(self, **kw):
        force = kw.get('force', True)
        plexapp.util.APP.off('close.windows', self.onCloseSignal)
        util.DEBUG_LOG("{}: doClose called, force: {}", self.__class__.__name__, force)
        if not self.isOpen and not force:
            return
        win_id = getattr(self, '_winID', None)
        was_active = bool(win_id and xbmcgui.getCurrentWindowId() == win_id)
        self._closing = True
        if self._headerArt is not None:
            self._headerArt.close()
        self.isOpen = False
        self._releaseLastWinID()
        self.close()
        if not isinstance(self, ControlledBase):
            self._restoreParentIfLost(was_active)

    def show(self, aggressive=False):
        self._closing = False
        # can we activate?
        ct = 0
        while xbmcgui.getCurrentWindowDialogId() > 9999 and ct < util.MONITOR.waitAmount(2):
            util.MONITOR.waitFor()
            ct += 1

        lastWinID = BaseFunctions.lastWinID
        if (getattr(self, '_parentWinID', None) is None and lastWinID and lastWinID > 13000
                and lastWinID != getattr(self, '_winID', None)
                and not self.isRootWindow):
            self._parentWinID = lastWinID

        #self.isOpen = True
        xbmcgui.WindowXML.show(self)

        if aggressive:
            cid = xbmcgui.getCurrentWindowId()
            util.DEBUG_LOG("{}: checking window state (ID: {}, last: {}, current: {})", self, self._winID, lastWinID, cid)
            if(self._winID and cid != self._winID) or not self._winID or xbmcgui.getCurrentWindowId() == lastWinID:
                # our current window ID _has_ to be different to the last one, if it isn't, handle.
                # kodi doesn't throw an exception in case of a still active modal dialog, but instead just logs:
                # Activate of window 'xxxxxx' refused because there are active modal dialogs
                if xbmcgui.getCurrentWindowId() == lastWinID:
                    util.DEBUG_LOG('{}: not yet active, retrying', self.__class__.__name__)
                    util.MONITOR.waitFor()

                ct = 0
                while xbmcgui.getCurrentWindowId() == lastWinID and ct < util.MONITOR.waitAmount(2, interval=0.5) and not util.MONITOR.abortRequested():
                    ct += 1
                    # we might have run into an active dialog, which happens sometimes, so we didn't really activate the window
                    # retry
                    xbmcgui.WindowXML.show(self)
                    util.MONITOR.waitFor(0.5)

                util.DEBUG_LOG("{}: activation state (ID: {}, last: {}, current: {})", self, self._winID, lastWinID, xbmcgui.getCurrentWindowId())

        self.isOpen = xbmcgui.getCurrentWindowId() >= 13000

    @property
    def is_active(self):
        return self._winID and BaseFunctions.lastWinID == self._winID

    @property
    def is_current_window(self):
        return self._winID and xbmcgui.getCurrentWindowId() == self._winID

    def onClosed(self):
        pass


class BaseDialog(XMLBase, xbmcgui.WindowXMLDialog, BaseFunctions):
    __slots__ = ("_closing", "_winID", "started", "isOpen", "_errored", "_closeSignalled", "dialogProps")

    # Opt-in flag for full-screen panel-bearing dialogs (e.g. SearchDialog) so floating popups never probe missing 2109
    HAS_PANEL = False
    # the active panel colours before this dialog published its own (_setPanelCorners()), None until it has
    _panelUnder = None

    def __new__(cls, *args, **kwargs):
        # Kodi allocates the native dialog from its XML arguments. The keyword
        # options belong to the Python subclass and reach its __init__ separately.
        return super(BaseDialog, cls).__new__(cls, *args)

    def __init__(self, *args, **kwargs):
        BaseFunctions.__init__(self)
        self._closing = False
        self._errored = False
        self._closeSignalled = False
        self._winID = ''
        self.started = False

        carryProps = kwargs.get("dialog_props", None)
        self.dialogProps = carryProps
        if carryProps:
            applyCarriedProps(self, carryProps)
        self.setBoolProperty('is_plextuary', util.SKIN_PLEXTUARY)
        if themeShipsTemplates():
            # Pre-seed menu.* before doModal()/show() so neither the dialog nor underlying
            # host-window pills reading Window(10000).Property(script.plex.menu.*) flash untinted white on frame 0.
            menu_colors.apply_palette(
                self,
                neutral=False,
                publish_global=not bool(util.getGlobalProperty('menu.surface')),
            )

    def onCloseSignal(self, *args, **kwargs):
        self._closeSignalled = True
        self.doClose()

    def _onInit(self):
        # Re-showing a registered dialog does not make it topmost. During Next,
        # the startup blackout can be above a retained seek dialog; its ID must
        # not replace the identity established on this dialog's first init.
        if not self.started:
            self._winID = xbmcgui.getCurrentWindowDialogId()
        BaseFunctions.lastDialogID = self._winID
        has_panel = (getattr(self, 'HAS_PANEL', False) or getattr(self, '_hasPanel', None) is True) and self.hasPanel()
        is_top_dialog = not self._winID or xbmcgui.getCurrentWindowDialogId() == self._winID
        if self.started:
            if has_panel:
                if self._panelColors and any(self._panelColors) and is_top_dialog:
                    _activateDialogPanelColors(self, self._panelColors)
                menu_colors.publishWindowPalette(self, corners=self._panelColors, publish_global=is_top_dialog)
            self.onReInit()
        else:
            self.started = True
            # the colour panel, now there's a control to paint
            self.repaintPanel()
            if has_panel:
                menu_colors.publishWindowPalette(self, corners=self._panelColors, publish_global=is_top_dialog)
            plexapp.util.APP.on('close.dialogs', self.onCloseSignal)
            # this one's own dim, if it has one, has taken over: see holdDialogDim()
            releaseDialogDim()
            self.onFirstInit()

    def onAction(self, action):
        if XMLBase.goHomeAction(self, action):
            return
        xbmcgui.WindowXMLDialog.onAction(self, action)

    def onFirstInit(self):
        pass

    def onReInit(self):
        pass

    def setProperty(self, key, value):
        if getattr(self, '_closing', False):
            return

        try:
            # The native object owns its properties, including before show().
            # A sampled window ID may belong to another window or be retired.
            xbmcgui.WindowXMLDialog.setProperty(self, key, value)
        except RuntimeError:
            xbmc.log('kodigui.BaseDialog.setProperty: Missing window', xbmc.LOGDEBUG)

    def doClose(self, **kw):
        plexapp.util.APP.off('close.dialogs', self.onCloseSignal)
        self._closing = True
        if self._panelUnder is not None:
            setActivePanelColors(self._panelUnder)
            self._panelUnder = None
        self.close()
        self.isOpen = False
        if themeShipsTemplates():
            menu_colors.sync_global_palette()

    def show(self):
        self._closing = False
        xbmcgui.WindowXMLDialog.show(self)
        self.isOpen = True

    def onClosed(self):
        pass


class ControlledBase:
    def doModal(self, aggressive=False):
        self.show(aggressive=aggressive)
        self.wait()

    def wait(self):
        while not self._closing and not MONITOR.waitFor():
            deliver = getattr(self, 'processPendingPlaybackReturn', None)
            if deliver and not self._closing:
                try:
                    deliver()
                except Exception:
                    util.ERROR('Playback return: could not deliver background result')

    def close(self):
        self._closing = True


class ControlledWindow(ControlledBase, BaseWindow):
    # opt-in: actively dismiss the Kodi window on a genuine back-out (see onAction). Off by
    # default; ControlledBase.close() only flips a flag, so non-opted windows keep relying on
    # GC/parent re-activate and windows with their own teardown (video player) stay untouched.
    dismissOnClose = False

    def dismiss(self, force=False):
        win_id = getattr(self, '_winID', None)
        was_active = bool(win_id and xbmcgui.getCurrentWindowId() == win_id)
        self.doClose()
        if self.dismissOnClose or force:
            # genuine close on an opted-in window: the wait()-loop close only sets a
            # flag, so the window can linger on the stack and swallow input. Force the
            # real Kodi dismiss.
            try:
                xbmcgui.WindowXML.close(self)
            except Exception:
                pass
            self._restoreParentIfLost(was_active)

    def onAction(self, action):
        try:
            if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
                self.dismiss()
                return
        except:
            traceback.print_exc()

        BaseWindow.onAction(self, action)


class ControlledDialog(ControlledBase, BaseDialog):
    def onAction(self, action):
        try:
            if action in (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK):
                self.doClose()
                return
        except:
            traceback.print_exc()

        BaseDialog.onAction(self, action)


DUMMY_LIST_ITEM = xbmcgui.ListItem()


class DummyDataSource(object):
    def __nonzero__(self):
        return False

    __bool__ = __nonzero__

    def exists(self, *args, **kwargs):
        return False


class EmptyDataSource(DummyDataSource):
    def __getattr__(self, item):
        return None

    def __setattr__(self, key, value):
        raise NotImplementedError


DUMMY_DATA_SOURCE = DummyDataSource()


class ScreenClosed(Exception):
    """Raised by a guarded control or list item call once its screen has closed (WriteGuard)."""


class WriteGuard(object):
    """Lets a screen stop background work touching its controls once it has closed, without waiting for that work. A
    screen that runs background fills (mixins/tasks.py's TasksMixin) has one; every ManagedControlList it creates, and
    the items in it, route their Kodi calls through the guard's lock and raise ScreenClosed once close() has run.
    close() takes the lock, so it waits for the one call in progress - milliseconds - rather than for a fill's server
    request, and Kodi then frees the controls with nothing still able to reach them."""

    def __init__(self):
        self.lock = threading.RLock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True


class _Guarded(object):
    """A Kodi control or ListItem whose method calls go through a WriteGuard."""
    __slots__ = ('_target', '_guard')

    def __init__(self, target, guard):
        self._target = target
        self._guard = guard

    def __getattr__(self, name):
        attr = getattr(self._target, name)
        if not callable(attr):
            return attr
        guard = self._guard

        def call(*args, **kwargs):
            with guard.lock:
                if guard.closed:
                    raise ScreenClosed(name)
                return attr(*args, **kwargs)
        return call

    def __bool__(self):
        return bool(self._target)

    __nonzero__ = __bool__


# What a list item holds of the managed item it shows: the fields ManagedListItem._updateListItem() writes
_Shown = collections.namedtuple('_Shown', 'ID label label2 thumbnailImage iconImage path properties')


class ManagedListItem(object):
    __slots__ = ("_listItem", "dataSource", "properties", "label", "label2", "iconImage", "thumbnailImage", "path",
                 "_ID", "_manager", "_valid", "_shown")

    def __init__(self, label='', label2='', iconImage='', thumbnailImage='', path='', data_source=None,
                 properties=None):
        # Offscreen: filled before it joins a list, so its setters skip Kodi's GUI lock (~2 ms each on a CoreELEC box,
        # ~700 per show screen). Once _takeListItem() hands it to a list, writes go through the list's item
        # (getListItemFromManagedItem), which Kodi returns locked.
        self._listItem = xbmcgui.ListItem(label, label2, path=path, offscreen=True)
        self._manager = None  # before any write: listItem reads it for the list's WriteGuard
        # Its list item holds all of its fields (see shownFields()): its own, once a list takes it, or after an update
        self._shown = False
        # Every ListItem call takes Kodi's GUI lock, so skip the one that would set nothing (a grid's placeholders)
        if thumbnailImage or iconImage:
            self.setArt({"thumb": thumbnailImage, "icon": iconImage})
        self.dataSource = data_source
        self.properties = {}
        self.label = label
        self.label2 = label2
        self.iconImage = iconImage
        self.thumbnailImage = thumbnailImage
        self.path = path
        self._ID = None
        self._manager = None
        self._valid = True

        if properties:
            for k, v in properties.items():
                self.setProperty(k, v)

    def __nonzero__(self):
        return self._valid

    @property
    def listItem(self):
        if not self._listItem:
            if not self._manager:
                return None

            try:
                self._listItem = self._manager.getListItemFromManagedItem(self)
            except RuntimeError:
                self._shown = False  # a write it misses leaves the list item behind what its fields say
                return None

        guard = getattr(self._manager, '_guard', None) if self._manager else None
        if guard is not None:
            return _Guarded(self._listItem, guard)
        return self._listItem

    def invalidate(self):
        self._valid = False
        self._listItem = DUMMY_LIST_ITEM
        self.dataSource = DUMMY_DATA_SOURCE

    def _takeListItem(self, manager, lid):
        self._manager = manager
        self._ID = lid
        self._listItem.setProperty('__ID__', lid)
        li = self._listItem
        self._listItem = None
        self._manager._properties.update(self.properties)
        self._shown = True
        return li

    def shownFields(self):
        """What its list item holds of it (a _Shown), or None if that isn't known."""
        if not self._shown:
            return None
        return _Shown(self._ID, self.label, self.label2, self.thumbnailImage, self.iconImage, self.path,
                      dict(self.properties))

    def _updateListItem(self, shown=None):
        """Write its fields to its list item. shown: what that list item holds (the shownFields() of the item it showed
        until now), when known: then only the fields that differ are written, as every ListItem call takes Kodi's GUI
        lock."""
        self._shown = False
        if shown is not None and self._ID is None:
            self._ID = shown.ID  # the list item keeps its ID
        li = self.listItem
        if shown is None or shown.ID != self._ID:
            li.setProperty('__ID__', self._ID)
        if shown is None or shown.label != self.label:
            li.setLabel(self.label)
        if shown is None or shown.label2 != self.label2:
            li.setLabel2(self.label2)
        art = {}
        if shown is None or shown.thumbnailImage != self.thumbnailImage:
            art["thumb"] = self.thumbnailImage
        if shown is None or shown.iconImage != self.iconImage:
            art["icon"] = self.iconImage
        if art:
            self.setArt(art)
        if shown is None or shown.path != self.path:
            li.setPath(self.path)
        for k in self._manager._properties.keys():
            value = self.properties.get(k) or ''
            if shown is None or (shown.properties.get(k) or '') != value:
                li.setProperty(k, value)
        self._shown = True

    def clear(self):
        self.label = ''
        self.label2 = ''
        self.iconImage = ''
        self.thumbnailImage = ''
        self.path = ''
        for k in self.properties:
            self.properties[k] = ''
        self._updateListItem()

    def pos(self):
        if not self._manager:
            return None
        return self._manager.getManagedItemPosition(self)

    def addContextMenuItems(self, items, replaceItems=False):
        self.listItem.addContextMenuItems(items, replaceItems)

    def addStreamInfo(self, stype, values):
        self.listItem.addStreamInfo(stype, values)

    def getLabel(self):
        return self.label

    def getLabel2(self):
        return self.label2

    def getProperty(self, key):
        return self.properties.get(key, '')

    def getdescription(self):
        return self.listItem.getdescription()

    def getduration(self):
        return self.listItem.getduration()

    def getfilename(self):
        return self.listItem.getfilename()

    def isSelected(self):
        return self.listItem.isSelected()

    def select(self, selected):
        return self.listItem.select(selected)

    def setArt(self, values):
        # thumbnailImage and iconImage stay what the list item has (_updateListItem() writes them, see shownFields())
        if "thumb" in values:
            self.thumbnailImage = values["thumb"]
        if "icon" in values:
            self.iconImage = values["icon"]
        # Missing artwork must be an empty string at Kodi's native boundary.
        return self.listItem.setArt({key: '' if value is None else value
                                     for key, value in values.items()})

    def setIconImage(self, icon):
        self.iconImage = icon
        return self.setArt({"icon": self.iconImage})

    def setInfo(self, itype, infoLabels):
        return self.listItem.setInfo(itype, infoLabels)

    def setLabel(self, label):
        self.label = label
        return self.listItem.setLabel(label)

    def setLabel2(self, label):
        self.label2 = label
        return self.listItem.setLabel2(label)

    def setMimeType(self, mimetype):
        return self.listItem.setMimeType(mimetype)

    def setPath(self, path):
        self.path = path
        return self.listItem.setPath(path)

    def setProperty(self, key, value):
        if self._manager:
            self._manager._properties[key] = 1
        # Every ListItem call takes Kodi's GUI lock, so skip a write that changes nothing: the value it already has,
        # or '' for a property it never had. self.properties mirrors the list item: every other path that writes one
        # (_updateListItem(), clear()) goes from it.
        unchanged = self.properties.get(key, '') == value
        self.properties[key] = value
        if not unchanged:
            self.listItem.setProperty(key, value)
        return self

    def setProperties(self, prop_list, val_list_or_val):
        if isinstance(val_list_or_val, list) or isinstance(val_list_or_val, tuple):
            val_list = val_list_or_val
        else:
            val_list = [val_list_or_val] * len(prop_list)

        for prop, val in zip(prop_list, val_list):
            self.setProperty(prop, val)

    def setBoolProperty(self, key, boolean):
        return self.setProperty(key, boolean and '1' or '')

    def setSubtitles(self, subtitles):
        return self.listItem.setSubtitles(subtitles)  # List of strings - HELIX

    def setThumbnailImage(self, thumb):
        self.thumbnailImage = thumb
        return self.setArt({"thumb": self.thumbnailImage})

    def onDestroy(self):
        pass


class ManagedControlList(object):
    __slots__ = ("controlID", "control", "items", "_sortKey", "_idCounter", "_maxViewIndex", "_properties",
                 "dataSource", "_guard")

    def __init__(self, window, control_id, max_view_index, data_source=None, guard=None):
        self.controlID = control_id
        # The WriteGuard of the screen whose control this is (mixins/tasks.py), if it has one, or the one given
        self._guard = guard if guard is not None else getattr(window, '_writeGuard', None)
        self.control = self._guardedControl(window.getControl(control_id))
        self.items = []
        self._sortKey = None
        self._idCounter = 0
        self._maxViewIndex = max_view_index
        self._properties = {}
        self.dataSource = data_source

    def __getattr__(self, name):
        return getattr(self.control, name)

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            return self.items[idx]
        else:
            return self.getListItem(idx)

    def __iter__(self):
        for i in self.items:
            yield i

    def __len__(self):
        return self.size()

    def prev(self):
        pos = self.getSelectedPos()-1
        if self.positionIsValid(pos):
            return pos
        return 0

    def _updateItems(self, bottom=None, top=None, shown=None):
        """Write the items from bottom to top to their list items. shown: what each list item holds, by position (see
        ManagedListItem.shownFields()), where known."""
        if bottom is None:
            bottom = 0
            top = self.size()

        try:
            for idx in range(bottom, top):
                try:
                    li = self.control.getListItem(idx)
                except RuntimeError:
                    continue

                mli = self.items[idx]
                # In its fields before the update, which then writes it only to a list item that had another
                mli.properties['index'] = str(idx)
                self._properties.update(mli.properties)
                mli._manager = self
                mli._listItem = li
                mli._updateListItem(shown[idx] if shown is not None and idx < len(shown) else None)
        except RuntimeError:
            #xbmc.log('kodigui.ManagedControlList._updateItems: Runtime error', xbmc.LOGINFO)
            util.ERROR('kodigui.ManagedControlList._updateItems: Runtime error')
            return False

        return True

    def _nextID(self):
        self._idCounter += 1
        return str(self._idCounter)

    def reInit(self, window, control_id):
        self.controlID = control_id
        self.control = window.getControl(control_id)
        self.control.addItems([i._takeListItem(self, self._nextID()) for i in self.items])

    def setSort(self, sort):
        self._sortKey = sort

    def addItem(self, managed_item):
        self.items.append(managed_item)
        self.control.addItem(managed_item._takeListItem(self, self._nextID()))

    def addItems(self, managed_items, preserve_selection=False):
        native = [i._takeListItem(self, self._nextID()) for i in managed_items]
        selected = self.getSelectedPos() if preserve_selection else None
        self.items += managed_items
        self.control.addItems(native)
        if selected is not None:
            self.control.selectItem(selected)

    def extendWindow(self, new_items, left, right, prepend):
        """Prepare the destination cards before moving focus across a bounded row's native slots."""
        # Keep the fields of the overlapping cards. replaceItem invalidates the displaced manager
        # object; its copy shares episode metadata but keeps its own properties and native slot.
        kept = []
        for original in self.items[left:right]:
            card = copy.copy(original)
            card.properties = original.properties.copy()
            card._ID = None
            kept.append(card)
        target = new_items + kept if prepend else kept + new_items
        distance = len(new_items) if prepend else -left
        selected = self.getSelectedPos()
        if selected is None or not left <= selected < right:
            return False
        extra = len(target) - self.size()
        if extra > 0:
            self.addItems([ManagedListItem('') for _ in range(extra)], preserve_selection=True)

        # A reselect is asynchronous. Bind the destination viewport first so both cursor
        # positions show the same episode while Kodi handles it. Re-read focus after preparing
        # the cards; input may have advanced during that work.
        prepared = set()
        while True:
            destination = selected + distance
            for index in range(max(0, destination - 3), min(len(target), destination + 8)):
                if index not in prepared:
                    self.replaceItem(index, target[index])
                    prepared.add(index)
            live = self.getSelectedPos()
            live = selected if live is None else max(left, min(right - 1, live))
            selected = live
            if selected + distance in prepared:
                break
        self.selectItem(selected + distance)
        for index, card in enumerate(target):
            if index not in prepared:
                self.replaceItem(index, card)
        return True

    def replaceItem(self, pos, mli):
        old = self[pos]
        shown = old.shownFields()
        old.onDestroy()
        old.invalidate()
        self.items[pos] = mli
        li = self.control.getListItem(pos)
        mli._manager = self
        mli._listItem = li
        mli._updateListItem(shown)

    def replaceItems(self, managed_items):
        if not self.items:
            self.addItems(managed_items)
            return True

        oldSize = self.size()

        # The list items keep what the old items showed, so each new item writes only what it changes. Taken before an
        # old item is invalidated: a write to it after that reaches its fields and not its list item.
        shown = []
        for i in self.items:
            shown.append(i.shownFields())
            i.onDestroy()
            i.invalidate()

        self.items = managed_items
        size = self.size()
        if size != oldSize:
            pos = self.getSelectedPosition()

            if size > oldSize:
                for i in range(0, size - oldSize):
                    self.control.addItem(xbmcgui.ListItem())
            elif size < oldSize:
                diff = oldSize - size
                idx = oldSize - 1
                while diff:
                    self.control.removeItem(idx)
                    idx -= 1
                    diff -= 1

            if self.positionIsValid(pos):
                self.selectItem(pos)
            elif pos >= size:
                self.selectItem(size - 1)

        return self._updateItems(0, self.size(), shown)

    def getListItem(self, pos):
        li = self.control.getListItem(pos)
        mli = self.items[pos]
        mli._listItem = li
        return mli

    def getListItemByDataSource(self, data_source):
        for mli in self:
            if data_source == mli.dataSource:
                return mli
        return None

    def getSelectedItem(self):
        pos = self.control.getSelectedPosition()
        if not self.positionIsValid(pos):
            pos = self.size() - 1

        if pos < 0:
            return None
        return self.getListItem(pos)

    def getSelectedPos(self):
        pos = self.control.getSelectedPosition()
        if not self.positionIsValid(pos):
            pos = self.size() - 1

        if pos < 0:
            return None
        return pos

    def getItemByPos(self, pos):
        if self.positionIsValid(pos):
            return self.getListItem(pos)

    def setSelectedItemByPos(self, pos):
        if self.positionIsValid(pos):
            self.control.selectItem(pos)

    def setSelectedItem(self, item):
        pos = self.getManagedItemPosition(item)
        if self.positionIsValid(pos):
            self.control.selectItem(pos)

    def setSelectedItemByDataSource(self, data_source):
        mli = self.getListItemByDataSource(data_source)
        if mli:
            self.setSelectedItem(mli)
            return True
        return False

    def removeItem(self, index, reselect=True):
        old = self.items.pop(index)
        old.onDestroy()
        old.invalidate()

        self.control.removeItem(index)
        if not reselect:
            return
        top = self.control.size() - 1
        if top < 0:
            return
        if top < index:
            index = top
        self.control.selectItem(index)

    def removeManagedItem(self, mli):
        self.removeItem(mli.pos())

    def insertItem(self, index, managed_item):
        pos = self.getSelectedPosition()
        if 0 <= index <= pos:
            pos += 1

        if index >= self.size() or index < 0:
            self.addItem(managed_item)
        else:
            self.items.insert(index, managed_item)
            self.control.addItem(managed_item._takeListItem(self, self._nextID()))
            self._updateItems(index, self.size())

        if self.positionIsValid(pos):
            self.selectItem(pos)

    def moveItem(self, mli, dest_idx):
        source_idx = mli.pos()
        if source_idx < dest_idx:
            rstart = source_idx
            rend = dest_idx + 1
            # dest_idx-=1
        else:
            rstart = dest_idx
            rend = source_idx + 1
        mli = self.items.pop(source_idx)
        self.items.insert(dest_idx, mli)

        self._updateItems(rstart, rend)

    def swapItems(self, pos1, pos2):
        if not self.positionIsValid(pos1) or not self.positionIsValid(pos2):
            return False

        item1 = self.items[pos1]
        item2 = self.items[pos2]
        li1 = item1._listItem
        li2 = item2._listItem
        item1._listItem = li2
        item2._listItem = li1

        item1._updateListItem()
        item2._updateListItem()
        self.items[pos1] = item2
        self.items[pos2] = item1

        return True

    def shiftView(self, shift, hold_selected=False):
        if not self._maxViewIndex:
            return
        selected = self.getSelectedItem()
        selectedPos = selected.pos()
        viewPos = self.getViewPosition()

        if shift > 0:
            pushPos = selectedPos + (self._maxViewIndex - viewPos) + shift
            if pushPos >= self.size():
                pushPos = self.size() - 1
            self.selectItem(pushPos)
            newViewPos = self._maxViewIndex
        elif shift < 0:
            pushPos = (selectedPos - viewPos) + shift
            if pushPos < 0:
                pushPos = 0
            self.selectItem(pushPos)
            newViewPos = 0

        if hold_selected:
            self.selectItem(selected.pos())
        else:
            diff = newViewPos - viewPos
            fix = pushPos - diff
            # print '{0} {1} {2}'.format(newViewPos, viewPos, fix)
            if self.positionIsValid(fix):
                self.selectItem(fix)

    def reset(self):
        self.dataSource = None
        for i in self.items:
            i.onDestroy()
            i.invalidate()
        self.items = []
        self.control.reset()

    def size(self):
        return len(self.items)

    def getViewPosition(self):
        try:
            return int(xbmc.getInfoLabel('Container({0}).Position'.format(self.controlID)))
        except:
            return 0

    def getViewRange(self):
        viewPosition = self.getViewPosition()
        selected = self.getSelectedPosition()
        return list(range(max(selected - viewPosition, 0), min(selected + (self._maxViewIndex - viewPosition) + 1, self.size() - 1)))

    def positionIsValid(self, pos):
        return 0 <= pos < self.size()

    def sort(self, sort=None, reverse=False):
        sort = sort or self._sortKey

        self.items.sort(key=sort, reverse=reverse)

        self._updateItems(0, self.size())

    def reverse(self):
        self.items.reverse()
        self._updateItems(0, self.size())

    def getManagedItemPosition(self, mli):
        return self.items.index(mli)

    def isLastItem(self, mli=None):
        return self.getManagedItemPosition(mli or self.getSelectedItem()) + 1 == len(self)

    def getListItemFromManagedItem(self, mli):
        pos = self.items.index(mli)
        return self.control.getListItem(pos)

    def topHasFocus(self):
        return self.getSelectedPosition() == 0

    def bottomHasFocus(self):
        return self.getSelectedPosition() == self.size() - 1

    def invalidate(self):
        for item in self.items:
            item._listItem = DUMMY_LIST_ITEM
            item._shown = False

    def _guardedControl(self, control):
        return _Guarded(control, self._guard) if self._guard is not None else control

    def newControl(self, window=None, control_id=None, guard=None):
        """Rebind to window's native control, re-adding the items, with that control's WriteGuard (as __init__)."""
        self.controlID = control_id or self.controlID
        self._guard = guard if guard is not None else getattr(window, '_writeGuard', None)
        self.control = self._guardedControl(window.getControl(self.controlID))
        self.control.addItems([xbmcgui.ListItem() for i in range(self.size())])
        self._updateItems()


class _MWBackground(ControlledWindow):
    __slots__ = ("_multiWindow", "started")

    def __init__(self, *args, **kwargs):
        self._multiWindow = kwargs.get('multi_window')
        self.started = False
        BaseWindow.__init__(self, *args, **kwargs)

    def onInit(self):
        if self.started:
            return
        self.started = True
        self._multiWindow._open()
        self.close()


class MultiWindow(object):
    def __init__(self, windows=None, default_window=None, **kwargs):
        self._windows = windows
        self._next = default_window or self._windows[0]
        self._properties = {}
        self._current = None
        self._allClosed = False
        self._closeSignalled = False
        self.exitCommand = None

    def __getattr__(self, name):
        if self._current:
            return getattr(self._current, name)

    def onCloseSignal(self, *args, **kwargs):
        self._closeSignalled = True
        self.doClose()

    def setWindows(self, windows):
        self._windows = windows

    def setDefault(self, default):
        self._next = default or self._windows[0]

    def windowIndex(self, window):
        if hasattr(window, 'MULTI_WINDOW_ID'):
            for i, w in enumerate(self._windows):
                if window.MULTI_WINDOW_ID == w.MULTI_WINDOW_ID:
                    return i
            return 0
        else:
            return self._windows.index(window.__class__)

    def nextWindow(self, window=None):
        if window is False:
            window = self._windows[self.windowIndex(self._current)]

        if window:
            if window.__class__ == self._current.__class__:
                return None
        else:
            idx = self.windowIndex(self._current)
            idx += 1
            if idx >= len(self._windows):
                idx = 0
            window = self._windows[idx]

        self._next = window
        self._current.doClose()
        return self._next

    def _setupCurrent(self, cls):
        self._current = cls(cls.xmlFile, cls.path, cls.theme, cls.res)
        self._current.onFirstInit = self._onFirstInit
        self._current.onReInit = self.onReInit
        self._current.onClick = self.onClick
        self._current.onFocus = self.onFocus

        self._currentOnAction = self._current.onAction
        self._current.onAction = self.onAction

    @classmethod
    def open(cls, **kwargs):
        mw = cls(**kwargs)
        b = _MWBackground(mw.bgXML, mw.path, mw.theme, mw.res, multi_window=mw)
        try:
            b.modal()
        finally:
            b._multiWindow = None
            ref = util.windowRef(b)
            del b
            util.collectIfAlive(ref)
        return mw

    def _open(self):
        while not MONITOR.abortRequested() and not self._allClosed:
            self._setupCurrent(self._next)
            try:
                self._current.modal()
            finally:
                for name in ('onFirstInit', 'onReInit', 'onClick', 'onFocus', 'onAction'):
                    delattr(self._current, name)

        if self._current is not None:
            self._current.doClose()
            # Kodi leaves a Python window for the one it came from (the background, still open) only once the object
            # is freed: one a reference cycle kept would go with a later collection, after the background, and Kodi
            # would fall back to its own Home.
            ref = util.windowRef(self._current)
            self._current = None
            del self._currentOnAction
            util.collectIfAlive(ref)
        self._next = None

    def setProperty(self, key, value):
        self._properties[key] = value
        self._current.setProperty(key, value)

    def _onFirstInit(self):
        for k, v in self._properties.items():
            self._current.setProperty(k, v)

        plexapp.util.APP.on('close.windows', self.onCloseSignal)
        self.onFirstInit()

    def doClose(self, **kw):
        plexapp.util.APP.off('close.windows', self.onCloseSignal)
        self._allClosed = True
        self._current.doClose()

    def goHomeAction(self, action):
        if _matchesHomeButton(action) and hasattr(self, "goHome"):
            util.DEBUG_LOG("MultiWindow: Going home action")
            self.goHome(with_root=True)
            return True
        return

    def onFirstInit(self):
        pass

    def onReInit(self):
        pass

    def onAction(self, action):
        if action == xbmcgui.ACTION_PREVIOUS_MENU or action == xbmcgui.ACTION_NAV_BACK:
            self.doClose()
        elif self.goHomeAction(action):
            return
        self._currentOnAction(action)

    def onClick(self, controlID):
        pass

    def onFocus(self, controlID):
        pass


class SafeControlEdit(object):
    CHARS_LOWER = 'abcdefghijklmnopqrstuvwxyz'
    CHARS_UPPER = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    CHARS_NUMBERS = '0123456789'
    CURSOR = '[COLOR FFCC7B19]|[/COLOR]'

    def __init__(self, control_id, label_id, window, key_callback=None, grab_focus=False):
        self.controlID = control_id
        self.labelID = label_id
        self._win = window
        self._keyCallback = key_callback
        self.grabFocus = grab_focus
        self._text = ''
        self._compatibleMode = False
        self.setup()

    def setup(self):
        self._labelControl = self._win.getControl(self.labelID)
        self._winOnAction = self._win.onAction
        self._win.onAction = self.onAction
        self.updateLabel()

    def setCompatibleMode(self, on):
        self._compatibleMode = on

    def onAction(self, action):
        try:
            controlID = self._win.getFocusId()
            if controlID == self.controlID:
                if self.processAction(action.getId()):
                    return
            elif self.grabFocus:
                if self.processOffControlAction(action.getButtonCode()):
                    self._win.setFocusId(self.controlID)
                    return
        except:
            traceback.print_exc()

        self._winOnAction(action)

    def processAction(self, action_id):
        if not self._compatibleMode:
            oldVal = self._text
            self._text = self._win.getControl(self.controlID).getText()

            if self._keyCallback:
                self._keyCallback(action_id, oldVal, self._text)

            self.updateLabel()

            return True
        oldVal = self.getText()

        if 61793 <= action_id <= 61818:  # Lowercase
            self.processChar(self.CHARS_LOWER[action_id - 61793])
        elif 61761 <= action_id <= 61786:  # Uppercase
            self.processChar(self.CHARS_UPPER[action_id - 61761])
        elif 61744 <= action_id <= 61753:
            self.processChar(self.CHARS_NUMBERS[action_id - 61744])
        elif action_id == 61728:  # Space
            self.processChar(' ')
        elif action_id == 61448:
            self.delete()
        else:
            return False

        if self._keyCallback:
            self._keyCallback(action_id, oldVal, self.getText())

        return True

    def processOffControlAction(self, action_id):
        oldVal = self.getText() if self._compatibleMode else self._text
        if 61505 <= action_id <= 61530:  # Lowercase
            self.processChar(self.CHARS_LOWER[action_id - 61505])
        elif 192577 <= action_id <= 192602:  # Uppercase
            self.processChar(self.CHARS_UPPER[action_id - 192577])
        elif 61488 <= action_id <= 61497:
            self.processChar(self.CHARS_NUMBERS[action_id - 61488])
        elif 61552 <= action_id <= 61561:
            self.processChar(self.CHARS_NUMBERS[action_id - 61552])
        elif action_id == 61472:  # Space
            self.processChar(' ')
        else:
            return False

        if self._keyCallback:
            self._keyCallback(action_id, oldVal, self.getText())

        return True

    def _setText(self, text):
        self._text = text

        if not self._compatibleMode:
            self._win.getControl(self.controlID).setText(text)
        self.updateLabel()

    def _getText(self):
        if not self._compatibleMode and self._win.getFocusId() == self.controlID:
            return self._win.getControl(self.controlID).getText()
        else:
            return self._text

    def updateLabel(self):
        self._labelControl.setLabel(self._getText() + self.CURSOR)

    def processChar(self, char):
        self._setText(self.getText() + char)

    def setText(self, text):
        self._setText(text)

    def getText(self):
        return self._getText()

    def append(self, text):
        self._setText(self.getText() + text)

    def delete(self):
        self._setText(self.getText()[:-1])


class PropertyTimer():
    def __init__(self, window, timeout, property_, value='', init_value='1', addon_id=None, callback=None):
        # The owning window object, not a sampled ID: a dialog's first init can
        # run while another dialog (the playback blackout) is topmost, and that
        # dialog's ID is retired once it closes. Held weakly, like the callbacks
        # dropped in close(): a pending wait must not keep a closed screen alive.
        self._window = weakref.ref(window)
        self._timeout = timeout
        self._property = property_
        self._value = value
        self._initValue = init_value
        self._endTime = 0
        self._thread = None
        self._addonID = addon_id
        self._closeWin = None
        self._closed = False
        self._callback = callback
        self._generation = 0

    def _setProperty(self, value):
        window = self._window()
        if window is not None:
            window.setProperty(self._property, value)

    def _onTimeout(self):
        self._endTime = 0
        self._setProperty(self._value)
        if self._addonID:
            xbmcgui.Window(10000).setProperty('{0}.{1}'.format(self._addonID, self._property), self._value)
        if self._closeWin:
            self._closeWin.doClose()
        if self._callback:
            self._callback()

    def _wait(self, generation):
        # only the newest reset's wait may fire: an earlier one stands down
        while not MONITOR.abortRequested() and time.time() < self._endTime and generation == self._generation:
            xbmc.sleep(100)
        if MONITOR.abortRequested():
            return
        if self._endTime == 0 or generation != self._generation:
            return
        self._onTimeout()

    def _stopped(self):
        return not self._thread or not self._thread.is_alive()

    def _reset(self):
        self._endTime = time.time() + self._timeout

    def _start(self):
        self.init(self._initValue)
        self._generation += 1
        self._thread = threading.Thread(target=self._wait, args=(self._generation,))
        self._thread.start()

    def stop(self, trigger=False):
        self._endTime = trigger and 1 or 0
        if not self._stopped():
            self._thread.join()

    def close(self):
        self._closed = True
        self.stop()
        # the owning window's: kept, they keep a closed screen alive
        self._callback = None
        self._closeWin = None

    def init(self, val):
        if val is False:
            return
        elif val is None:
            val = self._initValue

        self._setProperty(val)
        if self._addonID:
            xbmcgui.Window(10000).setProperty('{0}.{1}'.format(self._addonID, self._property), val)

    def reset(self, close_win=None, init=None):
        self.init(init)

        if self._closed:
            return

        if not self._timeout:
            return

        self._closeWin = close_win
        self._reset()

        # every reset starts a wait (this used to test the method _stopped, always true), and only the newest may
        # fire; reusing a running wait would lose a reset landing while it times out
        self._start()


class WindowProperty():
    __slots__ = ("win", "prop", "val", "end", "old")

    def __init__(self, win, prop, val='1', end=''):
        self.win = win
        self.prop = prop
        self.val = val
        self.end = end
        self.old = self.win.getProperty(self.prop)

    def __enter__(self):
        self.win.setProperty(self.prop, self.val)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.win.setProperty(self.prop, self.end or self.old)


class GlobalProperty():
    __slots__ = ("_addonID", "prop", "val", "end", "old")

    def __init__(self, prop, val='1', end=''):
        self.prop = prop
        self.val = val
        self.end = end
        self.old = xbmc.getInfoLabel('Window(10000).Property({})'.format(GLOBAL_PROP_BASE.format(prop)))

    def __enter__(self):
        xbmcgui.Window(10000).setProperty(GLOBAL_PROP_BASE.format(self.prop), self.val)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        xbmcgui.Window(10000).setProperty(GLOBAL_PROP_BASE.format(self.prop), self.end or self.old)


def sleepForGui(seconds):
    """Wait for something Kodi's GUI thread applies (a list selection, a control becoming visible) without handing this
    thread its queued callbacks: MONITOR.waitFor() runs them inside the wait, so a click queued meanwhile ran in the
    middle of the caller's own setup. Kodi applies these on its own thread whatever this one does, so a plain sleep
    sees them just as soon."""
    time.sleep(seconds)


VISIBILITY_POLL_SECONDS = 0.02  # about a frame


def waitForVisibility(control, amount=5):
    deadline = time.time() + amount
    while not xbmc.getCondVisibility('Control.IsVisible({0})'.format(control)) and time.time() < deadline \
            and not util.MONITOR.abortRequested():
        sleepForGui(VISIBILITY_POLL_SECONDS)
