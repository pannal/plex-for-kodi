"""
A film's Resolution and Bitrate captions (the library grid's sorts) come from its best copy: the most pixels, the
higher bitrate between equals. A film with two copies (4K and 1080p) used to lose both captions.
"""

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Media(object):
    def __init__(self, **attrs):
        self.attrs = attrs
        self.videoResolution = video.plexobjects.PlexValue(attrs.get('videoResolution', ''))

    def get(self, key, default=None):
        return self.attrs.get(key, default)


class Film(object):
    bestMedia = video.Video.bestMedia
    meta_resolutionString = video.Video.meta_resolutionString

    def __init__(self, *copies):
        self.copies = list(copies)

    def media(self):
        return self.copies


class BestMediaTest(KodiTestCase):
    def test_two_copies_show_the_one_with_the_most_pixels(self):
        film = Film(Media(videoResolution='1080', height='800', bitrate='9266'),
                    Media(videoResolution='4k', height='2160', bitrate='92634'))
        self.assertEqual(film.bestMedia.get('videoResolution'), '4k')
        self.assertEqual(film.meta_resolutionString(), '4K')

    def test_equal_heights_the_higher_bitrate(self):
        film = Film(Media(height='1080', bitrate='5000'), Media(height='1080', bitrate='8000'))
        self.assertEqual(film.bestMedia.get('bitrate'), '8000')

    def test_no_copies_no_caption(self):
        self.assertEqual(Film().meta_resolutionString(), '')
