"""
The option picker's Modern (2027) look (Plex Uno's SelectDialog): on the Modern (2027) theme's card frame (includes/option_card_frame,
controls 200-202) the list is as many rows high as there are options, up to 13; a screen's first pop-up shows its rows
as menu rows, a picker over another as nested, a sidebar section's beside the sidebar; the current choice is marked
(selected) for the template to tick; and a choice that opens another dialog can hold the dim over the gap
(holdDialogDim()), released by the next window or dialog's init. PM4K's own template has no frame: nothing to size.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import dialog, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def picker(options, frame=True, **kwargs):
    w = dialog.SelectDialog.__new__(dialog.SelectDialog)
    w._props = {}
    w.setProperty = lambda key, value: w._props.__setitem__(key, value)
    w.getProperty = lambda key: w._props.get(key, '')
    dialog.SelectDialog.applyLook(w, kwargs)
    w.options = options
    w.selectedIdx = kwargs.get('selected_idx')
    w.trim = True
    w.onChoice = None
    w.choice = None
    w.optionsList = mock.Mock()
    w.setFocusId = mock.Mock()
    w.doClose = mock.Mock()
    controls = {i: mock.Mock() for i in (200, 201, 202)}
    def getControl(control_id):
        if frame and control_id in controls:
            return controls[control_id]
        raise RuntimeError('Non-Existent Control %d' % control_id)
    w.getControl = getControl
    return w, controls


def items(w):
    return w.optionsList.addItems.call_args[0][0]


class Modern2027SelectDialogTest(KodiTestCase):
    def setUp(self):
        super(Modern2027SelectDialogTest, self).setUp()
        # the Modern (2027) theme: only its templates have the frame
        patcher = mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_frame_fits_the_rows(self):
        w, controls = picker([(str(i), str(i)) for i in range(3)])
        w.showOptions()
        w.optionsList.setHeight.assert_called_with(3 * dialog.SelectDialog.ROW_HEIGHT)
        controls[201].setHeight.assert_called_with(util.vscalei(876))
        controls[200].setPosition.assert_called_with(1290, util.vscalei(103) + util.vscalei(66))

    def test_long_lists_scroll_at_thirteen_rows(self):
        w, _ = picker([(str(i), str(i)) for i in range(20)])
        w.showOptions()
        w.optionsList.setHeight.assert_called_with(util.vscalei(793))

    def test_pm4ks_template_has_no_frame_to_size(self):
        w, _ = picker([('a', 'A')], frame=False)
        w.showOptions()
        w.optionsList.setHeight.assert_not_called()

    def test_pm4ks_themes_never_ask_kodi_for_the_frame(self):
        # Kodi logs an error for every control a window asks for that its template hasn't
        w, _ = picker([('a', 'A')], frame=False)
        w.getControl = mock.Mock(side_effect=RuntimeError('Non-Existent Control 200'))
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            w.showOptions()
        w.getControl.assert_not_called()

    def test_menu_nested_and_beside_sidebar_looks(self):
        w, _ = picker([('a', 'A')], menu=True, nested=True, beside_sidebar=True)
        w.showOptions()
        self.assertEqual(items(w)[0].getProperty('menu'), '1')
        self.assertEqual(w.getProperty('nested'), '1')
        self.assertEqual(w.getProperty('beside_sidebar'), '1')

    def test_the_current_choice_is_marked(self):
        w, _ = picker([('a', 'A'), ('b', 'B'), ('c', 'C', True)], selected_idx=1)
        w.showOptions()
        self.assertEqual([i.getProperty('selected') for i in items(w)], ['', '1', ''])
        self.assertEqual(items(w)[2].getProperty('current'), '1')

    def test_a_held_dim_lasts_until_the_next_window(self):
        w, _ = picker([('a', 'A')], hold_dim=True)
        w.optionsList.getSelectedItem.return_value = SimpleNamespace()
        w.optionsList.getSelectedPosition.return_value = 0
        w.setChoice()
        self.assertEqual(util.getGlobalProperty('dialog_dim'), '1')
        nxt = kodigui.BaseDialog.__new__(kodigui.BaseDialog)
        nxt.started = False
        nxt.onFirstInit = mock.Mock()
        with mock.patch.object(kodigui.xbmcgui, 'getCurrentWindowDialogId', return_value=10123, create=True):
            nxt._onInit()
        self.assertEqual(util.getGlobalProperty('dialog_dim'), '')

    def test_show_options_dialog_passes_the_looks(self):
        with mock.patch.object(dialog.SelectDialog, 'open', return_value=SimpleNamespace(choice=None)) as opened:
            dialog.showOptionsDialog('H', [('a', 'A')], menu=True, nested=True, beside_sidebar=True, hold_dim=True)
        for key in ('menu', 'nested', 'beside_sidebar', 'hold_dim'):
            self.assertIs(opened.call_args.kwargs[key], True)
