# coding=utf-8
"""
kodigui.ensureBaseWindow(): before each screen shows, Kodi should be showing the base window
(BackgroundWindow), since a screen returns to the window that was active when it was shown.
Otherwise it's reactivated first - once one screen remembered Kodi's own home, every screen
after it showed Kodi on each change.
"""

from __future__ import absolute_import

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402



class FakeAction(object):
    def __init__(self, actionId):
        self.actionId = actionId

    def getId(self):
        return self.actionId


class SkipsBuiltinsTest(KodiTestCase):
    """A builtin (the power key's ShutDown(), say) reaches the window as an action while Kodi runs
    it on its main thread; touching a control then could deadlock the two over the GIL, so every
    window's onAction skips it (kodigui._skippingBuiltins())."""

    def setUp(self):
        super(SkipsBuiltinsTest, self).setUp()
        seen = self.seen = []

        class Screen(kodigui.ControlledWindow):
            def __init__(self):
                pass

            def onAction(self, action):
                seen.append(action.getId())

        class ViewMixin(object):
            def onAction(self, action):
                seen.append(('view', action.getId()))
            onAction = kodigui._skippingBuiltins(onAction)

        class View(ViewMixin, kodigui.ControlledWindow):
            def __init__(self):
                pass

        self.screen = Screen()
        self.view = View()

    def test_a_builtin_never_reaches_the_window(self):
        self.screen.onAction(FakeAction(kodigui.ACTION_BUILT_IN_FUNCTION))
        self.assertEqual([], self.seen)

    def test_other_actions_do(self):
        self.screen.onAction(FakeAction(kodigui.xbmcgui.ACTION_NAV_BACK))
        self.assertEqual([kodigui.xbmcgui.ACTION_NAV_BACK], self.seen)

    def test_an_inherited_onaction_skips_it_too(self):
        self.view.onAction(FakeAction(kodigui.ACTION_BUILT_IN_FUNCTION))
        self.view.onAction(FakeAction(kodigui.xbmcgui.ACTION_NAV_BACK))
        self.assertEqual([('view', kodigui.xbmcgui.ACTION_NAV_BACK)], self.seen)

    def test_its_wrapped_as_the_class_is_built(self):
        # Kodi 22's SWIG-built xbmcgui refuses a class attribute set afterwards, and setting one
        # stopped the add-on from starting (kodigui._WindowType). The stubs refuse the add-on's too.
        self.assertTrue(getattr(vars(type(self.screen))['onAction'], '_skipsBuiltins', False))
        addonCode = {'__name__': 'lib.windows.somewindow', 'cls': type(self.screen)}
        with self.assertRaisesRegex(AttributeError, 'cannot modify read-only attribute'):
            exec('cls.onAction = cls.onAction', addonCode)

    def test_an_unwrapped_inherited_onaction_fails_at_import(self):
        class ViewMixin(object):
            def onAction(self, action):
                pass

        with self.assertRaisesRegex(TypeError, 'View.onAction comes from a class that is not a window'):
            class View(ViewMixin, kodigui.ControlledWindow):
                pass
