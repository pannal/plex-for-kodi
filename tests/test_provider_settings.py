"""
Settings by server type: on a Silo or Jellyfin server the settings screen has no Network section (plex.tv and Plex
server connections), and hides what only Plex reads - its transcoder's subtitle burning, subtitle auto-sync, cinema
trailers and pre-rolls, its request cache, and on Jellyfin (no watchlist) the watchlist - keeping their defaults for
the code that still reads them. A show's playback settings drop auto-sync there too. Plex shows everything as before.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexapp  # noqa: E402

from lib import playback_utils, util  # noqa: E402
from lib.windows import playbacksettings, settings  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

PLEX_ONLY = {'burn_subtitles', 'burn_ssa', 'auto_sync', 'preplay_preroll', 'preplay_preroll_first', 'preplay_trailers',
             'cache_requests', 'persist_requests_cache'}
WATCHLIST = {'use_watchlist', 'watchlist_auto_remove'}


def settingsWindow():
    w = settings.SettingsWindow.__new__(settings.SettingsWindow)
    w.settings = settings.Settings()
    w.sectionList = mock.Mock()
    w.settingsList = mock.Mock()
    return w


def sections(w):
    w.showSections()
    return [mli.dataSource for mli in w.sectionList.addItems.call_args[0][0]]


def shown(w):
    ids = set()
    for section in sections(w):
        w.settingsList.reset_mock()
        w.showSettings(section)
        if w.settingsList.addItems.called:
            ids |= {mli.dataSource.ID for mli in w.settingsList.addItems.call_args[0][0]}
    return ids


class ProviderSettingsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        # About shows the server's version: a string, as Kodi 22 needs for a label
        patch = mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=mock.Mock(rawVersion='1.40.0')))
        patch.start()
        self.addCleanup(patch.stop)

    def test_plex_shows_every_section_and_setting(self):
        util.setSetting('server_type', 'plex')
        w = settingsWindow()
        self.assertIn('network', sections(w))
        self.assertLessEqual({'burn_subtitles', 'cache_requests', 'use_watchlist'}, shown(w))

    def test_silo_and_jellyfin_have_no_network_section(self):
        for server_type in ('silo', 'jellyfin'):
            util.setSetting('server_type', server_type)
            with self.subTest(server_type):
                self.assertNotIn('network', sections(settingsWindow()))

    def test_silo_hides_what_only_plex_reads(self):
        util.setSetting('server_type', 'silo')
        ids = shown(settingsWindow())
        self.assertEqual(set(), PLEX_ONLY & ids)
        self.assertIn('use_watchlist', ids)  # a Silo server keeps its own watchlist

    def test_jellyfin_also_hides_the_watchlist(self):
        util.setSetting('server_type', 'jellyfin')
        self.assertEqual(set(), (PLEX_ONLY | WATCHLIST) & shown(settingsWindow()))

    def test_a_hidden_setting_keeps_its_default(self):
        util.setSetting('server_type', 'jellyfin')
        shown(settingsWindow())
        self.assertEqual(util.getSetting('cache_requests'), [])
        self.assertIs(util.getSetting('use_watchlist'), True)

    def test_modern_show_playback_choices_keep_binge_and_skip_settings_exclusive(self):
        util.setSetting('server_type', 'plex')
        manager = mock.Mock(return_value=playback_utils.PlaybackSettings(*[False] * 7))
        manager.transMap = playback_utils.TRANS_MAP
        show = mock.Mock(defaultTitle='Show')

        def choose(heading, rows, on_choice, **kwargs):
            key = next(key for key, label, active, *_ in rows if key not in ('auto_sync', 'binge_mode'))
            on_choice('auto_sync')
            on_choice(key)
            rows, pos = on_choice('binge_mode')
            self.assertEqual(rows[pos][0], 'binge_mode')
            self.assertEqual({key for key, label, active, *_ in rows if active}, {'binge_mode', 'auto_sync'})
            rows, pos = on_choice(key)
            self.assertEqual({key for key, label, active, *_ in rows if active}, {key, 'auto_sync'})

        with mock.patch.object(playbacksettings, 'INTERFACE', SimpleNamespace(playbackManager=manager)), \
                mock.patch.object(playbacksettings.dialog, 'showOptionsDialog', side_effect=choose):
            playbacksettings.PlaybackSettingsMixin().playbackSettings(show)
        self.assertEqual(manager.call_count, 2)
        self.assertFalse(manager.call_args.kwargs['kv_dict']['binge_mode'])

    def test_a_shows_playback_settings_drop_auto_sync_off_plex(self):
        for server_type, offered in (('plex', True), ('silo', False), ('jellyfin', False)):
            util.setSetting('server_type', server_type)
            manager = mock.Mock(return_value=playback_utils.PlaybackSettings(*[False] * 7))
            manager.transMap = playback_utils.TRANS_MAP
            with self.subTest(server_type), \
                    mock.patch.object(playbacksettings, 'INTERFACE', SimpleNamespace(playbackManager=manager)), \
                    mock.patch.object(playbacksettings.dropdown, 'showDropdown', return_value=None) as dd:
                playbacksettings.PlaybackSettingsMixin().playbackSettings(mock.Mock(defaultTitle='Show'), (0, 0), False)
            self.assertEqual('auto_sync' in [o['key'] for o in dd.call_args[0][0]], offered)
