"""
List items are built offscreen; once in a list, writes go through the list's own item.

Every xbmcgui.ListItem setter takes Kodi's GUI lock unless the item was created with
offscreen=True. Filling a show screen's 23 episodes made ~700 locked setProperty calls,
each waiting ~2 ms for the render thread: about 1.5 s on a CoreELEC box. Items are
filled before they reach a list, so they are created offscreen; after _takeListItem()
hands one to a list, writes use the list's item (control.getListItem()), which Kodi
returns locked, so an item on screen is never written without the GUI lock.
"""

from typing import ClassVar
from unittest.mock import patch

import xbmcgui

from lib.windows import kodigui

from .base import KodiTestCase


class RecordingListItem(xbmcgui.ListItem):
    created: ClassVar[list] = []

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.offscreen = kwargs.get("offscreen", False)
        RecordingListItem.created.append(self)


class FakeManager:
    def __init__(self):
        self._properties = {}
        self.onscreen = xbmcgui.ListItem()
        self.lookups = 0

    def getListItemFromManagedItem(self, mli):
        self.lookups += 1
        return self.onscreen


class OffscreenItemsTest(KodiTestCase):
    def test_items_are_built_offscreen(self):
        RecordingListItem.created = []
        with patch.object(kodigui.xbmcgui, "ListItem", RecordingListItem):
            kodigui.ManagedListItem("label")
        self.assertTrue(RecordingListItem.created[-1].offscreen)

    def test_writes_after_joining_a_list_use_the_lists_item(self):
        mli = kodigui.ManagedListItem("label")
        mli.setProperty("before", "1")
        manager = FakeManager()
        handed = mli._takeListItem(manager, '7')  # the list hands out string ids (_nextID())
        self.assertEqual(handed.getProperty("before"), "1")
        mli.setProperty("after", "2")
        mli.setProperty("again", "3")
        self.assertEqual(manager.onscreen.getProperty("after"), "2")
        self.assertEqual(manager.onscreen.getProperty("again"), "3")
        self.assertEqual(handed.getProperty("after"), "")
        self.assertEqual(manager.lookups, 1)
