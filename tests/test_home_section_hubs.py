# coding=utf-8
"""
Home's own hubs and a selected library - lib/windows/home.py.

Hub data arrives per section, Home's last. When a reload keeps a library selected (the section and hub menus
do that), Home's hubs used to be drawn when they arrived, over the library's.

See test_home_hubs for why abort_requested is set before the import.
"""

from __future__ import absolute_import, unicode_literals

import threading

try:
    from unittest import mock
except ImportError:  # py2
    import mock

import xbmcgui
from kodienv import ENV

ENV.abort_requested = True
from lib.windows.home import HomeWindow  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Section(object):
    def __init__(self, key, title="Section"):
        self.key = key
        self.title = title


class Hubs(list):
    lastUpdated = 0
    invalid = False
    identifier = None


def make_window(last_section=None):
    win = HomeWindow.__new__(HomeWindow)
    win.lock = threading.RLock()
    win.sectionHubs = {}
    win.lastSection = last_section
    win.setBoolProperty = mock.Mock()
    win.showHubs = mock.Mock()
    win.sortHubsByUserOrder = lambda hubs, **kwargs: hubs
    win.hasCrossSectionHubs = lambda key: False
    win.setFocusId = mock.Mock()
    return win


class HomeHubsWhileALibraryIsSelectedTest(KodiTestCase):
    def test_homes_hubs_are_stored_but_not_drawn_over_a_library(self):
        win = make_window(last_section=Section("1", "Movies"))
        home_section = Section(None, "Home")
        hubs = Hubs(["continue"])
        win.sectionHubsCallback(home_section, hubs)
        self.assertEqual(["continue"], list(win.sectionHubs[None]))
        win.showHubs.assert_not_called()

    def test_homes_hubs_are_drawn_when_home_is_selected(self):
        home_section = Section(None, "Home")
        win = make_window(last_section=home_section)
        win.sectionHubsCallback(home_section, Hubs(["continue"]))
        win.showHubs.assert_called_once()

    def test_the_selected_librarys_hubs_are_drawn_when_they_arrive(self):
        movies = Section("1", "Movies")
        win = make_window(last_section=movies)
        win._pendingLibrarySections = 0
        win.sectionHubsCallback(movies, Hubs(["recent"]))
        win.showHubs.assert_called_once()
