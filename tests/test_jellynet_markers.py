"""
Playing an item from Jellyfin: skip markers from GET /MediaSegments/{id} (decision D16: Intro, Outro as credits,
Recap, Preview, Commercial; an outro or preview ending within 5 s of the end is final) and chapters, both read by the
player through server.watchInfo(); a title's favourite state (D19) and its theme song (D15).
"""

from unittest import mock
from urllib.parse import unquote

from plexnet import util as pnUtil

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import problem
from .jellynet_items import BASE, audio_stream, jid, make_server, media_source, movie, ticks, video_stream

MOVIE_ID, SOURCE_ID = jid(1), jid(2)
DURATION = 3000  # seconds


def segment(kind, start, end):
    return {
        'Id': f'{kind}-{start}',
        'ItemId': MOVIE_ID,
        'Type': kind,
        'StartTicks': ticks(start),
        'EndTicks': ticks(end),
    }


SEGMENTS = {
    'Items': [
        segment('Outro', 2900, 2998),
        segment('Intro', 60, 120),
        segment('Recap', 0, 30),
        segment('Commercial', 1500, 1530),
        segment('Preview', 2000, 2010),
        segment('Unknown', 10, 20),
        segment('Intro', 500, 500),
        {'Type': 'Intro', 'StartTicks': None, 'EndTicks': ticks(5)},
    ],
    'TotalRecordCount': 8,
}
CHAPTERS = [{'StartPositionTicks': 0, 'Name': 'Start'}, {'StartPositionTicks': ticks(1200), 'Name': 'Middle'}]


def film(has_segments=True, **extra):
    return movie(
        MOVIE_ID,
        seconds=DURATION,
        Chapters=CHAPTERS,
        MediaSources=[
            media_source(SOURCE_ID, [video_stream(0), audio_stream(1)], seconds=DURATION, HasSegments=has_segments)
        ],
        **extra,
    )


class MarkersTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def loaded(self, segments=SEGMENTS, **film_extra):
        server, session = make_server(
            {f'GET /Items/{MOVIE_ID}': film(**film_extra), f'GET /MediaSegments/{MOVIE_ID}': segments}
        )
        item = server.getObject(f'/library/metadata/{MOVIE_ID}')
        return server, session, item

    def test_segments_become_sorted_markers(self):
        server, _, item = self.loaded()

        markers, _ = server.watchInfo(item, SOURCE_ID)

        self.assertEqual(
            [(m.type, m.startTimeOffset.asInt(), m.endTimeOffset.asInt(), m.final.asBool()) for m in markers],
            [
                ('recap', 0, 30000, False),
                ('intro', 60000, 120000, False),
                ('commercial', 1500000, 1530000, False),
                ('preview', 2000000, 2010000, False),
                ('credits', 2900000, 2998000, True),
            ],
        )
        self.assertEqual([m.id for m in markers], ['1', '2', '3', '4', '5'])

    def test_chapters_come_from_the_loaded_detail(self):
        server, session, item = self.loaded()

        _, chapters = server.watchInfo(item, SOURCE_ID)

        self.assertEqual(
            [(c.tag, c.startTimeOffset.asInt(), c.endTimeOffset.asInt()) for c in chapters],
            [('Start', 0, 1200000), ('Middle', 1200000, 3000000)],
        )
        self.assertEqual(len(session.asked(f'GET /Items/{MOVIE_ID}')), 1)

    def test_a_version_without_segments_is_not_asked(self):
        server, session, item = self.loaded(has_segments=False)

        markers, chapters = server.watchInfo(item, SOURCE_ID)

        self.assertEqual((len(markers), len(chapters)), (0, 2))
        self.assertEqual(session.asked(f'GET /MediaSegments/{MOVIE_ID}'), [])

    def test_failing_segments_leave_the_chapters(self):
        server, _, item = self.loaded(segments=problem(500, 'Internal Server Error'))

        markers, chapters = server.watchInfo(item, SOURCE_ID)

        self.assertEqual((len(markers), len(chapters)), (0, 2))

    def test_a_refused_session_gives_neither(self):
        server, _, item = self.loaded(segments=problem(401, 'Unauthorized'))

        markers, chapters = server.watchInfo(item, SOURCE_ID)

        self.assertEqual((len(markers), len(chapters)), (0, 0))

    def test_an_item_not_loaded_yet_asks_for_its_chapters(self):
        server, session = make_server(
            {
                f'GET /MediaSegments/{MOVIE_ID}': {'Items': [segment('Intro', 60, 120)]},
                f'GET /Items/{MOVIE_ID}': {'Id': MOVIE_ID, 'Chapters': CHAPTERS, 'RunTimeTicks': ticks(DURATION)},
            }
        )

        class Item:
            ratingKey = MOVIE_ID
            duration = None
            chapters = None

        markers, chapters = server.watchInfo(Item(), SOURCE_ID)

        self.assertEqual((len(markers), [c.tag for c in chapters]), (1, ['Start', 'Middle']))
        self.assertEqual(session.asked(f'GET /Items/{MOVIE_ID}')[0]['fields'], 'Chapters')
        self.assertEqual(chapters[-1].endTimeOffset.asInt(), DURATION * 1000)

    def test_an_item_without_a_key_has_nothing(self):
        server, session = make_server()

        class Item:
            ratingKey = ''

        markers, chapters = server.watchInfo(Item(), SOURCE_ID)

        self.assertEqual((len(markers), len(chapters), session.calls), (0, 0, []))


class FavoriteAndThemeTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    class Item:
        def __init__(self, rating_key):
            self.ratingKey = rating_key

    def test_the_favourite_state_learnt_from_a_detail(self):
        server, session = make_server({f'GET /Items/{MOVIE_ID}': film(UserData={'IsFavorite': True})})
        server.query(f'/library/metadata/{MOVIE_ID}')

        self.assertTrue(server.isFavorite(self.Item(MOVIE_ID)))
        self.assertEqual(session.asked(f'GET /UserItems/{MOVIE_ID}/UserData'), [])

    def test_the_favourite_state_is_asked_once(self):
        server, session = make_server({f'GET /UserItems/{MOVIE_ID}/UserData': {'IsFavorite': False}})

        self.assertFalse(server.isFavorite(self.Item(MOVIE_ID)))
        self.assertFalse(server.isFavorite(self.Item(MOVIE_ID)))
        self.assertEqual(len(session.asked(f'GET /UserItems/{MOVIE_ID}/UserData')), 1)

    def test_an_unknown_favourite_state(self):
        server, _ = make_server({f'GET /UserItems/{MOVIE_ID}/UserData': problem(500, 'Internal Server Error')})

        self.assertIsNone(server.isFavorite(self.Item(MOVIE_ID)))
        self.assertIsNone(server.isFavorite(self.Item('')))

    def theme_server(self, answer):
        return make_server({f'GET /Items/{MOVIE_ID}/ThemeMedia': answer})

    def test_the_theme_song_plays_with_the_session_header(self):
        server, session = self.theme_server({'ThemeSongsResult': {'Items': [{'Id': jid(30)}, {'Id': jid(31)}]}})

        with mock.patch.object(pnUtil.INTERFACE, 'getThemeMusicValue', return_value=5):
            url = server.themeUrl(self.Item(MOVIE_ID))

        stream, _, headers = url.partition('|')
        self.assertEqual(stream, f'{BASE}/Audio/{jid(30)}/stream?static=true')
        self.assertTrue(unquote(headers).startswith('Authorization=MediaBrowser Token="T1"'))
        self.assertEqual(session.asked(f'GET /Items/{MOVIE_ID}/ThemeMedia')[0]['inheritFromParent'], 'true')

    def test_no_theme_song(self):
        cases = [{'ThemeSongsResult': {'Items': []}}, {}, problem(500, 'Internal Server Error')]
        for answer in cases:
            with self.subTest(answer=answer):
                server, _ = self.theme_server(answer)
                with mock.patch.object(pnUtil.INTERFACE, 'getThemeMusicValue', return_value=5):
                    self.assertIsNone(server.themeUrl(self.Item(MOVIE_ID)))

    def test_theme_music_turned_off_asks_nothing(self):
        server, session = self.theme_server({'ThemeSongsResult': {'Items': [{'Id': jid(30)}]}})

        with mock.patch.object(pnUtil.INTERFACE, 'getThemeMusicValue', return_value=0):
            self.assertIsNone(server.themeUrl(self.Item(MOVIE_ID)))
        self.assertEqual(session.calls, [])
