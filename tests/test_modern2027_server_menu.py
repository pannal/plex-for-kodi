"""
The Modern (2027) unified server choice menu:
- Plex, Silo, and Jellyfin all open the Modern (2027) floating SelectDialog anchored bottom-left beside the
  bottom sidebar server logo button (dialog.SERVER_MENU_ANCHOR = (325, 1056, 'bottom-left'), beside_sidebar=True).
- Plex rows carry local, secure/unreachable/refreshing status icons, shared-owner subtitle, dimmed unreachable
  styling, and active checkmark in option_card_frame.xml.tpl.
- "Switch server" is retired from the user menu across all providers; switching happens via the bottom sidebar
  server logo button (SERVER_BUTTON_ID / SIDEBAR_SERVER_BUTTON_ID).
"""

import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
import xbmcgui

from lib import jellyfin, silo, stored_servers, util  # noqa: E402
from lib.windows import dialog, home, kodigui, windowutils  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface, make_engine  # noqa: E402


def _fake_server(
    uuid,
    name,
    *,
    owned=True,
    owner='',
    reachable=True,
    supported=True,
    secure=True,
    local=False,
    pending=0,
    local_mode=True,
):
    return SimpleNamespace(
        uuid=uuid,
        name=name,
        owned=owned,
        owner=owner,
        isSupported=supported,
        isReachable=lambda: reachable,
        isSecure=secure,
        isLocal=local,
        pendingReachabilityRequests=pending,
        hasLocalModeConnection=lambda: local_mode,
    )


class ServerMenuAnchorAndTemplateTest(KodiTestCase):
    def test_anchor_constant_and_bottom_left_fit_keeps_sidebar_expanded(self):
        self.assertEqual(dialog.SERVER_MENU_ANCHOR, (325, 1056, 'bottom-left'))

        dlg = dialog.SelectDialog.__new__(dialog.SelectDialog)
        dlg.windowId = 13001
        dlg.optionsList = mock.Mock()
        controls = {}
        dlg.getControl = lambda cid: controls.setdefault(cid, mock.Mock())
        with (
            mock.patch.object(windowutils, 'setSidebarFocus') as clear_sidebar,
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
        ):
            dialog.SelectDialog.__init__(
                dlg,
                dialog.SelectDialog.xmlFile,
                '',
                'Main',
                '1080i',
                heading='Switch server',
                options=[('srv-1', 'TheRubys')],
                non_playback=True,
                anchor=dialog.SERVER_MENU_ANCHOR,
                beside_sidebar=True,
            )
            dlg.fitFrame(4)

        # Anchored beside the sidebar keeps the sidebar open and does not double-slide via beside_sidebar property
        clear_sidebar.assert_not_called()
        self.assertEqual(dlg.getProperty('beside_sidebar'), '')
        panel_x, panel_y, panel_w, panel_h = dlg._frameRect
        self.assertEqual(panel_x, 325)
        self.assertEqual(panel_y + panel_h, 1056)
        self.assertEqual(panel_w, dialog.SelectDialog.PANEL_WIDTH)

    def test_beside_sidebar_dialog_opens_sidebar_menu_window_so_libraries_stay_visible(self):
        opened_cls = []

        def fake_open(cls, **kwargs):
            opened_cls.append(cls)
            return SimpleNamespace(choice=None)

        with (
            mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True),
            mock.patch.object(dialog.SidebarMenuDialog, 'open', classmethod(fake_open)),
        ):
            dialog.showOptionsDialog(
                'Switch server',
                [('srv-1', 'TheRubys')],
                non_playback=True,
                anchor=dialog.SERVER_MENU_ANCHOR,
                beside_sidebar=True,
            )
        self.assertEqual(opened_cls, [dialog.SidebarMenuDialog])
        self.assertEqual(dialog.SidebarMenuDialog.xmlFile, 'script-plex-sidebar_menu.xml')

        # Home.showServers() ensures script.plex.sidebar_focus is populated before opening the dialog
        # (including when routed from another screen via HOME:@server before async onFocus fires).
        util.setSetting('server_type', 'plex')
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = True
        win.pickPlexServer = mock.Mock()
        windowutils.setSidebarFocus('')
        win.showServers()
        self.assertEqual(util.getGlobalProperty('sidebar_focus'), 'other')
        win.pickPlexServer.assert_called_once_with()

    def test_option_card_frame_renders_server_status_local_and_unreachable_dim(self):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix='um4k-server-menu-'))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
        root = ET.fromstring(
            engine.compile(
                'script-plex-settings_select_dialog.xml.tpl',
                prepare_template_data('modern-2027', TEMPLATE_CONTEXTS),
            )
        )
        xml = ET.tostring(root, encoding='unicode')
        self.assertIn('ListItem.Property(server.local)', xml)
        self.assertIn('script.plex/home/device/home.png', xml)
        self.assertIn('script.plex/home/device/$INFO[ListItem.Property(server.status)]', xml)
        self.assertIn('ListItem.Property(server.unreachable)', xml)


class ModernPlexServerMenuTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        util.setSetting('server_type', 'plex')

    def _home(self, rail=True):
        win = home.HomeWindow.__new__(home.HomeWindow)
        win.hasRail = rail
        win.lock = mock.MagicMock()
        win.serverList = mock.Mock()
        win.selectServer = mock.Mock()
        win.getControl = mock.Mock()
        win.setFocusId = mock.Mock()
        win.setBoolProperty = mock.Mock()
        win.hubControls = None
        win.closeOption = None
        win._shuttingDown = False
        return win

    def test_plex_opens_anchored_modern_dialog_with_status_icons_and_owner_subtitle(self):
        s_active = _fake_server('u1', 'TheRubys', owned=True, local=True, secure=True)
        s_nas = _fake_server('u2', 'LivingRoom-NAS', owned=True, local=True, secure=True)
        s_shared = _fake_server('u3', 'CinemaVault', owned=False, owner='alex', local=False, secure=True)
        s_down = _fake_server('u4', 'BackupBox', owned=False, owner='maya', reachable=False, secure=False)
        s_check = _fake_server('u5', 'CheckingBox', owned=True, reachable=False, pending=1)
        mgr = SimpleNamespace(
            getServers=lambda: [s_shared, s_active, s_down, s_nas, s_check],
            selectedServer=s_active,
        )
        win = self._home(rail=True)
        with (
            mock.patch.object(home.plexapp, 'SERVERMANAGER', mgr),
            mock.patch.object(home.plexapp, 'refreshResources') as refreshed,
            mock.patch.object(dialog, 'showOptionsDialog', return_value='u3') as shown,
        ):
            win.showServers()

        refreshed.assert_called_once_with()
        win.serverList.replaceItems.assert_not_called()
        args, kwargs = shown.call_args
        self.assertEqual(args[0], 'Switch server')
        self.assertTrue(kwargs['non_playback'])
        self.assertEqual(kwargs['anchor'], dialog.SERVER_MENU_ANCHOR)
        self.assertTrue(kwargs['beside_sidebar'])

        rows = args[1]
        # Owned first (alphabetical), then shared (alphabetical)
        self.assertEqual([r[0] for r in rows], ['u5', 'u2', 'u1', 'u4', 'u3'])
        self.assertEqual(kwargs['selected_idx'], 2)  # TheRubys

        by_id = {r[0]: r for r in rows}
        self.assertEqual(by_id['u1'][1], 'TheRubys')
        self.assertTrue(by_id['u1'][2])
        self.assertEqual(by_id['u1'][3], {'server.local': '1', 'server.status': 'secure.png'})

        self.assertEqual(by_id['u3'][1], ('CinemaVault', 'alex'))
        self.assertFalse(by_id['u3'][2])
        self.assertEqual(by_id['u3'][3], {'server.status': 'secure.png'})

        self.assertEqual(by_id['u4'][1], ('BackupBox', 'maya'))
        self.assertEqual(by_id['u4'][3], {'server.status': 'unreachable.png', 'server.unreachable': '1'})

        self.assertEqual(by_id['u5'][3], {'server.status': 'refreshing.gif'})

        win.selectServer.assert_called_once_with('u3')

    def test_selecting_already_active_reachable_server_or_cancelling_is_noop(self):
        s_active = _fake_server('u1', 'TheRubys', owned=True, local=True, secure=True)
        mgr = SimpleNamespace(getServers=lambda: [s_active], selectedServer=s_active)
        for returned in (None, 'u1'):
            with self.subTest(returned=returned):
                win = self._home(rail=True)
                with (
                    mock.patch.object(home.plexapp, 'SERVERMANAGER', mgr),
                    mock.patch.object(home.plexapp, 'refreshResources'),
                    mock.patch.object(dialog, 'showOptionsDialog', return_value=returned),
                ):
                    win.showServers()
                win.selectServer.assert_not_called()

    def test_mouse_click_on_modern_server_button_does_not_open_legacy_dropdown(self):
        from .modern2027_osd_fixture import Action

        win = self._home(rail=True)
        win.getFocusId = lambda: win.SERVER_BUTTON_ID
        win.showServers = mock.Mock()
        win.checkSectionItem = mock.Mock()
        win._ignoreInput = False
        win._goRootHoldUntil = None
        win._skipNextAction = False
        win.movingSection = False
        win.sectionList = mock.Mock()
        win.sectionList.getSelectedItem.return_value = None
        win.onAction(Action(xbmcgui.ACTION_MOUSE_LEFT_CLICK))
        win.showServers.assert_called_once_with(mouse=True)
        win.setBoolProperty.assert_not_called()


class AnchoredProviderServerMenusAndUserMenuRetirementTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_silo_and_jellyfin_pass_bottom_left_anchor_from_modern_home(self):
        for provider, module in (('silo', silo), ('jellyfin', jellyfin)):
            with self.subTest(provider=provider):
                util.setSetting('server_type', provider)
                win = home.HomeWindow.__new__(home.HomeWindow)
                win.hasRail = True
                win.hubControls = None
                win.closeOption = None
                win.doClose = mock.Mock()
                with (
                    mock.patch.object(module, 'pickServer', return_value='old-srv') as pick,
                    mock.patch.object(module, 'deviceIdentity', return_value='dev'),
                ):
                    win.showServers()
                pick.assert_called_once_with(
                    'dev',
                    dialog_props=None,
                    anchor=dialog.SERVER_MENU_ANCHOR,
                    beside_sidebar=True,
                )
                self.assertEqual(win.closeOption, {'switch_server': 'old-srv'})

    def test_stored_servers_pick_forwards_anchor_and_beside_sidebar(self):
        ENV.settings['test_srv_list'] = '[{"base_url": "http://a.lan:8096", "server_id": "s1", "name": "A"}]'
        sl = stored_servers.ServerList('test_srv_list')
        with mock.patch.object(stored_servers, 'showOptionsDialog', return_value=None) as shown:
            sl.pick(lambda: None, anchor=dialog.SERVER_MENU_ANCHOR, beside_sidebar=True)
        self.assertEqual(shown.call_args.kwargs['anchor'], dialog.SERVER_MENU_ANCHOR)
        self.assertTrue(shown.call_args.kwargs['beside_sidebar'])

    def test_user_menu_retires_switch_server_across_all_providers(self):
        account = mock.Mock(isSignedIn=True, isOffline=False, homeUsers=[mock.Mock()])
        for provider in ('plex', 'silo', 'jellyfin'):
            for has_rail in (True, False):
                with self.subTest(provider=provider, has_rail=has_rail):
                    util.setSetting('server_type', provider)
                    win = home.HomeWindow.__new__(home.HomeWindow)
                    win.hasRail = has_rail
                    with mock.patch.object(home.plexapp, 'ACCOUNT', account):
                        keys = [mli.dataSource for mli in win.userMenuItems()]
                    self.assertNotIn('switch_server', keys)
                    self.assertNotIn('server_selector', keys)


if __name__ == '__main__':
    unittest.main()
