"""
A show's whole episode list (allLeaves) gives every episode the show's poster and background with a stamp frozen years
back, where the show asked for alone has the current one; Kodi's image cache keys on the stamp, so the old picture
stayed. Show.episodes() puts the show's own in; the episode's own still and its season's art are left alone. Ported from
Plex Uno 87632e4f.
"""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexobjects, video  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class ShowEpisodesArtTest(KodiTestCase):
    def setUp(self):
        super(ShowEpisodesArtTest, self).setUp()
        ensure_plex_interface()
        self.show = video.Show(ET.fromstring(
            '<Directory ratingKey="82025" type="show" thumb="/library/metadata/82025/thumb/200" '
            'art="/library/metadata/82025/art/200"/>'), server=mock.Mock(uuid='server-a'))

    def episodes(self, *eps):
        with mock.patch.object(plexobjects, 'listItems', return_value=list(eps)):
            return self.show.episodes()

    def episode(self, **attrs):
        attrs.setdefault('ratingKey', '1')
        return video.Episode(ET.Element('Video', dict(attrs, type='episode')))

    def test_the_shows_art_as_it_is_now(self):
        episode, = self.episodes(self.episode(grandparentThumb='/library/metadata/82025/thumb/100',
                                              grandparentArt='/library/metadata/82025/art/100',
                                              art='/library/metadata/82025/art/100'))
        self.assertEqual('/library/metadata/82025/thumb/200', episode.grandparentThumb)
        self.assertEqual('/library/metadata/82025/art/200', episode.grandparentArt)
        self.assertEqual('/library/metadata/82025/art/200', episode.art)

    def test_the_episodes_own_and_its_seasons_left_alone(self):
        episode, = self.episodes(self.episode(thumb='/library/metadata/1/thumb/100',
                                              parentThumb='/library/metadata/9/thumb/100',
                                              art='/library/metadata/9/art/100'))
        self.assertEqual('/library/metadata/1/thumb/100', episode.thumb)
        self.assertEqual('/library/metadata/9/thumb/100', episode.parentThumb)
        self.assertEqual('/library/metadata/9/art/100', episode.art)
