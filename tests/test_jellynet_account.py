"""
Jellyfin users on this Kodi (JellyfinAccount, the plexapp.ACCOUNT of a Jellyfin server): the user list from
GET /Users/Public plus signed-in users it hides, switching to a user with a kept token or by signing them in, each user
keeping their own token, a refused session dropping only the active user, and signing out.
"""

from unittest import mock

from jellynet.account import JellyfinAccount
from jellynet.client import JellyfinClient
from jellynet.errors import JellyfinAuthError
from plexnet import util as pnUtil

from .base import KodiTestCase
from .jellynet_fakes import RoutedSession, problem
from .jellynet_items import BASE, IDENTITY, jid

ALICE, BOB, CAROL, HIDDEN = jid(1), jid(2), jid(3), jid(4)
PUBLIC = [
    {
        'Id': ALICE,
        'Name': 'Alice',
        'HasPassword': True,
        'PrimaryImageTag': 'a-tag',
        'Policy': {'IsAdministrator': True},
    },
    {'Id': BOB, 'Name': 'Bob', 'HasPassword': False, 'Policy': {}},
    {'Id': CAROL, 'Name': 'Carol', 'HasPassword': True},
    {'Name': 'No id'},
]
SESSIONS = {
    ALICE: {'user_id': ALICE, 'username': 'Alice', 'access_token': 'TA', 'is_admin': True, 'has_password': True},
    HIDDEN: {
        'user_id': HIDDEN,
        'username': 'Hidden',
        'access_token': 'TH',
        'is_admin': False,
        'has_password': True,
        'primary_image_tag': 'h-tag',
    },
}


def login_answer(user_id, name, token):
    return {'AccessToken': token, 'ServerId': 'srv-1', 'User': {'Id': user_id, 'Name': name, 'Policy': {}}}


class AccountTestCase(KodiTestCase):
    def account(self, routes=None, sessions=SESSIONS, active=ALICE):
        self.session = RoutedSession(BASE, routes)
        self.client = JellyfinClient(BASE, IDENTITY, session=self.session)
        self.changes = []
        account = JellyfinAccount(
            self.client,
            sessions={uid: dict(data) for uid, data in sessions.items()},
            active_user_id=active,
            on_change=lambda sessions, active_id: self.changes.append((sorted(sessions), active_id)),
        )
        return account


class UserListTest(AccountTestCase):
    def test_public_users_and_signed_in_hidden_users(self):
        account = self.account({'GET /Users/Public': PUBLIC})

        account.updateHomeUsers()

        self.assertEqual(
            [(u.id, u.title, u.isProtected, u.isAdmin, u.thumb) for u in account.homeUsers],
            [
                (ALICE, 'Alice', True, True, f'{BASE}/Users/{ALICE}/Images/Primary?tag=a-tag'),
                (BOB, 'Bob', False, False, ''),
                (CAROL, 'Carol', True, False, ''),
                (HIDDEN, 'Hidden', True, False, f'{BASE}/Users/{HIDDEN}/Images/Primary?tag=h-tag'),
            ],
        )

    def test_changed_public_details_update_the_kept_session(self):
        renamed = [dict(PUBLIC[0], Name='Alice B', HasPassword=False)]
        account = self.account({'GET /Users/Public': renamed})

        account.updateHomeUsers()
        account.updateHomeUsers()

        self.assertEqual(account.sessions[ALICE]['username'], 'Alice B')
        self.assertFalse(account.sessions[ALICE]['has_password'])
        self.assertEqual(len(self.changes), 1)

    def test_the_active_users_details(self):
        account = self.account(active=HIDDEN)

        self.assertEqual(
            (account.ID, account.username, account.title, account.isAdmin, account.isProtected, account.isSignedIn),
            (HIDDEN, 'Hidden', 'Hidden', False, True, True),
        )
        self.assertEqual(account.thumb, f'{BASE}/Users/{HIDDEN}/Images/Primary?tag=h-tag')
        self.assertEqual(account.authToken, 'TH')
        self.assertTrue(account.hasPlexPass())

    def test_nobody_signed_in(self):
        account = self.account(sessions={}, active=None)

        self.assertEqual(
            (account.ID, account.username, account.isAdmin, account.thumb, account.isSignedIn),
            (None, '', False, '', False),
        )

    def test_verifying_the_active_user_refreshes_their_details(self):
        me = {
            'Id': ALICE,
            'Name': 'Alice C',
            'HasPassword': False,
            'PrimaryImageTag': 'new',
            'Policy': {'IsAdministrator': False},
        }
        account = self.account({'GET /Users/Me': me})

        user = account.verifyCurrentUser()

        self.assertEqual((user.id, user.username), (ALICE, 'Alice C'))
        self.assertEqual(
            {k: account.sessions[ALICE][k] for k in ('username', 'is_admin', 'has_password', 'primary_image_tag')},
            {'username': 'Alice C', 'is_admin': False, 'has_password': False, 'primary_image_tag': 'new'},
        )

    def test_verifying_with_an_unreadable_answer(self):
        account = self.account({'GET /Users/Me': {}})

        self.assertIsNone(account.verifyCurrentUser())


class SwitchUserTest(AccountTestCase):
    def test_a_user_with_a_kept_token_switches_without_asking(self):
        account = self.account(active=ALICE)

        self.assertTrue(account.switchHomeUser(HIDDEN))

        self.assertEqual((account.ID, self.client.token, self.session.calls), (HIDDEN, 'TH', []))
        self.assertEqual(self.changes[-1][1], HIDDEN)

    def test_a_user_without_a_password_signs_in_with_an_empty_one(self):
        account = self.account(
            {'GET /Users/Public': PUBLIC, 'POST /Users/AuthenticateByName': login_answer(BOB, 'Bob', 'TB')}
        )
        account.updateHomeUsers()

        self.assertTrue(account.switchHomeUser(BOB))

        self.assertEqual(self.session.asked('POST /Users/AuthenticateByName'), [{}])
        login = [c for c in self.session.calls if c['path'] == '/Users/AuthenticateByName'][0]
        self.assertEqual(login['json'], {'Username': 'Bob', 'Pw': ''})
        self.assertEqual((account.ID, self.client.token), (BOB, 'TB'))
        self.assertEqual(account.sessions[ALICE]['access_token'], 'TA')
        self.assertFalse(account.sessions[BOB]['has_password'])

    def test_a_protected_user_needs_their_password(self):
        account = self.account({'GET /Users/Public': PUBLIC})
        account.updateHomeUsers()

        self.assertFalse(account.switchHomeUser(CAROL))

        self.assertEqual((account.ID, self.session.asked('POST /Users/AuthenticateByName')), (ALICE, []))

    def test_a_wrong_password_keeps_the_current_user(self):
        account = self.account(
            {'GET /Users/Public': PUBLIC, 'POST /Users/AuthenticateByName': problem(401, 'Unauthorized')}
        )
        account.updateHomeUsers()

        self.assertFalse(account.switchHomeUser(CAROL, password='nope'))

        self.assertEqual((account.ID, self.client.token), (ALICE, 'TA'))
        self.assertEqual(account.sessions[ALICE]['access_token'], 'TA')

    def test_a_hidden_user_signs_in_by_name(self):
        account = self.account({'POST /Users/AuthenticateByName': login_answer(jid(9), 'Dave', 'TD')})

        self.assertTrue(account.switchHomeUser(None, password='pw', username=' Dave '))

        self.assertEqual((account.ID, account.sessions[jid(9)]['has_password']), (jid(9), True))

    def test_no_user_name_is_no_switch(self):
        account = self.account()

        self.assertFalse(account.switchHomeUser(jid(99)))
        self.assertEqual(self.session.calls, [])


class SessionEndTest(AccountTestCase):
    def test_a_refused_token_drops_only_the_active_user_once(self):
        account = self.account(active=ALICE)
        app = mock.Mock()

        with mock.patch.object(pnUtil, 'APP', app):
            account.sessionEnded()
            account.sessionEnded()

        self.assertEqual(sorted(account.sessions), [HIDDEN])
        self.assertIsNone(self.client.token)
        app.trigger.assert_called_once_with('account:session_ended')

    def test_a_401_from_the_server_ends_the_session(self):
        account = self.account({'GET /Items': problem(401, 'Unauthorized')}, active=ALICE)

        with mock.patch.object(pnUtil, 'APP', mock.Mock()):
            with self.assertRaises(JellyfinAuthError):
                self.client.get('/Items')

        self.assertNotIn(ALICE, account.sessions)

    def test_signing_out_revokes_and_forgets_only_the_active_user(self):
        for answer in (None, problem(500, 'Internal Server Error')):
            with self.subTest(answer=answer):
                account = self.account({'POST /Sessions/Logout': answer}, active=ALICE)

                account.signOut()

                self.assertEqual(len(self.session.asked('POST /Sessions/Logout')), 1)
                self.assertEqual((sorted(account.sessions), account.ID, self.client.token), ([HIDDEN], None, None))
                self.assertEqual([u.id for u in account.homeUsers], [HIDDEN])

    def test_signing_out_without_a_token_asks_nothing(self):
        account = self.account(sessions={}, active=None)

        account.signOut()

        self.assertEqual(self.session.calls, [])
