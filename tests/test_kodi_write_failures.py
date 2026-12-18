# coding=utf-8
"""A file Kodi refused to write isn't treated as written.

Kodi's File.write() reports a failed write by returning False, not by raising, so each writer checks the result
(the same as playback_utils.save(), CodeRabbit on #109).
"""

from __future__ import absolute_import, unicode_literals

import os
from unittest import mock

from kodienv import ENV

from lib import advancedsettings, data_cache

from .base import KodiTestCase
from .test_advancedsettings import AdvSingletonMixin, hosts_manager, read_adv, write_adv
from .test_path_mapping import manager


def rejected():
    """Kodi opens the file but refuses the write."""
    handle = mock.Mock()
    handle.write.return_value = False
    return mock.patch.object(advancedsettings.xbmcvfs, 'File', return_value=handle)


class AdvancedSettingsWriteFailureTest(AdvSingletonMixin, KodiTestCase):
    def test_a_rejected_write_keeps_the_old_contents_and_reports_failure(self):
        old = '<advancedsettings><network/></advancedsettings>'
        write_adv(old)
        with rejected():
            written = advancedsettings.adv.write('<advancedsettings><cache/></advancedsettings>')
        self.assertFalse(written)
        self.assertEqual(advancedsettings.adv.getData(), old)
        self.assertEqual(read_adv(), old)
        self.assertTrue(advancedsettings.adv.write('<advancedsettings><cache/></advancedsettings>'))

    def test_hosts_stay_pending_when_they_were_not_written(self):
        write_adv('<advancedsettings>\n</advancedsettings>')
        mgr = hosts_manager()
        with rejected():
            mgr.write({'a.plex.direct': '10.0.0.5'})
        self.assertTrue(mgr.differs)
        self.assertFalse(mgr.hadHosts)


class DataCacheWriteFailureTest(KodiTestCase):
    def test_a_rejected_write_is_logged_as_an_error_not_as_written(self):
        mgr = data_cache.DataCacheManager.__new__(data_cache.DataCacheManager)
        mgr.DATA_CACHES = {'general': {'updated': 2.0}, 'cache': {}}
        mgr.DC_LAST_UPDATE = 1.0
        mgr.DC_PATH = os.path.join(ENV.addon_data_dir, 'data_cache.json')
        with rejected(), mock.patch.object(data_cache, 'LOG') as log, mock.patch.object(data_cache, 'ERROR') as error:
            mgr.storeDataCache()
        log.assert_not_called()
        error.assert_called_once()


class PathMappingWriteFailureTest(KodiTestCase):
    def test_a_rejected_write_is_not_reported_as_saved(self):
        mgr = manager({'Tower': {'/media/': '/mnt/media/'}})
        with rejected():
            self.assertFalse(mgr.save())
        self.assertTrue(mgr.save())


class PlexDirectNoticeTest(KodiTestCase):
    def test_home_does_not_announce_hosts_it_could_not_write(self):
        from lib.windows import home

        connection = mock.Mock(address='https://10-0-0-5.abc.plex.direct:32400', pdHostnameResolved=False)
        server = mock.Mock(activeConnection=connection, connections=[connection], anyPDHostNotResolvable=True)
        server.name = 'Tower'
        window = home.HomeWindow.__new__(home.HomeWindow)
        window._checkingPD = False
        hosts = mock.Mock(diff=['10-0-0-5.abc.plex.direct'], differs=True, hadHosts=False)
        hosts.getHosts.return_value = []
        hosts.write.return_value = False
        settings = {'handle_plexdirect': 'always', 'force_pd_mapping': True}
        with mock.patch.object(home, 'pdm', hosts), mock.patch.object(
            home.util, 'getSetting', side_effect=lambda key, *a, **k: settings.get(key)
        ), mock.patch.object(home.util, 'showNotification') as notice, mock.patch.object(
            home.optionsdialog, 'show'
        ) as dialog:
            window.checkPlexDirectHosts([server], source='myplex')
        hosts.write.assert_called_once_with()
        notice.assert_not_called()
        dialog.assert_not_called()
