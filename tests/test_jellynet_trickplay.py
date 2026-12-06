"""
Seek-bar previews from Jellyfin's trickplay sheets (decision D17): an item's Trickplay info, learnt when its detail
loads, picks the widest resolution up to 320 px; the sheet index turns a time into a thumbnail, fetches each JPEG sheet
once with the session's Authorization header (no token in the URL), crops the tile, and keeps at most two sheets.
"""

import io
from unittest import mock

from jellynet import trickplay
from jellynet.errors import JellyfinError
from PIL import Image

from .base import KodiTestCase, ensure_plex_interface
from .jellynet_fakes import FakeResponse
from .jellynet_items import BASE, audio_stream, jid, make_server, media_source, movie, video_stream

MOVIE_ID, SOURCE_ID = jid(1), jid(2)
TILE_W, TILE_H, COLUMNS, ROWS = 32, 16, 3, 2
COLOURS = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (0, 255, 255), (255, 0, 255)]


def resolution(width, height, count=15, interval=10000, columns=COLUMNS, rows=ROWS):
    return {
        'Width': width,
        'Height': height,
        'TileWidth': columns,
        'TileHeight': rows,
        'ThumbnailCount': count,
        'Interval': interval,
        'Bandwidth': 1000,
    }


def sheet_jpeg():
    """One sheet of COLUMNS x ROWS tiles, each a solid colour from COLOURS."""
    sheet = Image.new('RGB', (TILE_W * COLUMNS, TILE_H * ROWS))
    for n, colour in enumerate(COLOURS):
        row, col = divmod(n, COLUMNS)
        sheet.paste(colour, (col * TILE_W, row * TILE_H, (col + 1) * TILE_W, (row + 1) * TILE_H))
    out = io.BytesIO()
    sheet.save(out, 'JPEG', quality=95)
    return out.getvalue()


def centre_colour(jpeg):
    with Image.open(io.BytesIO(jpeg)) as image:
        return image.size, image.convert('RGB').getpixel((image.width // 2, image.height // 2))


def close_to(colour, expected):
    return all(abs(a - b) < 40 for a, b in zip(colour, expected))


class TrickplayTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def loaded_server(self, trick=None, sheets=None):
        trick = {SOURCE_ID: {str(TILE_W): resolution(TILE_W, TILE_H)}} if trick is None else trick
        routes = {
            f'GET /Items/{MOVIE_ID}': movie(
                MOVIE_ID, Trickplay=trick, MediaSources=[media_source(SOURCE_ID, [video_stream(0), audio_stream(1)])]
            )
        }
        for number, answer in (sheets or {}).items():
            routes[f'GET /Videos/{MOVIE_ID}/Trickplay/{TILE_W}/{number}.jpg'] = answer
        server, session = make_server(routes)
        server.query(f'/library/metadata/{MOVIE_ID}')
        return server, session

    def test_an_item_with_trickplay_has_previews(self):
        server, _ = self.loaded_server()

        self.assertTrue(server.hasPreviews(SOURCE_ID))
        self.assertFalse(server.hasPreviews(jid(99)))
        self.assertFalse(server.hasPreviews(None))

    def test_no_previews_without_pillow(self):
        server, _ = self.loaded_server()

        with mock.patch.object(trickplay, 'available', return_value=False):
            self.assertFalse(server.hasPreviews(SOURCE_ID))
            self.assertIsNone(server.trickplayIndex(SOURCE_ID))

    def test_no_previews_without_a_usable_resolution(self):
        server, _ = self.loaded_server({SOURCE_ID: {'320': {'Width': 320, 'Height': 0, 'ThumbnailCount': 5}}})

        self.assertFalse(server.hasPreviews(SOURCE_ID))
        self.assertIsNone(server.trickplayIndex(SOURCE_ID))

    def test_time_to_thumbnail(self):
        server, _ = self.loaded_server()
        index = server.trickplayIndex(SOURCE_ID)

        self.assertEqual((index.width, index.height, index.count, index.interval), (TILE_W, TILE_H, 15, 10000))
        self.assertEqual([index.index_at(ms) for ms in (-500, 0, 9999, 10000, 25000, 10_000_000)], [0, 0, 0, 1, 2, 14])

    def test_a_thumbnail_is_its_tile_of_the_sheet(self):
        server, session = self.loaded_server(sheets={0: FakeResponse(200, raw=sheet_jpeg())})
        index = server.trickplayIndex(SOURCE_ID)

        size, colour = centre_colour(index.picture(4))

        self.assertEqual(size, (TILE_W, TILE_H))
        self.assertTrue(close_to(colour, COLOURS[4]), colour)
        call = session.calls[-1]
        self.assertEqual(call['url'], f'{BASE}/Videos/{MOVIE_ID}/Trickplay/{TILE_W}/0.jpg?mediaSourceId={SOURCE_ID}')
        self.assertIn('Token="T1"', call['headers']['Authorization'])
        self.assertNotIn('T1', call['url'])

    def test_thumbnails_past_one_sheet_come_from_the_next(self):
        server, session = self.loaded_server(
            sheets={0: FakeResponse(200, raw=sheet_jpeg()), 1: FakeResponse(200, raw=sheet_jpeg())}
        )
        index = server.trickplayIndex(SOURCE_ID)

        _, colour = centre_colour(index.picture(7))

        self.assertTrue(close_to(colour, COLOURS[1]), colour)
        self.assertTrue(session.calls[-1]['path'].endswith('/1.jpg'))

    def test_at_most_two_sheets_are_kept(self):
        sheets = {n: FakeResponse(200, raw=sheet_jpeg()) for n in range(3)}
        server, session = self.loaded_server(sheets=sheets)
        index = server.trickplayIndex(SOURCE_ID)
        per_sheet = COLUMNS * ROWS

        for sheet in (0, 1, 0, 2, 1):
            index.picture(sheet * per_sheet)

        fetched = [c['path'].rsplit('/', 1)[-1] for c in session.calls if 'Trickplay' in c['path']]
        self.assertEqual(fetched, ['0.jpg', '1.jpg', '2.jpg', '1.jpg'])

    def test_out_of_range_and_failed_sheets(self):
        server, _ = self.loaded_server(sheets={0: FakeResponse(404, raw=b'')})
        index = server.trickplayIndex(SOURCE_ID)

        with self.assertRaises(IndexError):
            index.picture(15)
        with self.assertRaises(JellyfinError):
            index.picture(0)


class ResolutionChoiceTest(KodiTestCase):
    def test_the_widest_up_to_320(self):
        chosen = trickplay.select_resolution(
            {'160': resolution(160, 90), '320': resolution(320, 180), '640': resolution(640, 360)}
        )

        self.assertEqual(chosen[0], 320)

    def test_the_smallest_when_all_are_wider(self):
        chosen = trickplay.select_resolution({'640': resolution(640, 360), '480': resolution(480, 270)})

        self.assertEqual(chosen[0], 480)

    def test_the_width_can_come_from_the_key_and_tiles_default_to_one(self):
        info = {'Height': 90, 'ThumbnailCount': 3, 'Interval': '5000'}

        width, normalized = trickplay.select_resolution({'160': info})

        self.assertEqual(
            (width, normalized['TileWidth'], normalized['TileHeight'], normalized['Interval']), (160, 1, 1, 5000)
        )

    def test_nothing_usable(self):
        for answer in (
            None,
            [],
            {},
            {'320': 'x'},
            {'320': resolution(320, 180, count=0)},
            {'x': {'Height': 90, 'ThumbnailCount': 3, 'Interval': 1}},
        ):
            with self.subTest(answer=answer):
                self.assertIsNone(trickplay.select_resolution(answer))
