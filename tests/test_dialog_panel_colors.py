# coding=utf-8
"""A dialog with a colour panel (Search) publishes its colours as the active ones, and gives the screen beneath its own back."""

from __future__ import absolute_import

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui

from .base import KodiTestCase


class DialogPanelColorsTest(KodiTestCase):
    def dialog(self):
        dlg = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        dlg.started = True
        dlg._closing = False
        dlg._winID = 13050
        dlg._panelColors = None
        dlg._panelTexture = ''
        dlg._panelTimer = None
        dlg._hasPanel = True
        return dlg

    def publish(self, dlg, corners):
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowId', return_value=10000), mock.patch.object(
            kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=13050
        ), mock.patch.object(dlg, '_paintPanelTexture'), mock.patch.object(dlg, '_restPanel'):
            dlg._setPanelCorners(corners)

    def close(self, dlg):
        with mock.patch.object(dlg, 'close'):
            dlg.doClose()

    def test_closing_a_panel_dialog_restores_the_colours_of_the_screen_beneath(self):
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        dlg = self.dialog()
        self.publish(dlg, {'topLeft': 'FF404040'})
        self.publish(dlg, {'topLeft': 'FF505050'})
        self.assertEqual(kodigui.activePanelColors(), ('FF505050', '', '', ''))
        self.close(dlg)
        self.assertEqual(kodigui.activePanelColors(), ('FF112233', '', '', ''))

    def test_a_dialog_that_never_published_leaves_the_active_colours_alone(self):
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        dlg = self.dialog()
        self.close(dlg)
        kodigui.setActivePanelColors(('FF445566', '', '', ''))
        self.close(dlg)
        self.assertEqual(kodigui.activePanelColors(), ('FF445566', '', '', ''))

    def test_stacked_panel_dialogs_each_restore_their_own_parent(self):
        kodigui.setActivePanelColors(('FF112233', '', '', ''))
        first, second = self.dialog(), self.dialog()
        self.publish(first, {'topLeft': 'FF404040'})
        self.publish(second, {'topLeft': 'FF505050'})
        self.close(second)
        self.assertEqual(kodigui.activePanelColors(), ('FF404040', '', '', ''))
        self.close(first)
        self.assertEqual(kodigui.activePanelColors(), ('FF112233', '', '', ''))
