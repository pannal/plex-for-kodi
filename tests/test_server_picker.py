"""
The server picker (lib/windows/serverpicker.py) and how start-up uses it (providers.start()):
- a saved server type starts as before, without the picker;
- first start opens the picker with Plex focused; the type chosen is saved once it's ready, a setup given up or failed
  comes back to the picker on that tile, and Back ends the first start;
- Change server type (Home's user menu) opens the picker on the current type; another one is left pending for a fresh
  add-on run, which starts it and saves it once ready, or goes back to the picker on it, Back starting the saved type;
- Switch server's previous server goes to the saved type's start;
- the picker shows Silo, Plex and Jellyfin in that order with their art, logo and accent, and OK picks the focused one.
"""

import os
import re
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import providers, util  # noqa: E402
from lib.windows import home, serverpicker  # noqa: E402

from . import REPO_ROOT  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface, make_engine  # noqa: E402
from .test_provider_user_menu import menuOptions, userMenuHome  # noqa: E402

MEDIA = os.path.join(REPO_ROOT, 'resources', 'skins', 'Main', 'media')


class Start(object):
    """providers.init() double: which server types started, each answering ready or not."""

    def __init__(self, **ready):
        self.ready = ready
        self.calls = []

    def __call__(self, provider_id, previous=None):
        self.calls.append((provider_id, previous))
        return self.ready.get(provider_id, True)


class StartTest(KodiTestCase):
    def start(self, picks, previous=None, **ready):
        init = Start(**ready)
        pick = mock.Mock(side_effect=list(picks))
        with mock.patch.object(providers, 'init', init):
            result = providers.start(pick, previous)
        return result, init.calls, [c.args[0] for c in pick.call_args_list]

    def test_a_saved_server_type_starts_without_the_picker(self):
        providers.setActive('jellyfin')
        self.assertEqual(self.start([]), (True, [('jellyfin', None)], []))

    def test_first_start_picks_with_plex_focused_and_saves_once_ready(self):
        self.assertEqual(self.start(['silo']), (True, [('silo', None)], ['plex']))
        self.assertEqual(providers.activeId(), 'silo')

    def test_a_failed_setup_comes_back_to_its_tile(self):
        result, calls, focused = self.start(['silo', 'plex'], silo=False)
        self.assertEqual((result, calls, focused), (True, [('silo', None), ('plex', None)], ['plex', 'silo']))
        self.assertEqual(providers.activeId(), 'plex')

    def test_back_ends_the_first_start(self):
        self.assertEqual(self.start([None]), (False, [], ['plex']))
        self.assertIsNone(providers.activeId())

    def test_a_pending_type_starts_and_is_saved_once_ready(self):
        providers.setActive('plex')
        providers.setPending('jellyfin')
        self.assertEqual(self.start([]), (True, [('jellyfin', None)], []))
        self.assertEqual(providers.activeId(), 'jellyfin')
        self.assertEqual(util.getSetting(providers.PENDING, ''), '')

    def test_a_pending_type_given_up_goes_back_to_the_saved_one(self):
        providers.setActive('plex')
        providers.setPending('jellyfin')
        result, calls, focused = self.start([None], jellyfin=False)
        self.assertEqual((result, calls, focused), (True, [('jellyfin', None), ('plex', None)], ['jellyfin']))
        self.assertEqual(providers.activeId(), 'plex')
        self.assertEqual(util.getSetting(providers.PENDING, ''), '')

    def test_switch_server_starts_the_saved_type_on_the_new_server(self):
        providers.setActive('silo')
        self.assertEqual(self.start([], previous='old-server'), (True, [('silo', 'old-server')], []))


class PickerWindowTest(KodiTestCase):
    def window(self, focused=None):
        w = serverpicker.ServerPickerWindow.__new__(serverpicker.ServerPickerWindow)
        w.focused = focused or providers.DEFAULT
        w.choice = None
        w.setFocusId = mock.Mock()
        w.doClose = mock.Mock()
        with mock.patch.object(serverpicker.kodigui, 'ManagedControlList') as tiles:
            w.onFirstInit()
        return w, tiles.return_value

    def test_tiles_in_order_with_their_art_logo_and_accent(self):
        w, tiles = self.window()
        items = tiles.addItems.call_args[0][0]
        self.assertEqual([i.dataSource for i in items], ['silo', 'plex', 'jellyfin'])
        self.assertEqual([i.label for i in items], ['Silo', 'Plex', 'Jellyfin'])
        for item in items:
            for prop in ('art', 'blur', 'logo'):
                path = item.getProperty(prop)
                self.assertTrue(os.path.isfile(os.path.join(MEDIA, path)), path)
            self.assertRegex(item.getProperty('accent'), r'^FF[0-9A-F]{6}$')

    def test_focus_starts_on_the_type_asked_for(self):
        for focused, index in (('plex', 1), ('silo', 0), ('jellyfin', 2)):
            with self.subTest(focused):
                _, tiles = self.window(focused)
                tiles.selectItem.assert_called_once_with(index)

    def test_ok_picks_the_focused_tile(self):
        w, tiles = self.window()
        tiles.getSelectedItem.return_value = mock.Mock(dataSource='jellyfin')
        w.onClick(serverpicker.ServerPickerWindow.LIST_ID)
        self.assertEqual(w.choice, 'jellyfin')
        w.doClose.assert_called_once_with()

    def test_pick_answers_the_choice(self):
        with mock.patch.object(serverpicker.ServerPickerWindow, 'open',
                               return_value=mock.Mock(choice='silo')) as opened:
            self.assertEqual(serverpicker.pick('jellyfin'), 'silo')
        self.assertEqual(opened.call_args.kwargs['focused'], 'jellyfin')

    def test_every_texture_the_template_names_ships(self):
        engine = make_engine(self.mktemp())
        engine.apply('modern-colored', lambda *args: None, templates=['server_picker'])
        with open(os.path.join(engine.target_dir, 'script-plex-server_picker.xml'), encoding='utf-8') as fp:
            xml = fp.read()
        textures = set(re.findall(r'>(script\.plex/server_picker/[^<$]+)<', xml))
        textures |= set(re.findall(r'(?:diffuse)="(script\.plex/[^"]+)"', xml))
        self.assertTrue(textures)
        for path in textures:
            self.assertTrue(os.path.isfile(os.path.join(MEDIA, path)), path)

    def test_the_picker_media_stays_small(self):
        folder = os.path.join(MEDIA, 'script.plex', 'server_picker')
        self.assertLess(sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder)), 512 * 1000)


class ChangeServerTypeTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_offered_on_every_server_type(self):
        account = mock.Mock(isSignedIn=True, isOffline=False, homeUsers=[mock.Mock()])
        for server_type in ('plex', 'silo', 'jellyfin'):
            providers.setActive(server_type)
            with self.subTest(server_type), mock.patch.object(home.plexapp, 'ACCOUNT', account):
                win = userMenuHome()
                win.showUserMenu(mouse=True)
                self.assertIn(('server_type', 'Change server type'), menuOptions(win))

    def test_another_type_closes_home_for_it(self):
        providers.setActive('plex')
        win = userMenuHome()
        with mock.patch.object(serverpicker, 'pick', return_value='jellyfin') as pick:
            win.doUserOption('server_type')
        pick.assert_called_once_with('plex')
        self.assertEqual(win.closeOption, {'server_type': 'jellyfin'})
        win.doClose.assert_called_once_with()

    def test_the_same_type_or_back_keeps_home(self):
        providers.setActive('silo')
        for choice in ('silo', None):
            win = userMenuHome()
            with self.subTest(choice=choice), mock.patch.object(serverpicker, 'pick', return_value=choice):
                win.doUserOption('server_type')
            self.assertIsNone(win.closeOption)
            win.doClose.assert_not_called()
