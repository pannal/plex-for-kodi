"""
People and related titles from Jellyfin: the person screen (/library/people/<id>) answered from GET /Persons/{name}
or GET /Items/{id}, their filmography in this server's libraries (/library/people/<id>/media, decision D10), and a
title's Similar row (/library/metadata/<id>/similar and /related).
"""

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import jid, make_server, movie, page, series

PERSON_ID = jid(20)
PERSON = {
    'Id': PERSON_ID,
    'Name': 'Sam One',
    'Type': 'Person',
    'Overview': 'A made-up actor.',
    'PremiereDate': '1970-03-04T00:00:00.0000000Z',
    'EndDate': '2020-01-02T00:00:00.0000000Z',
    'ProductionLocations': ['Springfield, USA'],
    'ImageTags': {'Primary': 'face'},
}


class PersonTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_person_by_id(self):
        server, session = make_server({f'GET /Items/{PERSON_ID}': PERSON})

        (person,) = server.query(f'/library/people/{PERSON_ID}')

        expected = {
            'type': 'person',
            'id': PERSON_ID,
            'tag': 'Sam One',
            'thumb': f'/Items/{PERSON_ID}/Images/Primary?tag=face',
            'summary': 'A made-up actor.',
            'birthDate': '1970-03-04',
            'deathDate': '2020-01-02',
            'birthPlace': 'Springfield, USA',
        }
        self.assertEqual({key: person.get(key) for key in expected}, expected)
        self.assertEqual([c['path'] for c in session.calls], [f'/Items/{PERSON_ID}'])

    def test_a_person_by_name(self):
        server, session = make_server({'GET /Persons/Sam%20One': PERSON})

        (person,) = server.query('/library/people/Sam%20One')

        self.assertEqual(person.get('id'), PERSON_ID)

    def test_a_cast_member_seen_in_a_detail_is_asked_by_name(self):
        detail = movie(jid(1), People=[{'Name': 'Sam One', 'Id': PERSON_ID, 'Type': 'Actor'}])
        server, session = make_server({f'GET /Items/{jid(1)}': detail, 'GET /Persons/Sam%20One': PERSON})
        server.query(f'/library/metadata/{jid(1)}')

        server.query(f'/library/people/{PERSON_ID}')

        self.assertEqual(session.asked(f'GET /Items/{PERSON_ID}'), [])
        self.assertEqual(len(session.asked('GET /Persons/Sam%20One')), 1)

    def test_a_one_word_key_that_is_not_a_name_falls_back_to_the_item(self):
        server, session = make_server(
            {'GET /Persons/p20': problem(404, 'Not Found'), 'GET /Items/p20': dict(PERSON, Id='p20')}
        )

        (person,) = server.query('/library/people/p20')

        self.assertEqual(person.get('id'), 'p20')

    def test_an_unknown_name_fails(self):
        server, _ = make_server({'GET /Persons/No%20One': problem(404, 'Not Found')})

        self.assertIsNone(server.query('/library/people/No%20One'))

    def test_an_empty_answer_is_an_empty_screen(self):
        server, _ = make_server({f'GET /Items/{PERSON_ID}': {}})

        self.assertEqual(len(server.query(f'/library/people/{PERSON_ID}')), 0)


class FilmographyTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_one_page_of_films_and_shows(self):
        server, session = make_server({'GET /Items': page([movie(jid(1)), series(jid(2))], total=30)})

        root = server.query(f'/library/people/{PERSON_ID}/media?X-Plex-Container-Start=10&X-Plex-Container-Size=2')

        self.assertEqual([e.get('type') for e in root], ['movie', 'show'])
        self.assertEqual((root.get('totalSize'), root.get('offset')), ('30', '10'))
        asked = session.asked('GET /Items')[0]
        self.assertEqual(
            (asked['personIds'], asked['includeItemTypes'], asked['startIndex'], asked['limit']),
            (PERSON_ID, 'Movie,Series', 10, 2),
        )

    def test_everything_is_read_page_by_page(self):
        pages = {0: [movie(jid(100 + n)) for n in range(200)], 200: [movie(jid(400 + n)) for n in range(50)]}
        server, session = make_server({'GET /Items': lambda params: page(pages[params['startIndex']], total=250)})

        root = server.query(f'/library/people/{PERSON_ID}/media')

        self.assertEqual(len(root), 250)
        self.assertEqual([p['startIndex'] for p in session.asked('GET /Items')], [0, 200])

    def test_reading_stops_at_a_short_page_without_a_total(self):
        server, session = make_server({'GET /Items': {'Items': [movie(jid(1))]}})

        root = server.query(f'/library/people/{PERSON_ID}/media')

        self.assertEqual(len(root), 1)
        self.assertEqual(len(session.asked('GET /Items')), 1)

    def test_a_name_with_a_space_asks_by_name(self):
        server, session = make_server({'GET /Items': page([])})

        server.query('/library/people/Sam%20One/media?X-Plex-Container-Size=5')

        asked = session.asked('GET /Items')[0]
        self.assertEqual((asked.get('person'), asked.get('personIds')), ('Sam One', None))

    def test_a_known_name_asks_by_its_id(self):
        server, session = make_server({'GET /Persons/Sam%20One': PERSON, 'GET /Items': page([])})
        server.query('/library/people/Sam%20One')

        server.query('/library/people/Sam%20One/media?X-Plex-Container-Size=5')

        self.assertEqual(session.asked('GET /Items')[0]['personIds'], PERSON_ID)


class SimilarTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def similar_server(self, count=6):
        similar = page([movie(jid(10 + n), f'Like {n}') for n in range(count)])
        return make_server({f'GET /Items/{jid(1)}/Similar': similar})

    def test_similar_titles_page(self):
        server, session = self.similar_server()

        root = server.query(f'/library/metadata/{jid(1)}/similar?count=6', offset=2, limit=3)

        self.assertEqual([e.get('title') for e in root], ['Like 2', 'Like 3', 'Like 4'])
        self.assertEqual((root.get('totalSize'), root.get('offset')), ('6', '2'))
        self.assertEqual(session.asked(f'GET /Items/{jid(1)}/Similar')[0]['limit'], 6)

    def test_the_count_asked_is_bounded(self):
        cases = [(None, 20), ('0', 20), ('abc', 20), ('500', 50), ('7', 7)]
        for count, expected in cases:
            with self.subTest(count=count):
                server, session = self.similar_server()
                server.query(f'/library/metadata/{jid(1)}/similar' + (f'?count={count}' if count else ''))
                self.assertEqual(session.asked(f'GET /Items/{jid(1)}/Similar')[0]['limit'], expected)

    def test_the_related_row_is_one_similar_hub(self):
        server, _ = self.similar_server(2)

        (hub,) = server.query(f'/library/metadata/{jid(1)}/related?count=4')

        self.assertEqual(
            (hub.tag, hub.get('hubIdentifier'), hub.get('title'), hub.get('size'), hub.get('key')),
            ('Hub', 'jellyfin.similar', 'Similar', '2', f'/library/metadata/{jid(1)}/similar?count=4'),
        )

    def test_no_similar_titles_means_no_related_row(self):
        server, _ = make_server({f'GET /Items/{jid(1)}/Similar': page([])})

        self.assertEqual(len(server.query(f'/library/metadata/{jid(1)}/related')), 0)
