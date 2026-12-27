"""
The Modern (2027) theme's person screen and Filmography screen (Plex Uno's): the person's credit types under the name, born and
died lines with the age, the bio in a summary box opening the whole of it, social links, a cover-poster photo, and a
Filmography button opening every credit Discover has for them by type (lib/windows/filmography.py), each marked when
it's in the library. PM4K's own template keeps its Discover rows on the person screen.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import media  # noqa: E402
from lib.util import T  # noqa: E402
from lib.windows import filmography, person  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase  # noqa: E402


def credit(title, key, year='2001', kind='movie', role=''):
    return {'Metadata': {'title': title, 'ratingKey': key, 'year': year, 'type': kind}, 'role': role}


GROUPS = [('actor', 'Actor', [credit('Heat', 'a1', '1995', role='Neil'), credit('Ronin', 'a2', '1998')]),
          ('producer', 'Producer', [credit('Tribeca', 'p1', '2002', 'show')]),
          ('appeared', 'Appearances', [credit('Talk', 't1', '2010', 'show')])]


class DiscoverCreditsTest(KodiTestCase):
    def test_titled_groups(self):
        role = media.Role.__new__(media.Role)
        role.tagKey = 'k'
        role.tag = 'Robert De Niro'
        payload = {'MediaContainer': {'CreditGroup': [
            {'type': 'actor', 'title': 'Actor', 'Credit': [credit('Heat', 'a1')]},
            {'type': 'appeared', 'title': 'Appearances', 'Credit': [credit('Talk', 't1')]},
        ]}}
        response = SimpleNamespace(status_code=200, json=lambda: payload)
        account = SimpleNamespace(authToken='t')
        with mock.patch('requests.get', return_value=response), \
                mock.patch('plexnet.plexapp.ACCOUNT', account):
            groups = role.getDiscoverCredits(titled=True)
        self.assertEqual([(g[0], g[1]) for g in groups], [('actor', 'Actor'), ('appeared', 'Appearances')])

    def test_the_credit_types_line_leaves_out_appearances(self):
        self.assertEqual(person.creditTypesLine(GROUPS), 'Actor, Producer')


def personWindow(modern2027=True):
    win = person.ActorWindow.__new__(person.ActorWindow)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and '1' or '')
    win.getProperty = lambda key: win.props.get(key, '')
    win.modern2027Layout = modern2027
    win.role = SimpleNamespace(tag='Robert De Niro', tagKey='k', server=None)
    win.discoverListControls = []
    win.discoverGroups = []
    win.libraryGuids = set()
    win.personDetails = None
    return win


class LifeLinesTest(KodiTestCase):
    def test_alive(self):
        win = personWindow()
        with mock.patch.object(win, 'calculateAge', return_value=83), \
                mock.patch.object(win, 'formatDate', side_effect=lambda d: d):
            self.assertEqual(win.lifeLines('1943-08-17', ''), ('1943-08-17 (83)', ''))

    def test_died(self):
        win = personWindow()
        with mock.patch.object(win, 'calculateAge', return_value=95), \
                mock.patch.object(win, 'formatDate', side_effect=lambda d: d):
            self.assertEqual(win.lifeLines('1922-12-28', '2018-11-12'), ('1922-12-28', '2018-11-12 (95)'))


class PersonScreenTest(Modern2027TestCase, KodiTestCase):
    def test_details(self):
        win = personWindow()
        win.focusDefault = mock.Mock()
        server = SimpleNamespace(getImageTranscodeURL=lambda url, w, h: '{0}@{1}x{2}'.format(url, w, h))
        win.role.server = server
        details = {'name': 'Robert De Niro', 'summary': 'An actor.', 'birthDate': '1943-08-17', 'deathDate': '',
                   'external': [{'source': 'instagram', 'id': 'bobby'}, {'source': 'imdb', 'id': 'nm1'}],
                   'coverPoster': '/cover', 'thumb': '/thumb', 'tagKey': 'k'}
        with mock.patch('plexnet.util.LOCAL_MODE', False):
            win.onPersonDetails(details)
        self.assertEqual(win.props['person.summary'], 'An actor.')
        self.assertIn('1943', win.props['person.born'])
        self.assertTrue(win.props['person.born'].endswith(')'))
        self.assertEqual(win.props['person.died'], '')
        self.assertEqual((win.props['person.social.0.icon'], win.props['person.social.0.label']),
                         ('script.plex/social/instagram.png', 'bobby'))
        self.assertEqual(win.props['person.social.1.icon'], 'script.plex/social/link.png')
        self.assertEqual(win.props['person.social.2.label'], '')
        self.assertTrue(win.props['person.thumb'].startswith('/cover@'))
        self.assertEqual(win.props['filmography.available'], '1')

    def test_no_filmography_button_in_local_mode(self):
        win = personWindow()
        with mock.patch('plexnet.util.LOCAL_MODE', True):
            win.updateFilmographyButton()
        self.assertEqual(win.props['filmography.available'], '')

    def test_discover_credits_give_the_types_line_not_rows(self):
        win = personWindow()
        win.fillDiscoverHub = mock.Mock()
        groups = [(t, title, [person.DiscoverItem(c) for c in credits]) for t, title, credits in GROUPS]
        win.onDiscoverCredits(groups, {'plex://movie/a1'})
        self.assertEqual(win.props['person.credit_types'], 'Actor, Producer')
        win.fillDiscoverHub.assert_not_called()
        self.assertEqual(win.libraryGuids, {'plex://movie/a1'})

    def test_pm4ks_rows_stay(self):
        win = personWindow(modern2027=False)
        win.fillDiscoverHub = mock.Mock()
        win.filmographyListControl = mock.Mock(size=lambda: 1)
        groups = [(t, [person.DiscoverItem(c) for c in credits]) for t, _title, credits in GROUPS]
        win.onDiscoverCredits(groups, set())
        self.assertEqual(win.fillDiscoverHub.call_count, 3)

    def test_the_filmography_button_opens_the_screen_with_what_was_fetched(self):
        win = personWindow()
        win.discoverGroups = ['groups']
        win.libraryGuids = {'g'}
        win.openWindow = mock.Mock()
        win.openFilmography()
        self.assertIs(win.openWindow.call_args[0][0], filmography.FilmographyWindow)
        self.assertEqual(win.openWindow.call_args[1]['groups'], ['groups'])
        self.assertEqual(win.openWindow.call_args[1]['present'], {'g'})

    def test_the_bio_opens_whole(self):
        win = personWindow()
        win.personDetails = {'name': 'Robert De Niro', 'summary': 'A long bio.'}
        with mock.patch.object(person.info, 'showSummary') as shown:
            win.summaryButtonClicked()
        shown.assert_called_once_with('Robert De Niro', 'A long bio.')

    def test_a_card_says_where_it_is(self):
        win = personWindow()
        win.filmographyByGuid = {'plex://movie/1': ['a', 'b']}
        item = mock.MagicMock(title='Heat', year='1995', type='movie', isPlayed=False, guid='plex://movie/1',
                              thumb=None, defaultThumb=None)
        item.get.side_effect = lambda key, default=None: {'year': '1995', 'guid': 'plex://movie/1'}.get(key, default)
        item.server.name = 'Animal'
        with mock.patch.object(person.util, 'getProgressImage', return_value=''):
            mli = win.createFilmographyListItem(item)
        self.assertEqual(mli.getProperty('year'), '1995')
        self.assertEqual(mli.getProperty('copies'), 'Animal + 1')


def filmographyWindow(groups=None, present=()):
    win = filmography.FilmographyWindow.__new__(filmography.FilmographyWindow)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.setBoolProperty = lambda key, value: win.props.__setitem__(key, value and '1' or '')
    win.role = SimpleNamespace(tag='Robert De Niro')
    win.present = set(present)
    win.groups = []
    win.creditType = None
    win.creditList = []
    win.creditList = mock.MagicMock()
    win.server = SimpleNamespace(name='Animal')
    return win


class FilmographyTest(KodiTestCase):
    def groups(self):
        return [(t, title, [person.DiscoverItem(c) for c in credits]) for t, title, credits in GROUPS]

    def test_a_button_per_type_with_its_count(self):
        win = filmographyWindow(present={'plex://movie/a1'})
        win.onCredits(self.groups())
        self.assertEqual(win.props['type.0.label'], '[COLOR FFE5A00D]Actor (2)[/COLOR]')
        self.assertEqual(win.props['type.1.label'], 'Producer (1)')
        self.assertEqual(win.props['type.3.label'], '')
        rows = win.creditList.addItems.call_args[0][0]
        self.assertEqual(rows[0].getProperty('server'), T(35162, 'On {0}').format('Animal'))
        self.assertEqual(rows[1].getProperty('server'), '')
        self.assertIn(T(35161, 'as {0}').format('Neil'), rows[0].getLabel())
        self.assertEqual(rows[0].getProperty('year'), '1995')

    def test_another_type(self):
        win = filmographyWindow()
        win.onCredits(self.groups())
        win.typeClicked(1)
        self.assertEqual(win.creditType, 'producer')
        self.assertEqual(win.props['type.1.label'], '[COLOR FFE5A00D]Producer (1)[/COLOR]')

    def test_none(self):
        win = filmographyWindow()
        win.onCredits([])
        self.assertEqual(win.props['no.credits'], '1')

    def test_a_credit_opens_from_the_library_when_its_there(self):
        win = filmographyWindow(present={'plex://movie/a1'})
        win.onCredits(self.groups())
        item = self.groups()[0][2][0]
        win.creditList.getSelectedItem.return_value = SimpleNamespace(dataSource=item)
        with mock.patch.object(person, 'openDiscoverCredit') as opened:
            win.creditClicked()
        opened.assert_called_once_with(win, item, True)
