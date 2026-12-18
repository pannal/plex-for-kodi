"""
Change server type on the sign-in screens: Plex's (both themes), Silo's sign-in card, Jellyfin's Connect to Server and
Sign in to continue. Someone who picked the wrong server type gets back to the server picker, on that type's tile,
from the screen they landed on, also when that type was the saved one (after signing out), where Back only ends
start-up. Back in the picker then starts the saved type again. Jellyfin's Switch server reuses Connect to Server, and
its user picker reuses Sign in to continue once someone is signed in: neither offers it there.
"""

import os
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV
from silonet.client import Credentials, SiloClient

from lib import jellyfin, plex, providers, silo
from lib.windows import jellyfinsignin, jellyfinuserselect, silosignin
from lib.windows import signin as plexsignin

from .base import KodiTestCase, make_engine
from .silonet_fakes import FakeResponse, FakeSession
from .test_silo_signin import DEVICE, OPTIONS, pinWindow
from .test_silonet_auth import started

CHANGE_LABEL = '35406'  # "Change server type", Home's user menu entry
BACK_LABEL = '35422'  # "Back to media center selection", the sign-in screens' button


class Start:
    """providers.init() double: which server types started; each answers ready, or the sign-in screen's Change
    server type (CHANGE) the first time it starts."""

    CHANGE = 'change'

    def __init__(self, **ready):
        self.ready = ready
        self.calls = []

    def __call__(self, provider_id, previous=None):
        self.calls.append((provider_id, previous))
        answer = self.ready.get(provider_id, True)
        if answer == self.CHANGE:
            self.ready[provider_id] = True
            raise providers.ChangeServerType()
        return answer


class StartTest(KodiTestCase):
    def start(self, picks, previous=None, **ready):
        init = Start(**ready)
        pick = mock.Mock(side_effect=list(picks))
        with mock.patch.object(providers, 'init', init):
            result = providers.start(pick, previous)
        return result, init.calls, [c.args[0] for c in pick.call_args_list]

    def test_the_saved_types_sign_in_opens_the_picker_on_its_tile(self):
        providers.setActive('silo')
        result = self.start(['plex'], silo=Start.CHANGE)
        self.assertEqual(result, (True, [('silo', None), ('plex', None)], ['silo']))
        self.assertEqual(providers.activeId(), 'plex')

    def test_back_in_that_picker_starts_the_saved_type_again(self):
        providers.setActive('silo')
        result = self.start([None], silo=Start.CHANGE)
        self.assertEqual(result, (True, [('silo', None), ('silo', None)], ['silo']))
        self.assertEqual(providers.activeId(), 'silo')

    def test_a_chosen_types_sign_in_comes_back_to_its_tile(self):
        result = self.start(['jellyfin', 'silo'], jellyfin=Start.CHANGE)
        self.assertEqual(result, (True, [('jellyfin', None), ('silo', None)], ['plex', 'jellyfin']))
        self.assertEqual(providers.activeId(), 'silo')

    def test_switch_servers_sign_in_opens_the_picker_too(self):
        providers.setActive('jellyfin')
        result = self.start(['plex'], previous='old-server', jellyfin=Start.CHANGE)
        self.assertEqual(result, (True, [('jellyfin', 'old-server'), ('plex', None)], ['jellyfin']))


class PlexSignInTest(KodiTestCase):
    def window(self):
        window = plexsignin.PinLoginWindow.__new__(plexsignin.PinLoginWindow)
        window.abort = window.goLocal = window.changeType = False
        return window

    def test_the_button_asks_for_another_type(self):
        window = self.window()
        window.onClick(window.CHANGE_TYPE_BUTTON_ID)
        self.assertTrue(window.changeType)
        self.assertFalse(window.abort or window.goLocal)

    def test_sign_in_leaves_for_the_picker_and_drops_the_code(self):
        back = mock.Mock()
        window = SimpleNamespace(abort=False, goLocal=False, changeType=True, setPin=mock.Mock(), doClose=mock.Mock())
        pin = mock.Mock(pin='ABCD', **{'finished.return_value': False})
        with mock.patch.object(plexsignin.SignInBackground, 'create', return_value=back), \
                mock.patch.object(plexsignin.PinLoginWindow, 'create', return_value=window), \
                mock.patch.object(plex.myplex, 'PinLogin', return_value=pin), \
                mock.patch('lib.windows.background.setSplash'), \
                mock.patch('lib.windows.background.setBusy'), \
                self.assertRaises(providers.ChangeServerType):
            plex.authorize()
        pin.abort.assert_called_once_with()
        window.doClose.assert_called_once_with()
        back.doClose.assert_called_once_with()


class SiloSignInTest(KodiTestCase):
    def signIn(self, window, session, reachable=True):
        client = SiloClient('http://silo.lan:8090', DEVICE, Credentials(), session=session)
        with mock.patch.object(silosignin.PinLoginWindow, 'create', return_value=window), \
                self.assertRaises(providers.ChangeServerType):
            silo.signIn(client, 'http://silo.lan:8090', reachable=reachable)

    def test_the_card_leaves_for_the_picker_and_withdraws_its_code(self):
        window = pinWindow()
        setCode = window.setCode

        def showCode(code):
            setCode(code)
            window.onClick(window.CHANGE_TYPE_ID)

        window.setCode = showCode
        session = FakeSession(*OPTIONS, started(), FakeResponse(200, {'status': 'canceled'}))
        self.signIn(window, session)
        self.assertTrue(session.calls[-1]['url'].endswith('/api/v2/auth/device/cancel'))
        self.assertTrue(window.closed)

    def test_an_unreachable_servers_card_offers_it_too(self):
        window = pinWindow()
        window.onClick(window.CHANGE_TYPE_ID)
        self.signIn(window, FakeSession(), reachable=False)
        self.assertTrue(window.closed)


def connectWindow(click=None):
    window = jellyfinsignin.PinLoginWindow.__new__(jellyfinsignin.PinLoginWindow)
    window._closing = False
    window._winID = None
    window.windowId = 13002
    window.closed = False
    window.setFocusId = lambda controlID: None
    window.doClose = lambda: setattr(window, 'closed', True)
    window.modal = lambda: click and window.onClick(click)
    return window


class JellyfinConnectTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        patch = mock.patch.object(jellyfin.discovery, 'discover', return_value=[])
        patch.start()
        self.addCleanup(patch.stop)

    def test_first_runs_connect_to_server_leaves_for_the_picker(self):
        window = connectWindow(click=jellyfinsignin.PinLoginWindow.CHANGE_TYPE_ID)
        with mock.patch.object(jellyfinsignin.PinLoginWindow, 'create', return_value=window), \
                self.assertRaises(providers.ChangeServerType):
            jellyfin.init(session=FakeSession())
        self.assertEqual(ENV.window_props[13002].get('change.type'), '1')
        self.assertTrue(window.closed)

    def test_switch_servers_connect_to_server_does_not_offer_it(self):
        window = connectWindow()
        with mock.patch.object(jellyfinsignin.PinLoginWindow, 'create', return_value=window):
            self.assertIsNone(jellyfin.connectToServer(jellyfin.deviceIdentity(), address='http://a.lan:8096'))
        self.assertEqual(ENV.window_props[13002].get('change.type', ''), '')


class JellyfinSignInToContinueTest(KodiTestCase):
    def window(self, signedIn):
        window = jellyfinuserselect.UserSelectWindow.__new__(jellyfinuserselect.UserSelectWindow)
        window._closing = False
        window._winID = None
        window.windowId = 13003
        window._qc = 0
        window.selected = False
        window.setFocusId = lambda controlID: None
        window.doClose = mock.Mock()
        window.userList = mock.MagicMock(__len__=lambda self: 0)
        account = SimpleNamespace(isSignedIn=signedIn, homeUsers=[], ID=None)
        with mock.patch.object(jellyfinuserselect.plexapp, 'ACCOUNT', account):
            window.start()
        return window

    def test_offered_until_someone_signs_in(self):
        self.window(signedIn=False)
        self.assertEqual(ENV.window_props[13003].get('change.type'), '1')
        self.window(signedIn=True)
        self.assertEqual(ENV.window_props[13003].get('change.type'), '')

    def test_it_leaves_for_the_picker(self):
        window = self.window(signedIn=False)
        window.onClick(window.CHANGE_TYPE_ID)
        window.doClose.assert_called_once_with()
        with mock.patch.object(jellyfinuserselect, 'start', return_value=window.selected), \
                self.assertRaises(providers.ChangeServerType):
            jellyfin.signInScreen()


class TemplatesTest(KodiTestCase):
    """Each screen draws the button under the id its window answers, labelled Change server type, and the remote
    reaches it from the screen's other buttons."""

    def rendered(self, theme, name):
        engine = make_engine(self.mktemp())
        engine.apply(theme, lambda *args: None, templates=[name])
        with open(os.path.join(engine.target_dir, f'script-plex-{name}.xml'), encoding='utf-8') as fp:
            return ET.fromstring(fp.read())

    def assertReachableButton(self, root, controlID, label):
        controls = {c.get('id'): c for c in root.iter('control') if c.get('id')}
        button = controls.get(str(controlID))
        self.assertIsNotNone(button, controlID)
        self.assertEqual(button.get('type'), 'button')
        self.assertIn(label, button.findtext('label') or '')
        moves = [m.text for c in controls.values() if c is not button
                 for m in c if m.tag in ('onup', 'ondown', 'onleft', 'onright')]
        self.assertIn(str(controlID), moves)

    def test_plex_in_both_themes(self):
        for theme in ('modern-colored', 'modern-2027'):
            with self.subTest(theme=theme):
                self.assertReachableButton(self.rendered(theme, 'pin_login'),
                                           plexsignin.PinLoginWindow.CHANGE_TYPE_BUTTON_ID, BACK_LABEL)

    def test_the_label_fits_and_the_bottom_row_does_not_overlap(self):
        for theme, name, controlID in (('modern-2027', 'pin_login', plexsignin.PinLoginWindow.CHANGE_TYPE_BUTTON_ID),
                                       ('modern-colored', 'silo_signin', silosignin.PinLoginWindow.CHANGE_TYPE_ID)):
            with self.subTest(name=name):
                root = self.rendered(theme, name)
                button = next(c for c in root.iter('control') if c.get('id') == str(controlID))
                self.assertGreaterEqual(int(button.findtext('width')), 440)  # "Back to media center selection"
                row = [c for c in root.findall('./controls/control')
                       if c.findtext('posy') == button.findtext('posy') and c.findtext('posx')]
                spans = sorted((int(c.findtext('posx')), int(c.findtext('posx')) + int(c.findtext('width')))
                               for c in row)
                for (_, end), (start, _) in zip(spans, spans[1:]):
                    self.assertLessEqual(end, start, spans)

    def test_silo_and_jellyfin(self):
        for name, controlID in (('silo_signin', silosignin.PinLoginWindow.CHANGE_TYPE_ID),
                                ('jellyfin_signin', jellyfinsignin.PinLoginWindow.CHANGE_TYPE_ID),
                                ('jellyfin_user_select', jellyfinuserselect.UserSelectWindow.CHANGE_TYPE_ID)):
            with self.subTest(name=name):
                self.assertReachableButton(self.rendered('modern-colored', name), controlID,
                                           'Window.Property(label.changetype)')
