"""
A watch party in progress ends for this Kodi when Home closes for another session - sign out, another profile or
server, a session Silo ended, exit - not when Home only restarts with its new templates (recompile). Left running,
its room socket kept going on the old server, and a room this Kodi hosted was never ended.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util, watch_together  # noqa: E402
from lib.windows import home, kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class PartyOnCloseTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.party = mock.Mock()
        for patch in (
            mock.patch.object(watch_together, 'PARTY', self.party),
            mock.patch.object(kodigui.BaseWindow, 'doClose'),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        util.setSetting('server_type', 'silo')
        # UM4K keeps PM4K's Home: it closes with its closeOption (PM4K's host closed with _closeSessionWithOption())
        self.window = home.HomeWindow.__new__(home.HomeWindow)

    def close(self, option):
        self.window.closeOption = option
        self.window.doClose()

    def test_closing_for_another_session_leaves_the_party(self):
        for option in ('signout', 'switch', {'switch_server': 'srv-1'}, 'session_ended', 'exit'):
            with self.subTest(option=option):
                self.party.reset_mock()

                self.close(option)

                self.party.leave.assert_called_once_with()

    def test_restarting_home_with_new_templates_keeps_it(self):
        self.close('recompile')

        self.party.leave.assert_not_called()