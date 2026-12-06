import threading
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from kodienv import ENV
ENV.abort_requested = True

from lib.windows import header_art


class HeaderContrastTest(unittest.TestCase):
    def test_a_light_edge_through_the_clock_is_softened_even_when_black_ink_is_legible(self):
        def art(border):
            return b'P6\n96 54\n255\n' + b''.join(
                bytes([225 if border(x, y) else 150]) * 3 for y in range(54) for x in range(96))

        for border in (lambda x, y: y < 4, lambda x, y: y >= 4):
            self.assertEqual(header_art.headerInk(art(border)), ('black', 'black', '66FFFFFF'))
        for border in (lambda x, y: x < 78, lambda x, y: y < 4 and x == 78):
            self.assertEqual(header_art.headerInk(art(border)), ('black', 'black', ''))

    def test_corner_tint_requires_poor_local_contrast_and_protects_the_other_label(self):
        def art(clock, logo):
            def colour(x):
                samples = logo if x >= 85 else clock
                return bytes([samples[x % len(samples)]]) * 3
            return b'P6\n96 54\n255\n' + b''.join(colour(x) for x in range(96)) * 54

        mixed_dark = [40, 40, 40, 170]
        mixed_light = [30, 200, 200, 200]
        self.assertEqual(header_art.headerInk(art(mixed_dark, mixed_dark)), ('white', 'white', '66000000'))
        self.assertEqual(header_art.headerInk(art([85, 95, 115, 153], [126, 154, 165, 152])),
                         ('black', 'black', '3DFFFFFF'))
        self.assertEqual(header_art.headerInk(art(mixed_light, [15])), ('black', 'white', '66FFFFFF'))
        self.assertEqual(header_art.headerInk(art([90], [133])), ('white', 'white', '3D000000'))
        self.assertEqual(header_art.headerInk(art([30], [220])), ('white', 'black', ''))

    def test_clock_and_logo_follow_their_own_region(self):
        def pixel(x, y):
            return b'\xf0\xf0\xf0' if 85 <= x <= 91 and 3 <= y < 6 else b'\x11\x11\x11'
        ppm = b'P6\n96 54\n255\n' + b''.join(pixel(x, y) for y in range(54) for x in range(96))
        self.assertEqual(header_art.headerInk(ppm), ('white', 'black', ''))
        self.assertEqual(header_art.headerInk(b'P6\n1 1\n255\n\xff\xff\xff'), ('black', 'black', ''))

    def test_malformed_or_unsupported_images_use_the_outline(self):
        for data in (b'', b'P6\n1 1\n255\nxx', b'P6\n0 0\n255\n', b'\xff\xd8'):
            self.assertEqual(header_art.headerInk(data), ('outline', 'outline', ''))
        self.assertEqual(header_art.headerInk(b'P6\n1 1\n255\n\x20\x20\x20'), ('white', 'white', ''))

    def test_sample_preserves_the_displayed_source_and_crop(self):
        sample = header_art.sampleURL('https://plex/photo/:/transcode?url=%2Fart&width=1280&height=720&minSize=1&X-Plex-Token=abc')
        self.assertEqual(parse_qs(urlsplit(sample).query), dict(url=['/art'], width=['96'], height=['54'],
                         minSize=['1'], format=['ppm'], **{'X-Plex-Token': ['abc']}))
        self.assertFalse(header_art.sampleURL('https://silo/art/1'))

    def test_holds_current_ink_until_ready_and_restores_cached_ink_immediately(self):
        writes = []
        sampler = header_art.HeaderArtSampler(writes.append, 1)
        first = 'http://plex/photo/:/transcode?art=first'
        second = 'http://plex/photo/:/transcode?art=second'
        with mock.patch.object(header_art.threading.Thread, 'start') as start, \
                mock.patch.object(header_art, '_measure', side_effect=[('black', 'black', ''), ('white', 'white', ''), ('outline', 'outline', '')]) as measure:
            sampler.select(first)
            sampler._run()
            self.assertEqual(writes, [('white', 'white', ''), ('black', 'black', '')])
            sampler.select(second)
            self.assertEqual(writes, [('white', 'white', ''), ('black', 'black', '')])
            sampler._run()
            sampler.select(first)
            self.assertEqual(writes, [('white', 'white', ''), ('black', 'black', ''), ('white', 'white', ''), ('black', 'black', '')])
            self.assertEqual(start.call_count, 2)
            self.assertEqual(measure.call_count, 2)
            sampler.select(first + '3')
            self.assertEqual(writes[-1], ('black', 'black', ''))
            sampler._run()
            self.assertEqual(writes[-1], ('outline', 'outline', ''))
            sampler.select(second)
            self.assertEqual(writes[-1], ('white', 'white', ''))

    def test_prepared_neighbours_are_measured_once_and_only_publish_on_selection(self):
        writes = []
        sampler = header_art.HeaderArtSampler(writes.append, 1)
        first, next_art, previous = ['http://plex/photo/:/transcode?art=' + key for key in ('1', '2', '3')]
        with mock.patch.object(header_art.threading.Thread, 'start') as start, mock.patch.object(
                header_art, '_measure', side_effect=[('white', 'white', ''), ('white', 'black', ''), ('black', 'black', '')]) as measure:
            sampler.select(first)
            sampler.prepare([next_art, next_art, first])
            sampler.prepare([next_art, previous])
            sampler._run()
            self.assertEqual(writes, [('white', 'white', '')])
            self.assertEqual(measure.call_args_list, [
                mock.call(header_art.sampleURL(art), 1) for art in (first, next_art, previous)])
            sampler.select(next_art)
            sampler.select(previous)
            self.assertEqual(writes, [('white', 'white', ''), ('white', 'black', ''), ('black', 'black', '')])
            start.assert_called_once()

    def test_superseded_request_cannot_publish_its_result(self):
        started, release, finished = (threading.Event() for _ in range(3))
        writes = []
        def measure(url, scale):
            if 'art=first' in url:
                started.set()
                release.wait(3)
                return ('outline', 'outline', '')
            return ('black', 'black', '')
        def write(ink):
            writes.append(ink)
            if ink == ('black', 'black', ''):
                finished.set()
        sampler = header_art.HeaderArtSampler(write, 1)
        with mock.patch.object(header_art, '_measure', side_effect=measure):
            sampler.select('http://plex/photo/:/transcode?art=first')
            self.assertTrue(started.wait(3))
            sampler.select('http://plex/photo/:/transcode?art=next')
            release.set()
            self.assertTrue(finished.wait(3))
        self.assertEqual(writes, [('white', 'white', ''), ('black', 'black', '')])


class HeroTexturePrefetchTest(unittest.TestCase):
    def test_focus_changes_replace_pending_work_and_successful_urls_are_not_reopened(self):
        cache = header_art.HeroTexturePrefetch()
        cache.REST = 0
        with mock.patch.object(header_art.threading, 'Thread') as thread, mock.patch.object(
                header_art.xbmcvfs, 'File') as opened:
            opened.return_value.size.return_value = 10
            cache.prepare(['http://old'])
            cache.prepare(['http://art/a?size=2', 'http://logo', 'http://logo', ''])
            thread.assert_called_once()
            cache._run()
            self.assertEqual(opened.call_args_list, [mock.call('image://http%3A%2F%2Fart%2Fa%3Fsize%3D2/'),
                                                      mock.call('image://http%3A%2F%2Flogo/')])
            self.assertEqual(opened.return_value.close.call_count, 2)
            cache.prepare(['http://logo'])
            cache.close()
            cache.prepare(['http://late'])
            thread.assert_called_once()

    def test_failed_texture_can_be_prepared_again(self):
        cache = header_art.HeroTexturePrefetch()
        cache.REST = 0
        with mock.patch.object(header_art.threading, 'Thread'), mock.patch.object(header_art.xbmcvfs, 'File') as opened:
            opened.return_value.size.side_effect = [0, 5]
            for _ in range(2):
                cache.prepare(['https://art'])
                cache._run()
            self.assertEqual(opened.call_count, 2)
            self.assertIn('https://art', cache.prepared)
