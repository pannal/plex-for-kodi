# coding=utf-8
"""
Group rows in the option picker (lib/windows/dialog.py): SelectDialog.onAction() passes focus over an optionGroup()
row - after Kodi has made the move - and still rounds from one end of the list to the other. The real
methods are bound onto a small double whose list records where it's sent.

Importing lib.windows.* starts lib.player's monitor thread unless abort_requested is set first - same guard the other
lib.windows.* tests use for the same reason.
"""

from __future__ import absolute_import

from kodienv import ENV

ENV.abort_requested = True
from kodi_six import xbmcgui  # noqa: E402
from lib.windows import dialog  # noqa: E402

from .base import KodiTestCase  # noqa: E402

UP, DOWN = xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN


class FakeControl(object):
    def __init__(self, owner):
        self.owner = owner

    def getSelectedPosition(self):
        return self.owner.pos


class FakeList(object):
    def __init__(self, size):
        self.pos = 0
        self.items = size
        self.control = FakeControl(self)

    def size(self):
        return self.items

    def setSelectedItemByPos(self, pos):
        self.pos = pos

    # kodigui.ManagedControlList's, which PM4K's round-robin asks
    def getSelectedPosition(self):
        return self.pos

    def topHasFocus(self):
        return self.pos == 0

    def bottomHasFocus(self):
        return self.pos == self.items - 1


class FakePicker(object):
    D = dialog.SelectDialog
    OPTIONS_LIST_ID = D.OPTIONS_LIST_ID
    onAction, isGroup = D.onAction, D.isGroup

    def __init__(self, options):
        self.options = options
        self.optionsList = FakeList(len(options))
        self.nonPlayback = True
        self.roundRobin = True
        self.lastSelectedItem = 0  # SelectDialog's own start without selected_idx
        self.optionsList.pos = self.lastSelectedItem

    def getFocusId(self):
        return self.OPTIONS_LIST_ID

    def press(self, action):
        """Kodi's own move (onup/ondown are noop at the ends), then the picker's onAction()."""
        if action == UP and self.optionsList.pos > 0:
            self.optionsList.pos -= 1
        elif action == DOWN and self.optionsList.pos < len(self.options) - 1:
            self.optionsList.pos += 1
        try:
            self.onAction(action)
        except AttributeError:
            # kodigui.BaseDialog.onAction() on this double, once the picker had nothing to do
            pass
        return self.optionsList.pos


def picker(*groups):
    """A picker with an optionGroup() row between groups of options."""
    options = []
    for group in groups:
        if options:
            options.append(dialog.optionGroup())
        options.extend((k, k) for k in group)
    return FakePicker(options)


class PassingOverTest(KodiTestCase):
    def test_down_passes_over_a_group_row(self):
        p = picker(['a'], ['b', 'c'])
        self.assertEqual(2, p.press(DOWN))

    def test_up_passes_over_a_group_row(self):
        p = picker(['a'], ['b', 'c'])
        p.optionsList.pos = p.lastSelectedItem = 2
        self.assertEqual(0, p.press(UP))

    def test_still_rounds_from_the_last_to_the_first(self):
        p = picker(['a'], ['b'])
        p.optionsList.pos = p.lastSelectedItem = 2
        self.assertEqual(0, p.press(DOWN))

    def test_still_rounds_from_the_first_to_the_last(self):
        p = picker(['a'], ['b'])
        self.assertEqual(2, p.press(UP))

    def test_a_list_without_groups_moves_as_before(self):
        p = picker(['a', 'b', 'c'])
        self.assertEqual(1, p.press(DOWN))
        self.assertEqual(2, p.press(DOWN))
        self.assertEqual(0, p.press(DOWN))


class WithoutRoundingTest(KodiTestCase):
    """A picker opened with round_robin=False (the Modern (2027) theme's Settings) still knows where focus is, and still passes
    over group rows; it only stops at the ends."""

    def unrounded(self, *groups):
        p = picker(*groups)
        p.roundRobin = False
        return p

    def test_it_keeps_track_of_the_focused_row(self):
        p = self.unrounded(['a', 'b', 'c'])
        p.press(DOWN)
        self.assertEqual(1, p.lastSelectedItem)
        p.press(DOWN)
        self.assertEqual(2, p.lastSelectedItem)
        p.press(UP)
        self.assertEqual(1, p.lastSelectedItem)

    def test_it_stops_at_the_ends(self):
        p = self.unrounded(['a', 'b'])
        self.assertEqual(0, p.press(UP))
        self.assertEqual(0, p.lastSelectedItem)
        p.press(DOWN)
        self.assertEqual(1, p.press(DOWN))
        self.assertEqual(1, p.lastSelectedItem)

    def test_it_passes_over_a_group_row(self):
        p = self.unrounded(['a'], ['b', 'c'])
        self.assertEqual(2, p.press(DOWN))
        self.assertEqual(2, p.lastSelectedItem)