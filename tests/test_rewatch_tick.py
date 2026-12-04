"""
The watched tick follows Plex's own "played" (isPlayed), as the official apps do: a re-watch in progress keeps it on an
episode or film, and on its season and show - only Mark Unplayed takes it away. isFullyWatched (no resume point) and
isWatched stay for picking what to play or focus. A season or show shows its unplayed count only while not every
episode is played.
"""

from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import home, kodigui, pagination  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class Server(object):
    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''


def item(cls, tag, **attrib):
    return cls(ElementTree.Element(tag, dict((k, str(v)) for k, v in attrib.items())), server=Server())


def rewatch(cls=video.Movie):
    return item(cls, 'Video', type=cls.TYPE, title='Alien', ratingKey='1', viewCount=1, viewOffset=60000)


class IsPlayedTest(KodiTestCase):
    def setUp(self):
        super(IsPlayedTest, self).setUp()
        ensure_plex_interface()

    def test_a_rewatch_in_progress_is_still_played(self):
        for cls in (video.Movie, video.Episode, video.Clip):
            film = rewatch(cls)
            self.assertTrue(film.isPlayed, cls)
            self.assertFalse(film.isFullyWatched, cls)

    def test_never_played_isnt(self):
        film = item(video.Movie, 'Video', type='movie', viewOffset=60000)
        self.assertFalse(film.isPlayed)

    def test_a_season_or_show_every_episode_played(self):
        for cls in (video.Season, video.Show):
            self.assertTrue(item(cls, 'Directory', leafCount=8, viewedLeafCount=8).isPlayed, cls)
            self.assertFalse(item(cls, 'Directory', leafCount=8, viewedLeafCount=7).isPlayed, cls)


class TickTest(KodiTestCase):
    def setUp(self):
        super(TickTest, self).setUp()
        ensure_plex_interface()

    def test_homes_film_tile_keeps_the_tick_through_a_rewatch(self):
        win = home.HomeWindow.__new__(home.HomeWindow)
        mli = win.createMovieListItem(rewatch())
        self.assertEqual(mli.getProperty('watched'), '1')

    def test_a_related_rows_tiles(self):
        paginator = pagination.BaseRelatedPaginator.__new__(pagination.BaseRelatedPaginator)
        film = rewatch()
        mli = kodigui.ManagedListItem('Alien', data_source=film)
        paginator.prepareListItem(film, mli)
        self.assertEqual(mli.getProperty('watched'), '1')
        show = item(video.Show, 'Directory', type='show', leafCount=8, viewedLeafCount=8)
        mli = kodigui.ManagedListItem('Show', data_source=show)
        paginator.prepareListItem(show, mli)
        self.assertEqual(mli.getProperty('watched'), '1')
        self.assertEqual(mli.getProperty('unwatched.count'), '')
