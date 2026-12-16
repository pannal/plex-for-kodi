# coding=utf-8
"""An item without artwork must not be turned into a background request."""
from __future__ import absolute_import

from types import SimpleNamespace
from unittest.mock import patch

from kodienv import ENV

ENV.abort_requested = True
from lib import util
from lib.windows import kodigui
from plexnet.plexobjects import PlexObject, PlexValue
from tests.base import KodiTestCase


class Item(PlexObject):
    def __init__(self, **attrs):
        self._data = None
        for key, value in attrs.items():
            setattr(self, key, PlexValue(value, self))


class UpdateBackgroundFromTest(KodiTestCase):
    def setUp(self):
        KodiTestCase.setUp(self)
        for patcher in (patch.object(util.addonSettings, 'dynamicBackgrounds', True),
                        patch.object(util, 'backgroundFromArt', lambda art, **kw: art and 'url:' + art)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.values = []
        self.window = SimpleNamespace(width=1920, height=1080,
                                      windowSetBackground=lambda value: self.values.append(value) or value)

    def update(self, item):
        return kodigui.BaseWindow.updateBackgroundFrom(self.window, item)

    def test_item_without_any_art_leaves_the_background_alone(self):
        for item in (Item(title='no art'), Item(art='', parentArt='', grandparentArt='')):
            self.assertIsNone(self.update(item))
        self.assertEqual(self.values, [])

    def test_art_is_preferred_then_parent_then_grandparent(self):
        for attrs, expected in (
                (dict(art='/a', parentArt='/p', grandparentArt='/g'), 'url:/a'),
                (dict(art='', parentArt='/p', grandparentArt='/g'), 'url:/p'),
                (dict(grandparentArt='/g'), 'url:/g')):
            with self.subTest(attrs=attrs):
                self.assertEqual(self.update(Item(**attrs)), expected)
