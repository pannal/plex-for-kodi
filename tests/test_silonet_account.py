"""
The signed-in Silo account (silonet.account.SiloAccount) as PM4K's screens use plexapp.ACCOUNT: household profiles
as home users (GET /api/v2/profiles), the acting profile's name and lock, switching profiles with a PIN
(POST /api/v2/profiles/{id}/verify-pin), a PIN session or the login session ending, and signing out.
"""

from unittest import mock

from plexnet import util as pnUtil
from silonet.account import SiloAccount
from silonet.client import Credentials, SiloClient
from silonet.errors import SiloAuthError, SiloError

from .base import KodiTestCase
from .silonet_fakes import RoutedSession, problem
from .silonet_items import BASE, DEVICE

PROFILES = {
    'items': [
        {'id': 'p1', 'name': 'Alice', 'avatar_url': '/api/v2/avatars/p1.x', 'is_primary': True},
        {'id': 'p2', 'name': 'Kid', 'has_pin': True, 'is_child': True},
    ]
}


class AccountTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.changes = []
        self.credentials = Credentials('A1', 'R1', 'p1', onChange=self.changes.append)
        self.session = RoutedSession(BASE, {'GET /api/v2/profiles': PROFILES})
        self.client = SiloClient(BASE, DEVICE, self.credentials, session=self.session)
        self.account = SiloAccount(self.client, {'username': 'alice', 'role': 'admin'})
        self.app = mock.Mock()
        for name, value in (('APP', self.app), ('ACCOUNT', None)):
            patcher = mock.patch.object(pnUtil, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)


class ProfilesTest(AccountTestCase):
    def test_household_profiles_are_home_users(self):
        self.account.updateHomeUsers()

        self.assertEqual(
            [(u.id, u.title, u.thumb, u.isProtected, u.isAdmin, u.isChild) for u in self.account.homeUsers],
            [('p1', 'Alice', '/api/v2/avatars/p1.x', False, True, False), ('p2', 'Kid', '', True, False, True)],
        )
        self.assertNotIn('X-Profile-Id', self.session.calls[0]['headers'])

    def test_the_acting_profile(self):
        self.account.refreshAccount()

        self.assertEqual(
            (self.account.ID, self.account.title, self.account.thumb, self.account.isProtected),
            ('p1', 'Alice', '/api/v2/avatars/p1.x', False),
        )
        self.assertEqual(self.account.getHomeUser('p2').title, 'Kid')
        self.assertIsNone(self.account.getHomeUser('p9'))

    def test_before_the_profiles_are_known(self):
        self.assertEqual((self.account.title, self.account.thumb, self.account.isProtected), ('alice', '', False))

    def test_the_account_itself(self):
        self.assertEqual(
            (
                self.account.isSignedIn,
                self.account.authToken,
                self.account.isAdmin,
                self.account.username,
                self.account.hasPlexPass(),
                self.account.safeUserThumb('p1'),
                self.account.safeUserThumb('p1', '/t'),
            ),
            (True, 'A1', True, 'alice', True, '', '/t'),
        )
        self.assertFalse(SiloAccount(self.client).isAdmin)
        self.assertEqual(SiloAccount(self.client).username, '')


class SwitchingTest(AccountTestCase):
    def setUp(self):
        super().setUp()
        self.account.updateHomeUsers()

    def test_a_profile_without_a_pin(self):
        self.credentials.profileId = 'p2'

        self.assertTrue(self.account.switchHomeUser('p1'))

        self.assertEqual((self.credentials.profileId, self.credentials.profileToken), ('p1', None))
        self.assertEqual((self.account.switchUser, self.account.isAuthenticated, len(self.changes)), (True, True, 1))
        self.assertEqual(len(self.session.calls), 1)  # only the profile list

    def test_a_pin_unlocks_a_protected_profile(self):
        self.session.routes['POST /api/v2/profiles/p2/verify-pin'] = {'valid': True, 'profile_token': 'PT'}
        self.session.routes['GET /api/v2/catalog/items/movie-1'] = {}

        self.assertTrue(self.account.switchHomeUser('p2', pin='1234'))
        self.client.request('GET', '/api/v2/catalog/items/movie-1')

        self.assertEqual(self.session.sent('POST /api/v2/profiles/p2/verify-pin'), [{'pin': '1234'}])
        headers = self.session.calls[-1]['headers']
        self.assertEqual((headers['X-Profile-Id'], headers['X-Profile-Token']), ('p2', 'PT'))
        self.assertTrue(self.account.isProtected)

    def test_a_wrong_pin_keeps_the_profile(self):
        self.session.routes['POST /api/v2/profiles/p2/verify-pin'] = {'valid': False}

        self.assertFalse(self.account.switchHomeUser('p2'))

        self.assertEqual(self.session.sent('POST /api/v2/profiles/p2/verify-pin'), [{'pin': ''}])
        self.assertEqual((self.credentials.profileId, self.account.switchUser, self.changes), ('p1', False, []))

    def test_the_active_account_tells_the_app(self):
        playback = mock.Mock()
        with mock.patch.object(pnUtil, 'ACCOUNT', self.account), mock.patch.object(
            pnUtil, 'INTERFACE', mock.Mock(playbackManager=playback)
        ):
            self.account.switchHomeUser('p1')

        playback.setUserID.assert_called_once_with(self.account, reallyChanged=True)
        self.app.trigger.assert_called_once_with('account:response')

    def test_another_account_tells_no_one(self):
        self.account.switchHomeUser('p1')

        self.app.trigger.assert_not_called()


class SessionEndTest(AccountTestCase):
    def test_a_pin_session_ending_closes_home_once(self):
        self.credentials.profileToken = 'PT'
        self.account.isAuthenticated = True
        self.session.routes['GET /api/v2/catalog/items/movie-1'] = problem(403, 'profile_verification_required')
        for attempt in range(2):
            with self.subTest(attempt=attempt), self.assertRaises(SiloError):
                self.client.request('GET', '/api/v2/catalog/items/movie-1')

        self.assertIsNone(self.credentials.profileToken)
        self.assertEqual(len(self.changes), 2)
        self.app.trigger.assert_called_once_with('account:verification_required')
        self.assertFalse(self.account.isAuthenticated)

    def test_another_403_is_not_a_pin_session(self):
        self.credentials.profileToken = 'PT'
        self.session.routes['GET /api/v2/catalog/items/movie-1'] = problem(403, 'forbidden')

        with self.assertRaises(SiloError):
            self.client.request('GET', '/api/v2/catalog/items/movie-1')

        self.assertEqual(self.credentials.profileToken, 'PT')

    def test_a_refused_refresh_ends_the_session(self):
        self.session.routes['GET /api/v2/catalog/items/movie-1'] = problem(401, 'unauthorized')
        self.session.routes['POST /api/v2/auth/refresh'] = problem(401, 'invalid_refresh_token')

        with self.assertRaises(SiloAuthError):
            self.client.request('GET', '/api/v2/catalog/items/movie-1')

        self.app.trigger.assert_called_once_with('account:session_ended')

    def test_signing_out(self):
        self.account.updateHomeUsers()
        self.account.isAuthenticated = True
        for answer in (None, problem(503, 'unavailable')):
            with self.subTest(answer=answer):
                self.credentials.accessToken, self.credentials.refreshToken = 'A1', 'R1'
                self.session.routes['POST /api/v2/auth/logout'] = answer

                self.account.signOut()

                self.assertEqual(
                    (self.credentials.accessToken, self.credentials.refreshToken, self.credentials.profileToken),
                    (None, None, None),
                )
                self.assertEqual((self.account.homeUsers, self.account.isAuthenticated), ([], False))
        logout = [c for c in self.session.calls if c['path'] == '/api/v2/auth/logout']
        self.assertEqual(len(logout), 2)
        self.assertNotIn('X-Profile-Id', logout[0]['headers'])
