"""
A film's or show's edition (editionTitle, "The Final Cut"): the Modern (2027) theme's meta row shows it as a pill of its own
(includes/pp_meta_row.xml.tpl's, Window.Property(edition); the Episodes screen's from its episode's
ListItem.Property(edition)) on pre-play, the show screen and Episodes - Plex gives a show's edition to its seasons and
episodes. Each screen writes it, empty when there's none: pre-play's next and previous reuse the window. Under the Modern (2027)
theme the Related and collection rows' year line leads with it ("The Final Cut • 1982"); PM4K's themes keep the
bare year.
"""

from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402

from lib.windows import episodes, preplay, subitems  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface, fixture  # noqa: E402

CUT = 'The Final Cut'


class Server(object):
    """Image URLs, all a caption or meta row asks of the server here."""
    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''

    def buildUrl(self, path, includeToken=False):
        return ''


SERVER = Server()


def film(edition=None):
    root = ElementTree.fromstring(fixture('plexnet', 'movie.xml'))
    elem = root.find('Video')
    if edition:
        elem.set('editionTitle', edition)
    return video.Movie(elem, server=SERVER)


def plexItem(cls, tag, **attrib):
    return cls(ElementTree.Element(tag, dict(attrib)), server=SERVER)


class Props(dict):
    """A window's or list item's properties as the screen wrote them."""
    def setProperty(self, key, value):
        self[key] = value

    def setBoolProperty(self, key, value):
        self[key] = value and '1' or ''


def window(cls, **attrs):
    win = cls.__new__(cls)
    props = Props()
    win.setProperty = props.setProperty
    win.setBoolProperty = props.setBoolProperty
    win.props = props
    for name in ('setSummary', 'setProgressProperties', 'populateRatings', 'updateBackgroundFrom', 'setSeasonCount',
                 'setUserItemInfo'):
        setattr(win, name, lambda *args, **kwargs: None)
    win.__dict__.update(attrs)
    return win


class PrePlayEditionTest(KodiTestCase):
    def setUp(self):
        super(PrePlayEditionTest, self).setUp()
        ensure_plex_interface()

    def edition(self, item):
        win = window(preplay.PrePlayWindow, video=item, fromWatchlist=True, wl_availability=True)
        win.setInfo(skip_bg=True)
        return win.props['edition']

    def test_a_films_edition(self):
        self.assertEqual(self.edition(film(CUT)), CUT)

    def test_none_is_written_as_empty(self):
        self.assertEqual(self.edition(film()), '')


class ShowEditionTest(KodiTestCase):
    def setUp(self):
        super(ShowEditionTest, self).setUp()
        ensure_plex_interface()

    def test_a_shows_edition(self):
        for edition, expected in ((CUT, CUT), (None, '')):
            attrib = dict(type='show', title='Dune', ratingKey='7', year='2024')
            if edition:
                attrib['editionTitle'] = edition
            show = plexItem(video.Show, 'Directory', **attrib)
            win = window(subitems.ShowWindow, mediaItem=show, fromWatchlist=True, wl_availability=True)
            win.updateProperties()
            self.assertEqual(win.props['edition'], expected)


class EpisodeEditionTest(KodiTestCase):
    def setUp(self):
        super(EpisodeEditionTest, self).setUp()
        ensure_plex_interface()

    def test_an_episode_carries_its_shows_edition(self):
        episode = plexItem(video.Episode, 'Video', type='episode', title='Pilot', index='1', parentIndex='1',
                           editionTitle=CUT)
        win = window(episodes.EpisodesWindow, show_=None, width=1920, height=1080, genre='Drama',
                     shortGenres='Drama, Comedy', noRatings=False)
        win.hideSpoilers = lambda item: False
        mli = Props()
        win.setItemInfo(episode, mli)
        self.assertEqual(mli['edition'], CUT)
        self.assertEqual(mli['genres.short'], 'Drama, Comedy')


class RowYearLineTest(KodiTestCase):
    def setUp(self):
        super(RowYearLineTest, self).setUp()
        ensure_plex_interface()

    def caption(self, cls, item):
        parent = window(preplay.PrePlayWindow)
        return cls(None, parent_window=parent, leaf_count=1).createListItem(item).getLabel2()

    def test_the_modern2027_rows_lead_with_the_edition(self):
        year = film().year
        self.assertEqual(self.caption(preplay.RelatedRowPaginator, film(CUT)), u'{0} • {1}'.format(CUT, year))
        self.assertEqual(self.caption(preplay.CollectionRowPaginator, film(CUT)), u'{0} • {1}'.format(CUT, year))
        self.assertEqual(self.caption(preplay.RelatedRowPaginator, film()), u'{0}'.format(year))

    def test_pm4ks_rows_keep_the_year(self):
        year = film().year
        self.assertEqual(self.caption(preplay.RelatedPaginator, film(CUT)), u'{0}'.format(year))
        self.assertEqual(self.caption(preplay.CollectionPaginator, film(CUT)), u'{0}'.format(year))
