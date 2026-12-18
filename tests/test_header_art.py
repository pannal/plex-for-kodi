import os
import tempfile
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

        for clock, logo in (([40, 40, 40, 170], [40, 40, 40, 170]),
                            ([30, 200, 200, 200], [15]), ([90], [133]), ([30], [220])):
            with self.subTest(clock=clock, logo=logo):
                clock_ink, wordmark_ink, wash = header_art.headerInk(art(clock, logo))
                self.assertEqual((clock_ink, wordmark_ink), ('white', 'white'))
                self.assertRegex(wash, r'^[0-9A-F]{2}000000$')
        self.assertEqual(header_art.headerInk(art([120], [120]))[:2], ('white', 'white'))
        self.assertEqual(header_art.headerInk(art([30], [30])), ('white', 'white', ''))

    def test_a_bright_patch_behind_only_the_wordmark_triggers_a_dark_wash(self):
        def pixel(x, y):
            return b'\xf0\xf0\xf0' if 85 <= x <= 91 and 3 <= y < 6 else b'\x11\x11\x11'
        ppm = b'P6\n96 54\n255\n' + b''.join(pixel(x, y) for y in range(54) for x in range(96))
        self.assertEqual(header_art.headerInk(ppm), ('white', 'white', '8F000000'))
        self.assertEqual(header_art.headerInk(b'P6\n1 1\n255\n\xff\xff\xff'), ('black', 'black', ''))

    def test_malformed_or_unsupported_images_use_the_dark_wash(self):
        for data in (b'', b'P6\n1 1\n255\nxx', b'P6\n0 0\n255\n', b'\xff\xd8'):
            self.assertEqual(header_art.headerInk(data), header_art._FALLBACK)
        self.assertEqual(header_art.headerInk(b'P6\n1 1\n255\n\x20\x20\x20'), ('white', 'white', ''))

    def test_sample_preserves_the_displayed_source_and_crop(self):
        sample = header_art.sampleURL('https://plex/photo/:/transcode?url=%2Fart&width=1280&height=720&minSize=1&X-Plex-Token=abc')
        self.assertEqual(parse_qs(urlsplit(sample).query), dict(url=['/art'], width=['512'], height=['288'],
                         minSize=['1'], format=['ppm'], **{'X-Plex-Token': ['abc']}))
        self.assertFalse(header_art.sampleURL('https://silo/art/1'))

    def test_fine_detail_in_bright_art_gets_a_wash(self):
        image = b''.join(bytes([75 if (x + y) % 2 else 245]) * 3 for y in range(43) for x in range(220))
        clock, logo, tint = header_art._appearance(image)
        self.assertEqual((clock, logo), ('white', 'white'))
        self.assertGreaterEqual(int(tint[:2], 16), 102)

    def test_stream_reads_only_the_header_band_and_closes_the_response(self):
        data = b'P6\n1280 720\n255\n' + b'\xf0' * (3 * 1280 * 720)
        def chunks(size):
            for i in range(0, 340000, size):
                yield data[i:i+size]
            self.fail('Read past the header')
        with mock.patch.object(header_art, '_cachedCrop', return_value=None), mock.patch.object(
                header_art.requests, 'get') as get:
            reply = get.return_value.__enter__.return_value
            reply.iter_content.side_effect = chunks
            self.assertEqual(header_art._measure('https://plex/photo/:/transcode?url=test', 1),
                             ('black', 'black', ''))
            get.return_value.__exit__.assert_called_once()

    def test_cached_provider_art_uses_the_same_rule_without_a_plex_request(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            stem = os.path.join(tmp, 'a1234567')
            Image.new('RGB', (1280, 720), (30, 30, 30)).save(stem + '.jpg')
            art = 'https://server/Items/1/Images/Backdrop'
            with mock.patch.object(header_art.xbmc, 'getCacheThumbName', return_value='a1234567.tbn', create=True), \
                    mock.patch.object(header_art.xbmcvfs, 'translatePath', return_value=stem) as path, \
                    mock.patch.object(header_art.requests, 'get') as get:
                self.assertEqual(header_art._measure(art, 1), ('white', 'white', ''))
                path.assert_called_once_with('special://thumbnails/a/a1234567')
                get.assert_not_called()

    def test_holds_current_ink_until_ready_and_restores_cached_ink_immediately(self):
        writes = []
        sampler = header_art.HeaderArtSampler(lambda art, ink: writes.append(ink), 1)
        first = 'http://plex/photo/:/transcode?art=first'
        second = 'http://plex/photo/:/transcode?art=second'
        with mock.patch.object(header_art.threading, 'Timer'), mock.patch.object(header_art.threading.Thread, 'start') as start, \
                mock.patch.object(header_art, '_measure', side_effect=[('black', 'black', ''), ('white', 'white', ''), None]) as measure:
            sampler.select(first)
            sampler._run()
            self.assertEqual(writes, [('black', 'black', '')])
            sampler.select(second)
            self.assertEqual(writes, [('black', 'black', '')])
            sampler._run()
            sampler.select(first)
            self.assertEqual(writes, [('black', 'black', ''), ('white', 'white', ''), ('black', 'black', '')])
            self.assertEqual(start.call_count, 2)
            self.assertEqual(measure.call_count, 2)
            sampler.select(first + '3')
            self.assertEqual(writes[-1], ('black', 'black', ''))
            sampler._run()
            self.assertEqual(writes[-1], header_art._FALLBACK)
            sampler.select(second)
            self.assertEqual(writes[-1], ('white', 'white', ''))

    def test_restart_reuses_versioned_plex_art_after_token_change(self):
        url = 'http://server/photo/:/transcode?url=/library/metadata/4/art/19&X-Plex-Token=secret'
        measured = ('black', 'black', '')
        writes = []
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(header_art.threading.Thread, 'start'), \
                mock.patch.object(header_art, '_measure', return_value=measured) as measure:
            first = header_art.HeaderArtSampler(lambda art, ink: writes.append(ink), 1, tmp)
            first.select(url)
            first._run()
            first.close()
            with open(first.cache_path) as f:
                self.assertNotIn('secret', f.read())
            with mock.patch.object(header_art.HeaderArtSampler, '_session', header_art.OrderedDict()):
                restarted = header_art.HeaderArtSampler(lambda art, ink: writes.append(ink), 1, tmp)
                restarted.select(url.replace('secret', 'new'))
            self.assertEqual(writes, [measured, measured])
            self.assertFalse(restarted.pending)
            restarted.select(url.replace('art/19', 'art/20'))
            self.assertEqual(len(restarted.pending), 1)
            restarted.close()
            measure.assert_called_once()

    def test_detail_reuses_homes_versioned_measurement_with_matching_geometry(self):
        url = 'http://server/photo/:/transcode?url=/library/metadata/345/art/72'
        ink = ('white', 'white', '47000000')
        with mock.patch.object(header_art.HeaderArtSampler, '_session', header_art.OrderedDict()), \
                mock.patch.object(header_art.threading, 'Timer') as timer, \
                mock.patch.object(header_art.threading.Thread, 'start'), \
                mock.patch.object(header_art, '_measure', return_value=ink) as measure:
            home = header_art.HeaderArtSampler(mock.Mock(), 1)
            home.select(url)
            home._run()
            write = mock.Mock()
            detail = header_art.HeaderArtSampler(write, 1)
            detail.select(url)
            write.assert_called_once_with(url, ink)
            timer.assert_called_once()
            self.assertFalse(detail.pending)
            for art, scale in ((url + '1', 1), (url, 1.2)):
                other = header_art.HeaderArtSampler(mock.Mock(), scale)
                other.select(art)
                self.assertEqual(other.pending, [art])
            measure.assert_called_once_with(url, 1)

    def test_prepared_neighbours_are_measured_once_and_only_publish_on_selection(self):
        writes = []
        sampler = header_art.HeaderArtSampler(lambda art, ink: writes.append(ink), 1)
        first, next_art, previous = ['http://plex/photo/:/transcode?art=' + key for key in ('1', '2', '3')]
        with mock.patch.object(header_art.threading, 'Timer'), mock.patch.object(header_art.threading.Thread, 'start') as start, mock.patch.object(
                header_art, '_measure', side_effect=[('white', 'white', ''), ('white', 'black', ''), ('black', 'black', '')]) as measure:
            sampler.select(first)
            sampler.prepare([next_art, next_art, first])
            sampler.prepare([next_art, previous])
            sampler._run()
            self.assertEqual(writes, [('white', 'white', '')])
            self.assertEqual(measure.call_args_list, [
                mock.call(art, 1) for art in (first, next_art, previous)])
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
                return header_art._FALLBACK
            return ('black', 'black', '')
        def write(art, ink):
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
        self.assertEqual(writes, [('black', 'black', '')])



    def test_slow_result_corrects_the_current_art_and_is_cached_for_revisits(self):
        writes = []
        first, second = 'https://plex/first', 'https://plex/second'
        sampler = header_art.HeaderArtSampler(lambda art, ink: writes.append((art, ink)), 1)
        measured = ('black', 'black', '')
        with mock.patch.object(header_art.threading.Thread, 'start'), mock.patch.object(header_art, '_measure', return_value=measured):
            sampler.select(first)
            with mock.patch.object(header_art.threading, 'current_thread', return_value=sampler.timer):
                sampler._fallback()
            sampler._run()
            self.assertEqual(writes, [(first, header_art._FALLBACK), (first, measured)])
            sampler.select(second)
            stale = sampler.timer
            sampler.select(first)
            with mock.patch.object(header_art.threading, 'current_thread', return_value=stale):
                sampler._fallback()
            self.assertEqual(writes, [(first, header_art._FALLBACK), (first, measured), (first, measured)])
            sampler.close()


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
