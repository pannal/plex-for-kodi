"""
A watchlist item's availability check asks each of the user's servers for the item (AvailabilityCheckTask). A server
can list it without the media details the AVAILABILITY row shows: no resolution or bitrate for a film, no season count
for a show. The check must still finish: the row names that server without the details, and the watchlist screen's
button row gets focus. Before, the details' formatting raised, which stopped the check before it focused a button,
and the arrow keys did nothing on that screen.
"""

from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import preplay  # noqa: E402
from lib.windows.mixins import watchlist  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def answer(*videos):
    """A /library/all answer: one Video per copy, each with its Media attributes (None leaves one out)."""
    root = ET.Element("MediaContainer", size=str(len(videos)))
    for i, media in enumerate(videos):
        video = ET.SubElement(
            root, "Video", ratingKey=str(100 + i), librarySectionTitle="Movies", originallyAvailableAt="2024-05-01"
        )
        ET.SubElement(video, "Media", **{k: v for k, v in media.items() if v is not None})
    return root


class Server(object):
    def __init__(self, name, *videos):
        self.name = name
        self.uuid = name.lower()
        self.videos = videos

    def query(self, path, **kwargs):
        return answer(*self.videos)


def screen():
    win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
    watchlist.WatchlistUtilsMixin.__init__(win)
    win.wl_enabled = True
    win.lastFocusID = None
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and "1" or "")
    win.setFocusId = mock.Mock()
    return win


class AvailabilityFocusTest(KodiTestCase):
    def check(self, *servers):
        manager = SimpleNamespace(
            connectedServers=list(servers), getServer=lambda uuid: next(s for s in servers if s.uuid == uuid)
        )
        win = screen()
        with mock.patch.object(watchlist.pnUtil, "SERVERMANAGER", manager), mock.patch.object(
            watchlist.plexapp, "SERVERMANAGER", manager
        ), mock.patch.object(
            watchlist.backgroundthread.BGThreader, "addTask", side_effect=lambda task: task.run()
        ), mock.patch.object(
            watchlist.kodigui, "waitForVisibility"
        ):
            win.watchlistItemAvailable(SimpleNamespace(guid="plex://movie/example", type="movie"))
        return win

    def assertFocused(self, win, button):
        self.assertEqual(win.setFocusId.call_args, mock.call(button))
        self.assertEqual(win.props.get("wl_availability_checking"), "")

    def test_a_server_without_media_details_still_ends_the_check_with_focus(self):
        full = Server("PlexServer1", {"videoResolution": "1080", "bitrate": "10240"})
        bare = Server("PlexServer2", {"videoResolution": None, "bitrate": None})
        for servers in ((full, bare), (bare, full)):
            with self.subTest(first=servers[0].name):
                win = self.check(*servers)
                self.assertFocused(win, watchlist.WatchlistUtilsMixin.WL_BTN_MULTIPLE)
                entries = win.props["wl_server_availability_verbose"].split(", ")
                self.assertEqual(len(entries), 2)
                self.assertIn("PlexServer2", entries)
                self.assertTrue(any(e.startswith("PlexServer1: 1080p") for e in entries), entries)

    def test_one_server_without_media_details_is_still_a_single_copy(self):
        win = self.check(Server("PlexServer2", {}))
        self.assertFocused(win, watchlist.WatchlistUtilsMixin.WL_BTN_SINGLE)
        self.assertEqual(win.props["wl_server_availability_verbose"], "PlexServer2")

    def test_a_copy_without_bitrate_doesnt_hide_the_servers_others(self):
        # two copies on one server are sorted by bitrate: one without counts as the lowest, rather than failing the sort
        # and the server counting as not having the item at all
        win = self.check(
            Server(
                "PlexServer1",
                {"videoResolution": "720", "bitrate": None},
                {"videoResolution": "4k", "bitrate": "40960"},
            )
        )
        self.assertFocused(win, watchlist.WatchlistUtilsMixin.WL_BTN_MULTIPLE)
        self.assertEqual([meta["resolution"] for _, meta in win.wl_availability], ["4k", "720"])


class ChooserTest(KodiTestCase):
    def test_the_server_chooser_lists_a_copy_without_media_details(self):
        win = screen()
        win.dialogProps = None
        win.wl_availability = [
            ("PlexServer1", {"type": "movie", "resolution": "1080", "bitrate": "10240", "library_title": "Movies"}),
            ("PlexServer2", {"type": "movie", "resolution": None, "bitrate": None, "library_title": "Films"}),
        ]
        with mock.patch.object(watchlist.dropdown, "showDropdown", return_value=None) as chooser:
            win.wl_item_opener(SimpleNamespace(), mock.Mock())
        displays = [option["display"] for option in chooser.call_args[1]["options"]]
        self.assertTrue(displays[0].startswith("PlexServer1/Movies, 1080p ("), displays)
        self.assertEqual(displays[1], "PlexServer2/Films")


class VerboseTest(KodiTestCase):
    def verbose(self, **meta):
        win = screen()
        return win.wl_item_verbose(
            dict({"type": "movie", "resolution": None, "bitrate": None, "season_count": None}, **meta)
        )

    def test_what_a_server_gave_is_shown(self):
        self.assertTrue(self.verbose(resolution="1080", bitrate="10240").startswith("1080p ("))
        self.assertEqual(self.verbose(resolution="4k"), "4K")
        self.assertEqual(self.verbose(resolution="1080"), "1080p")
        self.assertEqual(self.verbose(bitrate="10240"), watchlist.pnUtil.bitrateToString(10240 * 1024))
        self.assertEqual(self.verbose(type="show", season_count="1"), "1 season")
        self.assertEqual(self.verbose(type="show", season_count="3"), "3 seasons")

    def test_nothing_given_nothing_shown(self):
        self.assertEqual(self.verbose(), "")
        self.assertEqual(self.verbose(type="show"), "")
