"""
The "No TV spoilers" options on the playlist screen and in the Modern (2027) theme's Search grid, as on the Episodes screen: an
unwatched episode's title reads "[Spoilers removed]" ("No unplayed episode titles") and its still is blurred ("Blur
images"). A watched one shows as it is.
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import kodigui, playlist, search  # noqa: E402
from lib.windows.mixins import spoilers  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class Server(object):
    def getImageTranscodeURL(self, path, width, height, **extras):
        return 'blurred' if extras.get('blur') else 'clear'


def episode(**attrib):
    attrib = dict(type='episode', title='The Reveal', grandparentTitle='Lost', parentIndex='1', index='2',
                  grandparentRatingKey='7', thumb='/thumb/1', duration='60000', **attrib)
    return video.Episode(ElementTree.Element('Video', attrib), server=Server())


def screen(cls):
    win = cls.__new__(cls)
    with mock.patch.object(spoilers.SpoilersMixin, 'cacheSpoilerSettings'):
        spoilers.SpoilersMixin.__init__(win)
    win.spoilerSetting = ['unwatched', 'no_unwatched_episode_titles', 'blur_images']
    win.noTitles = win.noImages = True
    win.spoilersAllowedFor = []
    return win


class PlaylistTest(KodiTestCase):
    def setUp(self):
        super(PlaylistTest, self).setUp()
        ensure_plex_interface()

    def row(self, ep):
        mli = kodigui.ManagedListItem(ep.title, data_source=ep)
        screen(playlist.PlaylistWindow).createEpisodeListItem(mli, ep)
        return mli

    def test_an_unwatched_episode_is_covered(self):
        mli = self.row(episode())
        self.assertEqual(mli.getLabel(), '[Spoilers removed]')
        self.assertEqual(mli.thumbnailImage, 'blurred')

    def test_a_watched_one_shows(self):
        mli = self.row(episode(viewCount='1'))
        self.assertEqual(mli.getLabel(), 'The Reveal')


class SearchTest(KodiTestCase):
    def setUp(self):
        super(SearchTest, self).setUp()
        ensure_plex_interface()

    def test_an_unwatched_episode_is_covered(self):
        ep = episode()
        mli = kodigui.ManagedListItem(ep.title, data_source=ep)
        screen(search.SearchDialog).episodeSpoilers(mli, ep, (10, 10))
        self.assertEqual(mli.getLabel(), '[Spoilers removed]')
