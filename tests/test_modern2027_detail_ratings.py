from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video
from lib.windows.kodigui import ManagedListItem
from lib.windows.mixins import ratings

from .base import KodiTestCase, ensure_plex_interface, fixture


class DetailRatingsTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.node = ET.fromstring(fixture('plexnet', 'movie.xml')).find('Video')
        self.item = ManagedListItem('')
        self.settings = {'theme': 'modern-2027', 'show_ratings': ['movies']}
        setting = mock.patch.object(ratings.util, 'getSetting', side_effect=self.settings.get)
        setting.start()
        self.addCleanup(setting.stop)

    def populate(self, hide=False):
        movie = video.Movie(self.node, server=mock.Mock())
        ratings.RatingsMixin().populateRatings(movie, self.item, hide_ratings=hide)

    def test_multiple_sources_and_legacy_fields(self):
        for image, value, kind in [('rottentomatoes://image.upright', '8.7', 'audience'),
                                   ('imdb://image.rating', '7.6', 'audience')]:
            ET.SubElement(self.node, 'Rating', image=image, value=value, type=kind)
        self.populate()
        prop = self.item.getProperty
        self.assertEqual((prop('ratings.1'), prop('ratings.2')), ('7.6', '87%'))
        self.assertEqual(prop('ratings.2.image'), 'script.plex/ratings/rottentomatoes/image.upright.png')
        self.assertEqual((prop('rating'), prop('rating2')), ('9.0', '9.4'))
        self.node[:] = []
        self.node.attrib.pop('audienceRating')
        self.populate()
        self.assertEqual((prop('ratings.1'), prop('ratings.2'), prop('ratings.2.image')), ('9.0', '', ''))

    def test_spoilers_and_ratings_preference_clear_provider_scores(self):
        self.node.set('userRating', '8')
        for hide in (True, False):
            self.settings['show_ratings'] = ['movies']
            self.populate()
            self.assertEqual(self.item.getProperty('ratings.1'), '9.0')
            if not hide:
                self.settings['show_ratings'] = []
            self.populate(hide=hide)
            self.assertEqual(self.item.getProperty('ratings.1'), '')
            self.assertEqual(self.item.getProperty('rating.stars'), '4')
