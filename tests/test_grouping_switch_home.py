"""Changing a Versions grouping switch marks Home dirty, so its rows rebuild with the new preference."""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp
from lib import version_ranking as ranking
from lib.windows import home, version_settings
from .base import KodiTestCase


class GroupingSwitchHomeTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.server = mock.Mock(uuid='one', sourceType='plex')
        patcher = mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=self.server))
        patcher.start()
        self.addCleanup(patcher.stop)
        win = self.win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win._reloadOnReinit = False
        win.cacheSpoilerSettings = mock.Mock()
        for name in ('onSelectedServerChange', 'displayServerAndUser', 'onAccountOnline', 'checkPlexDirectHosts'):
            setattr(win, name, mock.Mock())
        with mock.patch.object(home.player.PLAYER, 'on'), mock.patch.object(home.util.MONITOR, 'on'):
            win.hookSignals()
        self.addCleanup(self.unhook)

    def unhook(self):
        with mock.patch.object(home.player.PLAYER, 'off'), mock.patch.object(home.util.MONITOR, 'off'):
            self.win.unhookSignals()

    def toggle(self, name):
        return next(c for c in version_settings.controls() if c.ID == 'versions_' + name)

    def test_turning_a_grouping_switch_off_marks_home_dirty(self):
        self.toggle('home').set(False)
        self.assertTrue(self.win._reloadOnReinit)
        self.assertFalse(ranking.enabled(self.server, 'home'))

    def test_turning_it_back_on_marks_home_dirty_too(self):
        self.toggle('continue').set(False)
        self.win._reloadOnReinit = False
        self.toggle('continue').set(True)
        self.assertTrue(self.win._reloadOnReinit)

    def test_a_ranking_criterion_switch_leaves_home_alone(self):
        self.toggle('resolution').set(False)
        self.assertFalse(self.win._reloadOnReinit)
