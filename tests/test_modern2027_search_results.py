"""
The Modern (2027) theme's Search grid shows one card per title. Plex lists a film in two libraries twice, and a person once per
library: copies merge by the agent's guid - an edition is a title of its own - and people by their plex.tv key
(search.dedupeResults()). The copy opened is a part-watched one, the one watched last, else the best scored; the card
says which library and how many others ("Films + 1"). Episodes Plex sends only because their show's name matches are
dropped: the show has its own card (dropShowNameEpisodes()). A search's collections come as their tags; the collections
themselves are found in their libraries in one request each, and shown under their library's type
(resolveCollections()).
"""

from unittest import mock
from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import plexlibrary, plexobjects, video  # noqa: E402

from lib.windows import search  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class Server(object):
    uuid = 'server-a'
    name = 'Animal'

    def getImageTranscodeURL(self, path, width, height, **extras):
        return ''


def hub(kind, items):
    elem = ElementTree.Element('Hub', type=kind, size=str(len(items)), hubIdentifier=kind, title=kind)
    h = plexlibrary.Hub(elem, server=Server())
    h.items = items
    h.size = plexobjects.PlexValue(str(len(items)), h)
    return h


def item(cls, elemTag, server=None, **attrib):
    return cls(ElementTree.Element(elemTag, dict((k, str(v)) for k, v in attrib.items())), server=server or Server())


def film(key, guid='plex://movie/1', library='Films', **attrib):
    return item(video.Movie, 'Video', type='movie', ratingKey=key, title='Alien', guid=guid,
                librarySectionTitle=library, **attrib)


class DropShowNameEpisodesTest(KodiTestCase):
    def setUp(self):
        super(DropShowNameEpisodesTest, self).setUp()
        ensure_plex_interface()

    def test_only_the_show_names_matches_go(self):
        def episode(title, show):
            return item(video.Episode, 'Video', type='episode', title=title, grandparentTitle=show)
        rows = [hub('episode', [episode('Pilot', 'Arrow'), episode('Broken Arrow', 'Arrow'),
                                episode(u'Brok\u00e9n arrows', 'Lost')])]
        search.dropShowNameEpisodes(rows, 'arrow')
        self.assertEqual([e.title for e in rows[0].items], ['Broken Arrow', u'Brok\u00e9n arrows'])
        self.assertEqual(rows[0].size.asInt(), 2)


class DedupeTest(KodiTestCase):
    def setUp(self):
        super(DedupeTest, self).setUp()
        ensure_plex_interface()

    def test_copies_are_one_card_the_part_watched_one_opens(self):
        films, movies = film('1', library='Films'), film('2', library='Movies', viewOffset='60000', lastViewedAt='9')
        other = film('3', guid='plex://movie/2')
        rows = search.dedupeResults([hub('movie', [films, other, movies])])
        self.assertEqual([m.ratingKey for m in rows[0].items], ['2', '3'])
        self.assertEqual(rows[0].size.asInt(), 2)
        self.assertEqual(search.placesLine(rows[0].items[0]), 'Movies + 1')
        self.assertEqual(search.placesLine(rows[0].items[1]), '')

    def test_an_edition_and_a_server_only_guid_stay_apart(self):
        cut = film('2', editionTitle="Director's Cut")
        local1, local2 = film('3', guid='local://3'), film('4', guid='local://4')
        rows = search.dedupeResults([hub('movie', [film('1'), cut, local1, local2])])
        self.assertEqual(len(rows[0].items), 4)

    def test_people_by_their_plex_key(self):
        def person(key, tagKey):
            return item(plexobjects.PlexObject, 'Directory', type='tag', id=key, tag='Alan Rickman', tagKey=tagKey)
        rows = search.dedupeResults([hub('actor', [person('1', 'abc'), person('2', 'abc'), person('3', 'xyz')])])
        self.assertEqual(len(rows[0].items), 2)


class CollectionsTest(KodiTestCase):
    def setUp(self):
        super(CollectionsTest, self).setUp()
        ensure_plex_interface()

    def test_a_search_hubs_tags_are_collections(self):
        elem = ElementTree.fromstring(
            '<Hub type="collection" size="1" hubIdentifier="collection" title="Collections">'
            '<Directory type="tag" id="84090" tag="Alien" librarySectionID="1" librarySectionTitle="Films"/></Hub>')
        h = plexlibrary.Hub(elem, server=Server())
        self.assertEqual([i.TYPE for i in h.items], ['Collection'])

    def test_the_collections_themselves_from_their_libraries(self):
        server = Server()

        def tag(key, library='1'):
            return item(plexobjects.PlexObject, 'Directory', server=server, type='tag', id=key, tag='Alien',
                        librarySectionID=library, librarySectionTitle='Films', librarySectionType='movie')
        found = item(plexlibrary.Collection, 'Directory', server=server, type='collection', ratingKey='77', index='5',
                     title='Alien Collection')
        rows = [hub('collection', [tag('5'), tag('6')])]
        with mock.patch.object(plexobjects, 'listItems', return_value=[found]) as listItems:
            search.resolveCollections(rows)
        self.assertEqual(listItems.call_args[0][1], '/library/sections/1/collections')
        self.assertEqual(listItems.call_args[1]['params'], {'index': '5,6'})
        self.assertEqual([c.ratingKey for c in rows[0].items], ['77'])
        self.assertEqual(rows[0].items[0].get('librarySectionTitle'), 'Films')
        self.assertEqual(search.SearchDialog.typeLine(None, rows[0].items[0]), u'Films \u00b7 Collection')


class GridTypesTest(KodiTestCase):
    def setUp(self):
        super(GridTypesTest, self).setUp()
        ensure_plex_interface()

    def shown(self, section):
        win = search.SearchDialog.__new__(search.SearchDialog)
        grid = mock.Mock()
        win.hubControls = [grid]
        win.opaqueBackground = lambda on=True: None
        collection = item(plexlibrary.Collection, 'Directory', type='collection', ratingKey='77', title='Alien',
                          librarySectionType='movie', librarySectionTitle='Films')
        win.showGrid([hub('collection', [collection])], search.SearchDialog.SECTION_TYPES.get(section))
        return [mli.dataSource for mli in grid.addItems.call_args[0][0]]

    def test_collections_show_with_their_librarys_kind(self):
        self.assertEqual(len(self.shown('all')), 1)
        self.assertEqual(len(self.shown('movie')), 1)
        self.assertEqual(self.shown('show'), [])
