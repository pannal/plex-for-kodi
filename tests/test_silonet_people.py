"""
A person from Silo through SiloServer.query(): their details (/library/people/<id>, GET /api/v2/catalog/people/{id})
and their titles in the libraries (/library/people/<id>/media, the catalog's person source, every page up to 1000).
"""

from .base import KodiTestCase
from .silonet_fakes import problem
from .silonet_items import card, make_server, movie, series

CATALOG = 'GET /api/v2/catalog'


class PersonTest(KodiTestCase):
    def test_a_persons_details(self):
        person = {
            'id': 'person-9',
            'name': 'Sam Doe',
            'photo_url': '/api/v2/artwork/person-9/photo.x',
            'bio': 'Acts in things.',
            'birth_date': '1970-01-02',
            'birthplace': 'Townsville',
            'death_date': '',
        }
        server, _ = make_server({'GET /api/v2/catalog/people/person-9': person})

        root = server.query('/library/people/person-9')

        self.assertEqual(len(root), 1)
        self.assertEqual(
            root[0].attrib,
            {
                'type': 'person',
                'id': 'person-9',
                'ratingKey': 'person-9',
                'tagKey': 'person-9',
                'tag': 'Sam Doe',
                'thumb': '/api/v2/artwork/person-9/photo.x',
                'summary': 'Acts in things.',
                'birthDate': '1970-01-02',
                'birthPlace': 'Townsville',
            },
        )

    def test_someone_silo_doesnt_know(self):
        server, _ = make_server({'GET /api/v2/catalog/people/person-0': {}})

        self.assertEqual(len(server.query('/library/people/person-0')), 0)

    def test_a_failed_answer_is_none(self):
        server, _ = make_server({'GET /api/v2/catalog/people/person-9': problem(404, 'not_found')})

        self.assertIsNone(server.query('/library/people/person-9'))


class FilmographyTest(KodiTestCase):
    def test_every_page_of_their_titles(self):
        def answer(params):
            if params['seek'] == 0:
                return {'items': [movie(n) for n in range(200)], 'page': {'has_more': True}}
            return {'items': [series(1), card('book-1', 'audiobook', 'A Book')], 'page': {'has_more': False}}

        server, session = make_server({CATALOG: answer})

        root = server.query('/library/people/person-9/media')

        self.assertEqual(
            [(p['seek'], p['limit'], p['source'], p['person_id']) for p in session.asked(CATALOG)],
            [(0, 200, 'person', 'person-9'), (200, 200, 'person', 'person-9')],
        )
        self.assertEqual((len(root), root.get('totalSize'), root[-1].get('ratingKey')), (201, '201', 'series-1'))

    def test_an_empty_page_ends_it(self):
        server, session = make_server({CATALOG: {'items': [], 'page': {'has_more': True}}})

        root = server.query('/library/people/person-9/media')

        self.assertEqual((len(root), len(session.calls)), (0, 1))

    def test_at_most_1000_titles(self):
        server, session = make_server(
            {CATALOG: lambda params: {'items': [movie(n) for n in range(200)], 'page': {'has_more': True}}}
        )

        root = server.query('/library/people/person-9/media')

        self.assertEqual((len(session.calls), root.get('totalSize')), (5, '1000'))
