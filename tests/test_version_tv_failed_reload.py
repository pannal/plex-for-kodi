"""
A TV queue whose next episode can't be reloaded (deleted, or the server unreachable) stops with a notice instead of
playing the stale copy it had: reloadFailed was set by the reload but never read.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import version_tv  # noqa: E402
from plexnet.serverdecision import DecisionFailure  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class FailedReloadTest(KodiTestCase):
    def prepare(self, fails):
        item = mock.Mock(TYPE='episode', reloadFailed=False)

        def reload(**kwargs):
            item.reloadFailed = fails

        item.softReload = reload
        queue = mock.Mock(versionQueue=True)
        queue.current.return_value = item
        with mock.patch.object(version_tv, 'resolve', return_value=item) as resolve, mock.patch.object(
            version_tv.util, 'showNotification'
        ) as notify, mock.patch.object(version_tv.versions, 'scope', return_value='scope'):
            try:
                return version_tv.prepare(queue), resolve, notify
            except DecisionFailure as failure:
                return failure, resolve, notify

    def test_an_episode_that_could_not_be_reloaded_is_not_played(self):
        # tvstate-m07
        result, resolve, notify = self.prepare(fails=True)
        self.assertIsInstance(result, DecisionFailure)
        resolve.assert_not_called()
        notify.assert_called_once()

    def test_a_reloaded_episode_is_resolved_as_before(self):
        result, resolve, notify = self.prepare(fails=False)
        self.assertNotIsInstance(result, DecisionFailure)
        resolve.assert_called_once()
        notify.assert_not_called()
