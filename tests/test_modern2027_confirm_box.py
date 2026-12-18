"""
The Modern (2027) theme's confirm box (themes/modern-2027/script-plex-options_dialog.xml.tpl): its message box as tall as the message's
lines (up to 12, then it scrolls), the answers under it and the panel round both, centred on the screen; no message,
the answers straight under the heading. The big variant (the update prompt's changelog) is the same box. PM4K's own
themes size nothing.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import kodigui, optionsdialog  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class ConfirmBoxTest(KodiTestCase):
    def dialog(self, info):
        dlg = optionsdialog.OptionsDialog.__new__(optionsdialog.OptionsDialog)
        dlg.info = info
        self.controls = {}
        dlg.getControl = lambda cid: self.controls.setdefault(cid, mock.Mock())
        return dlg

    def test_as_tall_as_the_message(self):
        dlg = self.dialog('One line.\nTwo.\nThree.')
        dlg.fitFrame()
        message = 3 * dlg.LINE_HEIGHT
        self.controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(util.vscalei(message + dlg.DESCENDER_ROOM))
        height = dlg.HEADING + message + dlg.GAP + dlg.BUTTONS + dlg.GAP
        self.controls[dlg.FRAME_BACKDROP_ID].setHeight.assert_called_once_with(util.vscalei(height))
        self.controls[dlg.FRAME_GROUP_ID].setPosition.assert_called_once_with(
            (1920 - dlg.FRAME_WIDTH) // 2, util.vscalei((1080 - height) // 2))

    def test_a_long_one_scrolls(self):
        dlg = self.dialog('\n'.join(['line'] * 40))
        dlg.fitFrame()
        self.controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(
            util.vscalei(dlg.MAX_LINES * dlg.LINE_HEIGHT + dlg.DESCENDER_ROOM))

    def test_no_message(self):
        dlg = self.dialog('')
        dlg.fitFrame()
        self.controls[dlg.MESSAGE_ID].setHeight.assert_called_once_with(0)
        self.controls[dlg.BUTTONS_GROUP_ID].setPosition.assert_called_once_with(20, util.vscalei(dlg.HEADING))

    def test_sized_only_under_the_modern2027_theme(self):
        for modern2027 in (True, False):
            dlg = self.dialog('Hi.')
            dlg.fitFrame = mock.Mock()
            dlg.setProperty = mock.Mock()
            dlg.setBoolProperty = mock.Mock()
            dlg.header, dlg.button0 = 'H', 'OK'
            dlg.button1 = dlg.button2 = None
            dlg.delayButtons = dlg.closeTimeout = None
            dlg.setup_buttons = mock.Mock()
            with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=modern2027):
                dlg.onFirstInit()
            self.assertEqual(dlg.fitFrame.called, modern2027)


class LinesTest(KodiTestCase):
    def test_wrapped_lines(self):
        self.assertEqual(util.wrappedLines('[B]short[/B]'), 1)
        self.assertEqual(util.wrappedLines('a\n\nb'), 3)
        self.assertEqual(util.wrappedLines(' '.join(['word'] * 30), width=52), 3)
