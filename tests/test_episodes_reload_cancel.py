"""
A closed show screen stops reloading its episodes.

EpisodesReloadTask fetches the season's episodes in one request, then reloads each one
(streams, media choice: 40-90 ms each on a CoreELEC box). It only checked for
cancellation before the request and after the loop, so closing the screen (which
cancels its tasks) still let all of them reload, and that CPU time landed on the next
screen the user opened.
"""

from types import SimpleNamespace
from unittest.mock import Mock, patch
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import episodes

from .base import KodiTestCase, ensure_plex_interface

ensure_plex_interface()


class EpisodesReloadCancelTest(KodiTestCase):
    def run_task(self, cancel_after):
        task = episodes.EpisodesReloadTask()
        reloaded = []

        def make_episode(key):
            ep = SimpleNamespace(ratingKey=key, mediaChoice=None, server=object())

            def reload(**kwargs):
                reloaded.append(key)
                if len(reloaded) == cancel_after:
                    task.cancel()

            ep.reload = reload
            return ep

        eps = [(make_episode(str(i)), False) for i in range(10)]
        callback = Mock()
        task.setup(eps, callback)
        data = [ET.Element("Video", ratingKey=str(i)) for i in range(10)]
        with (
            patch.object(episodes.plexobjects, "listItems", return_value=data),
            patch.object(episodes.plexapp, "SERVERMANAGER", SimpleNamespace(selectedServer=object())),
        ):
            task.run()
        return reloaded, callback

    def test_cancel_stops_the_remaining_reloads(self):
        reloaded, callback = self.run_task(cancel_after=3)
        self.assertEqual(reloaded, ["0", "1", "2"])
        callback.assert_not_called()

    def test_an_uncancelled_task_reloads_every_episode(self):
        reloaded, callback = self.run_task(cancel_after=None)
        self.assertEqual(len(reloaded), 10)
        callback.assert_called_once()
