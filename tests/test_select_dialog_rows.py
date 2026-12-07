"""
The option picker's rows (lib/windows/dialog.py SelectDialog), as Watch together's screens use them:
- optionGroup() is a heading row (the 'group' property), never chosen;
- an option with a third element has its own tick (the 'current' property) - a list of who's ready, say - while a
  plain option stays as PM4K draws it;
- on_choice(key) may answer new rows (and the row to focus) to redraw the picker in place, or None to close it on key.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import dialog  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def picker(options, on_choice=None, selected_idx=None):
    """A SelectDialog with its list and window calls replaced, holding options."""
    w = dialog.SelectDialog.__new__(dialog.SelectDialog)
    w.options = options
    w.selectedIdx = selected_idx
    w.trim = True
    w.onChoice = on_choice
    w.choice = None
    w.optionsList = mock.Mock()
    w.setFocusId = mock.Mock()
    w.doClose = mock.Mock()
    w.hasFrame = False  # PM4K's template: no Modern (2027) card frame to size
    return w


def shown(w):
    return w.optionsList.addItems.call_args[0][0]


class RowsTest(KodiTestCase):
    def test_a_group_row_is_a_heading(self):
        w = picker([('a', 'A'), dialog.optionGroup('In the party'), ('b', 'B')])
        w.showOptions()
        heading = shown(w)[1]
        self.assertEqual(heading.label, 'In the party')
        self.assertEqual(heading.getProperty('group'), '1')
        self.assertIsNone(heading.dataSource)
        self.assertEqual(shown(w)[0].getProperty('group'), '')

    def test_an_option_with_its_own_tick(self):
        w = picker([('a', 'Alice', True), ('b', 'Bob', False), ('c', 'Carol')], selected_idx=2)
        w.showOptions()
        self.assertEqual([i.getProperty('current') for i in shown(w)], ['1', '', ''])

    def test_choosing_a_group_row_does_nothing(self):
        w = picker([('a', 'A'), dialog.optionGroup('Group'), ('b', 'B')])
        w.optionsList.getSelectedItem.return_value = SimpleNamespace()
        w.optionsList.getSelectedPosition.return_value = 1
        w.setChoice()
        self.assertIsNone(w.choice)
        w.doClose.assert_not_called()

    def test_on_choice_redraws_in_place(self):
        rows = [('ready', 'Ready', True), ('leave', 'Leave')]
        w = picker([('ready', 'Ready', False), ('leave', 'Leave')], on_choice=lambda key: (rows, 0))
        w.optionsList.getSelectedItem.return_value = SimpleNamespace()
        w.optionsList.getSelectedPosition.return_value = 0
        w.setChoice()
        w.doClose.assert_not_called()
        self.assertIs(w.options, rows)
        self.assertEqual(shown(w)[0].getProperty('current'), '1')
        w.optionsList.selectItem.assert_called_with(0)

    def test_on_choice_none_closes_on_the_choice(self):
        w = picker([('ready', 'Ready'), ('leave', 'Leave')], on_choice=lambda key: None)
        w.optionsList.getSelectedItem.return_value = SimpleNamespace()
        w.optionsList.getSelectedPosition.return_value = 1
        w.setChoice()
        self.assertEqual(w.choice, 'leave')
        w.doClose.assert_called_once_with()

    def test_show_options_dialog_passes_on_choice(self):
        def onChoice(key):
            return None

        with mock.patch.object(dialog.SelectDialog, 'open', return_value=SimpleNamespace(choice='a')) as opened:
            self.assertEqual(dialog.showOptionsDialog('Heading', [('a', 'A')], on_choice=onChoice), 'a')
        self.assertIs(opened.call_args.kwargs['on_choice'], onChoice)
